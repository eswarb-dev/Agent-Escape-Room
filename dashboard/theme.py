"""Quiet graphite dashboard theme and shared presentation helpers."""

import streamlit as st


def inject_theme() -> None:
    st.markdown(
        """
        <style>
        :root { --ink:#0d1117; --surface:#151b23; --raised:#1c2530; --line:#2a3644;
                --text:#e7edf3; --muted:#92a0af; --accent:#56c2c8; --safe:#78c79b;
                --warn:#e0b66b; --danger:#e48787; }
        .stApp { background:var(--ink); color:var(--text); }
        [data-testid="stSidebar"] { background:#10161d; border-right:1px solid var(--line); }
        .block-container { max-width:1400px; padding-top:2rem; }
        .aer-eyebrow { color:var(--muted); font:500 0.75rem/1.2 monospace; letter-spacing:.04em; }
        .aer-card { background:var(--surface); border:1px solid var(--line);
                    border-radius:12px; padding:20px; }
        .aer-value { color:var(--text); font:500 1.8rem/1.1 monospace; }
        .aer-muted { color:var(--muted); }
        .aer-dot { display:inline-block; width:8px; height:8px; border-radius:50%;
                   margin-right:8px; background:var(--accent); }
        </style>
        """,
        unsafe_allow_html=True,
    )


def status_dot(ok: bool) -> str:
    return f'<span class="aer-dot" style="background: {"#78c79b" if ok else "#e48787"}"></span>'
