# pyrefly: ignore[missing-import]
import streamlit as st  # type: ignore
import base64
import pandas as pd  # type: ignore
import yfinance as yf  # type: ignore # pyrefly: ignore[missing-import]
import db
import time
import services as svc
import plotly.express as px  # type: ignore # pyrefly: ignore[missing-import]
import numpy as np  # type: ignore
from streamlit_autorefresh import st_autorefresh  # type: ignore # pyrefly: ignore[missing-import]
from contextlib import contextmanager
from utils.formatters import format_ticker_for_display, escape_html, format_brl, infer_asset_type, get_annual_proventos_summary, format_growth_pct
from components.ui import create_card, render_top_header
from components.clickable_table import render_clickable_table
from components.global_dialogs import dialog_importar_ativos, dialog_importar_proventos, dialog_user_profile
from utils.refresh_manager import is_market_open, get_market_status

import datetime
MANUAL_TYPES = ['Renda Fixa', 'Fundo CETIP']


def _fmt_usd_brl_style(val: float) -> str:
    if pd.isna(val) or val is None or float(val) == 0.0:
        return "$ 0,00"
    return f"$ {float(val):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_row_id(val) -> str:
    if pd.isna(val) or val is None or val == "":
        return ""
    try:
        return str(int(float(val)))
    except (ValueError, TypeError):
        return str(val).strip()


def build_meus_ativos_table_html(
    unified_df: pd.DataFrame,
    hide_values: bool = False,
    max_visible_rows: int = 10,
) -> str:
    """
    Constrói a tabela HTML estilizada e clicável de 'Meus Ativos' (com ícone ✏️ por linha),
    sem scroll lateral, com scroll vertical (padrão 10 registros + cabeçalho e Total fixos),
    badges de orientação (COMPRA/AGUARDE) e rodapé de total consolidado.
    """
    rows_html = []
    total_valor = 0.0
    total_peso = 0.0

    for _, row in unified_df.iterrows():
        asset_id = escape_html(_fmt_row_id(row.get('id', '')))
        ativo_disp = escape_html(str(format_ticker_for_display(row['ticker'])))
        tipo_str = escape_html(str(row['Tipo']))
        currency = str(row.get('currency', 'BRL') or 'BRL')
        val_atual = float(row.get('Valor atualizado', 0.0) or 0.0)
        peso_val = float(row.get('Peso %', 0.0) or 0.0)
        cot_val = float(row.get('Cotação Atual', 0.0) or 0.0)
        qtd_val = float(row.get('Quantidade', 0.0) or 0.0)
        orient = str(row.get('Orientação', '') or '').strip().upper()

        total_valor += val_atual
        total_peso += peso_val

        if hide_values:
            qtd_fmt = "••••••"
            cot_fmt = "$ ••••••" if currency == 'USD' else "R$ ••••••"
            val_fmt = "R$ ••••••"
            peso_fmt = "••••••"
        else:
            if row['Tipo'] == 'Cripto':
                qtd_fmt = f"{qtd_val:,.8f}".replace(",", "X").replace(".", ",").replace("X", ".")
                if "," in qtd_fmt:
                    qtd_fmt = qtd_fmt.rstrip('0').rstrip(',')
            elif row['Tipo'] in MANUAL_TYPES:
                qtd_fmt = "N/A"
            else:
                qtd_fmt = f"{qtd_val:,.0f}".replace(",", ".")

            if currency == 'USD':
                cot_fmt = _fmt_usd_brl_style(cot_val)
            elif row['Tipo'] in MANUAL_TYPES:
                cot_fmt = "N/A"
            else:
                cot_fmt = format_brl(cot_val)

            val_fmt = format_brl(val_atual)
            peso_fmt = f"{peso_val:,.2f}%".replace(",", "X").replace(".", ",").replace("X", ".")

        if orient == "COMPRA":
            or_bg, or_color = "rgba(0, 204, 150, 0.16)", "#00CC96"
        elif orient == "AGUARDE":
            or_bg, or_color = "rgba(239, 85, 59, 0.16)", "#EF553B"
        else:
            or_bg, or_color = "rgba(255, 255, 255, 0.08)", "#C9D1D9"

        rows_html.append(
            f'<tr data-row-id="{asset_id}" title="Clique para ver detalhes ou editar {ativo_disp}" style="border-bottom: 1px solid rgba(255,255,255,0.06);">'
            f'<td style="padding: 8px 6px; text-align: center; width: 38px;"><span class="cv-edit-btn">✏️</span></td>'
            f'<td style="padding: 9px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-family: monospace; font-size: 0.84rem; white-space: nowrap;">{ativo_disp}</td>'
            f'<td style="padding: 9px 8px; text-align: center; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 2px 8px; border-radius: 999px; background: rgba(255,255,255,0.06); color: #C9D1D9; font-size: 0.74rem; font-weight: 600;">{tipo_str}</span>'
            f'</td>'
            f'<td style="padding: 9px 10px; text-align: right; color: #C9D1D9; font-size: 0.82rem; white-space: nowrap;">{qtd_fmt}</td>'
            f'<td style="padding: 9px 10px; text-align: right; color: #E6EDF3; font-size: 0.82rem; white-space: nowrap;">{cot_fmt}</td>'
            f'<td style="padding: 9px 10px; text-align: right; font-weight: 600; color: #FFFFFF; font-size: 0.84rem; white-space: nowrap;">{val_fmt}</td>'
            f'<td style="padding: 9px 8px; text-align: center; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 3px 10px; border-radius: 999px; background: {or_bg}; color: {or_color}; font-weight: 700; font-size: 0.74rem; letter-spacing: 0.03em;">{escape_html(orient)}</span>'
            f'</td>'
            f'<td style="padding: 9px 10px; text-align: right; font-weight: 600; color: #3d9df3; font-size: 0.82rem; white-space: nowrap;">{peso_fmt}</td>'
            f'</tr>'
        )

    tot_val_fmt = "R$ ••••••" if hide_values else format_brl(total_valor)
    tot_peso_fmt = "••••••" if hide_values else f"{total_peso:,.2f}%".replace(",", "X").replace(".", ",").replace("X", ".")
    qtd_ativos = len(unified_df)
    ativos_lbl = "1 ativo" if qtd_ativos == 1 else f"{qtd_ativos} ativos"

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

    return (
        f'<div style="border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; {wrap_overflow} background: rgba(255,255,255,0.02); box-shadow: 0 4px 16px rgba(0,0,0,0.22); margin-bottom: 10px;">'
        '<table style="width: 100%; border-collapse: collapse; margin: 0;">'
        '<thead>'
        '<tr style="border-bottom: 1px solid rgba(255,255,255,0.10);">'
        f'<th style="padding: 10px 6px; text-align: center; font-size: 0.72rem; color: #9E9E9E; width: 38px; {th_sticky}">✏️</th>'
        f'<th style="padding: 10px 10px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Ativo</th>'
        f'<th style="padding: 10px 8px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Tipo</th>'
        f'<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Quantidade</th>'
        f'<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Cotação Atual</th>'
        f'<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Valor Atualizado</th>'
        f'<th style="padding: 10px 8px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Orientação</th>'
        f'<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Peso %</th>'
        '</tr>'
        '</thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        '<tfoot>'
        '<tr style="border-top: 1px solid rgba(61, 157, 243, 0.25);">'
        f'<td colspan="2" style="padding: 10px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.78rem; text-transform: uppercase; white-space: nowrap; {tf_sticky}">Total</td>'
        f'<td colspan="3" style="padding: 10px 10px; text-align: left; font-size: 0.76rem; color: #9E9E9E; white-space: nowrap; {tf_sticky}">{ativos_lbl}</td>'
        f'<td style="padding: 10px 10px; text-align: right; font-weight: 700; color: #3d9df3; font-size: 0.88rem; white-space: nowrap; {tf_sticky}">{tot_val_fmt}</td>'
        f'<td style="padding: 10px 8px; {tf_sticky}"></td>'
        f'<td style="padding: 10px 10px; text-align: right; font-weight: 700; color: #C9D1D9; font-size: 0.80rem; white-space: nowrap; {tf_sticky}">{tot_peso_fmt}</td>'
        '</tr>'
        '</tfoot>'
        '</table>'
        '</div>'
    )


def build_performance_ativos_table_html(
    perf_raw_df: pd.DataFrame,
    hide_values: bool = False,
    max_visible_rows: int = 10,
) -> str:
    """
    Constrói a tabela HTML estilizada e clicável de 'Performance de Ativos' (com ícone ✏️ por linha),
    sem scroll lateral, com scroll vertical (padrão 10 registros + cabeçalho e Total fixos),
    badges de retorno percentual e rodapé consolidado.
    """
    rows_html = []
    tot_investido = 0.0
    tot_atual = 0.0
    tot_proventos = 0.0
    tot_retorno = 0.0

    for _, row in perf_raw_df.iterrows():
        asset_id = escape_html(_fmt_row_id(row.get('id', '')))
        ativo_disp = escape_html(str(format_ticker_for_display(row['Ativo'])))
        v_inv = float(row['valor_investido'] or 0.0)
        v_atu = float(row['valor_atual'] or 0.0)
        v_prov = float(row['total_proventos'] or 0.0)
        v_ret = float(row['retorno_total'] or 0.0)
        v_ret_pct = float(row['retorno_pct'] or 0.0)
        v_yoc = float(row['yoc_pct'] or 0.0)
        v_dy = float(row['dy_pct'] or 0.0)

        tot_investido += v_inv
        tot_atual += v_atu
        tot_proventos += v_prov
        tot_retorno += v_ret

        if hide_values:
            inv_fmt = atu_fmt = prov_fmt = ret_fmt = "R$ ••••••"
            ret_pct_fmt = yoc_fmt = dy_fmt = "••••••"
            ret_color = "#9E9E9E"
            badge_bg, badge_color, badge_txt = "rgba(255,255,255,0.06)", "#9E9E9E", "••••••"
        else:
            inv_fmt = format_brl(v_inv)
            atu_fmt = format_brl(v_atu)
            prov_fmt = format_brl(v_prov)
            ret_fmt = format_brl(v_ret)
            ret_pct_str = format_growth_pct(v_ret_pct, hide_values=False)
            yoc_fmt = f"{v_yoc:,.2f}%".replace(",", "X").replace(".", ",").replace("X", ".")
            dy_fmt = f"{v_dy:,.2f}%".replace(",", "X").replace(".", ",").replace("X", ".")

            if v_ret > 0:
                ret_color = "#00CC96"
                badge_bg, badge_color, badge_txt = "rgba(0, 204, 150, 0.14)", "#00CC96", f"▲ {ret_pct_str}"
            elif v_ret < 0:
                ret_color = "#EF553B"
                badge_bg, badge_color, badge_txt = "rgba(239, 85, 59, 0.14)", "#EF553B", f"▼ {ret_pct_str}"
            else:
                ret_color = "#C9D1D9"
                badge_bg, badge_color, badge_txt = "rgba(255,255,255,0.06)", "#9E9E9E", ret_pct_str

        rows_html.append(
            f'<tr data-row-id="{asset_id}" title="Clique para ver detalhes ou editar {ativo_disp}" style="border-bottom: 1px solid rgba(255,255,255,0.06);">'
            f'<td style="padding: 8px 6px; text-align: center; width: 36px;"><span class="cv-edit-btn">✏️</span></td>'
            f'<td style="padding: 9px 8px; text-align: center; font-weight: 700; color: #FFFFFF; font-family: monospace; font-size: 0.82rem; white-space: nowrap;">{ativo_disp}</td>'
            f'<td style="padding: 9px 8px; text-align: right; color: #C9D1D9; font-size: 0.80rem; white-space: nowrap;">{inv_fmt}</td>'
            f'<td style="padding: 9px 8px; text-align: right; font-weight: 600; color: #FFFFFF; font-size: 0.80rem; white-space: nowrap;">{atu_fmt}</td>'
            f'<td style="padding: 9px 8px; text-align: right; color: #3d9df3; font-weight: 600; font-size: 0.80rem; white-space: nowrap;">{prov_fmt}</td>'
            f'<td style="padding: 9px 8px; text-align: right; font-weight: 700; color: {ret_color}; font-size: 0.80rem; white-space: nowrap;">{ret_fmt}</td>'
            f'<td style="padding: 9px 8px; text-align: right; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 2px 7px; border-radius: 999px; background: {badge_bg}; color: {badge_color}; font-weight: 700; font-size: 0.72rem;">{badge_txt}</span>'
            f'</td>'
            f'<td style="padding: 9px 8px; text-align: right; color: #E6EDF3; font-size: 0.80rem; white-space: nowrap;">{yoc_fmt}</td>'
            f'<td style="padding: 9px 8px; text-align: right; color: #C9D1D9; font-size: 0.80rem; white-space: nowrap;">{dy_fmt}</td>'
            f'</tr>'
        )

    tot_ret_pct = (tot_retorno / tot_investido * 100.0) if tot_investido > 0 else 0.0
    tot_yoc_pct = (tot_proventos / tot_investido * 100.0) if tot_investido > 0 else 0.0

    if hide_values:
        t_inv_fmt = t_atu_fmt = t_prov_fmt = t_ret_fmt = "R$ ••••••"
        t_ret_pct_fmt = t_yoc_fmt = "••••••"
        t_ret_color = "#9E9E9E"
    else:
        t_inv_fmt = format_brl(tot_investido)
        t_atu_fmt = format_brl(tot_atual)
        t_prov_fmt = format_brl(tot_proventos)
        t_ret_fmt = format_brl(tot_retorno)
        t_ret_pct_fmt = format_growth_pct(tot_ret_pct, hide_values=False)
        t_yoc_fmt = f"{tot_yoc_pct:,.2f}%".replace(",", "X").replace(".", ",").replace("X", ".")
        t_ret_color = "#00CC96" if tot_retorno >= 0 else "#EF553B"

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

    return (
        f'<div style="border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; {wrap_overflow} background: rgba(255,255,255,0.02); box-shadow: 0 4px 16px rgba(0,0,0,0.22); margin-bottom: 10px;">'
        '<table style="width: 100%; border-collapse: collapse; margin: 0;">'
        '<thead>'
        '<tr style="border-bottom: 1px solid rgba(255,255,255,0.10);">'
        f'<th style="padding: 10px 6px; text-align: center; font-size: 0.72rem; color: #9E9E9E; width: 36px; {th_sticky}">✏️</th>'
        f'<th style="padding: 10px 8px; text-align: center; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Ativo</th>'
        f'<th style="padding: 10px 8px; text-align: right; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Valor Investido</th>'
        f'<th style="padding: 10px 8px; text-align: right; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Valor Atual</th>'
        f'<th style="padding: 10px 8px; text-align: right; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Total Proventos</th>'
        f'<th style="padding: 10px 8px; text-align: right; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Retorno Total</th>'
        f'<th style="padding: 10px 8px; text-align: right; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Perc. Retorno</th>'
        f'<th style="padding: 10px 8px; text-align: right; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Yield on Cost</th>'
        f'<th style="padding: 10px 8px; text-align: right; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Dividend Yield</th>'
        '</tr>'
        '</thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        '<tfoot>'
        '<tr style="border-top: 1px solid rgba(61, 157, 243, 0.25);">'
        f'<td colspan="2" style="padding: 10px 8px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.76rem; text-transform: uppercase; white-space: nowrap; {tf_sticky}">Total</td>'
        f'<td style="padding: 10px 8px; text-align: right; font-weight: 700; color: #C9D1D9; font-size: 0.80rem; white-space: nowrap; {tf_sticky}">{t_inv_fmt}</td>'
        f'<td style="padding: 10px 8px; text-align: right; font-weight: 700; color: #3d9df3; font-size: 0.82rem; white-space: nowrap; {tf_sticky}">{t_atu_fmt}</td>'
        f'<td style="padding: 10px 8px; text-align: right; font-weight: 700; color: #3d9df3; font-size: 0.80rem; white-space: nowrap; {tf_sticky}">{t_prov_fmt}</td>'
        f'<td style="padding: 10px 8px; text-align: right; font-weight: 700; color: {t_ret_color}; font-size: 0.82rem; white-space: nowrap; {tf_sticky}">{t_ret_fmt}</td>'
        f'<td style="padding: 10px 8px; text-align: right; font-weight: 700; color: {t_ret_color}; font-size: 0.78rem; white-space: nowrap; {tf_sticky}">{t_ret_pct_fmt}</td>'
        f'<td style="padding: 10px 8px; text-align: right; font-weight: 700; color: #E6EDF3; font-size: 0.78rem; white-space: nowrap; {tf_sticky}">{t_yoc_fmt}</td>'
        f'<td style="padding: 10px 8px; text-align: right; color: #9E9E9E; font-size: 0.76rem; {tf_sticky}">—</td>'
        '</tr>'
        '</tfoot>'
        '</table>'
        '</div>'
    )


def build_radar_ativos_table_html(
    radar_df: pd.DataFrame,
    show_usd: bool = False,
    hide_values: bool = False,
    max_visible_rows: int = None,
) -> str:
    """
    Constrói a tabela HTML estilizada para os quadros 'Ativos no Brasil' e
    'Ativos nos Estados Unidos' do Radar de Oportunidades, destacando a Melhor Compra.
    Quando `max_visible_rows` é informado (ex: 5), aplica scroll vertical com cabeçalho
    e linha de Total fixos (sticky).
    """
    brl_col = "Valor em Real" if show_usd else "Valor do Ativo"
    rows_html = []
    total_brl = 0.0
    total_usd = 0.0

    for _, row in radar_df.iterrows():
        ticker_disp = escape_html(str(format_ticker_for_display(row['ticker'])))
        val_brl = float(row.get('current_value', 0.0) or 0.0)
        val_usd = float(row.get('current_value_usd', 0.0) or 0.0) if show_usd else 0.0
        indic = str(row.get('Indicação de Compra', 'Aguardar') or 'Aguardar')
        is_best = (indic == "Melhor Compra")

        total_brl += val_brl
        total_usd += val_usd

        brl_fmt = "R$ ••••••" if hide_values else format_brl(val_brl)
        usd_fmt = "$ ••••••" if hide_values else _fmt_usd_brl_style(val_usd)

        row_bg = "background: rgba(0, 204, 150, 0.05);" if is_best else ""
        val_color = "#00CC96" if is_best else "#E6EDF3"

        if is_best:
            ind_html = '<span style="display: inline-block; padding: 3px 10px; border-radius: 999px; background: rgba(0, 204, 150, 0.16); color: #00CC96; font-weight: 700; font-size: 0.74rem;">★ Melhor Compra</span>'
        else:
            ind_html = '<span style="display: inline-block; padding: 3px 9px; border-radius: 999px; background: rgba(255, 255, 255, 0.06); color: #9E9E9E; font-weight: 500; font-size: 0.74rem;">Aguardar</span>'

        usd_td = (
            f'<td style="padding: 9px 10px; text-align: right; color: {val_color}; font-size: 0.82rem; white-space: nowrap;">{usd_fmt}</td>'
            if show_usd else ""
        )

        rows_html.append(
            f'<tr style="border-bottom: 1px solid rgba(255,255,255,0.06); {row_bg}">'
            f'<td style="padding: 9px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-family: monospace; font-size: 0.84rem; white-space: nowrap;">{ticker_disp}</td>'
            f'<td style="padding: 9px 10px; text-align: right; font-weight: 600; color: {val_color}; font-size: 0.82rem; white-space: nowrap;">{brl_fmt}</td>'
            f'{usd_td}'
            f'<td style="padding: 9px 10px; text-align: center; white-space: nowrap;">{ind_html}</td>'
            f'</tr>'
        )

    tot_brl_fmt = "R$ ••••••" if hide_values else format_brl(total_brl)
    tot_usd_fmt = "$ ••••••" if hide_values else _fmt_usd_brl_style(total_usd)
    qtd = len(radar_df)
    qtd_lbl = "1 ativo" if qtd == 1 else f"{qtd} ativos"

    has_vscroll = bool(max_visible_rows and max_visible_rows > 0)
    if has_vscroll:
        # ~38px cabeçalho + ~40px por linha visível + ~42px rodapé Total fixo
        max_h_px = 38 + (int(max_visible_rows) * 40) + 42
        wrap_overflow = f"max-height: {max_h_px}px; overflow-y: auto; overflow-x: hidden; scrollbar-width: thin;"
        th_sticky = "position: sticky; top: 0; z-index: 2; background: #141922; box-shadow: inset 0 -1px 0 rgba(255,255,255,0.10);"
        tf_sticky = "position: sticky; bottom: 0; z-index: 2; background: #101d2d; box-shadow: inset 0 1px 0 rgba(61, 157, 243, 0.30);"
    else:
        wrap_overflow = "overflow: hidden;"
        th_sticky = "background: rgba(255,255,255,0.05);"
        tf_sticky = "background: rgba(61, 157, 243, 0.10);"

    usd_th = (
        f'<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Valor em Dólar</th>'
        if show_usd else ""
    )
    usd_tf = (
        f'<td style="padding: 10px 10px; text-align: right; font-weight: 700; color: #3d9df3; font-size: 0.84rem; white-space: nowrap; {tf_sticky}">{tot_usd_fmt}</td>'
        if show_usd else ""
    )

    return (
        f'<div style="border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; {wrap_overflow} background: rgba(255,255,255,0.02); box-shadow: 0 4px 16px rgba(0,0,0,0.22);">'
        '<table style="width: 100%; border-collapse: collapse; margin: 0;">'
        '<thead>'
        '<tr style="border-bottom: 1px solid rgba(255,255,255,0.10);">'
        f'<th style="padding: 10px 10px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Ticker</th>'
        f'<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">{brl_col}</th>'
        f'{usd_th}'
        f'<th style="padding: 10px 10px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}">Indicação de Compra</th>'
        '</tr>'
        '</thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        '<tfoot>'
        '<tr style="border-top: 1px solid rgba(61, 157, 243, 0.25);">'
        f'<td style="padding: 10px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.76rem; text-transform: uppercase; white-space: nowrap; {tf_sticky}">Total</td>'
        f'<td style="padding: 10px 10px; text-align: right; font-weight: 700; color: #3d9df3; font-size: 0.84rem; white-space: nowrap; {tf_sticky}">{tot_brl_fmt}</td>'
        f'{usd_tf}'
        f'<td style="padding: 10px 10px; text-align: center; font-size: 0.76rem; color: #9E9E9E; white-space: nowrap; {tf_sticky}">{qtd_lbl}</td>'
        '</tr>'
        '</tfoot>'
        '</table>'
        '</div>'
    )


def build_salario_minimo_table_html(df_indexador: pd.DataFrame, hide_values: bool = False) -> str:
    """
    Constrói a tabela HTML estilizada para 'Relação Dividendo Médio Mensal x Salário Mínimo',
    sem barra de rolagem lateral e com badges coloridos para o multiplicador.
    """
    max_mult = float(df_indexador['Relação Div / Sal Minimo'].max()) if not df_indexador.empty else 0.0
    rows_html = []

    for _, row in df_indexador.iterrows():
        ano_str = escape_html(str(row['Ano']))
        sal_val = float(row['Salário Minimo'] or 0.0)
        div_val = float(row['Dividendo Mensal'] or 0.0)
        mult_val = float(row['Relação Div / Sal Minimo'] or 0.0)

        sal_fmt = "R$ ••••••" if hide_values else format_brl(sal_val)
        div_fmt = "R$ ••••••" if hide_values else format_brl(div_val)
        mult_fmt = "••••••" if hide_values else f"{mult_val:,.2f}x".replace(",", "X").replace(".", ",").replace("X", ".")

        is_peak = (not hide_values and mult_val == max_mult and max_mult > 0 and len(df_indexador) > 1)
        div_color = "#00CC96" if is_peak else "#E6EDF3"

        if hide_values:
            badge_bg, badge_color = "rgba(255,255,255,0.06)", "#9E9E9E"
        elif mult_val >= 1.0:
            badge_bg, badge_color = "rgba(0, 204, 150, 0.14)", "#00CC96"
        else:
            badge_bg, badge_color = "rgba(61, 157, 243, 0.14)", "#3d9df3"

        rows_html.append(
            f'<tr style="border-bottom: 1px solid rgba(255,255,255,0.06);">'
            f'<td style="padding: 9px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-family: monospace; font-size: 0.84rem; white-space: nowrap;">{ano_str}</td>'
            f'<td style="padding: 9px 10px; text-align: right; color: #C9D1D9; font-size: 0.82rem; white-space: nowrap;">{sal_fmt}</td>'
            f'<td style="padding: 9px 10px; text-align: right; font-weight: 600; color: {div_color}; font-size: 0.84rem; white-space: nowrap;">{div_fmt}</td>'
            f'<td style="padding: 9px 10px; text-align: right; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 2px 9px; border-radius: 999px; background: {badge_bg}; color: {badge_color}; font-weight: 700; font-size: 0.78rem;">{mult_fmt}</span>'
            f'</td></tr>'
        )

    peak_fmt = "••••••" if hide_values else f"{max_mult:,.2f}x".replace(",", "X").replace(".", ",").replace("X", ".")
    qtd_anos = len(df_indexador)
    anos_lbl = "1 ano" if qtd_anos == 1 else f"{qtd_anos} anos"

    return (
        '<div style="border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; overflow: hidden; background: rgba(255,255,255,0.02); box-shadow: 0 4px 16px rgba(0,0,0,0.22);">'
        '<table style="width: 100%; border-collapse: collapse; margin: 0;">'
        '<thead>'
        '<tr style="background: rgba(255,255,255,0.05); border-bottom: 1px solid rgba(255,255,255,0.10);">'
        '<th style="padding: 10px 10px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Ano</th>'
        '<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Salário Mínimo</th>'
        '<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Dividendo Mensal</th>'
        '<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Div / Sal. Mín.</th>'
        '</tr>'
        '</thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        '<tfoot>'
        '<tr style="background: rgba(61, 157, 243, 0.10); border-top: 1px solid rgba(61, 157, 243, 0.25);">'
        '<td style="padding: 10px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.76rem; text-transform: uppercase; white-space: nowrap;">Pico</td>'
        f'<td colspan="2" style="padding: 10px 10px; text-align: left; font-size: 0.76rem; color: #9E9E9E; white-space: nowrap;">{anos_lbl}</td>'
        f'<td style="padding: 10px 10px; text-align: right; font-weight: 700; color: #00CC96; font-size: 0.84rem; white-space: nowrap;">{peak_fmt}</td>'
        '</tr>'
        '</tfoot>'
        '</table>'
        '</div>'
    )

def get_target_class_key_for_asset(row):
    """Mapeia o ativo para uma das 5 macroclasses de alocação de metas."""
    a_type = row['asset_type']
    ticker = str(row['ticker']).upper()
    if a_type == 'ETF' and ticker in db.CRYPTO_ETFS:
        return 'Criptos'
    if a_type in ['Ações', 'ETF', 'Fundo CETIP']:
        return 'Ações'
    if a_type == 'Fiis':
        return 'Fiis'
    if a_type == 'Cripto':
        return 'Criptos'
    if a_type == 'Renda Fixa':
        return 'Renda Fixa'
    if a_type in ['Stocks', 'Reits']:
        return 'Ativos Internacionais'
    return None

def compute_radar_winner(df, asset_types, user_targets, current_allocs_pct, current_total_value):
    """
    Calcula o ativo 'Melhor Compra' dentro de um grupo de tipos de ativos,
    retornando também o déficit em % e em R$ da sua macroclasse em relação à meta.
    Retorna None caso nenhum ativo seja elegível.
    """
    if df is None or df.empty:
        return None
    radar_df = df[(df['asset_type'].isin(asset_types)) & (df['quantity'] > 1e-5) & (df['current_value'] > 1e-5)].copy()
    if radar_df.empty:
        return None
    radar_df = radar_df.sort_values(by='current_value', ascending=True)

    def _is_row_eligible(row):
        if row['asset_type'] not in MANUAL_TYPES:
            if row['original_current_price'] >= row['price_ceiling']:
                return False
        t_key = get_target_class_key_for_asset(row)
        if t_key:
            t_pct = user_targets.get(t_key, 0.0)
            c_pct = current_allocs_pct.get(t_key, 0.0)
            return c_pct < t_pct
        return False

    radar_df['eligible'] = radar_df.apply(_is_row_eligible, axis=1)
    if not radar_df['eligible'].any():
        return None

    winner_row = radar_df[radar_df['eligible']].iloc[0]
    t_key = get_target_class_key_for_asset(winner_row)
    target_pct = float(user_targets.get(t_key, 0.0))
    current_pct = float(current_allocs_pct.get(t_key, 0.0))
    deficit_pct = max(0.0, target_pct - current_pct)
    deficit_brl = (deficit_pct / 100.0) * float(current_total_value)

    return {
        'ticker': format_ticker_for_display(winner_row['ticker']),
        'raw_ticker': winner_row['ticker'],
        'asset_type': winner_row['asset_type'],
        'target_class': t_key,
        'current_value': float(winner_row['current_value']),
        'current_pct': current_pct,
        'target_pct': target_pct,
        'deficit_pct': deficit_pct,
        'deficit_brl': deficit_brl
    }

def compare_radar_priorities(br_winner, us_winner):
    """
    Compara os vencedores dos quadros Brasil e Estados Unidos pelo maior déficit
    financeiro (R$) para atingir a meta de alocação da classe (desempatando pelo
    menor saldo atual em R$ do ativo).
    Retorna ('BR' | 'US' | None, dict_detalhes).
    """
    if br_winner and not us_winner:
        return 'BR', {'primary': br_winner, 'secondary': None, 'primary_region': 'Brasil', 'secondary_region': None}
    if us_winner and not br_winner:
        return 'US', {'primary': us_winner, 'secondary': None, 'primary_region': 'Estados Unidos', 'secondary_region': None}
    if not br_winner and not us_winner:
        return None, {'primary': None, 'secondary': None, 'primary_region': None, 'secondary_region': None}

    # Ambos existem: compara pelo maior déficit em R$ da classe (ou menor posição atual se empate)
    br_def = round(br_winner['deficit_brl'], 2)
    us_def = round(us_winner['deficit_brl'], 2)
    if br_def > us_def or (br_def == us_def and br_winner['current_value'] <= us_winner['current_value']):
        return 'BR', {
            'primary': br_winner,
            'secondary': us_winner,
            'primary_region': 'Brasil',
            'secondary_region': 'Estados Unidos'
        }
    else:
        return 'US', {
            'primary': us_winner,
            'secondary': br_winner,
            'primary_region': 'Estados Unidos',
            'secondary_region': 'Brasil'
        }
@st.dialog("Confirmar Exclusão", dismissible=False)
def confirm_delete_dialog(asset_id, ticker):
    st.warning(f"Tem certeza que deseja excluir o ativo **{format_ticker_for_display(ticker)}**?")
    st.write("Esta ação não poderá ser desfeita.")
    
    msg_container = st.empty()
    
    col_yes, col_no = st.columns(2)
    with col_yes:
        if st.button("Confirmar Exclusão", type="primary", use_container_width=True):
            loading_html = """
            <div style="background-color: rgba(59, 130, 246, 0.1); border: 1px solid #3b82f6; padding: 1rem; border-radius: 0.5rem; color: #60a5fa; font-weight: 500; display: flex; align-items: center; gap: 0.75rem; animation: pulse 1.5s infinite;">
                <span style="font-size: 1.2rem;">⏳</span> Aguarde... excluindo o ativo do portfólio
            </div>
            <style>
            @keyframes pulse {
                0%, 100% { opacity: 1; }
                50% { opacity: 0.5; }
            }
            </style>
            """
            msg_container.markdown(loading_html, unsafe_allow_html=True)
            time.sleep(1.5)
            db.delete_asset(asset_id, st.session_state.user_id)
            st.session_state.viewing_history = None
            st.session_state.table_key += 1
            st.rerun()
    with col_no:
        if st.button("Cancelar", use_container_width=True):
            st.session_state.show_confirm_delete = False
            st.rerun()

@st.dialog("Confirmar Exclusão de Operação", dismissible=False)
def confirm_delete_operation_dialog(op_data, asset_id):
    st.warning("Tem certeza que deseja excluir esta operação?")
    st.write(f"Data: {op_data['date']} | Quantidade: {op_data['quantity']} | Preço: {op_data['unit_price']}")
    
    col_yes, col_no = st.columns(2)
    with col_yes:
        if st.button("Confirmar Exclusão", type="primary", use_container_width=True):
            db.delete_asset_operation(op_data['id'], asset_id, st.session_state.user_id)
            st.session_state.viewing_history = db.get_asset_by_id(asset_id, st.session_state.user_id) # Atualiza dados do ativo no estado
            st.session_state.show_confirm_delete_op = False
            st.success("Operação excluída!")
            st.rerun()
    with col_no:
        if st.button("Cancelar", use_container_width=True):
            st.session_state.show_confirm_delete_op = False
            st.rerun()

@st.dialog("Ativos por Categoria", dismissible=True)
def dialog_assets_by_type(selected_type, assets_df):
    st.markdown(f"### Ativos na Categoria: {selected_type}")
    
    if selected_type == 'ETF/Cripto':
        filtered_df = assets_df[assets_df['asset_type'].isin(['ETF', 'Cripto']) & (assets_df['quantity'] > 1e-5)].copy()
    else:
        filtered_df = assets_df[(assets_df['asset_type'] == selected_type) & (assets_df['quantity'] > 1e-5)].copy()
    
    if filtered_df.empty:
        st.info("Nenhum ativo encontrado nesta categoria.")
    else:
        display_df = pd.DataFrame()
        display_df['Ticker'] = filtered_df['ticker'].apply(format_ticker_for_display)
        
        def format_qty_hist(qty, a_type):
            if a_type == 'Cripto':
                formatted = f"{qty:,.8f}".replace(",", "X").replace(".", ",").replace("X", ".")
                if "," in formatted: formatted = formatted.rstrip('0').rstrip(',')
                return formatted
            return f"{qty:,.0f}".replace(",", ".")
            
        display_df['Quantidade'] = filtered_df.apply(lambda x: format_qty_hist(x['quantity'], x['asset_type']), axis=1)
        display_df['Saldo Atual'] = filtered_df['current_value'].apply(format_brl)
        
        styled_df = display_df.style.set_properties(**{'text-align': 'center'}, subset=['Ticker', 'Quantidade']) \
                                    .set_properties(**{'text-align': 'right'}, subset=['Saldo Atual']) \
                                    .set_table_styles([dict(selector='th', props=[('text-align', 'center')])])
                                    
        st.dataframe(styled_df, hide_index=True, use_container_width=True)
        
        
    if st.button("Fechar", use_container_width=True):
        st.session_state.pie_dialog_handled = True
        st.rerun()

@st.dialog("Ativos por Setor", dismissible=True)
def dialog_rv_assets_by_sector(selected_sector, assets_df):
    st.markdown(f"<h3 style='text-align: center;'>Ativos no Setor: {selected_sector}</h3>", unsafe_allow_html=True)
    
    filtered_df = assets_df[(assets_df['sector'] == selected_sector) & (assets_df['quantity'] > 1e-5)].copy()
    
    if filtered_df.empty:
        st.info("Nenhum ativo encontrado neste setor.")
    else:
        display_df = pd.DataFrame()
        display_df['Ticker'] = filtered_df['ticker'].apply(format_ticker_for_display)
        
        def format_qty_hist(qty, a_type):
            if a_type == 'Cripto':
                formatted = f"{qty:,.8f}".replace(",", "X").replace(".", ",").replace("X", ".")
                if "," in formatted: formatted = formatted.rstrip('0').rstrip(',')
                return formatted
            return f"{qty:,.0f}".replace(",", ".")
            
        display_df['Quantidade'] = filtered_df.apply(lambda x: format_qty_hist(x['quantity'], x['asset_type']), axis=1)
        display_df['Saldo Atual'] = filtered_df['current_value'].apply(format_brl)
        
        styled_df = display_df.style.set_properties(**{'text-align': 'center'}, subset=['Ticker', 'Quantidade']) \
                                    .set_properties(**{'text-align': 'right'}, subset=['Saldo Atual']) \
                                    .set_table_styles([dict(selector='th', props=[('text-align', 'center')])])
                                    
        st.dataframe(styled_df, hide_index=True, use_container_width=True)
        
    if st.button("Fechar", use_container_width=True, key="btn_close_rv_sector_dialog"):
        st.session_state.rv_sector_dialog_handled = True
        st.rerun()

@st.dialog("FIIs por Segmento", dismissible=True)
def dialog_fii_assets_by_sector(selected_sector, assets_df):
    st.markdown(f"<h3 style='text-align: center;'>FIIs no Segmento: {selected_sector}</h3>", unsafe_allow_html=True)
    
    filtered_df = assets_df[(assets_df['sector'] == selected_sector) & (assets_df['quantity'] > 1e-5)].copy()
    
    if filtered_df.empty:
        st.info("Nenhum ativo encontrado neste setor.")
    else:
        display_df = pd.DataFrame()
        display_df['Ticker'] = filtered_df['ticker'].apply(format_ticker_for_display)
        
        def format_qty_hist(qty, a_type):
            if a_type == 'Cripto':
                formatted = f"{qty:,.8f}".replace(",", "X").replace(".", ",").replace("X", ".")
                if "," in formatted: formatted = formatted.rstrip('0').rstrip(',')
                return formatted
            return f"{qty:,.0f}".replace(",", ".")
            
        display_df['Quantidade'] = filtered_df.apply(lambda x: format_qty_hist(x['quantity'], x['asset_type']), axis=1)
        display_df['Saldo Atual'] = filtered_df['current_value'].apply(format_brl)
        
        styled_df = display_df.style.set_properties(**{'text-align': 'center'}, subset=['Ticker', 'Quantidade']) \
                                    .set_properties(**{'text-align': 'right'}, subset=['Saldo Atual']) \
                                    .set_table_styles([dict(selector='th', props=[('text-align', 'center')])])
                                    
        st.dataframe(styled_df, hide_index=True, use_container_width=True)
        
    if st.button("Fechar", use_container_width=True, key="btn_close_fii_sector_dialog"):
        st.session_state.fii_sector_dialog_handled = True
        st.rerun()

@st.dialog("FIIs por Classe", dismissible=True)
def dialog_fiis_by_class(selected_class, chart_df):
    st.markdown(f"<h3 style='text-align: center;'>FIIs na Classe: {selected_class}</h3>", unsafe_allow_html=True)
    
    filtered_df = chart_df[chart_df['classe'] == selected_class].copy()
    
    if filtered_df.empty:
        st.info("Nenhum FII encontrado nesta classe.")
    else:
        display_df = pd.DataFrame()
        display_df['Ticker'] = filtered_df['ticker'].apply(format_ticker_for_display)
        
        def format_qty_hist(qty, a_type):
            return f"{qty:,.0f}".replace(",", ".")
            
        display_df['Quantidade'] = filtered_df.apply(lambda x: format_qty_hist(x['quantity'], x['asset_type']), axis=1)
        display_df['Saldo Atual'] = filtered_df['current_value'].apply(format_brl)
        
        styled_df = display_df.style.set_properties(**{'text-align': 'center'}, subset=['Ticker', 'Quantidade']) \
                                    .set_properties(**{'text-align': 'right'}, subset=['Saldo Atual']) \
                                    .set_table_styles([dict(selector='th', props=[('text-align', 'center')])])
                                    
        st.dataframe(styled_df, hide_index=True, use_container_width=True)
        
    if st.button("Fechar", use_container_width=True):
        st.session_state.fii_class_dialog_handled = True
        st.rerun()


@st.dialog("Confirmação de Fundo CETIP", dismissible=False)
def dialog_cetip_question():
    ticker_duvida = str(st.session_state.get('cetip_question_ticker', '')).upper()
    raw_name = str(st.session_state.get('cetip_raw_name', '')).upper()
    st.warning(f"⚠️ O ativo informado ('{ticker_duvida}') não foi localizado como Renda Variável nas bolsas públicas (B3/NYSE).")
    st.markdown(f"**O ativo '{raw_name}' é um fundo de investimentos do tipo CETIP (ativo não listado na B3 ou NYSE)?**")
    
    col_yes, col_no = st.columns(2)
    with col_yes:
        if st.button("SIM", type="primary", use_container_width=True):
            st.session_state.new_asset_name_input = raw_name
            st.session_state.new_asset_category_radio = "Fundo CETIP"
            st.session_state.show_cetip_question = False
            st.session_state.cetip_question_ticker = None
            st.session_state.cetip_raw_name = None
            st.session_state.show_add_asset_dialog = True
            st.rerun()
    with col_no:
        if st.button("NÃO", type="secondary", use_container_width=True):
            st.session_state.new_asset_name_input = ""
            st.session_state.new_asset_category_radio = "Renda Variável"
            st.session_state.show_cetip_question = False
            st.session_state.cetip_question_ticker = None
            st.session_state.cetip_raw_name = None
            st.session_state.show_add_asset_dialog = True
            st.rerun()

@st.dialog("Adicionar novo ativo", dismissible=False)
def dialog_adicionar_novo_ativo():

    cat_options = ["Renda Variável", "Renda Fixa", "Fundo CETIP"]
    categoria = st.radio("Selecione a Categoria", cat_options, key="new_asset_category_radio", horizontal=True)
    
    nome = st.text_input("Nome do Ativo", key="new_asset_name_input")
    
    # Campo de Moeda (v1.2.1) - Obrigatório para Renda Variável
    moeda_default = 0 # BRL
    if categoria == "Renda Variável" and nome:
        # Tenta inferir para sugerir um default inteligente
        clean_temp = nome.strip().upper()
        if len(clean_temp) >= 4 and "." not in clean_temp and clean_temp not in ['BTC', 'ETH', 'SOL', 'USDT', 'USDC']:
            clean_temp += ".SA"
        tipo_temp = infer_asset_type(clean_temp)
        if tipo_temp in ['Stocks', 'Reits']:
            moeda_default = 1 # USD
            
    moeda = st.selectbox("Moeda de Origem", ["BRL", "USD"], index=moeda_default, help="Selecione a moeda em que você registra suas operações para este ativo.")
    msg_container = st.empty()
    
    if categoria in ["Renda Fixa", "Fundo CETIP"]:
        tipo_manual = categoria
            
        saldo = st.number_input("Saldo Atualizado (R$)", min_value=0.0, format="%.2f")
        st.markdown("")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Confirmar", type="primary", use_container_width=True):
                if nome:
                    loading_html = """
                    <div style="background-color: rgba(59, 130, 246, 0.1); border: 1px solid #3b82f6; padding: 1rem; border-radius: 0.5rem; color: #60a5fa; font-weight: 500; display: flex; align-items: center; gap: 0.75rem; animation: pulse 1.5s infinite;">
                        <span style="font-size: 1.2rem;">⏳</span> Aguarde... adicionando o novo ativo em seu portfólio
                    </div>
                    <style>
                    @keyframes pulse {
                        0%, 100% { opacity: 1; }
                        50% { opacity: 0.5; }
                    }
                    </style>
                    """
                    msg_container.markdown(loading_html, unsafe_allow_html=True)
                    time.sleep(1.5)
                    clean_name = nome.strip().upper()
                    db.add_or_update_fixed_income_asset(clean_name, saldo, st.session_state.user_id, asset_type=tipo_manual)
                    
                    with db.get_db_connection() as conn:
                        cursor = conn.cursor()
                        cursor.execute("SELECT * FROM assets WHERE ticker = %s AND user_id = %s", (clean_name, st.session_state.user_id))
                        row = cursor.fetchone()
                        if row:
                            asset_data = {
                                'id': row[0],
                                'ticker': row[1],
                                'asset_type': row[2],
                                'quantity': row[3],
                                'average_price': row[4],
                                'price_ceiling': row[5],
                                'fair_value': row[6],
                                'currency': row[8]
                            }
                            asset_data['original_current_price'] = row[4]
                            asset_data['current_price'] = row[4]
                            
                            st.session_state.viewing_history = asset_data
                            st.session_state.navigation_tab = "Detalhe do Ativo"
                            st.session_state.scroll_to_top = True
                    st.rerun()
                else:
                    st.error("Informe o nome do ativo.")
        with col2:
            if st.button("Cancelar", use_container_width=True):
                st.rerun()
    else:
        st.info("Ativos brasileiros (Ações/Fiis) recebem o sufixo .SA automaticamente. Para Stocks/Reits/Cripto, digite o ticker completo.")
        st.markdown("")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Confirmar", type="primary", use_container_width=True):
                if nome:
                    loading_html = """
                    <div style="background-color: rgba(59, 130, 246, 0.1); border: 1px solid #3b82f6; padding: 1rem; border-radius: 0.5rem; color: #60a5fa; font-weight: 500; display: flex; align-items: center; gap: 0.75rem; animation: pulse 1.5s infinite;">
                        <span style="font-size: 1.2rem;">⏳</span> Aguarde... adicionando o novo ativo em seu portfólio
                    </div>
                    <style>
                    @keyframes pulse {
                        0%, 100% { opacity: 1; }
                        50% { opacity: 0.5; }
                    }
                    </style>
                    """
                    msg_container.markdown(loading_html, unsafe_allow_html=True)
                    time.sleep(1.5)
                    clean_name = nome.strip().upper()
                    # Lógica de sufixo .SA (Ações e Fiis)
                    if len(clean_name) >= 4 and "." not in clean_name:
                        # Se não for Cripto conhecido sem hífen
                        if clean_name not in ['BTC', 'ETH', 'SOL', 'USDT', 'USDC']:
                            clean_name += ".SA"
                    
                    tipo_inicial = infer_asset_type(clean_name)
                    # Se for renda variável, valida a cotação ANTES de inserir no BD
                    live_native = 0.0
                    live_brl = 0.0
                    if tipo_inicial not in MANUAL_TYPES:
                        ticker_to_fetch = clean_name
                        if tipo_inicial == 'Cripto' and '-' not in clean_name:
                            ticker_to_fetch = f"{clean_name}-USD"
                            
                        try:
                            prices = svc.fetch_current_prices([ticker_to_fetch], st.session_state.refresh_id)
                            live_native = prices.get(ticker_to_fetch, 0.0)
                            
                            if tipo_inicial in ['Cripto', 'Stocks', 'Reits']:
                                cot = svc.get_usd_brl_rate(st.session_state.refresh_id)
                                live_brl = live_native * cot if cot > 0 else 0.0
                            else:
                                live_brl = live_native
                        except Exception as e:
                            import logging
                            logging.warning(f"Aviso ao buscar preço de {ticker_to_fetch}: {e}")
                        
                        if live_native <= 0.0:
                            msg_container.empty()
                            st.session_state.cetip_question_ticker = clean_name
                            st.session_state.cetip_raw_name = nome
                            st.session_state.show_cetip_question = True
                            st.rerun()
                            
                    # Adiciona ou recupera o ativo
                    db.add_empty_asset(clean_name, tipo_inicial, st.session_state.user_id, currency=moeda)
                    
                    # Busca os dados carregados do BD para garantir consistência
                    with db.get_db_connection() as conn:
                        cursor = conn.cursor()
                        cursor.execute("SELECT * FROM assets WHERE ticker = %s AND user_id = %s", (clean_name, st.session_state.user_id))
                        row = cursor.fetchone()
                        if row:
                            asset_data = {
                                'id': row[0],
                                'ticker': row[1],
                                'asset_type': row[2],
                                'quantity': row[3],
                                'average_price': row[4],
                                'price_ceiling': row[5],
                                'fair_value': row[6],
                                'currency': row[8]
                            }
                            
                            if tipo_inicial not in MANUAL_TYPES:
                                asset_data['original_current_price'] = live_native
                                asset_data['current_price'] = live_brl

                            st.session_state.viewing_history = asset_data
                            st.session_state.navigation_tab = "Detalhe do Ativo"
                            st.session_state.scroll_to_top = True
                            st.rerun()
                else:
                    st.error("Informe o nome do ativo.")
        with col2:
            if st.button("Cancelar", use_container_width=True):
                st.rerun()


# Lógica de detalhes migrada para views/asset_detail.py

# Inicializa o banco de dados

def render_visao_geral_view():
    # Gatilhos de Diálogos baseados em Estado
    if st.session_state.get('show_add_asset_dialog', False):
        st.session_state.show_add_asset_dialog = False
        dialog_adicionar_novo_ativo()
        
    if st.session_state.get('show_cetip_question', False):
        dialog_cetip_question()

    # HEADER INTERNALIZED - This forces a native scroll reset on navigation
    render_top_header("Ativos Financeiros", "Controle de investimentos e análise de performance em tempo real.")

    # Renderiza Visão Geral

    assets_df = db.get_all_assets(st.session_state.user_id)
    if assets_df.empty:
        st.info("O seu portfólio está vazio no momento. Comece adicionando o seu primeiro ativo!")
        if st.button("Adicionar novo ativo", type="primary", key="btn_add_first_asset"):
            st.session_state.new_asset_name_input = ""
            st.session_state.new_asset_category_radio = "Renda Variável"
            st.session_state.show_add_asset_dialog = True
            st.rerun()
    else:
        # Buscar preços atualizados apenas para ativos com custódia ativa (quantity > 0)
        # Para Renda Fixa e Fundo CETIP, MVP: usamos o preço médio como valor atual (sem flutuação de mercado via YF)
        active_market_assets = assets_df[
            (~assets_df['asset_type'].isin(MANUAL_TYPES)) &
            (assets_df['quantity'].abs() > 1e-5)
        ]
        tickers_to_fetch = active_market_assets['ticker'].unique().tolist()
        
        # Mapeamento de tickers para busca no Yahoo Finance
        ticker_fetch_map = {}
        tickers_br = []
        tickers_us = []
        tickers_crypto = []
        dy_tickers = []
        DY_ELIGIBLE_TYPES = {'Ações', 'Fiis', 'Reits', 'Stocks', 'ETF'}

        for t in tickers_to_fetch:
            asset_r = active_market_assets[active_market_assets['ticker'] == t].iloc[0]
            a_type = asset_r['asset_type']
            
            if a_type == 'Cripto':
                yf_t = f"{t}-USD" if '-' not in t else t
                ticker_fetch_map[t] = yf_t
                tickers_crypto.append(yf_t)
            elif a_type in ['Stocks', 'Reits']:
                yf_t = t
                ticker_fetch_map[t] = yf_t
                tickers_us.append(yf_t)
            else: # Ações, Fiis, ETF
                yf_t = t if (t.endswith('.SA') or '.' in t) else f"{t}.SA"
                ticker_fetch_map[t] = yf_t
                tickers_br.append(yf_t)

            if a_type in DY_ELIGIBLE_TYPES:
                dy_tickers.append(yf_t)
    
        # Determina a lista completa de tickers de mercado a serem consultados
        all_tickers = list(set(tickers_br + tickers_us + tickers_crypto))
        dy_tickers = list(set(dy_tickers))
        m_status = get_market_status()
        is_first_load = st.session_state.get('is_first_load', True)
        market_open = any(m_status.values())
        refresh_id = st.session_state.refresh_id

        def _load_market_data():
            prices_res = svc.fetch_current_prices(
                all_tickers,
                refresh_id,
                is_first_load=is_first_load,
                respect_market_hours=True
            )
            dy_res = svc.fetch_dividend_yields(
                dy_tickers,
                refresh_id,
                is_first_load=is_first_load,
                respect_market_hours=True
            )
            assets_tuple = (tuple(assets_df['ticker'].tolist()), tuple(assets_df['asset_type'].tolist()))
            sectors_res = svc.fetch_asset_sectors(assets_tuple, is_first_load)
            usd_res = svc.get_usd_brl_rate(refresh_id, is_first_load)
            btc_res = svc.get_btc_usd_rate(refresh_id, is_first_load)
            ibov_res = svc.get_ibov(refresh_id, is_first_load)
            return prices_res, dy_res, sectors_res, usd_res, btc_res, ibov_res

        if is_first_load or market_open:
            with st.spinner("Buscando preços atualizados..."):
                current_prices, dy_dict, sectors_dict, usd_to_brl_rate, btc_to_usd_rate, ibov_points = _load_market_data()
                # Após a carga inicial de todos os dados e indicadores, desmarca a flag
                st.session_state.is_first_load = False
        else:
            current_prices, dy_dict, sectors_dict, usd_to_brl_rate, btc_to_usd_rate, ibov_points = _load_market_data()
            
        # Alerta de Mercados Fechados
        closed_markets = []
        if not m_status['BR'] and (tickers_br or assets_df[assets_df['asset_type'].isin(MANUAL_TYPES)].empty == False):
            closed_markets.append("Brasil (B3)")
        if not m_status['US'] and tickers_us:
            closed_markets.append("EUA (NYSE/NASDAQ)")
            
        if closed_markets:
            st.info(f"ℹ️ **Auto-refresh pausado:** {', '.join(closed_markets)} - Mercado Fechado no momento.", icon="🕒")

        st.markdown("### 🏛️ Indicadores de Mercado")
        col_ind1, col_ind2, col_ind3 = st.columns(3)
        with col_ind1: create_card("Dólar (USD/BRL)", format_brl(usd_to_brl_rate))
        
        # Formatação BTC com padrão BRL: Ponto para milhares, vírgula para decimais
        btc_formatted = f"US$ {btc_to_usd_rate:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        with col_ind2: create_card("Bitcoin (BTC/USD)", btc_formatted)
        
        with col_ind3: create_card("IBOVESPA", f"{ibov_points:,.0f} pts".replace(",", "."))
            
        st.markdown("---")
        
        # Função para determinar o preco atual na tabela original
        def get_current_price(row):
            if row['asset_type'] in MANUAL_TYPES:
                return row['average_price']  # MVP Renda Fixa / Fundo CETIP (não sofre variação em tempo real via yahoo)
            
            # Usa o mapeamento para pegar o preço correto do dicionário
            ticker = row['ticker']
            yf_ticker = ticker_fetch_map.get(ticker, ticker)
            return current_prices.get(yf_ticker, 0.0)
    
        # Adiciona os preços diretos da fonte (em suas moedas originais da busca)
        assets_df['original_current_price'] = assets_df.apply(get_current_price, axis=1)
        
        # Alerta se houver ativos com cotação indisponível no Yahoo Finance
        missing_market_quotes = []
        for _, row in assets_df.iterrows():
            if row['asset_type'] not in MANUAL_TYPES and abs(row['quantity']) > 1e-5 and row['original_current_price'] <= 0.0:
                missing_market_quotes.append(format_ticker_for_display(row['ticker']))
        
        if missing_market_quotes:
            st.warning(
                f"**Cotação temporariamente indisponível:** Não foi possível obter a cotação no Yahoo Finance para: **{', '.join(missing_market_quotes)}**. "
                "O saldo e a rentabilidade da carteira podem estar desatualizados temporariamente.",
                icon="⚠️"
            )

        # Função para converter valores em USD para BRL
        foreign_input_types = ['Stocks', 'Reits'] # Cripto é BRL por padrão no input (preço médio)
        foreign_market_types = ['Cripto', 'Stocks', 'Reits'] # Cripto vem do YF em USD (BTC-USD)
        
        def apply_exchange_rate(row, column_name, is_market_price=False):
            val = row[column_name]
            # Usa agora o campo explícito 'currency' (v1.2.1)
            # is_market_price refere-se à cotação vinda do YF
            # Para Stocks/Reits/Cripto, o YF sempre retorna em USD ou moeda nativa internacional (que tratamos como USD no MVP)
            if row['currency'] == 'USD' or (is_market_price and row['asset_type'] in ['Cripto', 'Stocks', 'Reits']):
                # Se o registro é em BRL mas o mercado é USD (Cripto), converte mercado para BRL
                # Se o registro é em USD, converte o valor final para BRL para o Dashboard
                return val * usd_to_brl_rate
            return val
        
        # Aplica a conversão para BRL onde for necessário (transformando as métricas base para Reais)
        assets_df['average_price_brl'] = assets_df.apply(lambda row: apply_exchange_rate(row, 'average_price', is_market_price=False), axis=1)
        assets_df['current_price'] = assets_df.apply(lambda row: apply_exchange_rate(row, 'original_current_price', is_market_price=True), axis=1)
        
        # Mapeia Setores
        assets_df['sector'] = assets_df['ticker'].map(sectors_dict)
        
        # Recalcula totais usando EXCLUSIVAMENTE variáveis convertidas em BRL
        assets_df['total_invested'] = assets_df['quantity'] * assets_df['average_price_brl']
        assets_df['current_value'] = assets_df['quantity'] * assets_df['current_price']
        
        # Otimização: Busca TODOS os históricos de ações em um ÚNICO Round-Trip para combater o N+1
        all_histories_df = db.get_all_asset_histories(st.session_state.user_id)
        
        def calculate_asset_totals(row):
            base_invested = row['quantity'] * row['average_price_brl']
            base_profit = row['current_value'] - base_invested
            
            if row['asset_type'] in MANUAL_TYPES:
                if abs(row['quantity']) < 1e-5:
                    return pd.Series({'profit_loss': 0.0, 'total_invested': 0.0})
                return pd.Series({'profit_loss': 0.0, 'total_invested': base_invested})
                
            if not all_histories_df.empty:
                history_df = all_histories_df[all_histories_df['asset_id'] == row['id']].copy()
            else:
                history_df = pd.DataFrame()
            
            if history_df.empty:
                if abs(row['quantity']) < 1e-5:
                    return pd.Series({'profit_loss': 0.0, 'total_invested': 0.0})
                return pd.Series({'profit_loss': base_profit, 'total_invested': base_invested})
                
            def convert_to_brl(val):
                if row['currency'] == 'USD':
                    return val * usd_to_brl_rate
                return val
    
            history_df['unit_price_brl'] = history_df['unit_price'].apply(convert_to_brl)
            history_df['valor_operacao'] = history_df['quantity'] * history_df['unit_price_brl']
            history_df['valor_atualizado'] = history_df['quantity'] * row['current_price']
            history_df['lucro_prejuizo'] = history_df['valor_atualizado'] - history_df['valor_operacao']
            
            if abs(row['quantity']) < 1e-5:
                return pd.Series({
                    'profit_loss': history_df['lucro_prejuizo'].sum(),
                    'total_invested': 0.0
                })
            
            return pd.Series({
                'profit_loss': history_df['lucro_prejuizo'].sum(),
                'total_invested': history_df['valor_operacao'].sum()
            })
    
        totals_df = assets_df.apply(calculate_asset_totals, axis=1)
        assets_df['profit_loss'] = totals_df['profit_loss']
        assets_df['total_invested'] = totals_df['total_invested']
        assets_df['profit_loss_pct'] = (assets_df['profit_loss'] / assets_df['total_invested'] * 100).fillna(0.0).replace([float('inf'), float('-inf')], 0.0)
    
        # Resumo Geral
        total_invested = assets_df['total_invested'].sum()
        current_total_value = assets_df['current_value'].sum()
        st.session_state.current_total_value = current_total_value
        
        # Busca Alocações de Meta do Usuário para o Balanceamento
        user_targets = db.get_user_allocations(st.session_state.user_id)
        
        # Calcula Percentuais Atuais por Classe para validar "Melhor Compra"
        current_allocs_pct = {}
        if current_total_value > 0:
            is_crypto_etf_mask = (assets_df['asset_type'] == 'ETF') & assets_df['ticker'].str.upper().isin(db.CRYPTO_ETFS)
            is_acoes = assets_df['asset_type'].isin(['Ações', 'ETF', 'Fundo CETIP']) & ~is_crypto_etf_mask
            is_criptos = (assets_df['asset_type'] == 'Cripto') | is_crypto_etf_mask
            
            current_allocs_pct['Ações'] = (assets_df[is_acoes]['current_value'].sum() / current_total_value) * 100
            current_allocs_pct['Fiis'] = (assets_df[assets_df['asset_type'] == 'Fiis']['current_value'].sum() / current_total_value) * 100
            current_allocs_pct['Criptos'] = (assets_df[is_criptos]['current_value'].sum() / current_total_value) * 100
            current_allocs_pct['Renda Fixa'] = (assets_df[assets_df['asset_type'] == 'Renda Fixa']['current_value'].sum() / current_total_value) * 100
            current_allocs_pct['Ativos Internacionais'] = (assets_df[assets_df['asset_type'].isin(['Stocks', 'Reits'])]['current_value'].sum() / current_total_value) * 100
        else:
            current_allocs_pct = {k: 0.0 for k in user_targets.keys()}
        
        # Salva no session_state para que outros componentes (diálogos) possam acessar sem recalcular
        st.session_state.current_allocs_pct = current_allocs_pct
        
        # Busca todos os proventos globais
        global_total_proventos = db.get_all_total_proventos(st.session_state.user_id)
        df_prov_dict = db.get_total_proventos_all_tickers(st.session_state.user_id)
        
        # Retorno Total = Lucro/Prejuízo + Proventos Globais
        total_profit_loss = assets_df['profit_loss'].sum() + global_total_proventos
        total_profit_loss_pct = (total_profit_loss / total_invested * 100) if total_invested > 0 else 0
        
        total_renda_fixa = assets_df[assets_df['asset_type'] == 'Renda Fixa']['current_value'].sum()
        total_renda_variavel = assets_df[assets_df['asset_type'] != 'Renda Fixa']['current_value'].sum()
        
        # Calcular o total de ações/FIIs/Reits/Stocks/ETFs (ignora Cripto e Renda Fixa)
        tipos_acoes = ['Ações', 'Fiis', 'ETF', 'Stocks', 'Reits']
        total_qtd_acoes = assets_df[assets_df['asset_type'].isin(tipos_acoes)]['quantity'].sum()
    
        st.markdown("### 💰 Valores Sumarizados")
        
        # Primeira linha com 4 colunas
        col1, col2, col3, col4 = st.columns(4)
        
        with col1: create_card("Total Investido", format_brl(total_invested))
        
        # Saldo Atual não tem mais percentual delta (conforme user anterior, ou mantemos?)
        # O user pediu para acrescentar percentual no Retorno Total.
        with col2: create_card("Saldo Atual", format_brl(current_total_value))
        
        with col3: create_card("Total de Proventos", format_brl(global_total_proventos))
        
        profit_pct_formatted = f"{total_profit_loss_pct:,.2f}%".replace(".", ",")
        with col4: create_card("Retorno Total", format_brl(total_profit_loss), profit_pct_formatted)
        
        # Segunda linha com 3 colunas para os totais de Renda Fixa, Variável e Qtd de Ações
        col5, col6, col7 = st.columns(3)
        
        with col5: create_card("Total Renda Fixa", format_brl(total_renda_fixa))
        with col6: create_card("Total Renda Variável", format_brl(total_renda_variavel))
        
        # Qtd. formatada com ponto de milhares e sem decimais
        qtd_formatted = f"{total_qtd_acoes:,.0f}".replace(",", ".")
        with col7: create_card("Quantidade de Ações/Fiis", qtd_formatted)
    
        st.markdown("---")
    
        # Calcula o peso de cada ativo em relação ao saldo total
        assets_df['weight_pct'] = (assets_df['current_value'] / current_total_value) * 100 if current_total_value > 0 else 0
        assets_df['orientation'] = "Em construção"
    
        # Exibindo os dados de forma tabular
        st.markdown('<h3 style="text-align: center; color: #ffffff; margin-bottom: 0.5rem;">Meus Ativos</h3>', unsafe_allow_html=True)
        tab_meus_ativos, tab_performance_prov = st.tabs(["Meus Ativos", "Performance de Ativos"])
        
        display_df = assets_df[['id', 'ticker', 'asset_type', 'quantity', 'average_price_brl', 'current_price', 'current_value', 'weight_pct', 'orientation']].copy()
        display_df.columns = ['ID', 'Ticker', 'Tipo', 'Qtd', 'Preço Médio', 'Preço Atual', 'Valor Atual', 'Peso %', 'Orientação']
        
        # Formata como strings direto no dataframe para o st.dataframe permitir sort (ordenação) nativamente
        display_df['Preço Médio'] = display_df['Preço Médio'].apply(format_brl)
        display_df['Preço Atual'] = display_df['Preço Atual'].apply(format_brl)
        display_df['Valor Atual'] = display_df['Valor Atual'].apply(format_brl)
        display_df['Peso %'] = display_df['Peso %'].apply(lambda x: f"{x:,.2f}%".replace(".", ","))
        
        # Quantidade formata 8 casas decimais para Cripto, 0 para o resto (como texto)
        def format_qty(row):
            if row['Tipo'] == 'Cripto':
                return f"{row['Qtd']:.8f}".rstrip('0').rstrip('.')
            return f"{row['Qtd']:.0f}"
        
        display_df['Qtd'] = display_df.apply(format_qty, axis=1)
        
        # Substitui os valores irrelevantes para Renda Fixa por 'N/A'
        is_rf = display_df['Tipo'].isin(MANUAL_TYPES)
        cols_to_na = ['Qtd', 'Preço Médio', 'Preço Atual']
        for col in cols_to_na:
            display_df.loc[is_rf, col] = 'N/A'
            
        def format_brl_custom(val, is_currency=True):
            if pd.isna(val) or val == 0: 
                return "R$ 0,00" if is_currency else "0,00"
            formatted = f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            return f"R$ {formatted}" if is_currency else formatted

        def format_usd_custom(val, is_currency=True):
            if pd.isna(val) or val == 0: 
                return "$ 0,00" if is_currency else "0,00"
            formatted = f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            return f"$ {formatted}" if is_currency else formatted
    
        def format_qty_table(row):
            if row['asset_type'] == 'Cripto':
                formatted = f"{row['quantity']:,.8f}".replace(",", "X").replace(".", ",").replace("X", ".")
                if "," in formatted:
                    formatted = formatted.rstrip('0').rstrip(',')
                return formatted
            return f"{row['quantity']:,.0f}".replace(",", ".")
    
        # --- TABELA DE ATIVOS: UNIFICADA COM OPERAÇÕES INDIVIDUAIS PARA CRIPTO ---
        all_rows = []
        
        for _, asset in assets_df.iterrows():
            if abs(asset['quantity']) < 1e-5:
                continue
            val_op = asset['total_invested']
            val_at = asset['current_value']
            
            # Lógica de Orientação
            if asset['asset_type'] in MANUAL_TYPES:
                orientation = "COMPRA"
            else:
                price_ceiling = asset.get('price_ceiling', 0)
                current_price_orig = asset['original_current_price']
                orientation = "COMPRA" if current_price_orig <= price_ceiling else "AGUARDE"
            
            all_rows.append({
                'id': asset['id'],
                'ticker': asset['ticker'],
                'Tipo': asset['asset_type'],
                'Quantidade': asset['quantity'],
                'Preço': asset['average_price_brl'],
                'Valor da operação': val_op,
                'Cotação Atual': current_price_orig,
                'Valor atualizado': val_at,
                'Orientação': orientation,
                'Lucro / Prejuízo': asset['profit_loss'],
                'Peso %': asset['weight_pct'],
                'currency': asset['currency']
            })
        
        cols = [
            'id', 'ticker', 'Tipo', 'Quantidade', 'Preço', 'Valor da operação',
            'Cotação Atual', 'Valor atualizado', 'Orientação', 'Lucro / Prejuízo',
            'Peso %', 'currency'
        ]
        unified_df = pd.DataFrame(all_rows, columns=cols)
        if not unified_df.empty:
            unified_df = unified_df.sort_values(by='ticker', ascending=True).reset_index(drop=True)
        
        # Formatação para exibição
        display_unified = unified_df.copy()
        display_unified['ticker'] = display_unified['ticker'].apply(format_ticker_for_display)
        
        def format_qty_unified(row):
            if st.session_state.get('hide_values', False): return "••••••"
            if row['Tipo'] == 'Cripto':
                formatted = f"{row['Quantidade']:,.8f}".replace(",", "X").replace(".", ",").replace("X", ".")
                if "," in formatted:
                    formatted = formatted.rstrip('0').rstrip(',')
                return formatted
            if row['Tipo'] in MANUAL_TYPES:
                return 'N/A'
            return f"{row['Quantidade']:,.0f}".replace(",", ".")
    
        display_unified['Qtd'] = display_unified.apply(format_qty_unified, axis=1)
        
        def format_usage_currency(row):
            if st.session_state.get('hide_values', False):
                return "$ ••••••" if row['currency'] == 'USD' else "R$ ••••••"
            val = row['Cotação Atual']
            if row['currency'] == 'USD':
                return f"$ {val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            elif row['Tipo'] in MANUAL_TYPES:
                return 'N/A'
            else:
                return f"R$ {val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    
        display_unified['Cotação Atual Display'] = display_unified.apply(format_usage_currency, axis=1)
        
        is_hidden = st.session_state.get('hide_values', False)
        def safe_format_brl(val):
            return "R$ ••••••" if is_hidden else format_brl_custom(val)
        def safe_format_peso(val):
            return "••••••" if is_hidden else f"{val:,.2f}%".replace(".", ",")

        display_unified['Preço Unit.'] = display_unified['Preço'].apply(safe_format_brl)
        display_unified['Vlr. Operação'] = display_unified['Valor da operação'].apply(safe_format_brl)
        display_unified['Vlr. Atualizado'] = display_unified['Valor atualizado'].apply(safe_format_brl)
        display_unified['Peso %'] = display_unified['Peso %'].apply(safe_format_peso)
        
        final_cols = ['ticker', 'Tipo', 'Qtd', 'Cotação Atual Display', 'Vlr. Atualizado', 'Orientação', 'Peso %']
        final_df = display_unified[final_cols]
        final_df.columns = ['Ativo', 'Tipo', 'Quantidade', 'Cotação Atual', 'Valor atualizado', 'Orientação', 'Peso %']
        
        def style_orientation_cells(val):
            if val == "COMPRA":
                return 'background-color: #00CC96; color: white; font-weight: bold; text-align: center;'
            elif val == "AGUARDE":
                return 'background-color: #EF553B; color: white; font-weight: bold; text-align: center;'
            return ''
    
        styled_final_df = final_df.style.map(style_orientation_cells, subset=['Orientação'])
        
        styled_final_df = styled_final_df.set_properties(**{'text-align': 'center'}, subset=['Ativo', 'Tipo', 'Quantidade', 'Orientação']) \
                                         .set_properties(**{'text-align': 'right'}, subset=['Cotação Atual', 'Valor atualizado', 'Peso %']) \
                                         .set_table_styles([dict(selector='th', props=[('text-align', 'center')])])
        
        # --- ABA 1: MEUS ATIVOS ---
        with tab_meus_ativos:
            if unified_df.empty:
                st.info("Nenhum ativo ativo na carteira.")
            else:
                clicked_meus_id = render_clickable_table(
                    build_meus_ativos_table_html(unified_df, hide_values=is_hidden),
                    key=f"meus_ativos_clickable_{st.session_state.table_key}",
                )
                if clicked_meus_id:
                    matched_assets = assets_df[assets_df['id'].astype(str) == str(clicked_meus_id)]
                    if not matched_assets.empty:
                        asset_data = matched_assets.iloc[0]
                        st.session_state.table_key = st.session_state.get('table_key', 0) + 1
                        st.session_state.viewing_history = asset_data.to_dict()
                        st.session_state.navigation_tab = "Detalhe do Ativo"
                        st.session_state.scroll_to_top = True
                        st.rerun()

        # --- ABA 2: PERFORMANCE E PROVENTOS ---
        with tab_performance_prov:
            target_types = ['Ações', 'Fiis', 'Reits', 'Stocks', 'ETF']
            perf_rows = []
            
            if not unified_df.empty:
                all_proventos_df = db.get_proventos(st.session_state.user_id)
                for _, u_row in unified_df.iterrows():
                    if u_row['Tipo'] not in target_types:
                        continue
                        
                    asset_id = u_row['id']
                    asset = assets_df[assets_df['id'] == asset_id].iloc[0]
                    ticker = asset['ticker']
                    a_type = asset['asset_type']
                    history_df = all_histories_df[all_histories_df['asset_id'] == asset_id] if not all_histories_df.empty else pd.DataFrame()
                    
                    total_investido_val = u_row['Valor da operação']
                    total_ativo_val = u_row['Valor atualizado']
                        
                    total_proventos_brl = 0.0
                    if not all_proventos_df.empty and ticker in all_proventos_df['ticker'].values:
                        p_df = all_proventos_df[all_proventos_df['ticker'] == ticker].copy()
                        p_df = p_df[p_df['valor'] > 0]
                        if not history_df.empty:
                            history_dates = pd.to_datetime(history_df['date'])
                            min_date = history_dates.min()
                            year_min, month_min = min_date.year, min_date.month
                            p_df = p_df[
                                (p_df['ano'] > year_min) | 
                                ((p_df['ano'] == year_min) & (p_df['mes'] >= month_min))
                            ]
                            if abs(u_row['Quantidade']) < 1e-5 and not p_df.empty:
                                max_date = history_dates.max()
                                year_max, month_max = max_date.year, max_date.month
                                p_df = p_df[
                                    (p_df['ano'] < year_max) | 
                                    ((p_df['ano'] == year_max) & (p_df['mes'] <= month_max))
                                ]
                        total_proventos_brl = float(p_df['valor'].sum())
                        
                    total_proventos_val = total_proventos_brl
                    
                    retorno_total_val = (total_ativo_val - total_investido_val) + total_proventos_val
                    retorno_total_pct = (retorno_total_val / total_investido_val * 100) if total_investido_val > 0 else 0.0
                    
                    yoc_val = (total_proventos_val / total_investido_val * 100) if total_investido_val > 0 else 0.0
                    dy_val = dy_dict.get(ticker, 0.0)
                    
                    perf_rows.append({
                        'id': asset_id,
                        'Ativo': u_row['ticker'],
                        'valor_investido': total_investido_val,
                        'valor_atual': total_ativo_val,
                        'total_proventos': total_proventos_val,
                        'retorno_total': retorno_total_val,
                        'retorno_pct': retorno_total_pct,
                        'yoc_pct': yoc_val,
                        'dy_pct': dy_val,
                    })
                    
            perf_df = pd.DataFrame(perf_rows)
            if perf_df.empty:
                st.info("Nenhum ativo do tipo Ações, FIIs, Reits, Stocks ou ETF encontrado na carteira.")
            else:
                clicked_perf_id = render_clickable_table(
                    build_performance_ativos_table_html(perf_df, hide_values=is_hidden),
                    key=f"perf_ativos_clickable_{st.session_state.table_key}",
                )
                if clicked_perf_id:
                    matched_perf = assets_df[assets_df['id'].astype(str) == str(clicked_perf_id)]
                    if not matched_perf.empty:
                        target_asset = matched_perf.iloc[0]
                        st.session_state.table_key = st.session_state.get('table_key', 0) + 1
                        st.session_state.viewing_history = target_asset.to_dict()
                        st.session_state.navigation_tab = "Detalhe do Ativo"
                        st.session_state.scroll_to_top = True
                        st.rerun()

        # Botão Adicionar novo ativo
        st.markdown("")
        if st.button("Adicionar novo ativo", type="primary", use_container_width=False):
            st.session_state.new_asset_name_input = ""
            st.session_state.new_asset_category_radio = "Renda Variável"
            st.session_state.show_add_asset_dialog = True
            st.rerun()
    
        st.markdown("---")

    
        # --- SEÇÃO RADAR ---
        st.markdown('<h2 style="text-align: center; color: #ffffff; margin-top: 0.5rem; margin-bottom: 1.5rem;">Balanceamento e Diversificação</h2>', unsafe_allow_html=True)
    
        def get_target_class_key(row):
            return get_target_class_key_for_asset(row)

        # Elegível se: 
        # 1. Preço atual < Preço Teto
        # 2. A classe do ativo está ABAIXO da meta de alocação (%)
        def is_eligible(row):
            if row['asset_type'] not in MANUAL_TYPES:
                if row['original_current_price'] >= row['price_ceiling']:
                    return False
            
            target_key = get_target_class_key(row)
            if target_key:
                target_pct = user_targets.get(target_key, 0.0)
                current_pct = current_allocs_pct.get(target_key, 0.0)
                return current_pct < target_pct
            return False
            
        any_eligible = False
        full_radar_df = assets_df[(assets_df['asset_type'].isin(['Ações', 'Fiis', 'ETF', 'Stocks', 'Reits', 'Renda Fixa', 'Fundo CETIP'])) & (assets_df['quantity'] > 1e-5) & (assets_df['current_value'] > 1e-5)].copy()
        if not full_radar_df.empty:
            full_radar_df['eligible'] = full_radar_df.apply(is_eligible, axis=1)
            any_eligible = full_radar_df['eligible'].any()
            
        if not any_eligible and not full_radar_df.empty:
            st.warning("Considere aportar em Renda Fixa ou revise os percentuais de alocação na opção de Alocação de Ativos")

        br_types = ['Ações', 'Fiis', 'ETF', 'Renda Fixa', 'Fundo CETIP']
        us_types = ['Stocks', 'Reits']
        has_us_assets = not assets_df[assets_df['asset_type'].isin(us_types)].empty

        br_winner = compute_radar_winner(assets_df, br_types, user_targets, current_allocs_pct, current_total_value)
        us_winner = compute_radar_winner(assets_df, us_types, user_targets, current_allocs_pct, current_total_value) if has_us_assets else None
        priority_region, priority_details = compare_radar_priorities(br_winner, us_winner)

        is_hidden = st.session_state.get('hide_values', False)
        def fmt_deficit_pct(val):
            return "••••••" if is_hidden else f"{val:,.2f}%".replace(".", ",")

        # Banner de Desempate / Prioridade Global quando há recomendação
        if priority_details['primary']:
            p_win = priority_details['primary']
            s_win = priority_details['secondary']
            p_reg = priority_details['primary_region']
            s_reg = priority_details['secondary_region']
            p_def_pct = fmt_deficit_pct(p_win['deficit_pct'])

            if s_win:
                s_def_pct = fmt_deficit_pct(s_win['deficit_pct'])
                st.markdown(f"""
                <div style="background: linear-gradient(135deg, rgba(0, 204, 150, 0.14) 0%, rgba(30, 58, 138, 0.25) 100%); border: 1px solid #00CC96; border-left: 5px solid #00CC96; border-radius: 10px; padding: 12px 18px; margin-bottom: 18px;">
                    <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
                        <div>
                            <span style="background-color: #00CC96; color: #090d16; font-weight: 800; font-size: 0.78rem; padding: 3px 8px; border-radius: 5px; text-transform: uppercase; margin-right: 8px;">🏆 Prioridade #1 do Aporte</span>
                            <span style="color: #ffffff; font-weight: 700; font-size: 1.02rem;">{escape_html(p_win['ticker'])} ({escape_html(p_reg)} • Classe {escape_html(p_win['target_class'])})</span>
                        </div>
                        <div style="color: #00CC96; font-weight: 700; font-size: 0.95rem;">
                            Déficit para a Meta: -{p_def_pct}
                        </div>
                    </div>
                    <div style="color: #a1a1aa; font-size: 0.85rem; margin-top: 6px;">
                        💡 <b>Critério de Desempate (Brasil vs. EUA):</b> A classe <b>{escape_html(p_win['target_class'])}</b> possui maior déficit para atingir sua meta de alocação (<b>-{p_def_pct}</b>) em comparação à 2ª opção <b>{escape_html(s_win['ticker'])}</b> em <b>{escape_html(s_reg)}</b> — classe <b>{escape_html(s_win['target_class'])}</b> (déficit de <b>-{s_def_pct}</b>).
                    </div>
                </div>
                """, unsafe_allow_html=True)

        def show_radar_table(title, asset_types, df, user_targets, current_allocs_pct, show_usd=False, winner_info=None, priority_rank=None, max_visible_rows=None):
            st.markdown(f"<h3 style='text-align: center; color: #ffffff; font-size: 1.2rem; margin-bottom: 0.4rem;'>{title}</h3>", unsafe_allow_html=True)

            if winner_info:
                w_def_pct = fmt_deficit_pct(winner_info['deficit_pct'])
                if priority_rank == 1:
                    badge_bg = "rgba(0, 204, 150, 0.15)"
                    badge_border = "#00CC96"
                    badge_color = "#00CC96"
                    badge_label = f"🏆 1ª Prioridade: {escape_html(winner_info['ticker'])} ({escape_html(winner_info['target_class'])}) • Déficit da Classe: -{w_def_pct}"
                else:
                    badge_bg = "rgba(59, 130, 246, 0.15)"
                    badge_border = "#3b82f6"
                    badge_color = "#60a5fa"
                    badge_label = f"🥈 2ª Opção: {escape_html(winner_info['ticker'])} ({escape_html(winner_info['target_class'])}) • Déficit da Classe: -{w_def_pct}"
                st.markdown(
                    f"<div style='text-align: center; background-color: {badge_bg}; border: 1px solid {badge_border}; color: {badge_color}; border-radius: 6px; padding: 6px 10px; font-size: 0.84rem; font-weight: 600; margin-bottom: 0.8rem;'>{badge_label}</div>",
                    unsafe_allow_html=True
                )
            else:
                st.markdown(
                    "<div style='text-align: center; background-color: rgba(161, 161, 170, 0.08); border: 1px solid rgba(161, 161, 170, 0.25); color: #a1a1aa; border-radius: 6px; padding: 6px 10px; font-size: 0.84rem; margin-bottom: 0.8rem;'>⏸️ Nenhuma classe/ativo elegível neste quadro no momento</div>",
                    unsafe_allow_html=True
                )

            radar_df = df[(df['asset_type'].isin(asset_types)) & (df['quantity'] > 1e-5) & (df['current_value'] > 1e-5)].copy()
            
            if not radar_df.empty:
                # Ordena por valor total do ativo na carteira de forma crescente
                radar_df = radar_df.sort_values(by='current_value', ascending=True)
                
                # Regra de Indicação de Compra
                radar_df['Indicação de Compra'] = "Aguardar"

                radar_df['eligible'] = radar_df.apply(is_eligible, axis=1)
                
                if radar_df['eligible'].any():
                    # Como já está ordenado pelo menor Valor do Ativo (current_value), o primeiro elegível é o vencedor
                    best_buy_idx = radar_df[radar_df['eligible']].index[0]
                    radar_df.loc[best_buy_idx, 'Indicação de Compra'] = "Melhor Compra"
                
                if show_usd:
                    def calc_usd_val(row):
                        orig_price = row.get('original_current_price', 0.0)
                        if orig_price > 0:
                            return row['quantity'] * orig_price
                        if usd_to_brl_rate > 0:
                            return row['current_value'] / usd_to_brl_rate
                        return 0.0
                    radar_df['current_value_usd'] = radar_df.apply(calc_usd_val, axis=1)

                st.markdown(
                    build_radar_ativos_table_html(
                        radar_df,
                        show_usd=show_usd,
                        hide_values=is_hidden,
                        max_visible_rows=max_visible_rows,
                    ),
                    unsafe_allow_html=True,
                )
            else:
                st.info(f"Nenhum ativo do tipo {', '.join(asset_types)} para exibir no {title}.")
    
        br_rank = 1 if priority_region == 'BR' else (2 if br_winner else None)
        us_rank = 1 if priority_region == 'US' else (2 if us_winner else None)

        if has_us_assets:
            col_radar1, col_radar2 = st.columns(2)
            with col_radar1:
                show_radar_table("Ativos no Brasil", br_types, assets_df, user_targets, current_allocs_pct, winner_info=br_winner, priority_rank=br_rank, max_visible_rows=6)
            with col_radar2:
                show_radar_table("Ativos nos Estados Unidos", us_types, assets_df, user_targets, current_allocs_pct, show_usd=True, winner_info=us_winner, priority_rank=us_rank)
        else:
            show_radar_table("Ativos no Brasil", br_types, assets_df, user_targets, current_allocs_pct, winner_info=br_winner, priority_rank=br_rank, max_visible_rows=6)
    
    
        # Gráficos
        st.markdown("---")
        st.markdown('<h2 style="color: #ffffff; font-size: 1.5rem; margin-bottom: 1.5rem;">Análise de Gráficos</h2>', unsafe_allow_html=True)
        
        if st.session_state.get('hide_values', False):
            st.info("📊 Informações e Gráficos ocultos para privacidade. Desative a opção de ocultar valores no cabeçalho.")
            return

        # Verifica se há opções para exibir a aba de Dividendos Sintéticos
        has_options_data = not db.get_opcoes(st.session_state.user_id).empty
    
        tabs_labels = ["Distribuição do Portfólio", "Distribuição por Setores"]
        if has_us_assets:
            tabs_labels.append("Ativos EUA")
        tabs_labels.extend(["Fundos Imobiliários (FII)", "Renda Passiva"])
        if has_options_data:
            tabs_labels.append("Dividendos Sintéticos")
        
        tabs = st.tabs(tabs_labels)
        tab_dist = tabs[0]
        tab_setores = tabs[1]
        
        idx = 2
        if has_us_assets:
            tab_us = tabs[idx]
            idx += 1
        else:
            tab_us = None
            
        tab_fii = tabs[idx]; idx += 1
        tab_passiva = tabs[idx]; idx += 1
        
        if has_options_data:
            tab_sinteticos = tabs[idx]
            idx += 1
        else:
            tab_sinteticos = None
        
        with tab_dist:
            col_g1, col_g2 = st.columns(2)
            with col_g1:
                if current_total_value > 0:
                    # O Plotly/Streamlit não emite eventos on_select para gráficos de pizza.
                    # Utilizando um gráfico de barras horizontais (Treemap/Bar) para suportar a interatividade
                    plot_bar_df = assets_df[assets_df['current_value'] > 1e-5].copy()
                    plot_bar_df['chart_asset_type'] = plot_bar_df['asset_type'].apply(lambda x: 'ETF/Cripto' if x in ['ETF', 'Cripto'] else x)
                    
                    bar_df = plot_bar_df.groupby('chart_asset_type', as_index=False)['current_value'].sum()
                    bar_df = bar_df.sort_values('current_value', ascending=True)
                    
                    bar_df['percentual'] = (bar_df['current_value'] / current_total_value) * 100
                    bar_df['text_pct'] = bar_df['percentual'].apply(lambda x: f"{x:.2f}%".replace('.', ','))
                    
                    fig_type = px.bar(
                        bar_df, 
                        x='current_value', 
                        y='chart_asset_type', 
                        orientation='h', 
                        title='Por Classe de Ativo', 
                        color='chart_asset_type',
                        text='text_pct'
                    )
                    fig_type.update_layout(
                        clickmode='event+select', 
                        showlegend=False,
                        xaxis_title="Saldo Total (R$)",
                        yaxis_title=""
                    )
                    event = st.plotly_chart(fig_type, use_container_width=True, on_select="rerun", key="pie_chart_type")
                    
                    if event and event.selection and event.selection.points:
                        selected_type = event.selection.points[0].get("y", "") # No gráfico de barras horizontal, a categoria fica no eixo Y
                        
                        if selected_type and st.session_state.get('last_pie_selection') != selected_type:
                            st.session_state.pie_dialog_handled = False
                            st.session_state.last_pie_selection = selected_type
                            
                        if not st.session_state.get('pie_dialog_handled'):
                            dialog_assets_by_type(selected_type, assets_df)
                else:
                    st.write("Sem valor suficiente para gráfico.")
                
            with col_g2:
                if current_total_value > 0:
                    plot_df = assets_df[(assets_df['quantity'] > 1e-5) & (assets_df['current_value'] > 1e-5)].copy()
                    plot_df['ticker_display'] = plot_df['ticker'].apply(format_ticker_for_display)
                    fig_asset = px.pie(plot_df, values='current_value', names='ticker_display', title='Por Ativo Específico', hole=0.4)
                    st.plotly_chart(fig_asset, use_container_width=True)
                else:
                    st.write("Sem valor suficiente para gráfico.")
            
            # --- NOVO GRÁFICO: Performance do Portfólio ---
            st.markdown("---")
            st.subheader("📊 Rentabilidade do Portfólio vs Índices (Últimos 12 Meses)")
            use_cached_perf = ('perf_v5' in st.session_state and st.session_state.perf_v5.get('user_id') == st.session_state.user_id)
            if use_cached_perf:
                perf_df = st.session_state.perf_v5['perf_df']
                all_assets_user_empty = perf_df.empty
            else:

                with st.spinner("Calculando rentabilidade histórica..."):
                    # 1. Buscar Histórico de Índices
                    indices = svc.get_major_indices_history(months=12)

                    # 2. Reconstruir Histórico do Portfólio
                    # Precisamos dos tickers que compuseram o portfólio nos últimos 12 meses
                    all_assets_user = db.get_all_assets(st.session_state.user_id)
                    if not all_assets_user.empty:
                        # Obter datas dos últimos 12 meses (fim de cada mês)
                        # 2. Calcular histórico do portfólio
                        hoje = pd.Timestamp.now().normalize()
                        meses_fechamento = []
                        for i in range(12, 0, -1):
                            d = hoje - pd.DateOffset(months=i)
                            last_day = d + pd.offsets.MonthEnd(0)
                            meses_fechamento.append(last_day.normalize())

                        # Buscar histórico de preços para todos os tickers
                        tickers_port = all_assets_user['ticker'].unique().tolist()

                        # Fetch historical prices in BULK
                        price_history = {}
                        tickers_for_yf = []
                        for t in tickers_port:
                            asset_row = all_assets_user[all_assets_user['ticker']==t]
                            if not asset_row.empty:
                                if asset_row['asset_type'].iloc[0] in MANUAL_TYPES:
                                    continue
                                tyf = f"{t}-USD" if (asset_row['asset_type'].iloc[0]=='Cripto' and '-' not in t) else t
                                if tyf not in tickers_for_yf:
                                    tickers_for_yf.append(tyf)

                        if "BRL=X" not in tickers_for_yf:
                            tickers_for_yf.append("BRL=X")

                        if tickers_for_yf:
                            hist_data = yf.download(tickers_for_yf, period="2y", threads=True, progress=False, ignore_tz=True)
                            if not hist_data.empty and 'Close' in hist_data.columns:
                                close_df = hist_data['Close']
                                if len(tickers_for_yf) == 1:
                                    t = tickers_for_yf[0]
                                    price_history[t] = close_df.dropna()
                                else:
                                    for t in tickers_for_yf:
                                        if t in close_df.columns:
                                            price_history[t] = close_df[t].dropna()

                        for key, hist in price_history.items():
                            if not hist.empty:
                                if hist.index.tz is not None:
                                    hist.index = hist.index.tz_localize(None)
                                hist.index = hist.index.normalize()
                                price_history[key] = hist

                        usd_rate_hist = price_history.get("BRL=X", pd.Series())

                        # Calcular valor do portfólio em cada fechamento de mês
                        portfolio_values = []
                        for dt in meses_fechamento:
                            total_dt = 0.0
                            for _, asset in all_assets_user.iterrows():
                                # Uso direto da DF all_histories_df para eliminar consultas SQL no banco
                                if not all_histories_df.empty:
                                    history_asset = all_histories_df[all_histories_df['asset_id'] == asset['id']].copy()
                                else:
                                    history_asset = pd.DataFrame()

                                if not history_asset.empty:
                                    history_asset['date'] = pd.to_datetime(history_asset['date'], format='mixed', dayfirst=False).dt.normalize()
                                    qty_at_dt = history_asset[history_asset['date'] <= dt]['quantity'].sum()

                                    if qty_at_dt > 0:
                                        # Preço na data dt (ou o mais próximo anterior)
                                        t = asset['ticker']
                                        tyf = t + "-USD" if (asset['asset_type']=='Cripto' and '-' not in t) else t
                                        if tyf in price_history:
                                            p_hist = price_history[tyf]
                                            available_dates = p_hist.index[p_hist.index <= dt]
                                            if not available_dates.empty:
                                                p = p_hist.loc[available_dates[-1]]
                                                if isinstance(p, pd.Series): p = p.iloc[0]
                                                p = float(p)

                                                # Conversão se necessário
                                                if asset['asset_type'] in ['Stocks', 'Reits', 'Cripto']:
                                                    u_dates = usd_rate_hist.index[usd_rate_hist.index <= dt]
                                                    rate = usd_rate_hist.loc[u_dates[-1]] if not u_dates.empty else usd_to_brl_rate
                                                    if isinstance(rate, pd.Series): rate = rate.iloc[0]
                                                    rate = float(rate)
                                                    p = p * rate

                                                total_dt += qty_at_dt * p
                                elif asset['asset_type'] in MANUAL_TYPES:
                                    total_dt += float(asset['average_price'])

                            portfolio_values.append(total_dt)

                        # Preparar DataFrame de Performance
                        perf_df = pd.DataFrame({'Data': meses_fechamento, 'Portfolio': portfolio_values})
                        perf_df['Data'] = perf_df['Data'].dt.normalize()

                        # Encontrar o primeiro mês com saldo no portfólio para ancorar a rentabilidade (baseline)
                        non_zero_mask = perf_df['Portfolio'] > 0
                        if non_zero_mask.any():
                            first_idx = non_zero_mask.idxmax()
                        else:
                            first_idx = 0

                        base_val = perf_df['Portfolio'].iloc[first_idx]
                        perf_df['Portfolio %'] = 0.0
                        if base_val > 0:
                            perf_df.loc[first_idx:, 'Portfolio %'] = (perf_df.loc[first_idx:, 'Portfolio'] / base_val - 1) * 100

                        # 3. Processar Índices
                        # CDI Acumulado
                        cdi_vals = indices['cdi']
                        perf_df['CDI %'] = 0.0
                        if not cdi_vals.empty:
                            if cdi_vals.index.tz is not None: cdi_vals.index = cdi_vals.index.tz_localize(None)
                            cdi_vals.index = pd.to_datetime(cdi_vals.index).normalize()
                            # Acumular. CDI vem em % mensal.
                            cdi_cum = (1 + cdi_vals / 100).cumprod()
                            # Reindexar para todas as datas do intervalo para preencher lacunas
                            full_range = pd.date_range(start=cdi_cum.index.min(), end=perf_df['Data'].max(), freq='D')
                            cdi_cum_daily = cdi_cum.reindex(full_range).ffill().bfill()
                            # Agora resample para as datas do gráfico
                            cdi_resampled = cdi_cum_daily.reindex(perf_df['Data']).ffill().bfill()
                            if not cdi_resampled.empty and cdi_resampled.iloc[first_idx] != 0:
                                cdi_base = cdi_resampled.iloc[first_idx]
                                perf_df.loc[first_idx:, 'CDI %'] = ((cdi_resampled.iloc[first_idx:] / cdi_base - 1) * 100).values

                        # IPCA Acumulado
                        ipca_vals = indices['ipca']
                        perf_df['IPCA %'] = 0.0
                        if not ipca_vals.empty:
                            if ipca_vals.index.tz is not None: ipca_vals.index = ipca_vals.index.tz_localize(None)
                            ipca_vals.index = pd.to_datetime(ipca_vals.index).normalize()
                            # Acumular. IPCA vem em % mensal (SGS 433).
                            ipca_cum = (1 + ipca_vals / 100).cumprod()
                            
                            full_range = pd.date_range(start=ipca_cum.index.min(), end=perf_df['Data'].max(), freq='D')
                            ipca_cum_daily = ipca_cum.reindex(full_range).ffill().bfill()
                            # Agora resample para as datas do gráfico
                            ipca_resampled = ipca_cum_daily.reindex(perf_df['Data']).ffill().bfill()
                            if not ipca_resampled.empty and ipca_resampled.iloc[first_idx] != 0:
                                ipca_base = ipca_resampled.iloc[first_idx]
                                perf_df.loc[first_idx:, 'IPCA %'] = ((ipca_resampled.iloc[first_idx:] / ipca_base - 1) * 100).values

                        # IBOV %
                        ibov_h = indices['ibov']
                        perf_df['IBOV %'] = 0.0
                        if not ibov_h.empty:
                            if ibov_h.index.tz is not None: ibov_h.index = ibov_h.index.tz_localize(None)
                            full_range = pd.date_range(start=ibov_h.index.min(), end=perf_df['Data'].max(), freq='D')
                            ibov_daily = ibov_h.reindex(full_range).ffill().bfill()
                            ibov_m = ibov_daily.reindex(perf_df['Data']).ffill().bfill()
                            if not ibov_m.empty and ibov_m.iloc[first_idx] != 0:
                                ibov_base = ibov_m.iloc[first_idx]
                                perf_df.loc[first_idx:, 'IBOV %'] = ((ibov_m.iloc[first_idx:] / ibov_base - 1) * 100).values

                        # IFIX %
                        # Se IFIX via YF falhar (poucos dados), tentamos manter se houver algo
                        ifix_h = indices['ifix']
                        perf_df['IFIX %'] = 0.0
                        if not ifix_h.empty and len(ifix_h) > 1:
                            if ifix_h.index.tz is not None: ifix_h.index = ifix_h.index.tz_localize(None)
                            full_range = pd.date_range(start=ifix_h.index.min(), end=perf_df['Data'].max(), freq='D')
                            ifix_daily = ifix_h.reindex(full_range).ffill().bfill()
                            ifix_m = ifix_daily.reindex(perf_df['Data']).ffill().bfill()
                            if not ifix_m.empty and ifix_m.iloc[first_idx] != 0:
                                ifix_base = ifix_m.iloc[first_idx]
                                perf_df.loc[first_idx:, 'IFIX %'] = ((ifix_m.iloc[first_idx:] / ifix_base - 1) * 100).values

                    if 'perf_df' in locals():
                        st.session_state.perf_v5 = {'user_id': st.session_state.user_id, 'perf_df': perf_df}
                        all_assets_user_empty = perf_df.empty
                        
                        # Alerta visual se algum índice falhou na busca (ajuda a diagnosticar bloqueios de API)
                        if not all_assets_user_empty:
                            failed_indices = []
                            if indices['ipca'].empty: failed_indices.append("IPCA")
                            if indices['cdi'].empty: failed_indices.append("CDI")
                            if indices['ibov'].empty: failed_indices.append("IBOV")
                            if failed_indices:
                                st.warning(f"⚠️ Alguns índices ({', '.join(failed_indices)}) não puderam ser atualizados e podem aparecer zerados.")
                    else:
                        all_assets_user_empty = True

            if not all_assets_user_empty:
                # 4. Plotar Gráfico
                perf_df = perf_df.fillna(0.0)
                y_cols = [c for c in ['Portfolio %', 'CDI %', 'IBOV %', 'IFIX %', 'IPCA %'] if c in perf_df.columns]
                fig_perf = px.line(
                    perf_df, x='Data', 
                    y=y_cols,
                    title='Rentabilidade Acumulada (%) - Últimos 12 Meses',
                    labels={'value': 'Rentabilidade (%)', 'variable': 'Indicador'},
                    markers=True
                )
                fig_perf.update_layout(
                    hovermode="x unified", 
                    yaxis=dict(ticksuffix="%", hoverformat=".2f"),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
                )
                st.plotly_chart(fig_perf, use_container_width=True)
            else:
                st.info("Adicione ativos para visualizar o gráfico de performance.")
                    
        with tab_setores:
            rv_assets = assets_df[(assets_df['asset_type'] != 'Renda Fixa') & (assets_df['quantity'] > 1e-5) & (assets_df['current_value'] > 1e-5)]
            if not rv_assets.empty and total_renda_variavel > 0:
                sector_df = rv_assets.groupby('sector')['current_value'].sum().reset_index()
                sector_df['percent'] = (sector_df['current_value'] / total_renda_variavel) * 100
                sector_df = sector_df.sort_values(by='percent', ascending=False)
                
                fig_sect = px.bar(
                    sector_df, 
                    x='sector', 
                    y='percent', 
                    title='Peso dos Setores na Renda Variável (%)', 
                    text_auto='.2f',
                    labels={'sector': 'Setor', 'percent': 'Peso (%)'}
                )
                fig_sect.update_layout(clickmode='event+select')
                event_sect = st.plotly_chart(fig_sect, use_container_width=True, on_select="rerun", key="bar_chart_sector")
                
                if event_sect and event_sect.selection and event_sect.selection.points:
                    selected_sector = event_sect.selection.points[0].get("x", "")
                    
                    if selected_sector and st.session_state.get('last_sector_selection') != selected_sector:
                        st.session_state.rv_sector_dialog_handled = False
                        st.session_state.last_sector_selection = selected_sector
                        
                    if not st.session_state.get('rv_sector_dialog_handled'):
                        dialog_rv_assets_by_sector(selected_sector, rv_assets)
            else:
                st.info("Adicione ativos de Renda Variável para visualizar esta distribuição.")
                
        if tab_us:
            with tab_us:
                us_assets = assets_df[(assets_df['asset_type'].isin(['Stocks', 'Reits'])) & (assets_df['quantity'] > 1e-5) & (assets_df['current_value'] > 1e-5)]
                if not us_assets.empty and us_assets['current_value'].sum() > 0:
                    us_df = us_assets.groupby('ticker')['current_value'].sum().reset_index()
                    us_df = us_df.sort_values(by='current_value', ascending=False)
                    us_df['current_value_formatted'] = us_df['current_value'].apply(format_brl)
                    us_df['ticker_display'] = us_df['ticker'].apply(format_ticker_for_display)
                    fig_us = px.bar(
                        us_df, 
                        x='ticker_display', 
                        y='current_value', 
                        title='Valor Total por Ativo Norte-Americano (R$)',
                        text='current_value_formatted',
                        labels={'ticker_display': 'Ativo', 'current_value': 'Valor Atual (R$)'}
                    )
                    fig_us.update_traces(textposition='outside')
                    st.plotly_chart(fig_us, use_container_width=True)
                
                    all_prov_db = db.get_proventos(st.session_state.user_id)
                    if not all_prov_db.empty:
                        with db.get_db_connection() as conn:
                            full_assets_map_all = {row['ticker']: row['asset_type'] for _, row in pd.read_sql_query("SELECT ticker, asset_type FROM assets", conn).iterrows()}
                    
                        all_prov_tickers = all_prov_db['ticker'].unique()
                        us_tickers_all = [t for t in all_prov_tickers if full_assets_map_all.get(t, infer_asset_type(t)) in ['Stocks', 'Reits']]
                        df_us_prov_all = all_prov_db[all_prov_db['ticker'].isin(us_tickers_all)]
                    
                        if not df_us_prov_all.empty:
                            st.markdown("---")
                            resumo_usd = df_us_prov_all.groupby('ano')['valor'].sum().reset_index()
                            usd_to_brl_rate_local = svc.get_usd_brl_rate(st.session_state.refresh_id)
                            if usd_to_brl_rate_local <= 0: usd_to_brl_rate_local = 1.0
                            resumo_usd['valor_usd'] = resumo_usd['valor'] / usd_to_brl_rate_local
                            resumo_usd.columns = ['Ano', 'Valor BRL', 'Valor USD']
                            resumo_usd['Ano'] = resumo_usd['Ano'].astype(str)
                            resumo_usd = resumo_usd.sort_values('Ano', ascending=True)
                        
                            fig_rp_usd = px.bar(
                                resumo_usd,
                                x='Ano',
                                y='Valor USD',
                                title='Evolução da Renda Passiva em USD$ (Stocks e Reits)',
                                text_auto='.2r',
                                labels={'Valor USD': 'Total Anual (USD$)'}
                            )
                            x_data_usd = np.arange(len(resumo_usd))
                            y_data_usd = resumo_usd['Valor USD'].values
                            if len(x_data_usd) > 1:
                                z_usd = np.polyfit(x_data_usd, y_data_usd, 1)
                                p_usd = np.poly1d(z_usd)
                                fig_rp_usd.add_scatter(x=resumo_usd['Ano'], y=p_usd(x_data_usd), mode='lines', name='Tendência', line=dict(color='yellow', dash='dash'))
                        
                            fig_rp_usd.update_xaxes(type='category')
                            st.plotly_chart(fig_rp_usd, use_container_width=True)
                else:
                    st.info("Nenhum ativo do tipo Stocks ou Reits encontrado no portfólio.")
        with tab_fii:
            fii_assets = assets_df[assets_df['asset_type'] == 'Fiis'].copy()
            if not fii_assets.empty:
                # Para distribuição por ticker, segmento e recebíveis x tijolos, removemos os ativos zerados
                fii_assets_active = fii_assets[(fii_assets['quantity'] > 1e-5) & (fii_assets['current_value'] > 1e-5)].copy()
                
                if not fii_assets_active.empty and fii_assets_active['current_value'].sum() > 0:
                    # Lógica para Recebíveis x Tijolos
                    def classify_fii(row):
                        ticker = row['ticker']
                        sector = row['sector']
                        
                        # Regras específicas conforme solicitado
                        if ticker in ['KNCA11.SA', 'MCRE11.SA']:
                            return 'Recebíveis'
                            
                        recebiveis_types = ['Recebíveis', 'Hedge Funds', 'Papel / Crédito']
                        if sector in recebiveis_types:
                            return 'Recebíveis'
                        return 'Tijolo'
                    
                    fii_assets_active['classe'] = fii_assets_active.apply(classify_fii, axis=1)
                    
                    # Lógica Especial para KNHF11 (60% Recebíveis / 40% Tijolo)
                    chart_df = fii_assets_active.copy()
                    knhf_mask = chart_df['ticker'] == 'KNHF11.SA'
                    if knhf_mask.any():
                        knhf_data = chart_df[knhf_mask].iloc[0]
                        # Remove original
                        chart_df = chart_df[~knhf_mask]
                        # Adiciona 60% Recebíveis
                        row_rec = knhf_data.copy()
                        row_rec['current_value'] = knhf_data['current_value'] * 0.6
                        row_rec['classe'] = 'Recebíveis'
                        # Adiciona 40% Tijolo
                        row_tij = knhf_data.copy()
                        row_tij['current_value'] = knhf_data['current_value'] * 0.4
                        row_tij['classe'] = 'Tijolo'
                        
                        chart_df = pd.concat([chart_df, pd.DataFrame([row_rec, row_tij])], ignore_index=True)
        
                    col_fii1, col_fii2, col_fii3 = st.columns(3)
                    with col_fii1:
                        fii_assets_active['ticker_display'] = fii_assets_active['ticker'].apply(format_ticker_for_display)
                        fig_fii = px.pie(
                            fii_assets_active, 
                            values='current_value', 
                            names='ticker_display', 
                            title='Distribuição por Ticker', 
                            hole=0.4
                        )
                        st.plotly_chart(fig_fii, use_container_width=True)
                    with col_fii2:
                        fii_sect_df = fii_assets_active.groupby('sector')['current_value'].sum().reset_index()
                        fig_fii_sect = px.bar(
                            fii_sect_df, 
                            x='sector',
                            y='current_value', 
                            title='Distribuição por Segmento', 
                            text_auto='.2s'
                        )
                        fig_fii_sect.update_layout(clickmode='event+select', showlegend=False, xaxis_title="Segmento", yaxis_title="")
                        event_fii_sect = st.plotly_chart(fig_fii_sect, use_container_width=True, on_select="rerun", key="bar_fii_sect")
                        
                        if event_fii_sect and event_fii_sect.selection and event_fii_sect.selection.points:
                            selected_sector = event_fii_sect.selection.points[0].get("x", "")
                            if selected_sector and st.session_state.get('last_fii_sect_selection') != selected_sector:
                                st.session_state.fii_sector_dialog_handled = False
                                st.session_state.last_fii_sect_selection = selected_sector
                            if not st.session_state.get('fii_sector_dialog_handled'):
                                dialog_fii_assets_by_sector(selected_sector, fii_assets_active)
                    with col_fii3:
                        class_df = chart_df.groupby('classe')['current_value'].sum().reset_index()
                        total_fii_value = class_df['current_value'].sum()
                        class_df['percent'] = (class_df['current_value'] / total_fii_value) * 100 if total_fii_value > 0 else 0
                        
                        fig_fii_class = px.bar(
                            class_df, 
                            x='classe',
                            y='percent', 
                            title='Recebíveis x Tijolos (%)', 
                            color='classe',
                            color_discrete_map={'Tijolo': '#00CC96', 'Recebíveis': '#636EFA'},
                            text_auto='.1f'
                        )
                        fig_fii_class.update_layout(clickmode='event+select', showlegend=False, xaxis_title="Classe", yaxis_title="Percentual (%)")
                        fig_fii_class.update_traces(texttemplate='%{y:.1f}%', textposition='outside')
                        event_fii_class = st.plotly_chart(fig_fii_class, use_container_width=True, on_select="rerun", key="bar_fii_class")
                        
                        if event_fii_class and event_fii_class.selection and event_fii_class.selection.points:
                            selected_class = event_fii_class.selection.points[0].get("x", "")
                            if selected_class and st.session_state.get('last_fii_class_selection') != selected_class:
                                st.session_state.fii_class_dialog_handled = False
                                st.session_state.last_fii_class_selection = selected_class
                            if not st.session_state.get('fii_class_dialog_handled'):
                                dialog_fiis_by_class(selected_class, chart_df)
                else:
                    st.info("Nenhum Fundo Imobiliário ativo no portfólio no momento.")
                
                st.markdown("---")
                # NOVO GRÁFICO: Proventos Fiis
                st.subheader("📊 Proventos Fiis")
                current_fii_tickers = fii_assets['ticker'].unique()
                fii_prov_data = []
                for t in current_fii_tickers:
                    total_p = df_prov_dict.get(t, 0.0)
                    fii_prov_data.append({'Ativo': t, 'Total Proventos': total_p})
                
                fii_prov_df = pd.DataFrame(fii_prov_data).sort_values(by='Total Proventos', ascending=True)
                if not fii_prov_df.empty and fii_prov_df['Total Proventos'].sum() > 0:
                    fii_prov_df['Ativo'] = fii_prov_df['Ativo'].apply(format_ticker_for_display)
                    fig_fii_p = px.bar(
                        fii_prov_df, 
                        x='Ativo', 
                        y='Total Proventos', 
                        title='Proventos Fiis (Acumulado Histórico)',
                        text_auto='.2r',
                        labels={'Total Proventos': 'Total Recebido (R$)'}
                    )
                    st.plotly_chart(fig_fii_p, use_container_width=True)
                else:
                    st.info("Ainda não há histórico de proventos para os FIIs na carteira.")
                    
                # NOVO GRÁFICO: Retorno Total Fiis
                st.markdown("---")
                st.subheader("💰 Retorno Total Fiis")
                
                fii_return_data = []
                for t in current_fii_tickers:
                    # Get profit_loss from fii_assets
                    asset_row = fii_assets[fii_assets['ticker'] == t]
                    profit_loss = asset_row['profit_loss'].sum() if not asset_row.empty else 0.0
                    
                    # Get total proventos
                    total_p = df_prov_dict.get(t, 0.0)
                    
                    # Retorno Total = (Cotação Atual * Qtd - Preço Médio * Qtd) + Proventos Recebidos
                    total_return = profit_loss + total_p
                    fii_return_data.append({'Ativo': t, 'Retorno Total': total_return})
                    
                fii_return_df = pd.DataFrame(fii_return_data).sort_values(by='Retorno Total', ascending=True)
                
                if not fii_return_df.empty:
                    # Definir cores: verde se positivo, vermelho se negativo
                    colors = ['#EF553B' if val < 0 else '#00CC96' for val in fii_return_df['Retorno Total']]
                    
                    fii_return_df['Ativo'] = fii_return_df['Ativo'].apply(format_ticker_for_display)
                    fig_fii_ret = px.bar(
                        fii_return_df,
                        x='Ativo',
                        y='Retorno Total',
                        title='Retorno Total por Ativo (Capital + Proventos)',
                        text_auto='.2f',
                        labels={'Retorno Total': 'Retorno Total (R$)'}
                    )
                    fig_fii_ret.update_traces(marker_color=colors)
                    st.plotly_chart(fig_fii_ret, use_container_width=True)
                else:
                    st.info("Nenhum dado suficiente para calcular o retorno total dos FIIs.")
            else:
                st.info("Nenhum Fundo Imobiliário (Fiis) encontrado no histórico.")
    
        with tab_passiva:
            # Gráficos de Renda Passiva
            all_prov_db = db.get_proventos(st.session_state.user_id)
            if not all_prov_db.empty:
                anos_prov = sorted(all_prov_db['ano'].unique().tolist())
                resumo_graph = get_annual_proventos_summary(all_prov_db, anos_prov)
                
                if not resumo_graph.empty:
                    col_rp1, col_rp2 = st.columns(2)
                    
                    with col_rp1:
                        fig_rp_mensal = px.bar(
                            resumo_graph,
                            x='Ano',
                            y='Valor Mensal',
                            title='Evolução da Renda Passiva Mensal (Média)',
                            text_auto='.2r',
                            labels={'Valor Mensal': 'Média Mensal (R$)'}
                        )
                        # Adiciona Linha de Tendência
                        x_data = np.arange(len(resumo_graph))
                        y_data = resumo_graph['Valor Mensal'].values
                        if len(x_data) > 1:
                            z = np.polyfit(x_data, y_data, 1)
                            p = np.poly1d(z)
                            fig_rp_mensal.add_scatter(x=resumo_graph['Ano'], y=p(x_data), mode='lines', name='Tendência', line=dict(color='yellow', dash='dash'))
                        
                        fig_rp_mensal.update_xaxes(type='category')
                        st.plotly_chart(fig_rp_mensal, use_container_width=True)
                        
                    with col_rp2:
                        fig_rp_anual = px.bar(
                            resumo_graph,
                            x='Ano',
                            y='Valor Anual',
                            title='Evolução da Renda Passiva Anual',
                            text_auto='.2r',
                            labels={'Valor Anual': 'Total Anual (R$)'}
                        )
                        # Adiciona Linha de Tendência
                        y_data_tot = resumo_graph['Valor Anual'].values
                        if len(x_data) > 1:
                            z_tot = np.polyfit(x_data, y_data_tot, 1)
                            p_tot = np.poly1d(z_tot)
                            fig_rp_anual.add_scatter(x=resumo_graph['Ano'], y=p_tot(x_data), mode='lines', name='Tendência', line=dict(color='yellow', dash='dash'))
                            
                        fig_rp_anual.update_xaxes(type='category')
                        st.plotly_chart(fig_rp_anual, use_container_width=True)
    
                    st.markdown("---")
                    st.markdown('<h3 style="color: #ffffff; font-size: 1.2rem; margin-bottom: 1rem;">📊 Relação Dividendo Médio Mensal x Salário Mínimo</h3>', unsafe_allow_html=True)
                    
                    # Dicionário do Salário Mínimo Vigente no Brasil (2018 em diante)
                    salario_minimo_hist = {
                        2018: 954.00,
                        2019: 998.00,
                        2020: 1045.00,
                        2021: 1100.00,
                        2022: 1212.00,
                        2023: 1320.00,
                        2024: 1412.00,
                        2025: 1518.00,
                        2026: 1621.00
                    }
                    
                    index_rows = []
                    for idx, row in resumo_graph.iterrows():
                        try:
                            ano_int = int(row['Ano'])
                        except Exception as e:
                            import logging
                            logging.warning(f"Aviso ao processar ano do resumo_graph: {e}")
                            continue
                            
                        if ano_int >= 2018:
                            max_ano_dict = max(salario_minimo_hist.keys())
                            salario = salario_minimo_hist.get(ano_int, salario_minimo_hist[max_ano_dict])
                            
                            mensal_medio = row['Valor Mensal']
                            dividendo_recebido = mensal_medio / salario if salario > 0 else 0
                            
                            index_rows.append({
                                'Ano': str(ano_int),
                                'Salário Minimo': salario,
                                'Dividendo Mensal': mensal_medio,
                                'Relação Div / Sal Minimo': dividendo_recebido
                            })
                    
                    if index_rows:
                        df_indexador = pd.DataFrame(index_rows)
                        col_idx_tbl, col_idx_chart = st.columns([1.1, 1.3], gap="large")
                        with col_idx_tbl:
                            st.markdown(
                                build_salario_minimo_table_html(df_indexador, hide_values=is_hidden),
                                unsafe_allow_html=True,
                            )
                        
                        with col_idx_chart:
                            fig_idx = px.bar(
                                df_indexador,
                                x='Ano',
                                y='Relação Div / Sal Minimo',
                                title='Evolução Proventos x Salário Mínimo',
                                text_auto='.2f',
                                labels={'Relação Div / Sal Minimo': 'Multiplicador'}
                            )
                            # Adiciona Linha de Tendência
                            x_data_idx = np.arange(len(df_indexador))
                            y_data_idx = df_indexador['Relação Div / Sal Minimo'].values
                            if len(x_data_idx) > 1:
                                z_idx = np.polyfit(x_data_idx, y_data_idx, 1)
                                p_idx = np.poly1d(z_idx)
                                fig_idx.add_scatter(x=df_indexador['Ano'], y=p_idx(x_data_idx), mode='lines', name='Tendência', line=dict(color='yellow', dash='dash'))
                                
                            fig_idx.update_xaxes(type='category')
                            st.plotly_chart(fig_idx, use_container_width=True)
    
                    # Código da evolução de US$ foi movido para tab_us
                else:
                    st.info("Dados insuficientes para gerar gráficos de renda passiva.")
            else:
                st.info("Registre proventos para visualizar a evolução da renda passiva.")
    
        if has_options_data and tab_sinteticos:
            with tab_sinteticos:
                # Gráficos de Dividendos Sintéticos (Resultado Líquido de Opções)
                opcoes_db = db.get_opcoes(st.session_state.user_id)
                if not opcoes_db.empty:
                    opcoes_db['ano'] = pd.to_datetime(opcoes_db['dt_operacao']).dt.year
                    opcoes_db['resultado_liquido'] = opcoes_db['resultado'].fillna(opcoes_db['vl_premio'])
                    resumo_sintetico = opcoes_db.groupby('ano')['resultado_liquido'].sum().reset_index()
                    resumo_sintetico['ano'] = resumo_sintetico['ano'].astype(str)
                    resumo_sintetico = resumo_sintetico.sort_values('ano', ascending=True)
                    
                    st.markdown('<h3 style="color: #ffffff; font-size: 1.2rem; margin-bottom: 1rem;">💰 Evolução de Dividendos Sintéticos</h3>', unsafe_allow_html=True)
                    
                    colors_sint = ['#EF553B' if val < 0 else '#636EFA' for val in resumo_sintetico['resultado_liquido']]
                    
                    fig_sint = px.bar(
                        resumo_sintetico,
                        x='ano',
                        y='resultado_liquido',
                        title='Resultado Líquido Anual com Opções (R$)',
                        text_auto='.2f',
                        labels={'resultado_liquido': 'Resultado Líquido (R$)', 'ano': 'Ano'}
                    )
                    fig_sint.update_traces(marker_color=colors_sint)
                    
                    x_data_sint = np.arange(len(resumo_sintetico))
                    y_data_sint = resumo_sintetico['resultado_liquido'].values
                    if len(x_data_sint) > 1:
                        z_sint = np.polyfit(x_data_sint, y_data_sint, 1)
                        p_sint = np.poly1d(z_sint)
                        fig_sint.add_scatter(x=resumo_sintetico['ano'], y=p_sint(x_data_sint), mode='lines', name='Tendência', line=dict(color='yellow', dash='dash'))
                        
                    fig_sint.update_xaxes(type='category')
                    st.plotly_chart(fig_sint, use_container_width=True)
                else:
                    st.info("Não há registros de opções para apresentar o gráfico de dividendos sintéticos. Vá para a aba Derivativos e importe seus dados.")
