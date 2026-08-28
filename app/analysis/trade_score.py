# app/analysis/trade_score.py
# Calculates Trade Score (0-100) for any ticker
# Based on weighted technical signals
# Higher score = cleaner technical setup
# Does NOT predict price direction
# Use alongside your fundamental judgment

import sys
import os
from datetime import datetime

sys.path.insert(
    0,
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)
    )))
)

from app.analysis.sma_engine import (
    get_sma_status,
    calculate_sma_for_ticker,
    classify_trend
)
from app.data.market_data import get_price_change_today
from app.analysis.relative_strength import get_rs_for_ticker
import config


# ============================================
# SCORE LABELS
# ============================================
def get_score_label(score: int) -> dict:
    """
    Returns label, emoji, and color for a score.
    """
    if score >= 81:
        return {
            'label':  'Strong Setup',
            'emoji':  '🚀',
            'color':  'strong',
            'css':    '#00C896',
        }
    elif score >= 66:
        return {
            'label':  'Good Setup',
            'emoji':  '🟢',
            'color':  'good',
            'css':    '#00C896',
        }
    elif score >= 51:
        return {
            'label':  'Developing',
            'emoji':  '🟡',
            'color':  'developing',
            'css':    '#FFB800',
        }
    elif score >= 31:
        return {
            'label':  'Weak Setup',
            'emoji':  '⚠️',
            'color':  'weak',
            'css':    '#FF8C00',
        }
    else:
        return {
            'label':  'Poor Setup',
            'emoji':  '❌',
            'color':  'poor',
            'css':    '#FF4560',
        }


# ============================================
# CALCULATE TRADE SCORE FOR ONE TICKER
# ============================================
def calculate_trade_score(ticker: str) -> dict:
    """
    Calculates the Trade Score for a single ticker.

    Returns a complete breakdown dict with:
    - Overall score (0-100)
    - Category scores
    - Individual signal results
    - Label and interpretation
    - Penalty details
    """

    score       = 0
    signals     = []
    penalties   = []
    breakdown   = {}

    # ============================================
    # CATEGORY 1: SMA ALIGNMENT (40 pts max)
    # ============================================
    cat1_score = 0
    cat1_signals = []

    sma_status = get_sma_status(ticker)

    daily_bullish  = False
    weekly_bullish = False
    sma10_slope_up = False
    sma20_slope_up = False

    if sma_status and sma_status.get('daily'):
        d = sma_status['daily']

        # Daily alignment
        if d.get('alignment') == 'bullish':
            cat1_score    += 15
            daily_bullish  = True
            cat1_signals.append({
                'signal':  'Daily SMA10 above SMA20',
                'result':  True,
                'points':  15,
            })
        else:
            cat1_signals.append({
                'signal':  'Daily SMA10 above SMA20',
                'result':  False,
                'points':  0,
            })

        # SMA10 slope
        slope10 = d.get('sma10_slope') or 0
        if slope10 > 0.05:
            cat1_score    += 5
            sma10_slope_up = True
            cat1_signals.append({
                'signal':  f'SMA10 sloping up ({slope10:+.3f}%/bar)',
                'result':  True,
                'points':  5,
            })
        else:
            cat1_signals.append({
                'signal':  f'SMA10 sloping up ({slope10:+.3f}%/bar)',
                'result':  False,
                'points':  0,
            })

        # SMA20 slope
        slope20 = d.get('sma20_slope') or 0
        if slope20 > 0.03:
            cat1_score    += 5
            sma20_slope_up = True
            cat1_signals.append({
                'signal':  f'SMA20 sloping up ({slope20:+.3f}%/bar)',
                'result':  True,
                'points':  5,
            })
        else:
            cat1_signals.append({
                'signal':  f'SMA20 sloping up ({slope20:+.3f}%/bar)',
                'result':  False,
                'points':  0,
            })

    if sma_status and sma_status.get('weekly'):
        w = sma_status['weekly']

        # Weekly alignment
        if w.get('alignment') == 'bullish':
            cat1_score     += 20
            weekly_bullish  = True
            cat1_signals.append({
                'signal':  'Weekly SMA10 above SMA20',
                'result':  True,
                'points':  20,
            })
        else:
            cat1_signals.append({
                'signal':  'Weekly SMA10 above SMA20',
                'result':  False,
                'points':  0,
            })

    # Bonus: both timeframes aligned
    if daily_bullish and weekly_bullish:
        cat1_score += 5
        cat1_signals.append({
            'signal':  'Daily + Weekly both bullish (bonus)',
            'result':  True,
            'points':  5,
        })

    breakdown['sma_alignment'] = {
        'label':   'SMA Alignment',
        'score':   cat1_score,
        'max':     50,
        'signals': cat1_signals,
    }
    score += cat1_score

    # ============================================
    # CATEGORY 2: PRICE STRUCTURE (25 pts max)
    # ============================================
    cat2_score   = 0
    cat2_signals = []
    price_vs_sma20 = None

    if sma_status and sma_status.get('daily'):
        d = sma_status['daily']
        price_vs_sma20 = d.get('price_vs_sma20') or 0
        price_vs_sma10 = d.get('price_vs_sma10') or 0

        # Price above SMA20
        if price_vs_sma20 > 0:
            cat2_score += 10
            cat2_signals.append({
                'signal':  f'Price above SMA20 (+{price_vs_sma20:.1f}%)',
                'result':  True,
                'points':  10,
            })
        else:
            cat2_signals.append({
                'signal':  f'Price below SMA20 ({price_vs_sma20:.1f}%)',
                'result':  False,
                'points':  0,
            })

        # Price in ideal entry zone (0-10% above SMA20)
        if 0 <= price_vs_sma20 <= 10:
            cat2_score += 10
            cat2_signals.append({
                'signal':  f'Price in ideal zone (0-10% above SMA20)',
                'result':  True,
                'points':  10,
            })
        elif price_vs_sma20 > 10:
            cat2_signals.append({
                'signal':  f'Price extended beyond ideal zone ({price_vs_sma20:.1f}% above SMA20)',
                'result':  False,
                'points':  0,
            })
        else:
            cat2_signals.append({
                'signal':  f'Price below SMA20 (not in entry zone)',
                'result':  False,
                'points':  0,
            })

    # Trend structure from classify_trend
    try:
        daily_df = calculate_sma_for_ticker(
            ticker, timeframe='daily', lookback_days=60
        )
        if not daily_df.empty:
            trend       = classify_trend(daily_df)
            structure   = trend.get('structure', 'mixed')
            bullish_str = [
                'strong_uptrend', 'uptrend',
                'consolidation', 'early_reversal'
            ]
            if structure in bullish_str:
                cat2_score += 5
                cat2_signals.append({
                    'signal':  f'Structure: {structure.replace("_", " ").title()}',
                    'result':  True,
                    'points':  5,
                })
            else:
                cat2_signals.append({
                    'signal':  f'Structure: {structure.replace("_", " ").title()}',
                    'result':  False,
                    'points':  0,
                })
    except Exception:
        pass

    breakdown['price_structure'] = {
        'label':   'Price Structure',
        'score':   cat2_score,
        'max':     25,
        'signals': cat2_signals,
    }
    score += cat2_score

    # ============================================
    # CATEGORY 3: VOLUME (15 pts max)
    # ============================================
    cat3_score   = 0
    cat3_signals = []

    try:
        change_data = get_price_change_today(ticker)
        if change_data and change_data.get('volume_ratio'):
            vol_ratio = change_data['volume_ratio']

            if vol_ratio >= 1.5:
                cat3_score += 10
                cat3_signals.append({
                    'signal':  f'Volume above average ({vol_ratio:.1f}x)',
                    'result':  True,
                    'points':  10,
                })
            elif vol_ratio >= 1.0:
                cat3_score += 5
                cat3_signals.append({
                    'signal':  f'Volume at average ({vol_ratio:.1f}x)',
                    'result':  True,
                    'points':  5,
                })
            else:
                cat3_signals.append({
                    'signal':  f'Volume below average ({vol_ratio:.1f}x)',
                    'result':  False,
                    'points':  0,
                })

            # Bonus for strong volume
            if vol_ratio >= 2.0:
                cat3_score += 5
                cat3_signals.append({
                    'signal':  f'Strong volume spike ({vol_ratio:.1f}x) — bonus',
                    'result':  True,
                    'points':  5,
                })
    except Exception:
        cat3_signals.append({
            'signal':  'Volume data unavailable',
            'result':  None,
            'points':  0,
        })

    breakdown['volume'] = {
        'label':   'Volume',
        'score':   cat3_score,
        'max':     15,
        'signals': cat3_signals,
    }
    score += cat3_score

    # ============================================
    # CATEGORY 4: RELATIVE STRENGTH (10 pts max)
    # ============================================
    cat4_score   = 0
    cat4_signals = []

    try:
        rs_data = get_rs_for_ticker(ticker)
        if rs_data:
            rs_20d = rs_data.get('rs_20d')

            if rs_20d is not None:
                if rs_20d > 0:
                    cat4_score += 5
                    cat4_signals.append({
                        'signal':  f'Outperforming SPY 20d (RS: {rs_20d:+.1f}%)',
                        'result':  True,
                        'points':  5,
                    })
                else:
                    cat4_signals.append({
                        'signal':  f'Underperforming SPY 20d (RS: {rs_20d:+.1f}%)',
                        'result':  False,
                        'points':  0,
                    })

                # Bonus for strong relative strength
                if rs_20d >= 5:
                    cat4_score += 5
                    cat4_signals.append({
                        'signal':  f'Strong RS leader (RS > +5%)',
                        'result':  True,
                        'points':  5,
                    })
        else:
            cat4_signals.append({
                'signal':  'RS data not yet calculated',
                'result':  None,
                'points':  0,
            })
    except Exception:
        pass

    breakdown['relative_strength'] = {
        'label':   'Relative Strength vs SPY',
        'score':   cat4_score,
        'max':     10,
        'signals': cat4_signals,
    }
    score += cat4_score

    # ============================================
    # EXTENSION PENALTY (up to -25 pts)
    # This is the anti-FOMO mechanism
    # ============================================
    penalty       = 0
    penalty_detail = None

    if price_vs_sma20 is not None:
        if price_vs_sma20 >= config.EXTENSION_DANGER_THRESHOLD:
            penalty        = -25
            penalty_detail = (
                f"Price {price_vs_sma20:.1f}% above SMA20 "
                f"(DANGER: >{config.EXTENSION_DANGER_THRESHOLD}%)"
            )
        elif price_vs_sma20 >= config.EXTENSION_WARNING_THRESHOLD:
            penalty        = -15
            penalty_detail = (
                f"Price {price_vs_sma20:.1f}% above SMA20 "
                f"(WARNING: >{config.EXTENSION_WARNING_THRESHOLD}%)"
            )
        elif price_vs_sma20 >= 10:
            penalty        = -5
            penalty_detail = (
                f"Price {price_vs_sma20:.1f}% above SMA20 "
                f"(slightly extended)"
            )

    if penalty < 0:
        score   += penalty
        penalties.append({
            'reason':  penalty_detail,
            'points':  penalty,
        })

    # Clamp score to 0-100
    score = max(0, min(100, score))

    # ============================================
    # MAX POSSIBLE SCORE (for reference)
    # 50 + 25 + 15 + 10 = 100 pts before penalty
    # ============================================
    label_data = get_score_label(score)

    return {
        'ticker':           ticker,
        'score':            score,
        'label':            label_data['label'],
        'emoji':            label_data['emoji'],
        'color':            label_data['color'],
        'css_color':        label_data['css'],
        'breakdown':        breakdown,
        'penalties':        penalties,
        'daily_bullish':    daily_bullish,
        'weekly_bullish':   weekly_bullish,
        'price_vs_sma20':   price_vs_sma20,
        'calculated_at':    datetime.utcnow(),
    }


# ============================================
# CALCULATE SCORES FOR ALL WATCHLIST TICKERS
# ============================================
def calculate_all_trade_scores() -> list:
    """
    Calculates trade scores for all active tickers.
    Returns sorted list (highest score first).
    Used to populate the best setups view.
    """

    from app.data.watchlist_loader import get_active_watchlist
    watchlist = get_active_watchlist()

    results = []
    for item in watchlist:
        ticker = item['ticker']
        try:
            score_data = calculate_trade_score(ticker)
            score_data['category']   = item['category']
            score_data['in_portfolio'] = item['in_portfolio']
            results.append(score_data)
        except Exception:
            pass

    results.sort(key=lambda x: x['score'], reverse=True)
    return results


# ============================================
# GET TOP SETUPS
# ============================================
def get_top_setups(n: int = 10, min_score: int = 51) -> list:
    """
    Returns the top N tickers by trade score.
    Only includes tickers with score >= min_score.
    """

    all_scores = calculate_all_trade_scores()
    return [
        s for s in all_scores
        if s['score'] >= min_score
    ][:n]
# ============================================
# SAVE SCORE TO CACHE
# ============================================
def save_score_to_cache(ticker: str, score_data: dict) -> bool:
    """
    Saves calculated trade score to database cache.
    Called during the scan pipeline.
    """
    import json
    from app.data.database import get_db_session, TradeScoreCache

    db = get_db_session()
    try:
        existing = db.query(TradeScoreCache).filter(
            TradeScoreCache.ticker == ticker
        ).first()

        # Serialize breakdown to JSON for storage
        breakdown_json = None
        try:
            breakdown_json = json.dumps(
                score_data.get('breakdown', {})
            )
        except Exception:
            pass

        if existing:
            existing.score          = score_data.get('score', 0)
            existing.label          = score_data.get('label')
            existing.emoji          = score_data.get('emoji')
            existing.css_color      = score_data.get('css_color')
            existing.daily_bullish  = score_data.get('daily_bullish')
            existing.weekly_bullish = score_data.get('weekly_bullish')
            existing.price_vs_sma20 = score_data.get('price_vs_sma20')
            existing.breakdown_json = breakdown_json
            existing.calculated_at  = datetime.utcnow()
        else:
            record = TradeScoreCache(
                ticker=ticker,
                score=score_data.get('score', 0),
                label=score_data.get('label'),
                emoji=score_data.get('emoji'),
                css_color=score_data.get('css_color'),
                daily_bullish=score_data.get('daily_bullish'),
                weekly_bullish=score_data.get('weekly_bullish'),
                price_vs_sma20=score_data.get('price_vs_sma20'),
                breakdown_json=breakdown_json,
                calculated_at=datetime.utcnow()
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
# GET CACHED SCORE
# ============================================
def get_cached_score(ticker: str) -> dict:
    """
    Gets pre-calculated trade score from cache.
    Returns None if not cached or too old (>25 hours).
    """
    import json
    from app.data.database import get_db_session, TradeScoreCache

    db = get_db_session()
    try:
        record = db.query(TradeScoreCache).filter(
            TradeScoreCache.ticker == ticker
        ).first()

        if not record:
            return None

        # Check if cache is fresh enough (25 hours)
        age_hours = (
            (datetime.utcnow() - record.calculated_at)
            .total_seconds() / 3600
        )
        if age_hours > 25:
            return None

        # Deserialize breakdown
        breakdown = {}
        try:
            if record.breakdown_json:
                breakdown = json.loads(record.breakdown_json)
        except Exception:
            pass

        label_data = get_score_label(record.score)

        return {
            'ticker':         record.ticker,
            'score':          record.score,
            'label':          record.label or label_data['label'],
            'emoji':          record.emoji or label_data['emoji'],
            'css_color':      record.css_color or label_data['css'],
            'daily_bullish':  record.daily_bullish,
            'weekly_bullish': record.weekly_bullish,
            'price_vs_sma20': record.price_vs_sma20,
            'breakdown':      breakdown,
            'penalties':      [],
            'cached':         True,
            'calculated_at':  record.calculated_at,
        }

    finally:
        db.close()


# ============================================
# CALCULATE AND CACHE ALL SCORES
# Called during the scan pipeline
# ============================================
def calculate_and_cache_all_scores() -> dict:
    """
    Calculates trade scores for all watchlist tickers
    and stores them in the cache database.

    Called once per scan so dashboard reads from cache.
    """
    from app.data.watchlist_loader import get_active_watchlist

    watchlist = get_active_watchlist()
    total     = len(watchlist)
    cached    = 0
    failed    = 0

    print(f"\n🎯 Calculating trade scores for {total} tickers...")

    top_setups = []

    for item in watchlist:
        ticker = item['ticker']
        try:
            score_data = calculate_trade_score(ticker)
            score_data['category']    = item['category']
            score_data['in_portfolio'] = item['in_portfolio']

            save_score_to_cache(ticker, score_data)
            cached += 1

            if score_data['score'] >= 66:
                top_setups.append(score_data)

        except Exception:
            failed += 1

    top_setups.sort(key=lambda x: x['score'], reverse=True)

    print(f"   Cached: {cached} | Failed: {failed}")

    if top_setups:
        print(f"   Top setups (score ≥ 66):")
        for s in top_setups[:5]:
            port = " 💼" if s.get('in_portfolio') else ""
            print(
                f"   {s['emoji']} {s['ticker']:<8}{port} "
                f"{s['score']}/100 — {s['label']}"
            )

    return {
        'cached':     cached,
        'failed':     failed,
        'top_setups': top_setups
    }