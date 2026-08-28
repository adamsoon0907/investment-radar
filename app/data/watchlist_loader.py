# app/data/watchlist_loader.py
# Reads watchlist.csv and loads tickers into the database
# Run this whenever you update your watchlist.csv

import csv
import os
import sys
from datetime import datetime

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from app.data.database import get_db_session, init_db, Watchlist
import config


def load_watchlist_from_csv(csv_path: str = None) -> dict:
    """
    Reads watchlist.csv and syncs it with the database.

    - New tickers are ADDED
    - Existing tickers are UPDATED if anything changed
    - Tickers removed from CSV are marked inactive (not deleted)

    Returns a summary dictionary with counts.
    """

    if csv_path is None:
        csv_path = config.WATCHLIST_CSV_PATH

    # Check the file exists
    if not os.path.exists(csv_path):
        print(f"❌ ERROR: Could not find {csv_path}")
        print(f"   Make sure watchlist.csv is in the project root folder")
        return {"error": "File not found"}

    print(f"📂 Reading watchlist from: {csv_path}")

    # Read all tickers from CSV
    csv_tickers = []
    try:
        with open(csv_path, newline='', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                # Clean up any whitespace
                ticker = row['ticker'].strip().upper()
                if ticker:  # Skip empty rows
                    csv_tickers.append({
                        'ticker': ticker,
                        'category': row['category'].strip(),
                        'sector': row['sector'].strip(),
                        'in_portfolio': row['in_portfolio'].strip().lower() == 'true',
                        'notes': row['notes'].strip() if row['notes'] else ''
                    })
    except Exception as e:
        print(f"❌ ERROR reading CSV file: {e}")
        return {"error": str(e)}

    print(f"📋 Found {len(csv_tickers)} tickers in CSV")

    # Now sync with database
    db = get_db_session()
    added = 0
    updated = 0
    deactivated = 0

    try:
        # Get all tickers currently in CSV (as a set for easy lookup)
        csv_ticker_set = {item['ticker'] for item in csv_tickers}

        # Get all tickers currently in database
        existing_tickers = db.query(Watchlist).all()
        existing_ticker_map = {w.ticker: w for w in existing_tickers}

        # Step 1: Add or update tickers from CSV
        for item in csv_tickers:
            ticker = item['ticker']

            if ticker in existing_ticker_map:
                # Ticker already exists — update it
                watchlist_item = existing_ticker_map[ticker]
                watchlist_item.category = item['category']
                watchlist_item.sector = item['sector']
                watchlist_item.in_portfolio = item['in_portfolio']
                watchlist_item.notes = item['notes']
                watchlist_item.is_active = True  # Reactivate if it was deactivated
                watchlist_item.last_updated = datetime.utcnow()
                updated += 1
            else:
                # New ticker — add it
                new_item = Watchlist(
                    ticker=ticker,
                    category=item['category'],
                    sector=item['sector'],
                    in_portfolio=item['in_portfolio'],
                    notes=item['notes'],
                    is_active=True
                )
                db.add(new_item)
                added += 1
                print(f"   ➕ Added: {ticker} ({item['category']})")

        # Step 2: Deactivate tickers that are no longer in CSV
        for ticker, watchlist_item in existing_ticker_map.items():
            if ticker not in csv_ticker_set and watchlist_item.is_active:
                watchlist_item.is_active = False
                watchlist_item.last_updated = datetime.utcnow()
                deactivated += 1
                print(f"   ➖ Deactivated: {ticker} (removed from CSV)")

        # Save all changes
        db.commit()

        summary = {
            "total_in_csv": len(csv_tickers),
            "added": added,
            "updated": updated,
            "deactivated": deactivated
        }

        print(f"\n✅ Watchlist sync complete:")
        print(f"   Total tickers in CSV:  {summary['total_in_csv']}")
        print(f"   New tickers added:     {summary['added']}")
        print(f"   Existing updated:      {summary['updated']}")
        print(f"   Deactivated:           {summary['deactivated']}")

        return summary

    except Exception as e:
        db.rollback()
        print(f"❌ ERROR saving to database: {e}")
        return {"error": str(e)}
    finally:
        db.close()


def get_active_watchlist() -> list:
    """
    Returns all active tickers from the database as a list of dictionaries.
    Use this anywhere in the app when you need the current watchlist.
    """
    db = get_db_session()
    try:
        items = db.query(Watchlist).filter(Watchlist.is_active == True).all()
        return [
            {
                "ticker": item.ticker,
                "category": item.category,
                "sector": item.sector,
                "in_portfolio": item.in_portfolio,
                "notes": item.notes,
                "id": item.id
            }
            for item in items
        ]
    finally:
        db.close()


def get_portfolio_tickers() -> list:
    """
    Returns only the tickers marked as portfolio holdings.
    """
    db = get_db_session()
    try:
        items = db.query(Watchlist).filter(
            Watchlist.is_active == True,
            Watchlist.in_portfolio == True
        ).all()
        return [item.ticker for item in items]
    finally:
        db.close()


def print_watchlist_summary():
    """
    Prints a formatted summary of your current watchlist.
    Useful for a quick sanity check.
    """
    db = get_db_session()
    try:
        items = db.query(Watchlist).filter(Watchlist.is_active == True).all()

        if not items:
            print("⚠️  Watchlist is empty. Run load_watchlist_from_csv() first.")
            return

        # Group by category
        categories = {}
        for item in items:
            if item.category not in categories:
                categories[item.category] = []
            categories[item.category].append(item)

        print("\n" + "=" * 60)
        print("📊 AI INVESTMENT RADAR — WATCHLIST SUMMARY")
        print("=" * 60)

        total = 0
        portfolio_tickers = []

        for category, tickers in sorted(categories.items()):
            print(f"\n📁 {category} ({len(tickers)} tickers)")
            for item in tickers:
                portfolio_flag = " 💼 [PORTFOLIO]" if item.in_portfolio else ""
                print(f"   {item.ticker:<8} {item.sector:<20}{portfolio_flag}")
                total += 1
                if item.in_portfolio:
                    portfolio_tickers.append(item.ticker)

        print(f"\n{'=' * 60}")
        print(f"TOTAL TICKERS:     {total}")
        print(f"PORTFOLIO HOLDINGS: {', '.join(portfolio_tickers)}")
        print("=" * 60)

    finally:
        db.close()
# ============================================
# ADD A SINGLE TICKER (called from dashboard)
# ============================================
def add_ticker(
    ticker: str,
    category: str,
    sector: str,
    in_portfolio: bool = False,
    notes: str = ""
) -> dict:
    """
    Adds a single new ticker to the watchlist database.
    Also fetches its price data and calculates SMAs immediately.

    Returns a result dictionary.
    """

    ticker = ticker.strip().upper()

    if not ticker:
        return {"success": False, "error": "Ticker cannot be empty"}

    db = get_db_session()
    try:
        # Check if ticker already exists
        existing = db.query(Watchlist).filter(
            Watchlist.ticker == ticker
        ).first()

        if existing:
            if existing.is_active:
                return {
                    "success": False,
                    "error": f"{ticker} already exists in watchlist"
                }
            else:
                # Reactivate it
                existing.is_active = True
                existing.category = category
                existing.sector = sector
                existing.in_portfolio = in_portfolio
                existing.notes = notes
                existing.last_updated = datetime.utcnow()
                db.commit()
                watchlist_id = existing.id
        else:
            # Create new entry
            new_item = Watchlist(
                ticker=ticker,
                category=category,
                sector=sector,
                in_portfolio=in_portfolio,
                notes=notes,
                is_active=True
            )
            db.add(new_item)
            db.commit()
            db.refresh(new_item)
            watchlist_id = new_item.id

    except Exception as e:
        db.rollback()
        return {"success": False, "error": str(e)}
    finally:
        db.close()

    # Now fetch price data for this new ticker
    try:
        from app.data.market_data import fetch_and_store_ticker
        fetch_result = fetch_and_store_ticker(
            ticker=ticker,
            watchlist_id=watchlist_id,
            period_days=365
        )

        if not fetch_result['success']:
            return {
                "success": False,
                "error": (
                    f"Ticker added to database but "
                    f"price data fetch failed: {fetch_result['error']}"
                )
            }

        # Calculate SMAs for this ticker
        from app.analysis.sma_engine import (
            calculate_sma_for_ticker,
            save_sma_data
        )

        for timeframe in ['daily', 'weekly']:
            df = calculate_sma_for_ticker(ticker, timeframe=timeframe)
            if not df.empty:
                save_sma_data(ticker, df, timeframe)

        return {
            "success": True,
            "ticker": ticker,
            "daily_bars": fetch_result['daily_saved'],
            "weekly_bars": fetch_result['weekly_saved'],
            "message": (
                f"{ticker} added successfully. "
                f"{fetch_result['daily_saved']} daily bars fetched."
            )
        }

    except Exception as e:
        return {
            "success": False,
            "error": f"Added to DB but data fetch failed: {str(e)}"
        }


# ============================================
# REMOVE A TICKER (called from dashboard)
# ============================================
def remove_ticker(ticker: str) -> dict:
    """
    Deactivates a ticker from the watchlist.
    Does NOT delete historical data (keeps it for reference).

    Returns a result dictionary.
    """

    ticker = ticker.strip().upper()
    db = get_db_session()

    try:
        item = db.query(Watchlist).filter(
            Watchlist.ticker == ticker,
            Watchlist.is_active == True
        ).first()

        if not item:
            return {
                "success": False,
                "error": f"{ticker} not found in active watchlist"
            }

        # Soft delete — mark as inactive
        item.is_active = False
        item.last_updated = datetime.utcnow()
        db.commit()

        return {
            "success": True,
            "message": f"{ticker} removed from watchlist"
        }

    except Exception as e:
        db.rollback()
        return {"success": False, "error": str(e)}
    finally:
        db.close()


# ============================================
# GET ALL CATEGORIES (for dropdown)
# ============================================
def get_all_categories() -> list:
    """
    Returns a sorted list of all unique categories
    currently in the watchlist.
    """
    db = get_db_session()
    try:
        items = db.query(Watchlist).filter(
            Watchlist.is_active == True
        ).all()
        categories = sorted(list(set(item.category for item in items)))
        return categories
    finally:
        db.close()