# app/data/trade_journal.py
# All database operations for the trade journal
# Create, read, update, close trades
# Calculate P&L and statistics

from datetime import datetime, timedelta
from typing import Optional
import sys
import os

sys.path.insert(
    0,
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)
    )))
)
from app.data.database import get_db_session, Trade
from app.analysis.sma_engine import get_sma_status


# ============================================
# SIGNAL TAG OPTIONS
# These are the checkboxes in the entry form
# ============================================
SIGNAL_OPTIONS = {
    'daily_cross':         'Daily SMA10/20 Bullish Cross',
    'weekly_cross':        'Weekly SMA10/20 Bullish Cross',
    'daily_weekly_aligned':'Daily + Weekly Both Aligned',
    'breakout':            'Breakout from base/consolidation',
    'pullback_retest':     'Pullback / Retest of support',
    'volume_confirmation': 'Volume spike confirmation',
    'momentum':            'Strong price momentum',
}

PATTERN_OPTIONS = {
    'none':                    'No specific pattern',
    'consolidation_breakout':  'Consolidation / Base breakout',
    'bull_flag':               'Bull flag',
    'support_retest':          'Support retest',
    'cup_and_handle':          'Cup and handle',
    'double_bottom':           'Double bottom',
    'breakout_from_range':     'Breakout from range',
    'higher_low_reversal':     'Higher low / Early reversal',
}

EXIT_REASONS = {
    'hit_target':   'Hit target',
    'hit_stop':     'Hit stop loss',
    'manual_exit':  'Manual exit — planned',
    'manual_cut':   'Manual exit — cut loss early',
    'trailing_stop':'Trailing stop',
    'time_exit':    'Time-based exit',
}

MISTAKE_OPTIONS = {
    'chased_entry':    'Chased entry (entered too late)',
    'ignored_stop':    'Ignored / moved stop loss',
    'fomo':            'FOMO — felt I would miss the move',
    'too_large':       'Position size too large',
    'exited_early':    'Exited winner too early',
    'no_weekly_check': 'Did not check weekly trend',
    'overtraded':      'Overtraded / revenge trade',
}


# ============================================
# CALCULATE TRADE METRICS
# ============================================
def calculate_trade_metrics(
    entry_price: float,
    position_size: float,
    stop_price: Optional[float] = None,
    target_price: Optional[float] = None,
    exit_price: Optional[float] = None,
    entry_date: Optional[datetime] = None,
    exit_date: Optional[datetime] = None,
    direction: str = 'LONG'
) -> dict:
    """
    Calculates all derived metrics for a trade.
    Called at entry and updated at exit.
    """

    metrics = {
        'shares':       None,
        'risk_dollars': None,
        'risk_pct':     None,
        'pnl_dollars':  None,
        'pnl_pct':      None,
        'holding_days': None,
        'result':       None,
        'rr_planned':   None,
        'rr_actual':    None,
    }

    if not entry_price or entry_price <= 0:
        return metrics

    # Shares
    if position_size and position_size > 0:
        metrics['shares'] = round(position_size / entry_price, 4)

    # Risk
    if stop_price and metrics['shares']:
        if direction == 'LONG':
            risk_per_share = entry_price - stop_price
        else:
            risk_per_share = stop_price - entry_price

        if risk_per_share > 0:
            metrics['risk_dollars'] = round(
                risk_per_share * metrics['shares'], 2
            )
            metrics['risk_pct'] = round(
                (risk_per_share / entry_price) * 100, 2
            )

    # Planned R/R
    if target_price and metrics['risk_dollars'] and metrics['shares']:
        if direction == 'LONG':
            reward = (target_price - entry_price) * metrics['shares']
        else:
            reward = (entry_price - target_price) * metrics['shares']

        if metrics['risk_dollars'] > 0:
            metrics['rr_planned'] = round(
                reward / metrics['risk_dollars'], 2
            )

    # P&L (only if exited)
    if exit_price and metrics['shares']:
        if direction == 'LONG':
            pnl = (exit_price - entry_price) * metrics['shares']
        else:
            pnl = (entry_price - exit_price) * metrics['shares']

        metrics['pnl_dollars'] = round(pnl, 2)
        metrics['pnl_pct']     = round(
            (pnl / position_size) * 100, 2
        )

        # Result
        if pnl > 0:
            metrics['result'] = 'WIN'
        elif pnl < 0:
            metrics['result'] = 'LOSS'
        else:
            metrics['result'] = 'BREAKEVEN'

        # Actual R/R
        if metrics['risk_dollars'] and metrics['risk_dollars'] > 0:
            metrics['rr_actual'] = round(
                pnl / metrics['risk_dollars'], 2
            )

    # Holding days
    if entry_date and exit_date:
        metrics['holding_days'] = (exit_date - entry_date).days

    return metrics


# ============================================
# CREATE NEW TRADE ENTRY
# ============================================
def create_trade(
    ticker: str,
    direction: str,
    entry_date: datetime,
    entry_price: float,
    position_size: float,
    stop_price: Optional[float] = None,
    target_price: Optional[float] = None,
    signal_tags: list = None,
    pattern_tag: str = None,
    weekly_trend: str = None,
    note: str = None,
    tradingview_url: str = None,
) -> dict:
    """
    Creates a new trade journal entry.
    Auto-populates SMA context from the database.
    Returns result dict with success flag.
    """

    db = get_db_session()

    try:
        # Auto-populate SMA context from database
        sma_daily  = None
        sma_weekly = None
        price_vs20 = None

        try:
            sma_status = get_sma_status(ticker)
            if sma_status and sma_status['daily']:
                sma_daily  = sma_status['daily']['alignment']
                price_vs20 = sma_status['daily']['price_vs_sma20']
            if sma_status and sma_status['weekly']:
                sma_weekly = sma_status['weekly']['alignment']
        except Exception:
            pass

        # Calculate initial metrics
        metrics = calculate_trade_metrics(
            entry_price=entry_price,
            position_size=position_size,
            stop_price=stop_price,
            target_price=target_price,
            direction=direction
        )

        # Format tags
        signals_str  = (
            ','.join(signal_tags)
            if signal_tags else None
        )
        mistakes_str = None

        # Create trade record
        trade = Trade(
            ticker=ticker.upper().strip(),
            direction=direction,
            status='OPEN',
            entry_date=entry_date,
            entry_price=entry_price,
            position_size=position_size,
            stop_price=stop_price,
            target_price=target_price,
            shares=metrics['shares'],
            risk_dollars=metrics['risk_dollars'],
            risk_pct=metrics['risk_pct'],
            rr_planned=metrics['rr_planned'],
            signal_tags=signals_str,
            pattern_tag=pattern_tag,
            weekly_trend=weekly_trend,
            sma_daily=sma_daily,
            sma_weekly=sma_weekly,
            price_vs_sma20=price_vs20,
            note=note,
            tradingview_url=tradingview_url,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )

        db.add(trade)
        db.commit()
        db.refresh(trade)

        return {
            'success': True,
            'trade_id': trade.id,
            'message': (
                f"Trade recorded: {direction} {ticker} "
                f"@ ${entry_price:.2f}"
            )
        }

    except Exception as e:
        db.rollback()
        return {
            'success': False,
            'error': str(e)
        }
    finally:
        db.close()


# ============================================
# CLOSE A TRADE
# ============================================
def close_trade(
    trade_id: int,
    exit_date: datetime,
    exit_price: float,
    exit_reason: str,
    mistake_tags: list = None,
    note_addition: str = None,
) -> dict:
    """
    Closes an open trade and calculates final P&L.
    """

    db = get_db_session()

    try:
        trade = db.query(Trade).filter(
            Trade.id == trade_id
        ).first()

        if not trade:
            return {
                'success': False,
                'error': f'Trade {trade_id} not found'
            }

        if trade.status == 'CLOSED':
            return {
                'success': False,
                'error': 'Trade is already closed'
            }

        # Calculate final metrics
        metrics = calculate_trade_metrics(
            entry_price=trade.entry_price,
            position_size=trade.position_size,
            stop_price=trade.stop_price,
            target_price=trade.target_price,
            exit_price=exit_price,
            entry_date=trade.entry_date,
            exit_date=exit_date,
            direction=trade.direction
        )

        # Update trade record
        trade.status        = 'CLOSED'
        trade.exit_date     = exit_date
        trade.exit_price    = exit_price
        trade.exit_reason   = exit_reason
        trade.pnl_dollars   = metrics['pnl_dollars']
        trade.pnl_pct       = metrics['pnl_pct']
        trade.holding_days  = metrics['holding_days']
        trade.result        = metrics['result']
        trade.rr_actual     = metrics['rr_actual']
        trade.mistake_tags  = (
            ','.join(mistake_tags)
            if mistake_tags else None
        )

        # Append exit note
        if note_addition:
            existing = trade.note or ''
            trade.note = (
                f"{existing}\n\nEXIT NOTE: {note_addition}"
                if existing
                else f"EXIT NOTE: {note_addition}"
            )

        trade.updated_at = datetime.utcnow()

        db.commit()

        return {
            'success':     True,
            'pnl_dollars': metrics['pnl_dollars'],
            'pnl_pct':     metrics['pnl_pct'],
            'result':      metrics['result'],
            'message':     (
                f"Trade closed: {trade.result} "
                f"${metrics['pnl_dollars']:+.2f} "
                f"({metrics['pnl_pct']:+.2f}%)"
            )
        }

    except Exception as e:
        db.rollback()
        return {
            'success': False,
            'error': str(e)
        }
    finally:
        db.close()


# ============================================
# GET OPEN TRADES
# ============================================
def get_open_trades() -> list:
    """Returns all currently open trades."""

    db = get_db_session()
    try:
        trades = db.query(Trade).filter(
            Trade.status == 'OPEN'
        ).order_by(Trade.entry_date.desc()).all()

        return [_trade_to_dict(t) for t in trades]
    finally:
        db.close()


# ============================================
# GET CLOSED TRADES
# ============================================
def get_closed_trades(limit: int = 100) -> list:
    """Returns closed trades, most recent first."""

    db = get_db_session()
    try:
        trades = db.query(Trade).filter(
            Trade.status == 'CLOSED'
        ).order_by(Trade.exit_date.desc()).limit(limit).all()

        return [_trade_to_dict(t) for t in trades]
    finally:
        db.close()


# ============================================
# GET ALL TRADES
# ============================================
def get_all_trades() -> list:
    """Returns all trades."""

    db = get_db_session()
    try:
        trades = db.query(Trade).order_by(
            Trade.entry_date.desc()
        ).all()
        return [_trade_to_dict(t) for t in trades]
    finally:
        db.close()


# ============================================
# GET SINGLE TRADE
# ============================================
def get_trade(trade_id: int) -> dict:
    """Returns a single trade by ID."""

    db = get_db_session()
    try:
        trade = db.query(Trade).filter(
            Trade.id == trade_id
        ).first()
        return _trade_to_dict(trade) if trade else None
    finally:
        db.close()


# ============================================
# DELETE TRADE (for mistakes in entry)
# ============================================
def delete_trade(trade_id: int) -> dict:
    """
    Deletes a trade record entirely.
    Only use for data entry mistakes.
    """

    db = get_db_session()
    try:
        trade = db.query(Trade).filter(
            Trade.id == trade_id
        ).first()

        if not trade:
            return {'success': False, 'error': 'Trade not found'}

        db.delete(trade)
        db.commit()
        return {'success': True, 'message': 'Trade deleted'}

    except Exception as e:
        db.rollback()
        return {'success': False, 'error': str(e)}
    finally:
        db.close()


# ============================================
# JOURNAL STATISTICS
# ============================================
def get_journal_stats() -> dict:
    """
    Calculates performance statistics from all closed trades.
    This is the core of the learning feedback loop.
    """

    db = get_db_session()
    try:
        closed = db.query(Trade).filter(
            Trade.status == 'CLOSED',
            Trade.pnl_dollars.isnot(None)
        ).all()

        if not closed:
            return {
                'total_trades':    0,
                'has_data':        False,
            }

        # Basic stats
        total   = len(closed)
        wins    = [t for t in closed if t.result == 'WIN']
        losses  = [t for t in closed if t.result == 'LOSS']
        be      = [t for t in closed if t.result == 'BREAKEVEN']

        win_rate = (len(wins) / total * 100) if total > 0 else 0

        avg_win  = (
            sum(t.pnl_pct for t in wins) / len(wins)
            if wins else 0
        )
        avg_loss = (
            sum(t.pnl_pct for t in losses) / len(losses)
            if losses else 0
        )

        total_pnl = sum(
            t.pnl_dollars for t in closed
            if t.pnl_dollars
        )

        # Best and worst trade
        best  = max(closed, key=lambda t: t.pnl_dollars or 0)
        worst = min(closed, key=lambda t: t.pnl_dollars or 0)

        # Average holding days
        with_days = [t for t in closed if t.holding_days]
        avg_hold  = (
            sum(t.holding_days for t in with_days) / len(with_days)
            if with_days else 0
        )

        # ---- SETUP ANALYSIS ----
        # Win rate by SMA alignment
        daily_bull  = [
            t for t in closed if t.sma_daily == 'bullish'
        ]
        daily_bear  = [
            t for t in closed if t.sma_daily == 'bearish'
        ]
        both_bull   = [
            t for t in closed
            if t.sma_daily == 'bullish'
            and t.sma_weekly == 'bullish'
        ]

        def wr(trades):
            if not trades:
                return None
            w = sum(1 for t in trades if t.result == 'WIN')
            return round(w / len(trades) * 100, 1)

        # ---- MISTAKE ANALYSIS ----
        all_mistakes = []
        for t in closed:
            if t.mistake_tags:
                all_mistakes.extend(t.mistake_tags.split(','))

        mistake_counts = {}
        for m in all_mistakes:
            m = m.strip()
            if m:
                mistake_counts[m] = mistake_counts.get(m, 0) + 1

        top_mistakes = sorted(
            mistake_counts.items(),
            key=lambda x: x[1],
            reverse=True
        )[:3]

        # ---- SIGNAL ANALYSIS ----
        signal_stats = _analyze_signals(closed)

        return {
            'has_data':          True,
            'total_trades':      total,
            'open_trades':       db.query(Trade).filter(
                Trade.status == 'OPEN'
            ).count(),
            'wins':              len(wins),
            'losses':            len(losses),
            'breakeven':         len(be),
            'win_rate':          round(win_rate, 1),
            'avg_win_pct':       round(avg_win, 2),
            'avg_loss_pct':      round(avg_loss, 2),
            'total_pnl':         round(total_pnl, 2),
            'avg_hold_days':     round(avg_hold, 1),
            'best_trade':        _trade_to_dict(best),
            'worst_trade':       _trade_to_dict(worst),
            'wr_daily_bullish':  wr(daily_bull),
            'wr_daily_bearish':  wr(daily_bear),
            'wr_both_bullish':   wr(both_bull),
            'top_mistakes':      top_mistakes,
            'signal_stats':      signal_stats,
            'daily_bull_count':  len(daily_bull),
            'both_bull_count':   len(both_bull),
        }

    finally:
        db.close()


def _analyze_signals(trades: list) -> list:
    """
    Analyzes win rate per signal tag.
    Returns list of (signal, win_rate, count) tuples.
    """

    signal_data = {}

    for trade in trades:
        if not trade.signal_tags:
            continue

        tags = trade.signal_tags.split(',')
        for tag in tags:
            tag = tag.strip()
            if not tag:
                continue

            if tag not in signal_data:
                signal_data[tag] = {'wins': 0, 'total': 0}

            signal_data[tag]['total'] += 1
            if trade.result == 'WIN':
                signal_data[tag]['wins'] += 1

    results = []
    for tag, data in signal_data.items():
        if data['total'] >= 3:  # Min 3 trades to show
            wr = round(data['wins'] / data['total'] * 100, 1)
            label = SIGNAL_OPTIONS.get(tag, tag)
            results.append({
                'tag':      tag,
                'label':    label,
                'win_rate': wr,
                'count':    data['total'],
            })

    return sorted(results, key=lambda x: x['win_rate'], reverse=True)


def _trade_to_dict(trade) -> dict:
    """Converts a Trade ORM object to a plain dictionary."""
    if not trade:
        return None

    return {
        'id':             trade.id,
        'ticker':         trade.ticker,
        'direction':      trade.direction,
        'status':         trade.status,
        'entry_date':     trade.entry_date,
        'entry_price':    trade.entry_price,
        'position_size':  trade.position_size,
        'stop_price':     trade.stop_price,
        'target_price':   trade.target_price,
        'exit_date':      trade.exit_date,
        'exit_price':     trade.exit_price,
        'exit_reason':    trade.exit_reason,
        'shares':         trade.shares,
        'risk_dollars':   trade.risk_dollars,
        'risk_pct':       trade.risk_pct,
        'pnl_dollars':    trade.pnl_dollars,
        'pnl_pct':        trade.pnl_pct,
        'holding_days':   trade.holding_days,
        'result':         trade.result,
        'rr_planned':     trade.rr_planned,
        'rr_actual':      trade.rr_actual,
        'signal_tags':    (
            trade.signal_tags.split(',')
            if trade.signal_tags else []
        ),
        'pattern_tag':    trade.pattern_tag,
        'mistake_tags':   (
            trade.mistake_tags.split(',')
            if trade.mistake_tags else []
        ),
        'weekly_trend':   trade.weekly_trend,
        'sma_daily':      trade.sma_daily,
        'sma_weekly':     trade.sma_weekly,
        'price_vs_sma20': trade.price_vs_sma20,
        'note':           trade.note,
        'tradingview_url':trade.tradingview_url,
        'created_at':     trade.created_at,
    }