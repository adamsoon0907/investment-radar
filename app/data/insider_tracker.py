# app/data/insider_tracker.py
# Fetches insider trading data from SEC EDGAR
# Tracks Form 4 filings for watchlist tickers
# Focuses on US-listed companies with active filing history
#
# DATA SOURCE: SEC EDGAR full-text search API (free, public)
# URL: https://efts.sec.gov/LATEST/search-index?...
# RATE LIMIT: 10 requests/second — we stay well under this

import requests
import time
from datetime import datetime, timedelta
import sys
import os

sys.path.insert(
    0,
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)
    )))
)

from app.data.database import get_db_session, InsiderTransaction
from app.data.watchlist_loader import get_active_watchlist


# ============================================
# TICKERS WITH ACTIVE US INSIDER FILING
# Only include tickers where Form 4 data
# is reliably available via SEC EDGAR
# ============================================
INSIDER_TRACKABLE_TICKERS = {
    # Crypto/Fintech
    'COIN', 'HOOD', 'MSTR', 'SOFI',
    # Space
    'RKLB', 'ASTS', 'LUNR', 'ACHR',
    # AI Cloud
    'CRWV', 'IREN', 'APLD', 'NBIS',
    # AI Energy
    'OKLO', 'CEG', 'BE', 'VRT',
    # Rare Materials
    'UUUU', 'MP',
    # Photonics
    'MRVL', 'LITE', 'AAOI', 'COHR',
    # Semiconductors
    'NVDA', 'AMD', 'MU', 'LRCX',
    'AMAT', 'CEVA', 'TER', 'AVGO',
    # EDA
    'CDNS', 'SNPS', 'ARM',
    # AI Software
    'PLTR', 'SOUN', 'PATH', 'APP',
    # AI Data
    'NTAP', 'DELL', 'SNOW', 'ANET',
    # Cybersecurity
    'CRWD', 'PANW', 'NET',
    # Healthcare
    'UNH', 'HIMS', 'ISRG', 'TEM',
    # Defensive
    'XOM', 'JPM', 'WMT', 'MELI', 'V',
    # Potential
    'IONQ', 'TSLA', 'MSFT', 'OUST', 'SYM',
}

# SEC EDGAR headers — required by SEC
SEC_HEADERS = {
    'User-Agent': 'InvestmentRadar contact@example.com',
    'Accept-Encoding': 'gzip, deflate',
    'Host': 'data.sec.gov',
}

SEC_SEARCH_HEADERS = {
    'User-Agent': 'InvestmentRadar contact@example.com',
    'Accept-Encoding': 'gzip, deflate',
}


# ============================================
# FETCH COMPANY CIK FROM TICKER
# CIK is the SEC's internal company identifier
# ============================================
def get_cik_for_ticker(ticker: str) -> str:
    """
    Gets the SEC CIK number for a ticker symbol.
    CIK is needed to look up filings on EDGAR.

    Returns CIK string (zero-padded to 10 digits)
    or None if not found.
    """

    try:
        url = (
            "https://www.sec.gov/files/company_tickers.json"
        )
        response = requests.get(
            url,
            headers=SEC_SEARCH_HEADERS,
            timeout=10
        )

        if response.status_code != 200:
            return None

        data = response.json()

        ticker_upper = ticker.upper()

        for key, company in data.items():
            if company.get('ticker', '').upper() == ticker_upper:
                cik = str(company['cik_str']).zfill(10)
                return cik

        return None

    except Exception:
        return None


# ============================================
# FETCH FORM 4 FILINGS FROM SEC EDGAR
# ============================================
def fetch_insider_transactions(
    ticker: str,
    days_back: int = 90
) -> list:
    """
    Fetches recent Form 4 insider transactions
    for a ticker from SEC EDGAR.

    Returns a list of transaction dictionaries.
    Returns empty list if unavailable.
    """

    # Get CIK for this ticker
    cik = get_cik_for_ticker(ticker)
    if not cik:
        return []

    try:
        # Fetch recent filings for this company
        url = (
            f"https://data.sec.gov/submissions/"
            f"CIK{cik}.json"
        )

        response = requests.get(
            url,
            headers={
                'User-Agent': 'InvestmentRadar contact@example.com',
                'Accept-Encoding': 'gzip, deflate',
                'Host': 'data.sec.gov',
            },
            timeout=15
        )

        if response.status_code != 200:
            return []

        data         = response.json()
        recent_filings = data.get('filings', {}).get('recent', {})

        if not recent_filings:
            return []

        forms        = recent_filings.get('form', [])
        filing_dates = recent_filings.get('filingDate', [])
        accession_nos = recent_filings.get('accessionNumber', [])

        # Filter to Form 4 only
        cutoff = datetime.now() - timedelta(days=days_back)
        form4_filings = []

        for i, form in enumerate(forms):
            if form == '4':
                try:
                    f_date = datetime.strptime(
                        filing_dates[i], '%Y-%m-%d'
                    )
                    if f_date >= cutoff:
                        form4_filings.append({
                            'filing_date':   f_date,
                            'accession_no':  accession_nos[i],
                        })
                except Exception:
                    continue

        if not form4_filings:
            return []

        # Parse each Form 4 filing
        transactions = []

        for filing in form4_filings[:10]:  # Limit to 10 recent
            parsed = _parse_form4(
                cik=cik,
                accession_no=filing['accession_no'],
                filing_date=filing['filing_date'],
                ticker=ticker
            )
            transactions.extend(parsed)
            time.sleep(0.1)  # Respect SEC rate limits

        return transactions

    except Exception:
        return []


def _parse_form4(
    cik: str,
    accession_no: str,
    filing_date: datetime,
    ticker: str
) -> list:
    """
    Parses a single Form 4 filing to extract
    transaction details.

    Returns list of transaction dicts.
    """

    transactions = []

    try:
        # Build the filing URL
        acc_clean = accession_no.replace('-', '')
        url = (
            f"https://www.sec.gov/Archives/edgar/data/"
            f"{int(cik)}/{acc_clean}/{accession_no}.txt"
        )

        # Try the XML version which is more structured
        xml_url = (
            f"https://data.sec.gov/submissions/"
            f"CIK{cik}/form4/{accession_no}-index.json"
        )

        # Use the EDGAR viewer API instead
        # This gives us structured JSON data
        api_url = (
            f"https://efts.sec.gov/LATEST/search-index?"
            f"q=%22{ticker}%22&dateRange=custom"
            f"&startdt={(datetime.now() - timedelta(days=90)).strftime('%Y-%m-%d')}"
            f"&enddt={datetime.now().strftime('%Y-%m-%d')}"
            f"&forms=4"
        )

        response = requests.get(
            api_url,
            headers=SEC_SEARCH_HEADERS,
            timeout=10
        )

        if response.status_code != 200:
            return []

        data = response.json()
        hits = data.get('hits', {}).get('hits', [])

        for hit in hits[:5]:
            source = hit.get('_source', {})

            # Extract transaction info from filing metadata
            entity_name   = source.get('entity_name', '')
            period_ending = source.get('period_of_report', '')
            form_type     = source.get('file_date', '')

            # Basic transaction record from metadata
            # Full parsing would require downloading the XML
            # For now we record the filing as a signal
            if entity_name and period_ending:
                transactions.append({
                    'ticker':           ticker,
                    'insider_name':     entity_name,
                    'insider_title':    'See filing',
                    'transaction_type': 'REPORTED',
                    'transaction_date': filing_date,
                    'filing_date':      filing_date,
                    'total_value':      None,
                    'shares':           None,
                    'price_per_share':  None,
                })

        return transactions

    except Exception:
        return []


# ============================================
# BETTER APPROACH: USE EDGAR SEARCH API
# This gives cleaner results than parsing XML
# ============================================
def fetch_insider_activity_via_search(
    ticker: str,
    days_back: int = 90
) -> list:
    """
    Uses SEC EDGAR full-text search to find
    Form 4 filings for a ticker.

    This is more reliable than parsing raw XML.
    Returns structured transaction list.
    """

    try:
        start_date = (
            datetime.now() - timedelta(days=days_back)
        ).strftime('%Y-%m-%d')
        end_date   = datetime.now().strftime('%Y-%m-%d')

        url = (
            f"https://efts.sec.gov/LATEST/search-index"
            f"?q=%22{ticker}%22"
            f"&dateRange=custom"
            f"&startdt={start_date}"
            f"&enddt={end_date}"
            f"&forms=4"
        )

        response = requests.get(
            url,
            headers=SEC_SEARCH_HEADERS,
            timeout=15
        )

        if response.status_code != 200:
            return []

        data = response.json()
        hits = data.get('hits', {}).get('hits', [])

        if not hits:
            return []

        transactions = []

        for hit in hits[:15]:
            source = hit.get('_source', {})

            filer_name  = source.get('display_names', [''])[0] if source.get('display_names') else ''
            file_date   = source.get('file_date', '')
            period      = source.get('period_of_report', '')

            # Parse filing date
            try:
                f_date = datetime.strptime(file_date, '%Y-%m-%d')
            except Exception:
                continue

            # Parse period date
            try:
                p_date = datetime.strptime(period, '%Y-%m-%d')
            except Exception:
                p_date = f_date

            transactions.append({
                'ticker':            ticker,
                'insider_name':      filer_name,
                'insider_title':     'See SEC filing',
                'transaction_type':  'REPORTED',
                'transaction_date':  p_date,
                'filing_date':       f_date,
                'total_value':       None,
                'shares':            None,
                'price_per_share':   None,
            })

        return transactions

    except Exception:
        return []


# ============================================
# PRIMARY METHOD: USE YFINANCE INSIDER DATA
# yfinance provides clean insider transaction data
# This is more reliable than parsing SEC directly
# ============================================
def fetch_insider_data_yfinance(ticker: str) -> list:
    """
    Fetches insider transactions using yfinance.
    This is the most reliable free method.

    yfinance wraps the Yahoo Finance insider data
    which sources from SEC filings but presents
    it in a clean structured format.

    Returns list of transaction dictionaries.
    """

    try:
        import yfinance as yf
        import pandas as pd

        stock = yf.Ticker(ticker)

        # Get insider transactions
        insider_df = stock.insider_transactions

        if insider_df is None or insider_df.empty:
            return []

        transactions = []

        for _, row in insider_df.iterrows():
            try:
                # Parse transaction date
                tx_date = row.get('Start Date') or row.get('startDate')
                if tx_date is None:
                    continue

                if hasattr(tx_date, 'to_pydatetime'):
                    tx_date = tx_date.to_pydatetime()
                elif isinstance(tx_date, str):
                    tx_date = datetime.strptime(
                        tx_date, '%Y-%m-%d'
                    )

                # Remove timezone
                if hasattr(tx_date, 'tzinfo') and tx_date.tzinfo:
                    tx_date = tx_date.replace(tzinfo=None)

                # Only last 90 days
                if (datetime.now() - tx_date).days > 90:
                    continue

                # Get transaction details
                shares   = row.get('Shares') or row.get('shares')
                value    = row.get('Value') or row.get('value')
                text     = str(row.get('Text') or row.get('text') or '')
                insider  = str(
                    row.get('Insider') or row.get('insider') or 'Unknown'
                )
                position = str(
                    row.get('Position') or row.get('position') or ''
                )

                # Determine buy or sell from text/shares
                tx_type = 'UNKNOWN'
                text_lower = text.lower()

                if (
                    'purchase' in text_lower
                    or 'buy' in text_lower
                    or 'bought' in text_lower
                ):
                    tx_type = 'BUY'
                elif (
                    'sale' in text_lower
                    or 'sell' in text_lower
                    or 'sold' in text_lower
                ):
                    tx_type = 'SELL'
                elif shares:
                    # Positive shares = buy, negative = sell
                    try:
                        shares_num = float(str(shares).replace(',', ''))
                        tx_type = 'BUY' if shares_num > 0 else 'SELL'
                    except Exception:
                        pass

                if tx_type == 'UNKNOWN':
                    continue

                # Calculate value if missing
                shares_num = None
                value_num  = None

                try:
                    if shares:
                        shares_num = abs(
                            float(str(shares).replace(',', ''))
                        )
                except Exception:
                    pass

                try:
                    if value:
                        value_num = abs(
                            float(str(value).replace(',', ''))
                        )
                except Exception:
                    pass

                price_per = None
                if shares_num and value_num and shares_num > 0:
                    price_per = value_num / shares_num

                transactions.append({
                    'ticker':            ticker,
                    'insider_name':      insider,
                    'insider_title':     position,
                    'transaction_type':  tx_type,
                    'transaction_date':  tx_date,
                    'filing_date':       tx_date,
                    'shares':            shares_num,
                    'price_per_share':   price_per,
                    'total_value':       value_num,
                    'shares_owned_after':None,
                })

            except Exception:
                continue

        return transactions

    except Exception:
        return []


# ============================================
# SAVE INSIDER TRANSACTIONS TO DATABASE
# ============================================
def save_insider_transactions(
    ticker: str,
    transactions: list
) -> int:
    """
    Saves insider transactions to database.
    Skips duplicates.
    Returns number of new records saved.
    """

    if not transactions:
        return 0

    db    = get_db_session()
    saved = 0

    try:
        for tx in transactions:
            # Check for duplicate
            tx_date = tx.get('transaction_date')

            if tx_date:
                existing = db.query(InsiderTransaction).filter(
                    InsiderTransaction.ticker == ticker,
                    InsiderTransaction.insider_name == tx.get('insider_name'),
                    InsiderTransaction.transaction_type == tx.get('transaction_type'),
                    InsiderTransaction.transaction_date == tx_date
                ).first()

                if existing:
                    continue

            record = InsiderTransaction(
                ticker=ticker,
                insider_name=tx.get('insider_name'),
                insider_title=tx.get('insider_title'),
                transaction_type=tx.get('transaction_type'),
                shares=tx.get('shares'),
                price_per_share=tx.get('price_per_share'),
                total_value=tx.get('total_value'),
                transaction_date=tx.get('transaction_date'),
                filing_date=tx.get('filing_date'),
                shares_owned_after=tx.get('shares_owned_after'),
                fetched_at=datetime.utcnow()
            )
            db.add(record)
            saved += 1

        db.commit()
        return saved

    except Exception as e:
        db.rollback()
        return 0
    finally:
        db.close()


# ============================================
# FETCH INSIDER DATA FOR ALL WATCHLIST TICKERS
# ============================================
def fetch_all_insider_data(
    skip_existing: bool = True
) -> dict:
    """
    Fetches insider transaction data for all
    trackable tickers in the watchlist.

    Uses yfinance as primary source.
    Only fetches tickers in INSIDER_TRACKABLE_TICKERS.
    """

    watchlist    = get_active_watchlist()
    trackable    = [
        t for t in watchlist
        if t['ticker'] in INSIDER_TRACKABLE_TICKERS
    ]

    total = len(trackable)
    print(f"\n🏛️  Fetching insider data for {total} tickers...")
    print("-" * 50)

    results = {
        'updated': 0,
        'skipped': 0,
        'failed':  0,
        'significant_buying': []
    }

    db = get_db_session()

    for item in trackable:
        ticker = item['ticker']

        # Check if recently fetched (skip if < 24 hours old)
        if skip_existing:
            recent = db.query(InsiderTransaction).filter(
                InsiderTransaction.ticker == ticker,
                InsiderTransaction.fetched_at >= (
                    datetime.utcnow() - timedelta(hours=23)
                )
            ).first()

            if recent:
                results['skipped'] += 1
                continue

        print(f"   {ticker:<8}", end=" ")

        transactions = fetch_insider_data_yfinance(ticker)

        if transactions:
            saved = save_insider_transactions(ticker, transactions)
            results['updated'] += 1

            # Check for significant buying
            buys = [
                t for t in transactions
                if t['transaction_type'] == 'BUY'
                and t.get('total_value')
                and t['total_value'] >= 100_000
            ]

            if buys:
                total_bought = sum(
                    b.get('total_value', 0) for b in buys
                )
                results['significant_buying'].append({
                    'ticker':        ticker,
                    'buy_count':     len(buys),
                    'total_value':   total_bought,
                    'in_portfolio':  item['in_portfolio']
                })
                print(
                    f"✅ {len(transactions)} txns | "
                    f"🟢 ${total_bought:,.0f} bought"
                )
            else:
                print(f"✅ {len(transactions)} txns")
        else:
            results['failed'] += 1
            print("— No data")

        time.sleep(0.3)

    db.close()

    print(f"\n🏛️  Insider data complete:")
    print(f"   Updated:  {results['updated']}")
    print(f"   Skipped:  {results['skipped']}")
    print(f"   Failed:   {results['failed']}")

    if results['significant_buying']:
        print(f"\n💡 Significant insider buying detected:")
        for item in results['significant_buying']:
            port = " 💼" if item['in_portfolio'] else ""
            print(
                f"   {item['ticker']:<8}{port} "
                f"${item['total_value']:,.0f} "
                f"({item['buy_count']} transactions)"
            )

    return results


# ============================================
# GET INSIDER TRANSACTIONS FOR ONE TICKER
# ============================================
def get_insider_transactions(
    ticker: str,
    days_back: int = 90,
    limit: int = 20
) -> list:
    """
    Gets insider transactions for a ticker
    from the database.
    Used by the dashboard.
    """

    db = get_db_session()
    try:
        cutoff = datetime.utcnow() - timedelta(days=days_back)

        records = db.query(InsiderTransaction).filter(
            InsiderTransaction.ticker == ticker,
            InsiderTransaction.transaction_date >= cutoff
        ).order_by(
            InsiderTransaction.transaction_date.desc()
        ).limit(limit).all()

        return [
            {
                'ticker':           r.ticker,
                'insider_name':     r.insider_name,
                'insider_title':    r.insider_title,
                'transaction_type': r.transaction_type,
                'shares':           r.shares,
                'price_per_share':  r.price_per_share,
                'total_value':      r.total_value,
                'transaction_date': r.transaction_date,
                'filing_date':      r.filing_date,
            }
            for r in records
        ]
    finally:
        db.close()


# ============================================
# GET INSIDER SUMMARY FOR ONE TICKER
# ============================================
def get_insider_summary(ticker: str, days_back: int = 90) -> dict:
    """
    Returns a summary of insider activity.
    Used to display the net signal in dashboard.
    """

    transactions = get_insider_transactions(
        ticker, days_back=days_back
    )

    if not transactions:
        return {
            'ticker':        ticker,
            'has_data':      False,
            'signal':        'NO DATA',
            'total_bought':  0,
            'total_sold':    0,
            'buy_count':     0,
            'sell_count':    0,
            'transactions':  [],
        }

    buys  = [t for t in transactions if t['transaction_type'] == 'BUY']
    sells = [t for t in transactions if t['transaction_type'] == 'SELL']

    total_bought = sum(
        t.get('total_value', 0) or 0 for t in buys
    )
    total_sold   = sum(
        t.get('total_value', 0) or 0 for t in sells
    )

    # Determine net signal
    if total_bought > 0 and total_sold == 0:
        signal = 'ACCUMULATING'
    elif total_bought > total_sold * 2:
        signal = 'NET BUYING'
    elif total_sold > total_bought * 2:
        signal = 'NET SELLING'
    elif total_bought > 0 and total_sold > 0:
        signal = 'MIXED'
    elif total_sold > 0 and total_bought == 0:
        signal = 'SELLING'
    else:
        signal = 'NO ACTIVITY'

    return {
        'ticker':       ticker,
        'has_data':     True,
        'signal':       signal,
        'total_bought': total_bought,
        'total_sold':   total_sold,
        'buy_count':    len(buys),
        'sell_count':   len(sells),
        'transactions': transactions,
    }


# ============================================
# CHECK FOR INSIDER BUY ALERTS
# ============================================
def check_insider_alerts(watchlist: list) -> list:
    """
    Checks for significant recent insider buying
    and generates alerts.

    Only alerts on BUY transactions >= $100K
    Filed within the last 3 days.
    """

    from app.data.database import Alert

    alerts_made = []
    cutoff      = datetime.utcnow() - timedelta(days=3)
    db          = get_db_session()

    try:
        portfolio_set = set(
            t['ticker'] for t in watchlist if t['in_portfolio']
        )
        watchlist_ids = {
            t['ticker']: t['id'] for t in watchlist
        }

        # Find significant recent buys
        recent_buys = db.query(InsiderTransaction).filter(
            InsiderTransaction.transaction_type == 'BUY',
            InsiderTransaction.filing_date >= cutoff,
            InsiderTransaction.total_value >= 100_000
        ).all()

        # Group by ticker
        by_ticker = {}
        for tx in recent_buys:
            if tx.ticker not in by_ticker:
                by_ticker[tx.ticker] = []
            by_ticker[tx.ticker].append(tx)

        for ticker, txs in by_ticker.items():
            # Check cooldown
            existing_alert = db.query(Alert).filter(
                Alert.ticker == ticker,
                Alert.alert_type == 'insider_buying',
                Alert.created_at >= (
                    datetime.utcnow() - timedelta(hours=72)
                )
            ).first()

            if existing_alert:
                continue

            total_val  = sum(t.total_value or 0 for t in txs)
            is_port    = ticker in portfolio_set
            wl_id      = watchlist_ids.get(ticker)
            port_tag   = " [PORTFOLIO]" if is_port else ""
            priority   = 'HIGH' if is_port else 'MEDIUM'

            title = (
                f"🏛️ {ticker}{port_tag}: "
                f"Insider buying ${total_val:,.0f} "
                f"({len(txs)} transaction(s))"
            )

            lines = [
                f"Insider Buying Alert",
                f"Ticker:      {ticker}{port_tag}",
                f"Total value: ${total_val:,.0f}",
                f"Transactions: {len(txs)}",
                f"",
                f"Recent transactions:",
            ]

            for tx in txs[:3]:
                name  = tx.insider_name or 'Unknown'
                title_txt = tx.insider_title or ''
                val   = tx.total_value or 0
                d_str = (
                    tx.transaction_date.strftime('%Y-%m-%d')
                    if tx.transaction_date else '—'
                )
                lines.append(
                    f"  {name} ({title_txt})"
                    f" bought ${val:,.0f} on {d_str}"
                )

            lines.append(
                f"\nNote: Insider buying can signal "
                f"management confidence in the business."
            )

            message = "\n".join(lines)

            alert = Alert(
                ticker=ticker,
                alert_type='insider_buying',
                priority=priority,
                title=title,
                message=message,
                is_sent=False,
                is_read=False,
                watchlist_id=wl_id
            )
            db.add(alert)
            db.flush()
            alerts_made.append(alert)

            print(
                f"   🏛️ [{priority}] {ticker}: "
                f"Insider buying ${total_val:,.0f}"
            )

        db.commit()

    except Exception as e:
        db.rollback()
        print(f"   ⚠️  Insider alert error: {e}")
    finally:
        db.close()

    return alerts_made