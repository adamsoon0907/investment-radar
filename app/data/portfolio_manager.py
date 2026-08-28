# app/data/portfolio_manager.py
# Manages portfolio holdings including cash position
# Add, edit, close positions
# Calculate P&L, current values, and portfolio weights

from datetime import datetime
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from app.data.database import get_db_session, Portfolio, Watchlist
from app.data.market_data import get_latest_price
from app.data.watchlist_loader import add_ticker


# ============================================
# SPECIAL TICKER FOR CASH
# We treat cash as a special holding
# ticker = "CASH", price always = 1.0
# ============================================
CASH_TICKER = "CASH"


# ============================================
# ADD OR UPDATE A PORTFOLIO HOLDING
# ============================================
def add_portfolio_holding(
    ticker: str,
    quantity: float,
    average_entry_price: float,
    entry_date: datetime = None,
    notes: str = ""
) -> dict:
    """
    Adds a new stock holding and deducts the cost from cash.

    LOGIC:
    - Cash is the source of funds
    - Buying stocks moves money from cash to stocks
    - Total portfolio value does not change on purchase
    - If insufficient cash → returns error

    Special case: ticker=CASH_TICKER just updates cash balance.
    """

    ticker = ticker.strip().upper()

    if not ticker:
        return {"success": False, "error": "Ticker cannot be empty"}
    if quantity <= 0:
        return {"success": False, "error": "Quantity must be positive"}
    if average_entry_price <= 0:
        return {
            "success": False,
            "error": "Entry price must be positive"
        }

    if entry_date is None:
        entry_date = datetime.utcnow()

    # ---- SPECIAL CASE: Cash deposit/update ----
    if ticker == CASH_TICKER:
        db = get_db_session()
        try:
            existing = db.query(Portfolio).filter(
                Portfolio.ticker == CASH_TICKER,
                Portfolio.is_active == True
            ).first()
            if existing:
                existing.quantity        = quantity
                existing.last_updated    = datetime.utcnow()
                db.commit()
                action = "updated"
            else:
                cash_entry = Portfolio(
                    ticker=CASH_TICKER,
                    quantity=quantity,
                    average_entry_price=1.0,
                    entry_date=entry_date,
                    notes=notes,
                    is_active=True
                )
                db.add(cash_entry)
                db.commit()
                action = "added"

            return {
                "success": True,
                "action":  action,
                "message": f"Cash {action}: ${quantity:,.2f}"
            }
        except Exception as e:
            db.rollback()
            return {"success": False, "error": str(e)}
        finally:
            db.close()

    # ---- STOCK PURCHASE: deduct from cash ----
    cost = round(quantity * average_entry_price, 2)

    db = get_db_session()
    try:
        # Check available cash
        cash_holding = db.query(Portfolio).filter(
            Portfolio.ticker == CASH_TICKER,
            Portfolio.is_active == True
        ).first()

        available_cash = cash_holding.quantity if cash_holding else 0

        if available_cash < cost:
            db.close()
            return {
                "success": False,
                "error": (
                    f"Insufficient cash. "
                    f"Cost: ${cost:,.2f} | "
                    f"Available: ${available_cash:,.2f} | "
                    f"Shortfall: ${cost - available_cash:,.2f}"
                )
            }

        # Deduct cost from cash
        if cash_holding:
            cash_holding.quantity     = round(
                available_cash - cost, 2
            )
            cash_holding.last_updated = datetime.utcnow()

        # Check if holding already exists
        existing = db.query(Portfolio).filter(
            Portfolio.ticker == ticker,
            Portfolio.is_active == True
        ).first()

        if existing:
            # Average down/up: recalculate avg entry
            old_cost     = existing.quantity * existing.average_entry_price
            new_cost     = cost
            total_qty    = existing.quantity + quantity
            new_avg      = (old_cost + new_cost) / total_qty

            existing.quantity              = total_qty
            existing.average_entry_price   = round(new_avg, 4)
            existing.last_updated          = datetime.utcnow()
            if notes:
                existing.notes = notes
            action = "updated (averaged)"
        else:
            new_holding = Portfolio(
                ticker=ticker,
                quantity=quantity,
                average_entry_price=average_entry_price,
                entry_date=entry_date,
                notes=notes,
                is_active=True
            )
            db.add(new_holding)
            action = "added"

        # Mark as portfolio holding in watchlist
        watchlist_item = db.query(Watchlist).filter(
            Watchlist.ticker == ticker
        ).first()
        if watchlist_item:
            watchlist_item.in_portfolio   = True
            watchlist_item.last_updated   = datetime.utcnow()
        else:
            db.commit()
            db.close()
            # Add to watchlist if not present
            from app.data.watchlist_loader import add_ticker
            add_ticker(
                ticker=ticker,
                category="Portfolio",
                sector="Unknown",
                in_portfolio=True,
                notes=notes
            )
            return {
                "success": True,
                "action":  action,
                "cost":    cost,
                "message": (
                    f"{ticker} {action} | "
                    f"Cost: ${cost:,.2f} deducted from cash | "
                    f"Remaining cash: "
                    f"${available_cash - cost:,.2f}"
                )
            }

        db.commit()

        return {
            "success": True,
            "action":  action,
            "cost":    cost,
            "message": (
                f"{ticker} {action} | "
                f"Cost: ${cost:,.2f} deducted from cash | "
                f"Remaining cash: "
                f"${available_cash - cost:,.2f}"
            )
        }

    except Exception as e:
        db.rollback()
        return {"success": False, "error": str(e)}
    finally:
        try:
            db.close()
        except Exception:
            pass


# ============================================
# CLOSE A POSITION
# ============================================
def close_portfolio_holding(
    ticker: str,
    shares_to_close: float = None,
    exit_price: float = None
) -> dict:
    """
    Closes a portfolio holding (fully or partially).
    Automatically converts sale proceeds to cash.

    shares_to_close: None = close all, else close this many
    exit_price: price per share at exit
                If None, uses latest market price
    """

    ticker = ticker.strip().upper()
    db     = get_db_session()

    try:
        holding = db.query(Portfolio).filter(
            Portfolio.ticker == ticker,
            Portfolio.is_active == True
        ).first()

        if not holding:
            return {
                'success': False,
                'error': f"No active holding found for {ticker}"
            }

        current_qty = holding.quantity

        # Determine exit price
        if exit_price is None or exit_price <= 0:
            if ticker == CASH_TICKER:
                exit_price = 1.0
            else:
                price_data = get_latest_price(ticker)
                exit_price = (
                    price_data['close']
                    if price_data else holding.average_entry_price
                )

        # Determine shares to close
        if shares_to_close is None or shares_to_close <= 0:
            shares_to_close = current_qty
        else:
            shares_to_close = min(shares_to_close, current_qty)

        # Calculate proceeds
        proceeds = exit_price * shares_to_close

        if ticker != CASH_TICKER:
            # Add proceeds to cash
            cash_holding = db.query(Portfolio).filter(
                Portfolio.ticker == CASH_TICKER,
                Portfolio.is_active == True
            ).first()

            if cash_holding:
                cash_holding.quantity += proceeds
                cash_holding.last_updated = datetime.utcnow()
            else:
                # Create cash entry with proceeds
                new_cash = Portfolio(
                    ticker=CASH_TICKER,
                    quantity=proceeds,
                    average_entry_price=1.0,
                    notes=f"Proceeds from {ticker} sale",
                    is_active=True
                )
                db.add(new_cash)

        # Full close vs partial close
        remaining = current_qty - shares_to_close
        is_full_close = remaining <= 0.0001

        if is_full_close:
            holding.is_active = False
            holding.last_updated = datetime.utcnow()

            # Update watchlist in_portfolio flag
            if ticker != CASH_TICKER:
                watchlist_item = db.query(Watchlist).filter(
                    Watchlist.ticker == ticker
                ).first()
                if watchlist_item:
                    watchlist_item.in_portfolio = False
                    watchlist_item.last_updated = datetime.utcnow()
        else:
            # Partial close — reduce quantity
            holding.quantity     = remaining
            holding.last_updated = datetime.utcnow()

        db.commit()

        action = "closed" if is_full_close else "partial close"
        return {
            'success':        True,
            'action':         action,
            'shares_closed':  shares_to_close,
            'remaining':      remaining if not is_full_close else 0,
            'proceeds':       round(proceeds, 2),
            'exit_price':     exit_price,
            'message': (
                f"{ticker} {action}: "
                f"{shares_to_close:.4f} shares @ ${exit_price:.2f} "
                f"= ${proceeds:,.2f} → added to cash"
            )
        }

    except Exception as e:
        db.rollback()
        return {'success': False, 'error': str(e)}
    finally:
        db.close()


# ============================================
# GET ALL ACTIVE HOLDINGS WITH P&L
# ============================================
def get_portfolio_with_pnl() -> list:
    """
    Returns all active holdings with current value,
    P&L, and portfolio weight calculated.

    Cash is included as a special holding.
    Portfolio weight = holding value / total portfolio value
    """

    db = get_db_session()
    try:
        holdings = db.query(Portfolio).filter(
            Portfolio.is_active == True
        ).all()

        result = []

        for holding in holdings:
            ticker = holding.ticker
            entry_price = holding.average_entry_price
            quantity = holding.quantity

            # Cash is always worth exactly what you put in
            if ticker == CASH_TICKER:
                current_price = 1.0
                current_value = quantity
                cost_basis = quantity
                pnl_dollar = 0.0
                pnl_pct = 0.0
                is_cash = True
            else:
                price_data = get_latest_price(ticker)
                current_price = (
                    price_data['close'] if price_data else None
                )
                cost_basis = entry_price * quantity

                if current_price:
                    current_value = current_price * quantity
                    pnl_dollar = current_value - cost_basis
                    pnl_pct = (
                        (current_price - entry_price)
                        / entry_price * 100
                    )
                else:
                    current_value = None
                    pnl_dollar = None
                    pnl_pct = None

                is_cash = False

            result.append({
                'id': holding.id,
                'ticker': ticker,
                'is_cash': is_cash,
                'quantity': quantity,
                'entry_price': entry_price,
                'current_price': current_price,
                'cost_basis': cost_basis,
                'current_value': current_value,
                'pnl_dollar': pnl_dollar,
                'pnl_pct': pnl_pct,
                'entry_date': holding.entry_date,
                'notes': holding.notes,
                'price_date': (
                    price_data['date']
                    if not is_cash and price_data
                    else None
                ),
                'weight_pct': None  # Calculated below
            })

        # Calculate portfolio weights
        total_value = sum(
            h['current_value'] for h in result
            if h['current_value'] is not None
        )

        if total_value and total_value > 0:
            for h in result:
                if h['current_value'] is not None:
                    h['weight_pct'] = (
                        h['current_value'] / total_value * 100
                    )

        # Sort: cash last, stocks by weight descending
        stocks = sorted(
            [h for h in result if not h['is_cash']],
            key=lambda x: x['weight_pct'] or 0,
            reverse=True
        )
        cash = [h for h in result if h['is_cash']]

        return stocks + cash

    finally:
        db.close()


# ============================================
# GET PORTFOLIO SUMMARY STATS
# ============================================
def get_portfolio_summary() -> dict:
    """
    Returns aggregate portfolio statistics
    including cash allocation.
    """

    holdings = get_portfolio_with_pnl()

    if not holdings:
        return {
            'total_holdings': 0,
            'total_cost_basis': 0,
            'total_current_value': 0,
            'total_pnl_dollar': 0,
            'total_pnl_pct': 0,
            'cash_value': 0,
            'cash_pct': 0,
            'invested_value': 0,
            'invested_pct': 0,
            'holdings': []
        }

    total_value = sum(
        h['current_value'] for h in holdings
        if h['current_value'] is not None
    )
    total_cost = sum(h['cost_basis'] for h in holdings)

    cash_value = sum(
        h['current_value'] for h in holdings
        if h['is_cash'] and h['current_value'] is not None
    )
    invested_value = total_value - cash_value if total_value else 0

    total_pnl = total_value - total_cost if total_value else None

    # P&L only on invested portion (not cash)
    invested_cost = sum(
        h['cost_basis'] for h in holdings if not h['is_cash']
    )
    invested_pnl = invested_value - invested_cost if invested_value else None
    invested_pnl_pct = (
        (invested_pnl / invested_cost * 100)
        if invested_pnl is not None and invested_cost > 0
        else None
    )

    return {
        'total_holdings': len([h for h in holdings if not h['is_cash']]),
        'total_cost_basis': total_cost,
        'total_current_value': total_value,
        'total_pnl_dollar': total_pnl,
        'total_pnl_pct': (
            (total_pnl / total_cost * 100)
            if total_pnl is not None and total_cost > 0
            else None
        ),
        'cash_value': cash_value,
        'cash_pct': (
            cash_value / total_value * 100
            if total_value and total_value > 0
            else 0
        ),
        'invested_value': invested_value,
        'invested_pct': (
            invested_value / total_value * 100
            if total_value and total_value > 0
            else 0
        ),
        'invested_pnl': invested_pnl,
        'invested_pnl_pct': invested_pnl_pct,
        'holdings': holdings
    }
# ============================================
# SAVE DAILY PORTFOLIO SNAPSHOT
# Called during the scan pipeline
# Used for accurate performance tracking
# ============================================
def save_portfolio_snapshot() -> bool:
    """
    Saves current portfolio value as a daily snapshot.
    Called once per scan by the scheduler.
    Used to calculate 1W, 1M, 3M, YTD, 1Y performance.
    """
    from app.data.database import get_db_session, PortfolioSnapshot

    try:
        summary = get_portfolio_summary()

        if not summary or summary['total_holdings'] == 0:
            return False

        db  = get_db_session()
        now = datetime.utcnow()

        # Check if already saved today
        today_start = now.replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        existing = db.query(PortfolioSnapshot).filter(
            PortfolioSnapshot.snapshot_date >= today_start
        ).first()

        if existing:
            # Update today's snapshot
            existing.total_value    = summary['total_current_value']
            existing.cash_value     = summary['cash_value']
            existing.invested_value = summary['invested_value']
            existing.stock_pnl      = summary.get('invested_pnl')
            existing.created_at     = now
        else:
            snapshot = PortfolioSnapshot(
                snapshot_date=now,
                total_value=summary['total_current_value'],
                cash_value=summary['cash_value'],
                invested_value=summary['invested_value'],
                stock_pnl=summary.get('invested_pnl')
            )
            db.add(snapshot)

        db.commit()
        db.close()
        return True

    except Exception as e:
        return False


# ============================================
# GET PORTFOLIO PERFORMANCE FROM SNAPSHOTS
# ============================================
def get_portfolio_performance() -> dict:
    """
    Calculates portfolio performance across time periods
    using stored daily snapshots.

    Returns dict with 1W, 1M, 3M, YTD, 1Y performance.
    All based on TOTAL portfolio value (cash + stocks).
    """
    from app.data.database import get_db_session, PortfolioSnapshot
    from datetime import date as date_cls

    db = get_db_session()
    try:
        # Get all snapshots ordered by date
        snapshots = db.query(PortfolioSnapshot).order_by(
            PortfolioSnapshot.snapshot_date.asc()
        ).all()

        if len(snapshots) < 2:
            return {}

        current    = snapshots[-1]
        current_tv = current.total_value

        if not current_tv or current_tv <= 0:
            return {}

        def find_snapshot_ago(trading_days: int):
            """Find snapshot approximately N trading days ago."""
            if len(snapshots) < trading_days + 1:
                return None
            return snapshots[
                max(0, len(snapshots) - trading_days - 1)
            ]

        def calc_return(past_snapshot):
            if not past_snapshot:
                return None
            past_tv = past_snapshot.total_value
            if not past_tv or past_tv <= 0:
                return None
            pct = (current_tv - past_tv) / past_tv * 100
            val = current_tv - past_tv
            return {
                'pct': round(pct, 2),
                'val': round(val, 2)
            }

        # YTD: find snapshot closest to Jan 1
        ytd_result = None
        year_start = date_cls(date_cls.today().year, 1, 1)
        ytd_snaps  = [
            s for s in snapshots
            if s.snapshot_date.date() >= year_start
        ]
        if ytd_snaps and len(ytd_snaps) >= 2:
            first_ytd = ytd_snaps[0]
            ytd_result = calc_return(first_ytd)

        return {
            '1W':  calc_return(find_snapshot_ago(5)),
            '1M':  calc_return(find_snapshot_ago(21)),
            '3M':  calc_return(find_snapshot_ago(63)),
            'YTD': ytd_result,
            '1Y':  calc_return(find_snapshot_ago(252)),
        }

    finally:
        db.close()