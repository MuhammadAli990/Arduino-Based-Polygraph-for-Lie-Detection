# Arduino Based Polygraph for Lie Detection

## 1. Introduction
A semester project that monitors a person's physical responses while they answer questions and highlights changes compared with their resting baseline. This repository contains the **initial 20% implementation**: the complete software foundation running on **simulated sensor data**, designed so real Arduino hardware can be plugged in later without rebuilding the dashboard.

## 2. Purpose
- Build and demonstrate the full monitoring workflow (baseline → question → alerts → recording) before the hardware is available.
- Keep the sensor source swappable, so moving from simulation to Arduino means completing one module and changing one setting.

> **Important:** A polygraph is a supporting investigative tool. Changes in heart rate, skin conductivity, breathing or movement are **not proof of lying**. This software only reports changes relative to a baseline.

![Charts](data/readme_screenshots/charts.png)
![Recorded](data/readme_screenshots/recorded.png)

## 3. Main Features
- Live dashboard with four sensor cards and four continuously updating Plotly charts
- **Set Baseline** (average of the last 10 s of readings), shown on cards and charts
- **Start / Stop Question** with question IDs (Q001, Q002, …), start/end times and live duration
- Invalid actions are blocked (e.g. no second question while one is running)
- Change detection with configurable thresholds and alert-spam protection; alerts only while a question is recording
- One timestamped CSV per question (`data/recordings/question_001.csv`, …) with download buttons
- A companion JSON file per question (`question_001_alerts.json`, …) preserves the baseline, thresholds and alerts across app restarts
- Recorded-questions history (also lists recordings from earlier runs) with expandable saved alert details
- Clear **Simulation Mode** labelling on the header, cards and an info banner

## 4. Technologies Used
Python · Streamlit (dashboard) · Plotly (charts) · Pandas (data / CSV) · NumPy (calculations) · PySerial (future Arduino link). No database, no machine learning.

## 5. Planned Hardware (final version)
| Sensor | Measures |
|---|---|
| Arduino Uno R3 | Collects data, sends it over USB serial |
| GSR sensor | Skin conductivity |
| MAX30102 | Heart rate / pulse |
| Respiratory stretch sensor | Breathing pattern |
| MPU6050 | Body movement |

## 6. Software Architecture
```
 SensorProvider (interface)
   ├─ SimulationProvider   (used now)
   └─ ArduinoProvider      (used later, via PySerial)
            │   both return identical SensorReading objects
            ▼
   app.py ──► live buffer ──► BaselineManager
                         ├──► ChangeDetector ──► alerts
                         └──► QuestionManager ──► DataRecorder ──► CSV files
                         └──► dashboard (components + charts)
```
Only `providers/` knows where data comes from. Everything else uses the common `SensorReading` format:

```
timestamp, heart_rate, gsr, respiration, movement
```

## 7. Simulated Sensor Readings
Implemented only in `providers/simulation_provider.py`; all numbers are in `config.py → SIMULATION_SETTINGS`.
- Each sensor drifts slowly around a resting value (smooth, not random jumps). At application start it is calmer, then settles into normal variation.
- When a question starts the simulation randomly chooses: **no change** (40%), **one sensor reacts** (35%) or **several sensors react** (25%).
- A reacting sensor waits briefly, rises smoothly, holds, then **recovers gradually** (never snaps back).
- Reactions can be increases or decreases, with configurable sizes and probabilities.
- Set `random_seed` to a number for a repeatable simulation.

## 8. Modular Sensor Provider System
- `sensor_interface.py` defines `SensorReading` and the `SensorProvider` base class (`start`, `stop`, `get_new_readings`, plus optional question hooks).
- `simulation_provider.py` and `arduino_provider.py` both implement it.
- `providers/__init__.py → create_provider()` picks the provider from `config.SENSOR_MODE`.
- If the Arduino cannot be opened, the app shows a warning and (by default) falls back to simulation instead of crashing.

## 9. Project Structure
```
polygraph_project/
├── app.py                 Main entry point: wires everything together
├── config.py              All settings: mode, simulation, thresholds
├── requirements.txt
├── README.md / HOW_TO_RUN.md
├── providers/
│   ├── sensor_interface.py    Common data format + provider interface
│   ├── simulation_provider.py Simulated sensors
│   └── arduino_provider.py    Real sensors via PySerial (ready for hardware)
├── core/
│   ├── baseline.py            Baseline recording
│   ├── change_detection.py    Threshold-based change detection + alerts
│   ├── question_manager.py    Start/stop question logic and history
│   └── data_recorder.py       CSV saving and file naming
├── dashboard/
│   ├── charts.py              Plotly charts
│   └── components.py          Header, cards, panels, alerts, history
├── data/recordings/       Saved question CSVs and companion alert JSON files
│   ├── question_001.csv
│   └── question_001_alerts.json
└── tests/test_core.py     Optional self-checks (python tests/test_core.py)
```

## 10. Current Implementation Status
| Milestone | Status |
|---|---|
| 1. Simulated live sensor readings | Done |
| 2. Baseline recording | Done |
| 3. Question start/stop controls | Done |
| 4. Change detection and alerts | Done |
| 5. CSV recording and export | Done |
| Arduino provider (PySerial) | Written, **untested** until hardware exists |

## 11. Future Hardware Integration Plan
1. Write an Arduino sketch that reads the four sensors and prints one line per sample: `heart_rate,gsr,respiration,movement` (e.g. `72.4,4.15,15.2,0.06`) at 115200 baud. Respiration must already be in breaths/min and movement in g (dynamic acceleration magnitude); convert on the Arduino or add conversion in `arduino_provider.py → parse_line`.
2. In `config.py` set `SENSOR_MODE = "arduino"` and set `ARDUINO_SETTINGS["port"]` (or keep `"auto"`).
3. Run the app. Dashboard, baseline, alerts and CSV recording need no changes.
4. Re-tune `ALERT_THRESHOLDS` and `GSR` units/ranges (`SENSORS` in `config.py`) using real data.

Notes: only one browser session should use the serial port at a time; the sensor-unit assumptions above (µS, g, breaths/min) are defined in `config.py → SENSORS`.
