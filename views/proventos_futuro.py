# pyrefly: ignore [missing-import]
import streamlit as st
import pandas as pd
import db
from utils.formatters import format_brl, format_ticker_for_display, escape_html


def _fmt_brl_4(val: float, hide_values: bool = False) -> str:
    if hide_values:
        return "R$ ••••••"
    if pd.isna(val) or val is None:
        return "R$ 0,0000"
    return f"R$ {float(val):,.4f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_qtd_br(val: float, hide_values: bool = False) -> str:
    if hide_values:
        return "••••••"
    if pd.isna(val) or val is None:
        return "0"
    v = float(val)
    if abs(v - round(v)) < 1e-6:
        return f"{int(round(v)):,}".replace(",", ".")
    return f"{v:,.4f}".replace(",", "X").replace(".", ",").replace("X", ".")


def build_proventos_provisionados_table_html(prov_df: pd.DataFrame, hide_values: bool = False) -> str:
    """
    Constrói uma tabela HTML moderna e compacta para 'Proventos Provisionados',
    sem barra de rolagem lateral, com badges por tipo de provento, formatação BR
    e rodapé com o total provisionado a receber.
    """
    df = prov_df.copy()
    total_provisionado = 0.0
    rows_html = []

    for _, row in df.iterrows():
        raw_ativo = row.get('ticker', row.get('Ativo', ''))
        ativo_str = escape_html(str(format_ticker_for_display(raw_ativo)).replace('.SA', '').strip())
        tipo_raw = str(row.get('tipo', row.get('Tipo', '')) or '').strip()
        tipo_str = escape_html(tipo_raw)

        dt_com_raw = row.get('data_com', row.get('Data Com', ''))
        dt_pag_raw = row.get('data_pagamento', row.get('Data Pagamento', ''))
        try:
            dt_com_fmt = pd.to_datetime(dt_com_raw).strftime('%d/%m/%Y') if pd.notna(dt_com_raw) and str(dt_com_raw).strip() else "-"
        except Exception:
            dt_com_fmt = escape_html(str(dt_com_raw))
        try:
            dt_pag_fmt = pd.to_datetime(dt_pag_raw).strftime('%d/%m/%Y') if pd.notna(dt_pag_raw) and str(dt_pag_raw).strip() else "-"
        except Exception:
            dt_pag_fmt = escape_html(str(dt_pag_raw))

        val_cota = float(row.get('valor', row.get('Valor Cota (R$)', 0.0)) or 0.0)
        qtd_elig = float(row.get('quantidade_elegivel', row.get('Qtd (Data Com)', 0.0)) or 0.0)
        tot_rec = float(row.get('Total a Receber', val_cota * qtd_elig) or 0.0)
        total_provisionado += tot_rec

        tipo_up = tipo_raw.upper()
        if "JCP" in tipo_up or "JSCP" in tipo_up or "JURO" in tipo_up:
            badge_bg, badge_color = "rgba(61, 157, 243, 0.14)", "#3d9df3"
        elif "DIV" in tipo_up or "REND" in tipo_up:
            badge_bg, badge_color = "rgba(0, 204, 150, 0.14)", "#00CC96"
        else:
            badge_bg, badge_color = "rgba(255, 255, 255, 0.08)", "#C9D1D9"

        val_cota_fmt = _fmt_brl_4(val_cota, hide_values=hide_values)
        qtd_fmt = _fmt_qtd_br(qtd_elig, hide_values=hide_values)
        tot_rec_fmt = "R$ ••••••" if hide_values else format_brl(tot_rec)

        rows_html.append(
            f'<tr style="border-bottom: 1px solid rgba(255,255,255,0.06);">'
            f'<td style="padding: 9px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-family: monospace; font-size: 0.84rem; white-space: nowrap;">{ativo_str}</td>'
            f'<td style="padding: 9px 10px; text-align: center; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 2px 9px; border-radius: 999px; background: {badge_bg}; color: {badge_color}; font-weight: 600; font-size: 0.74rem;">{tipo_str}</span>'
            f'</td>'
            f'<td style="padding: 9px 10px; text-align: center; color: #C9D1D9; font-size: 0.82rem; white-space: nowrap;">{dt_com_fmt}</td>'
            f'<td style="padding: 9px 10px; text-align: center; font-weight: 600; color: #FFFFFF; font-size: 0.82rem; white-space: nowrap;">{dt_pag_fmt}</td>'
            f'<td style="padding: 9px 10px; text-align: right; color: #E6EDF3; font-size: 0.82rem; white-space: nowrap;">{val_cota_fmt}</td>'
            f'<td style="padding: 9px 10px; text-align: right; color: #C9D1D9; font-size: 0.82rem; white-space: nowrap;">{qtd_fmt}</td>'
            f'<td style="padding: 9px 12px; text-align: right; font-weight: 700; color: #00CC96; font-size: 0.86rem; white-space: nowrap;">{tot_rec_fmt}</td>'
            f'</tr>'
        )

    total_fmt = "R$ ••••••" if hide_values else format_brl(total_provisionado)
    qtd_reg = len(df)
    reg_lbl = "1 provento" if qtd_reg == 1 else f"{qtd_reg} proventos"

    return (
        '<div style="border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; overflow: hidden; background: rgba(255,255,255,0.02); box-shadow: 0 4px 16px rgba(0,0,0,0.22); margin-bottom: 12px;">'
        '<table style="width: 100%; border-collapse: collapse; margin: 0;">'
        '<thead>'
        '<tr style="background: rgba(255,255,255,0.05); border-bottom: 1px solid rgba(255,255,255,0.10);">'
        '<th style="padding: 10px 10px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Ativo</th>'
        '<th style="padding: 10px 10px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Tipo</th>'
        '<th style="padding: 10px 10px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Data Com</th>'
        '<th style="padding: 10px 10px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Data Pagamento</th>'
        '<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Valor Cota (R$)</th>'
        '<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Qtd (Data Com)</th>'
        '<th style="padding: 10px 12px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Total a Receber</th>'
        '</tr>'
        '</thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        '<tfoot>'
        '<tr style="background: rgba(61, 157, 243, 0.10); border-top: 1px solid rgba(61, 157, 243, 0.25);">'
        '<td style="padding: 10px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.78rem; text-transform: uppercase; white-space: nowrap;">Total</td>'
        f'<td colspan="5" style="padding: 10px 10px; text-align: left; font-size: 0.76rem; color: #9E9E9E; white-space: nowrap;">{reg_lbl}</td>'
        f'<td style="padding: 10px 12px; text-align: right; font-weight: 700; color: #00CC96; font-size: 0.90rem; white-space: nowrap;">{total_fmt}</td>'
        '</tr>'
        '</tfoot>'
        '</table>'
        '</div>'
    )


def render_proventos_futuros_header():
    """Renderiza o status de sincronização e o botão de consulta no topo."""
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


def render_proventos_futuros_results():
    """Renderiza a tabela de proventos provisionados quando ativado."""
    if not st.session_state.get('show_investidor10_results'):
        return

    with st.expander("📅 Proventos Provisionados (Rotina Diária)", expanded=True):
        prov_df = db.get_proventos_provisionados_calculados(st.session_state.user_id)
        if prov_df.empty:
            st.info("Nenhum provento provisionado futuro encontrado para os ativos da sua carteira no momento.")
        else:
            is_hidden = st.session_state.get('hide_values', False)
            st.success("Estes são os valores futuros mapeados com base na sua posição até a Data Com:")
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
