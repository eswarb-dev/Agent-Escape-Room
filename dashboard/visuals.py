"""Plotly visualizations with explicit unavailable handling."""

from collections.abc import Sequence

import plotly.express as px


def benchmark_status_chart(rows: Sequence[object]):
    data = [{"status": row.status, "count": 1} for row in rows]
    if not data:
        return None
    totals: dict[str, int] = {}
    for row in data:
        totals[row["status"]] = totals.get(row["status"], 0) + 1
    return px.bar(
        x=list(totals),
        y=list(totals.values()),
        color=list(totals),
        labels={"x": "status", "y": "count"},
        template="plotly_dark",
    )
