# pyrefly: ignore[missing-import]
import streamlit as st  # type: ignore
import pandas as pd
import time
import db
from components.ui import render_top_header
from utils.formatters import escape_html
from vg_research_service import fetch_vg_research_prices


def render_admin_import_precos_view():
    """Tela de Ativos e Preços para o Administrador (Web Scraping VG Research e manutenção)."""
    render_top_header("📊 Ativos e Preços", "Consulta, busca automatizada e gestão de Preço Teto e Preço Justo.")

    df = db.get_all_ativos_precos()
    if not df.empty:
        df = df.sort_values(by='codigo', ascending=True).reset_index(drop=True)

    # Métricas Resumidas
    total_ativos = len(df)
    last_upd_str = "-"
    if not df.empty and 'updated_at' in df.columns and not df['updated_at'].dropna().empty:
        max_dt = pd.to_datetime(df['updated_at'].max())
        if max_dt.tzinfo is None:
            max_dt = max_dt.tz_localize('UTC')
        max_dt_sp = max_dt.tz_convert('America/Sao_Paulo')
        last_upd_str = max_dt_sp.strftime('%d/%m/%Y às %H:%M')

    col_m1, col_m2 = st.columns(2)
    with col_m1:
        st.markdown(f'''
        <div class="metric-card">
            <div class="metric-title">Total de Ativos Cadastrados</div>
            <div class="metric-value">{total_ativos}</div>
        </div>
        ''', unsafe_allow_html=True)
    with col_m2:
        st.markdown(f'''
        <div class="metric-card">
            <div class="metric-title">Última Atualização</div>
            <div class="metric-value" style="font-size: 1.15rem;">{last_upd_str}</div>
        </div>
        ''', unsafe_allow_html=True)

    st.markdown("<div style='margin-top: 18px;'></div>", unsafe_allow_html=True)

    # Barra superior da tabela: Filtro à esquerda + Botão "Buscar preços" na parte superior direita
    col_top_left, col_top_right = st.columns([3, 1], vertical_alignment="bottom")
    with col_top_left:
        search_query = st.text_input(
            "🔍 Filtrar por Código:",
            placeholder="Ex: ITSA4, BBAS3, VALE3, HGLG11..."
        ).strip().upper()
    with col_top_right:
        buscar_clicked = st.button(
            "Buscar preços",
            type="primary",
            use_container_width=True,
            key="btn_buscar_precos_vg"
        )

    if buscar_clicked:
        with st.spinner("Conectando à VG Research e buscando preços (VG VIP + Dividendos em Dólar)..."):
            ok_scrape, msg_scrape, records = fetch_vg_research_prices()
        if not ok_scrape:
            st.error(f"❌ {msg_scrape}")
        else:
            with st.spinner(f"Salvando {len(records)} ativo(s) no banco de dados..."):
                ok_save, msg_save, total_saved = db.upsert_ativos_precos_batch(records, replace_existing=False)
            if ok_save:
                st.success(f"✅ {msg_scrape} {msg_save}")
                st.session_state.table_key_precos = st.session_state.get('table_key_precos', 0) + 1
                time.sleep(1.0)
                st.rerun()
            else:
                st.error(f"❌ {msg_save}")

    if df.empty:
        st.info("ℹ️ Nenhum ativo cadastrado ainda. Clique em **Buscar preços** no canto superior direito para popular a tabela.")
        return

    # Aplicação do filtro por código (mantendo ordenação alfabética)
    filtered_df = df.copy()
    if search_query:
        filtered_df = filtered_df[
            filtered_df['codigo'].str.upper().str.contains(search_query, na=False)
        ].reset_index(drop=True)

    # Formatação para exibição com exatamente as 4 colunas solicitadas
    display_df = filtered_df.copy()
    if 'updated_at' in display_df.columns:
        display_df['updated_at_dt'] = pd.to_datetime(display_df['updated_at'])
        display_df['Data Atualização'] = display_df['updated_at_dt'].apply(
            lambda d: (
                d.tz_localize('UTC').tz_convert('America/Sao_Paulo')
                if d.tzinfo is None
                else d.tz_convert('America/Sao_Paulo')
            ).strftime('%d/%m/%Y %H:%M') if pd.notna(d) else "-"
        )
    else:
        display_df['Data Atualização'] = "-"

    def _fmt_price_by_market(row, col_name):
        val = row.get(col_name, 0.0)
        mercado = str(row.get('mercado', 'Brasil')).strip().upper()
        prefix = "US$" if mercado in ('EUA', 'USA', 'US', 'ESTADOS UNIDOS') else "R$"
        if pd.isna(val):
            return f"{prefix} 0,00"
        return f"{prefix} {float(val):,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')

    display_df['Código'] = display_df['codigo']
    display_df['Preço Teto'] = display_df.apply(lambda r: _fmt_price_by_market(r, 'preco_teto'), axis=1)
    display_df['Preço Justo'] = display_df.apply(lambda r: _fmt_price_by_market(r, 'preco_justo'), axis=1)

    cols_to_show = ['Código', 'Preço Teto', 'Preço Justo', 'Data Atualização']
    final_table = display_df[cols_to_show].reset_index(drop=True)

    st.caption(
        f"Exibindo **{len(final_table)}** de **{total_ativos}** ativos (ordem alfabética). "
        "💡 *Clique em uma linha para editar Preço Teto e Preço Justo.*"
    )

    table_key_str = f"ativos_precos_table_{st.session_state.get('table_key_precos', 0)}"
    st.dataframe(
        final_table,
        hide_index=True,
        use_container_width=True,
        on_select="rerun",
        selection_mode="single-row",
        key=table_key_str
    )

    # Edição inline via diálogo ao clicar em uma linha
    table_state = st.session_state.get(table_key_str)
    if table_state and table_state.selection.rows and not st.session_state.get('trigger_confirm_update_precos', False):
        row_idx = table_state.selection.rows[0]
        if row_idx < len(filtered_df):
            item_row = filtered_df.iloc[row_idx]

            @st.dialog("Editar Ativo e Preços", dismissible=False)
            def dialog_edit_ativo_preco(item):
                mercado_item = str(item.get('mercado', 'Brasil')).strip()
                moeda_lbl = "US$" if mercado_item.upper() in ('EUA', 'USA', 'US', 'ESTADOS UNIDOS') else "R$"
                st.markdown(f"### ✏️ Ativo: `{escape_html(item['codigo'])}` ({escape_html(mercado_item)})")

                edit_teto = st.number_input(
                    f"Preço Teto ({moeda_lbl})",
                    value=float(item['preco_teto']) if pd.notna(item['preco_teto']) else 0.0,
                    min_value=0.0,
                    step=0.01,
                    format="%.2f"
                )
                edit_justo = st.number_input(
                    f"Preço Justo ({moeda_lbl})",
                    value=float(item['preco_justo']) if pd.notna(item['preco_justo']) else 0.0,
                    min_value=0.0,
                    step=0.01,
                    format="%.2f"
                )

                st.markdown("<div style='margin-top: 15px;'></div>", unsafe_allow_html=True)
                col_save, col_cancel = st.columns(2)
                with col_save:
                    if st.button("SALVAR", type="primary", use_container_width=True):
                        db.update_ativo_preco(int(item['id']), edit_teto, edit_justo)
                        st.session_state.table_key_precos = st.session_state.get('table_key_precos', 0) + 1
                        st.success("Registro atualizado com sucesso!")
                        time.sleep(0.8)
                        st.rerun()
                with col_cancel:
                    if st.button("CANCELAR", use_container_width=True):
                        st.session_state.table_key_precos = st.session_state.get('table_key_precos', 0) + 1
                        st.rerun()

            dialog_edit_ativo_preco(item_row)

    # Funcionalidade: Atualizar Preços de Ativos dos Usuários (Botão Vermelho com Confirmação)
    st.markdown("<hr style='border-color: #27272a; margin: 30px 0 20px 0;'>", unsafe_allow_html=True)
    st.markdown("### ⚡ Atualizar Preços de Ativos dos Usuários")
    st.markdown("""
    Clique no botão abaixo para aplicar os valores de **Preço Teto** e **Preço Justo** aos ativos de 
    **todos os usuários registrados no sistema**. 
    Para ativos com **Mercado = EUA**, a moeda de referência será definida como **USD** ($), e para **Mercado = Brasil**, como **BRL** (R$).
    """)

    st.markdown("""
    <style>
    div.st-key-btn_atualizar_precos_ativos button {
        background-color: #dc2626 !important;
        background: #dc2626 !important;
        color: #ffffff !important;
        border: 1px solid #b91c1c !important;
        font-weight: 700 !important;
        font-size: 1.05rem !important;
        padding: 0.65rem 1.25rem !important;
        border-radius: 8px !important;
        transition: all 0.2s ease-in-out !important;
    }
    div.st-key-btn_atualizar_precos_ativos button:hover {
        background-color: #b91c1c !important;
        background: #b91c1c !important;
        border-color: #991b1b !important;
        box-shadow: 0 0 14px rgba(220, 38, 38, 0.5) !important;
        transform: translateY(-1px) !important;
    }
    </style>
    """, unsafe_allow_html=True)

    if st.button("Atualizar Preços de Ativos", key="btn_atualizar_precos_ativos", use_container_width=True):
        st.session_state.trigger_confirm_update_precos = True

    @st.dialog("⚠️ Confirmação: Atualizar Preços de Ativos", dismissible=False)
    def dialog_confirm_update_precos():
        st.warning("⚠️ **Atenção: Ação Global no Sistema**")
        st.markdown(f"""
        Você está prestes a atualizar as carteiras de **todos os usuários** cadastrados no sistema com base na tabela atual de **Ativos e Preços** ({len(df)} ativos cadastrados).
        
        - O **Preço Teto** e o **Preço Justo** serão atualizados para cada ativo correspondente em todas as carteiras.
        - Para ativos com **Mercado = EUA**, a moeda de referência será definida como **USD** ($).
        - Para ativos com **Mercado = Brasil**, a moeda de referência será definida como **BRL** (R$).
        
        Deseja confirmar e prosseguir com a atualização?
        """)
        
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            if st.button("Sim, Atualizar Preços", type="primary", use_container_width=True):
                with st.spinner("Atualizando registros de todos os usuários no banco de dados..."):
                    success, msg, total_upd, users_upd = db.update_user_assets_from_ativos_precos()
                st.session_state.trigger_confirm_update_precos = False
                if success:
                    st.success(f"✅ {msg}")
                    time.sleep(2)
                    st.rerun()
                else:
                    st.error(f"❌ {msg}")
        with col_c2:
            if st.button("Não, Cancelar", use_container_width=True):
                st.session_state.trigger_confirm_update_precos = False
                st.rerun()

    if st.session_state.get('trigger_confirm_update_precos', False):
        dialog_confirm_update_precos()
