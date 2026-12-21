# pyrefly: ignore[missing-import]
import streamlit as st  # type: ignore
import pandas as pd  # type: ignore
import db
import services as svc
from utils.formatters import format_ticker_for_display, format_growth_pct, escape_html
from components.ui import render_top_header
from views.proventos_futuro import build_proventos_provisionados_table_html


def _fmt_hist_num(val, hide_values: bool = False) -> str:
    if hide_values:
        return "••••••"
    if pd.isna(val) or val is None or float(val) == 0.0:
        return "0,00"
    return f"{float(val):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def build_historico_mensal_table_html(
    pivot_df: pd.DataFrame,
    totais_row: pd.Series,
    active_tickers: set,
    ano: int,
    anos_disponiveis: list[int],
    proventos_df: pd.DataFrame,
    hide_values: bool = False,
    now_dt=None,
) -> str:
    """
    Constrói a tabela HTML moderna e compacta do 'Histórico Mensal' (14 colunas),
    sem barra de rolagem lateral, preservando destaques de ativos vendidos (vermelho),
    mês corrente (laranja), linha de TOTAL, badges de CRESCIMENTO YoY e VALOR MÉDIO.
    """
    meses_nomes_dict = {
        1: 'Janeiro', 2: 'Fevereiro', 3: 'Março', 4: 'Abril',
        5: 'Maio', 6: 'Junho', 7: 'Julho', 8: 'Agosto',
        9: 'Setembro', 10: 'Outubro', 11: 'Novembro', 12: 'Dezembro',
    }
    meses_ordem = list(meses_nomes_dict.values())
    col_order = meses_ordem + ['Valor Anual']

    now = now_dt if now_dt is not None else pd.Timestamp.now()
    is_current_year = (int(ano) == int(now.year))
    current_month_name = meses_nomes_dict.get(int(now.month))

    # Cabeçalho compacto (14 colunas: ATIVO + 12 meses + TOTAL)
    header_cells = [
        '<th style="padding: 10px 8px; text-align: center; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Ativo</th>'
    ]
    for mes in meses_ordem:
        hdr_color = "#FFA726" if (is_current_year and mes == current_month_name) else "#9E9E9E"
        header_cells.append(
            f'<th style="padding: 10px 5px; text-align: right; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.03em; text-transform: uppercase; color: {hdr_color}; white-space: nowrap;">{mes[:3]}</th>'
        )
    header_cells.append(
        '<th style="padding: 10px 8px; text-align: right; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; border-left: 1px solid rgba(255,255,255,0.08);">Total</th>'
    )

    # Linhas dos ativos
    rows_html = []
    for orig_ticker, row_vals in pivot_df.iterrows():
        is_active = orig_ticker in active_tickers
        ativo_disp = escape_html(str(format_ticker_for_display(orig_ticker)))
        is_sold_curr = (not is_active and is_current_year)

        ticker_color = "#EF553B" if is_sold_curr else "#FFFFFF"
        cells = [
            f'<td style="padding: 9px 8px; text-align: center; font-weight: 700; color: {ticker_color}; font-family: monospace; font-size: 0.80rem; white-space: nowrap;">{ativo_disp}</td>'
        ]

        for mes in meses_ordem:
            v_num = float(row_vals[mes] or 0.0)
            v_fmt = _fmt_hist_num(v_num, hide_values=hide_values)
            if is_current_year and mes == current_month_name:
                val_style = "color: #FFA726; font-weight: 700;"
            elif is_sold_curr:
                val_style = "color: #EF553B;"
            elif not hide_values and v_num == 0.0:
                val_style = "color: #6E7681;"
            else:
                val_style = "color: #E6EDF3;"
            cells.append(
                f'<td style="padding: 9px 5px; text-align: right; font-size: 0.77rem; white-space: nowrap; {val_style}">{v_fmt}</td>'
            )

        anual_fmt = _fmt_hist_num(row_vals['Valor Anual'], hide_values=hide_values)
        anual_color = "#EF553B" if is_sold_curr else "#3d9df3"
        cells.append(
            f'<td style="padding: 9px 8px; text-align: right; font-weight: 700; color: {anual_color}; font-size: 0.80rem; white-space: nowrap; border-left: 1px solid rgba(255,255,255,0.06);">{anual_fmt}</td>'
        )
        rows_html.append(f'<tr style="border-bottom: 1px solid rgba(255,255,255,0.06);">{"".join(cells)}</tr>')

    # Rodapé: TOTAL, CRESCIMENTO YoY e VALOR MÉDIO
    footer_rows = []

    # 1. Linha TOTAL
    tot_cells = [
        '<td style="padding: 10px 8px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.75rem; text-transform: uppercase; white-space: nowrap;">Total</td>'
    ]
    for col in col_order:
        v_fmt = _fmt_hist_num(totais_row[col], hide_values=hide_values)
        if col == 'Valor Anual':
            tot_cells.append(
                f'<td style="padding: 10px 8px; text-align: right; font-weight: 700; color: #3d9df3; font-size: 0.82rem; white-space: nowrap; border-left: 1px solid rgba(255,255,255,0.08);">{v_fmt}</td>'
            )
        else:
            col_c = "#FFA726" if (is_current_year and col == current_month_name) else "#FFFFFF"
            tot_cells.append(
                f'<td style="padding: 10px 5px; text-align: right; font-weight: 700; color: {col_c}; font-size: 0.76rem; white-space: nowrap;">{v_fmt}</td>'
            )
    footer_rows.append(
        f'<tr style="background: rgba(61, 157, 243, 0.10); border-top: 1px solid rgba(61, 157, 243, 0.25);">{"".join(tot_cells)}</tr>'
    )

    ano_mais_antigo = min(anos_disponiveis) if anos_disponiveis else int(ano)
    if int(ano) > ano_mais_antigo:
        # 2. Linha CRESCIMENTO (YoY por mês e anual)
        df_prev = proventos_df[proventos_df['ano'] == int(ano) - 1]
        pivot_prev = (
            df_prev.pivot_table(index='ticker', columns='mes', values='valor', aggfunc='sum')
            .fillna(0)
            .rename(columns=meses_nomes_dict)
            if not df_prev.empty
            else pd.DataFrame()
        )
        for m in meses_ordem:
            if m not in pivot_prev.columns:
                pivot_prev[m] = 0.0
        totais_prev = pivot_prev[meses_ordem].sum(axis=0) if not pivot_prev.empty else pd.Series({m: 0.0 for m in meses_ordem})
        tot_prev_full = totais_prev.copy()
        tot_prev_full['Valor Mensal'] = float(totais_prev.sum()) / 12.0
        tot_prev_full['Valor Anual'] = float(totais_prev.sum())

        cresc_cells = [
            '<td style="padding: 9px 8px; text-align: center; font-weight: 700; color: #C9D1D9; font-size: 0.70rem; text-transform: uppercase; white-space: nowrap;">Crescimento</td>'
        ]
        for col in col_order:
            val_curr = float(totais_row[col] or 0.0)
            val_prev = float(tot_prev_full[col] or 0.0)
            border_l = " border-left: 1px solid rgba(255,255,255,0.08);" if col == 'Valor Anual' else ""
            pad_x = "8px" if col == 'Valor Anual' else "4px"

            if hide_values:
                badge_bg, badge_color, badge_txt = "rgba(255,255,255,0.06)", "#9E9E9E", "••••"
            elif val_prev > 0:
                pct = ((val_curr / val_prev) - 1.0) * 100.0
                badge_txt = format_growth_pct(pct, hide_values=False)
                if pct > 0:
                    badge_bg, badge_color = "rgba(0, 204, 150, 0.14)", "#00CC96"
                elif pct < 0:
                    badge_bg, badge_color = "rgba(239, 85, 59, 0.14)", "#EF553B"
                else:
                    badge_bg, badge_color = "rgba(255,255,255,0.06)", "#9E9E9E"
            else:
                badge_bg, badge_color, badge_txt = "rgba(255,255,255,0.06)", "#9E9E9E", "0,00%"

            cresc_cells.append(
                f'<td style="padding: 9px {pad_x}; text-align: right; white-space: nowrap;{border_l}">'
                f'<span style="display: inline-block; padding: 2px 5px; border-radius: 999px; background: {badge_bg}; color: {badge_color}; font-weight: 600; font-size: 0.68rem;">{badge_txt}</span>'
                f'</td>'
            )
        footer_rows.append(
            f'<tr style="background: rgba(255,255,255,0.03); border-top: 1px solid rgba(255,255,255,0.08);">{"".join(cresc_cells)}</tr>'
        )

        # 3. Linha VALOR MÉDIO acumulado
        media_cells = [
            '<td style="padding: 9px 8px; text-align: center; font-weight: 700; color: #C9D1D9; font-size: 0.70rem; text-transform: uppercase; white-space: nowrap;">Valor Médio</td>'
        ]
        mes_limite = int(now.month) if is_current_year else 12
        for i, _m in enumerate(meses_ordem):
            if i < mes_limite:
                media_mes = float(totais_row[meses_ordem[:i + 1]].sum()) / (i + 1)
                media_cells.append(
                    f'<td style="padding: 9px 5px; text-align: right; font-weight: 600; color: #00CC96; font-size: 0.75rem; white-space: nowrap;">{_fmt_hist_num(media_mes, hide_values=hide_values)}</td>'
                )
            else:
                media_cells.append(
                    '<td style="padding: 9px 5px; text-align: right; color: #6E7681; font-size: 0.75rem;">—</td>'
                )
        media_cells.append(
            '<td style="padding: 9px 8px; text-align: right; color: #6E7681; font-size: 0.75rem; border-left: 1px solid rgba(255,255,255,0.08);">—</td>'
        )
        footer_rows.append(
            f'<tr style="background: rgba(0, 204, 150, 0.06); border-top: 1px solid rgba(255,255,255,0.08);">{"".join(media_cells)}</tr>'
        )

    return (
        '<div style="border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; overflow: hidden; background: rgba(255,255,255,0.02); box-shadow: 0 4px 16px rgba(0,0,0,0.22); margin-top: 12px; margin-bottom: 12px;">'
        '<table style="width: 100%; border-collapse: collapse; margin: 0;">'
        '<thead>'
        f'<tr style="background: rgba(255,255,255,0.05); border-bottom: 1px solid rgba(255,255,255,0.10);">{"".join(header_cells)}</tr>'
        '</thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        f'<tfoot>{"".join(footer_rows)}</tfoot>'
        '</table>'
        '</div>'
    )

def obter_dados_consulta_comparativa(proventos_df, ano_a, mes_a, ano_b, mes_b):
    """
    Retorna os dados dos proventos comparativos entre dois períodos (ano_a/mes_a vs ano_b/mes_b).
    Retorno: (rows, total_a, total_b, total_diff)
    Onde rows é uma lista de dicts ordenados alfabeticamente pelo nome do ativo:
    [{'ticker': orig, 'display_ticker': disp, 'valor_a': val_a, 'valor_b': val_b, 'diferenca': val_b - val_a}]
    """
    if proventos_df.empty:
        return [], 0.0, 0.0, 0.0

    df_a = proventos_df[(proventos_df['ano'] == ano_a) & (proventos_df['mes'] == mes_a)]
    df_b = proventos_df[(proventos_df['ano'] == ano_b) & (proventos_df['mes'] == mes_b)]

    dict_a = df_a.groupby('ticker')['valor'].sum().to_dict() if not df_a.empty else {}
    dict_b = df_b.groupby('ticker')['valor'].sum().to_dict() if not df_b.empty else {}

    all_tickers = {t for t, v in dict_a.items() if v > 0} | {t for t, v in dict_b.items() if v > 0}

    sorted_tickers = sorted(list(all_tickers), key=lambda t: format_ticker_for_display(t))

    rows = []
    total_a = 0.0
    total_b = 0.0

    for t in sorted_tickers:
        val_a = float(dict_a.get(t, 0.0))
        val_b = float(dict_b.get(t, 0.0))
        total_a += val_a
        total_b += val_b
        rows.append({
            'ticker': t,
            'display_ticker': format_ticker_for_display(t),
            'valor_a': val_a,
            'valor_b': val_b,
            'diferenca': val_b - val_a
        })

    total_diff = total_b - total_a
    return rows, total_a, total_b, total_diff

def render_proventos_historico_view():
    render_top_header("🗓️ Histórico Mensal", "Detalhamento de proventos recebidos por ativo e ano.")
    
    # --- Bloco de Consulta Investidor10 ---
    col_bt1, col_bt2 = st.columns([2, 1])
    with col_bt2:
        last_sync = db.get_last_sync_log()
        sync_msg = "Ainda não sincronizado."
        if last_sync:
            sync_dt_obj = pd.to_datetime(last_sync['execution_time'])
            if sync_dt_obj.tzinfo is None:
                sync_dt_obj = sync_dt_obj.tz_localize('UTC')
            sync_dt_sp = sync_dt_obj.tz_convert('America/Sao_Paulo')
            sync_dt = sync_dt_sp.strftime('%d/%m/%Y às %H:%M')
            status_text = "sucesso" if last_sync['status'] == 'SUCCESS' else "com erro"
            sync_msg = f"Última sincronização diária: {sync_dt} ({status_text})"
        st.caption(f"☁️ {sync_msg}")

        if st.button("🔍 Proventos Futuros", key="btn_investidor10_consult", use_container_width=True):
            st.session_state.show_investidor10_results = True

    if st.session_state.get('show_investidor10_results'):
        with st.expander("📅 Proventos Provisionados (Rotina Diária)", expanded=True):
            prov_df = db.get_proventos_provisionados_calculados(st.session_state.user_id)
            if prov_df.empty:
                st.info("Nenhum provento provisionado futuro encontrado.")
            else:
                is_hidden = st.session_state.get('hide_values', False)
                st.markdown(
                    build_proventos_provisionados_table_html(prov_df, hide_values=is_hidden),
                    unsafe_allow_html=True,
                )
                col_f1, _ = st.columns([0.25, 0.75])
                with col_f1:
                    if st.button("Fechar Tabela", use_container_width=True):
                        st.session_state.show_investidor10_results = False
                        st.rerun()
        st.markdown("---")

    proventos_df = db.get_proventos(st.session_state.user_id)
    if proventos_df.empty:
        st.info("Nenhum dado de provento registrado.")
        return

    assets_df = db.get_all_assets(st.session_state.user_id)
    active_tickers = set(assets_df[assets_df['quantity'] > 0]['ticker'].unique()) if not assets_df.empty else set()
    
    meses_nomes_dict = {1: 'Janeiro', 2: 'Fevereiro', 3: 'Março', 4: 'Abril', 5: 'Maio', 6: 'Junho', 7: 'Julho', 8: 'Agosto', 9: 'Setembro', 10: 'Outubro', 11: 'Novembro', 12: 'Dezembro'}
    meses_ordem = list(meses_nomes_dict.values())
    meses_nums = list(meses_nomes_dict.keys())

    # ---- Dialogs ----
    @st.dialog("📊 Consulta Comparativa", dismissible=False)
    def dialog_consulta_comparativa(df_prov, anos_disp):
        st.markdown("Selecione ano e mês para comparar proventos")

        now_dt = pd.Timestamp.now()
        curr_year = now_dt.year
        prev_year = curr_year - 1
        curr_month_idx = now_dt.month - 1

        anos_opcoes = sorted(list(set(anos_disp + [curr_year, prev_year])), reverse=True) if anos_disp else [curr_year, prev_year]

        ano_a_idx = anos_opcoes.index(prev_year) if prev_year in anos_opcoes else 0
        ano_b_idx = anos_opcoes.index(curr_year) if curr_year in anos_opcoes else 0

        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown("##### 🔹 Lado A")
            ano_a = st.selectbox("Ano (A)", anos_opcoes, index=ano_a_idx, key="comp_sel_ano_a")
            mes_a_nome = st.selectbox("Mês (A)", meses_ordem, index=curr_month_idx, key="comp_sel_mes_a")
        with col_b:
            st.markdown("##### 🔸 Lado B")
            ano_b = st.selectbox("Ano (B)", anos_opcoes, index=ano_b_idx, key="comp_sel_ano_b")
            mes_b_nome = st.selectbox("Mês (B)", meses_ordem, index=curr_month_idx, key="comp_sel_mes_b")

        mes_a_num = {v: k for k, v in meses_nomes_dict.items()}[mes_a_nome]
        mes_b_num = {v: k for k, v in meses_nomes_dict.items()}[mes_b_nome]

        rows, total_a, total_b, total_diff = obter_dados_consulta_comparativa(df_prov, ano_a, mes_a_num, ano_b, mes_b_num)

        if not rows:
            st.info(f"Nenhum provento registrado em {mes_a_nome}/{ano_a} (Lado A) ou {mes_b_nome}/{ano_b} (Lado B).")
        else:
            is_hidden = st.session_state.get('hide_values', False)

            def fmt_val(v):
                if is_hidden:
                    return "R$ ••••••"
                return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

            html = []
            html.append('<div style="max-height: 380px; overflow-y: auto; border: 1px solid var(--border-color); border-radius: 8px; margin-top: 10px; margin-bottom: 15px;">')
            html.append('  <table class="custom-table" style="width: 100%; border-collapse: collapse; overflow: hidden;">')
            html.append('    <thead>')
            html.append('      <tr style="background-color: var(--table-header-bg); position: sticky; top: 0; z-index: 1;">')
            html.append('        <th style="padding: 10px 12px; font-size: 0.8rem; font-weight: 600; text-transform: uppercase; color: var(--text-secondary); text-align: center; border-bottom: 1px solid var(--border-color); background-color: var(--table-header-bg);">Ativo</th>')
            html.append(f'        <th style="padding: 10px 12px; font-size: 0.8rem; font-weight: 600; text-transform: uppercase; color: var(--text-secondary); text-align: right; border-bottom: 1px solid var(--border-color); background-color: var(--table-header-bg);">Lado A ({mes_a_nome[:3]}/{ano_a})</th>')
            html.append(f'        <th style="padding: 10px 12px; font-size: 0.8rem; font-weight: 600; text-transform: uppercase; color: var(--text-secondary); text-align: right; border-bottom: 1px solid var(--border-color); background-color: var(--table-header-bg);">Lado B ({mes_b_nome[:3]}/{ano_b})</th>')
            html.append('        <th style="padding: 10px 12px; font-size: 0.8rem; font-weight: 600; text-transform: uppercase; color: var(--text-secondary); text-align: right; border-bottom: 1px solid var(--border-color); background-color: var(--table-header-bg);">Diferença</th>')
            html.append('      </tr>')
            html.append('    </thead>')
            html.append('    <tbody>')

            for r in rows:
                diff_color = "color: #00CC96;" if r['diferenca'] >= 0 else "color: #EF553B;"
                html.append('      <tr style="background-color: var(--bg-card);">')
                html.append(f'        <td style="padding: 10px 12px; border-bottom: 1px solid var(--border-color); text-align: center; font-weight: bold; color: var(--text-primary); font-family: monospace;">{r["display_ticker"]}</td>')
                html.append(f'        <td style="padding: 10px 12px; border-bottom: 1px solid var(--border-color); text-align: right; color: var(--text-primary);">{fmt_val(r["valor_a"])}</td>')
                html.append(f'        <td style="padding: 10px 12px; border-bottom: 1px solid var(--border-color); text-align: right; color: var(--text-primary);">{fmt_val(r["valor_b"])}</td>')
                diff_str = fmt_val(r['diferenca']) if not is_hidden else "R$ ••••••"
                html.append(f'        <td style="padding: 10px 12px; border-bottom: 1px solid var(--border-color); text-align: right; font-weight: 500; {diff_color}">{diff_str}</td>')
                html.append('      </tr>')

            diff_tot_color = "color: #00CC96;" if total_diff >= 0 else "color: #EF553B;"
            html.append('      <tr style="font-weight: bold; background-color: var(--table-header-bg); position: sticky; bottom: 0;">')
            html.append('        <td style="padding: 12px; border-top: 2px solid var(--border-color); text-align: center; color: var(--text-primary); font-size: 0.8rem; text-transform: uppercase; background-color: var(--table-header-bg);">TOTAL</td>')
            html.append(f'        <td style="padding: 12px; border-top: 2px solid var(--border-color); text-align: right; color: var(--text-primary); background-color: var(--table-header-bg);">{fmt_val(total_a)}</td>')
            html.append(f'        <td style="padding: 12px; border-top: 2px solid var(--border-color); text-align: right; color: var(--text-primary); background-color: var(--table-header-bg);">{fmt_val(total_b)}</td>')
            diff_tot_str = fmt_val(total_diff) if not is_hidden else "R$ ••••••"
            html.append(f'        <td style="padding: 12px; border-top: 2px solid var(--border-color); text-align: right; {diff_tot_color} background-color: var(--table-header-bg);">{diff_tot_str}</td>')
            html.append('      </tr>')

            html.append('    </tbody>')
            html.append('  </table>')
            html.append('</div>')

            st.write('\n'.join(html), unsafe_allow_html=True)

        st.markdown("")
        if st.button("❌ Fechar", key="btn_close_consulta_comparativa", use_container_width=True):
            st.session_state.show_consulta_comparativa = False
            st.rerun()

    @st.dialog("✏️ Editar Provento", dismissible=False)
    def dialog_editar_provento(ano, ticker, df_prov):
        st.markdown(f"**Ativo:** `{format_ticker_for_display(ticker)}`  |  **Ano:** `{ano}`")
        st.markdown("---")
        mes_key, val_id_key, prev_mes_key = f"me_{ano}_{ticker}", f"vi_{ano}_{ticker}", f"pm_{ano}_{ticker}"
        if val_id_key not in st.session_state: st.session_state[val_id_key] = 0
        col_m, col_v = st.columns(2)
        with col_m:
            selected_mes_nome = st.selectbox("Mês", meses_ordem, key=mes_key)
            
        if prev_mes_key not in st.session_state: st.session_state[prev_mes_key] = selected_mes_nome
        elif st.session_state[prev_mes_key] != selected_mes_nome:
            st.session_state[val_id_key] += 1
            st.session_state[prev_mes_key] = selected_mes_nome
        selected_mes_num = {v: k for k, v in meses_nomes_dict.items()}[selected_mes_nome]
        current_val = df_prov[(df_prov['ano'] == ano) & (df_prov['ticker'] == ticker) & (df_prov['mes'] == selected_mes_num)]
        default_val = float(current_val['valor'].iloc[0]) if not current_val.empty else 0.0
        dynamic_val_key = f"ve_{ano}_{ticker}_{st.session_state[val_id_key]}"
        
        with col_v:
            novo_valor = st.number_input("Valor Recebido (R$)", min_value=0.0, format="%.2f", value=default_val, key=dynamic_val_key)
        
        def clear_state():
            for k in [mes_key, prev_mes_key, val_id_key, 'editing_provento']:
                if k in st.session_state: del st.session_state[k]
            for k in list(st.session_state.keys()):
                if k.startswith(f"ve_{ano}_{ticker}_"): del st.session_state[k]

        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("💾 Salvar", use_container_width=True):
                db.save_provento(ano, selected_mes_num, ticker, novo_valor, st.session_state.user_id)
                st.session_state.refresh_id += 1
                clear_state(); st.rerun()
        with c2:
            if st.button("🗑️ Excluir", use_container_width=True):
                st.session_state.confirming_delete_provento = {'ano': ano, 'ticker': ticker}
                clear_state(); st.rerun()
        with c3:
            if st.button("Cancelar", use_container_width=True):
                clear_state(); st.rerun()

    @st.dialog("⚠️ Confirmar Exclusão", dismissible=False)
    def dialog_confirmar_exclusao_provento(ano, ticker):
        st.warning("Tem certeza que deseja excluir este ativo da tabela dos proventos deste ano?")
        c_yes, c_no = st.columns(2)
        with c_yes:
            if st.button("Sim, confirmar", type="primary", use_container_width=True):
                db.delete_proventos_ativo_ano(ano, ticker, st.session_state.user_id)
                st.session_state.refresh_id += 1
                if 'confirming_delete_provento' in st.session_state: del st.session_state['confirming_delete_provento']
                st.rerun()
        with c_no:
            if st.button("Não, cancelar", use_container_width=True):
                if 'confirming_delete_provento' in st.session_state: del st.session_state['confirming_delete_provento']
                st.rerun()

    @st.dialog("➕ Adicionar Ativo", dismissible=False)
    def dialog_adicionar_ativo(ano):
        st.markdown(f"**Ano:** `{ano}`")
        ticker_novo = st.text_input("Código do Ativo").upper().strip()
        c_add, c_cancel = st.columns(2)
        with c_add:
            if st.button("✅ Adicionar", type="primary", use_container_width=True):
                if ticker_novo:
                    if len(ticker_novo) >= 4 and "." not in ticker_novo and ticker_novo not in ['BTC', 'ETH', 'SOL', 'USDT', 'USDC']:
                        ticker_novo += ".SA"
                    for m in meses_nums: db.save_provento(ano, m, ticker_novo, 0.0, st.session_state.user_id)
                    st.session_state.refresh_id += 1
                    if 'editing_provento' in st.session_state: del st.session_state['editing_provento']
                    st.rerun()
                else:
                    st.warning("Informe o código do ativo.")
        with c_cancel:
            if st.button("Cancelar", use_container_width=True):
                if 'editing_provento' in st.session_state: del st.session_state['editing_provento']
                st.rerun()

    # ---- Trigger Popups (mutuamente exclusivos para evitar colisão de st.dialog) ----
    if st.session_state.get('show_consulta_comparativa'):
        anos_disp = sorted([int(a) for a in proventos_df['ano'].unique()], reverse=True)
        dialog_consulta_comparativa(proventos_df, anos_disp)
    elif st.session_state.get('confirming_delete_provento'):
        c_data = st.session_state['confirming_delete_provento']
        dialog_confirmar_exclusao_provento(c_data['ano'], c_data['ticker'])
    elif st.session_state.get('editing_provento'):
        edit_data = st.session_state['editing_provento']
        if edit_data['ticker'] == '__NOVO__': dialog_adicionar_ativo(edit_data['ano'])
        else: dialog_editar_provento(edit_data['ano'], edit_data['ticker'], proventos_df)

    # ---- Main Table Logic ----
    # Seleção de Ano (Reduzida para ~10%)
    anos_disponiveis = sorted([int(a) for a in proventos_df['ano'].unique()], reverse=True)
    col_sel, col_empty = st.columns([0.10, 0.90])
    with col_sel:
        ano = st.selectbox("Selecione o Ano", anos_disponiveis, key="sel_ano_detalhe")
    
    def format_provento(val):
        if st.session_state.get('hide_values', False): return "••••••"
        return f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if not pd.isna(val) and val != 0 else "0,00"

    df_ano = proventos_df[proventos_df['ano'] == ano]
    pivot_df = df_ano.pivot_table(index='ticker', columns='mes', values='valor', aggfunc='sum').fillna(0)
    pivot_df = pivot_df.rename(columns=meses_nomes_dict)
    for mes in meses_ordem:
        if mes not in pivot_df.columns: pivot_df[mes] = 0.0
    pivot_df = pivot_df[meses_ordem].sort_index()
    pivot_df['Valor Anual'] = pivot_df.sum(axis=1)
    pivot_df['Valor Mensal'] = pivot_df['Valor Anual'] / 12
    col_order = meses_ordem + ['Valor Anual']
    pivot_df = pivot_df[meses_ordem + ['Valor Mensal', 'Valor Anual']]
    totais_row = pivot_df.sum(axis=0)
    
    display_df = pivot_df.reset_index()
    display_df['OriginalTicker'] = display_df['ticker']

    now = pd.Timestamp.now()
    is_hidden = st.session_state.get('hide_values', False)
    st.markdown(
        build_historico_mensal_table_html(
            pivot_df=pivot_df,
            totais_row=totais_row,
            active_tickers=active_tickers,
            ano=ano,
            anos_disponiveis=anos_disponiveis,
            proventos_df=proventos_df,
            hide_values=is_hidden,
            now_dt=now,
        ),
        unsafe_allow_html=True,
    )
    
    # Controles de Adição, Consulta Comparativa e Edição
    st.markdown("")
    col_add, col_edit = st.columns([1, 1])
    with col_add:
        if ano == now.year:
            if st.button("➕ Adicionar Ativo", key=f"add_ativo_{ano}", use_container_width=True):
                st.session_state.editing_provento = {'ano': ano, 'ticker': '__NOVO__'}
                st.rerun()
        if st.button("📊 Consulta Comparativa", key=f"btn_consulta_comparativa_{ano}", use_container_width=True):
            st.session_state.show_consulta_comparativa = True
            st.rerun()

    with col_edit:
        available_tickers = sorted(display_df['OriginalTicker'].unique())
        ticker_options = ["✏️ Selecionar Ativo para Editar/Excluir..."] + [f"{format_ticker_for_display(t)}" for t in available_tickers]
        sel_counter = st.session_state.get('proventos_edit_sel_counter', 0)
        sel_key = f"sel_edit_ticker_{ano}_{sel_counter}"
        selected_option = st.selectbox("Editar Ativo", ticker_options, label_visibility="collapsed", key=sel_key)
        if selected_option != "✏️ Selecionar Ativo para Editar/Excluir...":
            sel_idx = ticker_options.index(selected_option) - 1
            original_ticker = available_tickers[sel_idx]
            st.session_state.editing_provento = {'ano': ano, 'ticker': original_ticker}
            st.session_state.proventos_edit_sel_counter = sel_counter + 1
            st.rerun()
            
    st.markdown("---")
    st.markdown("""
        <div style="font-size: 0.85rem; color: var(--text-secondary); line-height: 1.6; margin-top: 10px;">
            💡 <b>Legenda:</b><br>
            • <b>Crescimento:</b> % de crescimento comparado com o mesmo mês do ano anterior.<br>
            • <b>Valor Médio:</b> valor médio acumulado até o mês atual.<br>
            • <b style="color: #EF553B;">Ativos em vermelho:</b> foram vendidos e serão tratados como dados históricos.<br>
            • <b style="color: #FFA726;">Valores em laranja:</b> são dados referentes ao mês corrente.
        </div>
    """, unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)
