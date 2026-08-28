# app/data/market_data.py
# Fetches price data from yfinance and stores it in the database
# This is the data collection engine for the entire system

import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import sys
import os
import time

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from app.data.database import get_db_session, PriceData, Watchlist
from app.data.watchlist_loader import get_active_watchlist
import config


# ============================================
# FETCH PRICE DATA FOR A SINGLE TICKER
# ============================================
def fetch_price_data(ticker: str, period_days: int = 365) -> dict:
    """
    Fetches daily and weekly OHLCV data for a single ticker.

    Returns a dictionary with:
        'daily'  : pandas DataFrame with daily data
        'weekly' : pandas DataFrame with weekly data
        'error'  : error message if something went wrong
    """

    # Calculate the start date
    end_date = datetime.today()
    start_date = end_date - timedelta(days=period_days)

    try:
        # Download data from yfinance
        # auto_adjust=True adjusts for stock splits and dividends automatically
        ticker_obj = yf.Ticker(ticker)
        daily_df = ticker_obj.history(
            start=start_date.strftime('%Y-%m-%d'),
            end=end_date.strftime('%Y-%m-%d'),
            interval='1d',
            auto_adjust=True
        )

        # Check if we got any data back
        if daily_df.empty:
            return {
                'daily': None,
                'weekly': None,
                'error': f'No data returned for {ticker}'
            }

        # Convert daily data to weekly
        # We resample to weekly frequency
        # Using last close of the week, sum of volume
        weekly_df = daily_df.resample('W').agg({
            'Open': 'first',
            'High': 'max',
            'Low': 'min',
            'Close': 'last',
            'Volume': 'sum'
        }).dropna()

        return {
            'daily': daily_df,
            'weekly': weekly_df,
            'error': None
        }

    except Exception as e:
        return {
            'daily': None,
            'weekly': None,
            'error': str(e)
        }


# ============================================
# SAVE PRICE DATA TO DATABASE
# ============================================
def save_price_data_to_db(
    ticker: str,
    df: pd.DataFrame,
    timeframe: str,
    watchlist_id: int = None
) -> int:
    """
    Saves a DataFrame of price data to the database.
    Skips rows that already exist (no duplicates).

    Returns the number of new rows saved.
    """

    if df is None or df.empty:
        return 0

    db = get_db_session()
    saved_count = 0

    try:
        for date, row in df.iterrows():
            # Normalize the date (remove timezone info)
            if hasattr(date, 'tzinfo') and date.tzinfo is not None:
                date = date.replace(tzinfo=None)

            # Convert to plain datetime
            date_clean = pd.Timestamp(date).to_pydatetime().replace(tzinfo=None)

            # Check if this data point already exists in database
            existing = db.query(PriceData).filter(
                PriceData.ticker == ticker,
                PriceData.date == date_clean,
                PriceData.timeframe == timeframe
            ).first()

            if existing:
                # Already have this data point, skip it
                continue

            # Create new price data record
            price_record = PriceData(
                ticker=ticker,
                date=date_clean,
                timeframe=timeframe,
                open_price=float(row['Open']) if pd.notna(row['Open']) else None,
                high_price=float(row['High']) if pd.notna(row['High']) else None,
                low_price=float(row['Low']) if pd.notna(row['Low']) else None,
                close_price=float(row['Close']),
                volume=float(row['Volume']) if pd.notna(row['Volume']) else None,
                data_source='yfinance',
                watchlist_id=watchlist_id
            )

            db.add(price_record)
            saved_count += 1

        db.commit()
        return saved_count

    except Exception as e:
        db.rollback()
        print(f"   ❌ Error saving {ticker} {timeframe} data: {e}")
        return 0
    finally:
        db.close()


# ============================================
# FETCH AND STORE ONE TICKER (DAILY + WEEKLY)
# ============================================
def fetch_and_store_ticker(
    ticker: str,
    watchlist_id: int = None,
    period_days: int = None
) -> dict:
    """
    Fetches both daily and weekly data for one ticker
    and saves it to the database.

    Returns a result summary dictionary.
    """

    if period_days is None:
        period_days = config.HISTORICAL_DAYS

    # Fetch the data
    data = fetch_price_data(ticker, period_days)

    if data['error']:
        return {
            'ticker': ticker,
            'success': False,
            'error': data['error'],
            'daily_saved': 0,
            'weekly_saved': 0
        }

    # Save daily data
    daily_saved = save_price_data_to_db(
        ticker=ticker,
        df=data['daily'],
        timeframe='daily',
        watchlist_id=watchlist_id
    )

    # Save weekly data
    weekly_saved = save_price_data_to_db(
        ticker=ticker,
        df=data['weekly'],
        timeframe='weekly',
        watchlist_id=watchlist_id
    )

    return {
        'ticker': ticker,
        'success': True,
        'error': None,
        'daily_saved': daily_saved,
        'weekly_saved': weekly_saved
    }


# ============================================
# FETCH ALL TICKERS IN WATCHLIST
# ============================================
def fetch_all_watchlist_data(period_days: int = None) -> dict:
    """
    Fetches price data for every active ticker in the watchlist.
    This is the main function called by the scheduler.

    Shows a progress indicator so you can see it working.
    """

    if period_days is None:
        period_days = config.HISTORICAL_DAYS

    # Get the current watchlist from database
    watchlist = get_active_watchlist()

    if not watchlist:
        print("⚠️  Watchlist is empty. Run Phase 1 first.")
        return {}

    total = len(watchlist)
    print(f"\n🔄 Fetching price data for {total} tickers...")
    print(f"   Period: last {period_days} days")
    print(f"   Timeframes: daily + weekly")
    print("-" * 50)

    results = {
        'success': [],
        'failed': [],
        'total': total,
        'total_daily_saved': 0,
        'total_weekly_saved': 0
    }

    for i, item in enumerate(watchlist, 1):
        ticker = item['ticker']
        watchlist_id = item['id']

        # Show progress
        print(f"   [{i:2d}/{total}] {ticker:<8}", end=" ")

        # Fetch and store
        result = fetch_and_store_ticker(
            ticker=ticker,
            watchlist_id=watchlist_id,
            period_days=period_days
        )

        if result['success']:
            daily = result['daily_saved']
            weekly = result['weekly_saved']
            results['success'].append(ticker)
            results['total_daily_saved'] += daily
            results['total_weekly_saved'] += weekly
            print(f"✅  daily:{daily:3d} bars  weekly:{weekly:3d} bars")
        else:
            results['failed'].append({
                'ticker': ticker,
                'error': result['error']
            })
            print(f"❌  ERROR: {result['error']}")

        # Small delay to be respectful to yfinance
        # Avoids hitting rate limits
        time.sleep(0.3)

    # Print summary
    print("-" * 50)
    print(f"\n📊 Data Fetch Complete:")
    print(f"   ✅ Successful: {len(results['success'])} tickers")
    print(f"   ❌ Failed:     {len(results['failed'])} tickers")
    print(f"   📈 Daily bars saved:  {results['total_daily_saved']}")
    print(f"   📅 Weekly bars saved: {results['total_weekly_saved']}")

    if results['failed']:
        print(f"\n⚠️  Failed tickers:")
        for item in results['failed']:
            print(f"   {item['ticker']}: {item['error']}")

    return results


# ============================================
# GET LATEST PRICE FOR A TICKER
# ============================================
def get_latest_price(ticker: str) -> dict:
    """
    Gets the most recent price data for a ticker from the database.
    Returns a dictionary with price info, or None if not found.
    """

    db = get_db_session()
    try:
        latest = db.query(PriceData).filter(
            PriceData.ticker == ticker,
            PriceData.timeframe == 'daily'
        ).order_by(PriceData.date.desc()).first()

        if not latest:
            return None

        return {
            'ticker': ticker,
            'date': latest.date,
            'open': latest.open_price,
            'high': latest.high_price,
            'low': latest.low_price,
            'close': latest.close_price,
            'volume': latest.volume,
            'timeframe': 'daily'
        }
    finally:
        db.close()


# ============================================
# GET PRICE HISTORY FOR A TICKER
# ============================================
def get_price_history(
    ticker: str,
    timeframe: str = 'daily',
    days: int = 100
) -> pd.DataFrame:
    """
    Gets recent price history for a ticker from the database.
    Returns a pandas DataFrame sorted by date (oldest first).

    This is used by the SMA calculator in Phase 3.
    """

    db = get_db_session()
    try:
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        records = db.query(PriceData).filter(
            PriceData.ticker == ticker,
            PriceData.timeframe == timeframe,
            PriceData.date >= cutoff_date
        ).order_by(PriceData.date.asc()).all()

        if not records:
            return pd.DataFrame()

        # Convert to DataFrame
        data = [{
            'date': r.date,
            'open': r.open_price,
            'high': r.high_price,
            'low': r.low_price,
            'close': r.close_price,
            'volume': r.volume
        } for r in records]

        df = pd.DataFrame(data)
        df.set_index('date', inplace=True)
        return df

    finally:
        db.close()


# ============================================
# GET PRICE CHANGE (for alert detection)
# ============================================
def get_price_change_today(ticker: str) -> dict:
    """
    Calculates the most recent price change vs previous bar.
    Works correctly on weekends and Mondays by using
    the two most recent available trading days.

    Returns percentage change and volume ratio.
    """

    db = get_db_session()
    try:
        # Get the 2 most recent daily records
        recent = db.query(PriceData).filter(
            PriceData.ticker == ticker,
            PriceData.timeframe == 'daily'
        ).order_by(PriceData.date.desc()).limit(2).all()

        if len(recent) < 2:
            return None

        latest    = recent[0]
        previous  = recent[1]

        # Calculate price change
        price_change_pct = (
            (latest.close_price - previous.close_price)
            / previous.close_price * 100
        )

        # Calculate volume ratio
        volume_ratio = None
        if (previous.volume
                and previous.volume > 0
                and latest.volume):
            volume_ratio = latest.volume / previous.volume

        # How old is this data?
        from datetime import datetime
        data_age_hours = (
            (datetime.utcnow() - latest.date).total_seconds() / 3600
            if latest.date else None
        )

        return {
            'ticker':           ticker,
            'date':             latest.date,
            'close':            latest.close_price,
            'prev_close':       previous.close_price,
            'price_change_pct': round(price_change_pct, 2),
            'volume':           latest.volume,
            'prev_volume':      previous.volume,
            'volume_ratio':     round(volume_ratio, 2) if volume_ratio else None,
            'data_age_hours':   round(data_age_hours, 1) if data_age_hours else None,
            'is_stale':         data_age_hours > 72 if data_age_hours else False,
        }

    finally:
        db.close()