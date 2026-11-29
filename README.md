# PROFILE-X — Creator Intelligence

Flask + SQLite application using Upscrape for public TikTok profile and recent-video data.

## Features
- Public profile lookup with server-side Upscrape authentication
- Recent video analytics: average views/likes/comments/shares, sample engagement, top video
- Transparent PROFILE-X performance heuristic (not an official TikTok score)
- SQLite profile cache, search history and historical snapshots
- Creator-vs-creator comparison
- Historical follower/like snapshots and trend summaries
- PDF creator reports
- Local creator discovery directory and leaderboard based on profiles previously analyzed on this installation

## Important provider limitation
The configured Upscrape capabilities in this project are `tiktok.profile.get` and `tiktok.user.videos`. They do not establish a global TikTok creator-search or trending feed. The Discover directory therefore ranks creators already analyzed and stored locally; it does not claim to represent all TikTok creators or global trends.

## Setup
1. Use Python 3.10+.
2. Create and activate a virtual environment:
   - macOS/Linux: `python3 -m venv .venv && source .venv/bin/activate`
3. Install dependencies: `python3 -m pip install -r requirements.txt`
4. Copy `.env.example` to `.env`.
5. Add your Upscrape key to `UPSCRAPE_API_KEY` in `.env`.
6. Run `python3 app.py`.
7. Open `http://127.0.0.1:5000`.

## Main routes
- `/` — homepage
- `/profile/<username>` — creator dashboard
- `/compare` — two-creator comparison
- `/discover` — locally stored creator directory
- `/health` — configuration health (never returns API key)
- `/api/history/<username>` — historical snapshots
- `/api/trends/<username>` — growth summary
- `/api/report/<username>.pdf` — PDF report

## Refresh and history
Profile lookups are cached according to `PROFILE_CACHE_SECONDS`. Click **Refresh live data** to bypass the cache and request a fresh provider response. Historical comparisons require multiple successful uncached lookups over time.

## Security
Never commit `.env`, API keys, browser cookies, or SQLite files. Rotate credentials if they have been exposed. The Flask development server is for local development only; production deployment needs a WSGI server, HTTPS, rate limiting, and access controls.

## Existing database
The app creates the `profile_snapshots` table if missing and retains existing `searches` and `profile_cache` tables. Back up your SQLite database before replacing project files.


## Vercel deployment
See [README-DEPLOYMENT.md](README-DEPLOYMENT.md) for GitHub and Vercel setup. Note that Vercel `/tmp` SQLite is ephemeral; use managed PostgreSQL for durable history and caching.
