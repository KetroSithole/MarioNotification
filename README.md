# MarioNotification

Posts up to 20 South African news headlines to a Discord channel every day at 08:00 SAST. A GitHub Actions job runs `main.py`, which reads 4 RSS feeds, keeps up to 5 new headlines per source, and sends them as one Discord message.

| Part | File | Role |
| --- | --- | --- |
| News script | `main.py` | Fetches the feeds, drops duplicate stories, saves a .txt copy, posts to Discord |
| Scheduler | `.github/workflows/daily-news.yml` | Runs the script daily at 06:00 UTC; also adds a manual **Run workflow** button |
| Webhook secret | `.env` (local) / `DISCORD_WEBHOOK_URL` repo secret (GitHub) | Where the Discord webhook URL lives; never committed |
| Local output | `news/`, `log.txt` | A dated headline file per run and a one-line-per-event log; git-ignored |

Sources, in priority order: Google News SA (Top Stories), Daily Maverick, IOL, BusinessTech.

## Setup

Five one-off steps; after that the job runs by itself. The script uses only Python's standard library, so there is nothing to install.

1. **Python 3** on your machine for local tests (GitHub runs 3.12).
2. **Discord webhook**: in the target channel, Edit Channel → Integrations → Webhooks → New Webhook → Copy Webhook URL.
3. **Local secret**: create `.env` next to `main.py` with one line:
   ```
   DISCORD_WEBHOOK_URL=<webhook URL>
   ```
   It is git-ignored.
4. **GitHub secret**: repo Settings → Secrets and variables → Actions → New repository secret, named `DISCORD_WEBHOOK_URL`, with the same URL as the value.
5. **Workflow on `main`** with Actions enabled.

## How a run works

Each run is one pass of `main.py`: fetch, filter, save, post. A dead feed is skipped; only no headlines or a failed post fails the run.

```mermaid
flowchart TD
    A["Trigger<br/>Daily 06:00 UTC (08:00 SAST), or Run workflow"] --> B["Fetch the 4 RSS feeds<br/>Google News SA, Daily Maverick, IOL, BusinessTech"]
    B -- feed fails --> S["Source skipped<br/>Error logged; the other feeds still run"]
    B --> C["Pick headlines<br/>Drop repeat stories; keep up to 5 per source"]
    C -- no headlines --> F["Run fails (exit 1)<br/>Red run in Actions; GitHub notifies you"]
    C --> D["Save a copy<br/>news/news_DATE_TIME.txt plus a log.txt line"]
    D --> E["Post to Discord<br/>Header plus one embed per source, via webhook"]
    E -- post fails --> F
    E --> P["Run passes<br/>Headlines are in the Discord channel"]
```

Feeds are read in priority order, so a story already taken from Google News SA is not repeated under Daily Maverick, IOL or BusinessTech. A missing webhook counts as a failed post.

## Configuration

Every common change is one constant at the top of `main.py` or one line in the workflow file.

| Setting | Where | Current value | What it controls |
| --- | --- | --- | --- |
| `HEADLINES_PER_SOURCE` | `main.py` line 19 | 5 | Max headlines kept per source |
| `FEEDS` | `main.py` line 24 | 4 RSS feeds | Sources and their order; an earlier source wins a duplicate story |
| `SKIP_CATEGORIES` | `main.py` line 31 | `industry news` | RSS categories dropped (BusinessTech sponsored posts) |
| `EMBED_COLOUR` | `main.py` line 33 | `0x007A4D` (SA flag green) | Colour bar on each Discord embed |
| `EMBED_BATCH_LIMIT` | `main.py` line 34 | 5,800 characters | Embed text per Discord message (Discord's cap is 6,000; max 10 embeds) |
| `USER_AGENT` | `main.py` line 35 | `SANewsDiscordBot/1.0` | Header Discord requires; it rejects Python's default |
| `DISCORD_WEBHOOK_URL` | `.env` / repo secret | secret | Which Discord channel receives the post |
| `cron` | workflow line 5 | `0 6 * * *` | Run time: 06:00 UTC = 08:00 SAST |
| `TZ` | workflow line 22 | `Africa/Johannesburg` | Dates in the message and file name use SA time |
| `timeout-minutes` | workflow line 11 | 10 | GitHub stops the job after 10 minutes |

Network timeouts are fixed in code: 20 s per feed, 15 s per Discord post.

## Testing

**Local**

1. In the project folder, run `python main.py`.
2. The console lists headlines under each source.
3. A new file `news/news_YYYY-MM-DD_HH-MM.txt` appears.
4. `log.txt` ends with `Saved N headlines to …` and `Posted 1/1 message(s) to Discord.`
5. The Discord channel shows a post headed "South Africa news — <date>".

**GitHub**

1. Repo → Actions → *Daily SA news to Discord* → **Run workflow**.
2. Pass = a green run plus the Discord post. Output is in the run's "Fetch headlines and post to Discord" step log; `news/` and `log.txt` are discarded with the runner.

A red run means the script exited with code 1 (no headlines from any feed, or a Discord post failed), which triggers GitHub's failed-run notification.

## Troubleshooting

Start from the last line in `log.txt` (local) or the Actions run log (GitHub); each failure prints one of these.

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `DISCORD_WEBHOOK_URL not set … skipping Discord post.` | No `.env` locally, or no repo secret on GitHub | Add the URL (setup steps 3–4) |
| `Discord rejected the message: HTTP 401` or `404` | Webhook deleted or URL mistyped | Create a new webhook; update `.env` and the repo secret |
| `Discord rejected the message: HTTP 400` | Message too large or malformed | Lower `HEADLINES_PER_SOURCE` or `EMBED_BATCH_LIMIT` |
| `Could not reach Discord: …` | Network or DNS problem | Re-run once the connection is back |
| `Could not fetch <source>: …` | That feed is down, moved or blocking | Run continues without it; if it repeats, fix or remove the URL in `FEEDS` |
| `No headlines fetched from any source` | Every feed failed, usually no network | Check the connection; open the feed URLs in a browser |
| No post at 08:00 | GitHub delays scheduled jobs under load, and in a public repo disables them after 60 days with no activity | Use **Run workflow**; re-enable the workflow in the Actions tab |

## Maintenance

- Treat the webhook URL as a password: anyone holding it can post to the channel. If it leaks, delete the webhook and repeat setup steps 2–4.
- Local runs add one file to `news/` and lines to `log.txt` each time; clear old files as needed.
