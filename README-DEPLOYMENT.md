# PROFILE-X — GitHub + Vercel deployment

This bundle contains the full Flask application plus a Vercel Python serverless entrypoint.

## 1. Push to GitHub

1. Extract this ZIP. Open the `Profile-X` folder in VS Code.
2. Confirm `.env` and all `*.sqlite3` files are absent. Keep `.env.example`.
3. In the project terminal run:

```bash
git init
git add .
git commit -m "Deploy PROFILE-X creator intelligence"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
git push -u origin main
```

If the repository already exists and has a remote, do not run `git remote add origin` again. Check with `git remote -v`; then commit and push normally.

## 2. Deploy to Vercel

1. Sign in to Vercel and choose **Add New → Project**.
2. Import the GitHub repository containing this project.
3. Framework Preset: **Other**. Root Directory: `./` (the folder containing `vercel.json`).
4. Add these Environment Variables in Project Settings → Environment Variables:
   - `UPSCRAPE_API_KEY` = your Upscrape API key
   - `UPSCRAPE_BASE_URL` = `https://data.upscrape.com`
   - `UPSCRAPE_TIMEOUT` = `45`
   - `UPSCRAPE_MAX_WAIT` = `90`
   - `UPSCRAPE_FETCH_VIDEOS` = `8`
   - `PROFILE_CACHE_SECONDS` = `900`
   - `SECRET_KEY` = a long random secret
   - `FLASK_DEBUG` = `0`
5. Deploy. After changing environment variables, redeploy so the new values are applied.

## 3. Important SQLite/Vercel limitation

Vercel serverless functions have an ephemeral filesystem. This project points SQLite to `/tmp/profilex.sqlite3` on Vercel because the deployed filesystem is not writable like a normal server. This allows the app to initialize and run, but **SQLite data is not durable**: cache, search history, categories, and historical snapshots can disappear after a cold start and are not shared reliably between function instances. Do not treat Vercel `/tmp` SQLite as persistent production storage.

For durable multi-user deployment, migrate the database layer to a managed PostgreSQL database (for example Supabase Postgres) or another supported persistent database. The local development setup continues to use `profilex.sqlite3`.

## 4. Verify

- Visit `/health`; confirm `provider_configured` is `true`.
- Search a public TikTok username.
- Test `/compare` and `/discover`.
- Test the PDF report endpoint from a profile page.

## Security

Never commit `.env`, Upscrape keys, TikTok session cookies, or SQLite database files. If a secret was ever committed or shared, rotate it in the provider dashboard.
