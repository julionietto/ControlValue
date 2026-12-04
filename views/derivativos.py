# pyrefly: ignore[missing-import]
import math
import streamlit as st  # type: ignore
import pandas as pd
import db
import services as svc
from utils.formatters import format_ticker_for_display, format_brl, escape_html
from components.ui import render_top_header
from components.clickable_table import render_clickable_table
from views.derivativos_futuros import render_derivativos_futuros_tab


def _fmt_row_id(val) -> str:
    if pd.isna(val) or val is None or val == "":
        return ""
    try:
        return str(int(float(val)))
    except (ValueError, TypeError):
        return str(val).strip()


def build_derivativos_operacoes_table_html(
    display_df: pd.DataFrame,
    hide_values: bool = False,
    max_visible_rows: int = 10,
) -> str:
    """
    Constrói a tabela HTML estilizada e clicável de Derivativos ('Minhas Operações'),
    seguindo o padrão visual de 'Meus Ativos' (ícone ✏️ por linha, sem scroll lateral,
    scroll vertical de até 10 registros com cabeçalho e linha de Total fixos).
    """
    rows_html = []
    total_vl_operacao = 0.0
    total_cobertura_put = 0.0
    has_cobertura_put = False

    for _, row in display_df.iterrows():
        op_id = escape_html(_fmt_row_id(row.get('id', '')))
        ativo_str = escape_html(str(row.get('Ativo', '') or ''))
        cot_val = float(row.get('Cotação Atual', 0.0) or 0.0) if pd.notna(row.get('Cotação Atual')) else 0.0
        strike_val = float(row.get('Strike', 0.0) or 0.0) if pd.notna(row.get('Strike')) else 0.0
        diff_val = float(row.get('Diferença', 0.0) or 0.0) if pd.notna(row.get('Diferença')) else 0.0
        tp_opcao = str(row.get('Tp Opção', '') or '').strip().upper()
        dt_oper = escape_html(str(row.get('Dt Operação', '') or ''))
        dt_venc = escape_html(str(row.get('Dt Vencimento', '') or ''))
        derivativo_str = escape_html(str(row.get('Derivativo', '') or ''))
        saldo_qtd = float(row.get('Saldo Qtd', 0.0) or 0.0) if pd.notna(row.get('Saldo Qtd')) else 0.0
        vl_opcao = float(row.get('Vl Opção', 0.0) or 0.0) if pd.notna(row.get('Vl Opção')) else 0.0
        vl_oper = float(row.get('Vl Operação', 0.0) or 0.0) if pd.notna(row.get('Vl Operação')) else 0.0
        oper_str = str(row.get('Oper', '') or '').strip()
        taxa_raw = row.get('Taxa', None)
        cob_raw = row.get('Cobertura PUT', None)
        status_str = str(row.get('Status', '') or '').strip()

        total_vl_operacao += vl_oper
        if pd.notna(cob_raw) and cob_raw is not None and cob_raw != "":
            cob_val = float(cob_raw)
            total_cobertura_put += cob_val
            has_cobertura_put = True
        else:
            cob_val = None

        # Regra de destaque de proximidade / ITM preservada
        alert_color = ""
        if tp_opcao == "PUT":
            if diff_val < 0.01:
                alert_color = "#FFA726"
            elif 0 < diff_val < 0.51:
                alert_color = "#FACC15"
        elif tp_opcao == "CALL":
            if diff_val > 0:
                alert_color = "#FFA726"
            elif -0.51 < diff_val < 0:
                alert_color = "#FACC15"

        ativo_color = alert_color or "#FFFFFF"
        cot_color = alert_color or "#E6EDF3"
        strike_color = alert_color or "#C9D1D9"
        diff_color = alert_color or "#C9D1D9"
        alert_weight = "700" if alert_color else "500"

        if hide_values:
            cot_fmt = strike_fmt = diff_fmt = vl_op_fmt = vl_oper_fmt = "R$ ••••••"
            qtd_fmt = taxa_fmt = "••••••"
            cob_fmt = "R$ ••••••" if cob_val is not None else "—"
            vl_oper_color = "#9E9E9E"
        else:
            cot_fmt = format_brl(cot_val)
            strike_fmt = format_brl(strike_val)
            diff_fmt = format_brl(diff_val)
            qtd_fmt = f"{int(round(saldo_qtd)):,}".replace(",", ".")
            vl_op_fmt = format_brl(vl_opcao)
            vl_oper_fmt = format_brl(vl_oper)
            vl_oper_color = "#00CC96" if vl_oper >= 0 else "#EF553B"

            if pd.notna(taxa_raw) and taxa_raw is not None and taxa_raw != "" and math.isfinite(float(taxa_raw)):
                taxa_fmt = f"{float(taxa_raw) * 100:,.2f}%".replace(",", "X").replace(".", ",").replace("X", ".")
            else:
                taxa_fmt = "—"

            cob_fmt = format_brl(cob_val) if cob_val is not None else "—"

        # Badge de Tipo de Opção
        if tp_opcao == "CALL":
            tp_bg, tp_color = "rgba(0, 204, 150, 0.16)", "#00CC96"
        elif tp_opcao == "PUT":
            tp_bg, tp_color = "rgba(239, 85, 59, 0.16)", "#EF553B"
        else:
            tp_bg, tp_color = "rgba(255, 255, 255, 0.08)", "#C9D1D9"

        # Cor sutil para Operação (Venda / Compra)
        oper_color = "#3d9df3" if oper_str.lower() == "compra" else "#E6EDF3"

        # Badge de Status
        status_low = status_str.lower()
        if status_low == "aberta":
            st_bg, st_color = "rgba(61, 157, 243, 0.16)", "#3d9df3"
        elif status_low == "exercida":
            st_bg, st_color = "rgba(255, 167, 38, 0.16)", "#FFA726"
        else:
            st_bg, st_color = "rgba(255, 255, 255, 0.08)", "#9E9E9E"

        cob_color = "#C9D1D9" if cob_val is not None else "#6E7681"

        rows_html.append(
            f'<tr data-row-id="{op_id}" title="Clique para editar {derivativo_str or ativo_str}" style="border-bottom: 1px solid rgba(255,255,255,0.06);">'
            f'<td style="padding: 7px 3px; text-align: center; width: 30px;"><span class="cv-edit-btn">✏️</span></td>'
            f'<td style="padding: 8px 4px; text-align: center; font-weight: 700; color: {ativo_color}; font-family: monospace; font-size: 0.76rem; white-space: nowrap;">{ativo_str}</td>'
            f'<td style="padding: 8px 4px; text-align: right; font-weight: {alert_weight}; color: {cot_color}; font-size: 0.74rem; white-space: nowrap;">{cot_fmt}</td>'
            f'<td style="padding: 8px 4px; text-align: right; font-weight: {alert_weight}; color: {strike_color}; font-size: 0.74rem; white-space: nowrap;">{strike_fmt}</td>'
            f'<td style="padding: 8px 4px; text-align: right; font-weight: {alert_weight}; color: {diff_color}; font-size: 0.74rem; white-space: nowrap;">{diff_fmt}</td>'
            f'<td style="padding: 8px 3px; text-align: center; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 2px 7px; border-radius: 999px; background: {tp_bg}; color: {tp_color}; font-weight: 700; font-size: 0.68rem; letter-spacing: 0.03em;">{escape_html(tp_opcao)}</span>'
            f'</td>'
            f'<td style="padding: 8px 4px; text-align: center; color: #C9D1D9; font-size: 0.73rem; white-space: nowrap;">{dt_oper}</td>'
            f'<td style="padding: 8px 4px; text-align: center; color: #E6EDF3; font-size: 0.73rem; white-space: nowrap;">{dt_venc}</td>'
            f'<td style="padding: 8px 4px; text-align: center; font-weight: 600; color: #FFFFFF; font-family: monospace; font-size: 0.74rem; white-space: nowrap;">{derivativo_str}</td>'
            f'<td style="padding: 8px 4px; text-align: right; color: #C9D1D9; font-size: 0.74rem; white-space: nowrap;">{qtd_fmt}</td>'
            f'<td style="padding: 8px 4px; text-align: right; color: #E6EDF3; font-size: 0.74rem; white-space: nowrap;">{vl_op_fmt}</td>'
            f'<td style="padding: 8px 4px; text-align: right; font-weight: 700; color: {vl_oper_color}; font-size: 0.75rem; white-space: nowrap;">{vl_oper_fmt}</td>'
            f'<td style="padding: 8px 4px; text-align: center; font-weight: 600; color: {oper_color}; font-size: 0.73rem; white-space: nowrap;">{escape_html(oper_str)}</td>'
            f'<td style="padding: 8px 4px; text-align: right; color: #3d9df3; font-weight: 600; font-size: 0.74rem; white-space: nowrap;">{taxa_fmt}</td>'
            f'<td style="padding: 8px 4px; text-align: right; color: {cob_color}; font-size: 0.73rem; white-space: nowrap;">{cob_fmt}</td>'
            f'<td style="padding: 8px 4px; text-align: center; white-space: nowrap;">'
            f'<span style="display: inline-block; padding: 2px 7px; border-radius: 999px; background: {st_bg}; color: {st_color}; font-weight: 600; font-size: 0.68rem;">{escape_html(status_str)}</span>'
            f'</td>'
            f'</tr>'
        )

    tot_oper_fmt = "R$ ••••••" if hide_values else format_brl(total_vl_operacao)
    tot_oper_color = "#9E9E9E" if hide_values else ("#00CC96" if total_vl_operacao >= 0 else "#EF553B")
    if has_cobertura_put:
        tot_cob_fmt = "R$ ••••••" if hide_values else format_brl(total_cobertura_put)
    else:
        tot_cob_fmt = "—"

    qtd_ops = len(display_df)
    ops_lbl = "1 operação" if qtd_ops == 1 else f"{qtd_ops} operações"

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

    th_base = f"padding: 9px 4px; font-size: 0.62rem; font-weight: 700; letter-spacing: 0.03em; text-transform: uppercase; color: #9E9E9E; white-space: nowrap; {th_sticky}"

    return (
        f'<div style="border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; {wrap_overflow} background: rgba(255,255,255,0.02); box-shadow: 0 4px 16px rgba(0,0,0,0.22); margin-bottom: 10px;">'
        '<table style="width: 100%; border-collapse: collapse; margin: 0;">'
        '<thead>'
        '<tr style="border-bottom: 1px solid rgba(255,255,255,0.10);">'
        f'<th style="padding: 9px 3px; text-align: center; font-size: 0.70rem; color: #9E9E9E; width: 30px; {th_sticky}">✏️</th>'
        f'<th style="text-align: center; {th_base}">Ativo</th>'
        f'<th style="text-align: right; {th_base}">Cotação</th>'
        f'<th style="text-align: right; {th_base}">Strike</th>'
        f'<th style="text-align: right; {th_base}">Diferença</th>'
        f'<th style="text-align: center; {th_base}">Tp Opção</th>'
        f'<th style="text-align: center; {th_base}">Dt Oper.</th>'
        f'<th style="text-align: center; {th_base}">Vencimento</th>'
        f'<th style="text-align: center; {th_base}">Derivativo</th>'
        f'<th style="text-align: right; {th_base}">Saldo Qtd</th>'
        f'<th style="text-align: right; {th_base}">Vl Opção</th>'
        f'<th style="text-align: right; {th_base}">Vl Operação</th>'
        f'<th style="text-align: center; {th_base}">Oper</th>'
        f'<th style="text-align: right; {th_base}">Taxa</th>'
        f'<th style="text-align: right; {th_base}">Cobertura PUT</th>'
        f'<th style="text-align: center; {th_base}">Status</th>'
        '</tr>'
        '</thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        '<tfoot>'
        '<tr style="border-top: 1px solid rgba(61, 157, 243, 0.25);">'
        f'<td colspan="2" style="padding: 10px 6px; text-align: center; font-weight: 700; color: #FFFFFF; font-size: 0.74rem; text-transform: uppercase; white-space: nowrap; {tf_sticky}">Total</td>'
        f'<td colspan="9" style="padding: 10px 6px; text-align: left; font-size: 0.72rem; color: #9E9E9E; white-space: nowrap; {tf_sticky}">{ops_lbl}</td>'
        f'<td style="padding: 10px 4px; text-align: right; font-weight: 700; color: {tot_oper_color}; font-size: 0.78rem; white-space: nowrap; {tf_sticky}">{tot_oper_fmt}</td>'
        f'<td colspan="2" style="padding: 10px 4px; {tf_sticky}"></td>'
        f'<td style="padding: 10px 4px; text-align: right; font-weight: 700; color: #C9D1D9; font-size: 0.74rem; white-space: nowrap; {tf_sticky}">{tot_cob_fmt}</td>'
        f'<td style="padding: 10px 4px; {tf_sticky}"></td>'
        '</tr>'
        '</tfoot>'
        '</table>'
        '</div>'
    )

def render_derivativos_view():
    render_top_header("Derivativos", "Controle de operações, travas e lançamentos cobertos.")
    
    @st.dialog("Editar Opção", width="large", dismissible=False)
    def dialog_edit_opcao(op_data):
        st.markdown("<h4 style='text-align: center; text-decoration: underline; text-underline-offset: 4px; margin-top: -20px;'>📊 Dados do Ativo</h4>", unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        with c1: ativo = st.text_input("Ativo", value=format_ticker_for_display(op_data['ativo']), disabled=True)
        with c2: cotacao_atual = st.number_input("Cotação Atual", value=float(op_data.get('Cotação Atual') or 0.0), disabled=True, format="%.2f")
        with c3: strike = st.number_input("Strike", min_value=0.01, step=0.01, value=float(op_data.get('strike') or 0.01), format="%.2f")
        
        st.markdown("<h4 style='text-align: center; text-decoration: underline; text-underline-offset: 4px;'>📅 Prazos e Detalhes</h4>", unsafe_allow_html=True)
        c4, c5, c6, c7, c8 = st.columns(5)
        with c4:
            try: dt_op_obj = pd.to_datetime(op_data['dt_operacao']).date()
            except: dt_op_obj = pd.Timestamp.now().date()
            dt_operacao = st.date_input("Dt Operação", value=dt_op_obj, format="DD/MM/YYYY")
        with c5:
            try: dt_venc_obj = pd.to_datetime(op_data['dt_vencimento']).date()
            except: dt_venc_obj = pd.Timestamp.now().date()
            dt_vencimento = st.date_input("Dt Vencimento", value=dt_venc_obj, format="DD/MM/YYYY")
        with c6:
            tp_opcao = st.selectbox("Tp Opção", ["CALL", "PUT"], index=0 if op_data['tp_opcao']=="CALL" else 1)
        with c7:
            derivativo = st.text_input("Derivativo", value=op_data['derivativo'])
        with c8:
            status_opts = ["Aberta", "Encerrada", "Exercida"]
            status = st.selectbox("Status", status_opts, index=status_opts.index(op_data['status']) if op_data['status'] in status_opts else 0)
            
        c_h1, c_h2, c_h3 = st.columns([1, 3, 3])
        with c_h2:
            st.markdown("<div style='text-align: center; border-bottom: 2px solid #888; margin-top: 15px; margin-bottom: 10px; font-weight: bold;'>Início da Operação</div>", unsafe_allow_html=True)
        with c_h3:
            st.markdown("<div style='text-align: center; border-bottom: 2px solid #888; margin-top: 15px; margin-bottom: 10px; font-weight: bold;'>Fim da Operação</div>", unsafe_allow_html=True)
            
        c_o1, c_o2, c_o3, c_o4, c_o5, c_o6, c_o7 = st.columns(7)
        with c_o1:
            tipo_operacao = st.selectbox("Tipo", ["VENDA", "COMPRA"], index=0 if op_data.get('tipo_operacao') != 'COMPRA' else 1)
        with c_o2:
            qtd_inicial = st.number_input("Qtd Inicial", value=int(op_data.get('qtd_inicial') or op_data.get('quantidade') or 0), step=100)
        with c_o3:
            vl_op_ini = st.number_input("Vl Opção Inicial", value=float(op_data.get('vl_opcao_inicial') or op_data.get('vl_opcao') or 0), step=0.01, format="%.2f")
        with c_o4:
            vl_premio_ini_calc = round(qtd_inicial * vl_op_ini, 2)
            vl_premio_ini = st.number_input("Vl Prêmio Inicial", value=float(vl_premio_ini_calc), step=0.01, format="%.2f")
        with c_o5:
            qtd_final = st.number_input("Qtd Final", value=int(op_data.get('qtd_final') or 0), step=100)
        with c_o6:
            vl_op_fin = st.number_input("Vl Opção Final", value=float(op_data.get('vl_opcao_final') or 0), step=0.01, format="%.2f")
        with c_o7:
            saved_qtd_fin = int(op_data.get('qtd_final') or 0)
            saved_vl_op_fin = round(float(op_data.get('vl_opcao_final') or 0), 2)
            if qtd_final == saved_qtd_fin and round(vl_op_fin, 2) == saved_vl_op_fin and op_data.get('vl_premio_final') is not None:
                vl_premio_fin_calc = float(op_data.get('vl_premio_final') or 0)
            else:
                vl_premio_fin_calc = round(qtd_final * vl_op_fin, 2)
            vl_premio_fin = st.number_input("Vl Prêmio Final", value=float(vl_premio_fin_calc), step=0.01, format="%.2f")
            
        # Cálculo de Saldo e Resultado
        saldo_qtd = qtd_inicial - qtd_final
        if tipo_operacao == "VENDA":
            res_val = vl_premio_ini - vl_premio_fin
        else:
            res_val = vl_premio_fin - vl_premio_ini
            
        st.markdown(f"""
        <div style='background-color: rgba(0, 204, 150, 0.1); padding: 15px; border-radius: 10px; border: 1px solid #00CC96; text-align: center;'>
            <span style='font-size: 1.05rem; font-weight: bold;'>Resultado da Operação:</span>
            <span style='font-size: 1rem; margin-left: 10px;'>Quantidade em Aberto: <b>{int(saldo_qtd)}</b></span>
            <span style='font-size: 1rem; margin: 0 15px;'>|</span>
            <span style='font-size: 1rem;'>Valor em Aberto: <b style='color: {"#00CC96" if res_val >= 0 else "#EF553B"};'>{format_brl(res_val)}</b></span>
        </div>
        """, unsafe_allow_html=True)
        st.markdown("<br>", unsafe_allow_html=True)
        
        col_c1, col_c2, col_c3 = st.columns(3)
        with col_c1:
            if st.button("Salvar Alterações", type="primary", use_container_width=True):
                dt_op_str = dt_operacao.strftime("%Y-%m-%d")
                dt_venc_str = dt_vencimento.strftime("%Y-%m-%d")
                db.update_opcao(
                    op_data['id'], st.session_state.user_id, op_data['ativo'], strike, tp_opcao, dt_op_str, dt_venc_str, derivativo, 
                    saldo_qtd, vl_op_ini, vl_premio_ini, status,
                    tipo_operacao, qtd_inicial, vl_op_ini, vl_premio_ini,
                    qtd_final, vl_op_fin, vl_premio_fin, res_val
                )
                st.session_state.refresh_id += 1
                st.success("Operação atualizada!")
                st.rerun()
        with col_c2:
            if st.button("Excluir", type="secondary", use_container_width=True):
                st.session_state.show_confirm_delete_opcao = True
                st.session_state.opcao_to_delete = op_data['id']
                st.session_state.refresh_id += 1
                st.rerun()
        with col_c3:
            if st.button("Cancelar", use_container_width=True):
                st.session_state.refresh_id += 1
                st.rerun()

    @st.dialog("Confirmar Exclusão de Opção", dismissible=False)
    def confirm_delete_opcao_dialog(opcao_id):
        st.warning("Tem certeza que deseja excluir esta opção?")
        col_yes, col_no = st.columns(2)
        with col_yes:
            if st.button("Confirmar Exclusão", type="primary", use_container_width=True):
                db.delete_opcao(opcao_id, st.session_state.user_id)
                st.session_state.show_confirm_delete_opcao = False
                st.session_state.refresh_id += 1
                st.success("Opção excluída!")
                st.rerun()
        with col_no:
            if st.button("Cancelar", use_container_width=True):
                st.session_state.show_confirm_delete_opcao = False
                st.rerun()

    @st.dialog("Adicionar Opção", width="large", dismissible=False)
    def dialog_add_opcao():
        st.markdown("""
        <h3 style='text-align: center; margin-top: -20px; margin-bottom: 5px;'>🆕 Adicionar Nova Operação de Derivativo</h3>
        <h4 style='text-align: center; text-decoration: underline; text-underline-offset: 4px; margin-top: 0;'>📊 Dados do Ativo</h4>
        """, unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        with c1:
            ativo_input = st.text_input("Ativo (ex: PETR4)", key="add_opcao_ativo")
            ativo_val = ativo_input.strip().upper()
            if ativo_val and not ativo_val.endswith(".SA") and "." not in ativo_val:
                ativo_val += ".SA"
        with c2:
            cotacao_val = 0.0
            if len(ativo_val) >= 4:
                prices = svc.fetch_current_prices([ativo_val], st.session_state.refresh_id)
                cotacao_val = prices.get(ativo_val, 0.0)
            st.number_input("Cotação Atual", value=float(cotacao_val), disabled=True, format="%.2f")
        with c3:
            strike = st.number_input("Strike", min_value=0.01, step=0.01, format="%.2f")
            
        st.markdown("<h4 style='text-align: center; text-decoration: underline; text-underline-offset: 4px;'>📅 Prazos e Detalhes</h4>", unsafe_allow_html=True)
        c4, c5, c6, c7 = st.columns(4)
        with c4:
            dt_operacao = st.date_input("Dt Operação", value=pd.Timestamp.now().date(), format="DD/MM/YYYY")
        with c5:
            dt_vencimento = st.date_input("Dt Vencimento", value=pd.Timestamp.now().date(), format="DD/MM/YYYY")
        with c6:
            tp_opcao = st.selectbox("Tp Opção", ["CALL", "PUT"])
        with c7:
            derivativo = st.text_input("Derivativo")
            
        c_h1, c_h2 = st.columns([1, 3])
        with c_h2:
            st.markdown("<div style='text-align: center; border-bottom: 2px solid #888; margin-top: 15px; margin-bottom: 10px; font-weight: bold;'>Início da Operação</div>", unsafe_allow_html=True)
            
        c_i1, c_i2, c_i3, c_i4 = st.columns(4)
        with c_i1:
            tipo_op = st.selectbox("Tipo", ["VENDA", "COMPRA"])
        with c_i2:
            qtd_ini = st.number_input("Qtd Inicial", value=100, step=100)
        with c_i3:
            vl_op_ini = st.number_input("Vl Opção Inicial", min_value=0.00, step=0.01, format="%.2f")
        with c_i4:
            vl_prem_ini_calc = vl_op_ini * qtd_ini
            vl_prem_ini = st.number_input("Vl Prêmio Inicial", value=float(vl_prem_ini_calc), step=0.01, format="%.2f")

        status = "Aberta"
        
        st.markdown("<br>", unsafe_allow_html=True)
        
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            if st.button("Salvar Operação", type="primary", use_container_width=True):
                if ativo_val:
                    dt_op_str = dt_operacao.strftime("%Y-%m-%d")
                    dt_venc_str = dt_vencimento.strftime("%Y-%m-%d")
                    db.insert_opcao(
                        ativo_val, strike, tp_opcao, dt_op_str, dt_venc_str, derivativo, 
                        qtd_ini, vl_op_ini, vl_prem_ini, status, st.session_state.user_id,
                        tipo_op, qtd_ini, vl_op_ini, vl_prem_ini, 0, 0, 0, vl_prem_ini if tipo_op == "VENDA" else -vl_prem_ini
                    )
                    st.session_state.refresh_id += 1
                    st.success("Operação adicionada!")
                    st.rerun()
                else:
                    st.error("Informe o código do Ativo.")
        with col_c2:
            if st.button("Cancelar", use_container_width=True):
                st.rerun()

    if st.session_state.get('show_confirm_delete_opcao', False):
        opcao_id_del = st.session_state.get('opcao_to_delete')
        confirm_delete_opcao_dialog(opcao_id_del)

    def _render_operacoes_tab():
        opcoes_df = db.get_opcoes(st.session_state.user_id)
        
        if opcoes_df.empty:
            st.info("Nenhum derivativo registrado para essa conta.")
            if st.button("Adicionar Opção", type="primary"):
                dialog_add_opcao()
            return

        display_df = opcoes_df.copy()
        
        tickers = display_df['ativo'].unique().tolist()
        prices_dict = svc.fetch_current_prices(tickers, st.session_state.refresh_id)
        
        # Garantia contra cotação zerada: tentar repescagem para ativos com cotação zerada
        zero_tickers = [t for t in tickers if prices_dict.get(t, 0.0) <= 0.0]
        if zero_tickers:
            fresh_prices = svc.fetch_current_prices(zero_tickers, st.session_state.refresh_id + 999)
            for zt, zp in fresh_prices.items():
                if zp > 0.0:
                    prices_dict[zt] = zp

        display_df['Cotação Atual'] = display_df['ativo'].map(prices_dict).fillna(0.0)
        
        display_df['Diferença'] = display_df['Cotação Atual'] - display_df['strike']
        display_df['Taxa'] = display_df['vl_opcao'] / display_df['strike']
        display_df['Cobertura PUT'] = display_df.apply(
            lambda row: row['quantidade'] * row['strike'] if row['tp_opcao'] == 'PUT' else None, axis=1
        )
        display_df['Oper'] = display_df['tipo_operacao'].apply(lambda x: 'Compra' if x == 'COMPRA' else 'Venda')
        
        # Lógica para tratar campos legados vs novos
        display_df['Vl Operação'] = display_df['resultado'].fillna(display_df['vl_premio'])
        display_df['Saldo Qtd'] = display_df['quantidade']
        
        display_df = display_df.sort_values(['dt_vencimento', 'ativo'])
        
        display_df['dt_operacao_fmt'] = pd.to_datetime(display_df['dt_operacao']).dt.strftime('%d/%m/%Y')
        display_df['dt_vencimento_fmt'] = pd.to_datetime(display_df['dt_vencimento']).dt.strftime('%d/%m/%Y')
        
        display_df['ativo_display'] = display_df['ativo'].apply(format_ticker_for_display)
        
        # Renomear colunas para o display seguindo a nova lógica
        display_df.rename(columns={
            'ativo_display': 'Ativo',
            'strike': 'Strike',
            'tp_opcao': 'Tp Opção',
            'dt_operacao_fmt': 'Dt Operação',
            'dt_vencimento_fmt': 'Dt Vencimento',
            'derivativo': 'Derivativo',
            'vl_opcao': 'Vl Opção',
            'status': 'Status'
        }, inplace=True)
        
        ordem_colunas = [
            'id', 'Ativo', 'Cotação Atual', 'Strike', 'Diferença', 'Tp Opção', 
            'Dt Operação', 'Dt Vencimento', 'Derivativo', 'Saldo Qtd', 
            'Vl Opção', 'Vl Operação', 'Oper', 'Taxa', 'Cobertura PUT', 'Status'
        ]
        display_df = display_df[ordem_colunas]
        
        # --- FILTROS ---
        st.markdown("### Filtros")
        fcol1, fcol2, fcol3, fcol4, fcol5 = st.columns(5)
        
        with fcol1:
            ativos_opts = ["Todos"] + sorted(display_df['Ativo'].unique().tolist())
            filt_ativo = st.selectbox("Ativo", ativos_opts)
        with fcol2:
            tp_opts = ["Todos"] + sorted(display_df['Tp Opção'].unique().tolist())
            filt_tp = st.selectbox("Tp Opção", tp_opts)
        with fcol3:
            anos_raw = sorted(pd.to_datetime(display_df['Dt Operação'], format='%d/%m/%Y').dt.year.unique().tolist(), reverse=True)
            anos_opts = ["Todos"] + [str(a) for a in anos_raw]
            filt_ano = st.selectbox("Ano (Dt Operação)", anos_opts)
        with fcol4:
            data_opts_raw = pd.to_datetime(display_df['Dt Vencimento'], format='%d/%m/%Y').dt.date.unique().tolist()
            data_opts_raw.sort()
            data_opts_str = [d.strftime('%d/%m/%Y') for d in data_opts_raw]
            data_opts = ["Todos"] + data_opts_str
            filt_dt = st.selectbox("Vencimento", data_opts)
        with fcol5:
            status_opts = ["Todos"] + sorted(display_df['Status'].unique().tolist())
            idx_status = status_opts.index("Aberta") if "Aberta" in status_opts else 0
            filt_status = st.selectbox("Status", status_opts, index=idx_status)
            
        if filt_ativo != "Todos":
            display_df = display_df[display_df['Ativo'] == filt_ativo]
        if filt_tp != "Todos":
            display_df = display_df[display_df['Tp Opção'] == filt_tp]
        if filt_ano != "Todos":
            display_df = display_df[pd.to_datetime(display_df['Dt Operação'], format='%d/%m/%Y').dt.year == int(filt_ano)]
        if filt_dt != "Todos":
            display_df = display_df[display_df['Dt Vencimento'] == filt_dt]
        if filt_status != "Todos":
            display_df = display_df[display_df['Status'] == filt_status]
        # ---------------
        
        is_hidden = st.session_state.get('hide_values', False)

        if display_df.empty:
            st.info("Nenhuma opção encontrada com os filtros selecionados.")
        else:
            st.caption("💡 Clique no ícone ✏️ ou em qualquer linha para editar ou excluir uma operação.")
            html_opcoes = build_derivativos_operacoes_table_html(
                display_df,
                hide_values=is_hidden,
                max_visible_rows=10,
            )
            clicked_op_id = render_clickable_table(
                html_opcoes,
                key=f"opcoes_clickable_{st.session_state.refresh_id}",
            )
            if clicked_op_id:
                matched = opcoes_df[opcoes_df['id'].apply(_fmt_row_id) == str(clicked_op_id)]
                if not matched.empty:
                    op_raw = matched.iloc[0].to_dict()
                    op_raw = {k: (v if pd.notna(v) else None) for k, v in op_raw.items()}
                    op_raw['Cotação Atual'] = prices_dict.get(op_raw['ativo'], 0.0)
                    dialog_edit_opcao(op_raw)

        st.markdown("---")
        if st.button("Adicionar Opção", type="primary"):
            dialog_add_opcao()

    # Funcionalidade 'Derivativos Futuros' restrita inicialmente ao investidor user_id = 1
    if int(st.session_state.get("user_id") or 0) == 1:
        tab_operacoes, tab_futuros = st.tabs(["📋 Minhas Operações", "🎯 Derivativos Futuros"])
        with tab_operacoes:
            _render_operacoes_tab()
        with tab_futuros:
            render_derivativos_futuros_tab()
    else:
        _render_operacoes_tab()

    st.stop()
