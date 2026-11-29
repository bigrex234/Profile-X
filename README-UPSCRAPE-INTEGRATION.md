# PROFILE-X — Upscrape integration and expanded intelligence

The application uses the Upscrape REST API server-side for the documented capabilities:
- `tiktok.profile.get`
- `tiktok.user.videos`

The full setup and feature notes are in `README.md`. Copy `.env.example` to `.env` and set `UPSCRAPE_API_KEY`. Do not upload or commit `.env`.

PROFILE-X now adds:
- normalized recent-video metrics with provider field aliases
- sample analytics and transparent heuristic score
- SQLite caching and historical snapshots
- two-creator comparison
- locally observed creator directory / leaderboard
- growth history and PDF reports

Important: the configured capabilities do not provide a verified global TikTok search/trending feed. The Discover page is explicitly limited to creators already analyzed on this local installation. A genuine global discovery feed requires a supported Upscrape discovery capability or another authorized data provider.
