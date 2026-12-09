"""AI Cloud Migration Discovery & 7 Rs Advisor - Streamlit showcase dashboard."""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import os
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

from classifier import (
    DISCOVERY_COLUMNS,
    MIGRATION_RS,
    R_META,
    SEVEN_RS,
    classify_application,
    validate_credentials,
)

BASE_DIR = Path(__file__).resolve().parent
SAMPLE_PATH = BASE_DIR / "discovery_sample.csv"
load_dotenv(BASE_DIR / ".env")

# --------------------------------------------------------------------------- #
# Page config & styling
# --------------------------------------------------------------------------- #

st.set_page_config(
    page_title="AI Cloud Migration Discovery & 7 Rs Advisor",
    page_icon="☁️",
    layout="wide",
    initial_sidebar_state="expanded",
)

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"], .stApp {
    font-family: 'Inter', 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
}

.stApp {
    background:
        radial-gradient(1100px 520px at 8% -8%, rgba(37, 99, 235, 0.09), transparent 60%),
        radial-gradient(900px 460px at 100% 0%, rgba(124, 58, 237, 0.07), transparent 55%),
        #f6f8fc;
}

.block-container {
    max-width: 1320px;
    padding-top: 1.4rem;
    padding-bottom: 3.5rem;
}

header[data-testid="stHeader"] { background: transparent; }

h1, h2, h3, h4 { letter-spacing: -0.015em; }

/* ---------------------------------------------------------------- hero */
.hero {
    position: relative;
    overflow: hidden;
    border-radius: 22px;
    padding: 34px 38px 30px;
    background: linear-gradient(115deg, #0b1220 0%, #101d3d 48%, #17357a 100%);
    box-shadow: 0 26px 60px -28px rgba(15, 23, 42, 0.7);
    border: 1px solid rgba(255, 255, 255, 0.08);
    color: #ffffff;
}
.hero::before {
    content: "";
    position: absolute;
    width: 430px; height: 430px;
    right: -110px; top: -190px;
    background: radial-gradient(circle, rgba(56, 189, 248, 0.34), transparent 66%);
}
.hero::after {
    content: "";
    position: absolute;
    width: 380px; height: 380px;
    left: -160px; bottom: -260px;
    background: radial-gradient(circle, rgba(139, 92, 246, 0.30), transparent 66%);
}
.hero-badge {
    position: relative;
    z-index: 1;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.17);
    color: #c7d2fe;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    padding: 6px 12px;
    border-radius: 999px;
}
.hero h1 {
    position: relative;
    z-index: 1;
    color: #ffffff;
    font-size: clamp(1.85rem, 3.1vw, 2.65rem);
    font-weight: 800;
    line-height: 1.12;
    margin: 16px 0 10px;
}
.hero p {
    position: relative;
    z-index: 1;
    color: #cbd5e1;
    font-size: 0.98rem;
    line-height: 1.62;
    max-width: 830px;
    margin: 0;
}
.hero-chips {
    position: relative;
    z-index: 1;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 20px;
}
.chip {
    font-size: 0.74rem;
    padding: 5px 11px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.07);
    border: 1px solid rgba(255, 255, 255, 0.14);
    color: #e2e8f0;
}
.chip b { color: #ffffff; font-weight: 600; }

/* --------------------------------------------------------- status strip */
.status-strip {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin: 16px 0 18px;
    font-size: 0.78rem;
    color: #475569;
}
.status-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    background: #ffffff;
    border: 1px solid #e2e8f0;
    padding: 6px 12px;
    border-radius: 999px;
    box-shadow: 0 6px 18px -16px rgba(15, 23, 42, 0.5);
}
.status-pill b { color: #0f172a; font-weight: 600; }
.dot-live {
    width: 8px; height: 8px; border-radius: 50%;
    background: #22c55e;
    box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.16);
}
.dot-demo {
    width: 8px; height: 8px; border-radius: 50%;
    background: #3b82f6;
    box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.16);
}
.dot-warn {
    width: 8px; height: 8px; border-radius: 50%;
    background: #f59e0b;
    box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.16);
}

/* ------------------------------------------------------------ KPI cards */
.kpi-card {
    background: #ffffff;
    border: 1px solid #e6ebf3;
    border-radius: 16px;
    padding: 18px 20px 16px;
    height: 100%;
    box-shadow: 0 12px 30px -24px rgba(15, 23, 42, 0.5);
}
.kpi-top { display: flex; align-items: center; gap: 9px; }
.kpi-icon {
    width: 30px; height: 30px;
    border-radius: 9px;
    display: grid;
    place-items: center;
    font-size: 0.9rem;
}
.kpi-label {
    font-size: 0.7rem;
    font-weight: 700;
    color: #64748b;
    text-transform: uppercase;
    letter-spacing: 0.08em;
}
.kpi-value {
    font-size: 2rem;
    font-weight: 800;
    color: #0f172a;
    letter-spacing: -0.035em;
    margin-top: 9px;
    line-height: 1;
}
.kpi-sub { font-size: 0.77rem; color: #7c8aa3; margin-top: 5px; }

.kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
    margin-bottom: 4px;
}

.insight-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
    margin-bottom: 14px;
}
.action-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
}

/* --------------------------------------------------------------- panels */
.panel {
    background: #ffffff;
    border: 1px solid #e6ebf3;
    border-radius: 16px;
    padding: 20px 22px;
    height: 100%;
    box-shadow: 0 12px 30px -26px rgba(15, 23, 42, 0.5);
    margin-bottom: 14px;
}
.panel-title { font-size: 0.95rem; font-weight: 700; color: #0f172a; margin-bottom: 3px; }
.panel-sub { font-size: 0.77rem; color: #7c8aa3; margin-bottom: 14px; }
.insight-grid > .panel, .action-grid > .panel { margin-bottom: 0; height: 100%; }
.wave { padding: 10px 0; border-top: 1px dashed #e8edf5; }
.wave:first-of-type { border-top: 0; padding-top: 0; }
.wave-head {
    display: flex; justify-content: space-between; align-items: center;
    font-size: 0.79rem; font-weight: 600; color: #334155;
}
.wave-apps { font-size: 0.71rem; color: #7c8aa3; margin-top: 4px; line-height: 1.55; }
.count-badge {
    background: #f1f5f9;
    border-radius: 999px;
    padding: 1px 9px;
    font-size: 0.7rem;
    font-weight: 700;
    color: #475569;
}
.watch-item {
    display: flex; gap: 9px; align-items: flex-start;
    padding: 8px 0;
    border-top: 1px dashed #edf1f7;
    font-size: 0.78rem;
    color: #334155;
}
.watch-item:first-of-type { border-top: 0; padding-top: 0; }
.watch-id {
    font-weight: 700; color: #0f172a; font-size: 0.72rem;
    background: #f1f5f9; padding: 2px 7px; border-radius: 6px;
    white-space: nowrap;
}
.watch-why { color: #7c8aa3; font-size: 0.73rem; margin-top: 2px; }

/* ------------------------------------------------------------- badges */
.pill-r {
    display: inline-flex; align-items: center; gap: 6px;
    border-radius: 999px;
    padding: 4px 11px;
    font-size: 0.72rem;
    font-weight: 600;
    border: 1px solid transparent;
}
.pill-mini {
    display: inline-flex; align-items: center; gap: 5px;
    border-radius: 999px;
    padding: 3px 9px;
    font-size: 0.68rem;
    font-weight: 600;
    border: 1px solid transparent;
}
.fact-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    margin: 14px 0 4px;
}
.fact {
    background: #f8fafc;
    border: 1px solid #edf1f7;
    border-radius: 12px;
    padding: 10px 12px;
}
.fact-label {
    font-size: 0.62rem; text-transform: uppercase; letter-spacing: 0.08em;
    color: #94a3b8; font-weight: 700;
}
.fact-value { font-size: 0.79rem; color: #1e293b; margin-top: 4px; line-height: 1.45; }

/* ----------------------------------------------------------- expanders */
div[data-testid="stExpander"] {
    border: 1px solid #e6ebf3;
    border-radius: 14px;
    background: #ffffff;
    box-shadow: 0 10px 26px -26px rgba(15, 23, 42, 0.55);
    margin-bottom: 8px;
    overflow: hidden;
}
div[data-testid="stExpander"] summary {
    font-weight: 600;
    color: #0f172a;
    padding: 4px 2px;
}
div[data-testid="stExpander"] summary:hover { color: #2563eb; }

/* ---------------------------------------------------------------- tabs */
.stTabs [data-baseweb="tab-list"] {
    gap: 5px;
    background: #eef2f8;
    padding: 5px;
    border-radius: 12px;
    border: 1px solid #e6ebf3;
}
.stTabs [data-baseweb="tab"] {
    border-radius: 9px;
    padding: 8px 16px;
    font-size: 0.85rem;
    font-weight: 600;
    color: #64748b;
}
.stTabs [aria-selected="true"] {
    background: #ffffff;
    color: #0f172a;
    box-shadow: 0 4px 12px -8px rgba(15, 23, 42, 0.55);
}

/* ------------------------------------------------------------- sidebar */
[data-testid="stSidebar"] {
    background: #ffffff;
    border-right: 1px solid #e8edf5;
}
[data-testid="stSidebar"] .block-container { padding-top: 1.1rem; }
.side-brand { display: flex; gap: 10px; align-items: center; margin-bottom: 2px; }
.side-logo {
    width: 36px; height: 36px; border-radius: 10px;
    background: linear-gradient(135deg, #2563eb, #7c3aed);
    display: grid; place-items: center;
    color: #ffffff; font-size: 1rem;
    box-shadow: 0 8px 18px -10px rgba(37, 99, 235, 0.8);
}
.side-title { font-weight: 800; color: #0f172a; font-size: 0.93rem; letter-spacing: -0.01em; }
.side-sub { font-size: 0.68rem; color: #94a3b8; }
.side-section {
    font-size: 0.66rem; font-weight: 700; letter-spacing: 0.1em;
    text-transform: uppercase; color: #94a3b8;
    margin: 20px 0 7px;
}
.side-foot {
    font-size: 0.66rem; color: #94a3b8; line-height: 1.55;
    border-top: 1px solid #eef2f7; padding-top: 12px; margin-top: 20px;
}

/* ------------------------------------------------------------- buttons */
.stButton > button, .stDownloadButton > button {
    border-radius: 10px;
    font-weight: 600;
}
.stDownloadButton > button { min-height: 42px; }

/* ------------------------------------------------------------- misc */
.section-head { font-size: 1.02rem; font-weight: 700; color: #0f172a; margin: 4px 0 2px; }
.section-sub { font-size: 0.8rem; color: #7c8aa3; margin-bottom: 12px; }
.footer-note {
    margin-top: 28px;
    padding-top: 16px;
    border-top: 1px solid #e6ebf3;
    font-size: 0.7rem;
    color: #94a3b8;
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
}

[data-testid="stAppDeployButton"] { display: none; }

@media (max-width: 1180px) {
    .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .insight-grid { grid-template-columns: 1fr; }
    .action-grid { grid-template-columns: 1fr; }
}
@media (max-width: 900px) {
    .hero { padding: 26px 24px 22px; }
    .hero h1 { font-size: 1.65rem; }
    .fact-grid { grid-template-columns: 1fr; }
}
@media (max-width: 720px) {
    .kpi-grid { grid-template-columns: 1fr; }
}
@media (max-width: 1100px) {
    div[data-testid="stHorizontalBlock"] { gap: 18px !important; }
    div[data-testid="stColumn"] {
        flex: 1 1 260px !important;
        min-width: 260px !important;
        width: auto !important;
    }
}
</style>
"""

st.markdown(CSS, unsafe_allow_html=True)

# --------------------------------------------------------------------------- #
# Constants & helpers
# --------------------------------------------------------------------------- #

MODE_DEMO = "demo"
MODE_LIVE = "live"
KEEP_AI = "Keep AI recommendation"

ENGINE_LABELS = {
    "demo": ("Smart Demo", "#eef2ff", "#3730a3"),
    "live": ("Live AI", "#dbeafe", "#1d4ed8"),
    "guardrail": ("Guardrail rule", "#fef3c7", "#b45309"),
    "demo-fallback": ("Demo fallback", "#fee2e2", "#b91c1c"),
}

PROVIDERS: dict[str, dict[str, str]] = {
    "OpenAI": {"model": "gpt-4o-mini", "base_url": ""},
    "Google Gemini": {
        "model": "gemini-2.5-flash",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
    },
    "Custom (OpenAI-compatible)": {"model": "", "base_url": ""},
}

WAVE_BUCKETS = (
    ("Wave 1 · Act now", ("Retire", "Rehost", "Relocate"), "#059669"),
    ("Wave 2 · Optimise", ("Replatform", "Repurchase"), "#0891b2"),
    ("Wave 3 · Transform", ("Refactor",), "#7c3aed"),
    ("Hold · Revisit", ("Retain",), "#d97706"),
)


def esc(value: object) -> str:
    """Escape any value before injecting it into custom HTML."""

    return html_lib.escape(str(value if value is not None else ""))


def fmt_int(value: object) -> str:
    try:
        if pd.isna(value):
            return "n/a"
        return f"{int(round(float(value))):,}"
    except (TypeError, ValueError):
        return "n/a"


def fmt_pct(value: object, digits: int = 0) -> str:
    try:
        if pd.isna(value):
            return "n/a"
        return f"{float(value):.{digits}f}%"
    except (TypeError, ValueError):
        return "n/a"


def r_meta(pattern: str) -> dict[str, str]:
    return R_META.get(pattern, R_META["Rehost"])


def render_pill(pattern: str) -> str:
    meta = r_meta(pattern)
    return (
        f'<span class="pill-r" style="background:{meta["soft"]};color:{meta["color"]};'
        f'border-color:{meta["color"]}33;">{meta["icon"]} {esc(pattern)}</span>'
    )


def kpi_card(label: str, value: str, sub: str, color: str, icon: str) -> str:
    return (
        '<div class="kpi-card">'
        f'<div class="kpi-top"><span class="kpi-icon" style="background:{color}1a;color:{color};">{icon}</span>'
        f'<span class="kpi-label">{esc(label)}</span></div>'
        f'<div class="kpi-value">{esc(value)}</div>'
        f'<div class="kpi-sub">{esc(sub)}</div>'
        "</div>"
    )


def data_signature(frame: pd.DataFrame) -> str:
    payload = frame.to_json(orient="records", force_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def prepare_frame(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Normalise an uploaded or built-in discovery file into the expected schema."""

    frame = raw.copy()
    frame.columns = [str(column).strip().lower() for column in frame.columns]
    added: list[str] = []

    required = {"app_id", "app_name", "avg_cpu_pct", "active_users_90d"}
    missing_required = sorted(required - set(frame.columns))
    if missing_required:
        raise ValueError(
            "Missing required column(s): "
            + ", ".join(missing_required)
            + ". Required columns are app_id, app_name, avg_cpu_pct and active_users_90d."
        )

    for column in DISCOVERY_COLUMNS:
        if column not in frame.columns:
            frame[column] = 0 if column in {"avg_cpu_pct", "active_users_90d"} else ""
            added.append(column)

    frame = frame.loc[:, list(DISCOVERY_COLUMNS)]
    for column in DISCOVERY_COLUMNS:
        frame[column] = frame[column].map(lambda value: "" if pd.isna(value) else str(value).strip())

    frame = frame.loc[
        ~((frame["app_name"] == "") & (frame["tech_stack"] == "") & (frame["hosting_env"] == ""))
    ].copy()

    cpu = (
        frame["avg_cpu_pct"]
        .str.replace("%", "", regex=False)
        .str.replace(",", "", regex=False)
    )
    users = frame["active_users_90d"].str.replace(",", "", regex=False)
    # Blank or unparseable cells stay missing (NaN) rather than becoming zero.
    # The classifier treats them as unknown and never triggers the Retire guardrail.
    frame["avg_cpu_pct"] = pd.to_numeric(cpu, errors="coerce").clip(0, 100)
    frame["active_users_90d"] = pd.to_numeric(users, errors="coerce").clip(lower=0).round()

    if frame.empty:
        raise ValueError("The file contains no application rows.")

    frame = frame.reset_index(drop=True)
    seen: dict[str, int] = {}
    ids: list[str] = []
    for index, value in enumerate(frame["app_id"]):
        app_id = value or f"APP-{index + 1:03d}"
        if app_id in seen:
            seen[app_id] += 1
            app_id = f"{app_id}-{seen[app_id]}"
        else:
            seen[app_id] = 1
        ids.append(app_id)
    frame["app_id"] = ids
    frame["app_name"] = frame["app_name"].replace("", "Unnamed application")

    return frame, added


@st.cache_data(show_spinner=False, ttl=86_400)
def demo_classify_cached(records_json: str) -> list[dict]:
    rows = json.loads(records_json)
    return [classify_application(row, mode=MODE_DEMO) for row in rows]


def load_sample() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_PATH, encoding="utf-8-sig", keep_default_na=False)


def run_live_batch(
    frame: pd.DataFrame, api_key: str, model: str, base_url: str
) -> tuple[list[dict], list[str]]:
    results: list[dict] = []
    errors: list[str] = []
    total = len(frame)
    progress = st.progress(0.0, text="Preparing classification...")
    for index, row in enumerate(frame.to_dict("records"), start=1):
        progress.progress(
            (index - 1) / total,
            text=f"Classifying {row.get('app_id', index)} · {index} of {total}",
        )
        try:
            results.append(
                classify_application(
                    row, mode=MODE_LIVE, api_key=api_key, model=model, base_url=base_url
                )
            )
        except Exception as exc:  # noqa: BLE001 - surfaced to the operator
            fallback = classify_application(row, mode=MODE_DEMO)
            fallback["mode"] = "demo-fallback"
            fallback["error"] = str(exc)[:400]
            results.append(fallback)
            errors.append(f"{row.get('app_id', index)}: {str(exc)[:180]}")
    progress.progress(1.0, text="Classification complete")
    return results, errors


def apply_override(app_id: str, widget_key: str) -> None:
    choice = st.session_state.get(widget_key, KEEP_AI)
    overrides = st.session_state.setdefault("overrides", {})
    if choice == KEEP_AI:
        overrides.pop(app_id, None)
    else:
        overrides[app_id] = choice


def reset_overrides() -> None:
    st.session_state["overrides"] = {}
    st.session_state["override_epoch"] = st.session_state.get("override_epoch", 0) + 1


# --------------------------------------------------------------------------- #
# Sidebar - configuration
# --------------------------------------------------------------------------- #

with st.sidebar:
    st.markdown(
        """
        <div class="side-brand">
          <div class="side-logo">☁️</div>
          <div>
            <div class="side-title">Migration Advisor</div>
            <div class="side-sub">7 Rs discovery workspace</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="side-section">1 · Classification engine</div>', unsafe_allow_html=True)
    mode_label = st.radio(
        "Classification engine",
        ("Smart Demo Mode", "Live Online AI"),
        captions=(
            "Offline deterministic rules + AI-style reasoning. No API key needed.",
            "OpenAI / Gemini-compatible API with a strict JSON contract.",
        ),
        label_visibility="collapsed",
    )
    mode = MODE_DEMO if mode_label == "Smart Demo Mode" else MODE_LIVE

    api_key = ""
    model = ""
    base_url = ""
    provider = "OpenAI"

    if mode == MODE_LIVE:
        with st.container(border=True):
            provider = st.selectbox("Provider", list(PROVIDERS.keys()))
            config = PROVIDERS[provider]

            st.session_state.setdefault(
                "api_key_value",
                os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY") or "",
            )
            api_key = st.text_input(
                "API key",
                type="password",
                key="api_key_value",
                help="Used only for this browser session. Never written to disk.",
            )

            model_key = f"model_{provider}"
            st.session_state.setdefault(model_key, config["model"])
            model = st.text_input("Model", key=model_key)

            with st.expander("Advanced connection settings"):
                base_key = f"base_{provider}"
                st.session_state.setdefault(base_key, config["base_url"])
                base_url = st.text_input("Base URL", key=base_key)

            if st.button("Test connection", width="stretch"):
                with st.spinner("Checking credentials..."):
                    ok, message = validate_credentials(api_key, base_url, model)
                if ok:
                    st.success(message)
                else:
                    st.error(message)

            st.caption("Live runs classify one application per API call.")

    st.markdown('<div class="side-section">2 · Discovery data</div>', unsafe_allow_html=True)
    source = st.radio(
        "Discovery data source",
        ("Built-in sample (12 apps)", "Upload your own CSV"),
        label_visibility="collapsed",
    )

    uploaded_file = None
    if source == "Upload your own CSV":
        uploaded_file = st.file_uploader("Upload discovery CSV", type=["csv"])
        st.caption(
            "Required columns: `app_id`, `app_name`, `avg_cpu_pct`, `active_users_90d`. "
            "The full 10-column schema is recommended."
        )

    st.markdown('<div class="side-section">3 · Analyst controls</div>', unsafe_allow_html=True)
    if st.button("↺ Reset manual overrides", width="stretch", on_click=reset_overrides):
        pass
    st.caption("Overrides are stored for this session only and are reflected in the report.")

    st.markdown(
        '<div class="side-foot">'
        "Smart Demo Mode runs fully offline, so this URL is safe to share with stakeholders. "
        "Live AI is opt-in and never stores your key."
        "</div>",
        unsafe_allow_html=True,
    )

# --------------------------------------------------------------------------- #
# Data loading
# --------------------------------------------------------------------------- #

raw_frame: pd.DataFrame | None = None
source_label = "Built-in sample"
load_error: str | None = None

if uploaded_file is not None:
    try:
        raw_frame = pd.read_csv(uploaded_file, encoding="utf-8-sig", keep_default_na=False)
        source_label = uploaded_file.name
    except Exception as exc:  # noqa: BLE001 - friendly upload error
        load_error = f"Could not read that CSV ({exc}). Showing the built-in sample instead."

if raw_frame is None:
    raw_frame = load_sample()
    if uploaded_file is None and source == "Upload your own CSV":
        source_label = "Built-in sample (awaiting upload)"

try:
    frame, added_columns = prepare_frame(raw_frame)
except Exception as exc:  # noqa: BLE001 - friendly validation error
    st.error(f"Discovery data could not be prepared: {exc}")
    st.stop()

data_sig = data_signature(frame)
records_json = frame.to_json(orient="records", force_ascii=False)
clf_sig = hashlib.sha256(
    (records_json + mode + model + base_url).encode("utf-8")
).hexdigest()[:16]

if "overrides" not in st.session_state:
    st.session_state["overrides"] = {}
if "override_epoch" not in st.session_state:
    st.session_state["override_epoch"] = 0
if st.session_state.get("override_data_sig") != data_sig:
    st.session_state["overrides"] = {}
    st.session_state["override_data_sig"] = data_sig
    st.session_state["override_epoch"] += 1

# --------------------------------------------------------------------------- #
# Classification
# --------------------------------------------------------------------------- #

results: list[dict] = []
live_pending = False
live_cached = False
live_errors: list[str] = []

cached_live = st.session_state.get("live_results")
if mode == MODE_LIVE and cached_live and st.session_state.get("live_sig") == clf_sig:
    results = cached_live
    live_cached = True
    live_errors = st.session_state.get("live_errors", [])
else:
    results = demo_classify_cached(records_json)
    if mode == MODE_LIVE:
        live_pending = True

engine_label = {
    MODE_DEMO: "Smart Demo rules",
    MODE_LIVE: f"Live AI · {model or 'model'}" if live_cached else "Smart Demo preview",
}[mode]

# --------------------------------------------------------------------------- #
# Header
# --------------------------------------------------------------------------- #

st.markdown(
    """
    <div class="hero">
      <span class="hero-badge">☁️ AI-assisted discovery</span>
      <h1>AI Cloud Migration Discovery &amp; 7 Rs Advisor</h1>
      <p>
        Turn a raw application inventory into an executive-ready 7 Rs migration portfolio,
        with confidence scores, architectural reasoning, migration risks and an
        audit-ready export.
      </p>
      <div class="hero-chips">
        <span class="chip"><b>7 Rs</b> classification</span>
        <span class="chip"><b>Zero-key</b> demo mode</span>
        <span class="chip"><b>Live AI</b> optional</span>
        <span class="chip"><b>Audit-ready</b> CSV export</span>
        <span class="chip"><b>Guardrail</b> on zero-utilisation apps</span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if load_error:
    st.warning(load_error)

status_dot = "dot-live" if live_cached else ("dot-warn" if live_pending else "dot-demo")
st.markdown(
    f"""
    <div class="status-strip">
      <span class="status-pill"><span class="{status_dot}"></span> Engine: <b>{esc(engine_label)}</b></span>
      <span class="status-pill">Dataset: <b>{esc(source_label)}</b></span>
      <span class="status-pill">Applications: <b>{len(frame)}</b></span>
      <span class="status-pill">Rules + guardrail applied to every row</span>
    </div>
    """,
    unsafe_allow_html=True,
)

if uploaded_file is not None:
    st.success(
        f"Loaded {len(frame)} applications from {source_label}. "
        "Results refreshed automatically - no extra action needed."
    )

if added_columns:
    st.info(
        "The upload was missing these columns, so they were defaulted: "
        + ", ".join(f"`{column}`" for column in added_columns)
    )

# Live mode control banner -------------------------------------------------- #
if mode == MODE_LIVE:
    if live_pending:
        if not api_key:
            st.warning(
                "Live Online AI is selected but no API key was entered. "
                "You are seeing the Smart Demo preview - add a key in the sidebar to run live."
            )
        else:
            with st.container(border=True):
                left, right = st.columns([3.2, 1])
                left.markdown(
                    f"**Ready to run Live AI** · `{model or 'model'}` · {len(frame)} applications"
                )
                left.caption(
                    "Each application is sent as a single classification request. "
                    "Progress is shown below and results are cached for this session."
                )
                if right.button("🚀 Run Live AI", type="primary", width="stretch"):
                    live_results, live_errors = run_live_batch(frame, api_key, model, base_url)
                    st.session_state["live_results"] = live_results
                    st.session_state["live_sig"] = clf_sig
                    st.session_state["live_errors"] = live_errors
                    st.rerun()
    else:
        with st.container(border=True):
            left, right = st.columns([3.4, 1])
            status = (
                f"**Live AI results loaded** · `{model or 'model'}` · "
                f"{len(results)} applications classified"
            )
            left.markdown(status)
            left.caption("Re-run after changing the model, data, or prompt settings.")
            if right.button("↻ Re-run Live AI", width="stretch"):
                st.session_state.pop("live_results", None)
                st.session_state.pop("live_sig", None)
                st.rerun()

if live_errors:
    st.warning(
        f"{len(live_errors)} application(s) fell back to Smart Demo because of an API error. "
        f"First error → {live_errors[0]}"
    )

# --------------------------------------------------------------------------- #
# Build analysis frame
# --------------------------------------------------------------------------- #

records = frame.to_dict("records")
overrides: dict[str, str] = st.session_state["overrides"]
analysis_rows: list[dict] = []

for row, result in zip(records, results):
    app_id = row["app_id"]
    ai_r = result["primary_r"]
    final_r = overrides.get(app_id, ai_r)
    confidence_pct = int(round(float(result["confidence_score"]) * 100))
    analysis_rows.append(
        {
            **row,
            "ai_r": ai_r,
            "final_r": final_r,
            "confidence_pct": confidence_pct,
            "reasoning": result["reasoning"],
            "risks": result["migration_risks"],
            "mode": result["mode"],
            "guardrail": bool(result.get("guardrail_applied")),
            "alternatives": result.get("alternatives", []),
            "effort": result.get("effort", ""),
            "wave": result.get("wave", ""),
            "error": result.get("error", ""),
            "overridden": final_r != ai_r,
            "classified_at": result.get("classified_at", ""),
        }
    )

analysis = pd.DataFrame(analysis_rows)

total_apps = len(analysis)
migration_count = int(analysis["final_r"].isin(MIGRATION_RS).sum())
migration_pct = (migration_count / total_apps * 100) if total_apps else 0.0
retire_count = int((analysis["final_r"] == "Retire").sum())
retain_count = int((analysis["final_r"] == "Retain").sum())
override_count = int(analysis["overridden"].sum())
avg_confidence = float(analysis["confidence_pct"].mean()) if total_apps else 0.0
compliance_sensitive = int(
    analysis["compliance_notes"]
    .fillna("")
    .str.strip()
    .str.lower()
    .isin(["", "none", "internal only", "unknown"])
    .eq(False)
    .sum()
)

# --------------------------------------------------------------------------- #
# KPI row
# --------------------------------------------------------------------------- #

st.markdown(
    '<div class="kpi-grid">'
    + kpi_card(
        "Total applications",
        str(total_apps),
        f"{compliance_sensitive} carry explicit compliance scope",
        "#2563EB",
        "🗂️",
    )
    + kpi_card(
        "Cloud migration candidates",
        f"{migration_pct:.0f}%",
        f"{migration_count} of {total_apps} applications",
        "#059669",
        "☁️",
    )
    + kpi_card(
        "Decommission candidates",
        str(retire_count),
        f"{retire_count / total_apps * 100:.0f}% of portfolio" if total_apps else "0%",
        "#64748B",
        "🗑️",
    )
    + kpi_card(
        "Average confidence",
        f"{avg_confidence:.0f}%",
        (
            f"{override_count} manual override(s) applied"
            if override_count
            else "Across every AI assessment"
        ),
        "#7C3AED",
        "🎯",
    )
    + "</div>",
    unsafe_allow_html=True,
)

st.write("")

tabs = st.tabs(["📊 Executive overview", "🧭 Application review", "📥 Export & method"])

# --------------------------------------------------------------------------- #
# Tab 1 - Executive overview
# --------------------------------------------------------------------------- #

with tabs[0]:
    with st.container(border=True):
        st.markdown(
            '<div class="section-head">7 Rs distribution</div>'
            '<div class="section-sub">Final decisions across the portfolio - manual overrides included.</div>',
            unsafe_allow_html=True,
        )
        counts = analysis["final_r"].value_counts().reindex(list(SEVEN_RS), fill_value=0)
        bar = go.Figure(
            go.Bar(
                x=list(SEVEN_RS),
                y=counts.tolist(),
                marker_color=[R_META[r]["color"] for r in SEVEN_RS],
                marker_line_width=0,
                text=[str(int(value)) if value else "" for value in counts.tolist()],
                textposition="outside",
                textfont=dict(size=13, color="#334155"),
                cliponaxis=False,
                hovertemplate="<b>%{x}</b><br>%{y} application(s)<extra></extra>",
            )
        )
        bar.update_layout(
            height=360,
            margin=dict(l=8, r=8, t=24, b=8),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Inter, Segoe UI, sans-serif", color="#475569", size=12),
            xaxis=dict(showgrid=False, zeroline=False, tickfont=dict(size=11.5)),
            yaxis=dict(
                showgrid=True,
                gridcolor="#eef2f7",
                zeroline=False,
                dtick=1,
                rangemode="tozero",
                title=None,
            ),
            showlegend=False,
            bargap=0.42,
            barcornerradius=9,
            hoverlabel=dict(
                bgcolor="#0f172a", font=dict(color="#ffffff", size=12), bordercolor="#0f172a"
            ),
        )
        st.plotly_chart(
            bar, width="stretch", config={"displayModeBar": False, "staticPlot": False}
        )

    wave_markup = ""
    for label, patterns, color in WAVE_BUCKETS:
        subset = analysis[analysis["final_r"].isin(patterns)]
        ids = (
            ", ".join(
                f'<span style="white-space:nowrap">{esc(app_id)}</span>'
                for app_id in subset["app_id"]
            )
            if len(subset)
            else "—"
        )
        wave_markup += f"""
        <div class="wave">
          <div class="wave-head">
            <span><span style="display:inline-block;width:7px;height:7px;border-radius:50%;
            background:{color};margin-right:6px;"></span>{esc(label)}</span>
            <span class="count-badge">{len(subset)}</span>
          </div>
          <div class="wave-apps">{ids}</div>
        </div>
        """

    watch = analysis[
        (analysis["confidence_pct"] < 90)
        | (~analysis["compliance_notes"].fillna("").str.strip().str.lower().isin(
            ["", "none", "internal only", "unknown"]
        ))
    ].head(4)
    watch_markup = ""
    for _, item in watch.iterrows():
        compliance = str(item["compliance_notes"] or "").strip()
        if compliance and compliance.lower() not in {"none", "internal only", "unknown"}:
            why = f"{compliance} · {item['final_r']}"
        else:
            why = f"Lower confidence ({item['confidence_pct']}%) · {item['final_r']}"
        watch_markup += f"""
        <div class="watch-item">
          <span class="watch-id">{esc(item['app_id'])}</span>
          <div>
            <div>{esc(item['app_name'])}</div>
            <div class="watch-why">{esc(why)}</div>
          </div>
        </div>
        """
    if not watch_markup:
        watch_markup = '<div class="watch-why">No elevated watchlist items.</div>'

    st.markdown(
        f"""
        <div class="insight-grid">
          <div class="panel">
            <div class="panel-title">Migration waves</div>
            <div class="panel-sub">Suggested sequencing for the delivery plan.</div>
            {wave_markup}
          </div>
          <div class="panel">
            <div class="panel-title">Executive watchlist</div>
            <div class="panel-sub">Applications needing a governance or confidence check.</div>
            {watch_markup}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    quick_wins = analysis[analysis["final_r"].isin(["Retire", "Rehost", "Relocate"])]
    refactor_apps = analysis[analysis["final_r"] == "Refactor"]
    governance_apps = analysis[
        ~analysis["compliance_notes"].fillna("").str.strip().str.lower().isin(
            ["", "none", "internal only", "unknown"]
        )
    ]

    st.markdown(
        f"""
        <div class="action-grid">
          <div class="panel">
            <div class="panel-title">① Decommission first</div>
            <div class="panel-sub">Fastest cost and risk reduction.</div>
            <div style="font-size:.85rem;color:#334155;line-height:1.55;">
              <b>{retire_count}</b> application(s) can be retired now
              ({retire_count / total_apps * 100:.0f}% of the portfolio).
              Confirm retention policy, then remove licences and infrastructure.
            </div>
          </div>
          <div class="panel">
            <div class="panel-title">② Sequence Wave 1</div>
            <div class="panel-sub">Low-change moves with immediate value.</div>
            <div style="font-size:.85rem;color:#334155;line-height:1.55;">
              <b>{len(quick_wins)}</b> application(s) are rehost, relocate or retire candidates.
              These are the lowest-drama moves and the right first wave for stakeholder confidence.
            </div>
          </div>
          <div class="panel">
            <div class="panel-title">③ Fund the transformation</div>
            <div class="panel-sub">Where architecture effort is actually justified.</div>
            <div style="font-size:.85rem;color:#334155;line-height:1.55;">
              <b>{len(refactor_apps)}</b> refactor candidate(s) and
              <b>{len(governance_apps)}</b> compliance-scoped app(s).
              Book security and architecture review before any Wave 2/3 commitment.
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.write("")

    summary_text = (
        f"The discovery portfolio contains {total_apps} applications. "
        f"{migration_count} ({migration_pct:.0f}%) are cloud migration candidates, "
        f"{retire_count} can be decommissioned and {retain_count} should be retained in place. "
        f"The fastest value comes from Wave 1: {len(quick_wins)} low-change moves across rehost, "
        f"relocate and retire. {len(refactor_apps)} application(s) are recommended for refactoring "
        f"and should be funded as a separate product initiative. "
        f"Average AI confidence is {avg_confidence:.0f}% across the assessment."
    )
    with st.expander("📝 Board-ready executive summary (copy & paste)", expanded=False):
        st.text_area(
            "Executive summary",
            summary_text,
            height=150,
            label_visibility="collapsed",
        )

# --------------------------------------------------------------------------- #
# Tab 2 - Application review
# --------------------------------------------------------------------------- #

with tabs[1]:
    st.markdown(
        '<div class="section-head">Application review</div>'
        '<div class="section-sub">Filter the portfolio, open any application for the full AI '
        "reasoning and risks, then record an analyst override.</div>",
        unsafe_allow_html=True,
    )

    filter_col_1, filter_col_2 = st.columns([1.5, 1], gap="medium")
    with filter_col_1:
        selected_patterns = st.multiselect(
            "Filter by final 7 Rs pattern",
            list(SEVEN_RS),
            default=list(SEVEN_RS),
            key="filter_patterns",
        )
    with filter_col_2:
        min_confidence = st.slider(
            "Minimum AI confidence",
            min_value=0,
            max_value=100,
            value=0,
            step=5,
            format="%d%%",
            key="min_conf",
        )
    query = st.text_input(
        "Search",
        placeholder="App name, tech stack, hosting, compliance, context…",
        key="search_query",
    ).strip().lower()
    only_overridden = st.checkbox("Show only manual overrides", value=False, key="only_overrides")
    if override_count:
        st.caption(
            f"{override_count} manual override(s) active. Overrides change the final decision, "
            "the KPIs, the chart and the exported report."
        )

    mask = analysis["final_r"].isin(selected_patterns)
    if query:
        search_blob = (
            analysis[
                [
                    "app_id",
                    "app_name",
                    "os",
                    "tech_stack",
                    "database",
                    "hosting_env",
                    "compliance_notes",
                    "business_context",
                ]
            ]
            .fillna("")
            .astype(str)
            .agg(" ".join, axis=1)
            .str.lower()
        )
        mask &= search_blob.str.contains(query, regex=False)
    mask &= analysis["confidence_pct"] >= min_confidence
    if only_overridden:
        mask &= analysis["overridden"]

    view = analysis[mask]
    st.caption(f"Showing {len(view)} of {total_apps} applications")

    if view.empty:
        st.info("No applications match the current filters. Widen the selection to continue.")
    else:
        table_view = view[
            [
                "app_id",
                "app_name",
                "final_r",
                "ai_r",
                "confidence_pct",
                "active_users_90d",
                "avg_cpu_pct",
            ]
        ].copy()

        st.dataframe(
            table_view,
            width="stretch",
            hide_index=True,
            height=min(560, 44 * len(table_view) + 42),
            column_config={
                "app_id": st.column_config.TextColumn("ID", width="small"),
                "app_name": st.column_config.TextColumn("Application", width="medium"),
                "final_r": st.column_config.TextColumn("Final 7R", width="small"),
                "ai_r": st.column_config.TextColumn("AI 7R", width="small"),
                "confidence_pct": st.column_config.ProgressColumn(
                    "Confidence", min_value=0, max_value=100, format="%d%%"
                ),
                "active_users_90d": st.column_config.NumberColumn("90d users", format="%d"),
                "avg_cpu_pct": st.column_config.NumberColumn("CPU %", format="%d%%"),
            },
        )

        st.markdown('<div class="section-head" style="margin-top:18px;">Deep-dive cards</div>',
                    unsafe_allow_html=True)
        st.caption("Open a card to see the reasoning, risks, alternatives and override control.")

        epoch = st.session_state.get("override_epoch", 0)

        for _, item in view.iterrows():
            meta = r_meta(item["final_r"])
            override_suffix = " · overridden" if item["overridden"] else ""
            title = (
                f"{meta['icon']} {item['app_id']} · {item['app_name']} — "
                f"{item['final_r']} ({item['confidence_pct']}%){override_suffix}"
            )
            with st.expander(title, expanded=False):
                engine = item["mode"]
                engine_text, engine_bg, engine_fg = ENGINE_LABELS.get(
                    engine, ("Smart Demo", "#f1f5f9", "#475569")
                )
                confidence = int(item["confidence_pct"])
                conf_color = "#059669" if confidence >= 90 else ("#d97706" if confidence >= 80 else "#dc2626")
                conf_bg = "#ecfdf5" if confidence >= 90 else ("#fffbeb" if confidence >= 80 else "#fef2f2")

                badge_markup = (
                    render_pill(item["final_r"])
                    + f'&nbsp;<span class="pill-mini" style="background:{engine_bg};color:{engine_fg};">'
                    f'● {esc(engine_text)}</span>'
                    + f'&nbsp;<span class="pill-mini" style="background:{conf_bg};color:{conf_color};">'
                    f'{confidence}% confidence</span>'
                )
                if item["overridden"]:
                    badge_markup += (
                        f'&nbsp;<span class="pill-mini" style="background:#fef3c7;color:#b45309;">'
                        f'Analyst override · AI said {esc(item["ai_r"])}</span>'
                    )

                st.markdown(badge_markup, unsafe_allow_html=True)

                facts = f"""
                <div class="fact-grid">
                  <div class="fact">
                    <div class="fact-label">Platform</div>
                    <div class="fact-value">{esc(item['os'])}<br>{esc(item['tech_stack'])}<br>{esc(item['database'])}</div>
                  </div>
                  <div class="fact">
                    <div class="fact-label">Operations</div>
                    <div class="fact-value">{esc(item['hosting_env'])}<br>{fmt_int(item['active_users_90d'])} active users<br>{fmt_pct(item['avg_cpu_pct'])} average CPU</div>
                  </div>
                  <div class="fact">
                    <div class="fact-label">Governance</div>
                    <div class="fact-value">{esc(item['compliance_notes'] or 'No special obligations')}<br>Effort: {esc(item['effort'])}<br>{esc(item['wave'])}</div>
                  </div>
                </div>
                """
                st.markdown(facts, unsafe_allow_html=True)

                reason_col, risk_col = st.columns([1.35, 1], gap="large")
                with reason_col:
                    st.markdown("##### 🧠 AI reasoning")
                    st.markdown(item["reasoning"])
                    if item["alternatives"]:
                        runner = ", ".join(
                            f"{alt['primary_r']} ({alt['score']})" for alt in item["alternatives"]
                        )
                        st.caption(f"Runner-up signals: {runner}")
                with risk_col:
                    st.markdown("##### ⚠️ Migration risks")
                    st.markdown(
                        "\n".join(f"- {risk}" for risk in item["risks"])
                        if item["risks"]
                        else "- No material risks were returned."
                    )

                if item["guardrail"]:
                    st.info(
                        "Hard guardrail applied: 0 active users and ≤2% average CPU forces a "
                        "Retire decision at 99% confidence."
                    )
                if item["error"]:
                    st.error(f"Live AI error - Smart Demo fallback used. Details: {item['error']}")

                st.markdown(
                    '<div style="font-size:.78rem;color:#64748b;margin:6px 0 2px;">'
                    f'<b>Business context:</b> {esc(item["business_context"])}</div>',
                    unsafe_allow_html=True,
                )

                override_key = f"override_{epoch}_{item['app_id']}"
                current_index = (
                    list(SEVEN_RS).index(item["final_r"]) + 1
                    if item["app_id"] in overrides
                    else 0
                )
                st.selectbox(
                    "Manual override",
                    [KEEP_AI] + list(SEVEN_RS),
                    index=current_index,
                    key=override_key,
                    on_change=apply_override,
                    args=(item["app_id"], override_key),
                    help="Record the analyst decision. It flows into the KPIs, chart and report.",
                )

# --------------------------------------------------------------------------- #
# Tab 3 - Export & method
# --------------------------------------------------------------------------- #

with tabs[2]:
    st.markdown(
        '<div class="section-head">Export the 7 Rs report</div>'
        '<div class="section-sub">One row per application with the AI recommendation, final '
        "decision, reasoning and migration risks - ready for a review board pack.</div>",
        unsafe_allow_html=True,
    )

    report = analysis.copy()
    report["decision_status"] = report["overridden"].map(
        {True: "Manual override", False: "AI recommendation"}
    )
    report["migration_risks"] = report["risks"].map(lambda risks: " | ".join(risks))
    report["confidence_pct"] = report["confidence_pct"].map(lambda value: f"{value}%")
    report = report[
        [
            "app_id",
            "app_name",
            "os",
            "tech_stack",
            "database",
            "hosting_env",
            "avg_cpu_pct",
            "active_users_90d",
            "compliance_notes",
            "business_context",
            "ai_r",
            "final_r",
            "confidence_pct",
            "decision_status",
            "reasoning",
            "migration_risks",
            "effort",
            "wave",
            "mode",
            "classified_at",
        ]
    ].rename(
        columns={
            "ai_r": "ai_primary_r",
            "final_r": "final_primary_r",
            "mode": "engine",
            "classified_at": "classified_at_utc",
        }
    )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    csv_bytes = report.to_csv(index=False).encode("utf-8-sig")

    download_col, note_col = st.columns([1, 2.1], gap="large")
    with download_col:
        st.download_button(
            "⬇️ Download 7 Rs Report (CSV)",
            data=csv_bytes,
            file_name=f"7rs_migration_report_{timestamp}.csv",
            mime="text/csv",
            type="primary",
            width="stretch",
        )
        st.caption(f"{len(report)} rows · UTF-8 with BOM (Excel-friendly)")
    with note_col:
        st.markdown(
            f"""
            <div class="panel" style="margin-bottom:0;">
              <div class="panel-title">Report contents</div>
              <div class="panel-sub">Everything needed to defend the decision.</div>
              <div style="font-size:.82rem;color:#334155;line-height:1.6;">
                Original discovery fields · AI recommendation · final analyst decision ·
                confidence · reasoning · migration risks · effort · wave · engine ·
                classification timestamp. <b>{override_count}</b> manual override(s) included.
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with st.expander("👀 Preview report rows", expanded=False):
        st.dataframe(
            report.head(8),
            width="stretch",
            hide_index=True,
            column_config={
                "reasoning": st.column_config.TextColumn("reasoning", width="large"),
                "migration_risks": st.column_config.TextColumn("migration_risks", width="large"),
            },
        )

    st.write("")
    st.markdown(
        '<div class="section-head">How the recommendation is produced</div>',
        unsafe_allow_html=True,
    )

    method_1, method_2, method_3 = st.columns(3, gap="medium")
    with method_1:
        st.markdown(
            """
            <div class="panel">
              <div class="panel-title">Smart Demo Mode</div>
              <div class="panel-sub">Default · no API key</div>
              <div style="font-size:.82rem;color:#334155;line-height:1.6;">
                Deterministic architectural rules score every application across all seven
                patterns using platform, runtime, database, utilisation, compliance and business
                intent. The highest-weighted pattern wins, the margin drives confidence, and the
                matched evidence is rendered as AI-style reasoning. Identical inputs always
                produce identical outputs - ideal for a reproducible stakeholder demo.
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with method_2:
        st.markdown(
            """
            <div class="panel">
              <div class="panel-title">Live Online AI</div>
              <div class="panel-sub">Optional · bring your own key</div>
              <div style="font-size:.82rem;color:#334155;line-height:1.6;">
                Each application is sent to an OpenAI- or Gemini-compatible chat endpoint with a
                strict JSON contract: <code>primary_r</code>, <code>confidence_score</code>,
                <code>reasoning</code>, <code>migration_risks</code>. Responses are validated and
                normalised before display. API failures fall back to Smart Demo so the demo never
                breaks, and the failure is labelled on the affected card.
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with method_3:
        st.markdown(
            """
            <div class="panel">
              <div class="panel-title">Hard guardrail</div>
              <div class="panel-sub">Applied before every engine</div>
              <div style="font-size:.82rem;color:#334155;line-height:1.6;">
                If <code>active_users_90d == 0</code> and <code>avg_cpu_pct &lt;= 2</code>, the
                application is automatically classified <b>Retire</b> with <b>99% confidence</b>.
                The rule wins in both Smart Demo and Live AI mode, so a zero-utilisation workload
                can never be recommended for a paid cloud move.
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")
    definition_rows = [
        {
            "Pattern": f"{R_META[r]['icon']} {r}",
            "What it means": R_META[r]["definition"],
            "Typical effort": R_META[r]["effort"],
            "Suggested wave": R_META[r]["wave"],
        }
        for r in SEVEN_RS
    ]
    with st.expander("📚 The 7 Rs reference", expanded=False):
        st.dataframe(
            pd.DataFrame(definition_rows),
            width="stretch",
            hide_index=True,
        )

    with st.expander("🧾 Discovery CSV schema", expanded=False):
        schema_rows = [
            ("app_id", "Unique application identifier", "APP-001"),
            ("app_name", "Business-facing application name", "Legacy HR Portal"),
            ("os", "Operating system and version", "Windows Server 2019"),
            ("tech_stack", "Runtime / framework / language", "Java 11/Tomcat"),
            ("database", "Database engine and version", "Oracle 19c"),
            ("hosting_env", "Current hosting platform", "VMware VM"),
            ("avg_cpu_pct", "Average CPU utilisation (%)", "42"),
            ("active_users_90d", "Active users in the last 90 days", "320"),
            ("compliance_notes", "Regulatory scope, or None", "PCI-DSS"),
            ("business_context", "Business intent and constraints", "Stable app; cut Oracle licence costs"),
        ]
        st.dataframe(
            pd.DataFrame(schema_rows, columns=["Column", "Description", "Example"]),
            width="stretch",
            hide_index=True,
        )
        st.caption(
            "Required minimum: app_id, app_name, avg_cpu_pct, active_users_90d. "
            "Missing optional columns are defaulted and flagged after upload."
        )

    with st.expander("🚀 Share this demo with stakeholders", expanded=False):
        st.markdown(
            """
            1. Push this folder to a GitHub repository (do **not** commit an API key).
            2. Go to **share.streamlit.io**, choose *New app*, and point it at `app.py`.
            3. Streamlit Community Cloud installs `requirements.txt` and gives you a public URL.
            4. Keep **Smart Demo Mode** as the default so viewers need no API key. Live AI stays
               opt-in with each viewer's own key.

            The app is stateless: uploads and overrides live only in the browser session, never
            on the server. For an air-gapped or corporate-network demo, run
            `streamlit run app.py --server.port 8501` locally and share via your usual tunnel.
            """
        )

# --------------------------------------------------------------------------- #
# Footer
# --------------------------------------------------------------------------- #

st.markdown(
    f"""
    <div class="footer-note">
      <span>AI Cloud Migration Discovery &amp; 7 Rs Advisor · demo dataset is fictional</span>
      <span>{esc(source_label)} · {total_apps} applications · generated {datetime.now():%d %b %Y, %H:%M}</span>
    </div>
    """,
    unsafe_allow_html=True,
)
