"""
change_detection.py - Simple, understandable change detection against the baseline.

Rule: if the (lightly smoothed) reading differs from its baseline by at least the
sensor's threshold, an Alert is created.

Alert-spam protection:
  * An alert is only raised when a sensor CROSSES the threshold (normal -> changed,
    or increase <-> decrease). While it stays changed in the same direction, no
    further alerts are created.
  * The sensor must come back within `reset_fraction` x threshold before it can alert again.
  * A cooldown limits how often one sensor can alert.

IMPORTANT: a detected change only means a reading moved away from baseline.
It is NOT proof that anyone is lying.
"""

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional

import config
from providers.sensor_interface import SensorReading


@dataclass(frozen=True)
class Alert:
    timestamp: datetime
    sensor_key: str
    sensor_label: str
    unit: str
    direction: str            # "increase" or "decrease"
    current_value: float
    baseline_value: float
    difference: float         # current - baseline

    @property
    def message(self) -> str:
        verb = "increased" if self.direction == "increase" else "decreased"
        return f"{self.sensor_label} {verb} compared to baseline"


class ChangeDetector:
    def __init__(
        self,
        thresholds: Optional[Dict[str, float]] = None,
        smoothing_samples: int = 3,
        cooldown_seconds: float = 8.0,
        reset_fraction: float = 0.6,
    ):
        self.thresholds = thresholds or config.ALERT_THRESHOLDS
        self.smoothing_samples = max(1, smoothing_samples)
        self.cooldown_seconds = cooldown_seconds
        self.reset_fraction = reset_fraction
        self.reset()

    def reset(self) -> None:
        """Forget all internal state (called whenever a question starts or stops)."""
        self._recent = {key: deque(maxlen=self.smoothing_samples) for key in config.SENSOR_KEYS}
        self._active_direction: Dict[str, Optional[str]] = {key: None for key in config.SENSOR_KEYS}
        self._last_alert_time: Dict[str, Optional[datetime]] = {key: None for key in config.SENSOR_KEYS}

    def check(self, reading: SensorReading, baseline_values: Dict[str, float]) -> List[Alert]:
        """Compare one reading with the baseline and return any NEW alerts."""
        alerts = []
        for key in config.SENSOR_KEYS:
            self._recent[key].append(reading.value(key))
            smoothed = sum(self._recent[key]) / len(self._recent[key])
            difference = smoothed - baseline_values[key]
            threshold = self.thresholds[key]

            if abs(difference) < threshold:
                # Back near baseline: re-arm the sensor so it can alert again later.
                if abs(difference) < threshold * self.reset_fraction:
                    self._active_direction[key] = None
                continue

            direction = "increase" if difference > 0 else "decrease"
            if self._active_direction[key] == direction:
                continue    # same continuous change, already reported

            last = self._last_alert_time[key]
            if last is not None and (reading.timestamp - last).total_seconds() < self.cooldown_seconds:
                continue    # too soon after the previous alert for this sensor

            meta = config.SENSORS[key]
            alerts.append(Alert(
                timestamp=reading.timestamp, sensor_key=key, sensor_label=meta["label"], unit=meta["unit"],
                direction=direction, current_value=smoothed, baseline_value=baseline_values[key],
                difference=difference,
            ))
            self._active_direction[key] = direction
            self._last_alert_time[key] = reading.timestamp
        return alerts
