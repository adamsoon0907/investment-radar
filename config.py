# config.py
# Central configuration for AI Investment Radar
# All app-wide settings live here

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# ============================================
# DATABASE
# ============================================
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./investment_radar.db")

# ============================================
# WATCHLIST
# ============================================
WATCHLIST_CSV_PATH = "watchlist.csv"

# ============================================
# MARKET DATA SETTINGS
# ============================================
# How many days of historical price data to fetch on first run
HISTORICAL_DAYS = 365

# SMA periods we care about
SMA_SHORT = 10
SMA_LONG = 20

# ============================================
# ALERT THRESHOLDS
# ============================================
# Price movement that triggers an alert (percentage)
PRICE_ALERT_THRESHOLD_LOW = 5.0     # 5% move
PRICE_ALERT_THRESHOLD_MEDIUM = 8.0  # 8% move
PRICE_ALERT_THRESHOLD_HIGH = 10.0   # 10% move

# Volume spike threshold (multiple of average volume)
VOLUME_SPIKE_THRESHOLD = 2.0        # 2x average volume

# Extension threshold (price % above SMA20)
EXTENSION_WARNING_THRESHOLD = 15.0  # 15% above SMA20
EXTENSION_DANGER_THRESHOLD = 25.0   # 25% above SMA20

# ============================================
# ALERT COOLDOWN (minutes)
# ============================================
# How long to wait before sending same alert again
ALERT_COOLDOWN_MINUTES = {
    "price_movement": 1440,
    "sma_crossover": 4320,
    "volume_spike": 720,
    "extension_warning": 1440,
    "earnings_upcoming": 4320,
    "insider_buying": 4320,
    "rsi_alert": 1440,
}

# ============================================
# NTFY SETTINGS
# ============================================
NTFY_SERVER = os.getenv("NTFY_SERVER", "https://ntfy.sh")
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "")

# ============================================
# LLM SETTINGS
# ============================================
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

# Model names
GEMINI_FLASH_MODEL = "gemini-2.0-flash"
GEMINI_PRO_MODEL   = "gemini-2.0-flash"
GROQ_MODEL = "llama-3.3-70b-versatile"

# ============================================
# NEWS SETTINGS
# ============================================
NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")

# ============================================
# APP SETTINGS
# ============================================
APP_ENV = os.getenv("APP_ENV", "development")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Scan interval (minutes) - how often to check prices
SCAN_INTERVAL_MINUTES = 15