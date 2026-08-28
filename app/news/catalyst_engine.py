# app/news/catalyst_engine.py
# Sends fetched news to Gemini for interpretation
# Classifies catalyst and explains price movement
#
# STRICT RULES:
# 1. Only interpret news that is explicitly provided
# 2. If no news found → say "No confirmed catalyst found"
# 3. Never invent catalysts
# 4. Always distinguish facts from AI interpretation
# 5. Always show confidence level

import sys
import os
from datetime import datetime, timedelta

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
)

import config
from app.data.database import get_db_session, CatalystAnalysis
from app.news.news_fetcher import fetch_news_for_ticker, save_news_to_db


# ============================================
# CLASSIFICATION OPTIONS
# ============================================
CLASSIFICATIONS = [
    'COMPANY_SPECIFIC',   # News directly about this company
    'SECTOR_WIDE',        # Affects the whole sector
    'MARKET_WIDE',        # Broad market move
    'MACRO',              # Macro economic event
    'TECHNICAL',          # No clear fundamental catalyst
    'UNKNOWN',            # Cannot determine
]

SENTIMENTS = ['POSITIVE', 'NEGATIVE', 'NEUTRAL', 'MIXED']


# ============================================
# CALL GEMINI API
# ============================================
def call_gemini(prompt: str, use_pro: bool = False) -> str:
    """
    Sends a prompt to Gemini and returns the response text.
    """

    api_key = config.GEMINI_API_KEY
    if not api_key or api_key == 'your_gemini_key_here':
        print("   ⚠️  GEMINI_API_KEY not configured")
        return ""

    try:
        from google import genai
        client   = genai.Client(api_key=api_key)


        model_name = (
            config.GEMINI_PRO_MODEL
            if use_pro
            else config.GEMINI_FLASH_MODEL
        )
        response = client.models.generate_content(
            model=model_name,
            contents=prompt
        )

        print(f"   🤖 Calling Gemini ({model_name})...")



        if response and response.text:
            print(f"   ✅ Gemini responded ({len(response.text)} chars)")
            return response.text.strip()
        else:
            print("   ⚠️  Gemini returned empty response")
            return call_groq_fallback(prompt)

    except Exception as e:
        print(f"   ⚠️  Gemini error: {e}")
        print(f"   🔄 Trying Groq fallback...")
        return call_groq_fallback(prompt)


# ============================================
# GROQ FALLBACK
# ============================================
def call_groq_fallback(prompt: str) -> str:
    """
    Falls back to Groq/Llama if Gemini fails.
    """

    api_key = config.GROQ_API_KEY
    if not api_key or api_key == 'your_groq_key_here':
        print("   ⚠️  GROQ_API_KEY not configured — no fallback available")
        return ""

    try:
        from groq import Groq
        print("   🤖 Calling Groq (Llama fallback)...")
        client   = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model=config.GROQ_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=500,
            temperature=0.2,
        )
        result = response.choices[0].message.content.strip()
        print(f"   ✅ Groq responded ({len(result)} chars)")
        return result

    except Exception as e:
        print(f"   ⚠️  Groq error: {e}")
        return ""


# ============================================
# BUILD THE ANALYSIS PROMPT
# ============================================
def build_catalyst_prompt(
    ticker: str,
    company_name: str,
    price_change_pct: float,
    articles: list
) -> str:
    """
    Builds a structured prompt for Gemini.
    Includes strict guardrails against hallucination.
    """

    direction = "UP" if price_change_pct >= 0 else "DOWN"
    abs_change = abs(price_change_pct)

    # Format articles for the prompt
    articles_text = ""
    for i, article in enumerate(articles[:5], 1):
        articles_text += (
            f"\nARTICLE {i}:\n"
            f"Source: {article.get('source', 'Unknown')}\n"
            f"Title: {article['title']}\n"
            f"Description: {article.get('description', 'No description')}\n"
        )

    prompt = f"""You are a financial news analyst assistant.

TASK: Analyze why {ticker} ({company_name}) moved {direction} {abs_change:.1f}% today.

STRICT RULES YOU MUST FOLLOW:
1. You may ONLY use information from the articles provided below
2. If the articles do not explain the move, say "No confirmed catalyst found in provided news"
3. NEVER invent or guess catalysts not supported by the articles
4. NEVER hallucinate company names, earnings figures, or events
5. Always indicate your confidence level honestly
6. Clearly distinguish between confirmed facts and your interpretation

NEWS ARTICLES PROVIDED:
{articles_text if articles_text else "NO NEWS ARTICLES FOUND"}

RESPOND IN EXACTLY THIS FORMAT:

CATALYST_SUMMARY: [1-2 sentences explaining the most likely reason for the move, based ONLY on provided articles. If no articles provided or articles don't explain move, write "No confirmed catalyst found in provided news."]

CLASSIFICATION: [Choose ONE: COMPANY_SPECIFIC / SECTOR_WIDE / MARKET_WIDE / MACRO / TECHNICAL / UNKNOWN]

CONFIDENCE: [Number 0-100. Be conservative. Only high confidence if articles directly explain the move.]

SENTIMENT: [Choose ONE: POSITIVE / NEGATIVE / NEUTRAL / MIXED]

KEY_FACTS: [Bullet points of ONLY verified facts from the articles. If no articles, write "None available."]

SOURCES: [List the source names used, comma separated. If none, write "None."]"""

    return prompt


# ============================================
# PARSE GEMINI RESPONSE
# ============================================
def parse_gemini_response(response_text: str) -> dict:
    """
    Parses Gemini's structured response into a dictionary.
    Handles malformed responses gracefully.
    """

    result = {
        'catalyst_summary': 'No confirmed catalyst found.',
        'classification':   'UNKNOWN',
        'confidence':       0,
        'sentiment':        'NEUTRAL',
        'key_facts':        '',
        'sources':          '',
    }

    if not response_text:
        return result

    lines = response_text.split('\n')

    for line in lines:
        line = line.strip()

        if line.startswith('CATALYST_SUMMARY:'):
            result['catalyst_summary'] = (
                line.replace('CATALYST_SUMMARY:', '').strip()
            )

        elif line.startswith('CLASSIFICATION:'):
            val = line.replace('CLASSIFICATION:', '').strip().upper()
            if val in CLASSIFICATIONS:
                result['classification'] = val
            else:
                result['classification'] = 'UNKNOWN'

        elif line.startswith('CONFIDENCE:'):
            try:
                val = int(
                    line.replace('CONFIDENCE:', '').strip()
                       .replace('%', '')
                )
                result['confidence'] = max(0, min(100, val))
            except ValueError:
                result['confidence'] = 0

        elif line.startswith('SENTIMENT:'):
            val = line.replace('SENTIMENT:', '').strip().upper()
            if val in SENTIMENTS:
                result['sentiment'] = val

        elif line.startswith('KEY_FACTS:'):
            result['key_facts'] = (
                line.replace('KEY_FACTS:', '').strip()
            )

        elif line.startswith('SOURCES:'):
            result['sources'] = (
                line.replace('SOURCES:', '').strip()
            )

    return result


# ============================================
# MAIN: ANALYZE CATALYST FOR ONE TICKER
# ============================================
def analyze_catalyst(
    ticker: str,
    price_change_pct: float,
    hours_back: int = 24
) -> dict:
    """
    Full pipeline for one ticker:
    1. Fetch news from NewsAPI
    2. Send to Gemini for interpretation
    3. Parse and store result
    4. Return structured analysis

    This is the main function called by the alert engine.
    """

    from app.news.news_fetcher import TICKER_TO_COMPANY

    company_name = TICKER_TO_COMPANY.get(ticker, ticker)

    # ---- Step 1: Fetch news ----
    articles = fetch_news_for_ticker(
        ticker, hours_back=hours_back, max_articles=5
    )

    # Save to database
    if articles:
        save_news_to_db(ticker, articles)

    news_count = len(articles)

    # ---- Step 2: Build prompt and call Gemini ----
    if not config.GEMINI_API_KEY or (
        config.GEMINI_API_KEY == 'your_gemini_key_here'
    ):
        # No API key configured
        return {
            'ticker':           ticker,
            'catalyst_summary': 'LLM not configured.',
            'classification':   'UNKNOWN',
            'confidence':       0,
            'sentiment':        'NEUTRAL',
            'news_count':       news_count,
            'sources':          '',
            'no_news_found':    news_count == 0,
            'error':            'GEMINI_API_KEY not set'
        }

    prompt   = build_catalyst_prompt(
        ticker, company_name, price_change_pct, articles
    )
    response = call_gemini(prompt, use_pro=False)

    # ---- Step 3: Parse response ----
    if not response:
        parsed = {
            'catalyst_summary': 'Analysis unavailable — LLM did not respond.',
            'classification':   'UNKNOWN',
            'confidence':       0,
            'sentiment':        'NEUTRAL',
            'key_facts':        '',
            'sources':          '',
        }
    else:
        parsed = parse_gemini_response(response)

    # ---- Step 4: Store in database ----
    db = get_db_session()
    try:
        analysis = CatalystAnalysis(
            ticker=ticker,
            analysis_date=datetime.utcnow(),
            price_change_pct=price_change_pct,
            catalyst_summary=parsed['catalyst_summary'],
            classification=parsed['classification'],
            confidence=parsed['confidence'],
            sentiment=parsed['sentiment'],
            news_count=news_count,
            sources_used=parsed.get('sources', ''),
            raw_llm_response=response,
            model_used=config.GEMINI_FLASH_MODEL,
            no_news_found=(news_count == 0)
        )
        db.add(analysis)
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()

    # ---- Step 5: Return result ----
    return {
        'ticker':           ticker,
        'price_change_pct': price_change_pct,
        'catalyst_summary': parsed['catalyst_summary'],
        'classification':   parsed['classification'],
        'confidence':       parsed['confidence'],
        'sentiment':        parsed['sentiment'],
        'key_facts':        parsed.get('key_facts', ''),
        'sources':          parsed.get('sources', ''),
        'news_count':       news_count,
        'no_news_found':    (news_count == 0),
        'articles':         articles,
    }


# ============================================
# GET LATEST CATALYST FOR A TICKER
# ============================================
def get_latest_catalyst(ticker: str) -> dict:
    """
    Gets the most recent catalyst analysis for a ticker
    from the database. Used by the dashboard.
    """

    db = get_db_session()
    try:
        analysis = db.query(CatalystAnalysis).filter(
            CatalystAnalysis.ticker == ticker
        ).order_by(
            CatalystAnalysis.analysis_date.desc()
        ).first()

        if not analysis:
            return None

        return {
            'ticker':           analysis.ticker,
            'analysis_date':    analysis.analysis_date,
            'price_change_pct': analysis.price_change_pct,
            'catalyst_summary': analysis.catalyst_summary,
            'classification':   analysis.classification,
            'confidence':       analysis.confidence,
            'sentiment':        analysis.sentiment,
            'news_count':       analysis.news_count,
            'sources':          analysis.sources_used,
            'no_news_found':    analysis.no_news_found,
        }
    finally:
        db.close()


# ============================================
# FORMAT CATALYST FOR NOTIFICATION
# ============================================
def format_catalyst_for_notification(analysis: dict) -> str:
    """
    Formats catalyst analysis into a clean string
    suitable for NTFY notification message.
    """

    if not analysis:
        return ""

    classification = analysis.get('classification', 'UNKNOWN')
    summary        = analysis.get('catalyst_summary', '')
    confidence     = analysis.get('confidence', 0)
    sources        = analysis.get('sources', '')
    news_count     = analysis.get('news_count', 0)

    if analysis.get('no_news_found') or not summary:
        return "\nCatalyst: No confirmed news catalyst found."

    lines = [
        f"\n--- CATALYST ANALYSIS ---",
        f"Summary: {summary}",
        f"Classification: {classification.replace('_', ' ')}",
        f"Confidence: {confidence}%",
    ]

    if sources and sources != 'None.':
        lines.append(f"Sources: {sources}")

    lines.append(
        f"Note: AI interpretation of {news_count} article(s). "
        f"Verify before acting."
    )

    return "\n".join(lines)