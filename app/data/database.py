# app/data/database.py
# Database connection and table definitions
# This file defines the structure of our database
# Think of each class below as a table in a spreadsheet

from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Float,
    Boolean,
    DateTime,
    Text,
    ForeignKey
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
import sys
import os

# Add project root to path so we can import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
import config

# ============================================
# DATABASE ENGINE SETUP
# ============================================
# The engine is the connection to the database file
engine = create_engine(
    config.DATABASE_URL,
    connect_args={"check_same_thread": False}  # Required for SQLite
)

# Session factory - we use sessions to read/write data
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class that all our table models inherit from
Base = declarative_base()


# ============================================
# TABLE 1: WATCHLIST
# Stores all your tickers and their metadata
# ============================================
class Watchlist(Base):
    __tablename__ = "watchlist"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String(20), unique=True, nullable=False, index=True)
    category = Column(String(100), nullable=False)   # e.g. "Crypto Related"
    sector = Column(String(100), nullable=True)       # e.g. "Technology"
    in_portfolio = Column(Boolean, default=False)     # True = you own this
    notes = Column(Text, nullable=True)               # Your thesis notes
    is_active = Column(Boolean, default=True)         # False = soft delete
    date_added = Column(DateTime, default=datetime.utcnow)
    last_updated = Column(DateTime, default=datetime.utcnow)

    # Relationship to price data
    prices = relationship("PriceData", back_populates="watchlist_item")
    alerts = relationship("Alert", back_populates="watchlist_item")

    def __repr__(self):
        return f"<Watchlist(ticker={self.ticker}, category={self.category}, portfolio={self.in_portfolio})>"


# ============================================
# TABLE 2: PRICE DATA
# Stores daily OHLCV price data for each ticker
# OHLCV = Open, High, Low, Close, Volume
# ============================================
class PriceData(Base):
    __tablename__ = "price_data"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String(20), nullable=False, index=True)
    date = Column(DateTime, nullable=False, index=True)
    timeframe = Column(String(10), nullable=False)    # "daily" or "weekly"
    open_price = Column(Float, nullable=True)
    high_price = Column(Float, nullable=True)
    low_price = Column(Float, nullable=True)
    close_price = Column(Float, nullable=False)
    volume = Column(Float, nullable=True)
    data_source = Column(String(50), default="yfinance")
    fetched_at = Column(DateTime, default=datetime.utcnow)

    # Foreign key links to watchlist table
    watchlist_id = Column(Integer, ForeignKey("watchlist.id"), nullable=True)
    watchlist_item = relationship("Watchlist", back_populates="prices")

    def __repr__(self):
        return f"<PriceData(ticker={self.ticker}, date={self.date}, close={self.close_price})>"


# ============================================
# TABLE 3: SMA DATA
# Stores calculated SMA values for each ticker
# ============================================
class SMAData(Base):
    __tablename__ = "sma_data"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String(20), nullable=False, index=True)
    date = Column(DateTime, nullable=False, index=True)
    timeframe = Column(String(10), nullable=False)    # "daily" or "weekly"
    sma10 = Column(Float, nullable=True)
    sma20 = Column(Float, nullable=True)
    sma10_slope = Column(Float, nullable=True)        # Direction of SMA10
    sma20_slope = Column(Float, nullable=True)        # Direction of SMA20
    price_vs_sma10 = Column(Float, nullable=True)     # % price is above/below SMA10
    price_vs_sma20 = Column(Float, nullable=True)     # % price is above/below SMA20
    sma10_above_sma20 = Column(Boolean, nullable=True) # True = bullish alignment
    calculated_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<SMAData(ticker={self.ticker}, date={self.date}, sma10={self.sma10}, sma20={self.sma20})>"


# ============================================
# TABLE 4: ALERTS
# Stores all generated alerts
# ============================================
class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String(20), nullable=False, index=True)
    alert_type = Column(String(50), nullable=False)   # e.g. "sma_crossover"
    priority = Column(String(10), nullable=False)     # "LOW", "MEDIUM", "HIGH"
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    is_sent = Column(Boolean, default=False)          # Was NTFY notification sent?
    is_read = Column(Boolean, default=False)          # Did you read it in dashboard?
    created_at = Column(DateTime, default=datetime.utcnow)
    sent_at = Column(DateTime, nullable=True)

    # Foreign key links to watchlist table
    watchlist_id = Column(Integer, ForeignKey("watchlist.id"), nullable=True)
    watchlist_item = relationship("Watchlist", back_populates="alerts")

    def __repr__(self):
        return f"<Alert(ticker={self.ticker}, type={self.alert_type}, priority={self.priority})>"


# ============================================
# TABLE 5: PORTFOLIO
# Stores your actual holdings with entry details
# ============================================
class Portfolio(Base):
    __tablename__ = "portfolio"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String(20), nullable=False, index=True)
    quantity = Column(Float, nullable=False)
    average_entry_price = Column(Float, nullable=False)
    entry_date = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)               # Your thesis for this trade
    is_active = Column(Boolean, default=True)         # False = position closed
    last_updated = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<Portfolio(ticker={self.ticker}, qty={self.quantity}, entry={self.average_entry_price})>"

# ============================================
# TABLE 6: NEWS ITEMS
# Stores fetched news articles
# ============================================
class NewsItem(Base):
    __tablename__ = "news_items"

    id          = Column(Integer, primary_key=True, index=True)
    ticker      = Column(String(20), nullable=False, index=True)
    title       = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    url         = Column(String(1000), nullable=True)
    source      = Column(String(200), nullable=True)
    published_at = Column(DateTime, nullable=True)
    fetched_at  = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<NewsItem(ticker={self.ticker}, title={self.title[:50]})>"


# ============================================
# TABLE 7: CATALYST ANALYSIS
# Stores Gemini interpretations of news
# ============================================
class CatalystAnalysis(Base):
    __tablename__ = "catalyst_analysis"

    id                  = Column(Integer, primary_key=True, index=True)
    ticker              = Column(String(20), nullable=False, index=True)
    analysis_date       = Column(DateTime, default=datetime.utcnow)
    price_change_pct    = Column(Float, nullable=True)
    catalyst_summary    = Column(Text, nullable=True)
    classification      = Column(String(50), nullable=True)
    confidence          = Column(Integer, nullable=True)
    sentiment           = Column(String(20), nullable=True)
    news_count          = Column(Integer, default=0)
    sources_used        = Column(Text, nullable=True)
    raw_llm_response    = Column(Text, nullable=True)
    model_used          = Column(String(100), nullable=True)
    no_news_found       = Column(Boolean, default=False)

    def __repr__(self):
        return (
            f"<CatalystAnalysis(ticker={self.ticker}, "
            f"classification={self.classification})>"
        )

# ============================================
# TABLE 8: EARNINGS DATA
# Tracks earnings dates and results
# ============================================
class EarningsData(Base):
    __tablename__ = "earnings_data"

    id                  = Column(Integer, primary_key=True, index=True)
    ticker              = Column(String(20), nullable=False, index=True)

    # Upcoming earnings
    next_earnings_date  = Column(DateTime, nullable=True)
    earnings_time       = Column(String(20), nullable=True)  # BMO/AMC/Unknown
    days_until_earnings = Column(Integer, nullable=True)

    # Most recent earnings result
    last_earnings_date  = Column(DateTime, nullable=True)
    last_eps_actual     = Column(Float, nullable=True)
    last_eps_estimate   = Column(Float, nullable=True)
    last_eps_surprise   = Column(Float, nullable=True)   # % beat/miss
    last_revenue_actual = Column(Float, nullable=True)
    last_revenue_estimate = Column(Float, nullable=True)
    last_revenue_surprise = Column(Float, nullable=True) # % beat/miss

    # Alerts sent flags
    alert_3day_sent     = Column(Boolean, default=False)
    alert_1day_sent     = Column(Boolean, default=False)
    alert_result_sent   = Column(Boolean, default=False)

    # Metadata
    data_source         = Column(String(50), default='yfinance')
    last_updated        = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return (
            f"<EarningsData(ticker={self.ticker}, "
            f"next={self.next_earnings_date})>"
        )
# ============================================
# TABLE 9: TRADE JOURNAL
# Records every trade you take
# ============================================
class Trade(Base):
    __tablename__ = "trades"

    id              = Column(Integer, primary_key=True, index=True)

    # ---- Core trade facts ----
    ticker          = Column(String(20), nullable=False, index=True)
    direction       = Column(String(10), nullable=False)  # LONG / SHORT
    status          = Column(String(10), default='OPEN')  # OPEN / CLOSED

    # ---- Entry ----
    entry_date      = Column(DateTime, nullable=False)
    entry_price     = Column(Float, nullable=False)
    position_size   = Column(Float, nullable=False)  # Dollar amount
    stop_price      = Column(Float, nullable=True)
    target_price    = Column(Float, nullable=True)

    # ---- Exit (filled when closed) ----
    exit_date       = Column(DateTime, nullable=True)
    exit_price      = Column(Float, nullable=True)
    exit_reason     = Column(String(50), nullable=True)

    # ---- Auto-calculated (stored for speed) ----
    shares          = Column(Float, nullable=True)
    risk_dollars    = Column(Float, nullable=True)
    risk_pct        = Column(Float, nullable=True)
    pnl_dollars     = Column(Float, nullable=True)
    pnl_pct         = Column(Float, nullable=True)
    holding_days    = Column(Integer, nullable=True)
    result          = Column(String(15), nullable=True)  # WIN/LOSS/BREAKEVEN
    rr_planned      = Column(Float, nullable=True)  # Planned risk/reward
    rr_actual       = Column(Float, nullable=True)  # Actual risk/reward

    # ---- Setup tags ----
    # Stored as comma-separated strings for simplicity
    signal_tags     = Column(Text, nullable=True)
    # e.g. "daily_cross,weekly_cross,volume_confirmation"
    pattern_tag     = Column(String(100), nullable=True)
    # e.g. "consolidation_breakout"
    mistake_tags    = Column(Text, nullable=True)
    # e.g. "chased_entry,too_large"

    # ---- Market context at entry (auto from database) ----
    weekly_trend    = Column(String(20), nullable=True)
    sma_daily       = Column(String(20), nullable=True)   # bullish/bearish
    sma_weekly      = Column(String(20), nullable=True)   # bullish/bearish
    price_vs_sma20  = Column(Float, nullable=True)        # % above/below

    # ---- Notes and chart ----
    note            = Column(Text, nullable=True)
    tradingview_url = Column(String(500), nullable=True)

    # ---- Metadata ----
    created_at      = Column(DateTime, default=datetime.utcnow)
    updated_at      = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return (
            f"<Trade(ticker={self.ticker}, "
            f"direction={self.direction}, "
            f"status={self.status}, "
            f"result={self.result})>"
        )
# ============================================
# TABLE 10: RELATIVE STRENGTH DATA
# Stores RS scores for tickers and sectors
# ============================================
class RelativeStrength(Base):
    __tablename__ = "relative_strength"

    id              = Column(Integer, primary_key=True, index=True)
    ticker          = Column(String(20), nullable=False, index=True)
    date            = Column(DateTime, nullable=False, index=True)
    rs_20d          = Column(Float, nullable=True)  # vs SPY 20 days
    rs_50d          = Column(Float, nullable=True)  # vs SPY 50 days
    rs_10d          = Column(Float, nullable=True)  # vs SPY 10 days
    ticker_return_20d = Column(Float, nullable=True)
    spy_return_20d  = Column(Float, nullable=True)
    is_sector_etf   = Column(Boolean, default=False)
    calculated_at   = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return (
            f"<RelativeStrength(ticker={self.ticker}, "
            f"rs_20d={self.rs_20d})>"
        )

# ============================================
# TABLE 11: INSIDER TRANSACTIONS
# Stores SEC Form 4 insider trading data
# ============================================
class InsiderTransaction(Base):
    __tablename__ = "insider_transactions"

    id              = Column(Integer, primary_key=True, index=True)
    ticker          = Column(String(20), nullable=False, index=True)
    insider_name    = Column(String(200), nullable=True)
    insider_title   = Column(String(200), nullable=True)
    transaction_type = Column(String(10), nullable=False)  # BUY/SELL
    shares          = Column(Float, nullable=True)
    price_per_share = Column(Float, nullable=True)
    total_value     = Column(Float, nullable=True)
    transaction_date = Column(DateTime, nullable=True)
    filing_date     = Column(DateTime, nullable=True)
    shares_owned_after = Column(Float, nullable=True)
    fetched_at      = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return (
            f"<InsiderTransaction("
            f"ticker={self.ticker}, "
            f"type={self.transaction_type}, "
            f"value=${self.total_value})>"
        )

# ============================================
# TABLE 12: TRADE SCORE CACHE
# Pre-calculated scores stored during scan
# Dashboard reads from here instead of
# recalculating live — much faster loading
# ============================================
class TradeScoreCache(Base):
    __tablename__ = "trade_score_cache"

    id           = Column(Integer, primary_key=True, index=True)
    ticker       = Column(String(20), nullable=False, unique=True, index=True)
    score        = Column(Integer, nullable=False, default=0)
    label        = Column(String(50), nullable=True)
    emoji        = Column(String(10), nullable=True)
    css_color    = Column(String(20), nullable=True)
    daily_bullish  = Column(Boolean, nullable=True)
    weekly_bullish = Column(Boolean, nullable=True)
    price_vs_sma20 = Column(Float, nullable=True)
    breakdown_json = Column(Text, nullable=True)
    calculated_at  = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return (
            f"<TradeScoreCache("
            f"ticker={self.ticker}, "
            f"score={self.score})>"
        )


# ============================================
# TABLE 13: USER SETTINGS
# Stores alert preferences and app settings
# One row per setting key
# ============================================
class UserSettings(Base):
    __tablename__ = "user_settings"

    id          = Column(Integer, primary_key=True, index=True)
    setting_key = Column(String(100), nullable=False, unique=True)
    setting_value = Column(Text, nullable=True)
    updated_at  = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return (
            f"<UserSettings("
            f"key={self.setting_key}, "
            f"value={self.setting_value})>"
        )
# ============================================
# TABLE 14: PORTFOLIO SNAPSHOTS
# Records daily portfolio value for performance tracking
# Every scan saves a snapshot
# Used to calculate 1W, 1M, 3M, YTD, 1Y performance
# ============================================
class PortfolioSnapshot(Base):
    __tablename__ = "portfolio_snapshots"

    id             = Column(Integer, primary_key=True, index=True)
    snapshot_date  = Column(DateTime, nullable=False, index=True)
    total_value    = Column(Float, nullable=True)
    cash_value     = Column(Float, nullable=True)
    invested_value = Column(Float, nullable=True)
    stock_pnl      = Column(Float, nullable=True)
    created_at     = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return (
            f"<PortfolioSnapshot("
            f"date={self.snapshot_date}, "
            f"total={self.total_value})>"
        )

# ============================================
# DATABASE INITIALIZATION
# Creates all tables if they don't exist yet
# ============================================
def init_db():
    """
    Creates all database tables.
    Safe to run multiple times - only creates tables that don't exist.
    """
    Base.metadata.create_all(bind=engine)
    print("✅ Database tables created successfully")


def get_db():
    """
    Returns a database session.
    Use this whenever you need to read or write to the database.
    Always closes the session when done.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_db_session():
    """
    Returns a database session for use outside of FastAPI routes.
    Remember to close it manually after use.
    """
    return SessionLocal()