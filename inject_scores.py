"""inject_scores.py - Pre-render current scores into index.html for SEO.

Runs after all score scripts and generate_summary.py in the workflow.
Replaces placeholder values in index.html so Google can index real scores
without executing JavaScript. Also updates sitemap.xml lastmod dates and
structured data with current scores.
"""
import json
import re
import html
from pathlib import Path
from datetime import datetime, timezone


def load_json(path):
    with open(path) as f:
        return json.load(f)


def replace_element_content(content, element_id, new_content):
    """Replace text content of element with given id."""
    escaped = html.escape(str(new_content))
    # Match opening tag with this id (any attribute order), capture content, stop at next tag
    pattern = rf'(id="{re.escape(element_id)}"[^>]*>)([\s\S]*?)(<)'
    # Use \g<N> syntax to avoid ambiguity when escaped starts with a digit
    replacement = rf'\g<1>{escaped}\g<3>'
    new_content_str, count = re.subn(pattern, replacement, content, count=1)
    if count == 0:
        print(f"  WARNING: element id='{element_id}' not found")
    return new_content_str


def get_label_upper(score):
    s = round(score)
    if s <= 25: return "EXTREME FEAR"
    if s <= 45: return "FEAR"
    if s <= 55: return "NEUTRAL"
    if s <= 75: return "GREED"
    return "EXTREME GREED"


def get_label(score):
    s = round(score)
    if s <= 25: return "Extreme Fear"
    if s <= 45: return "Fear"
    if s <= 55: return "Neutral"
    if s <= 75: return "Greed"
    return "Extreme Greed"


def update_sitemap(today_str):
    """Update lastmod dates in sitemap.xml."""
    sitemap_path = Path("sitemap.xml")
    if not sitemap_path.exists():
        return
    content = sitemap_path.read_text(encoding="utf-8")
    # Replace all lastmod values
    content = re.sub(r'<lastmod>\d{4}-\d{2}-\d{2}</lastmod>',
                     f'<lastmod>{today_str}</lastmod>', content)
    # Add lastmod to entries that don't have one (SEO pages)
    content = re.sub(
        r'(<loc>https://onoff\.markets/(?:what-is|how-to|gold-vs)[^<]*</loc>\s*\n)(\s*<changefreq>)',
        rf'\1        <lastmod>{today_str}</lastmod>\n\2',
        content
    )
    sitemap_path.write_text(content, encoding="utf-8")
    print(f"  Sitemap: updated lastmod to {today_str}")


# Asset pages that get today's numbers written into their static HTML. gold.html
# brings 96 % of the search clicks, and until 2026-11 Google indexed it as
# "50 / NEUTRAL / Updated: Loading... / Loading...": the page fills itself in from
# /data/*.json, which robots.txt kept Googlebot from fetching, and the AI crawlers
# do not run JavaScript at all. The page script overwrites all four for visitors.
ASSET_PAGES = ["gold"]
# What each index is built from, long and short, for the meta description.
ASSET_METHODS = {
    "gold": ("Based on price momentum, safe-haven flows, dollar strength, real rates and VIX.",
             "From momentum, safe-haven flows, dollar, real rates and VIX."),
}


# Pages written by preview_build/build_preview.py carry this marker. They already
# contain today's numbers and their own meta description (built with the
# functions below), so this script leaves them alone and only updates the sitemap.
GENERATED = '<meta name="generator" content="onoff-pages">'


def asset_meta(asset, data):
    """(meta description, page sentence) for an asset page, from its data file."""
    score = round(data["score"])

    # Weekly change computed exactly as the page's own text does it
    # (asset-chart.js, weeklyDiff): unrounded score minus the entry six places
    # back in the newest-first history, then rounded. Visitors and crawlers
    # must never read two different numbers for the same week.
    history = sorted(data["history"], key=lambda e: e["date"], reverse=True)
    sentence = f"{asset.capitalize()} sentiment reads {score}/100 ({get_label(score)})"
    if len(history) >= 7:
        diff = round(data["score"] - history[6]["score"])
        sentence += (", unchanged this week." if diff == 0 else
                     f", {'up' if diff > 0 else 'down'} {abs(diff)} "
                     f"point{'s' if abs(diff) != 1 else ''} this week.")
    else:
        sentence += "."

    # Search snippet with today's number: queries ending in "today", "live" or
    # "current" are a large share of the page's impressions. Google cuts
    # descriptions near 155 characters, so the method part shortens if needed.
    lead = f"{asset.capitalize()} Fear & Greed Index today: {score} ({get_label(score).lower()})"
    lead += sentence[sentence.index(")") + 1:]
    method = ASSET_METHODS[asset]
    meta_desc = f"{lead} {method[0]} Updated daily."
    if len(meta_desc) > 155:
        meta_desc = f"{lead} {method[1]} Updated daily."
    return meta_desc, sentence


def inject_asset_page(asset, date_str):
    path = Path(f"{asset}.html")
    content = path.read_text(encoding="utf-8")
    if GENERATED in content:
        print(f"  {path}: written by the page generator, left as is")
        return
    meta_desc, sentence = asset_meta(asset, load_json(f"data/{asset}-fear-greed.json"))
    score = round(load_json(f"data/{asset}-fear-greed.json")["score"])
    content = re.sub(
        r'(<meta name="description" content=")[^"]*(")',
        rf'\g<1>{html.escape(meta_desc)}\2',
        content, count=1
    )

    content = replace_element_content(content, "score", score)
    content = replace_element_content(content, "label", get_label_upper(score))
    content = replace_element_content(content, "updated", date_str)
    content = replace_element_content(content, "insight", sentence)
    path.write_text(content, encoding="utf-8")
    print(f"Injected into {path}: {sentence}")


def home_meta(sentiment_score, scores, today_str):
    """(meta description, WebApplication structured data) for the home page."""
    label_lower = get_label(sentiment_score).lower()
    meta_desc = (
        f"Market sentiment is {sentiment_score} ({label_lower}). "
        f"Gold {scores['gold']}, Bonds {scores['bonds']}, "
        f"Stocks {scores['stocks']}, Crypto {scores['crypto']}. "
        f"Fear & Greed across 4 asset classes, updated daily."
    )
    structured = {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "OnOff.Markets \u2014 Fear & Greed Index",
        "url": "https://onoff.markets",
        "description": meta_desc,
        "applicationCategory": "FinanceApplication",
        "operatingSystem": "All",
        "dateModified": today_str,
        "offers": {
            "@type": "Offer",
            "price": "0",
            "priceCurrency": "USD"
        },
        "publisher": {
            "@type": "Organization",
            "name": "OnOff.Markets",
            "url": "https://onoff.markets",
            "logo": "https://onoff.markets/android-chrome-512x512.png"
        }
    }
    return meta_desc, structured


def main():
    index_path = Path("index.html")
    content = index_path.read_text(encoding="utf-8")
    generated_home = GENERATED in content

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # Load asset scores
    assets = {}
    for asset in ["gold", "bonds", "stocks", "crypto"]:
        data = load_json(f"data/{asset}-fear-greed.json")
        assets[asset] = {"score": round(data["score"]), "label": data["label"]}

    # Load sentiment from market-summary.json
    summary = load_json("data/market-summary.json")
    sentiment = summary["scores"]["sentiment"]
    sentiment_score = round(sentiment["score"])
    sentiment_label = get_label_upper(sentiment_score)
    ai_summary = summary.get("summary", "")

    # Date (UTC, no time — close enough for daily updates)
    date_str = "Updated: " + datetime.now(timezone.utc).strftime("%B %d, %Y")

    # Inject sentiment hero circle
    content = replace_element_content(content, "score", sentiment_score)
    content = replace_element_content(content, "label", sentiment_label)

    # Inject asset mini-circle scores (labels are hidden by JS, skip them)
    for asset in ["gold", "bonds", "stocks", "crypto"]:
        content = replace_element_content(content, f"{asset}Value", assets[asset]["score"])

    # Inject date
    content = replace_element_content(content, "updated", date_str)

    # Inject AI summary into insight div (Google indexes it; JS overwrites for users)
    if len(ai_summary) > 20:
        content = replace_element_content(content, "insight", ai_summary)

    meta_desc, structured = home_meta(sentiment_score, {a: assets[a]['score'] for a in assets}, today_str)
    content = re.sub(
        r'(<meta name="description" content=")[^"]*(")',
        rf'\g<1>{html.escape(meta_desc)}\2',
        content, count=1
    )

    structured_json = json.dumps(structured, indent=8, ensure_ascii=False)
    content = re.sub(
        r'(<script type="application/ld\+json">)\s*\{[\s\S]*?\}\s*(</script>)',
        rf'\1\n    {structured_json}\n    \2',
        content, count=1
    )

    if generated_home:
        print("  index.html: written by the page generator, left as is")
    else:
        index_path.write_text(content, encoding="utf-8")

    for asset in ASSET_PAGES:
        inject_asset_page(asset, date_str)

    # Update sitemap lastmod
    update_sitemap(today_str)

    # Add sitemap.xml to git if in workflow
    print("Injected scores into index.html")
    print(f"  Sentiment: {sentiment_score} ({sentiment_label})")
    for asset in ["gold", "bonds", "stocks", "crypto"]:
        print(f"  {asset.capitalize()}: {assets[asset]['score']} ({assets[asset]['label']})")
    if len(ai_summary) > 20:
        print(f"  AI summary: {ai_summary[:80]}...")
    print(f"  Meta description: {meta_desc[:80]}...")
    print(f"  Structured data: updated with dateModified={today_str}")


if __name__ == "__main__":
    main()
