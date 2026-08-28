# app/dashboard/components.py
# Reusable UI components for the dashboard
# These are helper functions that format data
# for display in Streamlit

import streamlit as st
from datetime import datetime
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))


# ============================================
# COLOR HELPERS
# ============================================
def get_change_color(value: float) -> str:
    """Returns green for positive, red for negative."""
    if value is None:
        return "gray"
    return "green" if value >= 0 else "red"


def get_alignment_color(alignment: str) -> str:
    """Returns color based on SMA alignment."""
    colors = {
        'bullish': '#00C851',
        'bearish': '#FF4444',
        'neutral': '#FFBB33',
        None: '#888888'
    }
    return colors.get(alignment, '#888888')


def get_structure_color(structure: str) -> str:
    """Returns color based on trend structure."""
    bullish_structures = [
        'strong_uptrend', 'uptrend', 'consolidation',
        'early_reversal', 'breakout'
    ]
    bearish_structures = [
        'strong_downtrend', 'downtrend', 'breakdown',
        'distribution'
    ]
    warning_structures = [
        'extended', 'extremely_extended', 'weakening_uptrend',
        'weakening_downtrend', 'oversold_extended'
    ]

    if structure in bullish_structures:
        return '#00C851'
    elif structure in bearish_structures:
        return '#FF4444'
    elif structure in warning_structures:
        return '#FFBB33'
    else:
        return '#888888'


def get_priority_emoji(priority: str) -> str:
    """Returns emoji for alert priority."""
    return {
        'HIGH': '🚨',
        'MEDIUM': '⚡',
        'LOW': '📌'
    }.get(priority, '📌')


def get_structure_emoji(structure: str) -> str:
    """Returns emoji for trend structure."""
    emojis = {
        'strong_uptrend': '🚀',
        'uptrend': '📈',
        'weakening_uptrend': '📈⚠️',
        'consolidation': '↔️',
        'early_reversal': '🔄',
        'extended': '⚠️',
        'extremely_extended': '🚨',
        'strong_downtrend': '💥',
        'downtrend': '📉',
        'weakening_downtrend': '📉⚠️',
        'oversold_extended': '📉🔄',
        'mixed': '🔀',
        'insufficient_data': '❓'
    }
    return emojis.get(structure, '❓')


# ============================================
# METRIC CARD
# ============================================
def metric_card(label: str, value: str, delta: str = None, color: str = None):
    """
    Displays a simple metric card.
    """
    if delta:
        st.metric(label=label, value=value, delta=delta)
    else:
        st.metric(label=label, value=value)


# ============================================
# ALERT CARD
# ============================================
def alert_card(alert: dict):
    """
    Displays a single alert as a styled card.
    """
    priority = alert.get('priority', 'LOW')
    emoji = get_priority_emoji(priority)

    # Color based on priority
    border_colors = {
        'HIGH': '#FF4444',
        'MEDIUM': '#FFBB33',
        'LOW': '#4A90D9'
    }
    border_color = border_colors.get(priority, '#4A90D9')

    # Format timestamp
    created_at = alert.get('created_at')
    if isinstance(created_at, datetime):
        time_str = created_at.strftime('%Y-%m-%d %H:%M')
    else:
        time_str = str(created_at)

    # Display the card
    st.markdown(
        f"""
        <div style="
            border-left: 4px solid {border_color};
            padding: 10px 15px;
            margin: 5px 0;
            background-color: #1E1E1E;
            border-radius: 4px;
        ">
            <div style="
                font-weight: bold;
                color: white;
                font-size: 14px;
            ">
                {emoji} {alert.get('title', 'Alert')}
            </div>
            <div style="
                color: #888;
                font-size: 11px;
                margin-top: 3px;
            ">
                {time_str} &nbsp;|&nbsp;
                {alert.get('alert_type', '').replace('_', ' ').title()} &nbsp;|&nbsp;
                {priority}
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )


# ============================================
# SMA STATUS BADGE
# ============================================
def sma_badge(alignment: str, timeframe: str):
    """
    Displays a colored badge for SMA alignment.
    """
    color = get_alignment_color(alignment)
    label = f"{timeframe.upper()}: {alignment.upper() if alignment else 'N/A'}"

    st.markdown(
        f"""
        <span style="
            background-color: {color}22;
            color: {color};
            border: 1px solid {color};
            padding: 2px 8px;
            border-radius: 12px;
            font-size: 11px;
            font-weight: bold;
            margin-right: 5px;
        ">{label}</span>
        """,
        unsafe_allow_html=True
    )


# ============================================
# STRUCTURE BADGE
# ============================================
def structure_badge(structure: str):
    """
    Displays a colored badge for trend structure.
    """
    color = get_structure_color(structure)
    emoji = get_structure_emoji(structure)
    label = structure.replace('_', ' ').title() if structure else 'Unknown'

    st.markdown(
        f"""
        <span style="
            background-color: {color}22;
            color: {color};
            border: 1px solid {color};
            padding: 2px 8px;
            border-radius: 12px;
            font-size: 11px;
            font-weight: bold;
        ">{emoji} {label}</span>
        """,
        unsafe_allow_html=True
    )


# ============================================
# SECTION HEADER
# ============================================
def section_header(title: str, subtitle: str = None):
    """Displays a styled section header."""
    st.markdown(f"### {title}")
    if subtitle:
        st.caption(subtitle)
    st.markdown("---")


# ============================================
# ATTENTION SCORE BAR
# ============================================
def attention_score_bar(score: int, max_score: int = 100):
    """
    Displays a visual progress bar for attention score.
    """
    pct = min(score / max_score, 1.0)

    if pct >= 0.7:
        color = '#FF4444'
    elif pct >= 0.4:
        color = '#FFBB33'
    else:
        color = '#00C851'

    st.markdown(
        f"""
        <div style="
            background-color: #333;
            border-radius: 4px;
            height: 8px;
            width: 100%;
            margin: 4px 0;
        ">
            <div style="
                background-color: {color};
                border-radius: 4px;
                height: 8px;
                width: {pct * 100:.0f}%;
            "></div>
        </div>
        <div style="color: {color}; font-size: 12px; font-weight: bold;">
            Score: {score}
        </div>
        """,
        unsafe_allow_html=True
    )