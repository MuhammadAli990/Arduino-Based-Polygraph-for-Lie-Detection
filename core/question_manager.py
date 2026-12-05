"""
question_manager.py - Controls starting and stopping questions.

A question is "recording" between Start and Stop. While recording, every new
reading (and every alert) is attached to it. On Stop, the readings are saved
to CSV, alerts are saved to JSON and a QuestionRecord is added to the history.

The `label` field is already supported so question names/text can be added
later without changing this structure.
"""

import math
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import config
from core.baseline import Baseline
from core.change_detection import Alert
from core.data_recorder import DataRecorder, RecordingError
from providers.sensor_interface import SensorReading


class QuestionStateError(Exception):
    """Raised for invalid operations, e.g. starting a question while one is running."""


def make_question_id(number: int) -> str:
    return f"Q{number:03d}"


@dataclass
class QuestionRecord:
    """A finished question (shown in the history table)."""
    question_id: str
    number: int
    label: str
    start_time: Optional[datetime]
    end_time: Optional[datetime]
    sample_count: int
    alert_count: Optional[int]       # None for recordings loaded from earlier sessions
    status: str                      # "Saved", "Save failed", ...
    file_path: Optional[Path]
    alerts: Optional[List[Alert]] = None
    baseline_values: Optional[Dict[str, float]] = None
    alert_save_error: Optional[str] = None

    @property
    def duration_seconds(self) -> Optional[float]:
        if self.start_time and self.end_time:
            return (self.end_time - self.start_time).total_seconds()
        return None


@dataclass
class ActiveQuestion:
    """The question that is currently being recorded."""
    question_id: str
    number: int
    label: str
    start_time: datetime
    readings: List[SensorReading] = field(default_factory=list)
    alerts: List[Alert] = field(default_factory=list)

    def duration_seconds(self, now: datetime) -> float:
        return (now - self.start_time).total_seconds()


class QuestionManager:
    def __init__(self, recorder: DataRecorder):
        self.recorder = recorder
        self.active: Optional[ActiveQuestion] = None
        self.history: List[QuestionRecord] = []
        self._load_existing_recordings()

    @property
    def is_active(self) -> bool:
        return self.active is not None

    def start_question(
        self, start_time: datetime, label: str = "", first_reading: Optional[SensorReading] = None
    ) -> str:
        """Begin recording a new question and return its ID."""
        if self.active is not None:
            raise QuestionStateError(f"Question {self.active.question_id} is already running. Stop it first.")
        number = self.recorder.next_question_number()
        self.active = ActiveQuestion(make_question_id(number), number, label, start_time)
        if first_reading is not None:
            self.active.readings.append(first_reading)
        return self.active.question_id

    def add_reading(self, reading: SensorReading) -> None:
        if self.active is not None:
            self.active.readings.append(reading)

    def add_alert(self, alert: Alert) -> None:
        if self.active is not None:
            self.active.alerts.append(alert)

    def stop_question(
        self, end_time: datetime, baseline: Optional[Baseline], thresholds: Dict[str, float]
    ) -> QuestionRecord:
        """Stop recording, save its files and add the question to the history."""
        if self.active is None:
            raise QuestionStateError("No question is running.")
        question = self.active
        self.active = None                          # stop first, so a save error cannot leave it "running"

        try:
            path = self.recorder.save_question(question.question_id, question.number, question.readings)
            status = "Saved"
        except RecordingError as exc:
            path, status = None, f"Save failed: {exc}"

        alert_save_error = None
        try:
            self.recorder.save_alerts(
                question.question_id, question.number, baseline, thresholds, question.alerts
            )
        except RecordingError as exc:
            alert_save_error = str(exc)

        record = QuestionRecord(
            question_id=question.question_id, number=question.number, label=question.label,
            start_time=question.start_time, end_time=end_time, sample_count=len(question.readings),
            alert_count=len(question.alerts), status=status, file_path=path,
            alerts=list(question.alerts),
            baseline_values=dict(baseline.values) if baseline is not None else None,
            alert_save_error=alert_save_error,
        )
        self.history.append(record)
        return record

    def _load_existing_recordings(self) -> None:
        """List recordings already on disk (from earlier runs) in the history."""
        for number, path in self.recorder.list_saved_questions():
            summary = self.recorder.summarize_file(path)
            alerts, baseline_values = self._load_alert_details(number)
            self.history.append(QuestionRecord(
                question_id=make_question_id(number), number=number, label="",
                start_time=summary["start"] if summary else None,
                end_time=summary["end"] if summary else None,
                sample_count=summary["samples"] if summary else 0,
                alert_count=len(alerts) if alerts is not None else None,
                status="Saved" if summary else "Unreadable file", file_path=path,
                alerts=alerts, baseline_values=baseline_values,
            ))

    def _load_alert_details(
        self, number: int
    ) -> Tuple[Optional[List[Alert]], Optional[Dict[str, float]]]:
        """Load and validate persisted alerts; malformed files are treated as unavailable."""
        data = self.recorder.load_alerts(number)
        if data is None:
            return None, None

        try:
            if data["question_id"] != make_question_id(number):
                raise ValueError("Question ID does not match the recording.")

            baseline_data = data["baseline"]
            if baseline_data is None:
                baseline_values = None
            else:
                if not isinstance(baseline_data, dict):
                    raise ValueError("Invalid baseline data.")
                datetime.fromisoformat(baseline_data["recorded_at"])
                baseline_values = self._read_sensor_values(baseline_data["values"])

            self._read_sensor_values(data["thresholds"])
            alert_data = data["alerts"]
            if not isinstance(alert_data, list):
                raise ValueError("Invalid alerts list.")

            alerts = []
            for item in alert_data:
                if not isinstance(item, dict):
                    raise ValueError("Invalid alert entry.")
                sensor_key = item["sensor_key"]
                direction = item["direction"]
                if sensor_key not in config.SENSOR_KEYS or direction not in ("increase", "decrease"):
                    raise ValueError("Invalid alert sensor or direction.")
                timestamp = datetime.fromisoformat(item["timestamp"])
                sensor_label = item["sensor_label"]
                unit = item["unit"]
                if not isinstance(sensor_label, str) or not isinstance(unit, str):
                    raise ValueError("Invalid alert label or unit.")
                alerts.append(Alert(
                    timestamp=timestamp,
                    sensor_key=sensor_key,
                    sensor_label=sensor_label,
                    unit=unit,
                    direction=direction,
                    current_value=self._read_number(item["current_value"]),
                    baseline_value=self._read_number(item["baseline_value"]),
                    difference=self._read_number(item["difference"]),
                ))
            return alerts, baseline_values
        except (KeyError, TypeError, ValueError, OverflowError):
            return None, None

    @staticmethod
    def _read_sensor_values(values: object) -> Dict[str, float]:
        if not isinstance(values, dict) or set(values) != set(config.SENSOR_KEYS):
            raise ValueError("Invalid sensor values.")
        return {key: QuestionManager._read_number(values[key]) for key in config.SENSOR_KEYS}

    @staticmethod
    def _read_number(value: object) -> float:
        if isinstance(value, bool):
            raise ValueError("Invalid numeric value.")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Invalid numeric value.")
        return number
