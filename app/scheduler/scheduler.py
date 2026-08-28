# app/scheduler/scheduler.py
# Runs the investment radar scan on an automated schedule
# This is what keeps the system running 24/7 on Railway

import sys
import os
import logging
from datetime import datetime

sys.path.insert(
    0,
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)
    )))
)

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
import pytz

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
log = logging.getLogger(__name__)

EST = pytz.timezone('US/Eastern')
MYT = pytz.timezone('Asia/Kuala_Lumpur')


# ============================================
# JOB 1: DAILY SCAN
# 4:30 PM EST = 5:30 AM MYT next day
# Runs after US market close
# ============================================
def job_daily_scan():
    log.info("=" * 50)
    log.info("DAILY SCAN STARTED")
    log.info(f"EST: {datetime.now(EST).strftime('%Y-%m-%d %H:%M')}")
    log.info(f"MYT: {datetime.now(MYT).strftime('%Y-%m-%d %H:%M')}")
    log.info("=" * 50)

    try:
        from app.data.database import init_db
        from app.data.watchlist_loader import load_watchlist_from_csv
        from app.data.market_data import fetch_all_watchlist_data
        from app.data.earnings_tracker import fetch_all_earnings
        from app.data.insider_tracker import fetch_all_insider_data
        from app.analysis.relative_strength import run_rs_engine
        from app.analysis.sma_engine import run_sma_engine_for_all
        from app.analysis.alert_engine import run_alert_scan
        from app.analysis.trade_score import (
            calculate_and_cache_all_scores
        )
        from app.notifications.ntfy_sender import send_pending_alerts

        init_db()
        load_watchlist_from_csv()

        log.info("Step 1: Fetching market data...")
        fetch_all_watchlist_data(period_days=5)

        log.info("Step 2: Checking earnings calendar...")
        fetch_all_earnings(skip_existing=True)

        log.info("Step 3: Checking insider activity...")
        fetch_all_insider_data(skip_existing=True)

        log.info("Step 4: Calculating relative strength...")
        run_rs_engine()

        log.info("Step 5: Calculating SMAs...")
        run_sma_engine_for_all()

        log.info("Step 6: Calculating trade scores...")
        calculate_and_cache_all_scores()

        log.info("Step 7: Running alert scan...")
        results = run_alert_scan()

        log.info(
            f"Alerts: {results['total_alerts']} total | "
            f"HIGH: {len(results['high_priority'])} | "
            f"MEDIUM: {len(results['medium_priority'])} | "
            f"LOW: {len(results['low_priority'])}"
        )

        log.info("Step 8: Sending notifications...")
        notif = send_pending_alerts()

        log.info(
            f"Sent to phone: {len(notif['sent'])} | "
            f"Dashboard only: {notif['dashboard_only']}"
        )

        log.info("DAILY SCAN COMPLETE")

    except Exception as e:
        log.error(f"DAILY SCAN FAILED: {e}", exc_info=True)
        try:
            from app.notifications.ntfy_sender import send_notification
            send_notification(
                title="Radar Error — Daily Scan Failed",
                message=f"Error: {str(e)[:200]}",
                priority='HIGH',
                alert_type='general'
            )
        except Exception:
            pass


# ============================================
# JOB 2: MORNING SUMMARY
# 11:00 PM EST = 7:00 AM MYT
# Sends summary as you wake up in Malaysia
# ============================================
def job_morning_summary():
    log.info("Morning summary started")

    try:
        from app.analysis.alert_engine import calculate_attention_scores
        from app.notifications.ntfy_sender import send_notification
        from app.data.earnings_tracker import get_upcoming_earnings

        scores  = calculate_attention_scores()
        top5    = scores[:5] if scores else []
        today   = datetime.now(MYT).strftime('%A %d %b')

        lines   = [f"Good morning. {today}\n"]

        # Top tickers to watch
        if top5:
            lines.append("Top 5 to watch today:\n")
            for i, item in enumerate(top5, 1):
                port = " [P]" if item['in_portfolio'] else ""
                lines.append(
                    f"{i}. {item['ticker']}{port} "
                    f"(score: {item['attention_score']})"
                )

        # Earnings today or tomorrow
        upcoming = get_upcoming_earnings(days_ahead=2)
        if upcoming:
            lines.append("\nEarnings soon:")
            for e in upcoming[:3]:
                days = e.get('days_until', 0)
                when = "TODAY" if days == 0 else "TOMORROW"
                port = " [P]" if e['in_portfolio'] else ""
                lines.append(
                    f"• {e['ticker']}{port} — {when}"
                )

        send_notification(
            title="Morning Radar Summary",
            message="\n".join(lines),
            priority='LOW',
            alert_type='general',
            tags=['sunrise']
        )

        log.info("Morning summary sent")

    except Exception as e:
        log.error(f"Morning summary failed: {e}")


# ============================================
# JOB 3: WEEKLY FULL REFRESH
# Sunday 8:00 PM EST = Sunday 9:00 AM MYT
# Forces complete data refresh for the week
# ============================================
def job_weekly_refresh():
    log.info("=" * 50)
    log.info("WEEKLY FULL REFRESH STARTED")
    log.info("=" * 50)

    try:
        from app.data.database import init_db
        from app.data.watchlist_loader import load_watchlist_from_csv
        from app.data.market_data import fetch_all_watchlist_data
        from app.data.earnings_tracker import fetch_all_earnings
        from app.data.insider_tracker import fetch_all_insider_data
        from app.analysis.relative_strength import run_rs_engine
        from app.analysis.sma_engine import run_sma_engine_for_all
        from app.analysis.trade_score import (
            calculate_and_cache_all_scores
        )
        from app.notifications.ntfy_sender import send_notification

        init_db()

        log.info("Syncing watchlist...")
        load_watchlist_from_csv()

        log.info("Full market data refresh (30 days)...")
        fetch_all_watchlist_data(period_days=30)

        log.info("Full earnings refresh...")
        fetch_all_earnings(skip_existing=False)

        log.info("Full insider refresh...")
        fetch_all_insider_data(skip_existing=False)

        log.info("Recalculating RS...")
        run_rs_engine()

        log.info("Recalculating SMAs...")
        run_sma_engine_for_all()

        log.info("Recalculating trade scores...")
        calculate_and_cache_all_scores()

        log.info("WEEKLY FULL REFRESH COMPLETE")

        send_notification(
            title="Weekly Refresh Complete",
            message=(
                "All data updated for the week ahead.\n"
                f"Time: {datetime.now(MYT).strftime('%Y-%m-%d %H:%M')} MYT"
            ),
            priority='LOW',
            alert_type='general',
            tags=['white_check_mark']
        )

    except Exception as e:
        log.error(f"WEEKLY REFRESH FAILED: {e}", exc_info=True)


# ============================================
# JOB 4: KEEPALIVE
# Every hour — confirms system is running
# ============================================
def job_keepalive():
    est_time = datetime.now(EST).strftime('%Y-%m-%d %H:%M EST')
    myt_time = datetime.now(MYT).strftime('%H:%M MYT')
    log.info(f"Heartbeat — {est_time} / {myt_time}")


# ============================================
# MAIN SCHEDULER
# ============================================
def run_scheduler():
    log.info("=" * 50)
    log.info("AI INVESTMENT RADAR — Scheduler Starting")
    log.info("=" * 50)

    try:
        from app.data.database import init_db
        init_db()
        log.info("Database initialized")
    except Exception as e:
        log.error(f"Database init failed: {e}")

    scheduler = BlockingScheduler(timezone=EST)

    # Daily scan: 4:30 PM EST (Mon-Fri)
    # = 5:30 AM MYT next day
    scheduler.add_job(
        job_daily_scan,
        CronTrigger(
            day_of_week='mon-fri',
            hour=16,
            minute=30,
            timezone=EST
        ),
        id='daily_scan',
        name='Daily Market Scan',
        misfire_grace_time=3600
    )

    # Morning summary: 11:00 PM EST (Mon-Fri)
    # = 7:00 AM MYT
    scheduler.add_job(
        job_morning_summary,
        CronTrigger(
            day_of_week='mon-fri',
            hour=23,
            minute=0,
            timezone=EST
        ),
        id='morning_summary',
        name='Morning Summary',
        misfire_grace_time=3600
    )

    # Weekly refresh: Sunday 8:00 PM EST
    # = Sunday 9:00 AM MYT (next day actually Monday)
    # Good timing — runs while you sleep Sunday night
    scheduler.add_job(
        job_weekly_refresh,
        CronTrigger(
            day_of_week='sun',
            hour=20,
            minute=0,
            timezone=EST
        ),
        id='weekly_refresh',
        name='Weekly Full Refresh',
        misfire_grace_time=7200
    )

    # Keepalive: every hour
    scheduler.add_job(
        job_keepalive,
        CronTrigger(minute=0),
        id='keepalive',
        name='Keepalive Heartbeat'
    )

    log.info("Schedule (EST / MYT):")
    log.info("  Daily scan:      4:30 PM EST / 5:30 AM MYT")
    log.info("  Morning summary: 11:00 PM EST / 7:00 AM MYT")
    log.info("  Weekly refresh:  Sun 8:00 PM EST / Mon 9:00 AM MYT")
    log.info("  Keepalive:       Every hour")
    log.info("")
    log.info("Scheduler running. Press Ctrl+C to stop.")
    log.info("=" * 50)

    try:
        scheduler.start()
    except KeyboardInterrupt:
        log.info("Scheduler stopped")
        scheduler.shutdown()


if __name__ == "__main__":
    run_scheduler()