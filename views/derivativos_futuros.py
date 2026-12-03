# pyrefly: ignore[missing-import]
from datetime import datetime
import pandas as pd
import streamlit as st  # type: ignore

import db
import services as svc
import opcoes_net_service as ons
from utils.formatters import format_brl, format_ticker_for_display


def _fmt_int_br(val: int) -> str:
    return f"{int(val):,}".replace(",", ".")


def _fmt_pct_br(val: float, signed: bool = False) -> str:
    fmt = f"{val:+.2f}%" if signed else f"{val:.2f}%"
    return fmt.replace(".", ",")


def _fmt_delta_br(val: float, source: str) -> str:
    s = f"{val:.3f}".replace(".", ",")
    return f"{s}*" if source != "opcoes.net" else s


def render_derivativos_futuros_tab():
    """
    Renderiza a aba 'Derivativos Futuros' (Scanner de PUTs cobertas — Cash-Secured PUTs)
    usando as ações ativas da carteira do investidor e dados autenticados do opcoes.net.br.
    """
    user_id = st.session_state.get("user_id")
    is_hidden = st.session_state.get("hide_values", False)

    # 1. Busca as ações ativas (asset_type == 'Ações' e quantity > 0) do investidor
    assets_df = db.get_all_assets(user_id)
    if assets_df.empty:
        st.info("Nenhuma ação ativa encontrada na carteira para simulação de derivativos futuros.")
        return

    acoes_df = assets_df[
        (assets_df["asset_type"] == "Ações") & (assets_df["quantity"] > 1e-5)
    ].copy()

    if acoes_df.empty:
        st.info("Nenhuma ação ativa (tipo 'Ações' com quantidade positiva) encontrada na carteira.")
        return

    raw_tickers_sa = sorted(acoes_df["ticker"].dropna().unique().tolist())
    clean_tickers = sorted({format_ticker_for_display(t).strip().upper() for t in raw_tickers_sa})

    today_sp = ons.get_sao_paulo_today()
    next_exps = ons.get_next_monthly_expirations(reference_date=today_sp, count=2)
    exps_str = " e ".join(e.strftime("%d/%m/%Y") for e in next_exps)

    st.markdown(
        f"""
        <div style='background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.08);
                    border-radius: 10px; padding: 12px 16px; margin-bottom: 16px;'>
            <div style='font-size: 0.95rem; color: #E0E0E0;'>
                <b>🎯 Scanner de PUTs Cobertas (Cash-Secured PUT)</b> —
                Ações ativas monitoradas (<b>{len(clean_tickers)}</b>):
                <span style='color: #00CC96;'>{", ".join(clean_tickers)}</span>
            </div>
            <div style='font-size: 0.85rem; color: #9E9E9E; margin-top: 4px;'>
                Próximos vencimentos mensais B3 (3ª sexta-feira útil de São Paulo): <b>{exps_str}</b>.
                Traz apenas a opção PUT OTM mais próxima do limite de Delta configurado, com lotes múltiplos de 100.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 2. Painel de Parâmetros e Ação
    c_cap, c_delta, c_liq, c_btn = st.columns([1.4, 1.1, 1.1, 1.2], vertical_alignment="bottom")
    with c_cap:
        capital_disponivel = st.number_input(
            "💰 Capital Disponível (R$)",
            min_value=1000.0,
            max_value=10000000.0,
            value=float(st.session_state.get("dfut_capital", 30000.0)),
            step=1000.0,
            format="%.2f",
            key="dfut_capital",
            help="Capital reservado para garantia/cobertura da venda de PUT. Alterar recalcula a tabela instantaneamente.",
        )
    with c_delta:
        max_delta = st.number_input(
            "🎯 Delta Máximo (|Delta|)",
            min_value=0.05,
            max_value=0.50,
            value=float(st.session_state.get("dfut_max_delta", 0.15)),
            step=0.01,
            format="%.2f",
            key="dfut_max_delta",
            help="Probabilidade máxima aproximada de exercício (ex.: 0,15 = Delta até -0,15).",
        )
    with c_liq:
        min_negocios = st.number_input(
            "💧 Mín. de Negócios",
            min_value=0,
            max_value=100,
            value=int(st.session_state.get("dfut_min_negocios", 1)),
            step=1,
            key="dfut_min_negocios",
            help="Filtra opções com baixa liquidez (mínimo de negócios no último pregão negociado).",
        )
    with c_btn:
        consultar_clicked = st.button(
            "🔍 Consultar Opções",
            type="primary",
            use_container_width=True,
            key="btn_consultar_derivativos_futuros",
        )

    # 3. Execução da consulta sob demanda (pausa de 2s por ativo, 1 requisição multi-vencimento)
    if consultar_clicked:
        progress_bar = st.progress(0, text="Obtendo cotações atuais das ações da carteira...")
        status_placeholder = st.empty()

        # Reaproveita o serviço de preços do ControlValue para as cotações spot
        tickers_yf = [f"{t}.SA" if "." not in t else t for t in clean_tickers]
        prices_map = svc.fetch_current_prices(tickers_yf, st.session_state.get("refresh_id", 0))
        spots = {
            format_ticker_for_display(k).strip().upper(): float(v)
            for k, v in prices_map.items()
            if v and float(v) > 0
        }

        def _on_progress(current_idx: int, total_items: int, current_ticker: str):
            if total_items <= 0:
                return
            pct = min(int((current_idx / total_items) * 100), 100)
            if current_idx < total_items:
                progress_bar.progress(
                    pct,
                    text=f"Consultando {current_ticker} no opcoes.net.br ({current_idx + 1}/{total_items})...",
                )
            else:
                progress_bar.progress(100, text="Consulta finalizada!")

        snapshot = ons.scan_portfolio_puts(
            tickers=clean_tickers,
            spots=spots,
            expirations=next_exps,
            pause_seconds=ons.DEFAULT_ASSET_PAUSE_SECONDS,
            progress_callback=_on_progress,
        )
        progress_bar.empty()
        status_placeholder.empty()

        st.session_state["derivativos_futuros_snapshot"] = snapshot
        if snapshot.get("errors"):
            st.warning(
                f"Consulta concluída com avisos em {len(snapshot['errors'])} ativo(s): "
                + ", ".join(snapshot["errors"])
            )
        elif not snapshot.get("logged_in"):
            st.warning(f"⚠️ {snapshot.get('auth_message', 'Consulta realizada sem login no opcoes.net.br.')}")
        else:
            st.success(f"✅ Cotações e gregas atualizadas com sucesso para {len(clean_tickers)} ações!")

    snapshot = st.session_state.get("derivativos_futuros_snapshot")
    if not snapshot:
        st.info(
            "👆 Clique em **🔍 Consultar Opções** para buscar as PUTs disponíveis no **opcoes.net.br** "
            f"(leva cerca de ~{max(len(clean_tickers) * 2, 5)} segundos com intervalo de 2s por ativo)."
        )
        return

    # 4. Recálculo instantâneo a partir do snapshot em sessão
    ref_dt = datetime.strptime(snapshot["reference_date"], "%Y-%m-%d").date()
    expirations_iso = snapshot["expirations"]

    best_by_expiry = ons.select_best_puts(
        raw_puts=snapshot["raw_puts"],
        expirations=expirations_iso,
        capital=float(capital_disponivel),
        max_abs_delta=float(max_delta),
        min_negocios=int(min_negocios),
        only_recent=True,
        reference_date=ref_dt,
    )

    # 5. Cards de resumo executivo
    m_cols = st.columns(4)
    for i, exp_iso in enumerate(expirations_iso[:2]):
        exp_dt = datetime.strptime(exp_iso, "%Y-%m-%d").date()
        rows_exp = best_by_expiry.get(exp_iso, [])
        if rows_exp:
            top = rows_exp[0]
            prem_fmt = "R$ ••••••" if is_hidden else format_brl(top["premio"])
            val_text = f"{top['opcao']} · {prem_fmt}"
            sub_text = f"{top['ativo']} | Retorno {_fmt_pct_br(top['retorno_pct'])} | Δ {_fmt_delta_br(top['delta'], top['delta_source'])}"
        else:
            val_text = "—"
            sub_text = "Nenhuma PUT no filtro"
        with m_cols[i]:
            st.markdown(
                f"""
                <div class="metric-card">
                    <div class="metric-title">Melhor Prêmio ({exp_dt.strftime('%d/%m/%Y')})</div>
                    <div class="metric-value" style="font-size: 1.15rem; color: #00CC96;">{val_text}</div>
                    <div style="font-size: 0.78rem; color: #A0A0A0; margin-top: 4px;">{sub_text}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with m_cols[2]:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-title">Ações Monitoradas</div>
                <div class="metric-value" style="font-size: 1.15rem;">{len(snapshot.get('tickers', []))} ativos</div>
                <div style="font-size: 0.78rem; color: #A0A0A0; margin-top: 4px;">
                    Delta máx: -{f"{max_delta:.2f}".replace(".", ",")} | Mín. neg: {min_negocios}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with m_cols[3]:
        auth_badge = "🟢 Autenticado" if snapshot.get("logged_in") else "🟡 Black-Scholes"
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-title">Última Consulta</div>
                <div class="metric-value" style="font-size: 1.05rem;">{snapshot.get('fetched_at', '-')}</div>
                <div style="font-size: 0.78rem; color: #A0A0A0; margin-top: 4px;">{auth_badge} (opcoes.net.br)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='margin-top: 18px;'></div>", unsafe_allow_html=True)

    # 6. Renderização das duas tabelas (uma por vencimento)
    used_bs_fallback = False

    for exp_iso in expirations_iso:
        exp_dt = datetime.strptime(exp_iso, "%Y-%m-%d").date()
        dias_corridos = (exp_dt - ref_dt).days
        rows_exp = best_by_expiry.get(exp_iso, [])

        st.markdown(
            f"<h4 style='margin-top: 12px; margin-bottom: 8px;'>📅 Vencimento {exp_dt.strftime('%d/%m/%Y')} "
            f"<span style='font-size: 0.9rem; color: #9E9E9E; font-weight: normal;'>({dias_corridos} dias corridos)</span></h4>",
            unsafe_allow_html=True,
        )

        if not rows_exp:
            st.warning(
                f"Nenhuma opção PUT encontrada para o vencimento **{exp_dt.strftime('%d/%m/%Y')}** "
                "com os filtros atuais (tente reduzir o Mín. de Negócios ou aumentar o Delta Máximo)."
            )
            continue

        table_records = []
        for r in rows_exp:
            if r["delta_source"] != "opcoes.net":
                used_bs_fallback = True
            table_records.append({
                "Ativo": r["ativo"],
                "Spot": "R$ ••••••" if is_hidden else format_brl(r["spot"]),
                "Ticker da Opção": r["opcao"],
                "Strike": "R$ ••••••" if is_hidden else format_brl(r["strike"]),
                "Dist. Spot": _fmt_pct_br(r["dist_pct"], signed=True),
                "Valor da Opção": "R$ ••••••" if is_hidden else format_brl(r["ultimo"]),
                "Delta": _fmt_delta_br(r["delta"], r["delta_source"]),
                "Qtd Opções": "••••••" if is_hidden else _fmt_int_br(r["qtd"]),
                "Capital Alocado": "R$ ••••••" if is_hidden else format_brl(r["capital_alocado"]),
                "Prêmio Estimado": "R$ ••••••" if is_hidden else format_brl(r["premio"]),
                "Retorno (%)": "••••••" if is_hidden else _fmt_pct_br(r["retorno_pct"]),
                "Negócios (Últ. Data)": f"{r['negocios']} ({r['data_ult']})" if r["data_ult"] else str(r["negocios"]),
            })

        df_view = pd.DataFrame(table_records)

        def _highlight_premio(val):
            return "color: #00CC96; font-weight: bold;"

        def _highlight_ticker(val):
            return "color: #63B3ED; font-weight: bold;"

        styled = (
            df_view.style
            .map(_highlight_ticker, subset=["Ticker da Opção"])
            .map(_highlight_premio, subset=["Prêmio Estimado", "Retorno (%)"])
            .set_properties(**{"text-align": "center"})
        )

        col_cfg = {}
        for col_name in df_view.columns:
            try:
                col_cfg[col_name] = st.column_config.Column(alignment="center")
            except (TypeError, AttributeError, Exception):
                col_cfg[col_name] = st.column_config.Column()

        st.dataframe(
            styled,
            use_container_width=True,
            hide_index=True,
            column_config=col_cfg,
            key=f"dfut_table_{exp_iso}_{int(capital_disponivel)}_{int(max_delta*100)}_{min_negocios}",
        )

        found_tickers = {r["ativo"] for r in rows_exp}
        missing_tickers = [t for t in snapshot.get("tickers", []) if t not in found_tickers]
        if missing_tickers:
            st.caption(
                f"ℹ️ Sem opção PUT enquadrada nos filtros atuais para este vencimento: **{', '.join(missing_tickers)}**."
            )

    if used_bs_fallback:
        st.caption(
            "\\* Delta estimado via modelo Black-Scholes porque o portal retornou o campo Delta em branco para aquele contrato específico."
        )
