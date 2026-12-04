# pyrefly: ignore[missing-import]
from datetime import datetime
import streamlit as st  # type: ignore
import pandas as pd  # type: ignore
import plotly.graph_objects as go  # type: ignore
import db
from utils.formatters import (
    get_annual_proventos_summary,
    infer_asset_type,
    compute_yoy_growth_pct,
    format_growth_pct,
    format_brl,
    escape_html,
)
from components.ui import render_top_header

@st.cache_data(ttl=10)
def get_cached_proventos(user_id):
    return db.get_proventos(user_id)

@st.cache_data(ttl=10)
def get_cached_assets(user_id):
    return db.get_all_assets(user_id)

def format_provento(val):
    if st.session_state.get('hide_values', False): return "••••••"
    return f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if not pd.isna(val) and val != 0 else "0,00"


def _fmt_provento_num(val, hide_values: bool = False) -> str:
    if hide_values:
        return "••••••"
    if pd.isna(val) or val is None or float(val) == 0.0:
        return "0,00"
    return f"{float(val):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def build_consolidado_anual_table_html(resumo_df: pd.DataFrame, hide_values: bool = False) -> str:
    """
    Constrói uma tabela HTML moderna e compacta para o 'Consolidado por Ano',
    seguindo a mesma linguagem visual de Proventos Dolarizados (card escuro,
    badges coloridos em Cresc %, destaque no mês recorde e linha de total acumulado).
    """
    meses_cols = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez']
    global_max_val = float(resumo_df[meses_cols].values.max()) if not resumo_df.empty else 0.0

    rows_html = []
    for _, row in resumo_df.iterrows():
        ano_str = escape_html(str(row['Ano']))
        cells = [
            f'<td style="padding: 10px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-family: monospace; font-size: 0.88rem; white-space: nowrap;">{ano_str}</td>'
        ]

        for m in meses_cols:
            m_val = float(row[m] or 0.0)
            m_fmt = _fmt_provento_num(m_val, hide_values=hide_values)
            is_record_month = (not hide_values and m_val == global_max_val and global_max_val > 0)
            if is_record_month:
                cells.append(
                    f'<td style="padding: 10px 8px; text-align: right; white-space: nowrap;">'
                    f'<span style="display: inline-block; padding: 2px 6px; border-radius: 6px; background: rgba(0, 204, 150, 0.14); color: #00CC96; font-weight: 700; font-size: 0.84rem;">{m_fmt}</span>'
                    f'</td>'
                )
            else:
                m_color = "#6E7681" if (not hide_values and m_val == 0.0) else "#E6EDF3"
                cells.append(
                    f'<td style="padding: 10px 8px; text-align: right; color: {m_color}; font-size: 0.84rem; white-space: nowrap;">{m_fmt}</td>'
                )

        mensal_fmt = _fmt_provento_num(row['Valor Mensal'], hide_values=hide_values)
        anual_fmt = _fmt_provento_num(row['Valor Anual'], hide_values=hide_values)
        cresc_num = float(row.get('Cresc %', 0.0) or 0.0)
        cresc_fmt = format_growth_pct(cresc_num, hide_values=hide_values)

        if hide_values:
            badge_bg, badge_color, badge_text = "rgba(255, 255, 255, 0.06)", "#9E9E9E", "••••••"
        elif cresc_num > 0:
            badge_bg, badge_color, badge_text = "rgba(0, 204, 150, 0.14)", "#00CC96", f"▲ {cresc_fmt}"
        elif cresc_num < 0:
            badge_bg, badge_color, badge_text = "rgba(239, 85, 59, 0.14)", "#EF553B", f"▼ {cresc_fmt}"
        else:
            badge_bg, badge_color, badge_text = "rgba(255, 255, 255, 0.06)", "#9E9E9E", cresc_fmt

        cells.append(
            f'<td style="padding: 10px 10px; text-align: right; font-weight: 600; color: #00CC96; font-size: 0.86rem; white-space: nowrap; border-left: 1px solid rgba(255,255,255,0.06);">{mensal_fmt}</td>'
        )
        cells.append(
            f'<td style="padding: 10px 10px; text-align: right; font-weight: 700; color: #3d9df3; font-size: 0.88rem; white-space: nowrap;">{anual_fmt}</td>'
        )
        cells.append(
            f'<td style="padding: 10px 10px; text-align: right; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 3px 8px; border-radius: 999px; background: {badge_bg}; color: {badge_color}; font-weight: 600; font-size: 0.80rem;">{badge_text}</span>'
            f'</td>'
        )

        rows_html.append(f'<tr style="border-bottom: 1px solid rgba(255,255,255,0.06);">{"".join(cells)}</tr>')

    # Linha de totais acumulados por mês e total geral anual
    footer_cells = [
        '<td style="padding: 11px 10px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.82rem; text-transform: uppercase; white-space: nowrap;">Total</td>'
    ]
    for m in meses_cols:
        col_sum = float(resumo_df[m].sum()) if not resumo_df.empty else 0.0
        footer_cells.append(
            f'<td style="padding: 11px 8px; text-align: right; font-weight: 600; color: #C9D1D9; font-size: 0.82rem; white-space: nowrap;">{_fmt_provento_num(col_sum, hide_values=hide_values)}</td>'
        )

    total_anual = float(resumo_df['Valor Anual'].sum()) if not resumo_df.empty else 0.0
    qtd_anos = len(resumo_df)
    anos_lbl = "1 ano" if qtd_anos == 1 else f"{qtd_anos} anos"

    footer_cells.append(
        '<td style="padding: 11px 10px; text-align: right; color: #9E9E9E; font-size: 0.82rem; border-left: 1px solid rgba(255,255,255,0.08);">—</td>'
    )
    footer_cells.append(
        f'<td style="padding: 11px 10px; text-align: right; font-weight: 700; color: #3d9df3; font-size: 0.90rem; white-space: nowrap;">{_fmt_provento_num(total_anual, hide_values=hide_values)}</td>'
    )
    footer_cells.append(
        f'<td style="padding: 11px 10px; text-align: right; font-size: 0.80rem; color: #9E9E9E; white-space: nowrap;">{anos_lbl}</td>'
    )

    header_cells = [
        '<th style="padding: 11px 10px; text-align: center; font-size: 0.74rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Ano</th>'
    ]
    for m in meses_cols:
        header_cells.append(
            f'<th style="padding: 11px 8px; text-align: right; font-size: 0.74rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">{m}</th>'
        )
    header_cells.append(
        '<th style="padding: 11px 10px; text-align: right; font-size: 0.74rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; border-left: 1px solid rgba(255,255,255,0.08);">Valor Mensal</th>'
    )
    header_cells.append(
        '<th style="padding: 11px 10px; text-align: right; font-size: 0.74rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Valor Anual</th>'
    )
    header_cells.append(
        '<th style="padding: 11px 10px; text-align: right; font-size: 0.74rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap;">Cresc %</th>'
    )

    return (
        '<div style="border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; overflow-x: auto; background: rgba(255,255,255,0.02); box-shadow: 0 4px 16px rgba(0,0,0,0.22);">'
        '<table style="width: 100%; border-collapse: collapse; margin: 0;">'
        '<thead>'
        f'<tr style="background: rgba(255,255,255,0.05); border-bottom: 1px solid rgba(255,255,255,0.10);">{"".join(header_cells)}</tr>'
        '</thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        '<tfoot>'
        f'<tr style="background: rgba(61, 157, 243, 0.10); border-top: 1px solid rgba(61, 157, 243, 0.25);">{"".join(footer_cells)}</tr>'
        '</tfoot>'
        '</table>'
        '</div>'
    )


def build_proventos_dolarizados_table_html(resumo_us: pd.DataFrame, hide_values: bool = False) -> str:
    """
    Constrói uma tabela HTML compacta e estilizada para a seção 'Proventos Dolarizados',
    com alinhamento preciso, badges coloridos de crescimento anual e linha de total acumulado.
    """
    rows_html = []
    max_val = float(resumo_us['Valor'].max()) if not resumo_us.empty else 0.0
    total_val = float(resumo_us['Valor'].sum()) if not resumo_us.empty else 0.0

    for _, row in resumo_us.iterrows():
        ano_str = escape_html(str(row['Ano']))
        val_num = float(row['Valor'] or 0.0)
        cresc_num = float(row.get('Cresc %', 0.0) or 0.0)

        val_fmt = "R$ ••••••" if hide_values else format_brl(val_num)
        cresc_fmt = format_growth_pct(cresc_num, hide_values=hide_values)

        is_peak = (val_num == max_val and max_val > 0 and len(resumo_us) > 1)
        val_color = "#00CC96" if is_peak else "#E6EDF3"

        if hide_values:
            badge_bg = "rgba(255, 255, 255, 0.06)"
            badge_color = "#9E9E9E"
            badge_text = "••••••"
        elif cresc_num > 0:
            badge_bg = "rgba(0, 204, 150, 0.14)"
            badge_color = "#00CC96"
            badge_text = f"▲ {cresc_fmt}"
        elif cresc_num < 0:
            badge_bg = "rgba(239, 85, 59, 0.14)"
            badge_color = "#EF553B"
            badge_text = f"▼ {cresc_fmt}"
        else:
            badge_bg = "rgba(255, 255, 255, 0.06)"
            badge_color = "#9E9E9E"
            badge_text = cresc_fmt

        rows_html.append(
            f'<tr style="border-bottom: 1px solid rgba(255,255,255,0.06);">'
            f'<td style="padding: 11px 14px; text-align: center; font-weight: 700; color: #FFFFFF; font-family: monospace; font-size: 0.92rem;">{ano_str}</td>'
            f'<td style="padding: 11px 14px; text-align: right; font-weight: 600; color: {val_color}; font-size: 0.92rem; white-space: nowrap;">{val_fmt}</td>'
            f'<td style="padding: 11px 14px; text-align: right; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 3px 9px; border-radius: 999px; background: {badge_bg}; color: {badge_color}; font-weight: 600; font-size: 0.82rem;">{badge_text}</span>'
            f'</td></tr>'
        )

    total_fmt = "R$ ••••••" if hide_values else format_brl(total_val)
    qtd_anos = len(resumo_us)
    anos_lbl = "1 ano" if qtd_anos == 1 else f"{qtd_anos} anos"

    return (
        '<div style="border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; overflow: hidden; background: rgba(255,255,255,0.02); box-shadow: 0 4px 16px rgba(0,0,0,0.22);">'
        '<table style="width: 100%; border-collapse: collapse; margin: 0;">'
        '<thead>'
        '<tr style="background: rgba(255,255,255,0.05); border-bottom: 1px solid rgba(255,255,255,0.10);">'
        '<th style="padding: 11px 14px; text-align: center; font-size: 0.76rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: #9E9E9E;">Ano</th>'
        '<th style="padding: 11px 14px; text-align: right; font-size: 0.76rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: #9E9E9E;">Valor (R$)</th>'
        '<th style="padding: 11px 14px; text-align: right; font-size: 0.76rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: #9E9E9E;">Cresc %</th>'
        '</tr>'
        '</thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        '<tfoot>'
        '<tr style="background: rgba(61, 157, 243, 0.10); border-top: 1px solid rgba(61, 157, 243, 0.25);">'
        '<td style="padding: 11px 14px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.85rem; text-transform: uppercase;">Total</td>'
        f'<td style="padding: 11px 14px; text-align: right; font-weight: 700; color: #3d9df3; font-size: 0.95rem; white-space: nowrap;">{total_fmt}</td>'
        f'<td style="padding: 11px 14px; text-align: right; font-size: 0.8rem; color: #9E9E9E;">{anos_lbl}</td>'
        '</tr>'
        '</tfoot>'
        '</table>'
        '</div>'
    )


def build_proventos_dolarizados_chart(resumo_us: pd.DataFrame, hide_values: bool = False) -> go.Figure:
    """
    Constrói um gráfico de barras Plotly moderno para a evolução anual dos Proventos Dolarizados,
    destacando o ano recorde em verde esmeralda e anos futuros parciais em azul translúcido.
    """
    current_year = datetime.now().year
    anos = resumo_us['Ano'].astype(str).tolist()
    valores = [float(v or 0.0) for v in resumo_us['Valor'].tolist()]
    crescs = [float(c or 0.0) for c in resumo_us['Cresc %'].tolist()]
    max_val = max(valores) if valores else 0.0

    bar_colors = []
    for a_str, v in zip(anos, valores):
        try:
            a_int = int(a_str)
        except ValueError:
            a_int = current_year
        if v == max_val and max_val > 0 and len(valores) > 1:
            bar_colors.append("#00CC96")
        elif a_int > current_year:
            bar_colors.append("rgba(61, 157, 243, 0.45)")
        else:
            bar_colors.append("#3d9df3")

    if hide_values:
        text_labels = ["••••" for _ in valores]
        hover_texts = [f"<b>{a}</b><br>Valor: R$ ••••••<br>Cresc %: ••••••" for a in anos]
    else:
        text_labels = [format_brl(v) for v in valores]
        hover_texts = [
            f"<b>{a}</b><br>Valor: {format_brl(v)}<br>Cresc %: {format_growth_pct(c)}"
            for a, v, c in zip(anos, valores, crescs)
        ]

    fig = go.Figure(
        data=[
            go.Bar(
                x=anos,
                y=valores,
                marker=dict(color=bar_colors, line=dict(width=0)),
                text=text_labels,
                textposition="outside",
                textfont=dict(color="#E6EDF3", size=11),
                hovertext=hover_texts,
                hoverinfo="text",
                width=0.55,
            )
        ]
    )

    chart_height = max(295, 44 * len(anos) + 95)
    y_max = (max_val * 1.22) if max_val > 0 else 100.0

    fig.update_layout(
        height=chart_height,
        margin=dict(t=28, b=24, l=16, r=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#E6EDF3"),
        showlegend=False,
        xaxis=dict(
            type="category",
            showgrid=False,
            linecolor="rgba(255,255,255,0.12)",
            tickfont=dict(size=12, color="#E6EDF3"),
        ),
        yaxis=dict(
            range=[0, y_max],
            showgrid=True,
            gridcolor="rgba(255,255,255,0.06)",
            zeroline=False,
            showticklabels=not hide_values,
            tickprefix="R$ ",
            separatethousands=True,
            tickfont=dict(size=11, color="#9E9E9E"),
        ),
    )
    return fig


def render_proventos_dolarizados_section(resumo_us: pd.DataFrame, hide_values: bool = False):
    """Renderiza a seção de Proventos Dolarizados em layout 2 colunas: tabela compacta + gráfico de barras."""
    col_tbl, col_chart = st.columns([1.05, 1.65], gap="large")
    with col_tbl:
        st.markdown(
            build_proventos_dolarizados_table_html(resumo_us, hide_values=hide_values),
            unsafe_allow_html=True,
        )
    with col_chart:
        fig = build_proventos_dolarizados_chart(resumo_us, hide_values=hide_values)
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

@st.dialog("🔍 Detalhamento por Ativo no Mês", width="medium", dismissible=False)
def show_proventos_classe_dialog(classe, df_mes):
    st.markdown(f"### Classe: **{classe}**")
    st.write("Detalhamento dos proventos recebidos por ativo nesta classe no mês.")
    
    # Filtrar e agrupar mês
    df_mes_classe = df_mes[df_mes['tipo_ativo'] == classe].copy() if not df_mes.empty else pd.DataFrame()
    if not df_mes_classe.empty:
        df_mes_grouped = df_mes_classe.groupby('ticker')['valor'].sum().reset_index()
        df_mes_grouped.columns = ['Ativo', 'Valor Mês']
        # Trazer apenas os registros que tiveram valores maior do que zero
        df_mes_grouped = df_mes_grouped[df_mes_grouped['Valor Mês'] > 0]
        df_mes_grouped = df_mes_grouped.sort_values('Valor Mês', ascending=False)
    else:
        df_mes_grouped = pd.DataFrame(columns=['Ativo', 'Valor Mês'])
        
    if df_mes_grouped.empty:
        st.info("Nenhum lançamento com valor recebido maior do que zero neste mês.")
    else:
        # Formatação
        display_assets = df_mes_grouped.copy()
        display_assets['Valor Mês'] = display_assets['Valor Mês'].apply(format_provento)
        
        styled_assets = display_assets.style.set_properties(**{'text-align': 'right'}, subset=['Valor Mês']) \
                                             .set_properties(**{'color': '#00CC96'}, subset=['Valor Mês'])
        
        st.dataframe(styled_assets, hide_index=True, use_container_width=True)
        
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("Fechar", use_container_width=True):
        st.session_state.active_dialog_classe = None
        st.rerun()

def render_proventos_resumo_view():
    if 'active_dialog_classe' not in st.session_state:
        st.session_state.active_dialog_classe = None
        
    render_top_header("📊 Resumo de Proventos", "Consolidado histórico de proventos recebidos por ano, moeda e classe de ativos.")
    
    proventos_df = get_cached_proventos(st.session_state.user_id)
    if proventos_df.empty:
        st.info("Nenhum dado de provento registrado.")
        return

    # Otimização: Carrega os ativos apenas uma vez usando cache
    assets_df = get_cached_assets(st.session_state.user_id)
    if not assets_df.empty:
        full_assets_map = dict(zip(assets_df['ticker'], assets_df['asset_type']))
    else:
        full_assets_map = {}

    # Usamos st.tabs para dividir as duas visões
    tab_consolidado, tab_classe = st.tabs(["📅 Evolução Anual", "📂 Distribuição por Classe"])


    with tab_consolidado:
        anos_disponiveis = sorted([int(a) for a in proventos_df['ano'].unique()], reverse=True)
        
        st.markdown('<h3 style="color: #ffffff; font-size: 1.2rem; margin-bottom: 1rem;">📅 Consolidado por Ano</h3>', unsafe_allow_html=True)
        resumo_df = get_annual_proventos_summary(proventos_df, anos_disponiveis)
        
        if not resumo_df.empty:
            hide_vals = st.session_state.get('hide_values', False)
            st.markdown(
                build_consolidado_anual_table_html(resumo_df, hide_values=hide_vals),
                unsafe_allow_html=True,
            )

            # ---- Proventos Stocks e Reits ----
            has_us_assets = not assets_df[assets_df['asset_type'].isin(['Stocks', 'Reits'])].empty if not assets_df.empty else False
            if has_us_assets:
                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown('<h3 style="color: #ffffff; font-size: 1.2rem; margin-bottom: 1rem;">💵 Proventos Dolarizados (Valores em R$)</h3>', unsafe_allow_html=True)
                us_tickers = [t for t in proventos_df['ticker'].unique() if full_assets_map.get(t, infer_asset_type(t)) in ['Stocks', 'Reits']]
                df_us_prov = proventos_df[proventos_df['ticker'].isin(us_tickers)]
                
                if not df_us_prov.empty:
                    resumo_us = df_us_prov.groupby('ano')['valor'].sum().reset_index().rename(columns={'ano': 'Ano', 'valor': 'Valor'})
                    resumo_us['Ano_Int'] = resumo_us['Ano'].astype(int)
                    resumo_us = resumo_us.sort_values('Ano_Int', ascending=True).drop(columns=['Ano_Int']).reset_index(drop=True)
                    resumo_us['Ano'] = resumo_us['Ano'].astype(str)
                    resumo_us['Cresc %'] = compute_yoy_growth_pct(resumo_us['Valor'])

                    render_proventos_dolarizados_section(resumo_us, hide_values=hide_vals)
                else:
                    st.info("Nenhum provento de Stocks ou Reits registrado.")

    with tab_classe:
        # Filtros de seleção de Ano e Mês
        anos_disponiveis = sorted([int(a) for a in proventos_df['ano'].unique()], reverse=True)
        
        # Determina o ano atual por padrão
        from datetime import datetime
        ano_atual = datetime.now().year
        default_ano_idx = anos_disponiveis.index(ano_atual) if ano_atual in anos_disponiveis else 0
        
        col_sel1, col_sel2 = st.columns(2)
        with col_sel1:
            ano_selecionado = st.selectbox("📅 Selecione o Ano", anos_disponiveis, index=default_ano_idx, key="sel_ano_classe")
        
        df_ano = proventos_df[proventos_df['ano'] == ano_selecionado]
        meses_nomes_dict = {
            1: 'Janeiro', 2: 'Fevereiro', 3: 'Março', 4: 'Abril', 
            5: 'Maio', 6: 'Junho', 7: 'Julho', 8: 'Agosto', 
            9: 'Setembro', 10: 'Outubro', 11: 'Novembro', 12: 'Dezembro'
        }
        meses_disponiveis_nums = sorted(df_ano['mes'].unique())
        meses_opcoes = [meses_nomes_dict[m] for m in meses_disponiveis_nums]
        
        # Determina o mês atual por padrão
        mes_atual_num = datetime.now().month
        mes_atual_nome = meses_nomes_dict.get(mes_atual_num, "")
        default_mes_idx = meses_opcoes.index(mes_atual_nome) if mes_atual_nome in meses_opcoes else 0
        
        with col_sel2:
            mes_selecionado_nome = st.selectbox("🗓️ Selecione o Mês", meses_opcoes, index=default_mes_idx, key="sel_mes_classe")
            
        mes_selecionado_num = {v: k for k, v in meses_nomes_dict.items()}[mes_selecionado_nome]
        
        # Otimizado: full_assets_map já foi carregado e mapeado no início da view
        
        df_ano_filtered = df_ano.copy()
        df_ano_filtered['tipo_ativo'] = df_ano_filtered['ticker'].apply(lambda t: full_assets_map.get(t, infer_asset_type(t)))
        
        df_grouped_ano = df_ano_filtered.groupby('tipo_ativo')['valor'].sum().reset_index()
        df_grouped_ano.columns = ['Classe', 'Valor Ano']
        df_grouped_ano = df_grouped_ano.sort_values(by='Valor Ano', ascending=False)
        total_recebido_ano = df_grouped_ano['Valor Ano'].sum()
        df_grouped_ano['% Ano'] = (df_grouped_ano['Valor Ano'] / total_recebido_ano) * 100 if total_recebido_ano > 0 else 0
        
        if df_grouped_ano.empty or total_recebido_ano == 0:
            st.info(f"Nenhum provento recebido em {ano_selecionado}.")
        else:
            df_mes = df_ano[df_ano['mes'] == mes_selecionado_num].copy()
            df_mes['tipo_ativo'] = df_mes['ticker'].apply(lambda t: full_assets_map.get(t, infer_asset_type(t)))
            df_grouped_mes = df_mes.groupby('tipo_ativo')['valor'].sum().reset_index()
            df_grouped_mes.columns = ['Classe', 'Valor Mês']
            df_grouped_mes = df_grouped_mes.sort_values(by='Valor Mês', ascending=False)
            total_recebido_mes = df_grouped_mes['Valor Mês'].sum()
            df_grouped_mes['% Mês'] = (df_grouped_mes['Valor Mês'] / total_recebido_mes) * 100 if total_recebido_mes > 0 else 0
            
            # Merge
            df_merged = pd.merge(df_grouped_ano[['Classe', 'Valor Ano', '% Ano']], df_grouped_mes[['Classe', 'Valor Mês', '% Mês']], on='Classe', how='outer').fillna(0)
            df_merged = df_merged.sort_values(by='Valor Ano', ascending=False)
            df_merged = df_merged[['Classe', 'Valor Mês', '% Mês', 'Valor Ano', '% Ano']]
            
            # Totalizadores no topo
            st.markdown("<br>", unsafe_allow_html=True)
            col_tot1, col_tot2 = st.columns(2)
            
            total_fmt = "R$ ••••••" if st.session_state.get('hide_values', False) else f"R$ {total_recebido_mes:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            total_ano_fmt = "R$ ••••••" if st.session_state.get('hide_values', False) else f"R$ {total_recebido_ano:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            
            with col_tot1:
                st.markdown(
                    f"""
                    <div style='background-color: var(--table-header-bg); padding: 15px; border-radius: 10px; border: 1px solid var(--border-color); text-align: center; margin-bottom: 20px;'>
                        <span style='font-size: 0.9rem; color: var(--text-secondary); text-transform: uppercase; font-weight: 600;'>💰 Total Recebido no Mês</span>
                        <h2 style='color: #00CC96; margin: 5px 0 0 0; font-size: 2.2rem; font-weight: bold;'>{total_fmt}</h2>
                    </div>
                    """, 
                    unsafe_allow_html=True
                )
                
            with col_tot2:
                st.markdown(
                    f"""
                    <div style='background-color: var(--table-header-bg); padding: 15px; border-radius: 10px; border: 1px solid var(--border-color); text-align: center; margin-bottom: 20px;'>
                        <span style='font-size: 0.9rem; color: var(--text-secondary); text-transform: uppercase; font-weight: 600;'>📅 Total Recebido no Ano</span>
                        <h2 style='color: #3d9df3; margin: 5px 0 0 0; font-size: 2.2rem; font-weight: bold;'>{total_ano_fmt}</h2>
                    </div>
                    """, 
                    unsafe_allow_html=True
                )
            
            col_tabela, col_grafico_mes, col_grafico_ano = st.columns([1.2, 1, 1])
            
            with col_tabela:
                st.markdown("<h4 style='margin-bottom: 10px;'>📂 Valores por Classe</h4>", unsafe_allow_html=True)
                display_grouped = df_merged.copy()
                display_grouped['Valor Mês'] = display_grouped['Valor Mês'].apply(format_provento)
                display_grouped['% Mês'] = display_grouped['% Mês'].apply(lambda x: f"{x:.1f}%" if x > 0 else "0,0%")
                display_grouped['Valor Ano'] = display_grouped['Valor Ano'].apply(format_provento)
                display_grouped['% Ano'] = display_grouped['% Ano'].apply(lambda x: f"{x:.1f}%" if x > 0 else "0,0%")
                
                styled_grouped = display_grouped.style.set_properties(**{'text-align': 'center'}, subset=['% Mês', '% Ano']) \
                                                     .set_properties(**{'text-align': 'right'}, subset=['Valor Mês', 'Valor Ano']) \
                                                     .set_properties(**{'color': '#00CC96'}, subset=['Valor Mês']) \
                                                     .set_properties(**{'color': '#3d9df3'}, subset=['Valor Ano'])
                
                table_sel_key = st.session_state.get('table_key', 0)
                selected_row = st.dataframe(
                    styled_grouped, 
                    hide_index=True, 
                    use_container_width=True,
                    on_select="rerun",
                    selection_mode="single-row",
                    key=f"proventos_classe_table_{st.session_state.refresh_id}_{table_sel_key}"
                )
                
                if selected_row.selection.rows:
                    row_idx = selected_row.selection.rows[0]
                    classe_selecionada = df_merged.iloc[row_idx]['Classe']
                    st.session_state.active_dialog_classe = classe_selecionada
                    st.session_state.table_key = table_sel_key + 1
                    st.rerun()
                    
                if st.session_state.get('active_dialog_classe'):
                    show_proventos_classe_dialog(st.session_state.active_dialog_classe, df_mes)
                
            import plotly.express as px
            classes_unicas = df_merged['Classe'].unique()
            palette = px.colors.qualitative.Pastel
            color_map = {cls: palette[i % len(palette)] for i, cls in enumerate(classes_unicas)}
            
            with col_grafico_mes:
                st.markdown("<h4 style='margin-bottom: 10px;'>📊 Distribuição do Mês</h4>", unsafe_allow_html=True)
                if total_recebido_mes == 0:
                    st.info(f"Nenhum provento no mês.")
                else:
                    graph_df_mes = df_merged[df_merged['Valor Mês'] > 0].copy()
                    if st.session_state.get('hide_values', False):
                        hover_temp = "%{label}<br>%{percent}"
                        label_info = "percent+label"
                    else:
                        hover_temp = "%{label}<br>R$ %{value:,.2f}<br>%{percent}"
                        label_info = "percent+label"
                        
                    fig_mes = px.pie(
                        graph_df_mes, 
                        values='Valor Mês', 
                        names='Classe', 
                        hole=0.4,
                        color='Classe',
                        color_discrete_map=color_map
                    )
                    
                    fig_mes.update_traces(
                        textposition='inside', 
                        textinfo=label_info,
                        hovertemplate=hover_temp
                    )
                    
                    fig_mes.update_layout(
                        showlegend=True,
                        legend=dict(orientation="h", yanchor="bottom", y=-0.2, xanchor="center", x=0.5),
                        margin=dict(t=10, b=10, l=10, r=10),
                        paper_bgcolor='rgba(0,0,0,0)',
                        plot_bgcolor='rgba(0,0,0,0)',
                        font=dict(color='white')
                    )
                    st.plotly_chart(fig_mes, use_container_width=True)
                    
            with col_grafico_ano:
                st.markdown("<h4 style='margin-bottom: 10px;'>📊 Acumulado do Ano</h4>", unsafe_allow_html=True)
                graph_df_ano = df_merged[df_merged['Valor Ano'] > 0].copy()
                
                if st.session_state.get('hide_values', False):
                    hover_temp = "%{label}<br>%{percent}"
                    label_info = "percent+label"
                else:
                    hover_temp = "%{label}<br>R$ %{value:,.2f}<br>%{percent}"
                    label_info = "percent+label"
                    
                fig_ano = px.pie(
                    graph_df_ano, 
                    values='Valor Ano', 
                    names='Classe', 
                    hole=0.4,
                    color='Classe',
                    color_discrete_map=color_map
                )
                
                fig_ano.update_traces(
                    textposition='inside', 
                    textinfo=label_info,
                    hovertemplate=hover_temp
                )
                
                fig_ano.update_layout(
                    showlegend=True,
                    legend=dict(orientation="h", yanchor="bottom", y=-0.2, xanchor="center", x=0.5),
                    margin=dict(t=10, b=10, l=10, r=10),
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)',
                    font=dict(color='white')
                )
                st.plotly_chart(fig_ano, use_container_width=True)
