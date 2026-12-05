"""
baseline.py - Records and stores the person's resting ("baseline") values.

The baseline is the AVERAGE of the most recent few seconds of readings
(config.BASELINE_SETTINGS["window_seconds"]). Averaging is more reliable than
using a single reading, which could be a random blip.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional, Sequence

import numpy as np

import config
from providers.sensor_interface import SensorReading


class BaselineError(Exception):
    """Raised when a baseline cannot be recorded (e.g. not enough data yet)."""


@dataclass(frozen=True)
class Baseline:
    values: Dict[str, float]    # sensor name -> baseline value
    recorded_at: datetime
    sample_count: int           # how many readings were averaged
    window_seconds: float


class BaselineManager:
    def __init__(self, window_seconds: float, min_samples: int):
        self.window_seconds = window_seconds
        self.min_samples = min_samples
        self._baseline: Optional[Baseline] = None

    @property
    def is_set(self) -> bool:
        return self._baseline is not None

    def get(self) -> Optional[Baseline]:
        return self._baseline

    def set_from_readings(self, readings: Sequence[SensorReading]) -> Baseline:
        """Create (or replace) the baseline from the most recent readings."""
        if not readings:
            raise BaselineError("No sensor readings available yet. Wait a moment and try again.")

        latest_time = readings[-1].timestamp
        recent = [r for r in readings if (latest_time - r.timestamp).total_seconds() <= self.window_seconds]
        if len(recent) < self.min_samples:
            raise BaselineError(
                f"Only {len(recent)} readings available - at least {self.min_samples} are needed. "
                "Wait a few seconds and try again."
            )

        values = {key: float(np.mean([r.value(key) for r in recent])) for key in config.SENSOR_KEYS}
        self._baseline = Baseline(values, latest_time, len(recent), self.window_seconds)
        return self._baseline

    def clear(self) -> None:
        self._baseline = None
