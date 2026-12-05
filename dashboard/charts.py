"""
charts.py - Builds the Plotly charts for the dashboard.

Each chart shows one sensor over the recent time window. If a baseline exists it
is drawn as a dashed line with a light band showing the alert threshold. While a
question is recording, the time since it started is shaded.
"""

from datetime import datetime, timedelta
from typing import Optional, Sequence

import pandas as pd
import plotly.graph_objects as go

import config
from providers.sensor_interface import SensorReading


def readings_to_dataframe(readings: Sequence[SensorReading]) -> pd.DataFrame:
    """Convert readings to a DataFrame with one column per field."""
    columns = ["timestamp", *config.SENSOR_KEYS]
    return pd.DataFrame([r.to_dict() for r in readings], columns=columns)


def build_sensor_chart(
    sensor_key: str,
    frame: pd.DataFrame,
    baseline_value: Optional[float] = None,
    question_start: Optional[datetime] = None,
    window_seconds: float = config.CHART_WINDOW_SECONDS,
) -> go.Figure:
    meta = config.SENSORS[sensor_key]
    color = meta["color"]
    threshold = config.ALERT_THRESHOLDS[sensor_key]
    fig = go.Figure()

    low, high = meta["chart_range"]
    if not frame.empty:
        latest = frame["timestamp"].iloc[-1].to_pydatetime()
        x_range = [latest - timedelta(seconds=window_seconds), latest]
        low = min(low, frame[sensor_key].min() - 0.05 * (high - low))
        high = max(high, frame[sensor_key].max() + 0.05 * (high - low))
    else:
        x_range = None
        fig.add_annotation(text="Waiting for data…", xref="paper", yref="paper", x=0.5, y=0.5,
                           showarrow=False, font=dict(color="#607482", size=14))

    # Shaded region while a question is being recorded
    if question_start is not None and not frame.empty:
        fig.add_shape(type="rect", xref="x", yref="paper", x0=question_start, x1=latest, y0=0, y1=1,
                      fillcolor="#38BDF8", opacity=0.12, line_width=0, layer="below")
        fig.add_annotation(text="Question", xref="x", yref="paper", x=max(question_start, x_range[0]), y=1,
                           xanchor="left", yanchor="top", showarrow=False,
                           font=dict(color="#527FA8", size=11))

    # Baseline line and threshold band
    if baseline_value is not None:
        fig.add_shape(type="rect", xref="paper", yref="y", x0=0, x1=1,
                      y0=baseline_value - threshold, y1=baseline_value + threshold,
                      fillcolor=color, opacity=0.10, line_width=0, layer="below")
        fig.add_shape(type="line", xref="paper", yref="y", x0=0, x1=1, y0=baseline_value, y1=baseline_value,
                      line=dict(color="#607482", width=1.2, dash="dash"))
        fig.add_annotation(text="Baseline", xref="paper", yref="y", x=1, y=baseline_value, xanchor="right",
                           yanchor="bottom", showarrow=False, font=dict(color="#607482", size=10))

    fig.add_trace(go.Scatter(
        x=frame["timestamp"], y=frame[sensor_key], mode="lines", name=meta["label"],
        line=dict(color=color, width=2.4),
        hovertemplate=f"%{{y:.{meta['decimals']}f}} {meta['unit']}<extra></extra>",
    ))

    fig.update_layout(
        title=dict(text=f"{meta['label']} ({meta['unit']})", font=dict(size=15, color="#20313D"), x=0.01),
        height=270, margin=dict(l=10, r=10, t=44, b=10), showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#607482"), uirevision="live", hovermode="x unified",
        xaxis=dict(range=x_range, tickformat="%H:%M:%S", gridcolor="rgba(96,116,130,0.16)", showline=False),
        yaxis=dict(range=[low, high], title=meta["unit"], gridcolor="rgba(96,116,130,0.16)", zeroline=False),
    )
    return fig
