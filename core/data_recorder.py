"""
data_recorder.py - Saves each question's readings and alerts to companion files.

Files are stored in data/recordings/ and named question_001.csv and
question_001_alerts.json, question_002.csv and question_002_alerts.json, ...
Each row: timestamp, question_id, heart_rate, gsr, respiration, movement
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import pandas as pd

import config
from core.baseline import Baseline
from core.change_detection import Alert
from providers.sensor_interface import SensorReading

CSV_COLUMNS = ["timestamp", "question_id", "heart_rate", "gsr", "respiration", "movement"]
_FILE_PATTERN = re.compile(r"^question_(\d+)\.csv$")


class RecordingError(Exception):
    """Raised when a recording file cannot be written."""


def format_timestamp(value) -> str:
    """Timestamp text used in the CSV files, e.g. 2026-12-05 14:03:22.500"""
    return value.isoformat(sep=" ", timespec="milliseconds")


class DataRecorder:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def file_path_for(self, question_number: int) -> Path:
        return self.folder / f"question_{question_number:03d}.csv"

    def alerts_path_for(self, question_number: int) -> Path:
        return self.folder / f"question_{question_number:03d}_alerts.json"

    def list_saved_questions(self) -> List[Tuple[int, Path]]:
        """All saved question files as (number, path), oldest first."""
        found = []
        for path in self.folder.glob("question_*.csv"):
            match = _FILE_PATTERN.match(path.name)
            if match:
                found.append((int(match.group(1)), path))
        return sorted(found)

    def next_question_number(self) -> int:
        """Next free number, so existing recordings are never overwritten."""
        saved = self.list_saved_questions()
        return saved[-1][0] + 1 if saved else 1

    def save_question(self, question_id: str, number: int, readings: Sequence[SensorReading]) -> Path:
        """Write all readings of one question to its CSV file and return the path."""
        rows = [
            {
                "timestamp": format_timestamp(r.timestamp),
                "question_id": question_id,
                "heart_rate": round(r.heart_rate, 3),
                "gsr": round(r.gsr, 4),
                "respiration": round(r.respiration, 3),
                "movement": round(r.movement, 4),
            }
            for r in readings
        ]
        path = self.file_path_for(number)
        try:
            pd.DataFrame(rows, columns=CSV_COLUMNS).to_csv(path, index=False)
        except OSError as exc:
            raise RecordingError(f"Could not save {path.name}: {exc}") from exc
        return path

    def save_alerts(
        self,
        question_id: str,
        number: int,
        baseline: Optional[Baseline],
        thresholds: Dict[str, float],
        alerts: Sequence[Alert],
    ) -> Path:
        """Write one question's baseline and alerts to its UTF-8 JSON companion file."""
        baseline_data = None
        if baseline is not None:
            baseline_data = {
                "recorded_at": format_timestamp(baseline.recorded_at),
                "values": baseline.values,
            }

        data = {
            "question_id": question_id,
            "baseline": baseline_data,
            "thresholds": thresholds,
            "alerts": [
                {
                    "timestamp": format_timestamp(alert.timestamp),
                    "sensor_key": alert.sensor_key,
                    "sensor_label": alert.sensor_label,
                    "unit": alert.unit,
                    "direction": alert.direction,
                    "current_value": alert.current_value,
                    "baseline_value": alert.baseline_value,
                    "difference": alert.difference,
                }
                for alert in alerts
            ],
        }
        path = self.alerts_path_for(number)
        try:
            with path.open("w", encoding="utf-8") as file:
                json.dump(data, file, ensure_ascii=False, indent=2, allow_nan=False)
        except (OSError, TypeError, ValueError) as exc:
            raise RecordingError(f"Could not save {path.name}: {exc}") from exc
        return path

    def load_alerts(self, question_number: int) -> Optional[Dict[str, object]]:
        """Read a question's alert JSON, returning None when it is missing or unreadable."""
        path = self.alerts_path_for(question_number)
        try:
            with path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def summarize_file(self, path: Path) -> Optional[Dict[str, object]]:
        """Read start time, end time and sample count back from a saved CSV (None if unreadable)."""
        try:
            times = pd.to_datetime(pd.read_csv(path, usecols=["timestamp"])["timestamp"])
        except (OSError, ValueError, KeyError, pd.errors.ParserError):
            return None
        if times.empty:
            return {"start": None, "end": None, "samples": 0}
        return {"start": times.iloc[0].to_pydatetime(), "end": times.iloc[-1].to_pydatetime(), "samples": len(times)}
