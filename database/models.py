import json
import sqlite3
from pathlib import Path


def connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    return db


def init_db(path):
    with connect(path) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS searches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                display_name TEXT NOT NULL,
                followers INTEGER NOT NULL DEFAULT 0,
                searched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS profile_cache (
                username TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                cached_at INTEGER NOT NULL DEFAULT (strftime('%s','now'))
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS profile_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                followers INTEGER NOT NULL DEFAULT 0,
                following INTEGER NOT NULL DEFAULT 0,
                likes INTEGER NOT NULL DEFAULT 0,
                video_count INTEGER NOT NULL DEFAULT 0,
                captured_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_searches_time ON searches(searched_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_snapshots_user_time ON profile_snapshots(username, captured_at DESC)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS creator_categories (
                username TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)


def save_search(path, profile):
    with connect(path) as db:
        db.execute(
            "INSERT INTO searches(username, display_name, followers) VALUES (?, ?, ?)",
            (profile["username"].lower(), profile["display_name"], profile["followers"]),
        )


def get_recent_searches(path, limit=6):
    with connect(path) as db:
        rows = db.execute("""
            SELECT username, display_name, followers, MAX(searched_at) AS searched_at
            FROM searches GROUP BY username ORDER BY searched_at DESC LIMIT ?
        """, (limit,)).fetchall()
    return [dict(row) for row in rows]


def get_cached_profile(path, username, ttl_seconds):
    if ttl_seconds <= 0:
        return None
    with connect(path) as db:
        row = db.execute("""
            SELECT payload FROM profile_cache
            WHERE username = ? AND cached_at >= (strftime('%s','now') - ?)
        """, (username.lower(), ttl_seconds)).fetchone()
    if not row:
        return None
    try:
        return json.loads(row["payload"])
    except (TypeError, json.JSONDecodeError):
        return None


def cache_profile(path, username, profile, analytics):
    payload = json.dumps({"profile": profile, "analytics": analytics}, ensure_ascii=False)
    with connect(path) as db:
        db.execute("""
            INSERT INTO profile_cache(username, payload, cached_at)
            VALUES (?, ?, strftime('%s','now'))
            ON CONFLICT(username) DO UPDATE SET
                payload=excluded.payload, cached_at=excluded.cached_at
        """, (username.lower(), payload))


def get_latest_snapshot(path, username):
    with connect(path) as db:
        row = db.execute("""
            SELECT followers, following, likes, video_count, captured_at
            FROM profile_snapshots WHERE username = ?
            ORDER BY captured_at DESC, id DESC LIMIT 1
        """, (username.lower(),)).fetchone()
    return dict(row) if row else None


def save_profile_snapshot(path, profile):
    with connect(path) as db:
        db.execute("""
            INSERT INTO profile_snapshots(username, followers, following, likes, video_count)
            VALUES (?, ?, ?, ?, ?)
        """, (
            profile["username"].lower(), profile["followers"], profile["following"],
            profile["likes"], profile["video_count"],
        ))


def get_profile_history(path, username, limit=90):
    with connect(path) as db:
        rows = db.execute("""
            SELECT followers, following, likes, video_count, captured_at FROM (
                SELECT followers, following, likes, video_count, captured_at, id
                FROM profile_snapshots WHERE username = ?
                ORDER BY captured_at DESC, id DESC LIMIT ?
            ) ORDER BY captured_at ASC, id ASC
        """, (username.lower(), limit)).fetchall()
    return [dict(row) for row in rows]


def get_all_snapshots(path, limit=500):
    with connect(path) as db:
        rows = db.execute("""
            SELECT username, followers, following, likes, video_count, captured_at
            FROM profile_snapshots ORDER BY captured_at DESC, id DESC LIMIT ?
        """, (limit,)).fetchall()
    return [dict(row) for row in rows]


def get_creator_directory(path, limit=200):
    with connect(path) as db:
        rows = db.execute("""
            SELECT s.username, s.display_name,
                   COALESCE((SELECT followers FROM profile_snapshots ps
                     WHERE ps.username=s.username ORDER BY captured_at DESC, id DESC LIMIT 1), s.followers) AS followers,
                   COALESCE((SELECT following FROM profile_snapshots ps
                     WHERE ps.username=s.username ORDER BY captured_at DESC, id DESC LIMIT 1), 0) AS following,
                   COALESCE((SELECT likes FROM profile_snapshots ps
                     WHERE ps.username=s.username ORDER BY captured_at DESC, id DESC LIMIT 1), 0) AS likes,
                   COALESCE((SELECT video_count FROM profile_snapshots ps
                     WHERE ps.username=s.username ORDER BY captured_at DESC, id DESC LIMIT 1), 0) AS video_count,
                   MAX(s.searched_at) AS searched_at
            FROM searches s
            GROUP BY s.username
            ORDER BY searched_at DESC LIMIT ?
        """, (limit,)).fetchall()
    categories = get_creator_categories(path)
    result = [dict(row) for row in rows]
    for row in result:
        row["category"] = categories.get(row["username"].lower(), "")
    return result


def set_creator_category(path, username, category):
    with connect(path) as db:
        db.execute("""
            INSERT INTO creator_categories(username, category, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(username) DO UPDATE SET
                category=excluded.category, updated_at=CURRENT_TIMESTAMP
        """, (username.lower(), category))


def get_creator_categories(path):
    with connect(path) as db:
        rows = db.execute("SELECT username, category FROM creator_categories").fetchall()
    return {row["username"]: row["category"] for row in rows}
