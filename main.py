# main.py
# Entry point for AI Investment Radar
# Run phases individually or together

import sys
import os


# ============================================
# PHASE RUNNERS
# ============================================

def run_phase1():
    """Initialize database and load watchlist."""
    from app.data.database import init_db
    from app.data.watchlist_loader import load_watchlist_from_csv
    init_db()
    load_watchlist_from_csv()


def run_phase2():
    """Fetch market data for all tickers."""
    from app.data.market_data import fetch_all_watchlist_data
    fetch_all_watchlist_data()


def run_phase3():
    """Calculate SMAs for all tickers."""
    from app.analysis.sma_engine import run_sma_engine_for_all
    run_sma_engine_for_all()


def run_phase4():
    """Run alert scan and generate alerts."""
    from app.analysis.alert_engine import run_alert_scan
    return run_alert_scan()


def run_phase6_test():
    """Test NTFY notification system."""
    print("=" * 60)
    print("AI INVESTMENT RADAR — Phase 6: NTFY Test")
    print("=" * 60)

    from app.notifications.ntfy_sender import (
        send_test_notification,
        send_pending_alerts
    )

    # Step 1: Send test notification
    print("\n📱 Step 1: Sending test notification...")
    print(f"   Topic: {__import__('config').NTFY_TOPIC}")
    print(f"   Server: {__import__('config').NTFY_SERVER}")

    result = send_test_notification()

    if not result['success']:
        print(f"\n❌ Test failed: {result['error']}")
        print("\nTroubleshooting:")
        print("1. Check NTFY_TOPIC in your .env file")
        print("2. Make sure you subscribed to this topic in the ntfy app")
        print("3. Check your internet connection")
        return False

    print("\n✅ Test notification sent!")
    print("   → Check your iPhone now")
    print("   → You should see a notification from ntfy")

    # Step 2: Send any pending alerts
    print("\n📱 Step 2: Sending pending alerts from database...")
    pending_results = send_pending_alerts()

    print(f"\n📊 Results:")
    print(f"   Sent to phone:     {len(pending_results['sent'])}")
    print(f"   Failed:            {len(pending_results['failed'])}")
    print(f"   Low priority (dashboard only): {pending_results['skipped_low']}")

    if pending_results['sent']:
        print(f"\n   Notifications sent:")
        for item in pending_results['sent']:
            print(
                f"   [{item['priority']}] "
                f"{item['ticker']}: {item['title'][:50]}"
            )

    if pending_results['failed']:
        print(f"\n   Failed notifications:")
        for item in pending_results['failed']:
            print(f"   {item['ticker']}: {item['error']}")

    print("\n" + "=" * 60)
    print("✅ Phase 6 Complete!")
    print("=" * 60)
    return True


# ============================================
# FULL DAILY SCAN
# This is what will run on a schedule later
# ============================================
def run_full_scan():
    """
    Runs the complete daily analysis pipeline:
    1. Fetch latest prices
    2. Fetch/update earnings dates (weekly refresh)
    3. Calculate SMAs
    4. Detect alerts (includes earnings alerts)
    5. Send notifications to phone
    """

    print("\n" + "=" * 60)
    print("AI INVESTMENT RADAR — Full Scan")
    print(
        f"Time: "
        f"{__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )
    print("=" * 60)

    # Step 1: Fetch latest market data
    print("\n📈 Step 1: Fetching market data...")
    from app.data.market_data import fetch_all_watchlist_data
    fetch_all_watchlist_data(period_days=5)

    # Step 2: Fetch/update earnings dates
    # Only does full refresh once per day (skip_existing=True)
    print("\n📅 Step 2: Checking earnings calendar...")
    from app.data.earnings_tracker import fetch_all_earnings
    fetch_all_earnings(skip_existing=True)

    # Step 3: Fetch insider trading data
    print("\n🏛️  Step 3: Checking insider activity...")
    try:
        from app.data.insider_tracker import fetch_all_insider_data
        fetch_all_insider_data(skip_existing=True)
    except Exception as e:
        print(f"   ⚠️  Insider data error: {e}")

    # Step 4: Calculate Relative Strength
    print("\n📊 Step 4: Calculating Relative Strength...")
    try:
        from app.analysis.relative_strength import run_rs_engine
        run_rs_engine()
    except Exception as e:
        print(f"   ⚠️  RS calculation error: {e}")

    # Step 5: Calculate and cache trade scores
    print("\n🎯 Step 5: Calculating and caching trade scores...")
    try:
        from app.analysis.trade_score import (
            calculate_and_cache_all_scores
        )
        calculate_and_cache_all_scores()
    except Exception as e:
        print(f"   ⚠️  Trade score error: {e}")

    # Step 6: Save portfolio snapshot
    print("\n📸 Step 6: Saving portfolio snapshot...")
    try:
        from app.data.portfolio_manager import save_portfolio_snapshot
        saved = save_portfolio_snapshot()
        if saved:
            print("   ✅ Portfolio snapshot saved")
        else:
            print("   ⚠️  No portfolio data to snapshot")
    except Exception as e:
        print(f"   ⚠️  Snapshot error: {e}")

    # Step 7: Recalculate SMAs
    print("\n📐 Step 7: Calculating SMAs...")
    from app.analysis.sma_engine import run_sma_engine_for_all
    run_sma_engine_for_all()

    # Step 8: Run alert scan (includes earnings alerts)
    print("\n🔍 Step 8: Scanning for alerts...")
    from app.analysis.alert_engine import run_alert_scan
    results = run_alert_scan()

    print(f"\n   Alerts generated: {results['total_alerts']}")
    print(f"   HIGH:   {len(results['high_priority'])}")
    print(f"   MEDIUM: {len(results['medium_priority'])}")
    print(f"   LOW:    {len(results['low_priority'])}")

    # Step 9: Send pending alerts to phone
    print("\n📱 Step 9: Sending notifications...")
    from app.notifications.ntfy_sender import send_pending_alerts
    notif_results = send_pending_alerts()

    print(f"\n   Sent to phone:   {len(notif_results['sent'])}")
    print(f"   Dashboard only: {notif_results['dashboard_only']}")

    print("\n" + "=" * 60)
    print("✅ Full Scan Complete!")
    print("=" * 60)

    return results

# ============================================
# MAIN ENTRY POINT
# ============================================
if __name__ == "__main__":

    import sys

    # Check if a specific command was passed
    # Usage: python main.py scan
    #        python main.py test_ntfy
    #        python main.py init

    command = sys.argv[1] if len(sys.argv) > 1 else "default"

    if command == "scan":
        # Run a full scan
        run_full_scan()

    elif command == "test_ntfy":
        # Just test NTFY
        run_phase6_test()

    elif command == "init":
        # First time setup
        print("Running initial setup...")
        run_phase1()
        print("\nFetching all historical data (this takes 3-5 minutes)...")
        run_phase2()
        print("\nCalculating SMAs...")
        run_phase3()
        print("\nDone! Run 'python main.py scan' for daily scans.")

    else:
        # Default: run Phase 6 test
        # Make sure database is ready first
        run_phase1()
        run_phase6_test()