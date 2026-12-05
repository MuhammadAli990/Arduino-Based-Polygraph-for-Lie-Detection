"""
config.py - Central settings for the Polygraph Monitoring System.

Every number you might want to tweak lives here: which sensor source to use,
simulation behaviour, alert thresholds, refresh rates and file locations.
Other modules import this file instead of hard-coding values.
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# General application settings
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
RECORDINGS_DIR = BASE_DIR / "data" / "recordings"   # one CSV file per question

APP_TITLE = "Arduino Based Polygraph Monitoring System"
APP_DESCRIPTION = (
    "Monitors heart rate, skin conductivity (GSR), breathing and body movement "
    "while questions are asked, and flags changes compared with a recorded baseline."
)

# ---------------------------------------------------------------------------
# Sensor source selection  (THE switch between simulation and real hardware)
# ---------------------------------------------------------------------------
# "simulation" -> simulated readings, no hardware needed (current stage)
# "arduino"    -> real readings from the Arduino over USB serial (final stage)
SENSOR_MODE = "simulation"

# If SENSOR_MODE is "arduino" but the board cannot be opened, show a warning
# and fall back to simulated data instead of crashing the dashboard.
FALLBACK_TO_SIMULATION = True

# Settings used only when SENSOR_MODE == "arduino"
ARDUINO_SETTINGS = {
    "port": "auto",                 # "auto" or e.g. "COM3" (Windows) / "/dev/ttyACM0" (Linux)
    "baud_rate": 115200,            # must match Serial.begin(...) in the Arduino sketch
    "timeout_seconds": 0.1,         # serial read timeout
    "startup_delay_seconds": 2.0,   # the Uno resets when the port opens; wait for it
}

# ---------------------------------------------------------------------------
# Live monitoring settings
# ---------------------------------------------------------------------------
REFRESH_INTERVAL_SECONDS = 1.0      # how often the dashboard refreshes itself
SAMPLE_INTERVAL_SECONDS = 0.5       # time between simulated samples (2 samples/second)
CHART_WINDOW_SECONDS = 60           # how much recent history the charts show
BUFFER_MAX_SAMPLES = 1200           # in-memory live history (10 minutes at 2 Hz)

# ---------------------------------------------------------------------------
# Sensor display information (labels, units, chart colours and axis ranges)
# ---------------------------------------------------------------------------
SENSORS = {
    "heart_rate": {
        "label": "Heart Rate", "unit": "BPM", "decimals": 0,
        "color": "#D45B68", "chart_range": (50, 120),
    },
    "gsr": {
        "label": "GSR", "unit": "µS", "decimals": 2,
        "color": "#168A83", "chart_range": (0, 10),
    },
    "respiration": {
        "label": "Respiration", "unit": "breaths/min", "decimals": 1,
        "color": "#527FA8", "chart_range": (8, 24),
    },
    "movement": {
        "label": "Movement", "unit": "g", "decimals": 2,
        "color": "#B9842D", "chart_range": (0, 1),
    },
}
SENSOR_KEYS = tuple(SENSORS.keys())

# ---------------------------------------------------------------------------
# Baseline settings
# ---------------------------------------------------------------------------
BASELINE_SETTINGS = {
    "window_seconds": 10.0,   # baseline = average of the last N seconds of readings
    "min_samples": 4,         # refuse to set a baseline with fewer samples than this
}

# ---------------------------------------------------------------------------
# Change detection / alerts
# ---------------------------------------------------------------------------
# An alert is raised when a reading differs from its baseline by AT LEAST this
# amount (in the sensor's own unit). Increase a value to make that sensor less
# sensitive, decrease it to make it more sensitive.
ALERT_THRESHOLDS = {
    "heart_rate": 8.0,     # BPM
    "gsr": 0.8,            # µS
    "respiration": 3.0,    # breaths/min
    "movement": 0.15,      # g
}

ALERT_SETTINGS = {
    "smoothing_samples": 3,     # average the last N samples so one noisy value cannot trigger an alert
    "cooldown_seconds": 8.0,    # minimum gap between two alerts for the same sensor
    "reset_fraction": 0.6,      # a sensor "re-arms" once it is back within 60% of its threshold
}
MAX_ALERTS_DISPLAYED = 15

# ---------------------------------------------------------------------------
# Simulation settings (used by providers/simulation_provider.py)
# ---------------------------------------------------------------------------
SIMULATION_SETTINGS = {
    # Resting ("normal") values of the simulated person
    "rest_values": {"heart_rate": 72.0, "gsr": 4.0, "respiration": 15.0, "movement": 0.05},

    # Size of the slow natural drift around the resting value (standard deviation)
    "natural_variation": {"heart_rate": 1.5, "gsr": 0.10, "respiration": 0.6, "movement": 0.012},
    # How fast that drift changes (higher = faster wandering)
    "wander_speed": {"heart_rate": 0.15, "gsr": 0.05, "respiration": 0.12, "movement": 0.5},
    # Tiny sample-to-sample electrical noise
    "measurement_noise": {"heart_rate": 0.4, "gsr": 0.02, "respiration": 0.15, "movement": 0.006},
    # Physically sensible limits (readings are clipped to these)
    "limits": {"heart_rate": (40, 200), "gsr": (0.1, 30), "respiration": (4, 40), "movement": (0.0, 5.0)},

    # At application start the signals are calmer; noise ramps up to normal over this time
    "startup_stable_seconds": 10.0,
    "startup_noise_factor": 0.3,

    # What happens when a question starts? (the three values should add up to 1.0)
    "response_probabilities": {
        "no_change": 0.40,          # nothing noticeable happens
        "single_sensor": 0.35,      # exactly one sensor reacts
        "multiple_sensors": 0.25,   # several sensors react
    },
    "multiple_sensor_count_range": (2, 3),   # how many sensors react in the "multiple" case

    # How a sensor reacts: probability of an increase (otherwise a decrease)
    # and the size range of the change, in the sensor's unit.
    "responses": {
        "heart_rate": {"increase_probability": 0.80, "increase_range": (7.0, 20.0), "decrease_range": (6.0, 12.0)},
        "gsr":        {"increase_probability": 0.85, "increase_range": (0.7, 2.5),  "decrease_range": (0.6, 1.2)},
        "respiration": {"increase_probability": 0.50, "increase_range": (3.0, 7.0),  "decrease_range": (3.0, 6.0)},
        "movement":   {"increase_probability": 1.00, "increase_range": (0.15, 0.6), "decrease_range": (0.0, 0.0)},
    },

    # Shape of a response, in seconds: wait, rise to the peak, hold, then recover gradually
    "timing": {
        "delay_seconds": (0.5, 2.5),
        "rise_seconds": (1.5, 4.0),
        "hold_seconds": (3.0, 8.0),
        "recovery_time_constant_seconds": (4.0, 8.0),   # larger = slower return to normal
    },

    # Set a number (e.g. 42) to get exactly the same simulation every run; None = random
    "random_seed": None,
}
