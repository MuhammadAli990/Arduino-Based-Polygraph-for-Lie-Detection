"""
Simple self-checks for the core logic (no Streamlit, no hardware needed).

Run from the project folder:   python tests/test_core.py
"""

import json
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

import config
from core.baseline import BaselineError, BaselineManager
from core.change_detection import ChangeDetector
from core.data_recorder import CSV_COLUMNS, DataRecorder, RecordingError, format_timestamp
from core.question_manager import QuestionManager, QuestionStateError
from providers.arduino_provider import ArduinoProvider
from providers.simulation_provider import SimulationProvider


class FakeClock:
    """A clock we can move forward manually, so tests run instantly."""
    def __init__(self):
        self.now = datetime(2026, 1, 1, 12, 0, 0)
    def __call__(self):
        return self.now
    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


def run_seconds(provider, clock, seconds):
    readings = []
    for _ in range(int(seconds)):
        clock.advance(1)
        readings.extend(provider.get_new_readings())
    return readings


def test_same_data_format():
    sim = SimulationProvider(clock=FakeClock())
    sim_reading = sim.generate_reading(datetime.now())
    arduino_reading = ArduinoProvider.parse_line("72.4,4.15,15.2,0.06")
    assert sim_reading.to_dict().keys() == arduino_reading.to_dict().keys()
    assert ArduinoProvider.parse_line("garbage") is None
    assert ArduinoProvider.parse_line("# comment") is None
    print("ok  simulation and Arduino readings share one format")


def test_simulation_is_smooth_and_stable():
    clock = FakeClock()
    sim = SimulationProvider(settings={**config.SIMULATION_SETTINGS, "random_seed": 1}, clock=clock)
    sim.start()
    readings = run_seconds(sim, clock, 120)
    assert len(readings) == 240, len(readings)
    hr = [r.heart_rate for r in readings]
    assert 60 < min(hr) and max(hr) < 85, (min(hr), max(hr))
    biggest_jump = max(abs(a - b) for a, b in zip(hr, hr[1:]))
    assert biggest_jump < 3, biggest_jump
    print(f"ok  resting simulation is stable (HR {min(hr):.1f}-{max(hr):.1f}, max step {biggest_jump:.2f})")


def test_response_mix_and_recovery():
    clock = FakeClock()
    sim = SimulationProvider(settings={**config.SIMULATION_SETTINGS, "random_seed": 7}, clock=clock)
    sim.start()
    sizes = []
    for _ in range(200):
        sim.on_question_started("Q")
        sizes.append(len(sim.last_response))
    none, single, multi = sizes.count(0), sizes.count(1), sum(1 for s in sizes if s >= 2)
    assert none > 40 and single > 40 and multi > 25, (none, single, multi)
    print(f"ok  question responses vary (none={none}, one sensor={single}, several={multi})")

    # A forced heart-rate rise must recover gradually, not instantly.
    sim = SimulationProvider(settings={**config.SIMULATION_SETTINGS, "random_seed": 3}, clock=(clock := FakeClock()))
    sim.start()
    run_seconds(sim, clock, 20)
    sim.trigger_response({"heart_rate": 15.0})
    series = [r.heart_rate for r in run_seconds(sim, clock, 60)]
    peak, last = max(series), series[-1]
    assert peak > 82 and last < peak - 8, (peak, last)
    drops = [a - b for a, b in zip(series, series[1:])]
    assert max(drops) < 3, max(drops)    # no sudden fall back
    print(f"ok  reaction rises to {peak:.1f} BPM and recovers gradually to {last:.1f}")


def test_full_question_flow():
    with tempfile.TemporaryDirectory() as folder:
        clock = FakeClock()
        sim = SimulationProvider(settings={**config.SIMULATION_SETTINGS, "random_seed": 5}, clock=clock)
        sim.start()
        manager = QuestionManager(DataRecorder(folder))
        detector = ChangeDetector(config.ALERT_THRESHOLDS, **config.ALERT_SETTINGS)
        baseline = BaselineManager(**config.BASELINE_SETTINGS)

        try:
            baseline.set_from_readings([])
            raise AssertionError("empty baseline should fail")
        except BaselineError:
            pass

        buffer = run_seconds(sim, clock, 30)
        b = baseline.set_from_readings(buffer)
        assert baseline.is_set and abs(b.values["heart_rate"] - 72) < 4

        # Readings outside a question must never create alerts or recorded rows.
        assert not manager.is_active

        qid = manager.start_question(clock(), first_reading=buffer[-1])
        try:
            manager.start_question(clock())
            raise AssertionError("second start should fail")
        except QuestionStateError:
            pass
        detector.reset()
        sim.trigger_response({"heart_rate": 18.0, "gsr": 2.0})
        for _ in range(30):
            for reading in run_seconds(sim, clock, 1):
                manager.add_reading(reading)
                for alert in detector.check(reading, baseline.get().values):
                    manager.add_alert(alert)
        record = manager.stop_question(clock(), baseline=b, thresholds=config.ALERT_THRESHOLDS)
        try:
            manager.stop_question(clock(), baseline=b, thresholds=config.ALERT_THRESHOLDS)
            raise AssertionError("second stop should fail")
        except QuestionStateError:
            pass

        alerts = record.alerts
        assert alerts is not None
        assert {a.sensor_key for a in alerts} == {"heart_rate", "gsr"}, alerts
        assert all(a.direction == "increase" for a in alerts)
        assert len(alerts) <= 4, f"alert spam: {len(alerts)}"   # one per sensor expected
        assert qid == "Q001" and record.status == "Saved" and record.file_path.name == "question_001.csv"

        alert_path = DataRecorder(folder).alerts_path_for(1)
        assert alert_path.exists()
        alert_data = json.loads(alert_path.read_text(encoding="utf-8"))
        assert alert_data["question_id"] == "Q001"
        assert alert_data["baseline"] == {
            "recorded_at": format_timestamp(b.recorded_at),
            "values": b.values,
        }
        assert alert_data["thresholds"] == config.ALERT_THRESHOLDS
        assert len(alert_data["alerts"]) == len(alerts)
        for saved_alert, alert in zip(alert_data["alerts"], alerts):
            assert saved_alert == {
                "timestamp": format_timestamp(alert.timestamp),
                "sensor_key": alert.sensor_key,
                "sensor_label": alert.sensor_label,
                "unit": alert.unit,
                "direction": alert.direction,
                "current_value": alert.current_value,
                "baseline_value": alert.baseline_value,
                "difference": alert.difference,
            }

        df = pd.read_csv(record.file_path)
        assert list(df.columns) == CSV_COLUMNS
        assert (df["question_id"] == "Q001").all() and len(df) == record.sample_count > 50
        assert pd.to_datetime(df["timestamp"]).is_monotonic_increasing

        # Next question gets a new number; a new manager sees the saved history.
        assert manager.start_question(clock()) == "Q002"
        loaded = QuestionManager(DataRecorder(folder)).history[0]
        assert loaded.question_id == "Q001"
        assert loaded.alert_count == len(alerts)
        assert loaded.alerts == alerts
        assert loaded.baseline_values == b.values
        print(f"ok  question flow, {len(alerts)} alerts (no spam), CSV saved with {len(df)} timestamped rows")


def test_empty_missing_and_corrupted_alert_files():
    with tempfile.TemporaryDirectory() as folder:
        recorder = DataRecorder(folder)
        manager = QuestionManager(recorder)
        manager.start_question(datetime(2026, 1, 1, 12, 0, 0))
        record = manager.stop_question(
            datetime(2026, 1, 1, 12, 0, 5),
            baseline=None,
            thresholds=config.ALERT_THRESHOLDS,
        )

        assert record.alert_count == 0 and record.alerts == []
        assert recorder.alerts_path_for(1).exists()
        saved = QuestionManager(DataRecorder(folder)).history[0]
        assert saved.alert_count == 0 and saved.alerts == []
        assert saved.baseline_values is None

        alerts_path = recorder.alerts_path_for(1)
        alerts_path.unlink()
        missing = QuestionManager(DataRecorder(folder)).history[0]
        assert missing.alert_count is None and missing.alerts is None

        alerts_path.write_text("{invalid json", encoding="utf-8")
        corrupted = QuestionManager(DataRecorder(folder)).history[0]
        assert corrupted.alert_count is None and corrupted.alerts is None
        print("ok  empty, missing and corrupted alert files load safely")


def test_alert_save_failure_keeps_question_history():
    with tempfile.TemporaryDirectory() as folder:
        recorder = DataRecorder(folder)
        manager = QuestionManager(recorder)
        manager.start_question(datetime(2026, 1, 1, 12, 0, 0))

        with patch.object(recorder, "save_alerts", side_effect=RecordingError("disk unavailable")):
            record = manager.stop_question(
                datetime(2026, 1, 1, 12, 0, 5),
                baseline=None,
                thresholds=config.ALERT_THRESHOLDS,
            )

        assert record.status == "Saved"
        assert record.alert_save_error is not None
        assert manager.history == [record]
        print("ok  alert save failures preserve the question and CSV status")


if __name__ == "__main__":
    test_same_data_format()
    test_simulation_is_smooth_and_stable()
    test_response_mix_and_recovery()
    test_full_question_flow()
    test_empty_missing_and_corrupted_alert_files()
    test_alert_save_failure_keeps_question_history()
    print("\nAll checks passed.")
