"""
components.py - Reusable dashboard sections (header, cards, panels, alerts, history).

These functions only DISPLAY information they are given. Button actions are passed
in as callback functions, so this file never touches sensors, baselines or files.
"""

import inspect
from datetime import datetime
from typing import Callable, List, Optional

import streamlit as st

import config
from core.baseline import Baseline
from core.change_detection import Alert
from core.question_manager import ActiveQuestion, QuestionRecord
from providers.sensor_interface import SensorReading

CSS = """
<style>
.block-container {padding-top: 3.75rem; padding-bottom: 3rem; max-width: 1440px;}
[data-testid="stMainBlockContainer"] > div[data-testid="stVerticalBlock"] {gap: 1.45rem;}
p.pg-title {font-size: 40px !important; line-height: 1.15 !important; font-weight: 750; letter-spacing: -0.6px; margin: 0; color: #20313D;}
.pg-desc {color: #607482; margin: 0.35rem 0 1rem 0; font-size: 1rem; line-height: 1.55;}
.pill {display: inline-block; padding: 0.22rem 0.75rem; border-radius: 999px; font-size: 0.78rem;
       font-weight: 600; margin-right: 0.5rem; border: 1px solid transparent; letter-spacing: .4px;}
.pill-sim {background: #FFF4DC; color: #8A5A10; border-color: #EAD19B;}
.pill-live {background: #E4F4EF; color: #176B55; border-color: #B5DDCE;}
.pill-ok {background: #E5F3F1; color: #176B67; border-color: #B9DEDA;}
.pill-rec {background: #FCEAEC; color: #A63F4B; border-color: #EBC2C7;}
.pill-err {background: #FCEAEC; color: #A63F4B; border-color: #EBC2C7;}
.pill-muted {background: #EEF2F4; color: #627481; border-color: #D7E0E5;}
.section-title {font-size: 1.12rem; font-weight: 700; color: #20313D; margin: 1.2rem 0 .8rem 0;
                padding: .2rem 0 .2rem .75rem; border-left: 3px solid #168A83;}
.sensor-card {background: #FFFFFF; border: 1px solid #DCE5E9; border-top: 3px solid var(--accent);
              border-radius: 14px; padding: 1.1rem 1.2rem; min-height: 132px;
              box-shadow: 0 3px 12px rgba(32,49,61,.045);}
.sensor-label {color: #607482; font-size: .82rem; text-transform: uppercase; letter-spacing: .8px; font-weight: 700;}
.sensor-value {color: #20313D; font-size: 2.3rem; font-weight: 750; line-height: 1.2; margin: .3rem 0;}
.sensor-unit {color: #607482; font-size: .95rem; font-weight: 500;}
.sensor-sub {color: #607482; font-size: .82rem;}
.delta-ok {color: #607482;} .delta-alert {color: #A16D19; font-weight: 700;}
.sim-tag {color: #8A5A10; font-size: .66rem; font-weight: 700; letter-spacing: 1px; margin-top: .4rem;}
.rec-banner {display: flex; align-items: center; gap: .8rem; background: #FCEAEC;
             border: 1px solid #EBC2C7; border-radius: 12px; padding: .8rem 1rem; color: #873B46;}
.idle-banner {display: flex; align-items: center; gap: .8rem; background: #EAF2F3; border: 1px solid #D6E4E6;
              border-radius: 12px; padding: .8rem 1rem; color: #536B78;}
.rec-dot {width: 11px; height: 11px; border-radius: 50%; background: #C94F5D; animation: pulse 1.2s infinite;}
@keyframes pulse {0% {opacity: 1;} 50% {opacity: .25;} 100% {opacity: 1;}}
.alert-item {background: #FFFFFF; border: 1px solid #DCE5E9; border-left: 4px solid var(--c);
             border-radius: 10px; padding: .75rem 1rem; margin-bottom: .65rem;}
.alert-title {color: #20313D; font-weight: 700;}
.alert-detail {color: #607482; font-size: .85rem;}
.value-box {background: #F7FAFB; border: 1px solid #DCE5E9; border-radius: 10px; padding: .7rem .85rem;}
.value-box .k {color: #607482; font-size: .75rem; text-transform: uppercase; letter-spacing: .6px;}
.value-box .v {color: #20313D; font-size: 1.1rem; font-weight: 700;}
.disclaimer {color: #607482; font-size: .82rem; line-height: 1.55; margin-top: 2rem; border-top: 1px solid #DCE5E9; padding-top: 1rem;}
</style>
"""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def stretch(function) -> dict:
    """Keyword argument that makes a Streamlit element fill its container (works on old and new Streamlit)."""
    parameters = inspect.signature(function).parameters
    return {"width": "stretch"} if "width" in parameters else {"use_container_width": True}


def format_value(sensor_key: str, value: float) -> str:
    return f"{value:.{config.SENSORS[sensor_key]['decimals']}f}"


def format_delta(value: float, decimals: int) -> str:
    """Signed difference such as +2.5 or -3, without a confusing '-0.0'."""
    text = f"{value:+.{decimals}f}"
    return text[1:] if float(text) == 0 else text


def format_time(value: Optional[datetime]) -> str:
    return value.strftime("%H:%M:%S") if value else "—"


def format_duration(seconds: Optional[float]) -> str:
    if seconds is None:
        return "—"
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes:02d}:{secs:02d}"


def inject_styles() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def section_title(text: str) -> None:
    st.markdown(f'<div class="section-title">{text}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# A. Header
# ---------------------------------------------------------------------------
def render_header(mode_name: str, is_simulated: bool, status_text: str, status_kind: str) -> None:
    mode_class = "pill-sim" if is_simulated else "pill-live"
    st.markdown(
        f'<p class="pg-title">{config.APP_TITLE}</p>'
        f'<p class="pg-desc">{config.APP_DESCRIPTION}</p>'
        f'<span class="pill {mode_class}">MODE: {mode_name.upper()}</span>'
        f'<span class="pill pill-{status_kind}">STATUS: {status_text.upper()}</span>',
        unsafe_allow_html=True,
    )
    if is_simulated:
        st.info("All sensor readings shown here are **simulated**. No Arduino or physical sensors are connected.", icon="🧪")


# ---------------------------------------------------------------------------
# B. Live sensor cards
# ---------------------------------------------------------------------------
def render_sensor_cards(latest: Optional[SensorReading], baseline: Optional[Baseline], is_simulated: bool) -> None:
    columns = st.columns(4)
    for column, key in zip(columns, config.SENSOR_KEYS):
        meta = config.SENSORS[key]
        value_text = format_value(key, latest.value(key)) if latest else "--"

        if baseline and latest:
            difference = latest.value(key) - baseline.values[key]
            css = "delta-alert" if abs(difference) >= config.ALERT_THRESHOLDS[key] else "delta-ok"
            arrow = "▲" if difference > 0 else "▼" if difference < 0 else "•"
            sub = (f'Baseline {format_value(key, baseline.values[key])} · '
                   f'<span class="{css}">{arrow} {format_delta(difference, meta["decimals"])}</span>')
        else:
            sub = "Baseline not set"
        tag = '<div class="sim-tag">SIMULATED</div>' if is_simulated else ""
        column.markdown(
            f'<div class="sensor-card" style="--accent:{meta["color"]}">'
            f'<div class="sensor-label">{meta["label"]}</div>'
            f'<div class="sensor-value">{value_text}<span class="sensor-unit"> {meta["unit"]}</span></div>'
            f'<div class="sensor-sub">{sub}</div>{tag}</div>',
            unsafe_allow_html=True,
        )


# ---------------------------------------------------------------------------
# D. Baseline panel
# ---------------------------------------------------------------------------
def render_baseline_panel(baseline: Optional[Baseline], locked: bool, on_set: Callable, on_clear: Callable) -> None:
    with st.container(border=True):
        st.markdown("**Baseline**")
        if baseline:
            st.markdown(f'<span class="pill pill-ok">BASELINE SET</span> '
                        f'<span class="alert-detail">at {format_time(baseline.recorded_at)} · '
                        f'average of {baseline.sample_count} readings</span>', unsafe_allow_html=True)
            boxes = st.columns(2) + st.columns(2)
            for box, key in zip(boxes, config.SENSOR_KEYS):
                meta = config.SENSORS[key]
                box.markdown(f'<div class="value-box"><div class="k">{meta["label"]}</div>'
                             f'<div class="v">{format_value(key, baseline.values[key])} '
                             f'<span class="alert-detail">{meta["unit"]}</span></div></div>', unsafe_allow_html=True)
        else:
            st.markdown('<span class="pill pill-muted">NO BASELINE SET</span> '
                        '<span class="alert-detail">Ask the person to rest, then press Set Baseline.</span>',
                        unsafe_allow_html=True)

        left, right = st.columns(2)
        left.button("Replace Baseline" if baseline else "Set Baseline", on_click=on_set, disabled=locked,
                    type="primary", key="btn_set_baseline", **stretch(st.button))
        right.button("Reset Baseline", on_click=on_clear, disabled=locked or baseline is None,
                     key="btn_clear_baseline", **stretch(st.button))
        if locked:
            st.caption("Baseline is locked while a question is recording.")


# ---------------------------------------------------------------------------
# E. Question control panel
# ---------------------------------------------------------------------------
def render_question_panel(active: Optional[ActiveQuestion], baseline_is_set: bool,
                          on_start: Callable, on_stop: Callable) -> None:
    with st.container(border=True):
        st.markdown("**Question Control**")
        if active:
            st.markdown(f'<span class="pill pill-rec">RECORDING {active.question_id}</span> '
                        f'<span class="alert-detail">started at {format_time(active.start_time)}</span>',
                        unsafe_allow_html=True)
        else:
            st.markdown('<span class="pill pill-muted">NO QUESTION RUNNING</span> '
                        '<span class="alert-detail">Press Start Question when the question is asked.</span>',
                        unsafe_allow_html=True)

        left, right = st.columns(2)
        left.button("Start Question", on_click=on_start,
                    disabled=active is not None or not baseline_is_set, type="primary",
                    key="btn_start_question", **stretch(st.button))
        right.button("Stop Question", on_click=on_stop, disabled=active is None,
                     key="btn_stop_question", **stretch(st.button))
        if not baseline_is_set and active is None:
            st.caption("Set a baseline before starting a question.")


def render_recording_banner(active: Optional[ActiveQuestion], now: datetime) -> None:
    """Live banner with the running duration (lives inside the auto-refreshing part of the page)."""
    if active:
        st.markdown(
            f'<div class="rec-banner"><div class="rec-dot"></div>'
            f'<div><b>Recording {active.question_id}</b> · started {format_time(active.start_time)} · '
            f'duration <b>{format_duration(active.duration_seconds(now))}</b> · '
            f'{len(active.readings)} readings</div></div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="idle-banner">Live monitoring is running. No question is being recorded.</div>',
                    unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# F. Alerts
# ---------------------------------------------------------------------------
def _alert_html(alert: Alert) -> str:
    colour = "#C94F5D" if alert.direction == "increase" else "#527FA8"
    arrow = "▲" if alert.direction == "increase" else "▼"
    decimals = config.SENSORS[alert.sensor_key]["decimals"]
    return (
        f'<div class="alert-item" style="--c:{colour}">'
        f'<div class="alert-title">{arrow} {alert.message}</div>'
        f'<div class="alert-detail">Current {alert.current_value:.{decimals}f} {alert.unit} · '
        f'Baseline {alert.baseline_value:.{decimals}f} {alert.unit} · '
        f'Change {format_delta(alert.difference, decimals)} · {format_time(alert.timestamp)}</div></div>'
    )


def render_alerts(active: Optional[ActiveQuestion], baseline_is_set: bool) -> None:
    if active is None:
        st.markdown('<div class="idle-banner">Question alerts are inactive - they only run while a question is recording.</div>',
                    unsafe_allow_html=True)
        return

    if not baseline_is_set:
        st.warning("No baseline is set, so changes cannot be detected. Stop the question, set a baseline, and try again.")
    elif not active.alerts:
        st.success("No significant changes detected.")
    else:
        recent = list(reversed(active.alerts))[: config.MAX_ALERTS_DISPLAYED]
        st.markdown("".join(_alert_html(a) for a in recent), unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# G. Recorded questions
# ---------------------------------------------------------------------------
def render_history(history: List[QuestionRecord]) -> None:
    if not history:
        st.info("No questions recorded yet. Start and stop a question to create the first recording.")
        return

    widths = [0.9, 1.1, 1.1, 1, 0.9, 0.9, 1.1, 1.3]
    headers = ["Question", "Start", "End", "Duration", "Readings", "Alerts", "Status", "CSV"]
    for column, title in zip(st.columns(widths), headers):
        column.markdown(f'<span class="alert-detail"><b>{title.upper()}</b></span>', unsafe_allow_html=True)

    for record in reversed(history):       # newest first
        cells = st.columns(widths)
        cells[0].markdown(f"**{record.question_id}**")
        cells[1].write(format_time(record.start_time))
        cells[2].write(format_time(record.end_time))
        cells[3].write(format_duration(record.duration_seconds))
        cells[4].write(str(record.sample_count))
        cells[5].write("—" if record.alert_count is None else str(record.alert_count))
        cells[6].write(record.status)
        if record.file_path and record.file_path.exists():
            cells[7].download_button("Download", data=record.file_path.read_bytes(), file_name=record.file_path.name,
                                     mime="text/csv", key=f"dl_{record.question_id}", **stretch(st.download_button))
        else:
            cells[7].write("—")

        alert_count = str(record.alert_count) if record.alert_count is not None else "—"
        with st.expander(f"Alerts for {record.question_id} ({alert_count})"):
            if record.alerts is None:
                st.info("Alert data not available for this recording.")
                continue

            if record.baseline_values is None:
                st.caption("No baseline was set.")
            else:
                st.markdown("**Baseline values used**")
                baseline_columns = st.columns(len(config.SENSOR_KEYS))
                for column, key in zip(baseline_columns, config.SENSOR_KEYS):
                    meta = config.SENSORS[key]
                    column.markdown(
                        f'<div class="value-box"><div class="k">{meta["label"]}</div>'
                        f'<div class="v">{format_value(key, record.baseline_values[key])} '
                        f'<span class="alert-detail">{meta["unit"]}</span></div></div>',
                        unsafe_allow_html=True,
                    )

            st.markdown('<div style="height: 1rem;"></div>', unsafe_allow_html=True)
            if record.alerts:
                st.markdown("".join(_alert_html(alert) for alert in reversed(record.alerts)),
                            unsafe_allow_html=True)
            else:
                st.info("No significant changes were detected.")


def render_disclaimer() -> None:
    st.markdown(
        '<div class="disclaimer">A polygraph is a supporting investigative tool. Changes in heart rate, skin conductivity, '
        'breathing or movement are not proof that someone is lying - they can have many other causes, such as nervousness, '
        'movement or health conditions. This software highlights changes compared with a baseline and does not judge truthfulness.</div>',
        unsafe_allow_html=True)
