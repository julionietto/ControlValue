# pyrefly: ignore[missing-import]
from typing import Any, Callable, Optional
import streamlit as st  # type: ignore

_COMPONENT_NAME = "cv_clickable_html_table"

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

_cached_registry_id: Optional[int] = None
_cached_renderer: Optional[Callable[..., Any]] = None


def _get_clickable_table_renderer() -> Optional[Callable[..., Any]]:
    """
    Registra o componente v2 de forma lazy no Runtime ativo do Streamlit, evitando
    que um import antecipado (ou reinício do Runtime no Streamlit Cloud) deixe o
    componente fora do `bidi_component_registry` atual.
    """
    global _cached_registry_id, _cached_renderer

    if not hasattr(st, "components") or not hasattr(st.components, "v2"):
        return None

    try:
        from streamlit.runtime import Runtime

        if not Runtime.exists():
            return None

        registry = Runtime.instance().bidi_component_registry
        reg_id = id(registry)

        # Verifica se já temos renderer válido vinculado ao registry atual
        existing_def = registry.get(_COMPONENT_NAME)
        if (
            _cached_renderer is not None
            and _cached_registry_id == reg_id
            and existing_def is not None
            and isinstance(getattr(existing_def, "js_content", None), str)
        ):
            return _cached_renderer

        renderer = st.components.v2.component(
            _COMPONENT_NAME,
            css=_CLICKABLE_TABLE_CSS,
            js=_CLICKABLE_TABLE_JS,
            isolate_styles=True,
        )

        # Confirma que o registro efetivamente criou uma definição com js_content string
        registered_def = registry.get(_COMPONENT_NAME)
        if registered_def is None or not isinstance(getattr(registered_def, "js_content", None), str):
            return None

        _cached_registry_id = reg_id
        _cached_renderer = renderer
        return renderer
    except Exception:
        return None


def render_clickable_table(html: str, key: str) -> Optional[str]:
    """
    Renderiza uma tabela HTML estilizada com suporte nativo a clique em linhas
    (qualquer `<tr data-row-id="...">`) via Streamlit Components v2, sem recarregar
    a página e sem perder o `st.session_state`.
    Em caso de indisponibilidade do runtime v2, faz fallback seguro para `st.markdown`.
    Retorna o `data-row-id` clicado (string) ou `None`.
    """
    renderer = _get_clickable_table_renderer()
    if renderer is None:
        st.markdown(html, unsafe_allow_html=True)
        return None

    try:
        result = renderer(
            data=html,
            key=key,
            on_clicked_change=lambda: None,
        )
    except Exception:
        st.markdown(html, unsafe_allow_html=True)
        return None

    if result is None:
        return None
    clicked_val = getattr(result, "clicked", None)
    if clicked_val is None and isinstance(result, dict):
        clicked_val = result.get("clicked")
    return str(clicked_val) if clicked_val not in (None, "") else None
