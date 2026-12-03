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
    return f"{s}*" if source == "BS*" else s


def render_derivativos_futuros_tab():
    """
    Renderiza a aba 'Derivativos Futuros' permitindo selecionar ativos da carteira
    (ou digitar novos códigos válidos da B3) e escolher quais vencimentos futuros consultar.
    """
    user_id = st.session_state.get("user_id")
    is_hidden = st.session_state.get("hide_values", False)

    # 1. Busca as ações ativas (asset_type == 'Ações' e quantity > 0) do investidor para popular o combo
    assets_df = db.get_all_assets(user_id)
    portfolio_tickers: list[str] = []
    if not assets_df.empty:
        acoes_df = assets_df[
            (assets_df["asset_type"] == "Ações") & (assets_df["quantity"] > 1e-5)
        ]
        if not acoes_df.empty:
            raw_tickers_sa = acoes_df["ticker"].dropna().unique().tolist()
            portfolio_tickers = sorted({format_ticker_for_display(t).strip().upper() for t in raw_tickers_sa})

    today_sp = ons.get_sao_paulo_today()
    available_exps = ons.get_next_monthly_expirations(reference_date=today_sp, count=6)
    exp_label_to_date = {e.strftime("%d/%m/%Y"): e for e in available_exps}
    exp_labels = list(exp_label_to_date.keys())

    # 2. Filtros de Ativos (com inclusão de novos códigos) e Vencimentos Futuros
    col_ativos, col_venc = st.columns([2.2, 1.4])
    with col_ativos:
        selected_raw_tickers = st.multiselect(
            "📌 Ativos",
            options=portfolio_tickers,
            default=[],
            accept_new_options=True,
            placeholder="Selecione ativos da carteira ou digite um novo código (ex: MGLU3)",
            key="dfut_selected_tickers",
            help="Escolha um ou mais ativos da sua carteira ou digite qualquer código válido da B3 e pressione Enter.",
        )
    with col_venc:
        selected_exp_labels = st.multiselect(
            "📅 Vencimentos Futuros",
            options=exp_labels,
            default=exp_labels[:2],
            placeholder="Selecione um ou mais vencimentos",
            key="dfut_selected_expirations",
            help="Selecione quais próximos vencimentos mensais da B3 deseja consultar (3ª sexta-feira útil).",
        )

    selected_exp_dates = sorted(
        [exp_label_to_date[lbl] for lbl in selected_exp_labels if lbl in exp_label_to_date]
    )

    # 3. Painel de Parâmetros e Ação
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

    # 4. Execução da consulta sob demanda apenas para os ativos e vencimentos escolhidos
    if consultar_clicked:
        valid_tickers, invalid_tickers = ons.normalize_and_validate_tickers(selected_raw_tickers)
        if invalid_tickers:
            st.warning(
                f"Código(s) de ativo inválido(s) ignorado(s): **{', '.join(invalid_tickers)}**. "
                "Informe códigos válidos da B3 (ex.: BBAS3, MGLU3, KLBN11)."
            )

        if not valid_tickers:
            st.warning("Selecione pelo menos um ativo da carteira ou digite um código válido para consultar.")
            return

        if not selected_exp_dates:
            st.warning("Selecione pelo menos um vencimento futuro para consultar.")
            return

        progress_bar = st.progress(0, text="Obtendo cotações atuais dos ativos selecionados...")

        tickers_yf = [f"{t}.SA" if "." not in t else t for t in valid_tickers]
        prices_map = svc.fetch_current_prices(tickers_yf, st.session_state.get("refresh_id", 0))
        spots = {
            format_ticker_for_display(k).strip().upper(): float(v)
            for k, v in prices_map.items()
            if v and float(v) > 0
        }

        def _on_progress(current_idx: int, total_items: int, current_ticker: str):
            if total_items <= 0:
                return
            if current_ticker == "B3 Intraday (~15 min)":
                progress_bar.progress(90, text="Atualizando cotações intraday na B3 (~15 min)...")
                return
            pct = min(int((current_idx / max(total_items, 1)) * 85), 85)
            if current_idx < total_items:
                progress_bar.progress(
                    pct,
                    text=f"Consultando grade de {current_ticker} no opcoes.net.br ({current_idx + 1}/{total_items})...",
                )
            else:
                progress_bar.progress(100, text="Consulta finalizada!")

        snapshot = ons.scan_portfolio_puts(
            tickers=valid_tickers,
            spots=spots,
            expirations=selected_exp_dates,
            pause_seconds=ons.DEFAULT_ASSET_PAUSE_SECONDS,
            progress_callback=_on_progress,
            enrich_b3_intraday=True,
        )
        progress_bar.empty()

        st.session_state["derivativos_futuros_snapshot"] = snapshot
        b3_cnt = int(snapshot.get("b3_updated_count") or 0)
        if snapshot.get("errors"):
            st.warning(
                f"Consulta concluída com avisos em {len(snapshot['errors'])} ativo(s): "
                + ", ".join(snapshot["errors"])
            )
        elif not snapshot.get("logged_in") and b3_cnt == 0:
            st.warning(f"⚠️ {snapshot.get('auth_message', 'Consulta realizada sem login no opcoes.net.br.')}")
        else:
            label_qtd = "1 ativo" if len(valid_tickers) == 1 else f"{len(valid_tickers)} ativos"
            if b3_cnt > 0:
                st.success(f"✅ Cotações intraday da B3 (~15 min) atualizadas para {label_qtd} ({b3_cnt} contratos negociados hoje)!")
            else:
                st.success(f"✅ Cotações de fechamento atualizadas para {label_qtd}!")

    snapshot = st.session_state.get("derivativos_futuros_snapshot")
    if not snapshot:
        return

    # 5. Recálculo instantâneo a partir do snapshot em sessão
    ref_dt = datetime.strptime(snapshot["reference_date"], "%Y-%m-%d").date()
    selected_exp_isos = {e.isoformat() for e in selected_exp_dates}
    expirations_iso = [e for e in snapshot["expirations"] if e in selected_exp_isos] or snapshot["expirations"]

    best_by_expiry = ons.select_best_puts(
        raw_puts=snapshot["raw_puts"],
        expirations=expirations_iso,
        capital=float(capital_disponivel),
        max_abs_delta=float(max_delta),
        min_negocios=int(min_negocios),
        only_recent=True,
        reference_date=ref_dt,
    )

    # 6. Cards de resumo executivo (adaptado ao número de vencimentos exibidos)
    exp_cards_to_show = expirations_iso[:2]
    m_cols = st.columns(len(exp_cards_to_show) + 2)
    for i, exp_iso in enumerate(exp_cards_to_show):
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

    qtd_ativos_snap = len(snapshot.get("tickers", []))
    ativos_label = "1 ativo" if qtd_ativos_snap == 1 else f"{qtd_ativos_snap} ativos"
    with m_cols[len(exp_cards_to_show)]:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-title">Ativos Consultados</div>
                <div class="metric-value" style="font-size: 1.15rem;">{ativos_label}</div>
                <div style="font-size: 0.78rem; color: #A0A0A0; margin-top: 4px;">
                    Delta máx: -{f"{max_delta:.2f}".replace(".", ",")} | Mín. neg: {min_negocios}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with m_cols[len(exp_cards_to_show) + 1]:
        b3_cnt = int(snapshot.get("b3_updated_count") or 0)
        if b3_cnt > 0:
            source_badge = "🟢 B3 Intraday (~15 min)"
        elif snapshot.get("logged_in"):
            source_badge = "⚪ Fechamento (opcoes.net.br)"
        else:
            source_badge = "🟡 Fechamento (Black-Scholes)"
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-title">Última Consulta</div>
                <div class="metric-value" style="font-size: 1.05rem;">{snapshot.get('fetched_at', '-')}</div>
                <div style="font-size: 0.78rem; color: #A0A0A0; margin-top: 4px;">{source_badge}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='margin-top: 18px;'></div>", unsafe_allow_html=True)

    # 7. Renderização das tabelas (uma por vencimento selecionado)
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
            if r["delta_source"] == "BS*":
                used_bs_fallback = True
            fonte_label = "🟢 B3 (~15m)" if r.get("quote_source") == "B3 Intraday" else "⚪ Fechamento"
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
                "Fonte": fonte_label,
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

    st.caption(
        "🟢 **B3 (~15m):** cotação intraday oficial da B3 (atraso padrão de ~15 min) com Delta recalculado pelo spot e prêmio do dia. "
        "⚪ **Fechamento:** contrato sem negócio registrado hoje na B3 (exibindo último fechamento do opcoes.net.br)."
    )
    if used_bs_fallback:
        st.caption(
            "\\* Delta estimado via modelo Black-Scholes porque o portal retornou o campo Delta em branco para aquele contrato específico."
        )
