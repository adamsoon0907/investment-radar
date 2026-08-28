# app/notifications/ntfy_sender.py
# Sends push notifications to your iPhone via NTFY

import requests
from datetime import datetime, timedelta
import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
)

import config
from app.data.database import get_db_session, Alert


# ============================================
# NTFY PRIORITY MAPPING
# ============================================
NTFY_PRIORITY = {
    'HIGH':   '5',
    'MEDIUM': '3',
    'LOW':    '2',
}

NTFY_TAGS = {
    'price_movement':    'chart_with_upwards_trend',
    'sma_crossover':     'arrows_counterclockwise',
    'volume_spike':      'bar_chart',
    'extension_warning': 'warning',
    'earnings_upcoming': 'calendar',
    'earnings_result':   'memo',
    'general':           'bell',
}


# ============================================
# SEND A SINGLE NOTIFICATION
# This function must be defined FIRST
# because other functions call it
# ============================================
def send_notification(
    title: str,
    message: str,
    priority: str = 'MEDIUM',
    alert_type: str = 'general',
    topic: str = None,
    tags: list = None
) -> dict:
    """
    Sends a single push notification to your iPhone via NTFY.
    """

    ntfy_server = config.NTFY_SERVER or 'https://ntfy.sh'
    ntfy_topic  = topic or config.NTFY_TOPIC

    if not ntfy_topic:
        return {
            'success': False,
            'error': 'NTFY_TOPIC not configured in .env file'
        }

    url = f"{ntfy_server}/{ntfy_topic}"

    ntfy_priority = NTFY_PRIORITY.get(priority, '3')

    if tags is None:
        default_tag = NTFY_TAGS.get(alert_type, 'bell')
        tags = [default_tag]

    if '[PORTFOLIO]' in title:
        tags.append('briefcase')

    # Strip emoji from header title (HTTP headers need ASCII)
    safe_title = title.encode('ascii', 'ignore').decode('ascii').strip()
    if not safe_title:
        safe_title = "Investment Radar Alert"

    try:
        response = requests.post(
            url,
            headers={
                'Title':        safe_title,
                'Priority':     ntfy_priority,
                'Tags':         ','.join(tags),
                'Content-Type': 'text/plain; charset=utf-8',
            },
            data=f"{title}\n\n{message}".encode('utf-8'),
            timeout=10
        )

        if response.status_code == 200:
            return {'success': True}
        else:
            return {
                'success': False,
                'error': (
                    f'NTFY returned status {response.status_code}: '
                    f'{response.text}'
                )
            }

    except requests.exceptions.Timeout:
        return {
            'success': False,
            'error': 'Request timed out — NTFY server unreachable'
        }
    except requests.exceptions.ConnectionError:
        return {
            'success': False,
            'error': 'Connection error — check internet connection'
        }
    except Exception as e:
        return {
            'success': False,
            'error': f'Unexpected error: {str(e)}'
        }


# ============================================
# DECIDE WHETHER TO SEND TO PHONE
# Defined BEFORE send_pending_alerts
# because send_pending_alerts calls it
# ============================================
def _should_send_to_phone(alert) -> bool:
    """
    Decides whether an alert should go to the phone
    or stay in the dashboard only.

    Returns True  = send phone notification
    Returns False = dashboard only
    """

    alert_type   = alert.alert_type
    priority     = alert.priority
    title        = alert.title
    is_portfolio = '[PORTFOLIO]' in title

    # ---- RULE 1: LOW priority → never phone ----
    if priority == 'LOW':
        return False

    # ---- RULE 2: ANY SMA crossover → always phone ----
    # Daily and weekly crossovers are entry signals
    # This is the core of the investment strategy
    if alert_type == 'sma_crossover':
        return True

    # ---- RULE 3: Portfolio holding + price move → phone ----
    if is_portfolio and alert_type == 'price_movement':
        return True

    # ---- RULE 4: Portfolio holding + HIGH priority → phone ----
    if is_portfolio and priority == 'HIGH':
        return True

    # ---- RULE 5: Extension DANGER on portfolio → phone ----
    if (is_portfolio
            and alert_type == 'extension_warning'
            and 'DANGER' in title):
        return True

    # ---- RULE 5b: RSI alerts ----
    # Oversold on portfolio = phone
    # Oversold on watchlist = dashboard only
    # Overbought = dashboard only (informational)
    if alert_type == 'rsi_alert':
        if is_portfolio and 'Oversold' in title:
            return True
        return False

    # ---- RULE 6: Earnings alerts → phone ----
    # Always notify about earnings regardless of portfolio
    # 1-day and same-day alerts are HIGH anyway
    # 3-day alerts: portfolio = HIGH, others = MEDIUM
    if alert_type == 'earnings_upcoming':
        # Always phone for portfolio holdings
        if is_portfolio:
            return True
        # Phone for HIGH priority (1-day, same-day)
        if priority == 'HIGH':
            return True
        # MEDIUM earnings alerts (3-day, non-portfolio)
        # → phone only if earnings are very soon (1-3 days)
        return True  # Send all earnings alerts to phone

    # ---- RULE 7: HIGH priority on any ticker → phone ----
    if priority == 'HIGH':
        return True

    # ---- Everything else → dashboard only ----
    return False


# ============================================
# SEND ALL UNSENT ALERTS FROM DATABASE
# ============================================
def send_pending_alerts() -> dict:
    """
    Finds all unsent alerts in the database and
    applies notification rules to decide what
    goes to the phone vs dashboard only.
    """

    db = get_db_session()
    results = {
        'sent':           [],
        'failed':         [],
        'dashboard_only': 0
    }

    try:
        unsent = db.query(Alert).filter(
            Alert.is_sent == False
        ).order_by(Alert.created_at.asc()).all()

        if not unsent:
            return results

        print(f"\n📱 Processing {len(unsent)} pending alerts...")

        for alert in unsent:
            should_notify = _should_send_to_phone(alert)

            if should_notify:
                result = send_notification(
                    title=alert.title,
                    message=alert.message,
                    priority=alert.priority,
                    alert_type=alert.alert_type
                )

                if result['success']:
                    alert.is_sent = True
                    alert.sent_at = datetime.utcnow()
                    results['sent'].append({
                        'ticker':     alert.ticker,
                        'title':      alert.title,
                        'priority':   alert.priority,
                        'alert_type': alert.alert_type
                    })
                    print(
                        f"   📱 PHONE [{alert.priority}] "
                        f"{alert.ticker}: {alert.title[:60]}"
                    )
                else:
                    results['failed'].append({
                        'ticker': alert.ticker,
                        'error':  result['error']
                    })
                    print(
                        f"   ❌ Failed {alert.ticker}: "
                        f"{result['error']}"
                    )
            else:
                # Mark as processed but no phone notification
                alert.is_sent = True
                results['dashboard_only'] += 1
                print(
                    f"   📊 DASHBOARD [{alert.priority}] "
                    f"{alert.ticker}: {alert.title[:60]}"
                )

        db.commit()

    except Exception as e:
        db.rollback()
        print(f"❌ Error processing alerts: {e}")
    finally:
        db.close()

    print(f"\n   📱 Sent to phone:   {len(results['sent'])}")
    print(f"   📊 Dashboard only: {results['dashboard_only']}")

    return results


# ============================================
# SEND TEST NOTIFICATION
# ============================================
def send_test_notification() -> dict:
    """
    Sends a test notification to verify NTFY is working.
    """
    now_str = datetime.now().strftime('%Y-%m-%d %H:%M')

    result = send_notification(
        title="AI Investment Radar Connected",
        message=(
            f"NTFY notifications are working.\n"
            f"Time: {now_str}\n\n"
            f"Phone alerts for:\n"
            f"• Any SMA crossover (entry signals)\n"
            f"• Portfolio price moves\n"
            f"• Portfolio HIGH priority events\n"
            f"• Extension DANGER on portfolio\n\n"
            f"Dashboard only:\n"
            f"• LOW priority\n"
            f"• Non-portfolio routine alerts"
        ),
        priority='HIGH',
        alert_type='general',
        tags=['white_check_mark', 'iphone']
    )

    if result['success']:
        print("✅ Test notification sent successfully")
        print("   Check your iPhone for the notification")
    else:
        print(f"❌ Test notification failed: {result['error']}")

    return result


# ============================================
# SEND DIRECT ALERT (urgent manual use)
# ============================================
def send_direct_alert(
    ticker: str,
    title: str,
    message: str,
    priority: str = 'HIGH'
) -> dict:
    """
    Sends a direct notification immediately
    without going through the database.
    """
    return send_notification(
        title=f"{ticker}: {title}",
        message=message,
        priority=priority,
        alert_type='general'
    )