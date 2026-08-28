# app/dashboard/streamlit_app.py
# AI Investment Radar — Main Dashboard
# Light / Dark theme toggle with harmonized colors

import sys
import os

# Set up path FIRST before anything else
# This must be the very first thing in the file
_project_root = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import streamlit as st
import pandas as pd
from datetime import datetime, timedelta

from app.data.watchlist_loader import (
    get_active_watchlist,
    add_ticker,
    remove_ticker,
    get_all_categories
)
from app.data.market_data import get_latest_price, get_price_change_today
from app.analysis.sma_engine import (
    get_sma_status,
    classify_trend,
    calculate_sma_for_ticker
)
from app.analysis.alert_engine import (
    get_recent_alerts,
    calculate_attention_scores
)
from app.data.portfolio_manager import (
    add_portfolio_holding,
    close_portfolio_holding,
    get_portfolio_with_pnl,
    get_portfolio_summary,
    CASH_TICKER
)

import config
# Import journal page safely
try:
    from app.dashboard.journal_page import render_journal
    JOURNAL_AVAILABLE = True
except ImportError as e:
    JOURNAL_AVAILABLE = False
    print(f"Journal page import failed: {e}")

# ============================================
# PAGE CONFIG
# ============================================
st.set_page_config(
    page_title="AI Investment Radar",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ============================================
# THEME SYSTEM
# Two complete color palettes.
# Every color is defined here — nothing hardcoded elsewhere.
# ============================================
THEMES = {
    'dark': {
        'name':           'dark',
        'bg_app':         '#0D0D14',
        'bg_sidebar':     '#111118',
        'bg_card':        '#16161F',
        'bg_card2':       '#1C1C28',
        'bg_border':      '#2C2C3E',
        'bg_input':       '#1C1C28',
        'text_primary':   '#F0F0F8',
        'text_secondary': '#9090A8',
        'text_muted':     '#55556A',
        'text_on_accent': '#FFFFFF',
        'accent_green':   '#00C896',
        'accent_red':     '#FF4560',
        'accent_yellow':  '#FFB800',
        'accent_blue':    '#4A9EFF',
        'accent_purple':  '#A07AFF',
        'accent_teal':    '#00D4C8',
        'toggle_label':   '☀️ Light Mode',
    },
    'light': {
        'name':           'light',
        'bg_app':         '#F4F5F9',
        'bg_sidebar':     '#FFFFFF',
        'bg_card':        '#FFFFFF',
        'bg_card2':       '#F0F1F6',
        'bg_border':      '#DDE0EC',
        'bg_input':       '#F4F5F9',
        'text_primary':   '#0D0D20',
        'text_secondary': '#4A4A6A',
        'text_muted':     '#8888A8',
        'text_on_accent': '#FFFFFF',
        'accent_green':   '#00956E',
        'accent_red':     '#E0304A',
        'accent_yellow':  '#C88A00',
        'accent_blue':    '#1A72E8',
        'accent_purple':  '#6A4ED4',
        'accent_teal':    '#0099A8',
        'toggle_label':   '🌙 Dark Mode',
    }
}


def get_theme() -> dict:
    """Returns the current theme dictionary."""
    if 'theme' not in st.session_state:
        st.session_state.theme = 'dark'
    return THEMES[st.session_state.theme]


def toggle_theme():
    """Switches between light and dark theme."""
    if st.session_state.theme == 'dark':
        st.session_state.theme = 'light'
    else:
        st.session_state.theme = 'dark'


# ============================================
# CSS INJECTION
# Uses theme variables — no hardcoded colors
# ============================================
def inject_css(C: dict):
    """
    Injects CSS using the current theme palette C.
    All colors come from the theme dict — no nesting issues.
    """
    bg_app       = C['bg_app']
    bg_sidebar   = C['bg_sidebar']
    bg_card      = C['bg_card']
    bg_border    = C['bg_border']
    bg_input     = C['bg_input']
    text_primary = C['text_primary']
    text_sec     = C['text_secondary']
    text_muted   = C['text_muted']

    st.markdown(f"""
    <style>
    /* ---- APP BACKGROUND ---- */
    .stApp {{
        background-color: {bg_app};
    }}

    /* ---- MAIN CONTENT AREA ---- */
    .main .block-container {{
        padding-top: 1rem;
        padding-bottom: 2rem;
    }}

    /* ---- SIDEBAR ---- */
    [data-testid="stSidebar"] {{
        background-color: {bg_sidebar};
        border-right: 1px solid {bg_border};
    }}

    [data-testid="stSidebar"] * {{
        color: {text_primary};
    }}

    /* ---- KEEP SIDEBAR TOGGLE VISIBLE ---- */
    [data-testid="stSidebarCollapsedControl"] {{
        visibility: visible !important;
        display: block !important;
    }}

    /* ---- METRIC CARDS ---- */
    [data-testid="metric-container"] {{
        background-color: {bg_card};
        border: 1px solid {bg_border};
        border-radius: 12px;
        padding: 16px 20px;
    }}

    [data-testid="metric-container"] label {{
        color: {text_sec} !important;
        font-size: 11px !important;
        text-transform: uppercase;
        letter-spacing: 1px;
        font-weight: 600;
    }}

    [data-testid="metric-container"] [data-testid="stMetricValue"] {{
        color: {text_primary} !important;
        font-size: 22px !important;
        font-weight: 800 !important;
    }}

    /* ---- DATAFRAME ---- */
    [data-testid="stDataFrame"] {{
        border: 1px solid {bg_border};
        border-radius: 10px;
        overflow: hidden;
    }}

    /* ---- BUTTONS ---- */
    .stButton > button {{
        border-radius: 8px;
        font-weight: 600;
        font-size: 13px;
        border: 1px solid {bg_border};
        background-color: {bg_card};
        color: {text_primary};
        transition: all 0.15s ease;
    }}

    .stButton > button:hover {{
        border-color: {C['accent_blue']};
        color: {C['accent_blue']};
    }}

    /* ---- EXPANDER ---- */
    [data-testid="stExpander"] {{
        background-color: {bg_card};
        border: 1px solid {bg_border} !important;
        border-radius: 10px !important;
    }}

    details summary {{
        color: {text_primary} !important;
        font-weight: 600;
    }}

    /* ---- INPUT FIELDS ---- */
    .stTextInput > div > div > input {{
        background-color: {bg_input} !important;
        border: 1px solid {bg_border} !important;
        color: {text_primary} !important;
        border-radius: 8px !important;
    }}

    .stTextArea > div > div > textarea {{
        background-color: {bg_input} !important;
        border: 1px solid {bg_border} !important;
        color: {text_primary} !important;
        border-radius: 8px !important;
    }}

    .stNumberInput > div > div > input {{
        background-color: {bg_input} !important;
        border: 1px solid {bg_border} !important;
        color: {text_primary} !important;
        border-radius: 8px !important;
    }}

    /* ---- SELECTBOX ---- */
    .stSelectbox > div > div {{
        background-color: {bg_input} !important;
        border: 1px solid {bg_border} !important;
        color: {text_primary} !important;
        border-radius: 8px !important;
    }}

    /* ---- RADIO BUTTONS ---- */
    .stRadio > div {{
        gap: 4px;
    }}

    .stRadio label {{
        color: {text_primary} !important;
        padding: 6px 12px;
        border-radius: 6px;
        cursor: pointer;
    }}

    /* ---- TABS ---- */
    .stTabs [data-baseweb="tab-list"] {{
        background-color: {bg_card};
        border-radius: 8px;
        padding: 4px;
        gap: 4px;
    }}

    .stTabs [data-baseweb="tab"] {{
        background-color: transparent;
        color: {text_muted};
        border-radius: 6px;
        font-weight: 600;
    }}

    .stTabs [aria-selected="true"] {{
        background-color: {C['accent_blue']}22;
        color: {C['accent_blue']};
    }}

    /* ---- DIVIDER ---- */
    hr {{
        border: none;
        border-top: 1px solid {bg_border};
        margin: 16px 0;
    }}

    /* ---- SCROLLBAR ---- */
    ::-webkit-scrollbar {{ width: 5px; height: 5px; }}
    ::-webkit-scrollbar-track {{ background: {bg_app}; }}
    ::-webkit-scrollbar-thumb {{
        background: {bg_border};
        border-radius: 3px;
    }}
    ::-webkit-scrollbar-thumb:hover {{
        background: {text_muted};
    }}

    /* ---- CAPTION / SMALL TEXT ---- */
    .stCaption, small {{
        color: {text_muted} !important;
    }}

    /* ---- INFO / SUCCESS / ERROR BOXES ---- */
    .stAlert {{
        border-radius: 10px;
        border: 1px solid {bg_border};
    }}
    </style>
    """, unsafe_allow_html=True)


# ============================================
# HTML COMPONENT HELPERS
# All use pre-extracted variables to avoid
# nested f-string syntax errors
# ============================================
def card(content: str, C: dict,
         border_color: str = None,
         padding: str = "14px",
         margin: str = "0 0 8px 0") -> str:
    bg  = C['bg_card']
    bdr = C['bg_border']
    if border_color:
        b = f"border-left:3px solid {border_color};border:1px solid {border_color}33;"
    else:
        b = f"border:1px solid {bdr};"
    return (
        f'<div style="background:{bg};{b}'
        f'border-radius:10px;padding:{padding};'
        f'margin:{margin};">'
        f'{content}</div>'
    )


def badge(text: str, color: str) -> str:
    bg_c   = color + "18"
    bdr_c  = color + "50"
    return (
        f'<span style="background:{bg_c};color:{color};'
        f'border:1px solid {bdr_c};padding:2px 9px;'
        f'border-radius:20px;font-size:11px;font-weight:700;'
        f'letter-spacing:0.3px;white-space:nowrap;">'
        f'{text}</span>'
    )


def pill_signal(signal: str, C: dict) -> str:
    colors = {
        'BULLISH':  C['accent_green'],
        'BEARISH':  C['accent_red'],
        'CAUTION':  C['accent_yellow'],
        'PULLBACK': C['accent_blue'],
        'N/A':      C['text_muted'],
    }
    return badge(signal, colors.get(signal, C['text_muted']))


def pill_alignment(alignment: str, timeframe: str, C: dict) -> str:
    colors = {
        'bullish': C['accent_green'],
        'bearish': C['accent_red'],
        'N/A':     C['text_muted'],
    }
    color = colors.get(alignment, C['text_muted'])
    label = f"{timeframe} {alignment}".strip().upper()
    return badge(label, color)


def pill_structure(structure: str, C: dict) -> str:
    color_map = {
        'strong_uptrend':      C['accent_green'],
        'uptrend':             C['accent_green'],
        'weakening_uptrend':   C['accent_yellow'],
        'consolidation':       C['accent_blue'],
        'early_reversal':      C['accent_blue'],
        'extended':            C['accent_yellow'],
        'extremely_extended':  C['accent_red'],
        'strong_downtrend':    C['accent_red'],
        'downtrend':           C['accent_red'],
        'weakening_downtrend': C['accent_yellow'],
        'oversold_extended':   C['accent_yellow'],
        'mixed':               C['text_secondary'],
        'insufficient_data':   C['text_muted'],
    }
    emoji_map = {
        'strong_uptrend':      '🚀',
        'uptrend':             '📈',
        'weakening_uptrend':   '📈⚠️',
        'consolidation':       '↔️',
        'early_reversal':      '🔄',
        'extended':            '⚠️',
        'extremely_extended':  '🚨',
        'strong_downtrend':    '💥',
        'downtrend':           '📉',
        'weakening_downtrend': '📉⚠️',
        'oversold_extended':   '🔄',
        'mixed':               '🔀',
        'insufficient_data':   '❓',
    }
    color = color_map.get(structure, C['text_muted'])
    emoji = emoji_map.get(structure, '')
    label = f"{emoji} {structure.replace('_',' ').title()}"
    return badge(label, color)


def fmt_change(pct: float, C: dict) -> str:
    if pct is None:
        return f'<span style="color:{C["text_muted"]}">—</span>'
    color = C['accent_green'] if pct >= 0 else C['accent_red']
    arrow = "▲" if pct >= 0 else "▼"
    val   = abs(pct)
    return (
        f'<span style="color:{color};font-weight:700;">'
        f'{arrow} {val:.2f}%</span>'
    )


def pg_title(title: str, subtitle: str, C: dict):
    tp = C['text_primary']
    ts = C['text_secondary']
    sub = (
        f'<p style="color:{ts};font-size:13px;margin:4px 0 0 0;">'
        f'{subtitle}</p>'
        if subtitle else ""
    )
    st.markdown(
        f'<div style="margin-bottom:20px;">'
        f'<h1 style="color:{tp};font-size:26px;'
        f'font-weight:800;margin:0;letter-spacing:-0.5px;">'
        f'{title}</h1>{sub}</div>',
        unsafe_allow_html=True
    )


def sec_title(title: str, C: dict):
    ts = C['text_secondary']
    st.markdown(
        f'<p style="color:{ts};font-size:10px;font-weight:700;'
        f'text-transform:uppercase;letter-spacing:2px;'
        f'margin:18px 0 6px 0;">{title}</p>',
        unsafe_allow_html=True
    )


# ============================================
# DATA LOADING (cached)
# ============================================
@st.cache_data(ttl=60)
def load_watchlist_data():
    """
    Loads all watchlist data with current prices and SMA status.
    Never returns None — always returns a list (empty if error).
    """
    try:
        from app.data.database import get_db_session, Portfolio
        from app.analysis.relative_strength import get_rs_for_ticker

        # Get watchlist
        try:
            watchlist = get_active_watchlist() or []
        except Exception:
            return []

        if not watchlist:
            return []

        # Get active portfolio tickers directly from portfolio table
        try:
            db = get_db_session()
            active_holdings = db.query(Portfolio).filter(
                Portfolio.is_active == True,
                Portfolio.ticker != CASH_TICKER
            ).all()
            active_tickers = set(h.ticker for h in active_holdings)
            db.close()
        except Exception:
            active_tickers = set()

        enriched = []

        for item in watchlist:
            ticker = item['ticker']

            # Price data
            try:
                price_data = get_latest_price(ticker)
            except Exception:
                price_data = None

            # Change data
            try:
                chg_data = get_price_change_today(ticker)
            except Exception:
                chg_data = None

            # SMA data
            try:
                sma = get_sma_status(ticker)
            except Exception:
                sma = None

            # Structure
            structure = None
            try:
                daily_df = calculate_sma_for_ticker(
                    ticker, timeframe='daily', lookback_days=60
                )
                if not daily_df.empty:
                    trend     = classify_trend(daily_df)
                    structure = trend.get('structure')
            except Exception:
                pass

            # RS data
            rs_data = None
            try:
                rs_data = get_rs_for_ticker(ticker)
            except Exception:
                pass

            # in_portfolio from portfolio table
            in_portfolio = ticker in active_tickers

            enriched.append({
                'ticker':           ticker,
                'category':         item.get('category', ''),
                'sector':           item.get('sector', ''),
                'in_portfolio':     in_portfolio,
                'notes':            item.get('notes', ''),
                'price': (
                    price_data['close']
                    if price_data else None
                ),
                'change_pct': (
                    chg_data['price_change_pct']
                    if chg_data else None
                ),
                'volume_ratio': (
                    chg_data['volume_ratio']
                    if chg_data else None
                ),
                'daily_alignment': (
                    sma['daily']['alignment']
                    if sma and sma.get('daily') else None
                ),
                'weekly_alignment': (
                    sma['weekly']['alignment']
                    if sma and sma.get('weekly') else None
                ),
                'price_vs_sma20': (
                    sma['daily']['price_vs_sma20']
                    if sma and sma.get('daily') else None
                ),
                'combined_signal': (
                    sma['combined_signal']['signal']
                    if sma and sma.get('combined_signal')
                    else None
                ),
                'structure': structure,
                                'rs_20d': (
                    rs_data['rs_20d']
                    if rs_data else None
                ),
                'rs_10d': (
                    rs_data['rs_10d']
                    if rs_data else None
                ),
                'trade_score':      None,
            })

        return enriched

    except Exception as e:
        print(f"load_watchlist_data error: {e}")
        return []

@st.cache_data(ttl=60)
def load_alerts(hours=24):
    return get_recent_alerts(hours=hours, limit=100)


@st.cache_data(ttl=60)
def load_attention():
    return calculate_attention_scores()

@st.cache_data(ttl=3600)
def load_portfolio_performance(
    ticker: str,
    shares: float,
    entry_price: float
) -> dict:
    """
    Calculates historical performance for a holding
    over multiple time periods using stored price data.

    Returns dict with 1W, 1M, 3M, YTD, 1Y returns.
    """
    try:
        from app.data.market_data import get_price_history
        from datetime import date

        df = get_price_history(
            ticker, timeframe='daily', days=400
        )

        if df.empty:
            return {}

        current_price = float(df['close'].iloc[-1])
        current_value = current_price * shares
        cost_basis    = entry_price * shares

        def period_return(trading_days: int):
            if len(df) < trading_days + 1:
                return None
            past_price = float(
                df['close'].iloc[-(trading_days + 1)]
            )
            if past_price <= 0:
                return None
            pct = (current_price - past_price) / past_price * 100
            val = (current_price - past_price) * shares
            return {'pct': round(pct, 2), 'val': round(val, 2)}

        # YTD: from Jan 1 this year
        ytd_return = None
        try:
            year_start = date(date.today().year, 1, 1)
            df_copy    = df.copy()
            df_copy.index = df_copy.index.normalize()
            ytd_prices = df_copy[
                df_copy.index >= pd.Timestamp(year_start)
            ]
            if not ytd_prices.empty:
                ytd_start = float(ytd_prices['close'].iloc[0])
                if ytd_start > 0:
                    ytd_pct = (
                        (current_price - ytd_start)
                        / ytd_start * 100
                    )
                    ytd_val = (
                        (current_price - ytd_start) * shares
                    )
                    ytd_return = {
                        'pct': round(ytd_pct, 2),
                        'val': round(ytd_val, 2)
                    }
        except Exception:
            pass

        return {
            'current_price': current_price,
            'current_value': current_value,
            'cost_basis':    cost_basis,
            'pnl_total':     round(current_value - cost_basis, 2),
            'pnl_pct':       round(
                (current_value - cost_basis) / cost_basis * 100, 2
            ) if cost_basis > 0 else 0,
            '1W':  period_return(5),
            '1M':  period_return(21),
            '3M':  period_return(63),
            'YTD': ytd_return,
            '1Y':  period_return(252),
        }

    except Exception:
        return {}

# ============================================
# SIDEBAR
# ============================================
def render_sidebar(C: dict) -> str:
    with st.sidebar:
        tp = C['text_primary']
        ts = C['text_secondary']
        tm = C['text_muted']
        ap = C['accent_purple']
        ar = C['accent_red']
        ay = C['accent_yellow']
        ag = C['accent_green']

        # Logo
        st.markdown(
            f'<div style="padding:12px 0 4px 0;">'
            f'<div style="font-size:19px;font-weight:800;color:{tp};">'
            f'📡 Investment Radar</div>'
            f'<div style="font-size:10px;color:{ap};font-weight:700;'
            f'letter-spacing:2px;text-transform:uppercase;">'
            f'V0 — Radar</div></div>',
            unsafe_allow_html=True
        )

        # Theme toggle
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button(
            C['toggle_label'],
            use_container_width=True,
            key="theme_toggle"
        ):
            toggle_theme()
            st.rerun()

        st.markdown("---")

        page = st.radio(
            "Navigation",
            [
                "🏠  Overview",
                "📋  Watchlist",
                "🔍  Ticker Detail",
                "💼  Portfolio",
                "🔔  Alerts",
                "📅  Earnings Calendar",
                "📓  Trade Journal",
                "🔧  Settings",
            ],
            label_visibility="collapsed"
        )

        st.markdown("---")

        # Alert counts
        alerts    = load_alerts(hours=24)
        high_cnt  = sum(1 for a in alerts if a['priority'] == 'HIGH')
        med_cnt   = sum(1 for a in alerts if a['priority'] == 'MEDIUM')
        low_cnt   = sum(1 for a in alerts if a['priority'] == 'LOW')

        st.markdown(
            f'<div style="font-size:12px;color:{ts};line-height:2;">'
            f'<span style="color:{ar};">●</span> {high_cnt} High&nbsp;&nbsp;'
            f'<span style="color:{ay};">●</span> {med_cnt} Medium&nbsp;&nbsp;'
            f'<span style="color:{ag};">●</span> {low_cnt} Low'
            f'</div>',
            unsafe_allow_html=True
        )

        st.markdown("---")

        if st.button("🔄 Refresh Data", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

        now_str = datetime.now().strftime('%Y-%m-%d %H:%M')
        st.markdown(
            f'<div style="font-size:10px;color:{tm};'
            f'margin-top:8px;text-align:center;">'
            f'{now_str}</div>',
            unsafe_allow_html=True
        )

    return page


# ============================================
# PAGE 1: OVERVIEW
# ============================================
def render_overview(C: dict):
    """
    Redesigned overview page.
    Principle: answer 3 questions at first glance.
    1. Is anything urgent happening?
    2. How is my portfolio right now?
    3. What should I look at today?
    """

    # ---- COLORS ----
    tp  = C['text_primary']
    ts  = C['text_secondary']
    tm  = C['text_muted']
    ag  = C['accent_green']
    ar  = C['accent_red']
    ay  = C['accent_yellow']
    ab  = C['accent_blue']
    ap  = C['accent_purple']
    bg  = C['bg_card']
    bd  = C['bg_border']
    bg2 = C['bg_card2']

    # ---- LOAD DATA ----
    wl     = load_watchlist_data() or []
    alerts = load_alerts(hours=24) or []
    attn   = load_attention() or []

    high_alerts = [a for a in alerts if a['priority'] == 'HIGH']
    med_alerts  = [a for a in alerts if a['priority'] == 'MEDIUM']

    # ---- HEADER ----
    now_str  = datetime.now().strftime('%A, %d %B %Y')
    scan_str = "Run python main.py scan to update"

    # Try to get last scan time from most recent alert
    if alerts:
        last_alert_time = max(
            a['created_at'] for a in alerts
        )
        scan_str = (
            f"Last scan: "
            f"{last_alert_time.strftime('%Y-%m-%d %H:%M')}"
        )

    st.markdown(
        f'<div style="display:flex;justify-content:'
        f'space-between;align-items:flex-end;'
        f'margin-bottom:20px;">'
        f'<div>'
        f'<h1 style="color:{tp};font-size:26px;'
        f'font-weight:800;margin:0;">'
        f'📡 Investment Radar</h1>'
        f'<p style="color:{ts};font-size:13px;margin:2px 0 0 0;">'
        f'{now_str}</p>'
        f'</div>'
        f'<div style="text-align:right;">'
        f'<span style="color:{tm};font-size:11px;">'
        f'{scan_str}</span>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True
    )

    # ============================================
    # SECTION 1: URGENT ALERTS
    # Show HIGH alerts in full — not just a count
    # If no HIGH alerts → show a calm green status
    # ============================================
    if high_alerts:
        for alert in high_alerts:
            tkr      = alert['ticker']
            title_t  = alert['title']
            msg      = alert['message']
            atype    = alert['alert_type'].replace('_', ' ').title()
            time_str = alert['created_at'].strftime('%H:%M')

            # First line of message as summary
            msg_lines   = [
                l.strip() for l in msg.split('\n')
                if l.strip() and ':' in l
            ]
            summary_line = msg_lines[0] if msg_lines else ""

            st.markdown(
                f'<div style="background:{ar}12;'
                f'border:2px solid {ar};'
                f'border-radius:12px;padding:16px;'
                f'margin-bottom:12px;">'
                f'<div style="display:flex;justify-content:'
                f'space-between;align-items:flex-start;">'
                f'<div style="flex:1;">'
                f'<div style="color:{ar};font-size:11px;'
                f'font-weight:700;text-transform:uppercase;'
                f'letter-spacing:1px;margin-bottom:4px;">'
                f'🚨 URGENT ALERT</div>'
                f'<div style="color:{tp};font-size:16px;'
                f'font-weight:800;margin-bottom:4px;">'
                f'{title_t}</div>'
                f'<div style="color:{ts};font-size:12px;">'
                f'{summary_line}</div>'
                f'</div>'
                f'<div style="text-align:right;'
                f'min-width:80px;margin-left:12px;">'
                f'<div style="color:{tm};font-size:11px;">'
                f'{time_str}</div>'
                f'<div style="margin-top:6px;">'
                f'{badge(atype, ar)}</div>'
                f'</div>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True
            )
    else:
        # No high alerts — calm status indicator
        st.markdown(
            f'<div style="background:{ag}10;'
            f'border:1px solid {ag}40;'
            f'border-radius:10px;padding:12px 16px;'
            f'margin-bottom:12px;'
            f'display:flex;align-items:center;gap:10px;">'
            f'<span style="color:{ag};font-size:16px;">✓</span>'
            f'<span style="color:{ag};font-size:13px;'
            f'font-weight:600;">No urgent alerts today</span>'
            f'<span style="color:{tm};font-size:12px;'
            f'margin-left:8px;">'
            f'{len(med_alerts)} medium | '
            f'{len(alerts)} total in last 24h</span>'
            f'</div>',
            unsafe_allow_html=True
        )

    # ============================================
    # SECTION 2: PORTFOLIO SNAPSHOT
    # Always visible — these are your actual holdings
    # ============================================
    port_items = [t for t in wl if t['in_portfolio']]

    if port_items:
        st.markdown(
            f'<p style="color:{ts};font-size:10px;'
            f'font-weight:700;text-transform:uppercase;'
            f'letter-spacing:2px;margin:16px 0 8px 0;">'
            f'💼 MY PORTFOLIO</p>',
            unsafe_allow_html=True
        )

        cols = st.columns(len(port_items))

        for i, item in enumerate(port_items):
            with cols[i]:
                tkr    = item['ticker']
                pr     = item['price']
                ch     = item['change_pct']
                daily  = (item['daily_alignment'] or 'N/A').upper()
                weekly = (item['weekly_alignment'] or 'N/A').upper()
                vs20   = item.get('price_vs_sma20')
                sig    = item.get('combined_signal') or 'N/A'
                rs20   = item.get('rs_20d')

                # Colors
                ch_color = ag if (ch and ch >= 0) else ar

                # Status line — one line summary
                if sig == 'BULLISH':
                    status_color = ag
                    status_icon  = '↑'
                elif sig == 'BEARISH':
                    status_color = ar
                    status_icon  = '↓'
                elif sig == 'CAUTION':
                    status_color = ay
                    status_icon  = '⚠'
                else:
                    status_color = ab
                    status_icon  = '~'

                # Extension warning
                ext_warn = ""
                if vs20 and vs20 >= 25:
                    ext_warn = (
                        f'<div style="color:{ar};'
                        f'font-size:10px;font-weight:700;'
                        f'margin-top:4px;">⚠️ EXTENDED +{vs20:.0f}%'
                        f'</div>'
                    )
                elif vs20 and vs20 >= 15:
                    ext_warn = (
                        f'<div style="color:{ay};'
                        f'font-size:10px;margin-top:4px;">'
                        f'Extended +{vs20:.0f}%</div>'
                    )

                pr_disp  = f"${pr:.2f}" if pr else "—"
                ch_disp  = (
                    f"{ch:+.2f}%" if ch is not None else "—"
                )
                rs_disp  = (
                    f"RS {rs20:+.1f}%" if rs20 is not None else ""
                )

                st.markdown(
                    f'<div style="background:{bg};'
                    f'border:1px solid {ch_color}60;'
                    f'border-radius:10px;padding:14px;'
                    f'text-align:center;">'
                    f'<div style="color:{ts};font-size:10px;'
                    f'font-weight:700;text-transform:uppercase;'
                    f'letter-spacing:1px;">{tkr}</div>'
                    f'<div style="color:{tp};font-size:22px;'
                    f'font-weight:800;margin:4px 0 2px 0;">'
                    f'{pr_disp}</div>'
                    f'<div style="color:{ch_color};font-size:15px;'
                    f'font-weight:700;">{ch_disp}</div>'
                    f'<div style="color:{status_color};'
                    f'font-size:11px;margin-top:6px;">'
                    f'{status_icon} D:{daily} | W:{weekly}</div>'
                    f'<div style="color:{tm};font-size:10px;'
                    f'margin-top:2px;">{rs_disp}</div>'
                    f'{ext_warn}'
                    f'</div>',
                    unsafe_allow_html=True
                )

    # ============================================
    # SECTION 3 + 4: TWO COLUMNS
    # Left: Today's Radar (top tickers + reason)
    # Right: Market Pulse (sector rotation)
    # ============================================
    st.markdown(
        f'<div style="height:1px;background:{bd};'
        f'margin:16px 0;"></div>',
        unsafe_allow_html=True
    )

    left, right = st.columns([1.2, 0.8], gap="large")

    # ---- TODAY'S RADAR ----
    with left:
        st.markdown(
            f'<p style="color:{ts};font-size:10px;'
            f'font-weight:700;text-transform:uppercase;'
            f'letter-spacing:2px;margin-bottom:8px;">'
            f'🎯 TODAY\'S RADAR</p>',
            unsafe_allow_html=True
        )

        if attn:
            for i, item in enumerate(attn[:5], 1):
                score  = item['attention_score']
                ticker = item['ticker']
                is_p   = item['in_portfolio']
                cat    = item['category']
                reasons = item.get('reasons', [])

                td     = next(
                    (t for t in wl if t['ticker'] == ticker),
                    None
                )
                pr     = td['price']       if td else None
                ch     = td['change_pct']  if td else None
                sig    = td.get('combined_signal') if td else None
                rs20   = td.get('rs_20d')  if td else None
                score_v = None

                # Get cached trade score
                try:
                    from app.analysis.trade_score import (
                        get_cached_score
                    )
                    cached = get_cached_score(ticker)
                    if cached:
                        score_v = cached['score']
                except Exception:
                    pass

                # Build ONE LINE reason
                # Pick the most important reason
                reason_text = ""
                if reasons:
                    # Prioritize order
                    priority_keywords = [
                        'Weekly', 'FOMO', 'Danger',
                        'crossover', 'Portfolio', 'alerts',
                        'Volume', 'move', 'score'
                    ]
                    best_reason = reasons[0]
                    for kw in priority_keywords:
                        for r in reasons:
                            if kw.lower() in r.lower():
                                best_reason = r
                                break
                    # Clean up reason text
                    reason_text = (
                        best_reason
                        .replace('(+', '+')
                        .replace(')', '')
                        .split('(')[0]
                        .strip()
                    )

                # Colors
                ch_color = ag if (ch and ch >= 0) else ar
                pr_disp  = f"${pr:.2f}" if pr else "—"
                ch_disp  = (
                    f"{ch:+.2f}%" if ch is not None else "—"
                )

                # Score color (orange = needs attention, not bad)
                score_color = (
                    '#FF8C00' if score >= 70
                    else ab if score >= 40
                    else tm
                )

                # Signal badge
                sig_colors = {
                    'BULLISH':  ag,
                    'BEARISH':  ar,
                    'CAUTION':  ay,
                    'PULLBACK': ab,
                }
                sig_color = sig_colors.get(sig, tm)
                sig_badge = (
                    badge(sig, sig_color)
                    if sig and sig != 'N/A' else ""
                )
                port_dot = (
                    f'<span style="color:{ap};">● </span>'
                    if is_p else ""
                )

                # Trade score pill
                score_pill = ""
                if score_v is not None:
                    from app.analysis.trade_score import get_score_label
                    sl = get_score_label(score_v)
                    score_pill = (
                        f'<span style="background:{sl["css"]}18;'
                        f'color:{sl["css"]};border:1px solid '
                        f'{sl["css"]}50;padding:1px 7px;'
                        f'border-radius:20px;font-size:10px;'
                        f'font-weight:700;margin-left:4px;">'
                        f'{sl["emoji"]} {score_v}</span>'
                    )

                st.markdown(
                    f'<div style="background:{bg};'
                    f'border:1px solid {bd};'
                    f'border-radius:10px;padding:12px 14px;'
                    f'margin-bottom:6px;">'
                    f'<div style="display:flex;justify-content:'
                    f'space-between;align-items:center;">'
                    f'<div style="flex:1;">'
                    f'<div style="display:flex;align-items:'
                    f'center;gap:6px;margin-bottom:3px;">'
                    f'<span style="color:{tm};font-size:10px;'
                    f'font-weight:700;">#{i}</span>'
                    f'<span style="color:{tp};font-size:15px;'
                    f'font-weight:800;">{port_dot}{ticker}</span>'
                    f'{sig_badge}'
                    f'{score_pill}'
                    f'</div>'
                    f'<div style="color:{tm};font-size:11px;">'
                    f'{cat}'
                    f'{"&nbsp;·&nbsp;" + reason_text if reason_text else ""}'
                    f'</div>'
                    f'</div>'
                    f'<div style="text-align:right;">'
                    f'<div style="color:{tp};font-size:14px;'
                    f'font-weight:700;">{pr_disp}</div>'
                    f'<div style="color:{ch_color};font-size:13px;'
                    f'font-weight:700;">{ch_disp}</div>'
                    f'</div>'
                    f'</div>'
                    f'</div>',
                    unsafe_allow_html=True
                )
        else:
            st.markdown(
                f'<div style="color:{tm};text-align:center;'
                f'padding:30px;background:{bg};'
                f'border-radius:10px;">'
                f'Run a scan to populate today\'s radar'
                f'</div>',
                unsafe_allow_html=True
            )

    # ---- MARKET PULSE ----
    with right:
        st.markdown(
            f'<p style="color:{ts};font-size:10px;'
            f'font-weight:700;text-transform:uppercase;'
            f'letter-spacing:2px;margin-bottom:8px;">'
            f'🌡️ MARKET PULSE</p>',
            unsafe_allow_html=True
        )

        try:
            from app.analysis.relative_strength import (
                get_sector_rs_data
            )
            sector_data = get_sector_rs_data()

            if sector_data:
                for s in sector_data:
                    rs   = s.get('rs_20d')
                    if rs is None:
                        continue
                    etf  = s['ticker']
                    name = s['name'][:20]

                    if rs >= 5:
                        bar_color = ag
                    elif rs >= 1:
                        bar_color = ag + '99'
                    elif rs >= -1:
                        bar_color = ay
                    elif rs >= -5:
                        bar_color = ar + '99'
                    else:
                        bar_color = ar

                    bar_max = 20
                    bar_w   = min(
                        abs(rs) / bar_max * 100, 100
                    )

                    rs_str = f"{rs:+.1f}%"

                    st.markdown(
                        f'<div style="display:flex;'
                        f'align-items:center;'
                        f'margin-bottom:6px;gap:6px;">'
                        f'<span style="color:{tm};font-size:10px;'
                        f'width:38px;flex-shrink:0;">{etf}</span>'
                        f'<div style="flex:1;background:{bd};'
                        f'border-radius:3px;height:6px;">'
                        f'<div style="background:{bar_color};'
                        f'border-radius:3px;height:6px;'
                        f'width:{bar_w:.0f}%;"></div></div>'
                        f'<span style="color:{bar_color};'
                        f'font-size:11px;font-weight:700;'
                        f'width:46px;text-align:right;">'
                        f'{rs_str}</span>'
                        f'</div>',
                        unsafe_allow_html=True
                    )

                # Leader / Laggard summary
                if len(sector_data) >= 2:
                    leader  = sector_data[0]
                    laggard = sector_data[-1]
                    l_rs    = leader.get('rs_20d', 0) or 0
                    lg_rs   = laggard.get('rs_20d', 0) or 0

                    st.markdown(
                        f'<div style="margin-top:8px;'
                        f'padding-top:8px;border-top:1px solid {bd};">'
                        f'<span style="color:{ag};font-size:11px;">'
                        f'▲ {leader["ticker"]} +{l_rs:.1f}%</span>'
                        f'<span style="color:{tm};font-size:11px;'
                        f'margin:0 8px;">·</span>'
                        f'<span style="color:{ar};font-size:11px;">'
                        f'▼ {laggard["ticker"]} {lg_rs:.1f}%</span>'
                        f'</div>',
                        unsafe_allow_html=True
                    )
            else:
                st.markdown(
                    f'<div style="color:{tm};font-size:12px;">'
                    f'Run scan to calculate sector RS</div>',
                    unsafe_allow_html=True
                )
        except Exception as e:
            st.caption(f"Market pulse unavailable: {e}")

    # ============================================
    # SECTION 5: MEDIUM ALERTS (compact, below fold)
    # Not urgent but still worth knowing
    # ============================================
    if med_alerts:
        st.markdown(
            f'<div style="height:1px;background:{bd};'
            f'margin:16px 0;"></div>',
            unsafe_allow_html=True
        )
        st.markdown(
            f'<p style="color:{ts};font-size:10px;'
            f'font-weight:700;text-transform:uppercase;'
            f'letter-spacing:2px;margin-bottom:8px;">'
            f'⚡ MEDIUM ALERTS '
            f'<span style="color:{tm};font-weight:400;">'
            f'({len(med_alerts)} — click Alerts page for details)'
            f'</span></p>',
            unsafe_allow_html=True
        )

        # Show compact list — title only, no cards
        # User goes to Alerts page for details
        cols = st.columns(2)
        for i, alert in enumerate(med_alerts[:8]):
            col = cols[i % 2]
            with col:
                atype = (
                    alert['alert_type']
                    .replace('_', ' ')
                    .title()
                )
                time_str = alert['created_at'].strftime('%H:%M')
                st.markdown(
                    f'<div style="display:flex;'
                    f'justify-content:space-between;'
                    f'align-items:center;padding:6px 10px;'
                    f'background:{bg};border-radius:6px;'
                    f'margin-bottom:4px;'
                    f'border-left:3px solid {ay};">'
                    f'<span style="color:{tp};font-size:12px;'
                    f'flex:1;margin-right:8px;">'
                    f'{alert["title"][:55]}'
                    f'{"..." if len(alert["title"]) > 55 else ""}'
                    f'</span>'
                    f'<span style="color:{tm};font-size:10px;'
                    f'white-space:nowrap;">{time_str}</span>'
                    f'</div>',
                    unsafe_allow_html=True
                )

        if len(med_alerts) > 8:
            st.caption(
                f"+ {len(med_alerts) - 8} more — "
                f"see 🔔 Alerts page"
            )


# ============================================
# PAGE 2: WATCHLIST
# ============================================
def render_watchlist(C: dict):
    pg_title("📋 Watchlist", "Monitor and manage your tickers", C)

    tab_view, tab_manage = st.tabs(["📊 View", "➕ Manage"])

    # ============================================
    # TAB 1: VIEW
    # ============================================
    with tab_view:
        _render_watchlist_table(C)

    # ============================================
    # TAB 2: MANAGE
    # ============================================
    with tab_manage:
        _render_watchlist_manage(C)


def _render_watchlist_table(C: dict):
    """
    The watchlist table with filters and data.
    Reads from cached data for speed.
    """

    ag = C['accent_green']
    ar = C['accent_red']
    ay = C['accent_yellow']
    ab = C['accent_blue']
    tm = C['text_muted']
    tp = C['text_primary']
    ts = C['text_secondary']
    bg = C['bg_card']
    bd = C['bg_border']

    col_sync, col_search, _ = st.columns([1, 3, 2])
    with col_sync:
        if st.button("🔄 Sync", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
    with col_search:
        search_query = st.text_input(
            "Search",
            placeholder="🔍 Search ticker or category...",
            label_visibility="collapsed",
            key="wl_search"
        ).upper().strip()

    wl = load_watchlist_data() or []

    if not wl:
        st.info("No watchlist data. Run a scan first.")
        return

    # Apply search first
    if search_query:
        wl_filtered_by_search = [
            t for t in wl
            if (
                    search_query in t['ticker'].upper()
                    or search_query in t['category'].upper()
                    or search_query in t['sector'].upper()
            )
        ]
    else:
        wl_filtered_by_search = wl

    # ---- FILTERS ----
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        cats    = ['All'] + sorted(set(
            t['category'] for t in wl
        ))
        sel_cat = st.selectbox("Category", cats, key="wl_cat")
    with c2:
        sel_sig = st.selectbox(
            "Signal",
            ['All', 'BULLISH', 'BEARISH', 'CAUTION', 'PULLBACK'],
            key="wl_sig"
        )
    with c3:
        pf = st.selectbox(
            "Holdings",
            ['All', 'Portfolio Only', 'Watchlist Only'],
            key="wl_pf"
        )
    with c4:
        sb = st.selectbox(
            "Sort By",
            ['Score', 'Ticker', 'Change %', 'vs SMA20',
             'RS 20d', 'Category'],
            key="wl_sb"
        )

    # Apply filters
    f = wl_filtered_by_search.copy()
    if sel_cat != 'All':
        f = [t for t in f if t['category'] == sel_cat]
    if sel_sig != 'All':
        f = [t for t in f if t['combined_signal'] == sel_sig]
    if pf == 'Portfolio Only':
        f = [t for t in f if t['in_portfolio']]
    elif pf == 'Watchlist Only':
        f = [t for t in f if not t['in_portfolio']]

    # Sort
    if sb == 'Change %':
        f.sort(key=lambda x: x['change_pct'] or 0, reverse=True)
    elif sb == 'vs SMA20':
        f.sort(
            key=lambda x: x['price_vs_sma20'] or 0, reverse=True
        )
    elif sb == 'RS 20d':
        f.sort(key=lambda x: x['rs_20d'] or 0, reverse=True)
    elif sb == 'Category':
        f.sort(key=lambda x: x['category'])
    elif sb == 'Score':
        # Sort by cached score
        def get_score(item):
            try:
                from app.analysis.trade_score import get_cached_score
                cached = get_cached_score(item['ticker'])
                return cached['score'] if cached else 0
            except Exception:
                return 0
        f.sort(key=get_score, reverse=True)
    else:
        f.sort(key=lambda x: x['ticker'])

    total_label = (
        f"Showing {len(f)} of {len(wl_filtered_by_search)}"
        f" (filtered from {len(wl)} total)"
        if search_query or f != wl_filtered_by_search
        else f"Showing {len(f)} of {len(wl)} tickers"
    )
    st.caption(total_label)

    # ---- BUILD TABLE ----
    rows = []
    for item in f:
        ch   = item['change_pct']
        vs   = item['price_vs_sma20']
        rs20 = item.get('rs_20d')

        # Cached trade score
        score_val = None
        try:
            from app.analysis.trade_score import get_cached_score
            cached    = get_cached_score(item['ticker'])
            if cached:
                score_val = cached['score']
        except Exception:
            pass

        rows.append({
            '💼': '💼' if item['in_portfolio'] else '',
            'Ticker': item['ticker'],
            'Category': item['category'],
            'Price': (
                f"${item['price']:.2f}"
                if item['price'] else '—'
            ),
            'Change': (
                f"{ch:+.2f}%"
                if ch is not None else '—'
            ),
            'Daily': (item['daily_alignment'] or '—').upper(),
            'Weekly': (item['weekly_alignment'] or '—').upper(),
            'vs SMA20': (
                f"{vs:+.1f}%"
                if vs is not None else '—'
            ),
            'RS 20d': (
                f"{rs20:+.1f}%"
                if rs20 is not None else '⏳'
            ),
            'Score': (
                score_val
                if score_val is not None else '⏳'
            ),
            'Signal': item['combined_signal'] or '—',
        })

    if not rows:
        st.info("No tickers match the current filters.")
        return

    df = pd.DataFrame(rows)

    def cv(val):
        s = str(val)
        if s in ('—', 'N/A', ''):
            return f'color:{tm}'
        try:
            n = float(
                s.replace('%', '').replace('+', '')
                 .replace('$', '').replace(',', '')
            )
            if n > 0:
                return f'color:{ag};font-weight:600'
            if n < 0:
                return f'color:{ar};font-weight:600'
        except Exception:
            pass
        return f'color:{tp}'

    def ca(val):
        v = str(val).upper()
        if 'BULLISH' in v:
            return f'color:{ag};font-weight:700'
        if 'BEARISH' in v:
            return f'color:{ar};font-weight:700'
        return f'color:{tm}'

    def cs(val):
        m = {
            'BULLISH':  f'color:{ag};font-weight:700',
            'BEARISH':  f'color:{ar};font-weight:700',
            'CAUTION':  f'color:{ay};font-weight:700',
            'PULLBACK': f'color:{ab};font-weight:700',
        }
        return m.get(str(val), f'color:{tm}')

    def color_score(val):
        try:
            n = int(val)
            if n >= 81:
                return f'color:{ag};font-weight:700'
            if n >= 66:
                return f'color:{ag}'
            if n >= 51:
                return f'color:{ay}'
            if n >= 31:
                return f'color:#FF8C00'
            return f'color:{ar}'
        except Exception:
            return f'color:{tm}'

    styled = (
        df.style
        .map(cv,          subset=['Change', 'vs SMA20', 'RS 20d'])
        .map(ca,          subset=['Daily', 'Weekly'])
        .map(cs,          subset=['Signal'])
        .map(color_score, subset=['Score'])
        .set_properties(**{
            'background-color': bg,
            'color':            tp,
            'border-color':     bd,
            'font-size':        '13px',
        })
        .set_table_styles([{
            'selector': 'thead th',
            'props': [
                ('background-color', bg),
                ('color',            ts),
                ('font-size',        '11px'),
                ('text-transform',   'uppercase'),
                ('letter-spacing',   '1px'),
                ('border-bottom',    f'2px solid {bd}'),
                ('font-weight',      '700'),
            ]
        }])
    )

    st.dataframe(
        styled,
        use_container_width=True,
        hide_index=True,
        height=580
    )
    # Check if any tickers have pending data
    pending = [
        r['Ticker'] for r in rows
        if r.get('Score') == '⏳'
        or r.get('RS 20d') == '⏳'
    ]
    if pending:
        tm2 = C['text_muted']
        st.markdown(
            f'<div style="color:{tm2};font-size:11px;'
            f'margin-top:6px;">'
            f'⏳ {len(pending)} ticker(s) pending scan data: '
            f'{", ".join(pending[:5])}'
            f'{"..." if len(pending) > 5 else ""}'
            f' — Run python main.py scan to populate.'
            f'</div>',
            unsafe_allow_html=True
        )


def _render_watchlist_manage(C: dict):
    """
    Add and remove tickers from the watchlist.
    Fixed: new category input shows immediately.
    """

    ag = C['accent_green']
    ar = C['accent_red']
    ts = C['text_secondary']
    tm = C['text_muted']
    tp = C['text_primary']
    bd = C['bg_border']
    bg = C['bg_card']

    # ---- ADD TICKER ----
    st.markdown(
        f'<p style="color:{ts};font-size:11px;'
        f'font-weight:700;text-transform:uppercase;'
        f'letter-spacing:1px;margin-bottom:8px;">'
        f'ADD NEW TICKER</p>',
        unsafe_allow_html=True
    )

    # ============================================
    # IMPORTANT: Category selection is OUTSIDE
    # the form so it can react immediately when
    # user selects "+ New category"
    # ============================================
    ex_cats = get_all_categories()
    cat_options = ex_cats + ["+ New category"]

    c_col1, c_col2 = st.columns(2)

    with c_col1:
        selected_cat = st.selectbox(
            "Category",
            cat_options,
            key="new_ticker_cat_select"
        )

    # Show new category input immediately
    # when user selects "+ New category"
    new_cat_value = ""
    if selected_cat == "+ New category":
        with c_col2:
            new_cat_value = st.text_input(
                "Type new category name",
                placeholder="e.g. Quantum Computing",
                key="new_cat_input"
            )

    # Determine final category
    if selected_cat == "+ New category":
        final_category = new_cat_value.strip()
    else:
        final_category = selected_cat

    # ---- REST OF FORM ----
    with st.form("add_ticker_form", clear_on_submit=True):

        c1, c2 = st.columns(2)

        with c1:
            new_t = st.text_input(
                "Ticker Symbol",
                placeholder="e.g. AAPL"
            ).upper().strip()

        with c2:
            sector = st.text_input(
                "Sector",
                placeholder="e.g. Technology"
            )

        c3, c4 = st.columns(2)
        with c3:
            in_p = st.checkbox("Mark as Portfolio Holding")
        with c4:
            notes = st.text_area(
                "Investment Thesis (optional)",
                placeholder="Why are you watching this?",
                height=68
            )

        # Smaller submit button using columns
        _, btn_col, _ = st.columns([2, 1, 2])
        with btn_col:
            submitted = st.form_submit_button(
                "➕ Add",
                use_container_width=True
            )

        if submitted:
            if not new_t:
                st.error("Enter a ticker symbol")
            elif not final_category:
                st.error(
                    "Please type a name for your new category"
                    if selected_cat == "+ New category"
                    else "Select a category"
                )
            elif not sector:
                st.error("Enter a sector")
            else:
                with st.spinner(
                    f"Adding {new_t} and fetching data..."
                ):
                    r = add_ticker(
                        ticker=new_t,
                        category=final_category,
                        sector=sector,
                        in_portfolio=in_p,
                        notes=notes
                    )
                if r['success']:
                    st.success(f"✅ {r['message']}")
                    st.cache_data.clear()
                    st.rerun()
                else:
                    st.error(f"❌ {r['error']}")

    st.markdown("---")

    # ---- CURRENT WATCHLIST ----
    st.markdown(
        f'<p style="color:{ts};font-size:11px;'
        f'font-weight:700;text-transform:uppercase;'
        f'letter-spacing:1px;margin-bottom:8px;">'
        f'CURRENT WATCHLIST</p>',
        unsafe_allow_html=True
    )

    wl = load_watchlist_data() or []

    # Smaller filter — only takes 1/4 width
    filter_col, _ = st.columns([1, 3])
    with filter_col:
        cats = sorted(set(t['category'] for t in wl))
        cf   = st.selectbox(
            "Filter",
            ["All"] + cats,
            key="manage_cat",
            label_visibility="collapsed"
        )

    fw = (
        wl if cf == "All"
        else [t for t in wl if t['category'] == cf]
    )

    st.caption(f"{len(fw)} tickers shown")

    for item in fw:
        c1, c2, c3, c4 = st.columns([1, 3, 2, 1])

        with c1:
            pt = " 💼" if item['in_portfolio'] else ""
            st.markdown(
                f"**{item['ticker']}**{pt}"
            )
        with c2:
            st.caption(
                f"{item['category']} | {item['sector']}"
            )
        with c3:
            p  = item.get('price')
            ch = item.get('change_pct')
            if p:
                col = ag if (ch and ch >= 0) else ar
                chs = (
                    f"{ch:+.2f}%"
                    if ch is not None else ""
                )
                st.markdown(
                    f'<span style="color:{tp};">'
                    f'${p:.2f}</span> '
                    f'<span style="color:{col};">'
                    f'{chs}</span>',
                    unsafe_allow_html=True
                )
        with c4:
            # Dustbin icon for remove
            if st.button(
                "🗑️",
                key=f"rm_{item['ticker']}",
                help=f"Remove {item['ticker']}"
            ):
                r = remove_ticker(item['ticker'])
                if r['success']:
                    st.success(
                        f"✅ {item['ticker']} removed"
                    )
                    st.cache_data.clear()
                    st.rerun()
                else:
                    st.error(f"❌ {r['error']}")


# ============================================
# PAGE 3: TICKER DETAIL
# ============================================
def render_ticker_detail(C: dict):
    pg_title("🔍 Ticker Detail", "Deep dive into any ticker", C)

    wl  = load_watchlist_data()
    all_tickers = sorted([t['ticker'] for t in wl])
    sel = st.selectbox("Select Ticker", all_tickers, key="detail_t")

    if not sel:
        return

    td = next((t for t in wl if t['ticker'] == sel), None)
    if not td:
        st.error(f"No data for {sel}")
        return

    price  = td['price']
    change = td['change_pct']
    vs20   = td['price_vs_sma20']
    volr   = td['volume_ratio']

    st.markdown("---")

    # Get RS data for this ticker
    rs_data_detail = None
    try:
        from app.analysis.relative_strength import get_rs_for_ticker
        rs_data_detail = get_rs_for_ticker(sel)
    except Exception:
        pass

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    with c1:
        st.metric(
            f"{sel} Close",
            f"${price:.2f}" if price else "—",
            delta=(
                f"{change:+.2f}%"
                if change is not None else None
            ),
            delta_color="normal" if change and change >= 0 else "inverse"
        )
    with c2:
        st.metric("Volume", f"{volr:.2f}x" if volr else "—")
    with c3:
        st.metric("vs SMA20", f"{vs20:+.1f}%" if vs20 is not None else "—")
    with c4:
        rs20_val = rs_data_detail['rs_20d'] if rs_data_detail else None
        st.metric(
            "RS vs SPY (20d)",
            f"{rs20_val:+.1f}%" if rs20_val is not None else "—"
        )
    with c5:
        st.metric("Signal", td['combined_signal'] or "—")
    with c6:
        st.metric("Portfolio", "✅ YES" if td['in_portfolio'] else "No")

    st.markdown("---")
    # ---- EARNINGS BANNER ----
    try:
        from app.data.earnings_tracker import get_ticker_earnings
        earnings = get_ticker_earnings(sel)

        if earnings and earnings.get('next_earnings_date'):
            days = earnings.get('days_until')
            date_str = earnings['next_earnings_date'].strftime(
                '%Y-%m-%d'
            )
            etime = earnings.get('earnings_time', 'Unknown')

            if days is not None and days >= 0:
                if days <= 1:
                    banner_color = C['accent_red']
                    urgency      = "TODAY" if days == 0 else "TOMORROW"
                elif days <= 3:
                    banner_color = C['accent_yellow']
                    urgency      = f"IN {days} DAYS"
                elif days <= 7:
                    banner_color = C['accent_blue']
                    urgency      = f"IN {days} DAYS"
                else:
                    banner_color = C['text_muted']
                    urgency      = f"IN {days} DAYS"

                tp2 = C['text_primary']
                tm2 = C['text_muted']

                # Last EPS info
                eps_str = ""
                if earnings.get('last_eps_actual') is not None:
                    act  = earnings['last_eps_actual']
                    est  = earnings.get('last_eps_estimate')
                    surp = earnings.get('last_eps_surprise')
                    if est and surp:
                        beat = "BEAT" if surp > 0 else "MISS"
                        eps_str = (
                            f" | Last EPS: ${act:.2f} vs "
                            f"${est:.2f} ({beat} {abs(surp):.1f}%)"
                        )

                st.markdown(card(
                    f'<div style="display:flex;'
                    f'align-items:center;gap:12px;">'
                    f'<div style="font-size:20px;">📅</div>'
                    f'<div>'
                    f'<span style="color:{banner_color};'
                    f'font-size:14px;font-weight:800;">'
                    f'EARNINGS {urgency}</span>'
                    f'<span style="color:{tp2};font-size:13px;'
                    f'margin-left:8px;">{date_str} {etime}</span>'
                    f'<span style="color:{tm2};font-size:12px;">'
                    f'{eps_str}</span>'
                    f'</div></div>',
                    C, border_color=banner_color
                ), unsafe_allow_html=True)

    except Exception:
        pass

    tp = C['text_primary']
    ts = C['text_secondary']
    tm = C['text_muted']
    ag = C['accent_green']
    ar = C['accent_red']

    left, right = st.columns(2, gap="large")

    with left:
        sec_title("📐 SMA ANALYSIS", C)
        sma = get_sma_status(sel)

        if sma and sma['daily']:
            d    = sma['daily']
            s10  = d['sma10']
            s20  = d['sma20']
            sl10 = d['sma10_slope'] or 0
            sl20 = d['sma20_slope'] or 0
            vs   = d['price_vs_sma20'] or 0
            vc   = ag if vs >= 0 else ar
            ap   = pill_alignment(d['alignment'], 'Daily', C)

            st.markdown(card(
                f'<div style="color:{ts};font-size:10px;font-weight:700;'
                f'text-transform:uppercase;letter-spacing:1px;'
                f'margin-bottom:10px;">Daily</div>'
                f'<div style="display:flex;gap:24px;flex-wrap:wrap;">'
                f'<div><div style="color:{tm};font-size:10px;">SMA10</div>'
                f'<div style="color:{tp};font-size:17px;font-weight:700;">'
                f'{s10:.2f}</div>'
                f'<div style="color:{tm};font-size:10px;">'
                f'slope {sl10:+.3f}%</div></div>'
                f'<div><div style="color:{tm};font-size:10px;">SMA20</div>'
                f'<div style="color:{tp};font-size:17px;font-weight:700;">'
                f'{s20:.2f}</div>'
                f'<div style="color:{tm};font-size:10px;">'
                f'slope {sl20:+.3f}%</div></div>'
                f'<div><div style="color:{tm};font-size:10px;">vs SMA20</div>'
                f'<div style="color:{vc};font-size:17px;font-weight:700;">'
                f'{vs:+.1f}%</div></div>'
                f'<div><div style="color:{tm};font-size:10px;'
                f'margin-bottom:4px;">Align</div>{ap}</div>'
                f'</div>',
                C
            ), unsafe_allow_html=True)

        if sma and sma['weekly']:
            w   = sma['weekly']
            ws10 = w['sma10']
            ws20 = w['sma20']
            wap  = pill_alignment(w['alignment'], 'Weekly', C)

            st.markdown(card(
                f'<div style="color:{ts};font-size:10px;font-weight:700;'
                f'text-transform:uppercase;letter-spacing:1px;'
                f'margin-bottom:10px;">Weekly</div>'
                f'<div style="display:flex;gap:24px;flex-wrap:wrap;">'
                f'<div><div style="color:{tm};font-size:10px;">SMA10</div>'
                f'<div style="color:{tp};font-size:17px;font-weight:700;">'
                f'{ws10:.2f}</div></div>'
                f'<div><div style="color:{tm};font-size:10px;">SMA20</div>'
                f'<div style="color:{tp};font-size:17px;font-weight:700;">'
                f'{ws20:.2f}</div></div>'
                f'<div><div style="color:{tm};font-size:10px;'
                f'margin-bottom:4px;">Align</div>{wap}</div>'
                f'</div>',
                C
            ), unsafe_allow_html=True)

        if sma and sma['combined_signal']:
            cs   = sma['combined_signal']
            sc   = {
                'BULLISH':  ag, 'BEARISH': ar,
                'CAUTION':  C['accent_yellow'],
                'PULLBACK': C['accent_blue'],
            }.get(cs['signal'], tm)
            cpill = pill_signal(cs['signal'], C)
            cdesc = cs['description']

            st.markdown(card(
                f'<div style="display:flex;align-items:center;gap:10px;">'
                f'<div><div style="color:{tm};font-size:10px;'
                f'margin-bottom:4px;">Combined</div>{cpill}</div>'
                f'<div style="color:{ts};font-size:12px;flex:1;">'
                f'{cdesc}</div></div>',
                C, border_color=sc
            ), unsafe_allow_html=True)

    with right:
        sec_title("📊 TREND STRUCTURE", C)

        for tf, days, lbl in [('daily', 60, 'Daily'), ('weekly', 365, 'Weekly')]:
            df_t = calculate_sma_for_ticker(sel, timeframe=tf, lookback_days=days)
            if not df_t.empty:
                tr = classify_trend(df_t)
                struct_val = tr.get('structure', 'mixed')
                conf = tr.get('confidence', 0)
                desc = tr.get('description', '')
                sigs = tr.get('signals', [])
                sc = {
                    'strong_uptrend': ag,
                    'uptrend': ag,
                    'weakening_uptrend': C['accent_yellow'],
                    'consolidation': C['accent_blue'],
                    'early_reversal': C['accent_blue'],
                    'extended': C['accent_yellow'],
                    'extremely_extended': ar,
                    'strong_downtrend': ar,
                    'downtrend': ar,
                    'weakening_downtrend': C['accent_yellow'],
                    'oversold_extended': C['accent_yellow'],
                }.get(struct_val, tm)
                spill = pill_structure(struct_val, C)

                sh = ""
                for sig in sigs:
                    is_b = any(
                        w in sig.lower()
                        for w in ['above', 'up', 'higher', 'bullish']
                    )
                    is_r = any(
                        w in sig.lower()
                        for w in ['below', 'down', 'lower', 'bearish']
                    )
                    dot = (
                        f'<span style="color:{ag}">✓</span>' if is_b else
                        f'<span style="color:{ar}">✗</span>' if is_r else
                        f'<span style="color:{tm}">→</span>'
                    )
                    sh += (
                        f'<div style="color:{ts};font-size:12px;'
                        f'margin:2px 0;">{dot} {sig}</div>'
                    )

                st.markdown(card(
                    f'<div style="margin-bottom:6px;">'
                    f'<span style="color:{tm};font-size:10px;'
                    f'font-weight:700;text-transform:uppercase;'
                    f'letter-spacing:1px;">{lbl}</span>'
                    f'<span style="margin-left:8px;">{spill}</span>'
                    f'<span style="color:{tm};font-size:10px;'
                    f'margin-left:8px;">conf: {conf}%</span>'
                    f'</div>'
                    f'<div style="color:{ts};font-size:12px;'
                    f'font-style:italic;margin-bottom:6px;">{desc}</div>'
                    f'{sh}',
                    C, border_color=sc
                ), unsafe_allow_html=True)
    # ---- TRADE SCORE ----
    sec_title("🎯 TRADE SCORE", C)

    try:
        from app.analysis.trade_score import (
            calculate_trade_score,
            get_score_label
        )

        score_data = calculate_trade_score(sel)
        score      = score_data['score']
        label      = score_data['label']
        emoji      = score_data['emoji']
        css_color  = score_data['css_color']
        breakdown  = score_data['breakdown']
        penalties  = score_data['penalties']

        tp2 = C['text_primary']
        ts2 = C['text_secondary']
        tm2 = C['text_muted']
        bd2 = C['bg_border']

        # Main score display
        bar_width = score

        st.markdown(card(
            f'<div style="display:flex;align-items:center;gap:20px;">'
            f'<div style="text-align:center;min-width:80px;">'
            f'<div style="color:{css_color};font-size:42px;'
            f'font-weight:900;line-height:1;">{score}</div>'
            f'<div style="color:{tm2};font-size:11px;">/100</div>'
            f'</div>'
            f'<div style="flex:1;">'
            f'<div style="color:{css_color};font-size:18px;'
            f'font-weight:800;margin-bottom:8px;">'
            f'{emoji} {label}</div>'
            f'<div style="background:{bd2};border-radius:4px;'
            f'height:8px;width:100%;">'
            f'<div style="background:{css_color};border-radius:4px;'
            f'height:8px;width:{bar_width}%;'
            f'transition:width 0.3s;"></div>'
            f'</div>'
            f'<div style="color:{tm2};font-size:11px;margin-top:6px;">'
            f'Technical setup confidence — not a buy/sell signal</div>'
            f'</div>'
            f'</div>',
            C, border_color=css_color
        ), unsafe_allow_html=True)

        # Category breakdown
        cols = st.columns(4)
        cat_keys = [
            'sma_alignment',
            'price_structure',
            'volume',
            'relative_strength'
        ]

        for i, key in enumerate(cat_keys):
            cat = breakdown.get(key, {})
            cat_score = cat.get('score', 0)
            cat_max   = cat.get('max', 0)
            cat_label = cat.get('label', key)
            cat_pct   = (
                cat_score / cat_max * 100
                if cat_max > 0 else 0
            )
            cat_color = (
                C['accent_green']  if cat_pct >= 70
                else C['accent_yellow'] if cat_pct >= 40
                else C['accent_red']
            )

            with cols[i]:
                st.markdown(card(
                    f'<div style="text-align:center;">'
                    f'<div style="color:{tm2};font-size:10px;'
                    f'font-weight:700;text-transform:uppercase;'
                    f'letter-spacing:1px;margin-bottom:6px;">'
                    f'{cat_label}</div>'
                    f'<div style="color:{cat_color};font-size:20px;'
                    f'font-weight:800;">'
                    f'{cat_score}<span style="color:{tm2};'
                    f'font-size:12px;">/{cat_max}</span>'
                    f'</div></div>',
                    C, border_color=cat_color, padding="12px"
                ), unsafe_allow_html=True)

        # Signal breakdown (expandable)
        with st.expander("📋 Signal Details", expanded=False):
            for key in cat_keys:
                cat      = breakdown.get(key, {})
                cat_sigs = cat.get('signals', [])
                cat_lbl  = cat.get('label', key)

                if cat_sigs:
                    st.markdown(
                        f'<p style="color:{ts2};font-size:11px;'
                        f'font-weight:700;text-transform:uppercase;'
                        f'letter-spacing:1px;margin:12px 0 4px 0;">'
                        f'{cat_lbl}</p>',
                        unsafe_allow_html=True
                    )
                    for sig in cat_sigs:
                        result  = sig.get('result')
                        pts     = sig.get('points', 0)
                        sig_txt = sig.get('signal', '')

                        if result is True:
                            dot   = f'<span style="color:{C["accent_green"]};">✓</span>'
                            pts_c = C['accent_green']
                        elif result is False:
                            dot   = f'<span style="color:{C["accent_red"]};">✗</span>'
                            pts_c = C['text_muted']
                        else:
                            dot   = f'<span style="color:{C["text_muted"]};">○</span>'
                            pts_c = C['text_muted']

                        pts_str = (
                            f'+{pts}' if pts > 0 else str(pts)
                        )

                        st.markdown(
                            f'<div style="display:flex;'
                            f'justify-content:space-between;'
                            f'padding:3px 0;border-bottom:'
                            f'1px solid {C["bg_border"]};">'
                            f'<span style="color:{ts2};'
                            f'font-size:12px;">'
                            f'{dot}&nbsp;{sig_txt}</span>'
                            f'<span style="color:{pts_c};'
                            f'font-size:12px;font-weight:700;">'
                            f'{pts_str} pts</span>'
                            f'</div>',
                            unsafe_allow_html=True
                        )

            # Show penalties
            if penalties:
                st.markdown(
                    f'<p style="color:{C["accent_red"]};'
                    f'font-size:11px;font-weight:700;'
                    f'text-transform:uppercase;'
                    f'letter-spacing:1px;margin:12px 0 4px 0;">'
                    f'PENALTIES</p>',
                    unsafe_allow_html=True
                )
                for pen in penalties:
                    st.markdown(
                        f'<div style="display:flex;'
                        f'justify-content:space-between;'
                        f'padding:3px 0;">'
                        f'<span style="color:{C["accent_red"]};'
                        f'font-size:12px;">'
                        f'⚠️ {pen["reason"]}</span>'
                        f'<span style="color:{C["accent_red"]};'
                        f'font-size:12px;font-weight:700;">'
                        f'{pen["points"]} pts</span>'
                        f'</div>',
                        unsafe_allow_html=True
                    )

        # LLM interpretation button (placeholder for now)
        col_llm, col_note = st.columns([2, 4])
        with col_llm:
            if st.button(
                "🤖 Get AI Interpretation",
                key=f"llm_score_{sel}",
                help="Requires Gemini API (configure on cloud deployment)"
            ):
                gemini_key = config.GEMINI_API_KEY
                if gemini_key and gemini_key != 'your_gemini_key_here':
                    with st.spinner("Asking Gemini..."):
                        try:
                            from app.news.catalyst_engine import call_gemini
                            prompt = _build_score_prompt(sel, score_data)
                            response = call_gemini(prompt)
                            if response:
                                st.markdown(card(
                                    f'<div style="color:{tp2};'
                                    f'font-size:13px;line-height:1.6;">'
                                    f'🤖 <strong>AI Interpretation</strong>'
                                    f'<br><br>{response}</div>',
                                    C, border_color=C['accent_purple']
                                ), unsafe_allow_html=True)
                            else:
                                st.warning("AI did not respond.")
                        except Exception as e:
                            st.warning(f"AI unavailable: {e}")
                else:
                    st.info(
                        "Configure GEMINI_API_KEY to enable "
                        "AI interpretation."
                    )
        with col_note:
            st.caption(
                "AI interpretation uses only technical data "
                "calculated by this system. "
                "Always apply your own judgment."
            )

    except Exception as e:
        st.caption(f"Trade score unavailable: {e}")

    if td.get('notes'):
        sec_title("📝 INVESTMENT THESIS", C)
        ts2  = C['text_secondary']
        note = td['notes']
        st.markdown(
            card(
                f'<div style="color:{ts2};font-size:14px;">{note}</div>',
                C
            ),
            unsafe_allow_html=True
        )
    # ---- CATALYST ANALYSIS ----
    # ---- CATALYST ANALYSIS ----
    sec_title("🔎 LATEST CATALYST ANALYSIS", C)

    try:
        from app.news.catalyst_engine import (
            get_latest_catalyst, analyze_catalyst,
            format_catalyst_for_notification
        )
        from app.news.news_fetcher import get_recent_news

        # Manual trigger button
        col_btn, col_info = st.columns([2, 4])
        with col_btn:
            run_analysis = st.button(
                "🔎 Run Catalyst Analysis Now",
                key=f"catalyst_{sel}",
                help=(
                    "Fetches latest news and asks Gemini "
                    "to interpret the catalyst"
                )
            )
        with col_info:
            st.caption(
                "Automatically runs when a stock moves >=5%. "
                "Click to run manually on any ticker."
            )

        if run_analysis:
            with st.spinner(
                    f"Fetching news and analyzing {sel}..."
            ):
                change_data = get_price_change_today(sel)
                change_pct = (
                    change_data['price_change_pct']
                    if change_data else 0
                )
                analysis = analyze_catalyst(
                    ticker=sel,
                    price_change_pct=change_pct,
                    hours_back=72
                )
            st.success("✅ Analysis complete")
            st.cache_data.clear()

        catalyst = get_latest_catalyst(sel)

        if catalyst:
            analysis_date = catalyst['analysis_date']
            date_str = (
                analysis_date.strftime('%Y-%m-%d %H:%M')
                if analysis_date else 'Unknown'
            )

            cl = {
                'COMPANY_SPECIFIC': C['accent_green'],
                'SECTOR_WIDE': C['accent_blue'],
                'MARKET_WIDE': C['accent_yellow'],
                'MACRO': C['accent_yellow'],
                'TECHNICAL': C['text_muted'],
                'UNKNOWN': C['text_muted'],
            }.get(catalyst['classification'], C['text_muted'])

            tp2 = C['text_primary']
            ts2 = C['text_secondary']
            tm2 = C['text_muted']
            no_news = catalyst.get('no_news_found', False)

            summary_display = (
                "No confirmed news catalyst found in provided sources."
                if no_news
                else catalyst['catalyst_summary']
            )

            conf = catalyst['confidence']
            classif = catalyst['classification'].replace('_', ' ')
            sources = catalyst['sources'] or 'None'
            sentiment = catalyst['sentiment']
            n_count = catalyst['news_count']

            sent_color = {
                'POSITIVE': C['accent_green'],
                'NEGATIVE': C['accent_red'],
                'NEUTRAL': C['text_muted'],
                'MIXED': C['accent_yellow'],
            }.get(sentiment, C['text_muted'])

            class_badge = badge(classif, cl)
            sent_badge = badge(sentiment, sent_color)

            st.markdown(card(
                f'<div style="margin-bottom:10px;">'
                f'{class_badge}&nbsp;{sent_badge}'
                f'<span style="color:{tm2};font-size:11px;'
                f'margin-left:10px;">confidence: {conf}% | '
                f'{date_str} | {n_count} article(s)</span>'
                f'</div>'
                f'<div style="color:{tp2};font-size:13px;'
                f'font-weight:600;margin-bottom:8px;">'
                f'{summary_display}</div>'
                f'<div style="color:{tm2};font-size:11px;">'
                f'Sources: {sources}</div>'
                f'<div style="color:{tm2};font-size:10px;'
                f'margin-top:6px;font-style:italic;">'
                f'AI interpretation of provided news only. '
                f'Verify before acting.</div>',
                C, border_color=cl
            ), unsafe_allow_html=True)

        else:
            st.markdown(
                card(
                    f'<div style="color:{C["text_muted"]};'
                    f'font-size:13px;">'
                    f'No catalyst analysis yet.<br>'
                    f'Click "Run Catalyst Analysis Now" above '
                    f'to fetch news and analyze this ticker.'
                    f'</div>',
                    C
                ),
                unsafe_allow_html=True
            )

        # Recent news articles
        news_items = get_recent_news(sel, hours=72)
        if news_items:
            sec_title("📰 RECENT NEWS", C)
            for news in news_items[:5]:
                pub = news.get('published_at')
                pub_str = (
                    pub.strftime('%Y-%m-%d %H:%M')
                    if pub else 'Unknown date'
                )
                title_n = news['title']
                source_n = news['source'] or 'Unknown'
                url_n = news['url'] or ''

                url_html = (
                    f'<div><a href="{url_n}" target="_blank" '
                    f'style="color:{C["accent_blue"]};'
                    f'font-size:11px;">Read article →</a></div>'
                    if url_n else ""
                )

                st.markdown(card(
                    f'<div style="color:{C["text_primary"]};'
                    f'font-size:13px;font-weight:600;">'
                    f'{title_n}</div>'
                    f'<div style="color:{C["text_muted"]};'
                    f'font-size:11px;margin-top:4px;">'
                    f'{source_n} | {pub_str}</div>'
                    f'{url_html}',
                    C
                ), unsafe_allow_html=True)

    except Exception as e:
        st.caption(f"Catalyst analysis unavailable: {e}")
    # ---- INSIDER ACTIVITY ----
    sec_title("🏛️ INSIDER ACTIVITY (Last 90 Days)", C)

    try:
        from app.data.insider_tracker import (
            get_insider_summary,
            INSIDER_TRACKABLE_TICKERS
        )

        if sel in INSIDER_TRACKABLE_TICKERS:
            insider = get_insider_summary(sel, days_back=90)

            ag2 = C['accent_green']
            ar2 = C['accent_red']
            ay2 = C['accent_yellow']
            tm2 = C['text_muted']
            tp2 = C['text_primary']
            ts2 = C['text_secondary']

            if insider['has_data']:
                signal = insider['signal']
                signal_color = {
                    'ACCUMULATING': ag2,
                    'NET BUYING':   ag2,
                    'MIXED':        ay2,
                    'NET SELLING':  ar2,
                    'SELLING':      ar2,
                    'NO ACTIVITY':  tm2,
                }.get(signal, tm2)

                bought = insider['total_bought']
                sold   = insider['total_sold']
                bc     = insider['buy_count']
                sc2    = insider['sell_count']

                bought_str = (
                    f"${bought:,.0f} ({bc} txns)"
                    if bought > 0 else "None"
                )
                sold_str = (
                    f"${sold:,.0f} ({sc2} txns)"
                    if sold > 0 else "None"
                )

                st.markdown(card(
                    f'<div style="display:flex;'
                    f'align-items:center;gap:16px;'
                    f'margin-bottom:10px;">'
                    f'<div>'
                    f'<div style="color:{tm2};font-size:10px;">'
                    f'NET SIGNAL</div>'
                    f'{badge(signal, signal_color)}'
                    f'</div>'
                    f'<div>'
                    f'<div style="color:{tm2};font-size:10px;">'
                    f'BOUGHT</div>'
                    f'<div style="color:{ag2};font-size:13px;'
                    f'font-weight:700;">{bought_str}</div>'
                    f'</div>'
                    f'<div>'
                    f'<div style="color:{tm2};font-size:10px;">'
                    f'SOLD</div>'
                    f'<div style="color:{ar2};font-size:13px;'
                    f'font-weight:700;">{sold_str}</div>'
                    f'</div>'
                    f'</div>',
                    C, border_color=signal_color
                ), unsafe_allow_html=True)

                # Recent transactions
                txs = insider['transactions'][:8]
                if txs:
                    for tx in txs:
                        tx_type  = tx['transaction_type']
                        tx_color = ag2 if tx_type == 'BUY' else ar2
                        tx_emoji = "🟢" if tx_type == 'BUY' else "🔴"

                        name  = tx.get('insider_name', 'Unknown')
                        title_t = tx.get('insider_title', '')
                        val   = tx.get('total_value')
                        val_str = (
                            f"${val:,.0f}"
                            if val else "value N/A"
                        )
                        shares = tx.get('shares')
                        sh_str = (
                            f"{shares:,.0f} shares"
                            if shares else ""
                        )
                        d_str = (
                            tx['transaction_date'].strftime(
                                '%Y-%m-%d'
                            )
                            if tx.get('transaction_date') else '—'
                        )

                        st.markdown(card(
                            f'<div style="display:flex;'
                            f'justify-content:space-between;'
                            f'align-items:center;">'
                            f'<div>'
                            f'<span style="color:{tx_color};'
                            f'font-size:12px;font-weight:700;">'
                            f'{tx_emoji} {tx_type}</span>'
                            f'<span style="color:{tp2};'
                            f'font-size:12px;margin-left:8px;">'
                            f'{name}</span>'
                            f'<span style="color:{tm2};'
                            f'font-size:11px;margin-left:6px;">'
                            f'{title_t}</span>'
                            f'</div>'
                            f'<div style="text-align:right;">'
                            f'<div style="color:{tx_color};'
                            f'font-size:13px;font-weight:700;">'
                            f'{val_str}</div>'
                            f'<div style="color:{tm2};'
                            f'font-size:11px;">'
                            f'{sh_str} | {d_str}</div>'
                            f'</div>'
                            f'</div>',
                            C
                        ), unsafe_allow_html=True)

            else:
                st.markdown(
                    card(
                        f'<div style="color:{tm2};font-size:13px;">'
                        f'No insider transactions found in '
                        f'last 90 days. Run a scan to fetch data.'
                        f'</div>',
                        C
                    ),
                    unsafe_allow_html=True
                )
        else:
            st.caption(
                f"{sel} is not tracked for insider activity "
                f"(international or limited SEC filing history)."
            )

    except Exception as e:
        st.caption(f"Insider data unavailable: {e}")

    sec_title(f"🔔 RECENT ALERTS — {sel}", C)
    all_a = get_recent_alerts(hours=168, limit=100)
    t_alerts = [a for a in all_a if a['ticker'] == sel]

    if t_alerts:
        for a in t_alerts[:8]:
            color = {
                'HIGH': ar, 'MEDIUM': C['accent_yellow'],
                'LOW':  C['accent_blue'],
            }.get(a['priority'], tm)
            ts_str = a['created_at'].strftime('%Y-%m-%d %H:%M')
            at_str = a['alert_type'].replace('_', ' ').title()
            ttl    = a['title']

            st.markdown(card(
                f'<div style="color:{tp};font-size:13px;'
                f'font-weight:600;">{ttl}</div>'
                f'<div style="color:{tm};font-size:11px;'
                f'margin-top:4px;">{ts_str} | {at_str}</div>',
                C, border_color=color
            ), unsafe_allow_html=True)
    else:
        st.info(f"No recent alerts for {sel}")


# ============================================
# PAGE 4: PORTFOLIO VIEW
# ============================================
def render_portfolio(C: dict):
    """
    Merged portfolio page with 3 tabs.
    Overview | Holdings | Edit
    """
    pg_title("💼 Portfolio", "Track your positions and performance", C)

    tab_overview, tab_holdings, tab_edit = st.tabs([
        "📊 Overview",
        "💰 Holdings",
        "✏️ Edit"
    ])

    with tab_overview:
        _render_portfolio_overview(C)

    with tab_holdings:
        _render_portfolio_holdings(C)

    with tab_edit:
        _render_portfolio_edit(C)


# ============================================
# TAB 1: PORTFOLIO OVERVIEW
# ============================================
def _render_portfolio_overview(C: dict):
    """
    Portfolio overview with accurate whole-account performance.
    Uses daily snapshots for performance calculation.
    Pie chart for allocation (no duplicate bar).
    """

    summary  = get_portfolio_summary()
    holdings = summary['holdings']

    ag = C['accent_green']
    ar = C['accent_red']
    ay = C['accent_yellow']
    ab = C['accent_blue']
    ap = C['accent_purple']
    tp = C['text_primary']
    ts = C['text_secondary']
    tm = C['text_muted']
    bg = C['bg_card']
    bd = C['bg_border']

    if not holdings:
        st.markdown(
            f'<div style="text-align:center;padding:60px;">'
            f'<div style="font-size:40px;margin-bottom:12px;">'
            f'💼</div>'
            f'<div style="color:{tp};font-size:18px;'
            f'font-weight:700;margin-bottom:8px;">'
            f'No holdings yet</div>'
            f'<div style="color:{tm};font-size:13px;">'
            f'Go to ✏️ Edit tab to add your cash '
            f'and stock positions</div>'
            f'</div>',
            unsafe_allow_html=True
        )
        return

    # ---- TOP METRICS ----
    tv     = summary['total_current_value']
    cash_v = summary['cash_value']
    cash_p = summary['cash_pct']
    inv_v  = summary['invested_value']
    inv_p  = summary['invested_pct']
    pnl_v  = summary.get('invested_pnl')
    pnl_p  = summary.get('invested_pnl_pct')

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.metric(
            "Total Portfolio",
            f"${tv:,.2f}" if tv else "—"
        )
    with c2:
        st.metric(
            "💵 Cash",
            f"${cash_v:,.2f}" if cash_v else "$0",
            delta=f"{cash_p:.1f}% of total"
        )
    with c3:
        st.metric(
            "📈 Invested",
            f"${inv_v:,.2f}" if inv_v else "$0",
            delta=f"{inv_p:.1f}% of total"
        )
    with c4:
        if pnl_v is not None:
            st.metric(
                "Unrealised P&L",
                f"${pnl_v:+,.2f}",
                delta=f"{pnl_p:+.2f}%",
                delta_color=(
                    "normal" if pnl_v >= 0 else "inverse"
                )
            )
        else:
            st.metric("Unrealised P&L", "—")
    with c5:
        st.metric(
            "# Positions",
            summary['total_holdings']
        )

    st.markdown("<br>", unsafe_allow_html=True)

    # ---- PORTFOLIO GROWTH (from snapshots) ----
    st.markdown(
        f'<p style="color:{ts};font-size:10px;'
        f'font-weight:700;text-transform:uppercase;'
        f'letter-spacing:2px;margin-bottom:8px;">'
        f'TOTAL ACCOUNT PERFORMANCE</p>',
        unsafe_allow_html=True
    )

    try:
        from app.data.portfolio_manager import (
            get_portfolio_performance
        )
        perf = get_portfolio_performance()
    except Exception:
        perf = {}

    p_labels = ['1W', '1M', '3M', 'YTD', '1Y']
    p_cols   = st.columns(5)

    has_any_perf = any(perf.get(p) for p in p_labels)

    for i, label in enumerate(p_labels):
        with p_cols[i]:
            data = perf.get(label)
            if data:
                pct      = data['pct']
                val      = data['val']
                col      = ag if pct >= 0 else ar
                sign     = '+' if pct >= 0 else ''
                val_sign = '+' if val >= 0 else ''

                st.markdown(
                    f'<div style="background:{bg};'
                    f'border:1px solid '
                    f'{"" + col + "60" if True else bd};'
                    f'border-radius:10px;padding:14px;'
                    f'text-align:center;">'
                    f'<div style="color:{tm};font-size:10px;'
                    f'font-weight:700;text-transform:uppercase;'
                    f'letter-spacing:1px;margin-bottom:6px;">'
                    f'{label}</div>'
                    f'<div style="color:{col};font-size:20px;'
                    f'font-weight:800;">'
                    f'{sign}{pct:.1f}%</div>'
                    f'<div style="color:{col};font-size:11px;'
                    f'margin-top:3px;">'
                    f'{val_sign}${abs(val):,.0f}</div>'
                    f'</div>',
                    unsafe_allow_html=True
                )
            else:
                st.markdown(
                    f'<div style="background:{bg};'
                    f'border:1px solid {bd};'
                    f'border-radius:10px;padding:14px;'
                    f'text-align:center;'
                    f'opacity:0.6;">'
                    f'<div style="color:{tm};font-size:10px;'
                    f'font-weight:700;text-transform:uppercase;'
                    f'letter-spacing:1px;margin-bottom:6px;">'
                    f'{label}</div>'
                    f'<div style="color:{tm};font-size:18px;">'
                    f'—</div>'
                    f'<div style="color:{tm};font-size:10px;">'
                    f'building...</div>'
                    f'</div>',
                    unsafe_allow_html=True
                )

    if not has_any_perf:
        st.caption(
            "📸 Account performance tracks from your first scan. "
            "Run python main.py scan daily to build history. "
            "1W needs 5 days · 1M needs 21 days · "
            "Tracks total account: cash + stocks combined."
        )
    else:
        st.caption(
            "Total account value over time — cash + stocks. "
            "Starts from your first scan on this platform. "
            "YTD = from Jan 1 this year."
        )

    st.markdown("<br>", unsafe_allow_html=True)

    # ---- PIE CHART ONLY (no bar) ----
    st.markdown(
        f'<p style="color:{ts};font-size:10px;'
        f'font-weight:700;text-transform:uppercase;'
        f'letter-spacing:2px;margin-bottom:8px;">'
        f'ALLOCATION</p>',
        unsafe_allow_html=True
    )

    vals = [
        (h['ticker'], h['weight_pct'], h['is_cash'])
        for h in holdings
        if h['weight_pct'] is not None
        and h['weight_pct'] > 0
    ]

    if vals:
        try:
            import plotly.graph_objects as go

            labels       = [t for t, w, ic in vals]
            values       = [w for t, w, ic in vals]
            colors_list  = [
                '#4A9EFF' if ic else '#A07AFF'
                for t, w, ic in vals
            ]

            fig = go.Figure(data=[go.Pie(
                labels=labels,
                values=values,
                hole=0.55,
                marker=dict(
                    colors=colors_list,
                    line=dict(
                        color=C['bg_card'],
                        width=2
                    )
                ),
                textinfo='label+percent',
                textfont=dict(
                    size=12,
                    color=C['text_primary']
                ),
                hovertemplate=(
                    '<b>%{label}</b><br>'
                    'Weight: %{percent:.1%}<br>'
                    '<extra></extra>'
                )
            )])

            tv_str = f"${tv:,.0f}" if tv else "Portfolio"

            fig.update_layout(
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)',
                margin=dict(t=20, b=20, l=20, r=20),
                height=320,
                showlegend=True,
                legend=dict(
                    font=dict(
                        color=C['text_secondary'],
                        size=12
                    ),
                    bgcolor='rgba(0,0,0,0)',
                    orientation='v',
                    x=1.0,
                    y=0.5
                ),
                annotations=[dict(
                    text=tv_str,
                    x=0.5, y=0.5,
                    font=dict(
                        size=15,
                        color=C['text_primary'],
                        family='sans-serif'
                    ),
                    showarrow=False
                )]
            )

            st.plotly_chart(
                fig,
                use_container_width=True,
                config={'displayModeBar': False}
            )

        except ImportError:
            # Fallback if plotly not installed
            st.caption(
                "Install plotly for pie chart: "
                "pip install plotly"
            )
            for tkr, wt, ic in vals:
                col = ab if ic else ap
                st.markdown(
                    f'<span style="color:{col};">■</span> '
                    f'{tkr}: {wt:.1f}% &nbsp;',
                    unsafe_allow_html=True
                )


# ============================================
# TAB 2: HOLDINGS DETAIL
# ============================================
def _render_portfolio_holdings(C: dict):
    """
    Each holding with live P&L and SMA context.
    """
    summary  = get_portfolio_summary()
    holdings = summary['holdings']

    ag = C['accent_green']
    ar = C['accent_red']
    ay = C['accent_yellow']
    ab = C['accent_blue']
    ap = C['accent_purple']
    tp = C['text_primary']
    ts = C['text_secondary']
    tm = C['text_muted']
    bg = C['bg_card']
    bd = C['bg_border']

    if not holdings:
        st.info("No holdings. Go to ✏️ Edit tab to add.")
        return

    wl = load_watchlist_data() or []

    for h in holdings:
        ticker  = h['ticker']
        is_cash = h['is_cash']
        pnl_h   = h['pnl_dollar']
        pnl_p_h = h['pnl_pct']
        pnl_c   = ag if not pnl_h or pnl_h >= 0 else ar

        if is_cash:
            cv  = h['current_value'] or 0
            wt  = h['weight_pct'] or 0
            lbl = f"💵 CASH — ${cv:,.2f} ({wt:.1f}%)"
        else:
            ps  = (
                f"P&L: ${pnl_h:+,.2f} ({pnl_p_h:+.2f}%)"
                if pnl_h is not None else ""
            )
            lbl = f"{ticker} — {ps}"

        with st.expander(lbl, expanded=True):
            if is_cash:
                cv2  = h['current_value'] or 0
                wt2  = h['weight_pct'] or 0
                note = h.get('notes', '')
                st.markdown(
                    f'<span style="color:{ab};font-size:20px;'
                    f'font-weight:800;">${cv2:,.2f}</span>'
                    f'<span style="color:{tm};font-size:13px;'
                    f'margin-left:8px;">'
                    f'cash position ({wt2:.1f}% of portfolio)'
                    f'</span>',
                    unsafe_allow_html=True
                )
                if note:
                    st.caption(note)
            else:
                # Metrics row
                c1, c2, c3, c4, c5 = st.columns(5)
                with c1:
                    st.metric(
                        "Shares", f"{h['quantity']:.4f}"
                    )
                with c2:
                    st.metric(
                        "Entry", f"${h['entry_price']:.4f}"
                    )
                with c3:
                    cp2 = h['current_price']
                    st.metric(
                        "Current",
                        f"${cp2:.2f}" if cp2 else "—"
                    )
                with c4:
                    st.metric(
                        "Cost",
                        f"${h['cost_basis']:,.2f}"
                    )
                with c5:
                    wt = h['weight_pct']
                    st.metric(
                        "Weight",
                        f"{wt:.1f}%" if wt else "—"
                    )

                # P&L
                if pnl_h is not None:
                    st.markdown(
                        f'<div style="margin:8px 0;">'
                        f'<span style="color:{pnl_c};'
                        f'font-size:18px;font-weight:800;">'
                        f'P&L: ${pnl_h:+,.2f} '
                        f'({pnl_p_h:+.2f}%)'
                        f'</span></div>',
                        unsafe_allow_html=True
                    )



                # SMA context
                tdd = next(
                    (t for t in wl if t['ticker'] == ticker),
                    None
                )
                if tdd:
                    da  = tdd['daily_alignment']  or 'N/A'
                    wa  = tdd['weekly_alignment'] or 'N/A'
                    sig = tdd['combined_signal']  or 'N/A'
                    st.markdown(
                        pill_alignment(da, 'D', C) +
                        "&nbsp;" +
                        pill_alignment(wa, 'W', C) +
                        "&nbsp;" +
                        pill_signal(sig, C),
                        unsafe_allow_html=True
                    )

                # Notes
                nh = h.get('notes', '')
                if nh:
                    st.markdown(
                        f'<div style="color:{ts};font-size:12px;'
                        f'margin-top:6px;padding:8px;'
                        f'background:{bg};border-radius:6px;">'
                        f'📝 {nh}</div>',
                        unsafe_allow_html=True
                    )


# ============================================
# TAB 3: EDIT PORTFOLIO
# ============================================
def _render_portfolio_edit(C: dict):
    """
    Add cash, add/update stock holdings, close positions.
    Fixed:
    - Cost preview calculated outside form (reads live values)
    - Cash has two modes: Set Total or Add/Deposit
    - Sell proceeds go to cash automatically
    """

    ag = C['accent_green']
    ar = C['accent_red']
    ab = C['accent_blue']
    ay = C['accent_yellow']
    tm = C['text_muted']
    ts = C['text_secondary']
    tp = C['text_primary']
    bg = C['bg_card']
    bd = C['bg_border']

    summary_edit = get_portfolio_summary()
    avail_cash   = summary_edit.get('cash_value', 0) or 0

    # ============================================
    # SECTION 1: CASH MANAGEMENT
    # ============================================
    st.markdown(
        f'<p style="color:{ts};font-size:11px;'
        f'font-weight:700;text-transform:uppercase;'
        f'letter-spacing:1px;margin-bottom:8px;">'
        f'💵 CASH MANAGEMENT</p>',
        unsafe_allow_html=True
    )

    # Show current cash
    st.markdown(
        f'<div style="background:{bg};border:1px solid {bd};'
        f'border-radius:8px;padding:12px;margin-bottom:12px;">'
        f'<span style="color:{tm};font-size:11px;">Current cash: </span>'
        f'<span style="color:{ag};font-size:16px;font-weight:700;">'
        f'${avail_cash:,.2f}</span>'
        f'</div>',
        unsafe_allow_html=True
    )

    # Two modes for cash
    cash_mode = st.radio(
        "Cash action",
        ["➕ Deposit (add to existing)", "📝 Set total balance"],
        horizontal=True,
        label_visibility="collapsed",
        key="cash_mode_radio"
    )

    with st.form("cash_form_edit", clear_on_submit=True):
        c1, c2 = st.columns([3, 1])
        with c1:
            if cash_mode == "➕ Deposit (add to existing)":
                cash_input = st.number_input(
                    "Amount to deposit ($)",
                    min_value=0.0,
                    value=0.0,
                    step=100.0,
                    format="%.2f",
                    help="This amount will be ADDED to your existing cash"
                )
                cash_note = st.text_input(
                    "Notes (optional)",
                    placeholder="e.g. Monthly deposit"
                )
            else:
                cash_input = st.number_input(
                    "Set total cash balance ($)",
                    min_value=0.0,
                    value=float(avail_cash),
                    step=100.0,
                    format="%.2f",
                    help="This REPLACES your current cash balance"
                )
                cash_note = st.text_input(
                    "Notes (optional)",
                    placeholder="e.g. After withdrawal"
                )

        with c2:
            st.markdown("<br>", unsafe_allow_html=True)
            submitted_cash = st.form_submit_button(
                "💾 Save Cash",
                use_container_width=True
            )

        if submitted_cash:
            if cash_mode == "➕ Deposit (add to existing)":
                new_total = avail_cash + cash_input
            else:
                new_total = cash_input

            r = add_portfolio_holding(
                ticker=CASH_TICKER,
                quantity=new_total,
                average_entry_price=1.0,
                notes=cash_note
            )
            if r['success']:
                if cash_mode == "➕ Deposit (add to existing)":
                    st.success(
                        f"✅ Deposited ${cash_input:,.2f} → "
                        f"New balance: ${new_total:,.2f}"
                    )
                else:
                    st.success(
                        f"✅ Cash set to ${new_total:,.2f}"
                    )
                st.cache_data.clear()
                st.rerun()
            else:
                st.error(f"❌ {r['error']}")

    st.markdown("---")

    # ============================================
    # SECTION 2: ADD / UPDATE STOCK HOLDING
    # Inputs are OUTSIDE form so preview is live
    # ============================================

    # Available cash banner
    if avail_cash > 0:
        st.markdown(
            card(
                f'<div style="display:flex;align-items:center;'
                f'gap:10px;">'
                f'<span style="font-size:16px;">💵</span>'
                f'<div>'
                f'<div style="color:{tm};font-size:10px;'
                f'font-weight:700;text-transform:uppercase;">'
                f'AVAILABLE CASH</div>'
                f'<div style="color:{ag};font-size:18px;'
                f'font-weight:800;">${avail_cash:,.2f}</div>'
                f'</div></div>',
                C, border_color=ag
            ),
            unsafe_allow_html=True
        )
    else:
        st.markdown(
            card(
                f'<div style="color:{ay};font-size:13px;">'
                f'⚠️ No cash available. '
                f'Add cash above before buying stocks.</div>',
                C, border_color=ay
            ),
            unsafe_allow_html=True
        )

    st.markdown(
        f'<p style="color:{ts};font-size:11px;'
        f'font-weight:700;text-transform:uppercase;'
        f'letter-spacing:1px;margin:12px 0 8px 0;">'
        f'➕ ADD / UPDATE STOCK HOLDING</p>',
        unsafe_allow_html=True
    )

    # ---- ALL INPUTS OUTSIDE FORM (live preview) ----
    col_left, col_right = st.columns(2)

    with col_left:
        buy_ticker = st.text_input(
            "Ticker",
            placeholder="e.g. COIN",
            key="buy_ticker_live"
        ).upper().strip()

        buy_qty = st.number_input(
            "Shares",
            min_value=0.0001,
            value=1.0,
            step=1.0,
            format="%.4f",
            key="buy_qty_live"
        )

        buy_ep = st.number_input(
            "Avg Entry ($)",
            min_value=0.0001,
            value=1.0,
            step=0.01,
            format="%.4f",
            key="buy_ep_live"
        )

    with col_right:
        buy_date = st.date_input(
            "Entry Date",
            value=datetime.today(),
            key="buy_date_live"
        )
        buy_notes = st.text_area(
            "Trade Notes",
            placeholder="Setup:\nThesis:\nStop: $  Target: $",
            height=118,
            key="buy_notes_live"
        )

    # ---- LIVE COST PREVIEW (updates on every keystroke) ----
    total_cost_live = round(buy_qty * buy_ep, 2)

    if total_cost_live > 0.01 and buy_qty > 0:
        if avail_cash >= total_cost_live:
            remaining_live = avail_cash - total_cost_live
            st.success(
                f"Cost: ${total_cost_live:,.2f}  "
                f"({buy_qty:.4f} shares × ${buy_ep:.4f})  "
                f"| Cash remaining: ${remaining_live:,.2f}"
            )
        else:
            shortfall_live = total_cost_live - avail_cash
            st.error(
                f"Cost: ${total_cost_live:,.2f}  "
                f"| ❌ Insufficient cash — "
                f"shortfall: ${shortfall_live:,.2f}"
            )

    # ---- SUBMIT BUTTON (single button outside form) ----
    col_empty1, col_buy_btn, col_empty2 = st.columns([2, 1, 2])
    with col_buy_btn:
        do_buy = st.button(
            "💾 Buy",
            use_container_width=True,
            key="buy_submit_btn",
            type="primary"
        )

    if do_buy:
        if not buy_ticker:
            st.error("Enter a ticker symbol")
        elif total_cost_live > avail_cash:
            st.error(
                f"Insufficient cash. "
                f"Need ${total_cost_live:,.2f}, "
                f"have ${avail_cash:,.2f}"
            )
        else:
            buy_edt = datetime.combine(
                buy_date, datetime.min.time()
            )
            r = add_portfolio_holding(
                ticker=buy_ticker,
                quantity=buy_qty,
                average_entry_price=buy_ep,
                entry_date=buy_edt,
                notes=buy_notes
            )
            if r['success']:
                st.success(f"✅ {r['message']}")
                st.cache_data.clear()
                st.rerun()
            else:
                st.error(f"❌ {r['error']}")

    st.markdown("---")

    # ============================================
    # SECTION 3: MANAGE EXISTING POSITIONS
    # ============================================
    st.markdown(
        f'<p style="color:{ts};font-size:11px;'
        f'font-weight:700;text-transform:uppercase;'
        f'letter-spacing:1px;margin-bottom:8px;">'
        f'MANAGE EXISTING POSITIONS</p>',
        unsafe_allow_html=True
    )

    holdings = get_portfolio_with_pnl()

    if not holdings:
        st.info("No holdings yet.")
        return

    for h in holdings:
        ticker  = h['ticker']
        is_cash = h['is_cash']
        pnl_h   = h['pnl_dollar']
        pnl_p_h = h['pnl_pct']
        pnl_c   = ag if not pnl_h or pnl_h >= 0 else ar

        if is_cash:
            cv  = h['current_value'] or 0
            wt  = h['weight_pct'] or 0
            lbl = f"💵 CASH — ${cv:,.2f} ({wt:.1f}%)"
        else:
            ps  = (
                f"P&L: ${pnl_h:+,.2f} ({pnl_p_h:+.2f}%)"
                if pnl_h is not None else ""
            )
            lbl = f"{ticker} — {ps}"

        with st.expander(lbl, expanded=False):
            if is_cash:
                c_col, b_col = st.columns([4, 1])
                with c_col:
                    st.caption(
                        f"Cash balance: ${h['current_value']:,.2f}"
                    )
                with b_col:
                    if st.button(
                        "🗑️ Clear",
                        key=f"cc_edit_{ticker}",
                        type="secondary"
                    ):
                        r = close_portfolio_holding(CASH_TICKER)
                        if r['success']:
                            st.success("✅ Cash cleared")
                            st.cache_data.clear()
                            st.rerun()
            else:
                # Position info
                c1, c2, c3, c4 = st.columns(4)
                with c1:
                    total_shares = h.get('quantity', 0)
                    st.metric(
                        "Shares", f"{total_shares:.4f}"
                    )
                with c2:
                    st.metric(
                        "Entry", f"${h['entry_price']:.4f}"
                    )
                with c3:
                    cp2 = h['current_price']
                    st.metric(
                        "Current",
                        f"${cp2:.2f}" if cp2 else "—"
                    )
                with c4:
                    if pnl_h is not None:
                        st.metric(
                            "Unrealised P&L",
                            f"${pnl_h:+,.2f}",
                            delta=f"{pnl_p_h:+.2f}%",
                            delta_color=(
                                "normal" if pnl_h >= 0
                                else "inverse"
                            )
                        )

                nh = h.get('notes', '')
                if nh:
                    st.caption(f"📝 {nh}")

                st.markdown(
                    f'<p style="color:{ts};font-size:11px;'
                    f'font-weight:700;margin:10px 0 6px 0;">'
                    f'SELL OPTIONS</p>',
                    unsafe_allow_html=True
                )

                total_shares = h.get('quantity', 0) or 0
                curr_price   = (
                    h.get('current_price') or h['entry_price']
                )

                sell_type = st.radio(
                    "Sell type",
                    [
                        "Close full position",
                        "Sell specific shares",
                        "Take profit (sell %)",
                        "Cut loss (sell %)"
                    ],
                    key=f"sell_type_{ticker}",
                    horizontal=True,
                    label_visibility="collapsed"
                )

                with st.form(
                    f"sell_form_{ticker}",
                    clear_on_submit=True
                ):
                    s1, s2 = st.columns(2)

                    with s1:
                        exit_px = st.number_input(
                            "Exit Price ($)",
                            min_value=0.001,
                            value=float(curr_price),
                            step=0.01,
                            format="%.4f"
                        )

                    shares_to_sell = total_shares

                    with s2:
                        if sell_type == "Close full position":
                            shares_to_sell = total_shares
                            st.metric(
                                "Shares to sell",
                                f"{total_shares:.4f}"
                            )
                        elif sell_type == "Sell specific shares":
                            shares_to_sell = st.number_input(
                                "Shares to sell",
                                min_value=0.0001,
                                max_value=float(total_shares),
                                value=float(total_shares),
                                step=0.0001,
                                format="%.4f"
                            )
                        elif sell_type == "Take profit (sell %)":
                            pct_sell = st.slider(
                                "% to sell",
                                min_value=10,
                                max_value=100,
                                value=50,
                                step=10
                            )
                            shares_to_sell = (
                                total_shares * pct_sell / 100
                            )
                            st.caption(
                                f"{pct_sell}% = "
                                f"{shares_to_sell:.4f} shares"
                            )
                        else:
                            pct_sell = st.slider(
                                "% to cut",
                                min_value=10,
                                max_value=100,
                                value=100,
                                step=10
                            )
                            shares_to_sell = (
                                total_shares * pct_sell / 100
                            )
                            st.caption(
                                f"{pct_sell}% = "
                                f"{shares_to_sell:.4f} shares"
                            )

                    # Proceeds preview
                    proceeds_preview = round(
                        exit_px * shares_to_sell, 2
                    )
                    remaining_preview = round(
                        total_shares - shares_to_sell, 4
                    )
                    st.info(
                        f"💵 Proceeds: ${proceeds_preview:,.2f} "
                        f"→ added to cash | "
                        f"Remaining: {remaining_preview:.4f} shares"
                    )

                    _, btn_col2, _ = st.columns([2, 1, 2])
                    with btn_col2:
                        submitted_sell = st.form_submit_button(
                            "✅ Confirm Sell",
                            use_container_width=True
                        )

                    if submitted_sell:
                        r = close_portfolio_holding(
                            ticker=ticker,
                            shares_to_close=shares_to_sell,
                            exit_price=exit_px
                        )
                        if r['success']:
                            st.success(f"✅ {r['message']}")
                            st.cache_data.clear()
                            st.rerun()
                        else:
                            st.error(f"❌ {r['error']}")


# ============================================
# PAGE 5: ALERTS
# ============================================
def render_alerts(C: dict):
    pg_title("🔔 Alerts", "Full alert history", C)

    c1, c2, c3 = st.columns(3)
    with c1:
        hrs = st.selectbox(
            "Time Range", [24, 48, 72, 168],
            format_func=lambda x: {
                24: "Last 24h", 48: "Last 48h",
                72: "Last 3 days", 168: "Last 7 days"
            }[x]
        )
    with c2:
        pf = st.selectbox("Priority", ['All','HIGH','MEDIUM','LOW'])
    with c3:
        tf = st.selectbox(
            "Type", ['All','price_movement','sma_crossover',
                     'volume_spike','extension_warning']
        )

    al = load_alerts(hours=hrs)
    if pf != 'All': al = [a for a in al if a['priority'] == pf]
    if tf != 'All': al = [a for a in al if a['alert_type'] == tf]

    hc = sum(1 for a in al if a['priority'] == 'HIGH')
    mc = sum(1 for a in al if a['priority'] == 'MEDIUM')
    lc = sum(1 for a in al if a['priority'] == 'LOW')

    c1, c2, c3, c4 = st.columns(4)
    with c1: st.metric("Total",    len(al))
    with c2: st.metric("🚨 High",  hc)
    with c3: st.metric("⚡ Medium", mc)
    with c4: st.metric("📌 Low",   lc)

    st.markdown("---")

    tm = C['text_muted']
    ab = C['accent_blue']
    ar = C['accent_red']
    ay = C['accent_yellow']

    if al:
        for a in al:
            color = {'HIGH': ar, 'MEDIUM': ay, 'LOW': ab}.get(
                a['priority'], tm
            )
            ts_str = a['created_at'].strftime('%Y-%m-%d %H:%M')
            atype  = a['alert_type'].replace('_',' ').title()

            with st.expander(
                f"{a['title']}  —  {ts_str}", expanded=False
            ):
                st.markdown(
                    badge(a['priority'], color) + "&nbsp;" +
                    badge(atype, ab),
                    unsafe_allow_html=True
                )
                st.markdown("<br>", unsafe_allow_html=True)
                st.text(a['message'])
    else:
        st.info("No alerts found.")


# ============================================
# PAGE 6: MANAGE WATCHLIST
# ============================================
def render_manage_watchlist(C: dict):
    pg_title("⚙️ Manage Watchlist", "Add or remove tickers", C)

    wl = load_watchlist_data()
    ag = C['accent_green']
    ar = C['accent_red']

    sec_title("ADD NEW TICKER", C)

    with st.form("add_ticker_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            new_t   = st.text_input("Ticker", placeholder="e.g. AAPL").upper().strip()
            ex_cats = get_all_categories()
            co      = ex_cats + ["+ New category"]
            sc      = st.selectbox("Category", co)
            cat     = (
                st.text_input("New Category Name", placeholder="e.g. Quantum")
                if sc == "+ New category" else sc
            )
        with c2:
            sector = st.text_input("Sector", placeholder="e.g. Technology")
            in_p   = st.checkbox("Mark as Portfolio Holding")
            notes  = st.text_area("Investment Thesis", height=80)

        if st.form_submit_button("➕ Add Ticker", use_container_width=True):
            if not new_t:
                st.error("Enter a ticker")
            elif not cat or cat == "+ New category":
                st.error("Enter a category name")
            elif not sector:
                st.error("Enter a sector")
            else:
                with st.spinner(f"Adding {new_t}..."):
                    r = add_ticker(
                        ticker=new_t, category=cat,
                        sector=sector, in_portfolio=in_p, notes=notes
                    )
                if r['success']:
                    st.success(f"✅ {r['message']}")
                    st.cache_data.clear()
                    st.rerun()
                else:
                    st.error(f"❌ {r['error']}")

    st.markdown("---")
    sec_title("CURRENT WATCHLIST", C)

    cats = sorted(set(t['category'] for t in wl))
    cf   = st.selectbox("Filter", ["All"] + cats, key="mcf")
    fw   = wl if cf == "All" else [t for t in wl if t['category'] == cf]

    for item in fw:
        c1, c2, c3, c4 = st.columns([2, 3, 2, 1])
        with c1:
            pt = " 💼" if item['in_portfolio'] else ""
            st.markdown(f"**{item['ticker']}**{pt}")
        with c2:
            st.caption(f"{item['category']} | {item['sector']}")
        with c3:
            p  = item.get('price')
            ch = item.get('change_pct')
            if p:
                col = ag if (ch and ch >= 0) else ar
                chs = f"{ch:+.2f}%" if ch is not None else ""
                st.markdown(
                    f'<span style="color:{C["text_primary"]};">'
                    f'${p:.2f}</span> '
                    f'<span style="color:{col};">{chs}</span>',
                    unsafe_allow_html=True
                )
        with c4:
            if st.button("✕", key=f"rm_{item['ticker']}",
                         help=f"Remove {item['ticker']}"):
                r = remove_ticker(item['ticker'])
                if r['success']:
                    st.success(f"✅ Removed")
                    st.cache_data.clear()
                    st.rerun()
                else:
                    st.error(f"❌ {r['error']}")


# ============================================
# PAGE 8: EARNINGS CALENDAR
# ============================================
def render_earnings_calendar(C: dict):
    pg_title(
        "📅 Earnings Calendar",
        "Upcoming earnings for your watchlist",
        C
    )

    from app.data.earnings_tracker import (
        get_upcoming_earnings,
        fetch_all_earnings
    )

    # Refresh button
    col1, col2 = st.columns([4, 1])
    with col2:
        if st.button(
            "🔄 Refresh Earnings",
            use_container_width=True,
            help="Fetches latest earnings dates from yfinance"
        ):
            with st.spinner(
                "Fetching earnings data for all tickers... "
                "This takes 2-3 minutes."
            ):
                fetch_all_earnings(skip_existing=False)
            st.success("✅ Earnings data refreshed")
            st.cache_data.clear()
            st.rerun()

    st.markdown("---")

    # Time filter
    days_filter = st.selectbox(
        "Show earnings within",
        [7, 14, 30, 60],
        format_func=lambda x: f"Next {x} days",
        index=1
    )

    upcoming = get_upcoming_earnings(days_ahead=days_filter)

    if not upcoming:
        st.info(
            f"No earnings found in the next {days_filter} days. "
            f"Click 'Refresh Earnings' to fetch the latest data."
        )
        return

    ag  = C['accent_green']
    ar  = C['accent_red']
    ay  = C['accent_yellow']
    ab  = C['accent_blue']
    ap  = C['accent_purple']
    tp  = C['text_primary']
    ts  = C['text_secondary']
    tm  = C['text_muted']

    st.markdown(
        f"**{len(upcoming)} earnings events** "
        f"in the next {days_filter} days"
    )
    st.markdown("<br>", unsafe_allow_html=True)

    # Group by week
    this_week  = [e for e in upcoming if e['days_until'] <= 7]
    next_week  = [
        e for e in upcoming
        if 7 < e['days_until'] <= 14
    ]
    later      = [e for e in upcoming if e['days_until'] > 14]

    for group_label, group in [
        ("This Week", this_week),
        ("Next Week", next_week),
        ("Later", later)
    ]:
        if not group:
            continue

        sec_title(group_label.upper(), C)

        for item in group:
            tkr      = item['ticker']
            days     = item['days_until']
            date_str = (
                item['date'].strftime('%Y-%m-%d')
                if item['date'] else 'Unknown'
            )
            etime    = item.get('time', 'Unknown')
            is_port  = item['in_portfolio']
            surp     = item.get('last_surprise')
            last_eps = item.get('last_eps')

            # Color based on urgency
            if days == 0:
                urg_color = ar
                urg_label = "TODAY"
            elif days == 1:
                urg_color = ar
                urg_label = "TOMORROW"
            elif days <= 3:
                urg_color = ay
                urg_label = f"{days}d"
            else:
                urg_color = ab
                urg_label = f"{days}d"

            port_badge = (
                "&nbsp;" + badge("PORTFOLIO", ap)
                if is_port else ""
            )

            # EPS surprise from last quarter
            eps_html = ""
            if last_eps is not None:
                if surp is not None:
                    surp_color = ag if surp > 0 else ar
                    beat_miss  = "BEAT" if surp > 0 else "MISS"
                    eps_html   = (
                        f'<span style="color:{surp_color};'
                        f'font-size:11px;margin-left:8px;">'
                        f'Last: ${last_eps:.2f} '
                        f'{beat_miss} {abs(surp):.1f}%</span>'
                    )
                else:
                    eps_html = (
                        f'<span style="color:{tm};font-size:11px;'
                        f'margin-left:8px;">'
                        f'Last EPS: ${last_eps:.2f}</span>'
                    )

            content = (
                f'<div style="display:flex;justify-content:'
                f'space-between;align-items:center;">'
                f'<div>'
                f'<span style="color:{tp};font-size:15px;'
                f'font-weight:800;">{tkr}</span>'
                f'{port_badge}'
                f'<span style="color:{tm};font-size:12px;'
                f'margin-left:8px;">{date_str} {etime}</span>'
                f'{eps_html}'
                f'</div>'
                f'<div>'
                f'{badge(urg_label, urg_color)}'
                f'</div>'
                f'</div>'
            )

            st.markdown(
                card(content, C, border_color=urg_color),
                unsafe_allow_html=True
            )
def _build_score_prompt(ticker: str, score_data: dict) -> str:
    """
    Builds a prompt for Gemini to interpret the trade score.
    Only uses data calculated by our own system.
    """

    score     = score_data['score']
    label     = score_data['label']
    breakdown = score_data['breakdown']
    penalties = score_data['penalties']

    sma_score = breakdown.get('sma_alignment', {}).get('score', 0)
    ps_score  = breakdown.get('price_structure', {}).get('score', 0)
    vol_score = breakdown.get('volume', {}).get('score', 0)
    rs_score  = breakdown.get('relative_strength', {}).get('score', 0)

    pen_text = ""
    if penalties:
        pen_text = "\n".join(
            f"- {p['reason']} ({p['points']} pts)"
            for p in penalties
        )

    return (
        f"You are a technical analysis assistant. "
        f"Analyze this trade setup for {ticker} "
        f"based ONLY on the data provided below. "
        f"Do not use any external knowledge. "
        f"Keep response to 3-4 sentences.\n\n"
        f"TRADE SCORE: {score}/100 ({label})\n"
        f"SMA Alignment: {sma_score}/50\n"
        f"Price Structure: {ps_score}/25\n"
        f"Volume: {vol_score}/15\n"
        f"Relative Strength: {rs_score}/10\n"
        f"Penalties: {pen_text if pen_text else 'None'}\n\n"
        f"Summarize what this score means for a swing trader "
        f"using SMA10/20 crossover strategy. "
        f"Note any concerns. Do not give buy/sell advice."
    )

# ============================================
# PAGE: SETTINGS
# ============================================
def render_settings(C: dict):
    pg_title(
        "🔧 Settings",
        "Customize alerts and preferences",
        C
    )

    from app.data.database import get_db_session, UserSettings

    def save_setting(key: str, value):
        db = get_db_session()
        try:
            existing = db.query(UserSettings).filter(
                UserSettings.setting_key == key
            ).first()
            if existing:
                existing.setting_value = str(value)
                existing.updated_at    = datetime.utcnow()
            else:
                db.add(UserSettings(
                    setting_key=key,
                    setting_value=str(value)
                ))
            db.commit()
        except Exception as e:
            db.rollback()
        finally:
            db.close()

    def load_setting(key: str, default):
        db = get_db_session()
        try:
            s = db.query(UserSettings).filter(
                UserSettings.setting_key == key
            ).first()
            if not s:
                return default
            if isinstance(default, bool):
                return s.setting_value.lower() == 'true'
            elif isinstance(default, float):
                return float(s.setting_value)
            elif isinstance(default, int):
                return int(s.setting_value)
            return s.setting_value
        except Exception:
            return default
        finally:
            db.close()

    tp  = C['text_primary']
    ts  = C['text_secondary']
    tm  = C['text_muted']
    ag  = C['accent_green']
    ay  = C['accent_yellow']
    ab  = C['accent_blue']

    # ---- ALERT TYPE PREFERENCES ----
    sec_title("🔔 ALERT TYPE PREFERENCES", C)
    st.caption(
        "Control which alerts are sent to your phone via NTFY. "
        "Disabled alerts are still stored in the dashboard."
    )

    st.markdown("<br>", unsafe_allow_html=True)

    # Two columns layout
    col1, col2 = st.columns(2)

    with col1:
        st.markdown(
            f'<p style="color:{ts};font-size:12px;'
            f'font-weight:700;margin-bottom:12px;">'
            f'TECHNICAL ALERTS</p>',
            unsafe_allow_html=True
        )

        sma_on = st.toggle(
            "SMA 10/20 Crossover",
            value=load_setting('sma_crossover_enabled', True),
            help="Alert when SMA10 crosses SMA20 on any ticker"
        )
        save_setting('sma_crossover_enabled', sma_on)

        price_on = st.toggle(
            "Price Movement",
            value=load_setting('price_movement_enabled', True),
            help="Alert on significant price moves"
        )
        save_setting('price_movement_enabled', price_on)

        if price_on:
            threshold = st.slider(
                "Price movement threshold (%)",
                min_value=3.0,
                max_value=15.0,
                value=load_setting(
                    'price_movement_threshold', 5.0
                ),
                step=0.5,
                help="Minimum % move to trigger alert"
            )
            save_setting('price_movement_threshold', threshold)

        vol_on = st.toggle(
            "Volume Spike",
            value=load_setting('volume_spike_enabled', True),
            help="Alert on unusual volume activity"
        )
        save_setting('volume_spike_enabled', vol_on)

        ext_on = st.toggle(
            "Extension Warning",
            value=load_setting('extension_warning_enabled', True),
            help="Anti-FOMO: alert when price is far above SMA20"
        )
        save_setting('extension_warning_enabled', ext_on)

    with col2:
        st.markdown(
            f'<p style="color:{ts};font-size:12px;'
            f'font-weight:700;margin-bottom:12px;">'
            f'RSI ALERTS</p>',
            unsafe_allow_html=True
        )

        rsi_os = st.toggle(
            "RSI Oversold (< 30)",
            value=load_setting('rsi_oversold_enabled', True),
            help="Alert when RSI drops below 30 — potential recovery"
        )
        save_setting('rsi_oversold_enabled', rsi_os)

        if rsi_os:
            os_thresh = st.slider(
                "Oversold threshold",
                min_value=20,
                max_value=40,
                value=load_setting('rsi_oversold_threshold', 30),
                step=1
            )
            save_setting('rsi_oversold_threshold', os_thresh)

        rsi_ob = st.toggle(
            "RSI Overbought (> 70)",
            value=load_setting('rsi_overbought_enabled', True),
            help="Alert when RSI rises above 70 — watch for pullback"
        )
        save_setting('rsi_overbought_enabled', rsi_ob)

        if rsi_ob:
            ob_thresh = st.slider(
                "Overbought threshold",
                min_value=60,
                max_value=80,
                value=load_setting('rsi_overbought_threshold', 70),
                step=1
            )
            save_setting('rsi_overbought_threshold', ob_thresh)

        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown(
            f'<p style="color:{ts};font-size:12px;'
            f'font-weight:700;margin-bottom:12px;">'
            f'FUNDAMENTAL ALERTS</p>',
            unsafe_allow_html=True
        )

        earn_on = st.toggle(
            "Earnings Warnings",
            value=load_setting('earnings_enabled', True),
            help="Alert 3 days and 1 day before earnings"
        )
        save_setting('earnings_enabled', earn_on)

        ins_on = st.toggle(
            "Insider Buying",
            value=load_setting('insider_buying_enabled', True),
            help="Alert on significant insider purchases (>$100K)"
        )
        save_setting('insider_buying_enabled', ins_on)

    st.markdown("---")

    # ---- PORTFOLIO SENSITIVITY ----
    sec_title("💼 PORTFOLIO SENSITIVITY", C)
    st.caption(
        "Portfolio holdings trigger alerts at lower thresholds "
        "because you own them."
    )

    port_lower = st.toggle(
        "Higher sensitivity for portfolio holdings",
        value=load_setting('portfolio_lower_threshold', True),
        help=(
            "Portfolio tickers alert at 60% of normal threshold. "
            "e.g. If threshold is 5%, portfolio alerts at 3%."
        )
    )
    save_setting('portfolio_lower_threshold', port_lower)

    st.markdown("---")

    # ---- NTFY STATUS ----
    sec_title("📱 NTFY NOTIFICATION STATUS", C)

    ntfy_topic  = config.NTFY_TOPIC
    ntfy_server = config.NTFY_SERVER

    if ntfy_topic and ntfy_topic != 'your_unique_topic_name_here':
        st.markdown(
            card(
                f'<div style="display:flex;align-items:center;gap:12px;">'
                f'<div style="font-size:24px;">📱</div>'
                f'<div>'
                f'<div style="color:{ag};font-weight:700;">'
                f'NTFY Connected</div>'
                f'<div style="color:{ts};font-size:12px;">'
                f'Topic: {ntfy_topic}</div>'
                f'<div style="color:{tm};font-size:11px;">'
                f'Server: {ntfy_server}</div>'
                f'</div></div>',
                C, border_color=ag
            ),
            unsafe_allow_html=True
        )

        if st.button("📱 Send Test Notification"):
            from app.notifications.ntfy_sender import (
                send_test_notification
            )
            with st.spinner("Sending..."):
                result = send_test_notification()
            if result['success']:
                st.success(
                    "✅ Test notification sent! "
                    "Check your iPhone."
                )
            else:
                st.error(f"❌ {result['error']}")
    else:
        st.markdown(
            card(
                f'<div style="color:{ay};font-weight:700;">'
                f'⚠️ NTFY not configured</div>'
                f'<div style="color:{tm};font-size:12px;">'
                f'Set NTFY_TOPIC in your .env file</div>',
                C, border_color=ay
            ),
            unsafe_allow_html=True
        )

    st.markdown("---")

    # ---- SYSTEM INFO ----
    sec_title("ℹ️ SYSTEM INFO", C)

    from app.data.database import get_db_session, PriceData
    from app.data.watchlist_loader import get_active_watchlist

    db         = get_db_session()
    wl_count   = len(get_active_watchlist())
    price_count = db.query(PriceData).count()
    db.close()

    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("Watchlist Tickers", wl_count)
    with c2:
        st.metric("Price Records", f"{price_count:,}")
    with c3:
        st.metric("System", "V0 — Radar")

    st.caption(
        f"Dashboard: {datetime.now().strftime('%Y-%m-%d %H:%M')} | "
        f"Data: End-of-day via yfinance"
    )
# ============================================
# MAIN ROUTER
# ============================================
def main():
    C    = get_theme()
    inject_css(C)
    page = render_sidebar(C)

    if "Overview" in page:
        render_overview(C)
    elif "Watchlist" in page:
        render_watchlist(C)
    elif "Ticker Detail" in page:
        render_ticker_detail(C)
    elif "Portfolio" in page:
        render_portfolio(C)
    elif "Alerts" in page:
        render_alerts(C)
    elif "Earnings" in page:
        render_earnings_calendar(C)
    elif "Journal" in page:
        if JOURNAL_AVAILABLE:
            render_journal(C)
        else:
            st.error("Journal module could not be loaded.")
    elif "Settings" in page:
        render_settings(C)



if __name__ == "__main__":
    main()