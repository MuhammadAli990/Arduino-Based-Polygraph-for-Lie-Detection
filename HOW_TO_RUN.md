# How to Run (Beginner Guide)

## 1. Python version
Python **3.9 or newer** (3.10+ recommended). Check with:
```
python --version
```
(On macOS/Linux you may need `python3` instead of `python`.)

## 2. Open the project folder
Open a terminal (Command Prompt / PowerShell on Windows) and go into the project folder:
```
cd polygraph_project
```

## 3. Create a virtual environment
```
python -m venv venv
```

## 4. Activate it
- Windows (PowerShell): `venv\Scripts\Activate.ps1`
- Windows (Command Prompt): `venv\Scripts\activate.bat`
- macOS / Linux: `source venv/bin/activate`

You should now see `(venv)` at the start of the line.
(PowerShell blocked it? Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again.)

## 5. Install dependencies
```
pip install -r requirements.txt
```

## 6. Start the application
```
streamlit run app.py
```

## 7. Open the dashboard
Streamlit opens your browser automatically. If not, go to **http://localhost:8501**.
To stop the app, press `Ctrl + C` in the terminal.

## 8. Using the dashboard
1. **Wait ~10 seconds** so some readings are collected (the simulated person is "at rest").
2. Press **Set Baseline**. The baseline values appear in the Baseline box and as dashed lines on the charts. To redo it, press **Replace Baseline** (or **Reset Baseline** to clear it).
3. Press **Start Question** when a question is asked. The red *Recording* banner appears and alerts become active.
4. Watch the cards, charts and **Alerts** section. Some questions cause no change, some change one sensor, some several - this is simulated.
5. Press **Stop Question**. The readings are saved and the question appears in **Recorded Questions**.
6. Repeat from step 3 for more questions. Use the **Download** button in the history table to get a question's CSV.
7. **Reset Session** (sidebar) clears the baseline, charts and live alerts, but keeps saved recordings and alert history.

Tips: you cannot start a question while one is running, and the baseline is locked during a question.

## 9. Where recordings are saved
In `data/recordings/` inside the project folder. Each question has a CSV and a companion alert JSON file, for example `question_001.csv` and `question_001_alerts.json`. Numbering continues from existing CSV files, so nothing is overwritten.

The CSV columns remain `timestamp, question_id, heart_rate, gsr, respiration, movement`. The JSON file stores the baseline and thresholds used for that question plus its alerts, and the Recorded Questions section can show those details after an app restart.
Columns: `timestamp, question_id, heart_rate, gsr, respiration, movement`.

## 10. Changing settings
Everything is in **config.py** (restart or press "Rerun" in the browser after editing):
- **Alert thresholds**: `ALERT_THRESHOLDS` (smaller number = more sensitive). Spam control: `ALERT_SETTINGS`.
- **Simulation**: `SIMULATION_SETTINGS`
  - `response_probabilities` - how often a question causes no change / one sensor / several sensors
  - `responses` - size and direction (increase/decrease) of changes per sensor
  - `timing` - how fast changes appear and fade
  - `rest_values`, `natural_variation` - the resting values and normal fluctuation
  - `random_seed` - e.g. `42` for repeatable behaviour
- **Charts**: `CHART_WINDOW_SECONDS`; **refresh speed**: `REFRESH_INTERVAL_SECONDS`
- **Baseline averaging time**: `BASELINE_SETTINGS`

## Optional: run the self-checks
```
python tests/test_core.py
```
