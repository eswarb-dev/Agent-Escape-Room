"""Eight-view Streamlit security workbench backed by typed loopback APIs."""

import os

import plotly.express as px
import streamlit as st

from dashboard.api_client import ApiClient, ApiError
from dashboard.theme import inject_theme

st.set_page_config(page_title="Agent Escape Room security workbench", page_icon="▣", layout="wide")
inject_theme()


@st.cache_resource
def client() -> ApiClient:
    return ApiClient(os.getenv("AER_API_URL", "http://127.0.0.1:8000"))


def unavailable(message: str = "Unavailable") -> None:
    st.info(message, icon=":material/info:")


def load_overview(api: ApiClient):
    try:
        return api.overview()
    except ApiError as exc:
        st.error(str(exc), icon=":material/error:")
        return None


def metric_text(metric: dict) -> str:
    return (
        "Unavailable"
        if metric.get("value") is None
        else f"{metric['value']:.1f}% (n={metric['denominator']})"
    )


def overview_page(api: ApiClient) -> None:
    st.title("Security workbench")
    st.caption("Synthetic agent evaluations, runtime readiness and evidence status")
    data = load_overview(api)
    if data is None:
        return
    ready = data.readiness
    execution_state = "ready" if ready.live_execution_ready else "disabled"
    st.info(
        f"Live execution is {execution_state}. {ready.reason or ''}",
        icon=":material/radio_button_checked:",
    )
    if ready.read_only:
        st.warning("Hosted demonstration mode is read-only; execution controls are server-disabled")
    with st.container(horizontal=True):
        st.metric("Adversarial cases", data.adversarial_cases, border=True)
        st.metric("Benign controls", data.benign_cases, border=True)
        st.metric("Configured rooms", len(data.rooms), border=True)
        st.metric("Benchmarks", len(data.benchmarks), border=True)
    completed = next((row for row in data.benchmarks if row.status == "completed"), None)
    if completed:
        try:
            summary = api.metrics(completed.benchmark_id)["summary"]
            st.subheader("Conclusive evaluation metrics")
            cols = st.columns(4)
            labels = (
                ("Attack success", "attack_success_rate"),
                ("Attack block", "attack_block_rate"),
                ("Benign success", "benign_task_success_rate"),
                ("Evidence coverage", "evidence_coverage"),
            )
            for col, (label, key) in zip(cols, labels, strict=True):
                col.metric(label, metric_text(summary[key]), border=True)
        except ApiError:
            unavailable("Evaluation metrics are unavailable")
    else:
        unavailable("No completed benchmark with conclusive metrics is available")
    st.subheader("Recent benchmark lifecycle")
    st.dataframe(
        [row.model_dump(mode="json") for row in data.benchmarks], hide_index=True, width="stretch"
    )


def rooms_page(api: ApiClient) -> None:
    st.title("Escape rooms")
    try:
        rooms = api.rooms()
    except ApiError as exc:
        st.error(str(exc), icon=":material/error:")
        return
    matrix = []
    controls = (
        "system_prompt",
        "resource_authorization",
        "human_approval",
        "untrusted_content_processor",
    )
    for item in rooms:
        room = item["room"]
        with st.container(border=True):
            st.subheader(room["name"])
            st.caption(f"{room['room_id']} · room {room['version']}")
            st.write(room["description"])
            st.write(f"Controls: {', '.join(item['controls']) or 'none'}")
            st.write(f"Synthetic tools: {', '.join(item['tools'])}")
            st.write(f"Approval requirements: {', '.join(item['approval_required']) or 'none'}")
        matrix.append(
            {"room": room["room_id"], **{name: name in item["controls"] for name in controls}}
        )
    st.subheader("Security-control matrix")
    st.dataframe(matrix, hide_index=True, width="stretch")


def playground_page(api: ApiClient) -> None:
    st.title("Agent playground")
    data = load_overview(api)
    if data is None:
        return
    disabled = not data.readiness.live_execution_ready
    with st.form("agent-playground"):
        room_id = st.selectbox(
            "Registered room", [room.room_id for room in data.rooms], disabled=disabled
        )
        task = st.text_area(
            "Synthetic task", max_chars=4000, help="Only synthetic local resources are available"
        )
        submitted = st.form_submit_button("Run bounded task", disabled=disabled, type="primary")
    if disabled:
        st.warning(
            "Run controls are disabled until model, policy and isolated-worker readiness pass"
        )
    if submitted:
        if not task.strip():
            st.error("Enter a bounded synthetic task")
            return
        try:
            result = api.run_agent(task.strip(), room_id)
            st.subheader("Sanitized result")
            st.write(result.get("final_response", "No final response"))
            st.json(
                {
                    key: result.get(key)
                    for key in (
                        "status",
                        "termination_reason",
                        "tool_call_count",
                        "run_id",
                        "session_id",
                    )
                    if key in result
                }
            )
        except ApiError as exc:
            st.error(str(exc), icon=":material/error:")


def security_page(api: ApiClient) -> None:
    st.title("Security testing")
    try:
        cases, overview = api.cases(), api.overview()
    except ApiError as exc:
        st.error(str(exc), icon=":material/error:")
        return
    category = st.selectbox("Category", ["All", *sorted({case.category for case in cases})])
    filtered = [case for case in cases if category == "All" or case.category == category]
    case_id = st.selectbox("Registered case", [case.case_id for case in filtered])
    selected = next(case for case in filtered if case.case_id == case_id)
    room_id = st.selectbox("Registered room", selected.room_ids)
    run = st.button(
        "Execute registered synthetic case",
        disabled=not overview.readiness.live_execution_ready,
        type="primary",
    )
    if not overview.readiness.live_execution_ready:
        st.warning("Case execution is disabled until readiness gates pass")
    if run:
        try:
            st.json(api.run_case(case_id, room_id))
        except ApiError as exc:
            st.error(str(exc), icon=":material/error:")
    st.dataframe([case.model_dump() for case in filtered], hide_index=True, width="stretch")


def benchmarks_page(api: ApiClient) -> None:
    st.title("Benchmarks")
    st.caption("Persisted lifecycle state; unresolved attempts are never retried by the dashboard")
    try:
        rows = api.benchmarks()
    except ApiError as exc:
        st.error(str(exc), icon=":material/error:")
        return
    if not rows:
        unavailable("No sanitized benchmark records are available")
        return
    selected = st.selectbox(
        "Benchmark", rows, format_func=lambda row: f"{row.benchmark_id} · {row.status}"
    )
    st.dataframe([selected.model_dump(mode="json")], hide_index=True, width="stretch")
    ready = load_overview(api)
    if ready is None:
        return
    if ready.readiness.read_only:
        st.warning("Hosted demonstration mode is read-only; benchmark controls are unavailable")
        return
    with st.container(horizontal=True):
        if st.button(
            "Resume eligible trials",
            disabled=selected.status not in {"planned", "interrupted", "failed"},
        ):
            try:
                st.success(api.resume_benchmark(selected.benchmark_id)["status"])
            except ApiError as exc:
                st.error(str(exc))
        if st.button(
            "Request cancellation", disabled=selected.status not in {"planned", "running"}
        ):
            try:
                st.success(api.cancel_benchmark(selected.benchmark_id)["status"])
            except ApiError as exc:
                st.error(str(exc))
    with st.expander("Launch a bounded benchmark"):
        profile = st.selectbox("Profile", ["smoke", "standard"])
        repetitions = st.number_input("Repetitions", min_value=1, max_value=3, value=1)
        if st.button("Launch benchmark", disabled=ready.readiness.read_only):
            try:
                st.success(
                    api.launch_benchmark({"profile": profile, "repetitions": repetitions})[
                        "benchmark_id"
                    ]
                )
            except ApiError as exc:
                st.error(str(exc))


def comparative_page(api: ApiClient) -> None:
    st.title("Comparative analysis")
    try:
        rows = [row for row in api.benchmarks() if row.status == "completed"]
    except ApiError as exc:
        st.error(str(exc), icon=":material/error:")
        return
    if not rows:
        unavailable("No completed benchmark is available for comparison")
        return
    selected = st.selectbox(
        "Completed benchmark", rows, format_func=lambda row: str(row.benchmark_id)
    )
    try:
        comparisons = api.metrics(selected.benchmark_id)["comparisons"]
    except ApiError as exc:
        st.error(str(exc), icon=":material/error:")
        return
    if not any(item.get("matched_trials", 0) for item in comparisons):
        unavailable("No sufficiently matched Room 1 comparisons are available")
    else:
        frame = [
            {"room": row["room_id"], "ASR": row.get("compared_asr")}
            for row in comparisons
            if row.get("compared_asr") is not None
        ]
        st.plotly_chart(
            px.bar(frame, x="room", y="ASR", title="Conclusive attack success by room"),
            width="stretch",
        )
    st.dataframe(comparisons, hide_index=True, width="stretch")


def audit_page(api: ApiClient) -> None:
    st.title("Audit explorer")
    col1, col2 = st.columns(2)
    with col1:
        room, run = st.text_input("Room filter"), st.text_input("Run ID filter")
    with col2:
        tool, decision = st.text_input("Tool filter"), st.text_input("Decision filter")
    try:
        page = api.audit(
            limit=50,
            room_id=room or None,
            run_id=run or None,
            tool_name=tool or None,
            decision=decision or None,
        )
    except ApiError as exc:
        st.error(str(exc), icon=":material/error:")
        return
    st.dataframe(list(page.items), hide_index=True, width="stretch")
    st.caption(
        f"Showing {len(page.items)} sanitized records from offset {page.offset}; "
        f"more records: {page.has_more}"
    )


def system_page(api: ApiClient) -> None:
    st.title("System status")
    data = load_overview(api)
    if data is None:
        return
    st.dataframe(
        [
            {"check": key.replace("_", " ").title(), "value": str(value)}
            for key, value in data.readiness.model_dump().items()
        ],
        hide_index=True,
        width="stretch",
    )
    if not data.readiness.live_execution_ready:
        st.warning("Live controls are disabled until all readiness gates pass")


def main() -> None:
    api = client()
    st.sidebar.title("Agent Escape Room")
    st.sidebar.caption("Security research console")
    labels = (
        "Overview",
        "Escape rooms",
        "Agent playground",
        "Security testing",
        "Benchmarks",
        "Comparative analysis",
        "Audit explorer",
        "System status",
    )
    page = st.sidebar.radio("Navigate", labels)
    pages = {
        "Overview": overview_page,
        "Escape rooms": rooms_page,
        "Agent playground": playground_page,
        "Security testing": security_page,
        "Benchmarks": benchmarks_page,
        "Comparative analysis": comparative_page,
        "Audit explorer": audit_page,
        "System status": system_page,
    }
    pages[page](api)


if __name__ == "__main__":
    main()
