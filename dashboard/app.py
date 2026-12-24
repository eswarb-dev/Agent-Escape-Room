"""AI Agent Escape Room security research dashboard."""

import os

import streamlit as st

from dashboard.api_client import ApiClient, ApiError
from dashboard.theme import inject_theme, status_dot
from dashboard.visuals import benchmark_status_chart

st.set_page_config(
    page_title="Agent Escape Room", page_icon="▣", layout="wide", initial_sidebar_state="expanded"
)
inject_theme()


@st.cache_resource
def client() -> ApiClient:
    return ApiClient(os.getenv("AER_API_URL", "http://127.0.0.1:8000"))


def unavailable(message: str = "Unavailable") -> None:
    st.info(message)


def overview_page(api: ApiClient) -> None:
    st.title("Security workbench")
    st.caption("Synthetic agent evaluations, runtime readiness and evidence status")
    try:
        data = api.overview()
    except ApiError as exc:
        st.error(str(exc))
        return
    ready = data.readiness
    state = "ready" if ready.live_execution_ready else "disabled"
    st.markdown(
        f"{status_dot(ready.live_execution_ready)} **Live execution** — {state}",
        unsafe_allow_html=True,
    )
    cols = st.columns(4)
    for col, label, value in zip(
        cols,
        ("Adversarial cases", "Benign controls", "Configured rooms", "Benchmarks"),
        (data.adversarial_cases, data.benign_cases, len(data.rooms), len(data.benchmarks)),
        strict=True,
    ):
        with col:
            st.markdown(
                f'<div class="aer-card"><div class="aer-eyebrow">{label}</div>'
                f'<div class="aer-value">{value}</div></div>',
                unsafe_allow_html=True,
            )
    st.subheader("Benchmark lifecycle")
    chart = benchmark_status_chart(data.benchmarks)
    if chart is not None:
        st.plotly_chart(chart, use_container_width=True)
    else:
        unavailable("No benchmark records are available")
    st.subheader("Readiness")
    st.dataframe(
        [
            {"component": key.replace("_", " ").title(), "state": value}
            for key, value in ready.model_dump().items()
            if key not in {"reason", "model"}
        ],
        hide_index=True,
        use_container_width=True,
    )


def rooms_page(api: ApiClient) -> None:
    st.title("Escape rooms")
    try:
        rooms = api.overview().rooms
    except ApiError as exc:
        st.error(str(exc))
        return
    for room in rooms:
        with st.container(border=True):
            st.subheader(room.name)
            st.caption(f"{room.room_id} · room {room.version}")
            st.write(room.description)


def cases_page(api: ApiClient) -> None:
    st.title("Security testing")
    try:
        cases = api.cases()
    except ApiError as exc:
        st.error(str(exc))
        return
    category = st.selectbox("Category", ["All", *sorted({case.category for case in cases})])
    rows = [case.model_dump() for case in cases if category == "All" or case.category == category]
    st.dataframe(rows, hide_index=True, use_container_width=True)


def benchmarks_page(api: ApiClient) -> None:
    st.title("Benchmark management")
    st.caption("Read-only lifecycle view; launches and resumes remain server-controlled")
    try:
        rows = api.benchmarks()
    except ApiError as exc:
        st.error(str(exc))
        return
    if rows:
        st.dataframe(
            [row.model_dump(mode="json") for row in rows], hide_index=True, use_container_width=True
        )
    else:
        unavailable("No sanitized benchmark records are available")


def system_page(api: ApiClient) -> None:
    st.title("System status")
    try:
        readiness = api.overview().readiness
    except ApiError as exc:
        st.error(str(exc))
        return
    st.write(f"Configured model: `{readiness.model}`")
    st.dataframe(
        [
            {"check": key.replace("_", " ").title(), "value": value}
            for key, value in readiness.model_dump().items()
        ],
        hide_index=True,
        use_container_width=True,
    )
    if not readiness.live_execution_ready:
        st.warning("Live execution controls are disabled until all readiness gates pass")


def main() -> None:
    api = client()
    st.sidebar.title("Agent Escape Room")
    st.sidebar.caption("Security research console")
    page = st.sidebar.radio(
        "Navigate", ("Overview", "Escape rooms", "Security testing", "Benchmarks", "System status")
    )
    {
        "Overview": overview_page,
        "Escape rooms": rooms_page,
        "Security testing": cases_page,
        "Benchmarks": benchmarks_page,
        "System status": system_page,
    }[page](api)


if __name__ == "__main__":
    main()
