# app/news/news_fetcher.py
# Fetches news articles from NewsAPI for specific tickers
# Only fetches when a significant price move is detected
# Stores results in the database

import requests
from datetime import datetime, timedelta
import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
)

import config
from app.data.database import get_db_session, NewsItem


# ============================================
# TICKER TO COMPANY NAME MAPPING
# NewsAPI searches by company name work better
# than ticker symbols alone
# ============================================
# ============================================
# TICKER SEARCH CONFIG
# Each ticker has:
# - company: primary search term (specific enough)
# - keywords: additional terms to include
# - exclude: terms that indicate false matches
# ============================================
TICKER_SEARCH_CONFIG = {
    'COIN': {
        'company':  'Coinbase',
        'keywords': ['Coinbase exchange', 'Coinbase stock', 'COIN earnings'],
        'exclude':  ['bitcoin coin', 'meme coin', 'altcoin', 'Oura']
    },
    'RIOT': {
        'company':  'Riot Platforms',
        'keywords': ['Riot Platforms bitcoin', 'RIOT mining'],
        'exclude':  ['riot police', 'riot act', 'riot games']
    },
    'CRCL': {
        'company':  'Circle Internet',
        'keywords': ['Circle stablecoin', 'USDC Circle', 'Circle IPO'],
        'exclude':  ['circle k', 'full circle', 'circle of life']
    },
    'MSTR': {
        'company':  'MicroStrategy',
        'keywords': ['MicroStrategy bitcoin', 'Michael Saylor'],
        'exclude':  []
    },
    'HOOD': {
        'company':  'Robinhood Markets',
        'keywords': ['Robinhood stock', 'Robinhood trading app'],
        'exclude':  ['robin hood movie', 'robin hood legend']
    },
    'IBIT': {
        'company':  'iShares Bitcoin ETF',
        'keywords': ['Bitcoin ETF BlackRock', 'IBIT inflows'],
        'exclude':  []
    },
    'RKLB': {
        'company':  'Rocket Lab',
        'keywords': ['Rocket Lab launch', 'Rocket Lab space'],
        'exclude':  []
    },
    'ASTS': {
        'company':  'AST SpaceMobile',
        'keywords': ['AST SpaceMobile satellite', 'BlueBird satellite'],
        'exclude':  []
    },
    'LUNR': {
        'company':  'Intuitive Machines',
        'keywords': ['Intuitive Machines lunar', 'LUNR moon'],
        'exclude':  []
    },
    'ACHR': {
        'company':  'Archer Aviation',
        'keywords': ['Archer Aviation eVTOL', 'Archer air taxi'],
        'exclude':  []
    },
    'NBIS': {
        'company':  'Nebius Group',
        'keywords': ['Nebius AI cloud'],
        'exclude':  []
    },
    'ALAB': {
        'company':  'Astera Labs',
        'keywords': ['Astera Labs connectivity', 'Astera Labs AI'],
        'exclude':  []
    },
    'CRWV': {
        'company':  'CoreWeave',
        'keywords': ['CoreWeave AI cloud', 'CoreWeave GPU'],
        'exclude':  []
    },
    'IREN': {
        'company':  'Iris Energy',
        'keywords': ['Iris Energy bitcoin', 'Iris Energy AI compute'],
        'exclude':  []
    },
    'APLD': {
        'company':  'Applied Digital',
        'keywords': ['Applied Digital AI', 'Applied Digital data center'],
        'exclude':  []
    },
    'OKLO': {
        'company':  'Oklo nuclear',
        'keywords': ['Oklo reactor', 'Oklo microreactor'],
        'exclude':  []
    },
    'CEG': {
        'company':  'Constellation Energy',
        'keywords': ['Constellation Energy nuclear', 'Constellation Energy AI'],
        'exclude':  []
    },
    'BE': {
        'company':  'Bloom Energy',
        'keywords': ['Bloom Energy fuel cell', 'Bloom Energy stock'],
        'exclude':  []
    },
    'VRT': {
        'company':  'Vertiv Holdings',
        'keywords': ['Vertiv data center', 'Vertiv power'],
        'exclude':  []
    },
    'UUUU': {
        'company':  'Energy Fuels uranium',
        'keywords': ['Energy Fuels mining', 'uranium stock'],
        'exclude':  []
    },
    'MP': {
        'company':  'MP Materials',
        'keywords': ['MP Materials rare earth', 'MP Materials magnets'],
        'exclude':  ['member of parliament', 'mp3']
    },
    'USAR': {
        'company':  'US Critical Minerals',
        'keywords': ['critical minerals mining', 'rare earth USA'],
        'exclude':  []
    },
    'MRVL': {
        'company':  'Marvell Technology',
        'keywords': ['Marvell semiconductor', 'Marvell AI chip'],
        'exclude':  ['Marvel comics', 'Marvel movie', 'Marvel Studios']
    },
    'POET': {
        'company':  'POET Technologies',
        'keywords': ['POET optical', 'POET photonics'],
        'exclude':  ['poet laureate', 'poet writer']
    },
    'LITE': {
        'company':  'Lumentum',
        'keywords': ['Lumentum optical', 'Lumentum laser'],
        'exclude':  []
    },
    'AAOI': {
        'company':  'Applied Optoelectronics',
        'keywords': ['Applied Optoelectronics fiber', 'AAOI earnings'],
        'exclude':  []
    },
    'COHR': {
        'company':  'Coherent Corp',
        'keywords': ['Coherent photonics', 'Coherent laser'],
        'exclude':  ['coherent strategy', 'coherent policy']
    },
    'NVDA': {
        'company':  'Nvidia',
        'keywords': ['Nvidia GPU', 'Nvidia AI chip', 'Nvidia earnings'],
        'exclude':  []
    },
    'AMD': {
        'company':  'AMD semiconductor',
        'keywords': ['Advanced Micro Devices', 'AMD GPU', 'AMD earnings'],
        'exclude':  ['AMD disease', 'age macular degeneration']
    },
    'GOOG': {
        'company':  'Google Alphabet',
        'keywords': ['Alphabet earnings', 'Google AI', 'Google cloud'],
        'exclude':  []
    },
    'MU': {
        'company':  'Micron Technology',
        'keywords': ['Micron memory', 'Micron HBM', 'Micron earnings'],
        'exclude':  []
    },
    'SOXL': {
        'company':  'semiconductor ETF',
        'keywords': ['SOXL semiconductor', 'chip sector ETF'],
        'exclude':  []
    },
    'LRCX': {
        'company':  'Lam Research',
        'keywords': ['Lam Research semiconductor', 'Lam Research earnings'],
        'exclude':  []
    },
    'ASML': {
        'company':  'ASML',
        'keywords': ['ASML EUV', 'ASML lithography', 'ASML earnings'],
        'exclude':  []
    },
    'AMAT': {
        'company':  'Applied Materials',
        'keywords': ['Applied Materials semiconductor', 'AMAT earnings'],
        'exclude':  []
    },
    'CEVA': {
        'company':  'CEVA semiconductor',
        'keywords': ['CEVA IP licensing', 'CEVA chip'],
        'exclude':  ['ceva logistics', 'ceva pharma']
    },
    'TER': {
        'company':  'Teradyne',
        'keywords': ['Teradyne test equipment', 'Teradyne robotics'],
        'exclude':  []
    },
    'AVGO': {
        'company':  'Broadcom',
        'keywords': ['Broadcom chip', 'Broadcom AI', 'Broadcom earnings'],
        'exclude':  []
    },
    'CDNS': {
        'company':  'Cadence Design Systems',
        'keywords': ['Cadence EDA', 'Cadence software'],
        'exclude':  []
    },
    'SNPS': {
        'company':  'Synopsys',
        'keywords': ['Synopsys EDA', 'Synopsys software'],
        'exclude':  []
    },
    'ARM': {
        'company':  'ARM Holdings',
        'keywords': ['ARM chip architecture', 'ARM IPO', 'ARM earnings'],
        'exclude':  ['arm wrestling', 'arm muscle', 'arm injury']
    },
    'PLTR': {
        'company':  'Palantir',
        'keywords': ['Palantir AI', 'Palantir government', 'Palantir earnings'],
        'exclude':  []
    },
    'SOUN': {
        'company':  'SoundHound AI',
        'keywords': ['SoundHound voice AI', 'SoundHound earnings'],
        'exclude':  []
    },
    'PATH': {
        'company':  'UiPath',
        'keywords': ['UiPath automation', 'UiPath RPA', 'UiPath earnings'],
        'exclude':  ['file path', 'career path']
    },
    'APP': {
        'company':  'AppLovin',
        'keywords': ['AppLovin advertising', 'AppLovin AI', 'AppLovin earnings'],
        'exclude':  ['mobile app', 'app store', 'application']
    },
    'NTAP': {
        'company':  'NetApp',
        'keywords': ['NetApp storage', 'NetApp cloud', 'NetApp earnings'],
        'exclude':  []
    },
    'DELL': {
        'company':  'Dell Technologies',
        'keywords': ['Dell AI server', 'Dell earnings'],
        'exclude':  ['dell curry']
    },
    'SNOW': {
        'company':  'Snowflake data',
        'keywords': ['Snowflake cloud database', 'Snowflake earnings'],
        'exclude':  ['snowflake weather', 'snow storm', 'blizzard']
    },
    'ANET': {
        'company':  'Arista Networks',
        'keywords': ['Arista networking', 'Arista data center'],
        'exclude':  []
    },
    'CRWD': {
        'company':  'CrowdStrike',
        'keywords': ['CrowdStrike cybersecurity', 'CrowdStrike earnings'],
        'exclude':  []
    },
    'PANW': {
        'company':  'Palo Alto Networks',
        'keywords': ['Palo Alto cybersecurity', 'Palo Alto earnings'],
        'exclude':  []
    },
    'NET': {
        'company':  'Cloudflare',
        'keywords': ['Cloudflare security', 'Cloudflare earnings'],
        'exclude':  ['fishing net', 'basketball net', 'hair net']
    },
    'UNH': {
        'company':  'UnitedHealth Group',
        'keywords': ['UnitedHealth insurance', 'UNH earnings'],
        'exclude':  []
    },
    'NVO': {
        'company':  'Novo Nordisk',
        'keywords': ['Novo Nordisk ozempic', 'GLP-1 Novo', 'Wegovy'],
        'exclude':  []
    },
    'MRK': {
        'company':  'Merck pharmaceutical',
        'keywords': ['Merck drug', 'Merck earnings', 'Keytruda'],
        'exclude':  ['merck kgaa']
    },
    'HIMS': {
        'company':  'Hims Hers Health',
        'keywords': ['Hims telehealth', 'Hims GLP-1'],
        'exclude':  []
    },
    'ISRG': {
        'company':  'Intuitive Surgical',
        'keywords': ['Intuitive Surgical robot', 'Da Vinci surgery'],
        'exclude':  []
    },
    'TEM': {
        'company':  'Tempus AI',
        'keywords': ['Tempus AI genomics', 'Tempus precision medicine'],
        'exclude':  ['tempus fugit', 'tempus weather']
    },
    'XOM': {
        'company':  'ExxonMobil',
        'keywords': ['Exxon oil', 'ExxonMobil earnings'],
        'exclude':  []
    },
    'JPM': {
        'company':  'JPMorgan Chase',
        'keywords': ['JPMorgan bank', 'JPMorgan earnings', 'Jamie Dimon'],
        'exclude':  []
    },
    'WMT': {
        'company':  'Walmart',
        'keywords': ['Walmart retail', 'Walmart earnings'],
        'exclude':  []
    },
    'NEM': {
        'company':  'Newmont gold mining',
        'keywords': ['Newmont gold', 'Newmont earnings'],
        'exclude':  ['nemo movie', 'nemo fish']
    },
    'MELI': {
        'company':  'MercadoLibre',
        'keywords': ['MercadoLibre ecommerce', 'Mercado Pago'],
        'exclude':  []
    },
    'V': {
        'company':  'Visa payments',
        'keywords': ['Visa credit card', 'Visa earnings', 'Visa stock'],
        'exclude':  ['visa immigration', 'travel visa', 'student visa']
    },
    'SOFI': {
        'company':  'SoFi Technologies',
        'keywords': ['SoFi bank', 'SoFi lending', 'SoFi earnings'],
        'exclude':  ['sofi stadium']
    },
    'OUST': {
        'company':  'Ouster lidar',
        'keywords': ['Ouster sensor', 'Ouster autonomous'],
        'exclude':  ['oust politician', 'oust leader']
    },
    'SYM': {
        'company':  'Symbotic robotics',
        'keywords': ['Symbotic warehouse', 'Symbotic automation'],
        'exclude':  ['symbol', 'symbolic']
    },
    'MSFT': {
        'company':  'Microsoft',
        'keywords': ['Microsoft AI', 'Microsoft cloud', 'Microsoft earnings'],
        'exclude':  []
    },
    'ONDS': {
        'company':  'Ondas Holdings',
        'keywords': ['Ondas drone', 'Ondas railroad'],
        'exclude':  []
    },
    'IONQ': {
        'company':  'IonQ quantum',
        'keywords': ['IonQ quantum computer', 'IonQ earnings'],
        'exclude':  []
    },
    'TSLA': {
        'company':  'Tesla',
        'keywords': ['Tesla EV', 'Tesla earnings', 'Tesla autopilot', 'Elon Musk Tesla'],
        'exclude':  []
    },
    'STRC': {
        'company':  'Short Duration High Yield Credit Stretch',
        'keywords': ['Strategy Inc'],
        'exclude':  []
    },
    'SPCX': {
        'company':  'space ETF',
        'keywords': ['space industry ETF', 'space stock'],
        'exclude':  []
    },
    'NASA': {
        'company':  'Momentus space',
        'keywords': ['Momentus satellite', 'Momentus in-space'],
        'exclude':  ['NASA agency', 'NASA mission']
    },
    'BULL': {
        'company':  'Webull',
        'keywords': ['Webull stocks', 'Webull trading'],
        'exclude':  ['bull market', 'bull run general']
    },
}

# Keep backward compatibility
TICKER_TO_COMPANY = {
    k: v['company']
    for k, v in TICKER_SEARCH_CONFIG.items()
}


# ============================================
# FETCH NEWS FOR A SINGLE TICKER
# ============================================
def fetch_news_for_ticker(
    ticker: str,
    hours_back: int = 24,
    max_articles: int = 5
) -> list:
    """
    Fetches recent news articles for a ticker from NewsAPI.
    Uses specific search queries to reduce false matches.
    Filters results to ensure relevance.

    Returns a list of article dictionaries.
    Returns empty list if no relevant news found.
    """

    api_key = config.NEWS_API_KEY
    if not api_key or api_key == 'your_newsapi_key_here':
        return []

    # Smart hours_back for weekends/Mondays
    from datetime import datetime
    today   = datetime.utcnow()
    weekday = today.weekday()  # 0=Monday, 6=Sunday
    if hours_back == 24:
        if weekday == 0:    # Monday — look back over weekend
            hours_back = 72
        elif weekday == 6:  # Sunday
            hours_back = 48

    # Get search config for this ticker
    search_cfg   = TICKER_SEARCH_CONFIG.get(ticker, {})
    company_name = search_cfg.get('company', ticker)
    exclude_terms = search_cfg.get('exclude', [])

    # Build a specific search query
    # Use company name in quotes for exact match
    query = f'"{company_name}"'

    # Calculate time window
    from_time = (
        datetime.utcnow() - timedelta(hours=hours_back)
    ).strftime('%Y-%m-%dT%H:%M:%S')

    try:
        response = requests.get(
            'https://newsapi.org/v2/everything',
            params={
                'q':        query,
                'from':     from_time,
                'sortBy':   'relevancy',
                'language': 'en',
                'pageSize': max_articles * 3,  # Fetch more then filter
                'apiKey':   api_key,
            },
            timeout=10
        )

        if response.status_code != 200:
            return []

        data = response.json()
        if data.get('status') != 'ok':
            return []

        articles = data.get('articles', [])
        clean_articles = []

        for article in articles:
            title       = article.get('title', '')
            description = article.get('description', '') or ''

            # Skip removed articles
            if not title or title == '[Removed]':
                continue

            combined = (title + ' ' + description).lower()

            # Check company name appears in content
            company_lower = company_name.lower()
            if company_lower not in combined:
                continue

            # Check exclusion terms — skip if found
            excluded = False
            for term in exclude_terms:
                if term.lower() in combined:
                    excluded = True
                    break
            if excluded:
                continue

            clean_articles.append({
                'title':        title,
                'description':  description,
                'url':          article.get('url', ''),
                'source':       article.get('source', {}).get('name', ''),
                'published_at': article.get('publishedAt', ''),
            })

            # Stop once we have enough clean articles
            if len(clean_articles) >= max_articles:
                break

        return clean_articles

    except requests.exceptions.Timeout:
        return []
    except Exception:
        return []


# ============================================
# SAVE NEWS TO DATABASE
# ============================================
def save_news_to_db(ticker: str, articles: list) -> int:
    """
    Saves fetched news articles to the database.
    Skips duplicates based on title.
    Returns number of new articles saved.
    """

    if not articles:
        return 0

    db = get_db_session()
    saved = 0

    try:
        for article in articles:
            # Check if already exists
            existing = db.query(NewsItem).filter(
                NewsItem.ticker == ticker,
                NewsItem.title == article['title']
            ).first()

            if existing:
                continue

            # Parse published date
            pub_date = None
            if article.get('published_at'):
                try:
                    pub_date = datetime.strptime(
                        article['published_at'],
                        '%Y-%m-%dT%H:%M:%SZ'
                    )
                except Exception:
                    pass

            news_item = NewsItem(
                ticker=ticker,
                title=article['title'],
                description=article['description'],
                url=article['url'],
                source=article['source'],
                published_at=pub_date
            )
            db.add(news_item)
            saved += 1

        db.commit()
        return saved

    except Exception as e:
        db.rollback()
        return 0
    finally:
        db.close()


# ============================================
# FETCH AND SAVE NEWS FOR MULTIPLE TICKERS
# ============================================
def fetch_news_for_movers(
    tickers: list,
    hours_back: int = 24
) -> dict:
    """
    Fetches news for a list of tickers that moved significantly.
    Called by the alert engine after detecting price movements.

    Returns dict of ticker -> list of articles.
    """

    import time

    results = {}

    for ticker in tickers:
        articles = fetch_news_for_ticker(
            ticker, hours_back=hours_back
        )
        results[ticker] = articles

        if articles:
            save_news_to_db(ticker, articles)

        # Small delay to respect NewsAPI rate limits
        time.sleep(0.5)

    return results


# ============================================
# GET RECENT NEWS FROM DATABASE
# ============================================
def get_recent_news(
    ticker: str,
    hours: int = 48
) -> list:
    """
    Gets recent news for a ticker from the database.
    Used by dashboard to display news feed.
    """

    db = get_db_session()
    try:
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        items = db.query(NewsItem).filter(
            NewsItem.ticker == ticker,
            NewsItem.fetched_at >= cutoff
        ).order_by(NewsItem.fetched_at.desc()).limit(10).all()

        return [
            {
                'title':        item.title,
                'description':  item.description,
                'url':          item.url,
                'source':       item.source,
                'published_at': item.published_at,
                'fetched_at':   item.fetched_at,
            }
            for item in items
        ]
    finally:
        db.close()