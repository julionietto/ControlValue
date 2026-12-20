import calendar
import os
import sys
import time
import traceback
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import db
import services as svc


ALERT_EMAIL_VG_PRECOS = "julionietto@gmail.com"


def get_logical_sync_date(dt_sp: datetime) -> str:
    """
    Calcula a data lógica do ciclo de sincronização diária (fuso de São Paulo).
    Como o job é agendado para o fim da tarde/noite (18:23 BRT), caso a fila do
    GitHub Actions atrase a execução para depois da meia-noite (entre 00:00 e 05:59 BRT),
    a execução ainda pertence ao ciclo do dia anterior, evitando bloquear o job da noite seguinte.
    """
    return (dt_sp - timedelta(hours=6)).strftime('%Y-%m-%d')


def is_last_day_of_month(dt_sp: datetime) -> bool:
    """
    Verifica se a data lógica do ciclo (fuso America/Sao_Paulo, com tolerância de 6h após meia-noite)
    corresponde ao último dia do mês (28, 29 em bissexto, 30 ou 31).
    """
    logical_dt = dt_sp - timedelta(hours=6)
    last_day = calendar.monthrange(logical_dt.year, logical_dt.month)[1]
    return logical_dt.day == last_day


def run_monthly_ativos_precos_sync(now_sp: datetime, force: bool = False) -> tuple[bool, str]:
    """
    Rotina mensal automática executada no último dia de cada mês:
    1. Executa o web scraping da VG Research (equivalente ao botão 'Buscar preços').
    2. Atualiza a tabela ativos_precos no banco de dados.
    3. Propaga Preço Teto, Preço Justo e moeda para todos os usuários (equivalente ao botão 'Atualizar Preços de Ativos').
    Em caso de qualquer falha, envia um e-mail detalhado para ALERT_EMAIL_VG_PRECOS.
    """
    if not force and not is_last_day_of_month(now_sp):
        return True, "SKIPPED"

    print("\nIniciando rotina mensal automática de Ativos e Preços (último dia do mês)...")

    def _notify_error(stage: str, detail: str):
        print(f"  [ERRO] {stage}: {detail}")
        try:
            sent, mail_msg = svc.send_vg_precos_error_email(stage, detail, to_email=ALERT_EMAIL_VG_PRECOS)
            if sent:
                print(f"  [EMAIL] Relatório de erro enviado para {ALERT_EMAIL_VG_PRECOS}.")
            else:
                print(f"  [AVISO] Não foi possível enviar e-mail de alerta: {mail_msg}")
        except Exception as mail_exc:
            print(f"  [AVISO] Exceção ao enviar e-mail de alerta: {mail_exc}")

    try:
        from vg_research_service import fetch_vg_research_prices

        # 1. Buscar Preços (VG Research)
        ok_scrape, msg_scrape, records = fetch_vg_research_prices()
        if not ok_scrape:
            _notify_error("Buscar Preços (Web Scraping VG Research)", msg_scrape)
            return False, msg_scrape
        print(f"  [OK] {msg_scrape}")

        # 2. Salvar na tabela ativos_precos
        ok_save, msg_save, total_saved = db.upsert_ativos_precos_batch(records, replace_existing=False)
        if not ok_save:
            _notify_error("Gravação na tabela ativos_precos", msg_save)
            return False, msg_save
        print(f"  [OK] {msg_save}")

        # 3. Atualizar Preços de Ativos de todos os usuários
        ok_upd, msg_upd, total_upd, users_upd = db.update_user_assets_from_ativos_precos()
        if not ok_upd:
            _notify_error("Atualizar Preços de Ativos dos Usuários", msg_upd)
            return False, msg_upd
        print(f"  [OK] {msg_upd}")

        return True, msg_upd

    except Exception as exc:
        tb_str = traceback.format_exc()
        _notify_error("Exceção Inesperada na Rotina Mensal Ativos e Preços", f"{exc}\n\n{tb_str}")
        return False, str(exc)


def run_sync():
    start_time = time.time()
    print("Iniciando rotina de Sincronização de Proventos Provisionados...")
    
    # 1. Verifica fuso horário e data lógica do ciclo
    sp_tz = ZoneInfo("America/Sao_Paulo")
    now = datetime.now(sp_tz)
    today_str = get_logical_sync_date(now)
    force_run = ("--force" in sys.argv) or (os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch")
    
    print(f"Data/hora atual (SP): {now.strftime('%Y-%m-%d %H:%M:%S')} | Data lógica do ciclo: {today_str}")

    # 2. Verifica se já rodou com sucesso no ciclo de hoje (exceto quando forçado manualmente)
    if not force_run and db.check_sync_completed_today(today_str):
        print(f"A sincronização já foi concluída com sucesso para o ciclo ({today_str}). Abortando.")
        return

    # Limpa a tabela de proventos provisionados antes de iniciar a nova coleta (Full Sync)
    print("Limpando registros antigos de proventos provisionados...")
    db.clear_all_proventos_provisionados()

    try:
        # 3. Busca todos os ativos únicos elegíveis (da carteira ativa OU com histórico de proventos no ano)
        with db.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT DISTINCT ticker, asset_type 
                FROM assets 
                WHERE asset_type IN ('Ações', 'Fiis', 'ETF', 'Stocks', 'Reits')
                UNION
                SELECT DISTINCT ticker, NULL as asset_type
                FROM proventos
                WHERE ano = %s
            """, (now.year,))
            rows = cursor.fetchall()
            
        if not rows:
            print("Nenhum ativo elegível encontrado no banco. Finalizando.")
            db.log_sync_execution(today_str, 'SUCCESS', 'Nenhum ativo elegível para sincronizar.')
            return

        # Consolida para garantir que cada ticker seja buscado apenas UMA vez
        # Dicionário para garantir unicidade, priorizando o asset_type não-nulo
        unique_tickers = {}
        for r in rows:
            ticker, a_type = r[0], r[1]
            if ticker not in unique_tickers or unique_tickers[ticker] is None:
                unique_tickers[ticker] = a_type

        tickers_with_types = []
        for ticker, a_type in unique_tickers.items():
            if a_type is None:
                a_type = db.infer_asset_type(ticker)
            if a_type in ['Renda Fixa', 'Fundo CETIP']:
                continue
            tickers_with_types.append({'ticker': ticker, 'type': a_type})
        print(f"Encontrados {len(tickers_with_types)} ativos únicos para buscar. Iniciando Web Scraper Concorrente...")

        # 4. Executa a extração paralela (usando a função otimizada do services.py)
        df, err, raw = svc.fetch_investidor10_proventos(tickers_with_types, max_workers=5)
        
        if df.empty and not raw:
            # Se não retornou nada e deu erro
            print("Nenhum dado retornado ou erro no scraping.")
            db.log_sync_execution(today_str, 'ERROR', 'Falha no Scraping: Retorno vazio.')
            return

        print(f"Scraping concluído em paralelo. {len(df)} proventos futuros encontrados. Consolidando na base...")

        # 5. Salva os resultados para cada usuário que possui o ativo
        affected_users = set()
        
        # Busca a cotação do dólar para conversão de Stocks e Reits
        try:
            import yfinance as yf
            data_usd = yf.Ticker("BRL=X").history(period="5d")
            usd_rate = float(data_usd['Close'].iloc[-1]) if not data_usd.empty else 5.0
        except:
            usd_rate = 5.0
            
        with db.get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Para cada ativo encontrado no scraper
            for index, row in df.iterrows():
                ticker_base = row['Ativo']
                tipo = row['Tipo']
                data_com = row['Data Com']
                data_pagamento = row['Data Pagamento']
                valor = float(row['Valor'])

                # Limita proventos provisionados no máximo ao ano posterior ao corrente (não grava 2+ anos à frente)
                d_pag_year = None
                if isinstance(data_pagamento, str):
                    try:
                        if '/' in data_pagamento:
                            d_pag_year = datetime.strptime(data_pagamento, '%d/%m/%Y').year
                        else:
                            d_pag_year = datetime.strptime(data_pagamento[:10], '%Y-%m-%d').year
                    except Exception:
                        d_pag_year = None
                elif hasattr(data_pagamento, 'year'):
                    d_pag_year = data_pagamento.year

                if d_pag_year is not None and d_pag_year > now.year + 1:
                    continue
                
                # Aplica o desconto de IR na fonte conforme a data com (Regra 2026)
                if 'juros' in str(tipo).lower() or 'jscp' in str(tipo).lower():
                    from datetime import date
                    # Se data_com for string, converter para date (o scraper costuma retornar objetos date)
                    if isinstance(data_com, str):
                        try:
                            d_com_obj = datetime.strptime(data_com, '%d/%m/%Y').date()
                        except:
                            d_com_obj = date(2026, 1, 1) # Fallback seguro
                    else:
                        d_com_obj = data_com
                        
                    cutoff_date = date(2026, 1, 1)
                    if d_com_obj < cutoff_date:
                        valor = valor * 0.85      # 15% de IR
                    else:
                        valor = valor * 0.8252    # 17.48% de IR (Regra 2026)
                elif 'rend. trib.' in str(tipo).lower():
                    valor = valor * 0.775        # 22.5% de IR (Rendimento Tributado)
                    
                ticker_sa = f"{ticker_base}.SA"
                
                # Descobre quem tem esse ativo (ativos atuais OU histórico de proventos do ano corrente)
                cursor.execute("""
                    SELECT DISTINCT ticker, user_id, asset_type FROM assets WHERE ticker IN (%s, %s)
                    UNION
                    SELECT DISTINCT ticker, user_id, NULL as asset_type FROM proventos WHERE ticker IN (%s, %s) AND ano = %s
                """, (ticker_base, ticker_sa, ticker_base, ticker_sa, now.year))
                raw_users = cursor.fetchall()
                
                # Consolida usuários únicos para este ativo para evitar iterações duplicadas
                unique_users = {}
                for u_ticker, u_id, u_type in raw_users:
                    if u_id not in unique_users or unique_users[u_id]['asset_type'] is None:
                        unique_users[u_id] = {'ticker': u_ticker, 'asset_type': u_type}
                
                for user_id, u_info in unique_users.items():
                    db_ticker = u_info['ticker']
                    asset_type = u_info['asset_type']
                    
                    if asset_type is None:
                        asset_type = db.infer_asset_type(db_ticker)
                    
                    # Pula se for Renda Fixa ou Fundo CETIP (Ativos Manuais)
                    if asset_type in ['Renda Fixa', 'Fundo CETIP']:
                        continue
                    
                    # Converte para BRL se for ativo internacionalizado e aplica retenção de 30% de IR (USA)
                    user_valor = valor
                    if asset_type in ['Stocks', 'Reits']:
                        user_valor = valor * usd_rate * 0.70
                        
                    # Verifica se o usuário possuía quantidade em custódia na Data Com
                    # data_com do scraper/dataframe costuma ser date ou string DD/MM/YYYY
                    if isinstance(data_com, str):
                        try:
                            if '/' in data_com:
                                d_com_iso = datetime.strptime(data_com, '%d/%m/%Y').strftime('%Y-%m-%d')
                            else:
                                d_com_iso = data_com
                        except Exception:
                            d_com_iso = data_com
                    else:
                        d_com_iso = data_com.strftime('%Y-%m-%d') if hasattr(data_com, 'strftime') else str(data_com)

                    cursor.execute("""
                        SELECT COALESCE(SUM(h.quantity), 0.0)
                        FROM assets a
                        JOIN asset_history h ON h.asset_id = a.id
                        WHERE a.ticker = %s AND a.user_id = %s AND CAST(h.date AS DATE) <= CAST(%s AS DATE)
                    """, (db_ticker, user_id, d_com_iso))
                    qty_on_date = cursor.fetchone()[0] or 0.0

                    if qty_on_date <= 0:
                        continue

                    # Salva (upsert) respeitando o sufixo original do banco, reutilizando a conexão ativa
                    db.upsert_provento_provisionado(db_ticker, tipo, data_com, data_pagamento, user_valor, user_id, conn=conn)
                    affected_users.add(user_id)
            
            conn.commit()
                    
        # 6. Sincroniza a tabela de proventos para os usuários afetados
        print(f"Atualizando tabela de proventos para {len(affected_users)} usuários...")
        for uid in affected_users:
            db.sync_proventos_from_provisionados(uid)
        
        print("Sincronização gravada no banco de dados com sucesso!")
        db.log_sync_execution(today_str, 'SUCCESS', f"Sincronizados {len(df)} proventos para {len(tickers_with_types)} ativos.")

        # --- NOVA ROTINA: Atualização de Strike de Derivativos (Paralela) ---
        print("\nIniciando atualização de strikes de derivativos abertos...")
        df_opcoes = db.get_all_open_opcoes()
        if not df_opcoes.empty:
            from concurrent.futures import ThreadPoolExecutor
            
            def check_and_update_strike(row):
                op_id = row['id']
                ticker = row['derivativo']
                strike_atual = float(row['strike'])
                
                print(f"Verificando {ticker} (Strike atual: R$ {strike_atual:.2f})...")
                new_strike = svc.fetch_option_strike_opcoes_net(ticker)
                
                if new_strike and abs(new_strike - strike_atual) > 0.001:
                    print(f"  [UPDATE] Strike ajustado detectado para {ticker}: R$ {strike_atual:.2f} -> R$ {new_strike:.2f}")
                    db.update_opcao_strike(op_id, new_strike)
                    return 1
                else:
                    print(f"  [OK] {ticker} Strike sem alterações.")
                    return 0

            with ThreadPoolExecutor(max_workers=5) as executor:
                results = list(executor.map(check_and_update_strike, [row for _, row in df_opcoes.iterrows()]))
                updates_count = sum(results)
            
            print(f"Finalizada atualização de strikes. {updates_count} registros alterados.")
        else:
            print("Nenhum derivativo em aberto encontrado para atualização.")

        # --- NOVA ROTINA: Verificação de Pico Histórico e Virada Anual de Crescimento Patrimonial ---
        print("\nVerificando novos recordes de Pico Histórico e virada anual do Crescimento Patrimonial...")
        try:
            rollover_count = db.check_and_rollover_crescimento_all_users()
            print(f"Crescimento patrimonial verificado: {rollover_count} usuários com novo recorde ou virada anual.")
        except Exception as e:
            print(f"Aviso na sincronização de crescimento patrimonial: {e}")

        # --- ROTINA MENSAL (Último dia do mês): Buscar Preços VG Research + Atualizar Ativos de Todos os Usuários ---
        force_vg_precos = ("--force-vg-precos" in sys.argv)
        run_monthly_ativos_precos_sync(now, force=force_vg_precos)

        elapsed = time.time() - start_time
        print(f"\n✅ Rotina de sincronização concluída com sucesso em {elapsed:.2f}s.")

    except Exception as e:
        error_msg = f"Erro crítico na execução do job: {str(e)}"
        print(error_msg)
        db.log_sync_execution(today_str, 'ERROR', error_msg)


if __name__ == "__main__":
    run_sync()
