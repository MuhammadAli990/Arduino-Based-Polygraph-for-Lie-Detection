"""
app.py - Main entry point.   Start with:   streamlit run app.py

This file only connects the pieces together:
    provider (simulation or Arduino)  ->  live buffer  ->  baseline / alerts / question recording
and hands the results to the dashboard components for display.
It does not contain any sensor-specific code.
"""

from collections import deque
from datetime import timedelta

import streamlit as st

import config
from core.baseline import BaselineError, BaselineManager
from core.change_detection import ChangeDetector
from core.data_recorder import DataRecorder
from core.question_manager import QuestionManager, QuestionStateError
from dashboard import charts, components
from providers import SensorProviderError, create_provider
from providers.sensor_interface import current_timestamp

st.set_page_config(page_title="Polygraph Monitoring System", page_icon="📈", layout="wide")


# ---------------------------------------------------------------------------
# Application state (one per browser session)
# ---------------------------------------------------------------------------
class AppState:
    def __init__(self):
        self.provider, self.provider_warning = create_provider()
        self.buffer = deque(maxlen=config.BUFFER_MAX_SAMPLES)     # recent readings for cards/charts
        self.baseline = BaselineManager(**config.BASELINE_SETTINGS)
        self.detector = ChangeDetector(config.ALERT_THRESHOLDS, **config.ALERT_SETTINGS)
        self.questions = QuestionManager(DataRecorder(config.RECORDINGS_DIR))
        self.provider_error = None       # text of the latest sensor error, if any
        self.notice = None               # (kind, message) shown once after a button press


def get_state() -> AppState:
    if "state" not in st.session_state:
        st.session_state["state"] = AppState()
    return st.session_state["state"]


# ---------------------------------------------------------------------------
# Button actions (callbacks)
# ---------------------------------------------------------------------------
def on_set_baseline():
    state = get_state()
    try:
        baseline = state.baseline.set_from_readings(list(state.buffer))
        state.notice = ("success", f"Baseline saved from {baseline.sample_count} readings.")
    except BaselineError as error:
        state.notice = ("error", str(error))


def on_clear_baseline():
    state = get_state()
    state.baseline.clear()
    state.notice = ("info", "Baseline cleared.")


def on_start_question():
    state = get_state()
    try:
        latest = state.buffer[-1] if state.buffer else None
        question_id = state.questions.start_question(current_timestamp(), first_reading=latest)
    except QuestionStateError as error:
        state.notice = ("error", str(error))
        return
    state.detector.reset()
    state.provider.on_question_started(question_id)


def on_stop_question():
    state = get_state()
    try:
        record = state.questions.stop_question(
            current_timestamp(),
            baseline=state.baseline.get(),
            thresholds=config.ALERT_THRESHOLDS,
        )
    except QuestionStateError as error:
        state.notice = ("error", str(error))
        return
    state.detector.reset()
    state.provider.on_question_stopped()
    if record.status == "Saved":
        if record.alert_save_error:
            file_name = record.file_path.name if record.file_path else "recording"
            state.notice = (
                "warning",
                f"{record.question_id} saved to {file_name} ({record.sample_count} readings), "
                f"but alert data could not be saved: {record.alert_save_error}",
            )
        else:
            state.notice = ("success", f"{record.question_id} saved to {record.file_path.name} ({record.sample_count} readings).")
    else:
        state.notice = ("error", f"{record.question_id}: {record.status}")


def on_reset_session():
    state = get_state()
    if state.questions.is_active:
        state.notice = ("error", "Stop the running question before resetting the session.")
        return
    state.baseline.clear()
    state.buffer.clear()
    state.detector.reset()
    state.notice = ("info", "Session reset. Saved recordings and alert history were kept.")


# ---------------------------------------------------------------------------
# Reading new sensor data
# ---------------------------------------------------------------------------
def poll_sensors(state: AppState) -> None:
    """Fetch new readings from the provider and feed them to the buffer, recorder and detector."""
    try:
        new_readings = state.provider.get_new_readings()
        state.provider_error = None
    except SensorProviderError as error:
        state.provider_error = str(error)
        return

    for reading in new_readings:
        state.buffer.append(reading)
        if state.questions.is_active:                       # alerts and recording ONLY during a question
            state.questions.add_reading(reading)
            if state.baseline.is_set:
                for alert in state.detector.check(reading, state.baseline.get().values):
                    state.questions.add_alert(alert)


# ---------------------------------------------------------------------------
# The auto-refreshing part of the page
# ---------------------------------------------------------------------------
@st.fragment(run_every=config.REFRESH_INTERVAL_SECONDS)
def live_monitor():
    state = get_state()
    poll_sensors(state)
    active = state.questions.active
    baseline = state.baseline.get()
    latest = state.buffer[-1] if state.buffer else None

    components.render_recording_banner(active, current_timestamp())
    if state.provider_error:
        st.error(f"Sensor problem: {state.provider_error}")

    components.section_title("Live Sensor Readings")
    components.render_sensor_cards(latest, baseline, state.provider.is_simulated)

    components.section_title("Live Sensor Charts")
    if state.buffer:
        window_start = state.buffer[-1].timestamp - timedelta(seconds=config.CHART_WINDOW_SECONDS)
        frame = charts.readings_to_dataframe([r for r in state.buffer if r.timestamp >= window_start])
    else:
        frame = charts.readings_to_dataframe([])
    grid = st.columns(2)
    for index, key in enumerate(config.SENSOR_KEYS):
        figure = charts.build_sensor_chart(
            key, frame,
            baseline_value=baseline.values[key] if baseline else None,
            question_start=active.start_time if active else None,
        )
        grid[index % 2].plotly_chart(figure, key=f"chart_{key}", config={"displayModeBar": False},
                                     **components.stretch(st.plotly_chart))

    components.section_title("Alerts")
    components.render_alerts(active, state.baseline.is_set)


# ---------------------------------------------------------------------------
# Page layout
# ---------------------------------------------------------------------------
def main():
    state = get_state()
    components.inject_styles()

    with st.sidebar:
        st.header("Session")
        st.button("Reset Session", on_click=on_reset_session, key="btn_reset_session",
                  **components.stretch(st.button))
        st.caption("Clears the baseline, live charts and active alerts. Saved recordings and alert history are kept.")
        st.header("Alert thresholds")
        st.caption("Alert when a reading differs from baseline by at least:")
        for key in config.SENSOR_KEYS:
            meta = config.SENSORS[key]
            st.write(f"**{meta['label']}**: {config.ALERT_THRESHOLDS[key]} {meta['unit']}")
        st.caption("Change these in config.py")

    # Header
    if state.provider_error:
        status_text, status_kind = "Sensor error", "err"
    elif state.questions.is_active:
        status_text, status_kind = f"Recording {state.questions.active.question_id}", "rec"
    else:
        status_text, status_kind = "Monitoring", "ok"
    components.render_header(state.provider.mode_name, state.provider.is_simulated, status_text, status_kind)
    if state.provider_warning:
        st.warning(state.provider_warning)

    if state.notice:
        kind, message = state.notice
        state.notice = None
        getattr(st, kind)(message)

    # Baseline + question controls
    left, right = st.columns(2)
    with left:
        components.render_baseline_panel(state.baseline.get(), state.questions.is_active,
                                         on_set_baseline, on_clear_baseline)
    with right:
        components.render_question_panel(state.questions.active, state.baseline.is_set,
                                         on_start_question, on_stop_question)

    live_monitor()

    components.section_title("Recorded Questions")
    components.render_history(state.questions.history)
    components.render_disclaimer()


main()
