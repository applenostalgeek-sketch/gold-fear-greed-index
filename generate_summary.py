#!/usr/bin/env python3
"""Generate AI market context using Claude Sonnet 5 with web search.

Called daily after the 4 index calculations. Produces a 2-3 sentence
context naming this week's market catalysts, grounded in the component
data (RSI, VIX, DXY, yields, etc.) plus up to 3 web searches.
Falls back to a template if the API is unavailable.
"""

import json
import os
import time
from datetime import datetime, timezone, timedelta


# Output cap for the context call. Headroom, not a target — only generated
# tokens are billed, so raising it costs nothing on the runs that already fit.
# It applies per internal iteration of the web-search loop, NOT to the whole
# turn: runs routinely report 8000+ output tokens in total and still finish on
# end_turn. Observed over 20 days: 3303, 4056, 4704, 4733, 5960, 8162, 8882 —
# and on 2026-09-17 a single iteration blew past 4000, the response was cut
# before it could write SUMMARY:, and the site published the canned fallback
# with no tweet. 16000 is the documented default for a non-streamed request.
# Sonnet 5 also runs adaptive thinking by default, and those tokens are billed
# and counted here even though their text is never returned, which is why the
# visible answer (~165 tokens) is a small fraction of what a run reports.
MAX_TOKENS = 16000

# Pause before the single retry of a failed call. The 2026-10-13 failure was a
# web search rate limit; a retry in the same second would most likely meet it again.
RETRY_DELAY = 30

COMPONENT_NAMES = {
    'Gold': {
        'gld_price': 'GLD Price',
        'momentum': 'Momentum',
        'gold_vs_spy': 'Gold vs SPY',
        'dollar_index': 'Dollar Index',
        'real_rates': 'Real Rates',
        'vix': 'VIX',
    },
    'Stocks': {
        'price_strength': 'Price Strength',
        'vix': 'VIX',
        'momentum': 'Momentum',
        'market_participation': 'Breadth',
        'junk_bonds': 'Credit Spread',
        'safe_haven': 'Safe Haven',
        'sector_rotation': 'Sector Rotation',
    },
    'Crypto': {
        'context': 'BTC Price',
        'momentum': 'Momentum',
        'dominance': 'BTC Dominance',
        'volume': 'Volume',
        'volatility': 'Volatility',
    },
    'Bonds': {
        'yield_curve': 'Yield Curve',
        'duration_risk': 'Duration Risk',
        'credit_quality': 'Credit Quality',
        'real_rates': 'Real Rates',
        'bond_volatility': 'Bond Volatility',
        'equity_vs_bonds': 'Equity vs Bonds',
    },
}


# Le run de ~07:00 UTC du jour D publie la CLOTURE DE D-1 : l'entree datee D
# porte la seance de la veille (verifie le 6 sep 2026 — l'entree du samedi
# valait la cloture du vendredi a 4 $ pres). Tout ce qui suit raisonne donc sur
# la seance decrite, jamais sur la date du run.
CLOSED_SESSION_CRYPTO_THRESHOLD = 2.0   # %, ~= le mouvement moyen d'un jour de bourse


def session_described():
    """Date et jour de la seance que le tableau de bord publie ce matin."""
    try:
        with open('data/gold-fear-greed.json') as f:
            newest = json.load(f)['history'][0]['date']
        d = datetime.strptime(newest, '%Y-%m-%d').date() - timedelta(days=1)
    except Exception:
        d = (datetime.now(timezone.utc) - timedelta(days=1)).date()
    return d


def traditional_markets_closed():
    """Les trois marches traditionnels ont-ils cote pendant la seance decrite ?

    On lit la donnee au lieu du calendrier : si gold, stocks ET bonds repetent
    tous les trois la valeur precedente, la seance etait fermee. Couvre les
    week-ends ET les jours feries sans aucune liste a maintenir — un calendrier
    code en dur serait a mettre a jour chaque annee et raterait les fermetures
    exceptionnelles. Valide sur l'ere reconstruction : 10,0 detections par an en
    semaine, soit exactement le nombre de fermetures du NYSE (Labor Day,
    Thanksgiving, Noel, Jour de l'an, MLK, Presidents' Day...).
    """
    try:
        for a in ('gold', 'stocks', 'bonds'):
            with open(f'data/{a}-fear-greed.json') as f:
                h = json.load(f)['history']
            if h[0]['price'] != h[1]['price']:
                return False
        return True
    except Exception:
        return False          # au moindre doute, on traite comme une seance normale


def crypto_session_move():
    """Variation de la crypto PENDANT la seance decrite, en %."""
    try:
        with open('data/crypto-fear-greed.json') as f:
            h = json.load(f)['history']          # tri decroissant
        return (h[0]['price'] / h[1]['price'] - 1) * 100
    except Exception:
        return None


def get_label(score):
    if score >= 75: return "Extreme Greed"
    if score >= 55: return "Greed"
    if score >= 45: return "Neutral"
    if score >= 25: return "Fear"
    return "Extreme Fear"


def load_scores():
    """Load current scores and compute deltas from yesterday."""
    assets = {}
    for name, filename in [('Gold', 'gold-fear-greed.json'),
                           ('Stocks', 'stocks-fear-greed.json'),
                           ('Crypto', 'crypto-fear-greed.json'),
                           ('Bonds', 'bonds-fear-greed.json')]:
        with open(f'data/{filename}') as f:
            data = json.load(f)
        score = data['score']
        label = data['label']
        history = data.get('history', [])
        delta_1d = round(score - history[1]['score'], 1) if len(history) > 1 else 0
        delta_7d = round(score - history[6]['score'], 1) if len(history) > 6 else 0
        assets[name] = {'score': score, 'label': label,
                        'delta': delta_1d, 'delta_7d': delta_7d}

    avg = round(sum(a['score'] for a in assets.values()) / 4, 1)
    assets['Sentiment'] = {'score': avg, 'label': get_label(avg)}
    return assets


def load_components():
    """Load component details from each asset JSON."""
    result = {}
    for name, filename in [('Gold', 'gold-fear-greed.json'),
                           ('Stocks', 'stocks-fear-greed.json'),
                           ('Crypto', 'crypto-fear-greed.json'),
                           ('Bonds', 'bonds-fear-greed.json')]:
        with open(f'data/{filename}') as f:
            data = json.load(f)
        result[name] = data.get('components', {})
    return result


def format_components(scores, components):
    """Format component data as text for the prompt."""
    lines = []
    for name in ['Gold', 'Stocks', 'Crypto', 'Bonds']:
        s = scores[name]
        d1 = f"+{s['delta']}" if s['delta'] >= 0 else str(s['delta'])
        d7 = f"+{s['delta_7d']}" if s['delta_7d'] >= 0 else str(s['delta_7d'])
        lines.append(f"{name} ({s['score']} — {s['label']}, {d1} 1d, {d7} 7d):")

        names_map = COMPONENT_NAMES.get(name, {})
        for key, comp in components.get(name, {}).items():
            label = names_map.get(key, key)
            weight_pct = int(comp['weight'] * 100)
            lines.append(f"  - {label} ({weight_pct}%): {comp['score']} — {comp['detail']}")
        lines.append("")

    sentiment = scores['Sentiment']
    lines.append(f"Market Sentiment (avg): {sentiment['score']} ({sentiment['label']})")
    return "\n".join(lines)


def load_previous_summary():
    """Load yesterday's summary to avoid repetition."""
    path = 'data/market-summary.json'
    if os.path.exists(path):
        with open(path) as f:
            data = json.load(f)
        return data.get('summary', '')
    return ''


def fallback_summary(scores, components):
    """Interpretive fallback when API is unavailable."""
    parts = []

    # Detect VIX stress (shared between gold and stocks)
    gold_vix = components.get('Gold', {}).get('vix', {})
    stocks_vix = components.get('Stocks', {}).get('vix', {})
    vix_score = gold_vix.get('score', 50)
    if vix_score >= 80:
        parts.append("Market stress is elevated, boosting safe-haven demand.")
    elif vix_score <= 20:
        parts.append("Low volatility signals investor complacency.")

    # Detect gold-dollar divergence
    gold_dollar = components.get('Gold', {}).get('dollar_index', {})
    gold_price = components.get('Gold', {}).get('gld_price', {})
    if gold_dollar.get('score', 50) < 30 and gold_price.get('score', 50) > 60:
        parts.append("Gold is rallying despite dollar strength, suggesting strong underlying demand.")

    # Detect weak equity momentum
    stocks_mom = components.get('Stocks', {}).get('momentum', {})
    stocks_breadth = components.get('Stocks', {}).get('market_participation', {})
    if stocks_mom.get('score', 50) < 40 and stocks_breadth.get('score', 50) < 40:
        parts.append("Stocks show weak momentum with narrow market participation.")
    elif stocks_mom.get('score', 50) > 60 and stocks_breadth.get('score', 50) > 60:
        parts.append("Broad equity participation supports the current stock rally.")

    # Detect crypto volatility
    crypto_vol = components.get('Crypto', {}).get('volatility', {})
    if crypto_vol.get('score', 50) <= 25:
        parts.append("Crypto volatility remains extreme, weighing on sentiment.")

    # Detect bond signals
    yield_curve = components.get('Bonds', {}).get('yield_curve', {})
    if yield_curve.get('score', 50) > 70:
        parts.append("A steep yield curve points to economic optimism in bond markets.")
    elif yield_curve.get('score', 50) < 30:
        parts.append("A flat or inverted yield curve signals economic caution.")

    if not parts:
        # Generic fallback
        asset_scores = {k: v for k, v in scores.items() if k != 'Sentiment'}
        highest = max(asset_scores, key=lambda k: asset_scores[k]['score'])
        lowest = min(asset_scores, key=lambda k: asset_scores[k]['score'])
        parts.append(
            f"Risk appetite favors {highest} over {lowest}, "
            f"with overall sentiment near {scores['Sentiment']['label'].lower()} territory."
        )

    return " ".join(parts[:3]), None


def generate_summary():
    scores = load_scores()
    components = load_components()

    api_key = os.environ.get('ANTHROPIC_API_KEY')
    if not api_key:
        print("  No ANTHROPIC_API_KEY set, using fallback")
        return fallback_summary(scores, components) + ('fallback',)

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
    except Exception as e:
        print(f"  Anthropic client error: {e}, using fallback")
        return fallback_summary(scores, components) + ('fallback',)

    previous = load_previous_summary()
    components_text = format_components(scores, components)

    now = datetime.now(timezone.utc)
    sess = session_described()
    sess_str = sess.strftime('%A, %Y-%m-%d')
    now_str = now.strftime('%A, %Y-%m-%d %H:%M UTC')
    closed = traditional_markets_closed()

    closed_rule = (
        "\n- STOCKS, BONDS AND GOLD DID NOT TRADE in this session — it was a weekend or a "
        "US market holiday. Their numbers are the previous close carried forward, not a "
        "move: describe them in the past tense and never as today's action. Only crypto "
        "traded. Lead with crypto, and name the holiday if your search identifies one.\n"
        if closed else "\n"
    )

    system = f"""You write market context for a multi-asset Fear & Greed dashboard.

The dashboard you are describing shows the close of {sess_str}. That session is the
subject of everything you write. You are writing on {now_str}, after that close.

Use web search to find the catalysts behind that session. Connect them to the sentiment data.

Rules:
- Name the 1-2 biggest catalysts and explain how they affected markets.
- Write like a dashboard subtitle, not a research note. Be concise and direct.
- ONLY cite facts found in your search results. Never invent data.
- CHECK THE DATE OF EVERY FACT. Search results resurface old articles published on the
  same day of an earlier year — verify the YEAR before citing anything.
- Anything released AFTER the close of {sess_str} had not happened yet for this dashboard.
  Never call it "today's". Never write about a release that is still upcoming.
- Write about {sess_str} in the past tense. Reserve the present tense for conditions that
  still hold now.{closed_rule}- Do NOT restate scores or indicators the user already sees.
- Do NOT predict. Current state only.
- Plain text. No emojis, no markdown.
- Never write about yourself or your searches: no "I", no "Note:", no caveat. If the
  search found no clear catalyst, describe what the markets did and stop there.
- Vary from yesterday's context.

Output format (strictly follow this, no other text):
SUMMARY: [2-3 sentences, under 450 characters. For the website. Must end on a complete sentence — never cut mid-clause.]
TWEET: [1 punchy sentence, under 220 characters. Same idea, shorter.]"""

    user_msg = f"""Dashboard data:

{components_text}

Yesterday's context (vary): "{previous}"

What are the 1-2 key catalysts driving these markets this week?"""

    # On 2026-10-13 every web search of the call failed on a rate limit. The model
    # answered with an apology ("I'm hitting a web search rate limit right now...
    # could you send another message so I can retry?") and no SUMMARY: line. The
    # parser fell back to the whole raw text, so the apology went on the site, and
    # post_tweet.py tweeted its first sentence. A reply without SUMMARY:, or one
    # written with no search result to stand on, is now a failed call: one retry,
    # then the indicator-based fallback — never the raw text.
    for attempt in (1, 2):
        try:
            summary, tweet = ask_claude(client, system, user_msg)
            return summary, tweet, 'ai'
        except Exception as e:
            print(f"  Attempt {attempt} failed: {e}")
            if attempt == 1:
                time.sleep(RETRY_DELAY)
    print("  Using the indicator-based fallback; post_tweet.py will not quote it.")
    return fallback_summary(scores, components) + ('fallback',)


_META_CUT = r'\s*\(?\b(?:Note|NB|N\.B\.|Caveat|Disclaimer|Editor\'s note)\s*:'
_META_LEFT = (r"\bI\b|\bI'(?:m|ve|d|ll)\b|\b(?:my|our) (?:search|searches|results)\b"
              r"|\bweb search|\bsearch results\b|\bunable to (?:confirm|find|verify|identify)\b")


def strip_meta(text):
    """Cut a note about the writer off the text. Returns (text, still_meta)."""
    import re
    m = re.search(_META_CUT, text)
    if m:
        text = text[:m.start()].rstrip(' ,;:-(')
    return text, bool(re.search(_META_LEFT, text))


def ask_claude(client, system, user_msg):
    """One call. Returns (summary, tweet), or raises with the reason it is unusable."""
    import re
    response = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=MAX_TOKENS,
        system=system,
        tools=[{
            # Sonnet 5's variant; the 20250305 one is for pre-4.6 models
            "type": "web_search_20260209",
            "name": "web_search",
            "max_uses": 3
        }],
        messages=[{"role": "user", "content": user_msg}]
    )

    # A truncated response loses TWEET: silently — say so in the logs.
    usage = getattr(response, 'usage', None)
    out_tokens = getattr(usage, 'output_tokens', None) if usage else None
    print(f"  stop_reason={response.stop_reason}"
          + (f", output_tokens={out_tokens}/{MAX_TOKENS}" if out_tokens else ""))
    if response.stop_reason == "max_tokens":
        print("  WARNING: hit max_tokens — the tweet is probably missing. Raise the cap.")

    # Server-tool errors do not raise: a failed search comes back as a result
    # block whose content is an error object instead of a list of results.
    searched, errors = 0, []
    for block in response.content:
        if getattr(block, 'type', '') != 'web_search_tool_result':
            continue
        content = getattr(block, 'content', None)
        if isinstance(content, list):
            searched += 1
        else:
            code = getattr(content, 'error_code', None)
            if code is None and isinstance(content, dict):
                code = content.get('error_code')
            errors.append(str(code or 'unknown'))
    # Second witness: the API bills only searches that ran, never failed ones.
    server_use = getattr(usage, 'server_tool_use', None) if usage else None
    billed = (getattr(server_use, 'web_search_requests', 0) or 0) if server_use else 0
    searched = max(searched, billed)
    print(f"  web searches: {searched} ok" + (f", {len(errors)} failed ({', '.join(errors)})" if errors else ""))
    if searched == 0:
        # The prompt allows only facts from search results: with none, any
        # catalyst in the text is either invented or an apology.
        raise ValueError(f"no web search succeeded ({', '.join(errors) or 'none attempted'})")

    # Web search splits response across multiple text blocks
    text_parts = [block.text for block in response.content
                  if block.type == "text" and block.text.strip()]
    raw = " ".join(part.strip() for part in text_parts).strip()
    raw = re.sub(r'\s+([,.;:!?])', r'\1', raw)
    raw = re.sub(r'\s{2,}', ' ', raw)

    # Parse SUMMARY: and TWEET: format
    # Clean markdown bold markers and HTML tags the model sometimes adds
    raw = re.sub(r'\*{1,2}', '', raw)
    raw = re.sub(r'<br\s*/?>', ' ', raw)
    tweet = None
    summary_match = re.search(r'SUMMARY:\s*(.+?)(?=\s*TWEET:|\Z)', raw, re.DOTALL)
    tweet_match = re.search(r'TWEET:\s*(.+)', raw, re.DOTALL)
    if not summary_match:
        raise ValueError(f"no SUMMARY: in the reply ({raw[:80]!r})")
    summary = summary_match.group(1).strip()
    if tweet_match:
        tweet = tweet_match.group(1).strip()

    # On 2026-11-26 and 2026-12-12 the searches ran but found no clear catalyst,
    # and the model appended a note about itself to the TWEET block ("Note: I was
    # unable to confirm specific named catalysts..." / "Note: I attempted multiple
    # web searches..."). The summary was clean, so nothing failed, and both notes
    # were tweeted. Anything from a "Note:"-style marker on is cut; a text still
    # speaking about the writer after that is unusable: the tweet is dropped
    # (post_tweet.py then quotes the summary's first sentence), the summary fails
    # the call (retry, then the indicator-based fallback).
    summary, summary_meta = strip_meta(summary)
    if summary_meta:
        raise ValueError(f"summary talks about the writer ({summary!r})")
    if tweet:
        tweet, tweet_meta = strip_meta(tweet)
        if tweet_meta or len(tweet) < 20:
            print(f"  WARNING: tweet dropped, it talks about the writer or is empty ({tweet!r})")
            tweet = None

    if len(summary) < 20:
        raise ValueError(f"summary too short ({summary!r})")

    if tweet is None:
        print("  WARNING: no TWEET: block parsed — post_tweet.py will fall "
              "back to the summary's first sentence.")

    # Truncate summary if too long — cut at sentence boundary, not decimal point
    if len(summary) > 450:
        truncated = summary[:450]
        # Find last sentence end: period/!/? followed by space or end of string
        matches = list(re.finditer(r'[.!?](?=\s|$)', truncated))
        if matches and matches[-1].start() > 100:
            summary = truncated[:matches[-1].start() + 1]
        else:
            # Cut at last word boundary, strip trailing continuation punctuation
            last_space = truncated.rfind(' ')
            cut = truncated[:last_space].rstrip(' ,;:—-') if last_space > 100 else truncated.rstrip(' ,;:—-')
            summary = cut + '.'

    # Truncate tweet if too long
    if tweet and len(tweet) > 220:
        truncated = tweet[:220]
        last_space = truncated.rfind(' ')
        if last_space > 100:
            tweet = truncated[:last_space] + "..."
        else:
            tweet = truncated.rstrip() + "..."

    return summary, tweet


def main():
    print("Generating AI context summary...")
    scores = load_scores()
    sess = session_described()
    move = crypto_session_move()

    # Seance fermee (week-end OU ferie) : seule la crypto a cote. Si elle n'a pas
    # bouge autant qu'un jour de bourse ordinaire, rien de neuf a raconter — on garde
    # le texte precedent, mais les scores doivent rester frais (inject_scores.py
    # lit le composite ici) et le tweet ne doit pas repartir en double.
    reuse = False
    if traditional_markets_closed():
        moved = f"crypto moved {move:+.2f}%" if move is not None else "crypto move unknown"
        print(f"  Closed session ({sess:%A %Y-%m-%d}) — stocks/bonds/gold did not trade, {moved}")
        if move is not None and abs(move) < CLOSED_SESSION_CRYPTO_THRESHOLD:
            print(f"  Below {CLOSED_SESSION_CRYPTO_THRESHOLD}% — keeping the previous context, no API call.")
            reuse = True

    if reuse:
        try:
            with open('data/market-summary.json') as f:
                prev = json.load(f)
            summary, tweet = prev.get('summary', ''), prev.get('tweet')
            source = prev.get('source', 'ai')
        except Exception:
            reuse = False
    if not reuse:
        summary, tweet, source = generate_summary()

    output = {
        'date': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
        'timestamp': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'session': sess.strftime('%Y-%m-%d'),
        'is_new': not reuse,
        # 'fallback' = indicator-based text written because the AI call failed.
        # post_tweet.py never quotes it.
        'source': source,
        'summary': summary,
        'tweet': tweet,
        'scores': {
            name.lower(): {'score': s['score'], 'label': s['label']}
            for name, s in scores.items()
        }
    }

    with open('data/market-summary.json', 'w') as f:
        json.dump(output, f, indent=2)

    print(f"  Session described: {sess:%A %Y-%m-%d} | new text: {not reuse} | source: {source}")
    print(f"  Summary ({len(summary)} chars): {summary}")
    if tweet:
        print(f"  Tweet ({len(tweet)} chars): {tweet}")
    print("Done.")


if __name__ == '__main__':
    main()
