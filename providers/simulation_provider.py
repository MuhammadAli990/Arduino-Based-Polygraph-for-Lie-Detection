"""
simulation_provider.py - Generates realistic fake sensor readings.

How the simulation works (all numbers come from config.SIMULATION_SETTINGS):

1. Every sensor sits around a resting value and drifts slowly and smoothly
   (an Ornstein-Uhlenbeck process: random, but always pulled back to rest).
2. When a question starts, the provider rolls the dice:
       - no sensor reacts,
       - exactly one sensor reacts, or
       - several sensors react.
3. A reacting sensor goes through: delay -> smooth rise -> hold -> slow recovery.
   It never jumps back suddenly, it fades back to normal.
4. Responses can be increases or decreases, with sizes and probabilities
   taken from the configuration.

All of this logic lives in this file only - the dashboard knows nothing about it.
"""

import math
import random
from datetime import datetime, timedelta
from typing import Callable, Dict, List, Optional

import config
from .sensor_interface import SensorProvider, SensorReading, current_timestamp


class _SensorChannel:
    """Simulates one sensor: resting value + slow drift + optional reaction."""

    def __init__(self, key: str, settings: dict, rng: random.Random):
        self.key = key
        self.rng = rng
        self.rest = settings["rest_values"][key]
        self.natural_std = settings["natural_variation"][key]
        self.wander_speed = settings["wander_speed"][key]
        self.noise_std = settings["measurement_noise"][key]
        self.low, self.high = settings["limits"][key]

        self.wander = 0.0        # slow natural drift
        self.offset = 0.0        # extra change caused by a question reaction
        self.phase = "idle"      # idle -> delay -> rising -> holding -> recovering
        self.phase_time = 0.0
        self.peak = 0.0
        self.start_offset = 0.0
        self.recover_from = 0.0
        self.delay = self.rise = self.hold = 0.0
        self.tau = 6.0           # recovery time constant (seconds)

    def start_response(self, peak: float, delay: float, rise: float, hold: float, tau: float) -> None:
        """Begin a reaction of size `peak` (positive = increase, negative = decrease)."""
        self.peak, self.delay, self.rise, self.hold, self.tau = peak, delay, rise, hold, tau
        self.phase, self.phase_time = "delay", 0.0

    def advance(self, dt: float, noise_scale: float) -> float:
        """Move the simulation forward by dt seconds and return the new value."""
        # Natural drift: pulled towards 0, kicked by small random pushes.
        theta = self.wander_speed
        sigma = self.natural_std * noise_scale * math.sqrt(2 * theta)
        self.wander += -theta * self.wander * dt + sigma * math.sqrt(dt) * self.rng.gauss(0, 1)

        # Reaction state machine.
        self.phase_time += dt
        if self.phase == "delay":
            self.offset *= math.exp(-dt / self.tau)          # old reaction keeps fading meanwhile
            if self.phase_time >= self.delay:
                self.phase, self.phase_time, self.start_offset = "rising", 0.0, self.offset
        elif self.phase == "rising":
            fraction = min(1.0, self.phase_time / self.rise)
            smooth = fraction * fraction * (3 - 2 * fraction)   # smooth S-curve
            self.offset = self.start_offset + (self.peak - self.start_offset) * smooth
            if fraction >= 1.0:
                self.phase, self.phase_time = "holding", 0.0
        elif self.phase == "holding":
            self.offset = self.peak
            if self.phase_time >= self.hold:
                self.phase, self.phase_time, self.recover_from = "recovering", 0.0, self.offset
        elif self.phase == "recovering":
            self.offset = self.recover_from * math.exp(-self.phase_time / self.tau)
            if abs(self.offset) < 0.01 * abs(self.recover_from):
                self.phase, self.offset = "idle", 0.0

        value = self.rest + self.wander + self.offset + self.rng.gauss(0, self.noise_std * noise_scale)
        return min(self.high, max(self.low, value))


class SimulationProvider(SensorProvider):
    """Sensor provider that produces simulated readings (no hardware needed)."""

    mode_name = "Simulation Mode"
    is_simulated = True

    def __init__(
        self,
        settings: Optional[dict] = None,
        sample_interval: Optional[float] = None,
        clock: Optional[Callable[[], datetime]] = None,
    ):
        self.settings = settings or config.SIMULATION_SETTINGS
        self.sample_interval = sample_interval or config.SAMPLE_INTERVAL_SECONDS
        self._clock = clock or current_timestamp      # a fake clock can be passed in for tests
        self.rng = random.Random(self.settings.get("random_seed"))
        self.channels = {key: _SensorChannel(key, self.settings, self.rng) for key in config.SENSOR_KEYS}
        self._last_time: Optional[datetime] = None
        self._simulated_seconds = 0.0
        self.last_response: Dict[str, float] = {}     # what the last question triggered (for debugging)

    # -- SensorProvider interface ------------------------------------------
    def start(self) -> None:
        self._last_time = self._clock()

    def stop(self) -> None:
        self._last_time = None

    def get_new_readings(self) -> List[SensorReading]:
        """Create one reading for every sample interval that has passed since the last call."""
        if self._last_time is None:
            self.start()
        now = self._clock()
        elapsed = (now - self._last_time).total_seconds()
        count = int(elapsed // self.sample_interval)
        if count <= 0:
            return []

        # If the browser tab was inactive for a long time, don't generate a huge backlog.
        max_backlog = int(30 / self.sample_interval)
        if count > max_backlog:
            count = max_backlog
            self._last_time = now - timedelta(seconds=count * self.sample_interval)

        readings = []
        for step in range(1, count + 1):
            timestamp = self._last_time + timedelta(seconds=step * self.sample_interval)
            readings.append(self.generate_reading(timestamp))
        self._last_time += timedelta(seconds=count * self.sample_interval)
        return readings

    def on_question_started(self, question_id: str) -> None:
        """A question began: randomly decide how (and whether) the person reacts."""
        self.trigger_response(self._choose_random_response())

    # -- Simulation internals ------------------------------------------------
    def generate_reading(self, timestamp: datetime) -> SensorReading:
        """Advance the simulation by one sample interval and return the reading."""
        dt = self.sample_interval
        self._simulated_seconds += dt
        ramp = min(1.0, self._simulated_seconds / self.settings["startup_stable_seconds"])
        factor = self.settings["startup_noise_factor"]
        noise_scale = factor + (1.0 - factor) * ramp      # calm at start, normal later
        values = {key: ch.advance(dt, noise_scale) for key, ch in self.channels.items()}
        return SensorReading(timestamp=timestamp, **values)

    def trigger_response(self, peaks: Dict[str, float]) -> None:
        """Start a reaction. `peaks` maps sensor name -> change (+ increase, - decrease)."""
        timing = self.settings["timing"]
        self.last_response = dict(peaks)
        for key, peak in peaks.items():
            self.channels[key].start_response(
                peak=peak,
                delay=self.rng.uniform(*timing["delay_seconds"]),
                rise=self.rng.uniform(*timing["rise_seconds"]),
                hold=self.rng.uniform(*timing["hold_seconds"]),
                tau=self.rng.uniform(*timing["recovery_time_constant_seconds"]),
            )

    def _choose_random_response(self) -> Dict[str, float]:
        """Pick which sensors react, and by how much, for a new question."""
        probabilities = self.settings["response_probabilities"]
        roll = self.rng.random()
        if roll < probabilities["no_change"]:
            chosen: List[str] = []
        elif roll < probabilities["no_change"] + probabilities["single_sensor"]:
            chosen = [self.rng.choice(config.SENSOR_KEYS)]
        else:
            low, high = self.settings["multiple_sensor_count_range"]
            chosen = self.rng.sample(list(config.SENSOR_KEYS), self.rng.randint(low, high))

        peaks = {}
        for key in chosen:
            spec = self.settings["responses"][key]
            if self.rng.random() < spec["increase_probability"]:
                peaks[key] = self.rng.uniform(*spec["increase_range"])
            else:
                peaks[key] = -self.rng.uniform(*spec["decrease_range"])
        return peaks
