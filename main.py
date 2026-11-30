"""
Daily South African news update: pulls the latest headlines from SA news RSS
feeds, saves them to a .txt file in the news/ folder, and posts them to a
Discord channel via webhook.

The webhook URL is read from a .env file next to this script:
    DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
"""

import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

HEADLINES_PER_SOURCE = 5             # change this for more or fewer headlines
SCRIPT_DIR = Path(__file__).resolve().parent
NEWS_DIR = SCRIPT_DIR / "news"       # daily .txt copies are saved here
LOG_FILE = SCRIPT_DIR / "log.txt"    # one line per run, useful for scheduled runs

FEEDS = {
    "Top Stories (Google News SA)": "https://news.google.com/rss?hl=en-ZA&gl=ZA&ceid=ZA:en",
    "Daily Maverick": "https://www.dailymaverick.co.za/dmrss/",
    "IOL": "https://iol.co.za/rss/iol/news/",
    "BusinessTech": "https://businesstech.co.za/news/feed/",
}

SKIP_CATEGORIES = {"industry news"} # BusinessTech's sponsored / press-release posts

EMBED_COLOUR = 0x007A4D             # SA flag green
EMBED_BATCH_LIMIT = 5800             # Discord allows 6000 chars of embeds per message
USER_AGENT = "SANewsDiscordBot/1.0"  # Discord rejects Python's default User-Agent

if sys.stdout:                       # avoid crashes on characters the console can't show
    sys.stdout.reconfigure(errors="replace")


def load_env(path):
    """Load KEY=VALUE lines from a .env file into os.environ (no extra packages needed)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env(SCRIPT_DIR / ".env")
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")


def log(message):
    print(message)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} | {message}\n")


def fetch_feed(url):
    """Return a list of (title, link) from an RSS feed, newest first."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        root = ET.fromstring(response.read())
    items = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        categories = {(c.text or "").strip().lower() for c in item.findall("category")}
        if categories & SKIP_CATEGORIES:
            continue
        if title and link:
            items.append((title, link))
    return items


def collect_news():
    """Fetch every feed, skipping stories already listed under an earlier source."""
    news, seen = {}, set()
    for source, url in FEEDS.items():
        try:
            items = fetch_feed(url)
        except Exception as e:
            log(f"Could not fetch {source}: {e}")
            continue
        picked = []
        for title, link in items:
            key = title.rsplit(" - ", 1)[0].lower()   # Google adds " - Publisher" to titles
            if key in seen:
                continue
            seen.add(key)
            picked.append((title, link))
            if len(picked) == HEADLINES_PER_SOURCE:
                break
        if picked:
            news[source] = picked
    return news


def save_news(news, now):
    NEWS_DIR.mkdir(exist_ok=True)
    file_path = NEWS_DIR / f"news_{now:%Y-%m-%d_%H-%M}.txt"
    lines = [f"South Africa news - {now:%A %d %B %Y, %H:%M}", ""]
    for source, items in news.items():
        lines.append(source)
        lines += [f"  - {title}\n    {link}" for title, link in items]
        lines.append("")
    file_path.write_text("\n".join(lines), encoding="utf-8")
    return file_path


def post_to_discord(payload):
    request = urllib.request.Request(
        DISCORD_WEBHOOK_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status
    except urllib.error.HTTPError as e:
        log(f"Discord rejected the message: HTTP {e.code} - {e.read().decode(errors='ignore')}")
    except urllib.error.URLError as e:
        log(f"Could not reach Discord: {e.reason}")
    return None


def send_to_discord(news, now):
    if not DISCORD_WEBHOOK_URL:
        log("DISCORD_WEBHOOK_URL not set (.env locally, repo secret on GitHub) - skipping Discord post.")
        return False

    embeds = []
    for source, items in news.items():
        bullets = []
        for title, link in items:
            safe_title = title.replace("[", "(").replace("]", ")")  # keep the link markdown intact
            bullets.append(f"• [{safe_title}]({link})")
        embeds.append({"title": source, "description": "\n".join(bullets), "color": EMBED_COLOUR})

    # Group embeds into as few messages as Discord's size limits allow
    batches, batch, size = [], [], 0
    for embed in embeds:
        embed_size = len(embed["title"]) + len(embed["description"])
        if batch and (size + embed_size > EMBED_BATCH_LIMIT or len(batch) == 10):
            batches.append(batch)
            batch, size = [], 0
        batch.append(embed)
        size += embed_size
    batches.append(batch)

    header = f"🇿🇦 **South Africa news — {now:%A %d %B %Y}**"
    sent = 0
    for i, batch in enumerate(batches):
        payload = {"embeds": batch}
        if i == 0:
            payload["content"] = header
        if post_to_discord(payload):
            sent += 1
    log(f"Posted {sent}/{len(batches)} message(s) to Discord.")
    return sent == len(batches)


if __name__ == "__main__":
    now = datetime.now()
    news = collect_news()
    if not news:
        log("No headlines fetched from any source - nothing to send.")
        sys.exit(1)

    for source, items in news.items():
        print(f"\n{source}")
        for title, _ in items:
            print(f"  - {title}")

    file_path = save_news(news, now)
    log(f"Saved {sum(len(v) for v in news.values())} headlines to {file_path.name}")
    if not send_to_discord(news, now):
        sys.exit(1)   # marks the GitHub Action run as failed so you get notified
