"""
arduino_provider.py - Reads real sensor data from the Arduino over USB serial.

STATUS: ready to use once the hardware exists (not yet tested with a real board).

Serial protocol the Arduino sketch must follow
----------------------------------------------
Send ONE line of text per sample, 4 comma-separated numbers, ending with a newline:

    heart_rate,gsr,respiration,movement\\n
    e.g.  72.4,4.15,15.2,0.06

    heart_rate   BPM            (from the MAX30102)
    gsr          µS             (from the GSR sensor)
    respiration  breaths/min    (from the stretch sensor)
    movement     g              (acceleration magnitude from the MPU6050)

Lines that start with '#' (comments) or that cannot be parsed are ignored.
The PC adds the timestamp when the line is received, so the Arduino does not need a clock.

To use it: set SENSOR_MODE = "arduino" in config.py and set the port in ARDUINO_SETTINGS.
"""

import time
from typing import List, Optional

from .sensor_interface import SensorProvider, SensorProviderError, SensorReading, current_timestamp

# USB vendor IDs commonly used by Arduino Uno boards and clones
_KNOWN_ARDUINO_VENDOR_IDS = {0x2341, 0x2A03, 0x1A86, 0x0403}


class ArduinoProvider(SensorProvider):
    """Sensor provider that reads lines from an Arduino using PySerial."""

    mode_name = "Arduino Mode"
    is_simulated = False

    def __init__(
        self,
        port: str = "auto",
        baud_rate: int = 115200,
        timeout_seconds: float = 0.1,
        startup_delay_seconds: float = 2.0,
        max_lines_per_read: int = 200,
    ):
        self.port = port
        self.baud_rate = baud_rate
        self.timeout_seconds = timeout_seconds
        self.startup_delay_seconds = startup_delay_seconds
        self.max_lines_per_read = max_lines_per_read
        self._serial = None
        self.skipped_lines = 0     # how many unreadable lines were ignored (useful for debugging)

    # -- SensorProvider interface ------------------------------------------
    def start(self) -> None:
        try:
            import serial   # imported here so the app still runs if pyserial is missing
        except ImportError as exc:
            raise SensorProviderError("PySerial is not installed (pip install pyserial).") from exc

        port = self._find_port() if self.port == "auto" else self.port
        try:
            self._serial = serial.Serial(port, self.baud_rate, timeout=self.timeout_seconds)
        except (serial.SerialException, OSError) as exc:
            self._serial = None
            raise SensorProviderError(f"Could not open Arduino on port '{port}': {exc}") from exc

        time.sleep(self.startup_delay_seconds)   # the Uno restarts when the port opens
        self._serial.reset_input_buffer()

    def stop(self) -> None:
        if self._serial is not None:
            try:
                self._serial.close()
            finally:
                self._serial = None

    def get_new_readings(self) -> List[SensorReading]:
        if self._serial is None:
            raise SensorProviderError("Arduino is not connected.")
        readings: List[SensorReading] = []
        try:
            while self._serial.in_waiting and len(readings) < self.max_lines_per_read:
                raw_line = self._serial.readline()
                if not raw_line.endswith(b"\n"):
                    continue    # incomplete line, skip it
                reading = self.parse_line(raw_line.decode("utf-8", errors="ignore"))
                if reading is None:
                    self.skipped_lines += 1
                else:
                    readings.append(reading)
        except Exception as exc:    # serial.SerialException, unplugged cable, etc.
            raise SensorProviderError(f"Lost connection to the Arduino: {exc}") from exc
        return readings

    # -- Helpers --------------------------------------------------------------
    @staticmethod
    def parse_line(line: str, timestamp=None) -> Optional[SensorReading]:
        """Turn 'hr,gsr,resp,move' into a SensorReading. Returns None if the line is invalid."""
        line = line.strip()
        if not line or line.startswith("#"):
            return None
        parts = line.split(",")
        if len(parts) != 4:
            return None
        try:
            heart_rate, gsr, respiration, movement = (float(part) for part in parts)
        except ValueError:
            return None
        return SensorReading(
            timestamp=timestamp or current_timestamp(),
            heart_rate=heart_rate, gsr=gsr, respiration=respiration, movement=movement,
        )

    def _find_port(self) -> str:
        """Pick the serial port that looks like an Arduino (or the first one available)."""
        try:
            from serial.tools import list_ports
        except ImportError as exc:
            raise SensorProviderError("PySerial is not installed (pip install pyserial).") from exc
        ports = list(list_ports.comports())
        for info in ports:
            text = f"{info.description} {info.manufacturer}".lower()
            if "arduino" in text or info.vid in _KNOWN_ARDUINO_VENDOR_IDS:
                return info.device
        if ports:
            return ports[0].device
        raise SensorProviderError("No serial ports found. Is the Arduino plugged in?")
