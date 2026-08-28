# app/analysis/alert_engine.py
# Detects alert conditions across the entire watchlist
# Applies cooldown logic to prevent spam
# Stores alerts in the database
# Does NOT send notifications yet (that is Phase 6)

import pandas as pd
from datetime import datetime, timedelta
import sys
import os

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from app.data.database import get_db_session, Alert, Watchlist
from app.data.market_data import get_price_change_today, get_price_history
from app.data.watchlist_loader import get_active_watchlist
from app.analysis.sma_engine import (
    run_sma_engine_for_all,
    get_sma_status,
    calculate_sma_for_ticker,
    detect_crossover,
    classify_trend
)
import config

# ============================================
# READ USER ALERT PREFERENCES
# ============================================
def get_alert_preferences() -> dict:
    """
    Reads alert preferences from the database.
    Returns defaults if not configured.
    """
    from app.data.database import get_db_session, UserSettings

    defaults = {
        'price_movement_enabled':   True,
        'price_movement_threshold': 5.0,
        'sma_crossover_enabled':    True,
        'volume_spike_enabled':     True,
        'extension_warning_enabled':True,
        'earnings_enabled':         True,
        'insider_buying_enabled':   True,
        'rsi_oversold_enabled':     True,
        'rsi_overbought_enabled':   True,
        'rsi_oversold_threshold':   30,
        'rsi_overbought_threshold': 70,
        'portfolio_lower_threshold':True,
    }

    db = get_db_session()
    try:
        settings = db.query(UserSettings).all()
        prefs    = defaults.copy()

        for s in settings:
            key = s.setting_key
            val = s.setting_value

            if key in prefs:
                # Convert to correct type
                if isinstance(defaults[key], bool):
                    prefs[key] = val.lower() == 'true'
                elif isinstance(defaults[key], float):
                    try:
                        prefs[key] = float(val)
                    except Exception:
                        pass
                elif isinstance(defaults[key], int):
                    try:
                        prefs[key] = int(val)
                    except Exception:
                        pass

        return prefs

    except Exception:
        return defaults
    finally:
        db.close()

# ============================================
# COOLDOWN CHECK
# Prevents the same alert from firing repeatedly
# ============================================
def is_on_cooldown(ticker: str, alert_type: str) -> bool:
    """
    Checks if a specific alert type for a ticker
    is currently on cooldown.

    Returns True if on cooldown (do NOT send again).
    Returns False if cooldown has expired (OK to send).
    """

    # Get cooldown duration for this alert type
    cooldown_minutes = config.ALERT_COOLDOWN_MINUTES.get(alert_type, 1440)
    cutoff_time = datetime.utcnow() - timedelta(minutes=cooldown_minutes)

    db = get_db_session()
    try:
        # Look for a recent alert of the same type for this ticker
        recent_alert = db.query(Alert).filter(
            Alert.ticker == ticker,
            Alert.alert_type == alert_type,
            Alert.created_at >= cutoff_time
        ).first()

        return recent_alert is not None

    finally:
        db.close()


# ============================================
# SAVE ALERT TO DATABASE
# ============================================
def save_alert(
    ticker: str,
    alert_type: str,
    priority: str,
    title: str,
    message: str,
    watchlist_id: int = None
) -> Alert:
    """
    Saves a new alert to the database.
    Returns the created Alert object.
    """

    db = get_db_session()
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
        db.commit()
        db.refresh(alert)

        # Print to terminal so we can see it during testing
        priority_emoji = {"HIGH": "🚨", "MEDIUM": "⚡", "LOW": "📌"}.get(priority, "📌")
        print(f"   {priority_emoji} [{priority}] {ticker}: {title}")

        return alert

    except Exception as e:
        db.rollback()
        print(f"   ❌ Error saving alert for {ticker}: {e}")
        return None
    finally:
        db.close()


# ============================================
# CALCULATE AVERAGE VOLUME
# ============================================
def get_average_volume(ticker: str, days: int = 20) -> float:
    """
    Calculates average daily volume over the last N days.
    Used to detect volume spikes.
    """

    df = get_price_history(ticker, timeframe='daily', days=days + 10)

    if df.empty or 'volume' not in df.columns:
        return 0.0

    # Use all but the last bar (so today doesn't affect the average)
    historical = df['volume'].iloc[:-1].tail(days)

    if historical.empty:
        return 0.0

    return float(historical.mean())


# ============================================
# ALERT DETECTOR 1: PRICE MOVEMENT
# ============================================
def check_price_movement_alert(
    ticker: str,
    in_portfolio: bool,
    watchlist_id: int = None
) -> Alert:
    """
    Checks if price moved significantly today.
    Portfolio holdings use lower thresholds.
    """

    # Skip if on cooldown
    if is_on_cooldown(ticker, 'price_movement'):
        return None

    # Get today's price change
    change = get_price_change_today(ticker)
    if not change:
        return None

    pct = change['price_change_pct']
    abs_pct = abs(pct)

    # Portfolio holdings: alert at lower threshold
    if in_portfolio:
        low_threshold = config.PRICE_ALERT_THRESHOLD_LOW * 0.6     # 3%
        medium_threshold = config.PRICE_ALERT_THRESHOLD_LOW        # 5%
        high_threshold = config.PRICE_ALERT_THRESHOLD_MEDIUM       # 8%
    else:
        low_threshold = config.PRICE_ALERT_THRESHOLD_LOW           # 5%
        medium_threshold = config.PRICE_ALERT_THRESHOLD_MEDIUM     # 8%
        high_threshold = config.PRICE_ALERT_THRESHOLD_HIGH         # 10%

    # Determine priority
    if abs_pct >= high_threshold:
        priority = "HIGH" if in_portfolio else "MEDIUM"
    elif abs_pct >= medium_threshold:
        priority = "MEDIUM" if in_portfolio else "MEDIUM"
    elif abs_pct >= low_threshold:
        priority = "MEDIUM" if in_portfolio else "LOW"
    else:
        return None  # Move not significant enough

    direction = "🟢 UP" if pct >= 0 else "🔴 DOWN"
    portfolio_tag = " [PORTFOLIO]" if in_portfolio else ""

    title = f"{ticker}{portfolio_tag}: {direction} {pct:+.1f}%"

    message = (
        f"Price Movement Alert\n"
        f"Ticker:     {ticker}{portfolio_tag}\n"
        f"Change:     {pct:+.2f}%\n"
        f"Close:      ${change['close']:.2f}\n"
        f"Prev Close: ${change['prev_close']:.2f}\n"
        f"Volume:     {change['volume_ratio']}x average\n"
        f"Date:       {change['date'].strftime('%Y-%m-%d')}\n"
        f"\n"
        f"Note: Catalyst analysis will be added in Phase 7."
    )

    return save_alert(
        ticker=ticker,
        alert_type='price_movement',
        priority=priority,
        title=title,
        message=message,
        watchlist_id=watchlist_id
    )


# ============================================
# ALERT DETECTOR 2: VOLUME SPIKE
# ============================================
def check_volume_spike_alert(
    ticker: str,
    in_portfolio: bool,
    watchlist_id: int = None
) -> Alert:
    """
    Checks if today's volume is unusually high
    compared to the recent average.
    """

    if is_on_cooldown(ticker, 'volume_spike'):
        return None

    change = get_price_change_today(ticker)
    if not change or not change['volume_ratio']:
        return None

    volume_ratio = change['volume_ratio']
    avg_volume = get_average_volume(ticker)

    # Only alert if volume is significantly above average
    if volume_ratio < config.VOLUME_SPIKE_THRESHOLD:
        return None

    # Determine priority based on volume ratio
    if volume_ratio >= 4.0:
        priority = "HIGH" if in_portfolio else "MEDIUM"
        intensity = "EXTREME"
    elif volume_ratio >= 3.0:
        priority = "MEDIUM"
        intensity = "HIGH"
    else:
        priority = "LOW"
        intensity = "ELEVATED"

    portfolio_tag = " [PORTFOLIO]" if in_portfolio else ""
    price_direction = f"{change['price_change_pct']:+.1f}%" if change else "N/A"

    title = (
        f"{ticker}{portfolio_tag}: "
        f"{intensity} Volume Spike {volume_ratio:.1f}x average"
    )

    message = (
        f"Volume Spike Alert\n"
        f"Ticker:        {ticker}{portfolio_tag}\n"
        f"Volume:        {volume_ratio:.1f}x average\n"
        f"Intensity:     {intensity}\n"
        f"Price change:  {price_direction}\n"
        f"Avg volume:    {avg_volume:,.0f}\n"
        f"Today volume:  {change['volume']:,.0f}\n"
        f"\n"
        f"High volume can signal institutional activity.\n"
        f"Catalyst analysis will be added in Phase 7."
    )

    return save_alert(
        ticker=ticker,
        alert_type='volume_spike',
        priority=priority,
        title=title,
        message=message,
        watchlist_id=watchlist_id
    )


# ============================================
# ALERT DETECTOR 3: SMA CROSSOVER
# ============================================
def check_sma_crossover_alert(
    ticker: str,
    in_portfolio: bool,
    watchlist_id: int = None
) -> list:
    """
    Checks for SMA10/20 crossovers on daily and weekly timeframes.
    Returns a list of Alert objects (can be 0, 1, or 2 alerts).
    """

    alerts_created = []

    # ---- DAILY CROSSOVER ----
    if not is_on_cooldown(ticker, 'sma_crossover'):
        daily_df = calculate_sma_for_ticker(
            ticker, timeframe='daily', lookback_days=60
        )

        if not daily_df.empty:
            daily_cross = detect_crossover(daily_df)

            if daily_cross:
                # Get weekly alignment for context
                weekly_status = get_sma_status(ticker)
                weekly_alignment = None
                if weekly_status and weekly_status['weekly']:
                    weekly_alignment = weekly_status['weekly']['alignment']

                cross_type = daily_cross['type']
                emoji = "🟢" if cross_type == 'bullish' else "🔴"

                # Priority is higher if daily and weekly agree
                if cross_type == 'bullish' and weekly_alignment == 'bullish':
                    priority = "HIGH" if in_portfolio else "MEDIUM"
                    alignment_note = (
                        "✅ STRONG: Daily AND weekly both bullish."
                    )
                elif cross_type == 'bullish' and weekly_alignment == 'bearish':
                    priority = "MEDIUM" if in_portfolio else "LOW"
                    alignment_note = (
                        "⚠️  WEAK: Daily bullish but weekly still bearish. "
                        "Counter-trend move possible."
                    )
                elif cross_type == 'bearish' and weekly_alignment == 'bearish':
                    priority = "HIGH" if in_portfolio else "MEDIUM"
                    alignment_note = (
                        "🔴 WARNING: Daily AND weekly both bearish."
                    )
                else:
                    priority = "MEDIUM" if in_portfolio else "LOW"
                    alignment_note = (
                        "📊 Daily bearish cross but weekly still bullish. "
                        "May be a pullback in larger uptrend."
                    )

                portfolio_tag = " [PORTFOLIO]" if in_portfolio else ""
                title = (
                    f"{emoji} {ticker}{portfolio_tag}: "
                    f"Daily SMA10/20 {cross_type.upper()} Cross"
                )

                message = (
                    f"SMA Crossover — Daily Timeframe\n"
                    f"Ticker:     {ticker}{portfolio_tag}\n"
                    f"Cross type: {cross_type.upper()}\n"
                    f"SMA10:      {daily_cross['sma10']:.2f}\n"
                    f"SMA20:      {daily_cross['sma20']:.2f}\n"
                    f"Close:      ${daily_cross['close']:.2f}\n"
                    f"Weekly:     {(weekly_alignment or 'unknown').upper()}\n"
                    f"\n"
                    f"{alignment_note}\n"
                    f"\n"
                    f"Technical event detected. "
                    f"This is NOT automatically a buy/sell signal.\n"
                    f"Review price structure and catalyst before acting."
                )

                alert = save_alert(
                    ticker=ticker,
                    alert_type='sma_crossover',
                    priority=priority,
                    title=title,
                    message=message,
                    watchlist_id=watchlist_id
                )
                if alert:
                    alerts_created.append(alert)

    # ---- WEEKLY CROSSOVER ----
    weekly_df = calculate_sma_for_ticker(
        ticker, timeframe='weekly', lookback_days=365
    )

    if not weekly_df.empty:
        weekly_cross = detect_crossover(weekly_df)

        if weekly_cross:
            cross_type = weekly_cross['type']
            emoji = "🟢" if cross_type == 'bullish' else "🔴"

            # Weekly crossovers are always higher priority
            priority = "HIGH" if in_portfolio else "MEDIUM"

            portfolio_tag = " [PORTFOLIO]" if in_portfolio else ""
            title = (
                f"{emoji} {ticker}{portfolio_tag}: "
                f"⭐ WEEKLY SMA10/20 {cross_type.upper()} Cross"
            )

            message = (
                f"SMA Crossover — WEEKLY Timeframe\n"
                f"Ticker:     {ticker}{portfolio_tag}\n"
                f"Cross type: {cross_type.upper()}\n"
                f"SMA10:      {weekly_cross['sma10']:.2f}\n"
                f"SMA20:      {weekly_cross['sma20']:.2f}\n"
                f"Close:      ${weekly_cross['close']:.2f}\n"
                f"\n"
                f"⭐ Weekly crossovers are more significant than daily.\n"
                f"This represents a major trend change signal.\n"
                f"\n"
                f"Technical event detected. "
                f"Review full context before acting."
            )

            alert = save_alert(
                ticker=ticker,
                alert_type='sma_crossover',
                priority=priority,
                title=title,
                message=message,
                watchlist_id=watchlist_id
            )
            if alert:
                alerts_created.append(alert)

    return alerts_created


# ============================================
# ALERT DETECTOR 4: EXTENSION (Anti-FOMO)
# ============================================
def check_extension_alert(
    ticker: str,
    in_portfolio: bool,
    watchlist_id: int = None
) -> Alert:
    """
    Detects when price is dangerously extended above SMA20.
    This is the Anti-FOMO detector.
    """

    if is_on_cooldown(ticker, 'extension_warning'):
        return None

    status = get_sma_status(ticker)

    if not status or not status['daily']:
        return None

    price_vs_sma20 = status['daily']['price_vs_sma20']

    if price_vs_sma20 is None:
        return None

    # Check extension thresholds
    if price_vs_sma20 >= config.EXTENSION_DANGER_THRESHOLD:
        priority = "HIGH" if in_portfolio else "MEDIUM"
        level = "DANGER"
        advice = (
            "Price is extremely extended. "
            "High probability of sharp mean reversion. "
            "DO NOT CHASE. Wait for pullback to SMA20."
        )
    elif price_vs_sma20 >= config.EXTENSION_WARNING_THRESHOLD:
        priority = "MEDIUM" if in_portfolio else "LOW"
        level = "WARNING"
        advice = (
            "Price is extended above SMA20. "
            "Risk/reward is poor at current levels. "
            "Not an ideal entry point."
        )
    else:
        return None  # Not extended

    portfolio_tag = " [PORTFOLIO]" if in_portfolio else ""
    title = (
        f"⚠️ {ticker}{portfolio_tag}: "
        f"Extension {level} — "
        f"{price_vs_sma20:+.1f}% above SMA20"
    )

    message = (
        f"Extension Alert — {level}\n"
        f"Ticker:         {ticker}{portfolio_tag}\n"
        f"Price vs SMA20: {price_vs_sma20:+.1f}%\n"
        f"SMA10:          {status['daily']['sma10']:.2f}\n"
        f"SMA20:          {status['daily']['sma20']:.2f}\n"
        f"\n"
        f"⚠️  {advice}\n"
        f"\n"
        f"This alert exists to prevent chasing extended moves."
    )

    return save_alert(
        ticker=ticker,
        alert_type='extension_warning',
        priority=priority,
        title=title,
        message=message,
        watchlist_id=watchlist_id
    )

# ============================================
# ALERT DETECTOR 5: RSI
# ============================================
def check_rsi_alert(
    ticker: str,
    in_portfolio: bool,
    watchlist_id: int = None,
    prefs: dict = None
) -> Alert:
    """
    Checks if RSI has crossed into oversold (<30)
    or overbought (>70) territory.

    Oversold = potential recovery opportunity
    Overbought = warning, may pull back
    """

    if prefs is None:
        prefs = get_alert_preferences()

    if not prefs.get('rsi_oversold_enabled') and \
       not prefs.get('rsi_overbought_enabled'):
        return None

    if is_on_cooldown(ticker, 'rsi_alert'):
        return None

    try:
        from app.analysis.sma_engine import get_current_rsi
        rsi = get_current_rsi(ticker)
    except Exception:
        return None

    if rsi is None:
        return None

    oversold_threshold  = prefs.get('rsi_oversold_threshold', 30)
    overbought_threshold = prefs.get('rsi_overbought_threshold', 70)

    portfolio_tag = " [PORTFOLIO]" if in_portfolio else ""

    if rsi <= oversold_threshold and prefs.get('rsi_oversold_enabled'):
        priority = 'MEDIUM' if in_portfolio else 'LOW'
        title    = (
            f"📉 {ticker}{portfolio_tag}: "
            f"RSI Oversold ({rsi:.0f}) — "
            f"Potential recovery setup"
        )
        message = (
            f"RSI Alert — Oversold\n"
            f"Ticker:    {ticker}{portfolio_tag}\n"
            f"RSI:       {rsi:.1f} (below {oversold_threshold})\n"
            f"\n"
            f"RSI below {oversold_threshold} indicates oversold conditions.\n"
            f"Combined with SMA alignment, this may signal\n"
            f"a recovery opportunity.\n"
            f"\n"
            f"Check daily and weekly trend before acting."
        )
        return save_alert(
            ticker=ticker,
            alert_type='rsi_alert',
            priority=priority,
            title=title,
            message=message,
            watchlist_id=watchlist_id
        )

    elif rsi >= overbought_threshold and prefs.get('rsi_overbought_enabled'):
        priority = 'LOW'
        title    = (
            f"📈 {ticker}{portfolio_tag}: "
            f"RSI Overbought ({rsi:.0f}) — "
            f"Watch for pullback"
        )
        message = (
            f"RSI Alert — Overbought\n"
            f"Ticker:    {ticker}{portfolio_tag}\n"
            f"RSI:       {rsi:.1f} (above {overbought_threshold})\n"
            f"\n"
            f"RSI above {overbought_threshold} indicates overbought.\n"
            f"Not a reversal signal on its own, but worth noting\n"
            f"if combined with extension warning."
        )
        return save_alert(
            ticker=ticker,
            alert_type='rsi_alert',
            priority=priority,
            title=title,
            message=message,
            watchlist_id=watchlist_id
        )

    return None

# ============================================
# MAIN ALERT SCAN — Runs all detectors
# ============================================
def run_alert_scan() -> dict:
    """
    Runs all alert detectors for every ticker in the watchlist.
    For significant movers, triggers catalyst analysis via Gemini.
    """
    # Load alert preferences once for the whole scan
    prefs = get_alert_preferences()

    watchlist = get_active_watchlist()

    if not watchlist:
        print("⚠️  Watchlist is empty")
        return {}

    total = len(watchlist)
    print(f"\n🔍 Running Alert Scan for {total} tickers...")
    print("-" * 60)

    results = {
        'total_alerts':    0,
        'high_priority':   [],
        'medium_priority': [],
        'low_priority':    [],
        'by_type': {
            'price_movement':    0,
            'volume_spike':      0,
            'sma_crossover':     0,
            'extension_warning': 0
        }
    }

    # Track significant movers for catalyst analysis
    significant_movers = []

    # ---- MAIN TICKER LOOP ----
    for item in watchlist:
        ticker       = item['ticker']
        in_portfolio = item['in_portfolio']
        watchlist_id = item['id']

        alerts_this_ticker = []

        alerts_this_ticker = []

        # 1. Price movement
        if prefs.get('price_movement_enabled', True):
            alert = check_price_movement_alert(
                ticker, in_portfolio, watchlist_id
            )
            if alert:
                alerts_this_ticker.append(alert)
                results['by_type']['price_movement'] += 1

                change = get_price_change_today(ticker)
                if change and abs(change['price_change_pct']) >= 5.0:
                    significant_movers.append({
                        'ticker': ticker,
                        'change': change['price_change_pct'],
                        'portfolio': in_portfolio
                    })

        # 2. Volume spike
        if prefs.get('volume_spike_enabled', True):
            alert = check_volume_spike_alert(
                ticker, in_portfolio, watchlist_id
            )
            if alert:
                alerts_this_ticker.append(alert)
                results['by_type']['volume_spike'] += 1

        # 3. SMA crossovers
        if prefs.get('sma_crossover_enabled', True):
            cross_alerts = check_sma_crossover_alert(
                ticker, in_portfolio, watchlist_id
            )
            alerts_this_ticker.extend(cross_alerts)
            results['by_type']['sma_crossover'] += len(cross_alerts)

        # 4. Extension warning
        if prefs.get('extension_warning_enabled', True):
            alert = check_extension_alert(
                ticker, in_portfolio, watchlist_id
            )
            if alert:
                alerts_this_ticker.append(alert)
                results['by_type']['extension_warning'] += 1

        # 5. RSI alert
        alert = check_rsi_alert(
            ticker, in_portfolio, watchlist_id, prefs=prefs
        )
        if alert:
            alerts_this_ticker.append(alert)
            results['by_type']['rsi_alert'] = (
                    results['by_type'].get('rsi_alert', 0) + 1
            )

        # Sort into priority buckets
        for a in alerts_this_ticker:
            results['total_alerts'] += 1
            if a.priority == 'HIGH':
                results['high_priority'].append(a)
            elif a.priority == 'MEDIUM':
                results['medium_priority'].append(a)
            else:
                results['low_priority'].append(a)

    # ---- AFTER THE LOOP ----
    # Catalyst analysis for significant movers
    if significant_movers:
        _run_catalyst_analysis(significant_movers, results)

    # Earnings alerts
    # Earnings alerts
    earnings_alerts = _check_earnings_alerts()
    for a in earnings_alerts:
        results['total_alerts'] += 1
        if a.priority == 'HIGH':
            results['high_priority'].append(a)
        elif a.priority == 'MEDIUM':
            results['medium_priority'].append(a)
        else:
            results['low_priority'].append(a)

    # Insider buying alerts
    insider_alerts = _check_insider_alerts(watchlist)
    for a in insider_alerts:
        results['total_alerts'] += 1
        if a.priority == 'HIGH':
            results['high_priority'].append(a)
        elif a.priority == 'MEDIUM':
            results['medium_priority'].append(a)
        else:
            results['low_priority'].append(a)

    return results


def _check_earnings_alerts() -> list:
    """
    Checks for upcoming earnings and generates alerts.
    Called once after the main ticker loop completes.
    """
    try:
        from app.data.earnings_tracker import check_earnings_alerts
        return check_earnings_alerts()
    except Exception as e:
        print(f"   ⚠️  Earnings check error: {e}")
        return []

def _check_insider_alerts(watchlist: list) -> list:
    """
    Checks for significant insider buying activity.
    Called once after the main ticker loop completes.
    """
    try:
        from app.data.insider_tracker import check_insider_alerts
        return check_insider_alerts(watchlist)
    except Exception as e:
        print(f"   ⚠️  Insider alert error: {e}")
        return []

def _run_catalyst_analysis(movers: list, results: dict):
    """
    Runs catalyst analysis for significant movers
    and updates their alert messages with the findings.
    """

    # Only analyze if APIs are configured
    if not config.NEWS_API_KEY or config.NEWS_API_KEY == 'your_newsapi_key_here':
        print("\n   ⚠️  NEWS_API_KEY not set — skipping catalyst analysis")
        return

    if not config.GEMINI_API_KEY or config.GEMINI_API_KEY == 'your_gemini_key_here':
        print("\n   ⚠️  GEMINI_API_KEY not set — skipping catalyst analysis")
        return

    print(f"\n🔎 Running catalyst analysis for {len(movers)} movers...")

    try:
        from app.news.catalyst_engine import (
            analyze_catalyst,
            format_catalyst_for_notification
        )
        from app.data.database import get_db_session, Alert

        for mover in movers:
            ticker = mover['ticker']
            change = mover['change']

            print(f"   Analyzing {ticker} ({change:+.1f}%)...", end=" ")

            # Run analysis
            analysis = analyze_catalyst(
                ticker=ticker,
                price_change_pct=change,
                hours_back=24
            )

            # Format catalyst text
            catalyst_text = format_catalyst_for_notification(analysis)

            if not catalyst_text:
                print("no catalyst found")
                continue

            print(
                f"{analysis['classification']} "
                f"({analysis['confidence']}% confidence)"
            )

            # Update the price movement alert message
            # with catalyst information
            db = get_db_session()
            try:
                from datetime import timedelta
                cutoff = datetime.utcnow() - timedelta(hours=1)

                price_alert = db.query(Alert).filter(
                    Alert.ticker == ticker,
                    Alert.alert_type == 'price_movement',
                    Alert.created_at >= cutoff
                ).order_by(Alert.created_at.desc()).first()

                if price_alert:
                    price_alert.message = (
                        price_alert.message + catalyst_text
                    )
                    db.commit()

            except Exception:
                db.rollback()
            finally:
                db.close()

    except Exception as e:
        print(f"\n   ⚠️  Catalyst analysis error: {e}")


# ============================================
# GET RECENT ALERTS FROM DATABASE
# ============================================
def get_recent_alerts(hours: int = 24, limit: int = 50) -> list:
    """
    Gets the most recent alerts from the database.
    Used by the dashboard to display the alert feed.
    """

    db = get_db_session()
    try:
        cutoff = datetime.utcnow() - timedelta(hours=hours)

        alerts = db.query(Alert).filter(
            Alert.created_at >= cutoff
        ).order_by(Alert.created_at.desc()).limit(limit).all()

        return [
            {
                'id': a.id,
                'ticker': a.ticker,
                'alert_type': a.alert_type,
                'priority': a.priority,
                'title': a.title,
                'message': a.message,
                'is_sent': a.is_sent,
                'is_read': a.is_read,
                'created_at': a.created_at
            }
            for a in alerts
        ]
    finally:
        db.close()


# ============================================
# CALCULATE ATTENTION SCORE
# ============================================
def calculate_attention_scores() -> list:
    """
    Calculates a daily attention score for every ticker.
    Higher score = needs your attention more urgently today.

    Score components:
    - Recent alerts generated (40 points max)
    - Price movement magnitude (30 points max)
    - Volume spike (15 points max)
    - SMA crossover today (15 points max)
    - Portfolio holding bonus (always +20)

    Returns a sorted list of tickers with scores.
    """

    watchlist = get_active_watchlist()
    scores = []

    for item in watchlist:
        ticker = item['ticker']
        in_portfolio = item['in_portfolio']
        score = 0
        reasons = []

        # Portfolio bonus
        if in_portfolio:
            score += 20
            reasons.append("Portfolio holding (+20)")

        # Price movement score
        change = get_price_change_today(ticker)
        if change:
            abs_pct = abs(change['price_change_pct'])
            if abs_pct >= 10:
                score += 30
                reasons.append(f"Major move {change['price_change_pct']:+.1f}% (+30)")
            elif abs_pct >= 7:
                score += 20
                reasons.append(f"Large move {change['price_change_pct']:+.1f}% (+20)")
            elif abs_pct >= 4:
                score += 10
                reasons.append(f"Notable move {change['price_change_pct']:+.1f}% (+10)")

            # Volume spike score
            if change['volume_ratio'] and change['volume_ratio'] >= 3.0:
                score += 15
                reasons.append(f"Volume spike {change['volume_ratio']:.1f}x (+15)")
            elif change['volume_ratio'] and change['volume_ratio'] >= 2.0:
                score += 8
                reasons.append(f"Volume elevated {change['volume_ratio']:.1f}x (+8)")

        # Recent alerts score
        db = get_db_session()
        try:
            cutoff = datetime.utcnow() - timedelta(hours=24)
            recent_alert_count = db.query(Alert).filter(
                Alert.ticker == ticker,
                Alert.created_at >= cutoff
            ).count()

            if recent_alert_count > 0:
                alert_score = min(recent_alert_count * 10, 40)
                score += alert_score
                reasons.append(
                    f"{recent_alert_count} alerts today (+{alert_score})"
                )

            # SMA crossover bonus
            crossover_alert = db.query(Alert).filter(
                Alert.ticker == ticker,
                Alert.alert_type == 'sma_crossover',
                Alert.created_at >= cutoff
            ).first()

            if crossover_alert:
                score += 15
                reasons.append("SMA crossover today (+15)")

        finally:
            db.close()

        scores.append({
            'ticker': ticker,
            'category': item['category'],
            'in_portfolio': in_portfolio,
            'attention_score': score,
            'reasons': reasons
        })

    # Sort by score descending
    scores.sort(key=lambda x: x['attention_score'], reverse=True)

    return scores