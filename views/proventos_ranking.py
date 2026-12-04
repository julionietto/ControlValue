# pyrefly: ignore[missing-import]
import streamlit as st  # type: ignore
import pandas as pd  # type: ignore
import plotly.graph_objects as go  # type: ignore
import db
from utils.formatters import format_ticker_for_display, format_brl, escape_html
from components.ui import render_top_header


def _fmt_pct_br(val: float, hide_values: bool = False) -> str:
    if hide_values:
        return "••••••"
    if pd.isna(val) or val is None:
        return "0,00%"
    return f"{float(val):,.2f}%".replace(",", "X").replace(".", ",").replace("X", ".")


def build_ranking_pagadores_table_html(ranking_df: pd.DataFrame, hide_values: bool = False) -> str:
    """
    Constrói uma tabela HTML moderna e compacta para o 'Ranking de Pagadores',
    seguindo a mesma linguagem visual do Resumo de Proventos (card escuro,
    badges no pódio e na participação %, sem rolagem lateral e com rodapé de total).
    """
    total_val = float(ranking_df['Valor Anual'].sum()) if not ranking_df.empty else 0.0
    max_val = float(ranking_df['Valor Anual'].max()) if not ranking_df.empty else 0.0
    rows_html = []

    for _, row in ranking_df.iterrows():
        pos = int(row['Posição'])
        ativo_str = escape_html(str(row['Ativo']))
        val_num = float(row['Valor Anual'] or 0.0)
        part_pct = (val_num / total_val * 100.0) if total_val > 0 else 0.0

        val_fmt = "R$ ••••••" if hide_values else format_brl(val_num)
        part_fmt = _fmt_pct_br(part_pct, hide_values=hide_values)

        if pos == 1:
            pos_html = '<span style="display: inline-block; padding: 2px 8px; border-radius: 999px; background: rgba(245, 197, 66, 0.16); color: #F5C542; font-weight: 700; font-size: 0.76rem;">🥇 #1</span>'
        elif pos == 2:
            pos_html = '<span style="display: inline-block; padding: 2px 8px; border-radius: 999px; background: rgba(203, 213, 225, 0.14); color: #CBD5E1; font-weight: 700; font-size: 0.76rem;">🥈 #2</span>'
        elif pos == 3:
            pos_html = '<span style="display: inline-block; padding: 2px 8px; border-radius: 999px; background: rgba(224, 159, 90, 0.16); color: #E09F5A; font-weight: 700; font-size: 0.76rem;">🥉 #3</span>'
        else:
            pos_html = f'<span style="color: #9E9E9E; font-weight: 600; font-family: monospace; font-size: 0.80rem;">#{pos}</span>'

        is_leader = (not hide_values and val_num == max_val and max_val > 0)
        val_color = "#00CC96" if is_leader else "#E6EDF3"

        if hide_values:
            badge_bg, badge_color = "rgba(255, 255, 255, 0.06)", "#9E9E9E"
        elif pos == 1:
            badge_bg, badge_color = "rgba(0, 204, 150, 0.14)", "#00CC96"
        else:
            badge_bg, badge_color = "rgba(61, 157, 243, 0.14)", "#3d9df3"

        rows_html.append(
            f'<tr style="border-bottom: 1px solid rgba(255,255,255,0.06);">'
            f'<td style="padding: 9px 10px; text-align: center; white-space: nowrap;">{pos_html}</td>'
            f'<td style="padding: 9px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-family: monospace; font-size: 0.84rem; white-space: nowrap;">{ativo_str}</td>'
            f'<td style="padding: 9px 12px; text-align: right; font-weight: 600; color: {val_color}; font-size: 0.84rem; white-space: nowrap;">{val_fmt}</td>'
            f'<td style="padding: 9px 10px; text-align: right; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 2px 8px; border-radius: 999px; background: {badge_bg}; color: {badge_color}; font-weight: 600; font-size: 0.74rem;">{part_fmt}</span>'
            f'</td></tr>'
        )

    total_fmt = "R$ ••••••" if hide_values else format_brl(total_val)
    total_pct_fmt = "••••••" if hide_values else "100,00%"
    qtd_ativos = len(ranking_df)
    ativos_lbl = "1 ativo" if qtd_ativos == 1 else f"{qtd_ativos} ativos"

    return (
        '<div style="border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; overflow: hidden; background: rgba(255,255,255,0.02); box-shadow: 0 4px 16px rgba(0,0,0,0.22);">'
        '<table style="width: 100%; border-collapse: collapse; margin: 0;">'
        '<thead>'
        '<tr style="background: rgba(255,255,255,0.05); border-bottom: 1px solid rgba(255,255,255,0.10);">'
        '<th style="padding: 10px 10px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Posição</th>'
        '<th style="padding: 10px 10px; text-align: center; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Ativo</th>'
        '<th style="padding: 10px 12px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Valor Anual (R$)</th>'
        '<th style="padding: 10px 10px; text-align: right; font-size: 0.70rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Part. %</th>'
        '</tr>'
        '</thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        '<tfoot>'
        '<tr style="background: rgba(61, 157, 243, 0.10); border-top: 1px solid rgba(61, 157, 243, 0.25);">'
        '<td style="padding: 10px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.78rem; text-transform: uppercase; white-space: nowrap;">Total</td>'
        f'<td style="padding: 10px 10px; text-align: center; font-size: 0.76rem; color: #9E9E9E; white-space: nowrap;">{ativos_lbl}</td>'
        f'<td style="padding: 10px 12px; text-align: right; font-weight: 700; color: #3d9df3; font-size: 0.86rem; white-space: nowrap;">{total_fmt}</td>'
        f'<td style="padding: 10px 10px; text-align: right; font-weight: 600; color: #C9D1D9; font-size: 0.76rem; white-space: nowrap;">{total_pct_fmt}</td>'
        '</tr>'
        '</tfoot>'
        '</table>'
        '</div>'
    )


def build_ranking_pagadores_chart(ranking_df: pd.DataFrame, hide_values: bool = False) -> go.Figure:
    """
    Constrói um gráfico de barras horizontal Plotly alinhado ao ranking (líder no topo),
    evitando sobreposição de rótulos mesmo com dezenas de ativos na carteira.
    """
    ativos = ranking_df['Ativo'].astype(str).tolist()
    valores = [float(v or 0.0) for v in ranking_df['Valor Anual'].tolist()]
    posicoes = [int(p) for p in ranking_df['Posição'].tolist()]
    total_val = sum(valores)
    max_val = max(valores) if valores else 0.0

    bar_colors = [
        "#00CC96" if (p == 1 and v > 0) else "#3d9df3"
        for p, v in zip(posicoes, valores)
    ]

    if hide_values:
        text_labels = ["••••" for _ in valores]
        hover_texts = [f"<b>#{p} · {a}</b><br>Valor Anual: R$ ••••••<br>Part. %: ••••••" for p, a in zip(posicoes, ativos)]
    else:
        text_labels = [format_brl(v) for v in valores]
        hover_texts = [
            f"<b>#{p} · {a}</b><br>Valor Anual: {format_brl(v)}<br>Part. %: {_fmt_pct_br((v / total_val * 100.0) if total_val > 0 else 0.0)}"
            for p, a, v in zip(posicoes, ativos, valores)
        ]

    fig = go.Figure(
        data=[
            go.Bar(
                y=ativos,
                x=valores,
                orientation="h",
                marker=dict(color=bar_colors, line=dict(width=0)),
                text=text_labels,
                textposition="outside",
                textfont=dict(color="#E6EDF3", size=11),
                hovertext=hover_texts,
                hoverinfo="text",
                cliponaxis=False,
            )
        ]
    )

    chart_height = max(320, 38 * len(ativos) + 75)
    x_max = (max_val * 1.24) if max_val > 0 else 100.0

    fig.update_layout(
        height=chart_height,
        margin=dict(t=16, b=24, l=12, r=24),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#E6EDF3"),
        showlegend=False,
        yaxis=dict(
            type="category",
            autorange="reversed",
            showgrid=False,
            tickfont=dict(size=11, color="#E6EDF3", family="monospace"),
        ),
        xaxis=dict(
            range=[0, x_max],
            showgrid=True,
            gridcolor="rgba(255,255,255,0.06)",
            zeroline=False,
            showticklabels=not hide_values,
            tickprefix="R$ ",
            separatethousands=True,
            tickfont=dict(size=10, color="#9E9E9E"),
        ),
    )
    return fig


def render_ranking_pagadores_section(ranking_df: pd.DataFrame, hide_values: bool = False):
    """Renderiza o Ranking de Pagadores lado a lado: tabela compacta estilizada + gráfico horizontal."""
    col_tbl, col_chart = st.columns([1.05, 1.55], gap="large")
    with col_tbl:
        st.markdown(
            build_ranking_pagadores_table_html(ranking_df, hide_values=hide_values),
            unsafe_allow_html=True,
        )
    with col_chart:
        fig = build_ranking_pagadores_chart(ranking_df, hide_values=hide_values)
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def render_proventos_ranking_view():
    render_top_header("🏆 Ranking de Pagadores", "Visualização dos ativos que mais geraram renda passiva na sua carteira.")

    proventos_df = db.get_proventos(st.session_state.user_id)
    if proventos_df.empty:
        st.info("Nenhum dado de provento registrado.")
        return

    anos_disponiveis = sorted([int(a) for a in proventos_df['ano'].unique()], reverse=True)
    st.markdown("<br>", unsafe_allow_html=True)

    col_sel, _ = st.columns([0.15, 0.85])
    with col_sel:
        ano_selecionado = st.selectbox("Selecione o Ano", anos_disponiveis, key="ano_ranking_prov")

    df_ano_ranking = proventos_df[proventos_df['ano'] == ano_selecionado].copy()

    if not df_ano_ranking.empty:
        ranking_df = df_ano_ranking.groupby('ticker')['valor'].sum().reset_index()
        ranking_df.rename(columns={'valor': 'Valor Anual', 'ticker': 'Ativo'}, inplace=True)
        ranking_df = ranking_df[ranking_df['Valor Anual'] > 0].copy()

        if ranking_df.empty:
            st.info(f"Nenhum provento pago registrado para o ano {ano_selecionado}.")
            return

        ranking_df['Ativo'] = ranking_df['Ativo'].apply(format_ticker_for_display)
        ranking_df = ranking_df.sort_values(by='Valor Anual', ascending=False).reset_index(drop=True)
        ranking_df.index = ranking_df.index + 1
        ranking_df = ranking_df.reset_index().rename(columns={'index': 'Posição'})

        is_hidden = st.session_state.get('hide_values', False)
        render_ranking_pagadores_section(ranking_df, hide_values=is_hidden)
    else:
        st.info(f"Nenhum provento registrado para o ano {ano_selecionado}.")
