# app/analysis/relative_strength.py
# Calculates relative strength vs SPY for all watchlist tickers
# Also tracks sector ETF performance for rotation detection

import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import sys
import os
import time

sys.path.insert(
    0,
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)
    )))
)

from app.data.database import get_db_session, RelativeStrength
from app.data.watchlist_loader import get_active_watchlist
import config


# ============================================
# SECTOR ETFs TO TRACK
# These represent the main market sectors
# ============================================
SECTOR_ETFS = {
    'SPY':  'S&P 500 (Benchmark)',
    'QQQ':  'Nasdaq 100 (Tech/Growth)',
    'XLK':  'Technology',
    'XLF':  'Financials',
    'XLE':  'Energy',
    'XLV':  'Healthcare',
    'XLC':  'Communication Services',
    'XLI':  'Industrials',
    'XLB':  'Materials',
    'ARKK': 'Innovation/Disruptive',
    'BITQ': 'Crypto/Blockchain',
    'XAR':  'Aerospace & Defense',
    'XLP':  'Consumer Staples',
    'XLY':  'Consumer Discretionary',
}

# Lookback periods for RS calculation
RS_PERIODS = {
    '10d':  10,
    '20d':  20,
    '50d':  50,
}


# ============================================
# FETCH SPY DATA (benchmark)
# ============================================
def fetch_spy_returns(days: int = 60) -> pd.Series:
    """
    Fetches SPY price history and calculates
    daily returns. Used as the benchmark for
    all relative strength calculations.

    Returns a pandas Series of SPY cumulative returns.
    """

    try:
        end_date   = datetime.today()
        start_date = end_date - timedelta(days=days + 10)

        spy = yf.Ticker('SPY')
        df  = spy.history(
            start=start_date.strftime('%Y-%m-%d'),
            end=end_date.strftime('%Y-%m-%d'),
            interval='1d',
            auto_adjust=True
        )

        if df.empty:
            return pd.Series(dtype=float)

        return df['Close']

    except Exception:
        return pd.Series(dtype=float)


# ============================================
# CALCULATE RETURN OVER N DAYS
# ============================================
def calculate_return(prices: pd.Series, days: int) -> float:
    """
    Calculates the percentage return over the last N trading days.
    Uses the most recent available data.

    Returns None if insufficient data.
    """

    if prices is None or len(prices) < days + 1:
        return None

    try:
        # Get last N+1 prices (need N+1 to calculate N returns)
        recent     = prices.tail(days + 1)
        start_price = float(recent.iloc[0])
        end_price   = float(recent.iloc[-1])

        if start_price <= 0:
            return None

        return round(
            ((end_price - start_price) / start_price) * 100, 2
        )

    except Exception:
        return None


# ============================================
# CALCULATE RS FOR ONE TICKER
# ============================================
def calculate_rs_for_ticker(
    ticker: str,
    spy_prices: pd.Series,
    days: int = 60
) -> dict:
    """
    Calculates relative strength for a single ticker
    vs SPY across multiple timeframes.

    Returns dict with RS scores or None on failure.
    """

    try:
        end_date   = datetime.today()
        start_date = end_date - timedelta(days=days + 10)

        ticker_obj = yf.Ticker(ticker)
        df         = ticker_obj.history(
            start=start_date.strftime('%Y-%m-%d'),
            end=end_date.strftime('%Y-%m-%d'),
            interval='1d',
            auto_adjust=True
        )

        if df.empty or len(df) < 15:
            return None

        ticker_prices = df['Close']

        # Align dates between ticker and SPY
        common_dates = ticker_prices.index.intersection(
            spy_prices.index
        )

        if len(common_dates) < 15:
            return None

        t_aligned   = ticker_prices[common_dates]
        spy_aligned = spy_prices[common_dates]

        # Calculate returns for each period
        results = {'ticker': ticker}

        for period_name, period_days in RS_PERIODS.items():
            t_return   = calculate_return(t_aligned, period_days)
            spy_return = calculate_return(spy_aligned, period_days)

            if t_return is not None and spy_return is not None:
                rs = round(t_return - spy_return, 2)
                results[f'rs_{period_name}']            = rs
                results[f'ticker_return_{period_name}'] = t_return
                results[f'spy_return_{period_name}']    = spy_return
            else:
                results[f'rs_{period_name}']            = None
                results[f'ticker_return_{period_name}'] = None
                results[f'spy_return_{period_name}']    = None

        return results

    except Exception:
        return None


# ============================================
# SAVE RS TO DATABASE
# ============================================
def save_rs_to_db(
    ticker: str,
    rs_data: dict,
    is_sector: bool = False
) -> bool:
    """
    Saves or updates RS data for a ticker.
    """

    if not rs_data:
        return False

    db  = get_db_session()
    now = datetime.utcnow()

    try:
        # Check if record exists for today
        today_start = now.replace(
            hour=0, minute=0, second=0, microsecond=0
        )

        existing = db.query(RelativeStrength).filter(
            RelativeStrength.ticker == ticker,
            RelativeStrength.date   >= today_start
        ).first()

        if existing:
            existing.rs_10d              = rs_data.get('rs_10d')
            existing.rs_20d              = rs_data.get('rs_20d')
            existing.rs_50d              = rs_data.get('rs_50d')
            existing.ticker_return_20d   = rs_data.get(
                'ticker_return_20d'
            )
            existing.spy_return_20d      = rs_data.get(
                'spy_return_20d'
            )
            existing.calculated_at       = now
        else:
            record = RelativeStrength(
                ticker=ticker,
                date=now,
                rs_10d=rs_data.get('rs_10d'),
                rs_20d=rs_data.get('rs_20d'),
                rs_50d=rs_data.get('rs_50d'),
                ticker_return_20d=rs_data.get(
                    'ticker_return_20d'
                ),
                spy_return_20d=rs_data.get('spy_return_20d'),
                is_sector_etf=is_sector,
                calculated_at=now
            )
            db.add(record)

        db.commit()
        return True

    except Exception as e:
        db.rollback()
        return False
    finally:
        db.close()


# ============================================
# RUN RS FOR ALL WATCHLIST TICKERS
# ============================================
def run_rs_engine() -> dict:
    """
    Calculates RS for all watchlist tickers
    and all sector ETFs.

    This is the main function called by the scheduler.
    """

    print(f"\n📊 Running Relative Strength Engine...")
    print("-" * 50)

    # Fetch SPY first (benchmark for everything)
    print("   Fetching SPY benchmark data...")
    spy_prices = fetch_spy_returns(days=70)

    if spy_prices.empty:
        print("   ❌ Could not fetch SPY data — skipping RS")
        return {'success': False, 'error': 'SPY data unavailable'}

    print(f"   ✅ SPY data: {len(spy_prices)} bars")

    results = {
        'success':         True,
        'tickers_updated': 0,
        'sectors_updated': 0,
        'failed':          0,
        'top_rs':          [],
        'bottom_rs':       [],
        'sector_rs':       [],
    }

    # ---- SECTOR ETFs FIRST ----
    print(f"\n   Calculating sector ETF RS...")
    sector_rs_data = []

    for etf, name in SECTOR_ETFS.items():
        if etf == 'SPY':
            continue  # Skip SPY itself

        rs_data = calculate_rs_for_ticker(
            etf, spy_prices, days=70
        )

        if rs_data:
            save_rs_to_db(etf, rs_data, is_sector=True)
            rs_20 = rs_data.get('rs_20d')
            results['sectors_updated'] += 1

            if rs_20 is not None:
                sector_rs_data.append({
                    'ticker': etf,
                    'name':   name,
                    'rs_20d': rs_20,
                    'return_20d': rs_data.get(
                        'ticker_return_20d'
                    )
                })

        time.sleep(0.2)

    # Sort sectors by RS
    sector_rs_data.sort(
        key=lambda x: x['rs_20d'] or 0, reverse=True
    )
    results['sector_rs'] = sector_rs_data

    if sector_rs_data:
        print(f"   Sector leaders (20d RS vs SPY):")
        for s in sector_rs_data[:3]:
            print(
                f"   🟢 {s['ticker']:<6} "
                f"{s['name']:<30} "
                f"RS: {s['rs_20d']:+.1f}%"
            )
        print(f"   Sector laggards:")
        for s in sector_rs_data[-3:]:
            print(
                f"   🔴 {s['ticker']:<6} "
                f"{s['name']:<30} "
                f"RS: {s['rs_20d']:+.1f}%"
            )

    # ---- WATCHLIST TICKERS ----
    watchlist = get_active_watchlist()
    total     = len(watchlist)
    print(f"\n   Calculating watchlist RS ({total} tickers)...")

    all_ticker_rs = []

    for i, item in enumerate(watchlist, 1):
        ticker = item['ticker']

        rs_data = calculate_rs_for_ticker(
            ticker, spy_prices, days=70
        )

        if rs_data:
            save_rs_to_db(ticker, rs_data, is_sector=False)
            rs_20 = rs_data.get('rs_20d')
            results['tickers_updated'] += 1

            if rs_20 is not None:
                all_ticker_rs.append({
                    'ticker':     ticker,
                    'category':   item['category'],
                    'rs_20d':     rs_20,
                    'portfolio':  item['in_portfolio'],
                    'return_20d': rs_data.get(
                        'ticker_return_20d'
                    )
                })
        else:
            results['failed'] += 1

        time.sleep(0.2)

    # Sort and get top/bottom
    all_ticker_rs.sort(
        key=lambda x: x['rs_20d'] or 0, reverse=True
    )
    results['top_rs']    = all_ticker_rs[:10]
    results['bottom_rs'] = all_ticker_rs[-10:]

    print(f"\n✅ RS Engine Complete:")
    print(f"   Tickers: {results['tickers_updated']}")
    print(f"   Sectors: {results['sectors_updated']}")
    print(f"   Failed:  {results['failed']}")

    return results


# ============================================
# GET RS DATA FROM DATABASE
# ============================================
def get_rs_for_ticker(ticker: str) -> dict:
    """
    Gets the latest RS data for a ticker from the database.
    """

    db = get_db_session()
    try:
        record = db.query(RelativeStrength).filter(
            RelativeStrength.ticker == ticker
        ).order_by(
            RelativeStrength.calculated_at.desc()
        ).first()

        if not record:
            return None

        return {
            'ticker':      record.ticker,
            'rs_10d':      record.rs_10d,
            'rs_20d':      record.rs_20d,
            'rs_50d':      record.rs_50d,
            'return_20d':  record.ticker_return_20d,
            'spy_20d':     record.spy_return_20d,
            'updated_at':  record.calculated_at,
        }
    finally:
        db.close()


def get_all_rs_data() -> list:
    """
    Gets latest RS data for all tickers.
    Used by dashboard watchlist table.
    """

    db  = get_db_session()
    now = datetime.utcnow()

    try:
        # Get most recent RS for each ticker
        # using a subquery approach
        from sqlalchemy import func

        subq = db.query(
            RelativeStrength.ticker,
            func.max(RelativeStrength.calculated_at).label(
                'max_date'
            )
        ).filter(
            RelativeStrength.is_sector_etf == False
        ).group_by(
            RelativeStrength.ticker
        ).subquery()

        records = db.query(RelativeStrength).join(
            subq,
            (RelativeStrength.ticker == subq.c.ticker) &
            (RelativeStrength.calculated_at == subq.c.max_date)
        ).all()

        return [
            {
                'ticker':    r.ticker,
                'rs_10d':    r.rs_10d,
                'rs_20d':    r.rs_20d,
                'rs_50d':    r.rs_50d,
                'return_20d':r.ticker_return_20d,
            }
            for r in records
        ]

    finally:
        db.close()


def get_sector_rs_data() -> list:
    """
    Gets latest RS data for all sector ETFs.
    Used by dashboard sector rotation view.
    """

    db = get_db_session()
    try:
        from sqlalchemy import func

        subq = db.query(
            RelativeStrength.ticker,
            func.max(RelativeStrength.calculated_at).label(
                'max_date'
            )
        ).filter(
            RelativeStrength.is_sector_etf == True
        ).group_by(
            RelativeStrength.ticker
        ).subquery()

        records = db.query(RelativeStrength).join(
            subq,
            (RelativeStrength.ticker == subq.c.ticker) &
            (RelativeStrength.calculated_at == subq.c.max_date)
        ).all()

        result = []
        for r in records:
            name = SECTOR_ETFS.get(r.ticker, r.ticker)
            result.append({
                'ticker':    r.ticker,
                'name':      name,
                'rs_10d':    r.rs_10d,
                'rs_20d':    r.rs_20d,
                'rs_50d':    r.rs_50d,
                'return_20d':r.ticker_return_20d,
            })

        result.sort(
            key=lambda x: x['rs_20d'] or 0,
            reverse=True
        )
        return result

    finally:
        db.close()


def get_top_rs_tickers(n: int = 10) -> list:
    """
    Returns top N tickers by 20-day RS score.
    Used for the watchlist RS leaders view.
    """

    all_data = get_all_rs_data()
    valid    = [
        d for d in all_data
        if d['rs_20d'] is not None
    ]
    valid.sort(key=lambda x: x['rs_20d'], reverse=True)
    return valid[:n]