# pyrefly: ignore[missing-import]
from datetime import datetime
import streamlit as st  # type: ignore

import db
import services as svc
import opcoes_net_service as ons
from utils.formatters import escape_html, format_brl, format_ticker_for_display


def _fmt_int_br(val: int) -> str:
    return f"{int(val):,}".replace(",", ".")


def _fmt_pct_br(val: float, signed: bool = False) -> str:
    fmt = f"{val:+.2f}%" if signed else f"{val:.2f}%"
    return fmt.replace(".", ",")


def _fmt_delta_br(val: float, source: str, signed: bool = False) -> str:
    s = f"{val:+.3f}" if signed else f"{val:.3f}"
    s = s.replace(".", ",")
    return f"{s}*" if source == "BS*" else s


def build_derivativos_futuros_table_html(
    rows_exp: list[dict],
    option_type: str = "PUT",
    hide_values: bool = False,
    max_visible_rows: int = 10,
) -> str:
    """
    Constrói a tabela HTML dark-card (padrão visual Meus Ativos / Minhas Operações)
    para a aba 'Derivativos Futuros', suportando estratégias de PUT e CALL,
    sem scroll lateral, com scroll vertical opcional e cabeçalho/rodapé fixos.
    """
    opt_type = str(option_type or "PUT").strip().upper()
    is_call = opt_type == "CALL"
    rows_html = []

    total_posicao = 0.0
    total_premio = 0.0
    best_premio = 0.0
    best_retorno = 0.0

    for idx, r in enumerate(rows_exp):
        ativo_str = escape_html(str(r.get("ativo", "") or ""))
        opcao_str = escape_html(str(r.get("opcao", "") or ""))
        spot_val = float(r.get("spot", 0.0) or 0.0)
        avg_price = float(r.get("avg_price", 0.0) or 0.0)
        strike_val = float(r.get("strike", 0.0) or 0.0)
        dist_val = float(r.get("dist_pct", 0.0) or 0.0)
        ultimo_val = float(r.get("ultimo", 0.0) or 0.0)
        delta_val = float(r.get("delta", 0.0) or 0.0)
        delta_src = str(r.get("delta_source", "") or "")
        qtd_val = int(r.get("qtd", 0) or 0)
        qtd_carteira = int(r.get("qtd_carteira", qtd_val) or 0)
        cap_val = float(r.get("valor_posicao", r.get("capital_alocado", 0.0)) or 0.0)
        premio_val = float(r.get("premio", 0.0) or 0.0)
        retorno_val = float(r.get("retorno_pct", 0.0) or 0.0)
        negocios_val = int(r.get("negocios", 0) or 0)
        data_ult = str(r.get("data_ult", "") or "")
        quote_source = str(r.get("quote_source", "Fechamento") or "Fechamento")

        total_posicao += cap_val
        total_premio += premio_val
        if idx == 0 or premio_val > best_premio:
            best_premio = premio_val
            best_retorno = retorno_val

        if hide_values:
            spot_fmt = avg_fmt = strike_fmt = ultimo_fmt = cap_fmt = prem_fmt = "R$ ••••••"
            qtd_fmt = ret_fmt = "••••••"
        else:
            spot_fmt = format_brl(spot_val)
            avg_fmt = format_brl(avg_price) if avg_price > 0 else "—"
            strike_fmt = format_brl(strike_val)
            ultimo_fmt = format_brl(ultimo_val)
            qtd_fmt = _fmt_int_br(qtd_val)
            cap_fmt = format_brl(cap_val)
            prem_fmt = format_brl(premio_val)
            ret_fmt = _fmt_pct_br(retorno_val)

        dist_fmt = escape_html(_fmt_pct_br(dist_val, signed=True))
        delta_fmt = escape_html(_fmt_delta_br(delta_val, delta_src, signed=is_call))
        neg_str = escape_html(f"{negocios_val} ({data_ult})" if data_ult else str(negocios_val))

        is_b3 = quote_source == "B3 Intraday"
        if is_b3:
            src_bg, src_color, src_txt = "rgba(0, 204, 150, 0.14)", "#00CC96", "🟢 B3 (~15m)"
        else:
            src_bg, src_color, src_txt = "rgba(255, 255, 255, 0.07)", "#9E9E9E", "⚪ Fech."

        dist_color = "#00CC96" if is_call else "#C9D1D9"
        qtd_title = (
            f' title="Posição em carteira: {_fmt_int_br(qtd_carteira)} ações (múltiplo de 100 arredondado para baixo)"'
            if is_call
            else ""
        )
        avg_td = (
            f'<td style="padding: 8px 5px; text-align: right; color: #9E9E9E; font-size: 0.74rem; white-space: nowrap;">{avg_fmt}</td>'
            if is_call
            else ""
        )

        rows_html.append(
            '<tr style="border-bottom: 1px solid rgba(255,255,255,0.06);">'
            f'<td style="padding: 8px 6px; text-align: center; font-weight: 700; color: #FFFFFF; font-family: monospace; font-size: 0.78rem; white-space: nowrap;">{ativo_str}</td>'
            f'<td style="padding: 8px 5px; text-align: right; color: #E6EDF3; font-size: 0.74rem; white-space: nowrap;">{spot_fmt}</td>'
            f'{avg_td}'
            f'<td style="padding: 8px 6px; text-align: center; font-weight: 700; color: #63B3ED; font-family: monospace; font-size: 0.76rem; white-space: nowrap;">{opcao_str}</td>'
            f'<td style="padding: 8px 5px; text-align: right; font-weight: 600; color: #FFFFFF; font-size: 0.74rem; white-space: nowrap;">{strike_fmt}</td>'
            f'<td style="padding: 8px 5px; text-align: right; color: {dist_color}; font-size: 0.74rem; white-space: nowrap;">{dist_fmt}</td>'
            f'<td style="padding: 8px 5px; text-align: right; color: #E6EDF3; font-size: 0.74rem; white-space: nowrap;">{ultimo_fmt}</td>'
            f'<td style="padding: 8px 5px; text-align: right; color: #C9D1D9; font-family: monospace; font-size: 0.74rem; white-space: nowrap;">{delta_fmt}</td>'
            f'<td{qtd_title} style="padding: 8px 5px; text-align: right; color: #E6EDF3; font-size: 0.74rem; white-space: nowrap;">{qtd_fmt}</td>'
            f'<td style="padding: 8px 5px; text-align: right; color: #C9D1D9; font-size: 0.74rem; white-space: nowrap;">{cap_fmt}</td>'
            f'<td style="padding: 8px 5px; text-align: right; font-weight: 700; color: #00CC96; font-size: 0.76rem; white-space: nowrap;">{prem_fmt}</td>'
            f'<td style="padding: 8px 5px; text-align: right; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 2px 7px; border-radius: 999px; background: rgba(0, 204, 150, 0.14); color: #00CC96; font-weight: 700; font-size: 0.70rem;">{ret_fmt}</span>'
            f'</td>'
            f'<td style="padding: 8px 5px; text-align: center; color: #C9D1D9; font-size: 0.72rem; white-space: nowrap;">{neg_str}</td>'
            f'<td style="padding: 8px 5px; text-align: center; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 2px 7px; border-radius: 999px; background: {src_bg}; color: {src_color}; font-weight: 600; font-size: 0.68rem;">{src_txt}</span>'
            f'</td>'
            '</tr>'
        )

    has_vscroll = bool(max_visible_rows and max_visible_rows > 0)
    if has_vscroll:
        max_h_px = 38 + (int(max_visible_rows) * 41) + 42
        wrap_overflow = f"max-height: {max_h_px}px; overflow-y: auto; overflow-x: hidden; scrollbar-width: thin;"
        th_sticky = "position: sticky; top: 0; z-index: 2; background: #141922; box-shadow: inset 0 -1px 0 rgba(255,255,255,0.10);"
        tf_sticky = "position: sticky; bottom: 0; z-index: 2; background: #101d2d; box-shadow: inset 0 1px 0 rgba(61, 157, 243, 0.30);"
    else:
        wrap_overflow = "overflow: hidden;"
        th_sticky = "background: rgba(255,255,255,0.05);"
        tf_sticky = "background: rgba(61, 157, 243, 0.10);"

    th_base = f"padding: 9px 5px; font-size: 0.62rem; font-weight: 700; letter-spacing: 0.03em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}"
    avg_th = f'<th style="text-align: right; {th_base}">Preço Médio</th>' if is_call else ""
    cap_header = "Posição" if is_call else "Capital Aloc."

    qtd_rows = len(rows_exp)
    if is_call:
        lbl_ativos = "1 ativo coberto" if qtd_rows == 1 else f"{qtd_rows} ativos cobertos"
        weighted_ret = (total_premio / total_posicao * 100.0) if total_posicao > 0 else 0.0
        tot_pos_fmt = "R$ ••••••" if hide_values else format_brl(total_posicao)
        tot_prem_fmt = "R$ ••••••" if hide_values else format_brl(total_premio)
        tot_ret_fmt = "••••••" if hide_values else _fmt_pct_br(weighted_ret)
        tfoot_html = (
            '<tr style="border-top: 1px solid rgba(61, 157, 243, 0.25);">'
            f'<td colspan="2" style="padding: 10px 6px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.74rem; text-transform: uppercase; white-space: nowrap; {tf_sticky}">Total</td>'
            f'<td colspan="7" style="padding: 10px 6px; text-align: left; font-size: 0.72rem; color: #9E9E9E; white-space: nowrap; {tf_sticky}">{lbl_ativos}</td>'
            f'<td style="padding: 10px 5px; text-align: right; font-weight: 700; color: #3d9df3; font-size: 0.76rem; white-space: nowrap; {tf_sticky}">{tot_pos_fmt}</td>'
            f'<td style="padding: 10px 5px; text-align: right; font-weight: 700; color: #00CC96; font-size: 0.78rem; white-space: nowrap; {tf_sticky}">{tot_prem_fmt}</td>'
            f'<td style="padding: 10px 5px; text-align: right; font-weight: 700; color: #00CC96; font-size: 0.74rem; white-space: nowrap; {tf_sticky}">{tot_ret_fmt}</td>'
            f'<td colspan="2" style="padding: 10px 5px; {tf_sticky}"></td>'
            '</tr>'
        )
    else:
        lbl_ops = "1 opção" if qtd_rows == 1 else f"{qtd_rows} opções"
        best_prem_fmt = "R$ ••••••" if hide_values else format_brl(best_premio)
        best_ret_fmt = "••••••" if hide_values else _fmt_pct_br(best_retorno)
        tfoot_html = (
            '<tr style="border-top: 1px solid rgba(61, 157, 243, 0.25);">'
            f'<td colspan="2" style="padding: 10px 6px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.74rem; text-transform: uppercase; white-space: nowrap; {tf_sticky}">Melhor</td>'
            f'<td colspan="7" style="padding: 10px 6px; text-align: right; font-size: 0.72rem; color: #9E9E9E; white-space: nowrap; {tf_sticky}">{lbl_ops} avaliadas · Maior prêmio:</td>'
            f'<td style="padding: 10px 5px; text-align: right; font-weight: 700; color: #00CC96; font-size: 0.78rem; white-space: nowrap; {tf_sticky}">{best_prem_fmt}</td>'
            f'<td style="padding: 10px 5px; text-align: right; font-weight: 700; color: #00CC96; font-size: 0.74rem; white-space: nowrap; {tf_sticky}">{best_ret_fmt}</td>'
            f'<td colspan="2" style="padding: 10px 5px; {tf_sticky}"></td>'
            '</tr>'
        )

    return (
        f'<div style="border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; {wrap_overflow} background: rgba(255,255,255,0.02); box-shadow: 0 4px 16px rgba(0,0,0,0.22); margin-bottom: 10px;">'
        '<table style="width: 100%; border-collapse: collapse; margin: 0;">'
        '<thead>'
        '<tr style="border-bottom: 1px solid rgba(255,255,255,0.10);">'
        f'<th style="text-align: center; {th_base}">Ativo</th>'
        f'<th style="text-align: right; {th_base}">Spot</th>'
        f'{avg_th}'
        f'<th style="text-align: center; {th_base}">Opção</th>'
        f'<th style="text-align: right; {th_base}">Strike</th>'
        f'<th style="text-align: right; {th_base}">Dist. Spot</th>'
        f'<th style="text-align: right; {th_base}">Vl Opção</th>'
        f'<th style="text-align: right; {th_base}">Delta</th>'
        f'<th style="text-align: right; {th_base}">Qtd</th>'
        f'<th style="text-align: right; {th_base}">{cap_header}</th>'
        f'<th style="text-align: right; {th_base}">Prêmio Est.</th>'
        f'<th style="text-align: right; {th_base}">Retorno</th>'
        f'<th style="text-align: center; {th_base}">Negócios</th>'
        f'<th style="text-align: center; {th_base}">Fonte</th>'
        '</tr>'
        '</thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        f'<tfoot>{tfoot_html}</tfoot>'
        '</table>'
        '</div>'
    )


def render_derivativos_futuros_tab():
    """
    Renderiza a aba 'Derivativos Futuros' permitindo consultar oportunidades de PUT
    (venda coberta em dinheiro) e CALL (lançamento coberto com posição da carteira)
    para ativos da carteira ou novos códigos válidos da B3 e vencimentos futuros escolhidos.
    """
    user_id = st.session_state.get("user_id")
    is_hidden = st.session_state.get("hide_values", False)

    # 1. Busca ativos da carteira (popula combo de Ações + mapa de quantidade e preço médio)
    assets_df = db.get_all_assets(user_id)
    portfolio_tickers: list[str] = []
    portfolio_quantities: dict[str, float] = {}
    portfolio_avg_prices: dict[str, float] = {}

    if not assets_df.empty:
        active_df = assets_df[assets_df["quantity"] > 1e-5]
        for _, arow in active_df.iterrows():
            tk_clean = format_ticker_for_display(arow["ticker"]).strip().upper()
            portfolio_quantities[tk_clean] = portfolio_quantities.get(tk_clean, 0.0) + float(arow["quantity"] or 0.0)
            avg_p = float(arow.get("average_price", 0.0) or 0.0)
            if avg_p > 0:
                portfolio_avg_prices[tk_clean] = avg_p

        acoes_df = active_df[active_df["asset_type"] == "Ações"]
        if not acoes_df.empty:
            raw_tickers_sa = acoes_df["ticker"].dropna().unique().tolist()
            portfolio_tickers = sorted({format_ticker_for_display(t).strip().upper() for t in raw_tickers_sa})

    today_sp = ons.get_sao_paulo_today()
    available_exps = ons.get_next_monthly_expirations(reference_date=today_sp, count=6)
    exp_label_to_date = {e.strftime("%d/%m/%Y"): e for e in available_exps}
    exp_labels = list(exp_label_to_date.keys())

    # 2. Seletor de Estratégia (PUT / CALL) — alternância instantânea sobre o mesmo snapshot
    strategy_labels = {
        "PUT": "🔴 PUT — Venda Coberta em Dinheiro",
        "CALL": "🟢 CALL — Lançamento Coberto (Carteira)",
    }
    option_type = st.radio(
        "🎯 Estratégia",
        options=["PUT", "CALL"],
        format_func=lambda x: strategy_labels[x],
        horizontal=True,
        key="dfut_option_type",
    )
    is_call = option_type == "CALL"

    # 3. Filtros de Ativos (com inclusão de novos códigos) e Vencimentos Futuros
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

    # 4. Painel de Parâmetros e Ação
    c_param1, c_delta, c_liq, c_btn = st.columns([1.5, 1.0, 1.0, 1.2], vertical_alignment="bottom")
    with c_param1:
        if is_call:
            require_strike_gte_pm = st.checkbox(
                "🛡️ Exigir Strike ≥ Preço Médio",
                value=bool(st.session_state.get("dfut_require_strike_gte_pm", True)),
                key="dfut_require_strike_gte_pm",
                help=(
                    "Quando habilitado, exibe apenas CALLs com strike igual ou superior ao seu Preço Médio na carteira. "
                    "A quantidade de opções usa sempre sua posição em carteira em lotes de 100 arredondados para baixo."
                ),
            )
            capital_disponivel = float(st.session_state.get("dfut_capital", 30000.0))
        else:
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
            require_strike_gte_pm = bool(st.session_state.get("dfut_require_strike_gte_pm", True))
    with c_delta:
        max_delta = st.number_input(
            "🎯 Delta Máximo (Delta)" if is_call else "🎯 Delta Máximo (|Delta|)",
            min_value=0.05,
            max_value=0.50,
            value=float(st.session_state.get("dfut_max_delta", 0.15)),
            step=0.01,
            format="%.2f",
            key="dfut_max_delta",
            help=(
                "Probabilidade máxima aproximada de exercício (ex.: 0,15 = Delta até +0,15)."
                if is_call
                else "Probabilidade máxima aproximada de exercício (ex.: 0,15 = Delta até -0,15)."
            ),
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

    # 5. Execução da consulta sob demanda (carrega PUTs e CALLs juntos em uma única passagem)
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
                    text=f"Consultando grade (PUT + CALL) de {current_ticker} no opcoes.net.br ({current_idx + 1}/{total_items})...",
                )
            else:
                progress_bar.progress(100, text="Consulta finalizada!")

        snapshot = ons.scan_portfolio_options(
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
                st.success(
                    f"✅ Grade de PUTs e CALLs atualizada com cotações intraday da B3 (~15 min) para {label_qtd} "
                    f"({b3_cnt} contratos negociados hoje)!"
                )
            else:
                st.success(f"✅ Grade de PUTs e CALLs (fechamento) atualizada para {label_qtd}!")

    snapshot = st.session_state.get("derivativos_futuros_snapshot")
    if not snapshot:
        return

    if is_call and "raw_calls" not in snapshot:
        st.info("Clique em **🔍 Consultar Opções** para carregar a grade de CALLs dos ativos selecionados.")
        return

    # 6. Recálculo instantâneo a partir do snapshot em sessão
    ref_dt = datetime.strptime(snapshot["reference_date"], "%Y-%m-%d").date()
    selected_exp_isos = {e.isoformat() for e in selected_exp_dates}
    expirations_iso = [e for e in snapshot["expirations"] if e in selected_exp_isos] or snapshot["expirations"]

    if is_call:
        best_by_expiry = ons.select_best_calls(
            raw_calls=snapshot.get("raw_calls", []),
            expirations=expirations_iso,
            portfolio_quantities=portfolio_quantities,
            portfolio_avg_prices=portfolio_avg_prices,
            require_strike_gte_avg_price=bool(require_strike_gte_pm),
            max_abs_delta=float(max_delta),
            min_negocios=int(min_negocios),
            only_recent=True,
            reference_date=ref_dt,
        )
    else:
        best_by_expiry = ons.select_best_puts(
            raw_puts=snapshot.get("raw_puts", []),
            expirations=expirations_iso,
            capital=float(capital_disponivel),
            max_abs_delta=float(max_delta),
            min_negocios=int(min_negocios),
            only_recent=True,
            reference_date=ref_dt,
        )

    # 7. Cards de resumo executivo (adaptado ao número de vencimentos e à estratégia ativa)
    exp_cards_to_show = expirations_iso[:2]
    m_cols = st.columns(len(exp_cards_to_show) + 2)
    for i, exp_iso in enumerate(exp_cards_to_show):
        exp_dt = datetime.strptime(exp_iso, "%Y-%m-%d").date()
        rows_exp = best_by_expiry.get(exp_iso, [])
        if rows_exp:
            top = rows_exp[0]
            prem_fmt = "R$ ••••••" if is_hidden else format_brl(top["premio"])
            val_text = f"{top['opcao']} · {prem_fmt}"
            sub_text = (
                f"{top['ativo']} | Retorno {_fmt_pct_br(top['retorno_pct'])} | "
                f"Δ {_fmt_delta_br(top['delta'], top['delta_source'], signed=is_call)}"
            )
        else:
            val_text = "—"
            sub_text = f"Nenhuma {option_type} no filtro"
        with m_cols[i]:
            st.markdown(
                f"""
                <div class="metric-card">
                    <div class="metric-title">Melhor Prêmio {option_type} ({exp_dt.strftime('%d/%m/%Y')})</div>
                    <div class="metric-value" style="font-size: 1.15rem; color: #00CC96;">{val_text}</div>
                    <div style="font-size: 0.78rem; color: #A0A0A0; margin-top: 4px;">{sub_text}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    qtd_ativos_snap = len(snapshot.get("tickers", []))
    ativos_label = "1 ativo" if qtd_ativos_snap == 1 else f"{qtd_ativos_snap} ativos"
    delta_fmt_card = f"{max_delta:.2f}".replace(".", ",")
    if is_call:
        card_sub_params = f"Delta máx: +{delta_fmt_card} | Strike ≥ PM: {'Sim' if require_strike_gte_pm else 'Não'}"
    else:
        card_sub_params = f"Delta máx: -{delta_fmt_card} | Mín. neg: {min_negocios}"

    with m_cols[len(exp_cards_to_show)]:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-title">Ativos Consultados</div>
                <div class="metric-value" style="font-size: 1.15rem;">{ativos_label}</div>
                <div style="font-size: 0.78rem; color: #A0A0A0; margin-top: 4px;">{card_sub_params}</div>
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

    # 8. Renderização das tabelas no padrão dark-card HTML (uma por vencimento selecionado)
    used_bs_fallback = False
    badge_bg = "rgba(0, 204, 150, 0.16)" if is_call else "rgba(239, 85, 59, 0.16)"
    badge_color = "#00CC96" if is_call else "#EF553B"

    for exp_iso in expirations_iso:
        exp_dt = datetime.strptime(exp_iso, "%Y-%m-%d").date()
        dias_corridos = (exp_dt - ref_dt).days
        rows_exp = best_by_expiry.get(exp_iso, [])

        st.markdown(
            f'<h4 style="margin-top: 12px; margin-bottom: 8px; display: flex; align-items: center; gap: 8px;">'
            f'<span>📅 Vencimento {exp_dt.strftime("%d/%m/%Y")}</span>'
            f'<span style="display: inline-block; padding: 2px 9px; border-radius: 999px; background: {badge_bg}; color: {badge_color}; font-size: 0.72rem; font-weight: 700;">{option_type}</span>'
            f'<span style="font-size: 0.88rem; color: #9E9E9E; font-weight: normal;">({dias_corridos} dias corridos)</span>'
            f'</h4>',
            unsafe_allow_html=True,
        )

        if not rows_exp:
            extra_hint = (
                " ou desmarcar 'Exigir Strike ≥ Preço Médio' / verificar posição mínima de 100 ações em carteira"
                if is_call
                else ""
            )
            st.warning(
                f"Nenhuma opção {option_type} encontrada para o vencimento **{exp_dt.strftime('%d/%m/%Y')}** "
                f"com os filtros atuais (tente reduzir o Mín. de Negócios, aumentar o Delta Máximo{extra_hint})."
            )
            continue

        for r in rows_exp:
            if r.get("delta_source") == "BS*":
                used_bs_fallback = True

        table_html = build_derivativos_futuros_table_html(
            rows_exp=rows_exp,
            option_type=option_type,
            hide_values=is_hidden,
            max_visible_rows=10,
        )
        st.markdown(table_html, unsafe_allow_html=True)

        found_tickers = {r["ativo"] for r in rows_exp}
        missing_tickers = [t for t in snapshot.get("tickers", []) if t not in found_tickers]
        if missing_tickers:
            if is_call:
                low_qty = [
                    f"{t} ({int(portfolio_quantities.get(t, 0))} ações)"
                    for t in missing_tickers
                    if (int(portfolio_quantities.get(t, 0)) // 100) * 100 <= 0
                ]
                other_missing = [
                    t for t in missing_tickers
                    if (int(portfolio_quantities.get(t, 0)) // 100) * 100 > 0
                ]
                if low_qty:
                    st.caption(
                        f"ℹ️ Sem lote mínimo de 100 ações em carteira para lançamento coberto de CALL: **{', '.join(low_qty)}**."
                    )
                if other_missing:
                    st.caption(
                        f"ℹ️ Sem opção CALL enquadrada nos filtros atuais para este vencimento: **{', '.join(other_missing)}**."
                    )
            else:
                st.caption(
                    f"ℹ️ Sem opção PUT enquadrada nos filtros atuais para este vencimento: **{', '.join(missing_tickers)}**."
                )

    if is_call:
        st.caption(
            "📦 **Quantidade CALL:** utiliza sempre a posição do ativo em carteira em múltiplos de 100 arredondados para baixo "
            "(ex.: 1.043 ações → 1.000 opções)."
        )
    st.caption(
        "🟢 **B3 (~15m):** cotação intraday oficial da B3 (atraso padrão de ~15 min) com Delta recalculado pelo spot e prêmio do dia. "
        "⚪ **Fech.:** contrato sem negócio registrado hoje na B3 (exibindo último fechamento do opcoes.net.br)."
    )
    if used_bs_fallback:
        st.caption(
            "\\* Delta estimado via modelo Black-Scholes porque o portal retornou o campo Delta em branco para aquele contrato específico."
        )
