"""
providers package - the ONLY place that knows which sensor source is in use.

The rest of the application calls create_provider() and then talks to the
result through the SensorProvider interface.
"""

from typing import Optional, Tuple

import config
from .arduino_provider import ArduinoProvider
from .sensor_interface import SensorProvider, SensorProviderError, SensorReading
from .simulation_provider import SimulationProvider

__all__ = ["create_provider", "SensorProvider", "SensorProviderError", "SensorReading"]


def create_provider() -> Tuple[SensorProvider, Optional[str]]:
    """
    Build the provider selected by config.SENSOR_MODE.

    Returns (provider, warning_message). The warning is None unless the Arduino
    could not be opened and the simulation was used as a fallback.
    """
    mode = str(config.SENSOR_MODE).strip().lower()

    if mode == "simulation":
        provider = SimulationProvider()
        provider.start()
        return provider, None

    if mode == "arduino":
        try:
            provider = ArduinoProvider(**config.ARDUINO_SETTINGS)
            provider.start()
            return provider, None
        except SensorProviderError as error:
            if not config.FALLBACK_TO_SIMULATION:
                raise
            fallback = SimulationProvider()
            fallback.start()
            return fallback, f"{error} Showing SIMULATED data instead."

    raise ValueError(f"Unknown SENSOR_MODE '{config.SENSOR_MODE}'. Use 'simulation' or 'arduino'.")
