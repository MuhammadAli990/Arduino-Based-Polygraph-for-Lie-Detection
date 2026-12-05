"""
sensor_interface.py - The common contract for every sensor source.

The dashboard, baseline logic, alert detection and CSV recording only ever use:
    * SensorReading   - ONE data format for a set of readings
    * SensorProvider  - ONE interface for getting those readings

Both the simulation provider and the Arduino provider implement SensorProvider
and return SensorReading objects, so they can be swapped without touching the
rest of the application.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List


def current_timestamp() -> datetime:
    """The one place that decides what 'now' means (local time, timezone-naive)."""
    return datetime.now()


@dataclass(frozen=True)
class SensorReading:
    """One snapshot of all four sensors at a single moment."""

    timestamp: datetime      # when the reading was taken
    heart_rate: float        # beats per minute (BPM)
    gsr: float               # skin conductivity (µS)
    respiration: float       # breaths per minute
    movement: float          # movement intensity / acceleration magnitude (g)

    def value(self, sensor_key: str) -> float:
        """Get a sensor value by its name, e.g. reading.value('gsr')."""
        return getattr(self, sensor_key)

    def to_dict(self) -> Dict[str, object]:
        return {
            "timestamp": self.timestamp,
            "heart_rate": self.heart_rate,
            "gsr": self.gsr,
            "respiration": self.respiration,
            "movement": self.movement,
        }


class SensorProviderError(Exception):
    """Raised when a provider cannot start or loses its connection."""


class SensorProvider(ABC):
    """Base class every sensor source must follow."""

    mode_name: str = "Unknown Mode"   # shown in the dashboard header
    is_simulated: bool = False        # True -> the dashboard labels data as SIMULATED

    @abstractmethod
    def start(self) -> None:
        """Open the connection / prepare the source. Raise SensorProviderError on failure."""

    @abstractmethod
    def stop(self) -> None:
        """Close the connection / release resources."""

    @abstractmethod
    def get_new_readings(self) -> List[SensorReading]:
        """Return every reading that arrived since the last call (may be an empty list)."""

    # Optional hooks. The dashboard calls them; real hardware simply ignores them,
    # while the simulation uses them to decide when to simulate a reaction.
    def on_question_started(self, question_id: str) -> None:
        pass

    def on_question_stopped(self) -> None:
        pass
