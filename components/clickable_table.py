# pyrefly: ignore[missing-import]
from typing import Optional
import streamlit as st  # type: ignore

_CLICKABLE_TABLE_CSS = """
.cv-tbl-wrap {
    font-family: "Source Sans Pro", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    width: 100%;
    color: #E6EDF3;
}
.cv-tbl-wrap tr[data-row-id] {
    cursor: pointer;
    transition: background-color 0.15s ease;
}
.cv-tbl-wrap tr[data-row-id]:hover {
    background-color: rgba(61, 157, 243, 0.12) !important;
}
.cv-edit-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 24px;
    height: 24px;
    border-radius: 6px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    background: rgba(255, 255, 255, 0.04);
    color: #9E9E9E;
    cursor: pointer;
    font-size: 0.74rem;
    line-height: 1;
    transition: all 0.15s ease;
}
.cv-tbl-wrap tr[data-row-id]:hover .cv-edit-btn,
.cv-edit-btn:hover {
    background: rgba(61, 157, 243, 0.22);
    border-color: rgba(61, 157, 243, 0.60);
    color: #FFFFFF;
}
"""

_CLICKABLE_TABLE_JS = """
export default function(component) {
    const { data, setTriggerValue, parentElement } = component;
    let container = parentElement.querySelector('.cv-tbl-wrap');
    if (!container) {
        container = document.createElement('div');
        container.className = 'cv-tbl-wrap';
        parentElement.appendChild(container);
    }
    container.innerHTML = data || '';

    const rows = container.querySelectorAll('tr[data-row-id]');
    rows.forEach((row) => {
        row.onclick = (e) => {
            e.preventDefault();
            const rowId = row.getAttribute('data-row-id');
            if (rowId !== null && rowId !== '') {
                setTriggerValue('clicked', rowId);
            }
        };
    });
}
"""

_clickable_table_renderer = st.components.v2.component(
    "cv_clickable_html_table",
    css=_CLICKABLE_TABLE_CSS,
    js=_CLICKABLE_TABLE_JS,
    isolate_styles=True,
)


def render_clickable_table(html: str, key: str) -> Optional[str]:
    """
    Renderiza uma tabela HTML estilizada com suporte nativo a clique em linhas
    (qualquer `<tr data-row-id="...">`) via Streamlit Components v2, sem recarregar
    a página e sem perder o `st.session_state`.
    Retorna o `data-row-id` clicado (string) ou `None`.
    """
    result = _clickable_table_renderer(
        data=html,
        key=key,
        on_clicked_change=lambda: None,
    )
    if result is None:
        return None
    clicked_val = getattr(result, "clicked", None)
    if clicked_val is None and isinstance(result, dict):
        clicked_val = result.get("clicked")
    return str(clicked_val) if clicked_val not in (None, "") else None
