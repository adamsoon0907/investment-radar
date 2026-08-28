# app/data/earnings_tracker.py
# Tracks earnings dates for all watchlist tickers
# Generates pre-earnings and post-earnings alerts
# Data source: yfinance (free, no API key needed)

import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import sys
import os
import time

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
)

from app.data.database import get_db_session, EarningsData
from app.data.watchlist_loader import get_active_watchlist
import config


# ============================================
# FETCH EARNINGS DATA FOR ONE TICKER
# ============================================
def fetch_earnings_for_ticker(ticker: str) -> dict:
    """
    Fetches earnings date and recent earnings results
    from yfinance for a single ticker.

    Returns a dictionary with earnings info.
    Returns None if data unavailable.
    """

    try:
        stock = yf.Ticker(ticker)
        info  = stock.info

        result = {
            'ticker':               ticker,
            'next_earnings_date':   None,
            'earnings_time':        'Unknown',
            'last_earnings_date':   None,
            'last_eps_actual':      None,
            'last_eps_estimate':    None,
            'last_eps_surprise':    None,
            'last_revenue_actual':  None,
            'last_revenue_estimate':None,
            'last_revenue_surprise':None,
        }

        # ---- Next earnings date ----
        earnings_ts = info.get('earningsTimestamp')
        if earnings_ts:
            next_date = datetime.fromtimestamp(earnings_ts)
            result['next_earnings_date'] = next_date

        # Earnings time (before/after market)
        earnings_call = info.get('earningsCall')
        if not earnings_call:
            # Try alternative field
            earnings_time_str = info.get(
                'earningsTimestampStart', None
            )
            if earnings_time_str:
                result['earnings_time'] = 'BMO'
            else:
                result['earnings_time'] = 'Unknown'

        # ---- Historical earnings (EPS) ----
        try:
            earnings_hist = stock.earnings_dates

            if (earnings_hist is not None
                    and not earnings_hist.empty):

                # Get most recent past earnings
                now   = datetime.now()
                past  = earnings_hist[
                    earnings_hist.index < pd.Timestamp(now)
                ]

                if not past.empty:
                    latest = past.iloc[0]

                    eps_actual   = latest.get('Reported EPS')
                    eps_estimate = latest.get('EPS Estimate')

                    if pd.notna(eps_actual):
                        result['last_eps_actual'] = float(eps_actual)

                    if pd.notna(eps_estimate):
                        result['last_eps_estimate'] = float(eps_estimate)

                    # Calculate EPS surprise %
                    if (result['last_eps_actual'] is not None
                            and result['last_eps_estimate'] is not None
                            and result['last_eps_estimate'] != 0):
                        surprise = (
                            (result['last_eps_actual']
                             - result['last_eps_estimate'])
                            / abs(result['last_eps_estimate']) * 100
                        )
                        result['last_eps_surprise'] = round(surprise, 2)

                    # Last earnings date
                    last_date = past.index[0]
                    if hasattr(last_date, 'to_pydatetime'):
                        last_date = last_date.to_pydatetime()
                    result['last_earnings_date'] = last_date

        except Exception:
            pass

        # ---- Revenue data ----
        try:
            financials = stock.quarterly_financials

            if (financials is not None
                    and not financials.empty
                    and 'Total Revenue' in financials.index):

                revenue_row = financials.loc['Total Revenue']
                if len(revenue_row) > 0:
                    result['last_revenue_actual'] = float(
                        revenue_row.iloc[0]
                    )

        except Exception:
            pass

        return result

    except Exception as e:
        return None


# ============================================
# SAVE EARNINGS DATA TO DATABASE
# ============================================
def save_earnings_to_db(earnings_data: dict) -> bool:
    """
    Saves or updates earnings data for a ticker.
    Preserves alert sent flags if they exist.
    """

    if not earnings_data:
        return False

    ticker = earnings_data['ticker']
    db     = get_db_session()

    try:
        # Check if record exists
        existing = db.query(EarningsData).filter(
            EarningsData.ticker == ticker
        ).first()

        # Calculate days until earnings
        days_until = None
        next_date = earnings_data.get('next_earnings_date')

        if next_date:
            if isinstance(next_date, datetime):
                delta = next_date.date() - datetime.now().date()
                days_until = delta.days

            # If the date is in the past, it is not a
            # "next" earnings date — it is the last one
            # Move it to last_earnings_date instead
            if days_until is not None and days_until < 0:
                # Only move if we do not already have
                # a better last_earnings_date
                if not earnings_data.get('last_earnings_date'):
                    earnings_data['last_earnings_date'] = next_date
                next_date = None
                days_until = None

        if existing:
            # Update existing record
            # But reset alert flags if earnings date changed
            old_date = existing.next_earnings_date

            if (old_date and next_date
                    and abs((old_date - next_date).days) > 3):
                # Earnings date changed — reset alert flags
                existing.alert_3day_sent  = False
                existing.alert_1day_sent  = False
                existing.alert_result_sent = False

            existing.next_earnings_date    = next_date
            existing.earnings_time         = earnings_data.get(
                'earnings_time', 'Unknown'
            )
            existing.days_until_earnings   = days_until
            existing.last_earnings_date    = earnings_data.get(
                'last_earnings_date'
            )
            existing.last_eps_actual       = earnings_data.get(
                'last_eps_actual'
            )
            existing.last_eps_estimate     = earnings_data.get(
                'last_eps_estimate'
            )
            existing.last_eps_surprise     = earnings_data.get(
                'last_eps_surprise'
            )
            existing.last_revenue_actual   = earnings_data.get(
                'last_revenue_actual'
            )
            existing.last_updated          = datetime.utcnow()

        else:
            # Create new record
            record = EarningsData(
                ticker=ticker,
                next_earnings_date=next_date,
                earnings_time=earnings_data.get(
                    'earnings_time', 'Unknown'
                ),
                days_until_earnings=days_until,
                last_earnings_date=earnings_data.get(
                    'last_earnings_date'
                ),
                last_eps_actual=earnings_data.get(
                    'last_eps_actual'
                ),
                last_eps_estimate=earnings_data.get(
                    'last_eps_estimate'
                ),
                last_eps_surprise=earnings_data.get(
                    'last_eps_surprise'
                ),
                last_revenue_actual=earnings_data.get(
                    'last_revenue_actual'
                ),
                last_updated=datetime.utcnow()
            )
            db.add(record)

        db.commit()
        return True

    except Exception as e:
        db.rollback()
        print(f"   ❌ Error saving earnings for {ticker}: {e}")
        return False
    finally:
        db.close()


# ============================================
# FETCH EARNINGS FOR ALL WATCHLIST TICKERS
# ============================================
def fetch_all_earnings(skip_existing: bool = True) -> dict:
    """
    Fetches earnings dates for all active watchlist tickers.
    Called during the weekly refresh or on demand.

    skip_existing: If True, skip tickers updated in last 24 hours
                   Set False to force full refresh
    """

    watchlist = get_active_watchlist()
    total     = len(watchlist)

    print(f"\n📅 Fetching earnings data for {total} tickers...")
    print("-" * 50)

    results = {
        'updated':    0,
        'skipped':    0,
        'failed':     0,
        'upcoming':   []  # Tickers with earnings in next 14 days
    }

    db = get_db_session()

    for i, item in enumerate(watchlist, 1):
        ticker = item['ticker']

        # Check if recently updated
        if skip_existing:
            existing = db.query(EarningsData).filter(
                EarningsData.ticker == ticker
            ).first()

            if existing:
                hours_old = (
                    (datetime.utcnow() - existing.last_updated)
                    .total_seconds() / 3600
                )
                if hours_old < 23:
                    results['skipped'] += 1
                    continue

        print(f"   [{i:2d}/{total}] {ticker:<8}", end=" ")

        data = fetch_earnings_for_ticker(ticker)

        if data:
            save_earnings_to_db(data)
            results['updated'] += 1

            next_date = data.get('next_earnings_date')
            days_until = None

            if next_date:
                delta = next_date.date() - datetime.now().date()
                days_until = delta.days

            # Only count as upcoming if in the future
            if next_date and days_until is not None and days_until >= 0:
                if days_until <= 14:
                    results['upcoming'].append({
                        'ticker': ticker,
                        'date': next_date,
                        'days': days_until,
                        'portfolio': item['in_portfolio']
                    })

                print(
                    f"✅ Next: "
                    f"{next_date.strftime('%Y-%m-%d')} "
                    f"({days_until}d)"
                )
            elif next_date and days_until is not None and days_until < 0:
                # Past date returned by yfinance
                # Next quarter not yet published
                last_str = next_date.strftime('%Y-%m-%d')
                print(
                    f"✅ Last reported: {last_str} "
                    f"| Next Q not yet published"
                )
            else:
                print("✅ No upcoming date found")
        else:
            results['failed'] += 1
            print("❌ Failed")

        # Respect rate limits
        time.sleep(0.3)

    db.close()

    print(f"\n📅 Earnings fetch complete:")
    print(f"   Updated: {results['updated']}")
    print(f"   Skipped: {results['skipped']}")
    print(f"   Failed:  {results['failed']}")

    if results['upcoming']:
        print(f"\n⚠️  UPCOMING EARNINGS (next 14 days):")
        upcoming_sorted = sorted(
            results['upcoming'], key=lambda x: x['days']
        )
        for item in upcoming_sorted:
            port = " 💼 [PORTFOLIO]" if item['portfolio'] else ""
            print(
                f"   {item['ticker']:<8} "
                f"{item['date'].strftime('%Y-%m-%d')} "
                f"({item['days']} days){port}"
            )

    return results


# ============================================
# CHECK AND GENERATE EARNINGS ALERTS
# ============================================
def check_earnings_alerts() -> list:
    """
    Checks all tickers for upcoming earnings and
    generates alerts when appropriate.

    Alert rules:
    - 3 days before: MEDIUM alert (all tickers)
    - 1 day before:  HIGH alert (portfolio = HIGH, others = MEDIUM)
    - Same day:      HIGH alert for portfolio tickers

    Returns list of generated alert dictionaries.
    """

    from app.data.database import Alert

    db           = get_db_session()
    alerts_made  = []

    try:
        # Get all earnings records
        all_earnings = db.query(EarningsData).all()

        # Get watchlist for portfolio flag
        watchlist    = get_active_watchlist()
        portfolio_set = set(
            t['ticker'] for t in watchlist if t['in_portfolio']
        )
        watchlist_ids = {
            t['ticker']: t['id'] for t in watchlist
        }

        for record in all_earnings:
            ticker     = record.ticker
            next_date  = record.next_earnings_date
            days_until = record.days_until_earnings
            is_port    = ticker in portfolio_set
            wl_id      = watchlist_ids.get(ticker)

            if not next_date or days_until is None:
                continue

            # Recalculate days_until freshly
            delta      = next_date.date() - datetime.now().date()
            days_until = delta.days

            # Update in db
            record.days_until_earnings = days_until

            port_tag  = " [PORTFOLIO]" if is_port else ""
            date_str  = next_date.strftime('%Y-%m-%d')
            time_str  = record.earnings_time or 'Unknown'

            # ---- 3-DAY ALERT ----
            if days_until == 3 and not record.alert_3day_sent:
                priority = 'HIGH' if is_port else 'MEDIUM'
                title    = (
                    f"📅 {ticker}{port_tag}: "
                    f"Earnings in 3 days ({date_str})"
                )
                message = (
                    f"Earnings Alert — 3 Days\n"
                    f"Ticker:    {ticker}{port_tag}\n"
                    f"Date:      {date_str}\n"
                    f"Time:      {time_str}\n"
                    f"Days away: 3\n\n"
                    f"Recent EPS: "
                    f"{_format_eps(record)}\n"
                    f"\n"
                    f"Consider reviewing position size "
                    f"and risk before earnings."
                )

                alert = _save_earnings_alert(
                    db, ticker, 'earnings_upcoming',
                    priority, title, message, wl_id
                )
                if alert:
                    record.alert_3day_sent = True
                    alerts_made.append(alert)

            # ---- 1-DAY ALERT ----
            elif days_until == 1 and not record.alert_1day_sent:
                priority = 'HIGH' if is_port else 'MEDIUM'
                title    = (
                    f"⚠️ {ticker}{port_tag}: "
                    f"Earnings TOMORROW ({date_str})"
                )
                message = (
                    f"Earnings Alert — Tomorrow\n"
                    f"Ticker:    {ticker}{port_tag}\n"
                    f"Date:      {date_str}\n"
                    f"Time:      {time_str}\n\n"
                    f"Recent EPS: "
                    f"{_format_eps(record)}\n"
                    f"\n"
                    f"High volatility expected around "
                    f"earnings. Review your position."
                )

                alert = _save_earnings_alert(
                    db, ticker, 'earnings_upcoming',
                    priority, title, message, wl_id
                )
                if alert:
                    record.alert_1day_sent = True
                    alerts_made.append(alert)

            # ---- SAME DAY ALERT ----
            elif days_until == 0 and not record.alert_1day_sent:
                priority = 'HIGH' if is_port else 'MEDIUM'
                title    = (
                    f"🚨 {ticker}{port_tag}: "
                    f"Earnings TODAY ({time_str})"
                )
                message = (
                    f"Earnings Alert — Today\n"
                    f"Ticker:    {ticker}{port_tag}\n"
                    f"Date:      {date_str}\n"
                    f"Time:      {time_str}\n\n"
                    f"Earnings are today. "
                    f"Expect significant volatility."
                )

                alert = _save_earnings_alert(
                    db, ticker, 'earnings_upcoming',
                    priority, title, message, wl_id
                )
                if alert:
                    record.alert_1day_sent = True
                    alerts_made.append(alert)

        db.commit()

    except Exception as e:
        db.rollback()
        print(f"❌ Earnings alert check error: {e}")
    finally:
        db.close()

    return alerts_made


def _format_eps(record: EarningsData) -> str:
    """Formats EPS data into a readable string."""
    if record.last_eps_actual is None:
        return "Not available"

    actual   = record.last_eps_actual
    estimate = record.last_eps_estimate
    surprise = record.last_eps_surprise

    if estimate is None:
        return f"${actual:.2f} (no estimate)"

    beat_miss = "BEAT" if surprise and surprise > 0 else "MISS"
    return (
        f"${actual:.2f} vs est ${estimate:.2f} "
        f"— {beat_miss} by {abs(surprise):.1f}%"
        if surprise is not None
        else f"${actual:.2f} vs est ${estimate:.2f}"
    )


def _save_earnings_alert(
    db, ticker, alert_type, priority,
    title, message, watchlist_id
):
    """Helper to save an earnings alert to the database."""
    from app.data.database import Alert

    try:
        alert = Alert(
            ticker=ticker,
            alert_type=alert_type,
            priority=priority,
            title=title,
            message=message,
            is_sent=False,
            is_read=False,
            watchlist_id=watchlist_id
        )
        db.add(alert)
        db.flush()

        port_tag = "[PORTFOLIO]" if "[PORTFOLIO]" in title else ""
        print(
            f"   📅 [{priority}] {ticker}{port_tag}: "
            f"{title[:60]}"
        )
        return alert

    except Exception as e:
        print(f"   ❌ Error saving earnings alert: {e}")
        return None


# ============================================
# GET UPCOMING EARNINGS FROM DATABASE
# ============================================
def get_upcoming_earnings(days_ahead: int = 30) -> list:
    """
    Returns all tickers with earnings in the next N days.
    Used by the dashboard earnings calendar.
    """

    db = get_db_session()
    try:
        cutoff = datetime.now() + timedelta(days=days_ahead)
        now    = datetime.now()

        records = db.query(EarningsData).filter(
            EarningsData.next_earnings_date >= now,
            EarningsData.next_earnings_date <= cutoff
        ).order_by(
            EarningsData.next_earnings_date.asc()
        ).all()

        # Get watchlist for portfolio info
        watchlist    = get_active_watchlist()
        portfolio_set = set(
            t['ticker'] for t in watchlist if t['in_portfolio']
        )

        return [
            {
                'ticker':       r.ticker,
                'date':         r.next_earnings_date,
                'days_until':   r.days_until_earnings,
                'time':         r.earnings_time or 'Unknown',
                'last_eps':     r.last_eps_actual,
                'last_surprise':r.last_eps_surprise,
                'in_portfolio': r.ticker in portfolio_set,
            }
            for r in records
        ]
    finally:
        db.close()


# ============================================
# GET EARNINGS DATA FOR ONE TICKER
# ============================================
def get_ticker_earnings(ticker: str) -> dict:
    """
    Returns earnings data for a specific ticker.
    Used by ticker detail page in dashboard.
    """

    db = get_db_session()
    try:
        record = db.query(EarningsData).filter(
            EarningsData.ticker == ticker
        ).first()

        if not record:
            return None

        days_until = None
        if record.next_earnings_date:
            delta      = (
                record.next_earnings_date.date()
                - datetime.now().date()
            )
            days_until = delta.days

        return {
            'ticker':               record.ticker,
            'next_earnings_date':   record.next_earnings_date,
            'earnings_time':        record.earnings_time,
            'days_until':           days_until,
            'last_earnings_date':   record.last_earnings_date,
            'last_eps_actual':      record.last_eps_actual,
            'last_eps_estimate':    record.last_eps_estimate,
            'last_eps_surprise':    record.last_eps_surprise,
            'last_revenue_actual':  record.last_revenue_actual,
            'last_updated':         record.last_updated,
        }
    finally:
        db.close()