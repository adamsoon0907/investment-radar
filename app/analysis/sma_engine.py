# app/analysis/sma_engine.py
# Calculates SMA10/20 for all tickers on daily and weekly timeframes
# Detects crossovers and classifies trend structure
# This is the core technical analysis engine

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import sys
import os

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from app.data.database import get_db_session, SMAData, PriceData
from app.data.market_data import get_price_history
from app.data.watchlist_loader import get_active_watchlist
import config


# ============================================
# CALCULATE SMA FOR A PRICE SERIES
# ============================================
def calculate_sma(prices: pd.Series, period: int) -> pd.Series:
    """
    Calculates Simple Moving Average for a given period.
    Returns a Series of SMA values.
    NaN where there is not enough data yet.
    """
    return prices.rolling(window=period).mean()


def calculate_slope(series: pd.Series, lookback: int = 3) -> float:
    """
    Calculates the slope (direction) of a series over
    the last N bars.

    Positive = pointing up
    Negative = pointing down
    Near zero = flat

    Returns slope as a percentage change per bar.
    """
    # Get the last N non-null values
    recent = series.dropna().tail(lookback)

    if len(recent) < 2:
        return 0.0

    # Calculate average change per bar
    first_val = recent.iloc[0]
    last_val = recent.iloc[-1]

    if first_val == 0:
        return 0.0

    total_change_pct = ((last_val - first_val) / first_val) * 100
    slope_per_bar = total_change_pct / (len(recent) - 1)

    return round(slope_per_bar, 4)

# ============================================
# CALCULATE RSI
# ============================================
def calculate_rsi(prices: pd.Series, period: int = 14) -> pd.Series:
    """
    Calculates Relative Strength Index (RSI).

    RSI < 30 = oversold (potential bounce/recovery)
    RSI > 70 = overbought (potential pullback warning)

    Returns a Series of RSI values.
    """
    delta  = prices.diff()
    gain   = delta.clip(lower=0)
    loss   = -delta.clip(upper=0)

    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()

    # Use exponential moving average for subsequent values
    for i in range(period, len(avg_gain)):
        avg_gain.iloc[i] = (
            avg_gain.iloc[i-1] * (period - 1) + gain.iloc[i]
        ) / period
        avg_loss.iloc[i] = (
            avg_loss.iloc[i-1] * (period - 1) + loss.iloc[i]
        ) / period

    rs  = avg_gain / avg_loss.replace(0, float('inf'))
    rsi = 100 - (100 / (1 + rs))

    return rsi.round(2)


def get_current_rsi(ticker: str, period: int = 14) -> float:
    """
    Gets the current RSI value for a ticker.
    Returns None if insufficient data.
    """
    df = get_price_history(ticker, timeframe='daily', days=60)

    if df.empty or len(df) < period + 5:
        return None

    rsi_series = calculate_rsi(df['close'], period=period)
    valid      = rsi_series.dropna()

    if valid.empty:
        return None

    return float(valid.iloc[-1])

# ============================================
# CALCULATE ALL SMA DATA FOR ONE TICKER
# ============================================
def calculate_sma_for_ticker(
    ticker: str,
    timeframe: str = 'daily',
    lookback_days: int = 150
) -> pd.DataFrame:
    """
    Calculates SMA10, SMA20, slopes, distances,
    and alignment for a single ticker.

    Returns a DataFrame with all calculated values.
    Returns empty DataFrame if insufficient data.
    """

    # Get price history from database
    df = get_price_history(ticker, timeframe=timeframe, days=lookback_days)

    if df.empty or len(df) < config.SMA_LONG:
        return pd.DataFrame()

    # Calculate SMAs
    df['sma10'] = calculate_sma(df['close'], config.SMA_SHORT)
    df['sma20'] = calculate_sma(df['close'], config.SMA_LONG)

    # Calculate price distance from SMAs (percentage)
    df['price_vs_sma10'] = (
        (df['close'] - df['sma10']) / df['sma10'] * 100
    ).round(2)

    df['price_vs_sma20'] = (
        (df['close'] - df['sma20']) / df['sma20'] * 100
    ).round(2)

    # SMA alignment: True = SMA10 above SMA20 (bullish)
    df['sma10_above_sma20'] = df['sma10'] > df['sma20']

    # Drop rows where SMAs could not be calculated (not enough history)
    df = df.dropna(subset=['sma10', 'sma20'])

    return df


# ============================================
# DETECT SMA CROSSOVERS
# ============================================
def detect_crossover(df: pd.DataFrame) -> dict:
    """
    Detects if a SMA10/20 crossover happened on the most recent bar.

    A crossover only counts if:
    - Previous bar: SMA10 was on one side of SMA20
    - Current bar:  SMA10 is now on the other side

    Returns a dictionary describing the crossover event (or None).
    """

    if df.empty or len(df) < 2:
        return None

    # Get last two rows
    current = df.iloc[-1]
    previous = df.iloc[-2]

    current_above = current['sma10'] > current['sma20']
    previous_above = previous['sma10'] > previous['sma20']

    # No crossover if alignment hasn't changed
    if current_above == previous_above:
        return None

    # Crossover detected
    if current_above and not previous_above:
        crossover_type = 'bullish'
        description = 'SMA10 crossed ABOVE SMA20'
    else:
        crossover_type = 'bearish'
        description = 'SMA10 crossed BELOW SMA20'

    return {
        'type': crossover_type,
        'description': description,
        'date': df.index[-1],
        'sma10': round(current['sma10'], 4),
        'sma20': round(current['sma20'], 4),
        'close': round(current['close'], 4)
    }


# ============================================
# CLASSIFY TREND STRUCTURE
# ============================================
def classify_trend(df: pd.DataFrame) -> dict:
    """
    Classifies the current price structure based on:
    - SMA alignment (SMA10 vs SMA20)
    - SMA slopes
    - Price distance from SMAs
    - Recent price action (higher highs / lower lows)

    Returns a structured classification with confidence.

    Possible structures:
    strong_uptrend, uptrend, weakening_uptrend,
    consolidation, downtrend, weakening_downtrend,
    extended_up, extended_down, early_reversal_up,
    early_reversal_down
    """

    if df.empty or len(df) < 5:
        return {
            'structure': 'insufficient_data',
            'confidence': 0,
            'description': 'Not enough data',
            'signals': []
        }

    current = df.iloc[-1]

    # Get slopes for SMA10 and SMA20
    sma10_slope = calculate_slope(df['sma10'], lookback=3)
    sma20_slope = calculate_slope(df['sma20'], lookback=3)

    price_vs_sma10 = current['price_vs_sma10']
    price_vs_sma20 = current['price_vs_sma20']
    sma10_above_sma20 = current['sma10_above_sma20']

    # Check recent price action (last 10 bars)
    recent_prices = df['close'].tail(10)
    recent_highs = df['high'].tail(10) if 'high' in df.columns else recent_prices
    recent_lows = df['low'].tail(10) if 'low' in df.columns else recent_prices

    # Simple higher high / lower low detection
    mid_point = len(recent_prices) // 2
    first_half_high = recent_highs.iloc[:mid_point].max()
    second_half_high = recent_highs.iloc[mid_point:].max()
    first_half_low = recent_lows.iloc[:mid_point].min()
    second_half_low = recent_lows.iloc[mid_point:].min()

    higher_highs = second_half_high > first_half_high
    higher_lows = second_half_low > first_half_low
    lower_highs = second_half_high < first_half_high
    lower_lows = second_half_low < first_half_low

    # Build signal list
    signals = []
    bullish_signals = 0
    bearish_signals = 0
    total_signals = 0

    # Signal 1: SMA alignment
    total_signals += 1
    if sma10_above_sma20:
        signals.append("SMA10 above SMA20 (bullish alignment)")
        bullish_signals += 1
    else:
        signals.append("SMA10 below SMA20 (bearish alignment)")
        bearish_signals += 1

    # Signal 2: SMA10 slope
    total_signals += 1
    if sma10_slope > 0.1:
        signals.append(f"SMA10 sloping up ({sma10_slope:+.2f}%/bar)")
        bullish_signals += 1
    elif sma10_slope < -0.1:
        signals.append(f"SMA10 sloping down ({sma10_slope:+.2f}%/bar)")
        bearish_signals += 1
    else:
        signals.append(f"SMA10 flat ({sma10_slope:+.2f}%/bar)")

    # Signal 3: SMA20 slope
    total_signals += 1
    if sma20_slope > 0.05:
        signals.append(f"SMA20 sloping up ({sma20_slope:+.2f}%/bar)")
        bullish_signals += 1
    elif sma20_slope < -0.05:
        signals.append(f"SMA20 sloping down ({sma20_slope:+.2f}%/bar)")
        bearish_signals += 1
    else:
        signals.append(f"SMA20 flat ({sma20_slope:+.2f}%/bar)")

    # Signal 4: Higher highs
    total_signals += 1
    if higher_highs:
        signals.append("Making higher highs")
        bullish_signals += 1
    else:
        signals.append("Not making higher highs")
        bearish_signals += 1

    # Signal 5: Higher lows
    total_signals += 1
    if higher_lows:
        signals.append("Making higher lows")
        bullish_signals += 1
    else:
        signals.append("Not making higher lows")
        bearish_signals += 1

    # Signal 6: Price above SMA20
    total_signals += 1
    if price_vs_sma20 > 0:
        signals.append(f"Price {price_vs_sma20:+.1f}% above SMA20")
        bullish_signals += 1
    else:
        signals.append(f"Price {price_vs_sma20:+.1f}% below SMA20")
        bearish_signals += 1

    # ----------------------------------------
    # CLASSIFY STRUCTURE based on signals
    # ----------------------------------------

    # Check extension first (overrides trend labels)
    is_extended_up = price_vs_sma20 > config.EXTENSION_WARNING_THRESHOLD
    is_extended_danger = price_vs_sma20 > config.EXTENSION_DANGER_THRESHOLD
    is_extended_down = price_vs_sma20 < -config.EXTENSION_WARNING_THRESHOLD

    if is_extended_danger:
        structure = 'extremely_extended'
        description = (
            f'Price is {price_vs_sma20:.1f}% above SMA20. '
            f'Extremely extended. High risk of sharp pullback.'
        )
        confidence = 85

    elif is_extended_up:
        structure = 'extended'
        description = (
            f'Price is {price_vs_sma20:.1f}% above SMA20. '
            f'Extended move. Not a safe entry point.'
        )
        confidence = 75

    elif bullish_signals >= 5:
        structure = 'strong_uptrend'
        description = (
            f'Strong uptrend. SMA10 above SMA20, '
            f'both sloping up, higher highs and lows.'
        )
        confidence = round((bullish_signals / total_signals) * 100)

    elif bullish_signals == 4:
        structure = 'uptrend'
        description = (
            f'Uptrend in place. '
            f'Most technical signals are bullish.'
        )
        confidence = round((bullish_signals / total_signals) * 100)

    elif bullish_signals == 3 and sma10_above_sma20:
        structure = 'weakening_uptrend'
        description = (
            f'Uptrend weakening. '
            f'Bullish structure but momentum fading.'
        )
        confidence = 55

    elif bearish_signals >= 5:
        structure = 'strong_downtrend'
        description = (
            f'Strong downtrend. '
            f'SMA10 below SMA20, both sloping down.'
        )
        confidence = round((bearish_signals / total_signals) * 100)

    elif bearish_signals == 4:
        structure = 'downtrend'
        description = (
            f'Downtrend in place. '
            f'Most technical signals are bearish.'
        )
        confidence = round((bearish_signals / total_signals) * 100)

    elif bearish_signals == 3 and not sma10_above_sma20:
        structure = 'weakening_downtrend'
        description = (
            f'Downtrend weakening. '
            f'Bearish structure but selling pressure easing.'
        )
        confidence = 55

    elif sma10_above_sma20 and higher_lows and not higher_highs:
        structure = 'consolidation'
        description = (
            f'Consolidating. Price holding above SMAs '
            f'but not yet breaking to new highs.'
        )
        confidence = 60

    elif not sma10_above_sma20 and higher_lows:
        structure = 'early_reversal'
        description = (
            f'Possible early reversal. '
            f'Making higher lows but SMAs still bearish.'
        )
        confidence = 50

    elif is_extended_down:
        structure = 'oversold_extended'
        description = (
            f'Price is {abs(price_vs_sma20):.1f}% below SMA20. '
            f'Oversold / extended to the downside.'
        )
        confidence = 65

    else:
        structure = 'mixed'
        description = (
            f'Mixed signals. '
            f'{bullish_signals} bullish vs {bearish_signals} bearish.'
        )
        confidence = 40

    return {
        'structure': structure,
        'confidence': confidence,
        'description': description,
        'signals': signals,
        'bullish_signal_count': bullish_signals,
        'bearish_signal_count': bearish_signals,
        'sma10_slope': sma10_slope,
        'sma20_slope': sma20_slope,
        'price_vs_sma20': price_vs_sma20,
        'price_vs_sma10': price_vs_sma10
    }


# ============================================
# SAVE SMA DATA TO DATABASE
# ============================================
def save_sma_data(
    ticker: str,
    df: pd.DataFrame,
    timeframe: str
) -> int:
    """
    Saves the most recent SMA calculation to the database.
    Only saves the latest bar (we only need current state).

    Returns 1 if saved, 0 if skipped/error.
    """

    if df.empty:
        return 0

    db = get_db_session()

    try:
        # Get the latest row
        latest = df.iloc[-1]
        latest_date = df.index[-1]

        # Clean up date
        if hasattr(latest_date, 'tzinfo') and latest_date.tzinfo is not None:
            latest_date = latest_date.replace(tzinfo=None)
        latest_date = pd.Timestamp(latest_date).to_pydatetime().replace(tzinfo=None)

        # Check if this already exists
        existing = db.query(SMAData).filter(
            SMAData.ticker == ticker,
            SMAData.date == latest_date,
            SMAData.timeframe == timeframe
        ).first()

        # Calculate slopes
        sma10_slope = calculate_slope(df['sma10'], lookback=3)
        sma20_slope = calculate_slope(df['sma20'], lookback=3)

        if existing:
            # Update existing record
            existing.sma10 = float(latest['sma10'])
            existing.sma20 = float(latest['sma20'])
            existing.sma10_slope = sma10_slope
            existing.sma20_slope = sma20_slope
            existing.price_vs_sma10 = float(latest['price_vs_sma10'])
            existing.price_vs_sma20 = float(latest['price_vs_sma20'])
            existing.sma10_above_sma20 = bool(latest['sma10_above_sma20'])
            existing.calculated_at = datetime.utcnow()
        else:
            # Create new record
            sma_record = SMAData(
                ticker=ticker,
                date=latest_date,
                timeframe=timeframe,
                sma10=float(latest['sma10']),
                sma20=float(latest['sma20']),
                sma10_slope=sma10_slope,
                sma20_slope=sma20_slope,
                price_vs_sma10=float(latest['price_vs_sma10']),
                price_vs_sma20=float(latest['price_vs_sma20']),
                sma10_above_sma20=bool(latest['sma10_above_sma20'])
            )
            db.add(sma_record)

        db.commit()
        return 1

    except Exception as e:
        db.rollback()
        print(f"   ❌ Error saving SMA data for {ticker}: {e}")
        return 0
    finally:
        db.close()


# ============================================
# RUN SMA ENGINE FOR ALL TICKERS
# ============================================
def run_sma_engine_for_all() -> dict:
    """
    Calculates and stores SMA data for all active watchlist tickers.
    Runs on both daily and weekly timeframes.
    Detects crossovers and classifies trends.

    Returns a full results dictionary.
    """

    watchlist = get_active_watchlist()

    if not watchlist:
        print("⚠️  Watchlist is empty")
        return {}

    total = len(watchlist)
    print(f"\n📐 Running SMA Engine for {total} tickers...")
    print("-" * 60)

    results = {
        'processed': 0,
        'failed': 0,
        'daily_crossovers': [],
        'weekly_crossovers': [],
        'structures': {}
    }

    for item in watchlist:
        ticker = item['ticker']

        # ---- DAILY TIMEFRAME ----
        daily_df = calculate_sma_for_ticker(
            ticker, timeframe='daily', lookback_days=150
        )

        daily_crossover = None
        daily_trend = None

        if not daily_df.empty:
            save_sma_data(ticker, daily_df, 'daily')
            daily_crossover = detect_crossover(daily_df)
            daily_trend = classify_trend(daily_df)

            if daily_crossover:
                results['daily_crossovers'].append({
                    'ticker': ticker,
                    'crossover': daily_crossover
                })

        # ---- WEEKLY TIMEFRAME ----
        weekly_df = calculate_sma_for_ticker(
            ticker, timeframe='weekly', lookback_days=365
        )

        weekly_crossover = None
        weekly_trend = None

        if not weekly_df.empty:
            save_sma_data(ticker, weekly_df, 'weekly')
            weekly_crossover = detect_crossover(weekly_df)
            weekly_trend = classify_trend(weekly_df)

            if weekly_crossover:
                results['weekly_crossovers'].append({
                    'ticker': ticker,
                    'crossover': weekly_crossover
                })

        # Store combined structure result
        if daily_trend:
            results['structures'][ticker] = {
                'daily': daily_trend,
                'weekly': weekly_trend,
                'daily_crossover': daily_crossover,
                'weekly_crossover': weekly_crossover
            }
            results['processed'] += 1
        else:
            results['failed'] += 1

    print(f"\n✅ SMA Engine Complete:")
    print(f"   Processed:         {results['processed']} tickers")
    print(f"   Failed:            {results['failed']} tickers")
    print(f"   Daily crossovers:  {len(results['daily_crossovers'])}")
    print(f"   Weekly crossovers: {len(results['weekly_crossovers'])}")

    return results


# ============================================
# GET CURRENT SMA STATUS FOR ONE TICKER
# ============================================
def get_sma_status(ticker: str) -> dict:
    """
    Returns the current SMA status for a ticker.
    Reads from database for speed.

    Returns a clean summary dictionary.
    """

    db = get_db_session()
    try:
        # Get latest daily SMA
        daily_sma = db.query(SMAData).filter(
            SMAData.ticker == ticker,
            SMAData.timeframe == 'daily'
        ).order_by(SMAData.date.desc()).first()

        # Get latest weekly SMA
        weekly_sma = db.query(SMAData).filter(
            SMAData.ticker == ticker,
            SMAData.timeframe == 'weekly'
        ).order_by(SMAData.date.desc()).first()

        result = {
            'ticker': ticker,
            'daily': None,
            'weekly': None,
            'combined_signal': None
        }

        if daily_sma:
            result['daily'] = {
                'sma10': round(daily_sma.sma10, 4) if daily_sma.sma10 else None,
                'sma20': round(daily_sma.sma20, 4) if daily_sma.sma20 else None,
                'sma10_slope': daily_sma.sma10_slope,
                'sma20_slope': daily_sma.sma20_slope,
                'price_vs_sma10': daily_sma.price_vs_sma10,
                'price_vs_sma20': daily_sma.price_vs_sma20,
                'sma10_above_sma20': daily_sma.sma10_above_sma20,
                'alignment': 'bullish' if daily_sma.sma10_above_sma20 else 'bearish'
            }

        if weekly_sma:
            result['weekly'] = {
                'sma10': round(weekly_sma.sma10, 4) if weekly_sma.sma10 else None,
                'sma20': round(weekly_sma.sma20, 4) if weekly_sma.sma20 else None,
                'sma10_slope': weekly_sma.sma10_slope,
                'sma20_slope': weekly_sma.sma20_slope,
                'price_vs_sma10': weekly_sma.price_vs_sma10,
                'price_vs_sma20': weekly_sma.price_vs_sma20,
                'sma10_above_sma20': weekly_sma.sma10_above_sma20,
                'alignment': 'bullish' if weekly_sma.sma10_above_sma20 else 'bearish'
            }

        # Combined signal interpretation
        if result['daily'] and result['weekly']:
            d_bull = result['daily']['sma10_above_sma20']
            w_bull = result['weekly']['sma10_above_sma20']

            if d_bull and w_bull:
                result['combined_signal'] = {
                    'signal': 'BULLISH',
                    'strength': 'strong',
                    'description': 'Daily AND weekly both bullish alignment'
                }
            elif d_bull and not w_bull:
                result['combined_signal'] = {
                    'signal': 'CAUTION',
                    'strength': 'weak',
                    'description': (
                        'Daily bullish but weekly still bearish. '
                        'Counter-trend bounce possible.'
                    )
                }
            elif not d_bull and w_bull:
                result['combined_signal'] = {
                    'signal': 'PULLBACK',
                    'strength': 'moderate',
                    'description': (
                        'Daily bearish but weekly still bullish. '
                        'Possible healthy pullback in uptrend.'
                    )
                }
            else:
                result['combined_signal'] = {
                    'signal': 'BEARISH',
                    'strength': 'strong',
                    'description': 'Daily AND weekly both bearish alignment'
                }

        return result

    finally:
        db.close()