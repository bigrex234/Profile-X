from io import BytesIO
from datetime import datetime, timezone
from flask import Flask, render_template, request, jsonify, abort, send_file
from config import Config
from services.tiktok_service import (
    UpscrapeService, ProfileNotFound, ProviderConfigurationError,
    ProviderAuthenticationError, ProviderRateLimitError, ProviderCreditError,
    TikTokUnavailable,
)
from services.analytics_service import build_analytics, compare_creators, build_trend_summary
from database.models import (
    init_db, save_search, get_recent_searches, get_cached_profile,
    cache_profile, get_latest_snapshot, save_profile_snapshot,
    get_profile_history, get_creator_directory, get_all_snapshots,
    set_creator_category,
)
from utils.formatters import clean_username

app = Flask(__name__)
app.config.from_object(Config)
init_db(app.config["DATABASE_PATH"])
provider = UpscrapeService(app.config)


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


@app.get("/")
def index():
    return render_template("index.html", recent=get_recent_searches(app.config["DATABASE_PATH"]))


@app.get("/about")
def about():
    return render_template("about.html")


@app.get("/health")
def health():
    return jsonify({
        "status": "ok", "provider": "Upscrape",
        "provider_configured": bool(app.config.get("UPSCRAPE_API_KEY")),
        "profile_capability": "tiktok.profile.get",
        "videos_capability": "tiktok.user.videos",
        "videos_requested": app.config["UPSCRAPE_FETCH_VIDEOS"],
        "cache_seconds": app.config["PROFILE_CACHE_SECONDS"],
        "database": "SQLite",
    })


def fetch_profile(username, force_refresh=False):
    db_path = app.config["DATABASE_PATH"]
    if not force_refresh:
        cached = get_cached_profile(db_path, username, app.config["PROFILE_CACHE_SECONDS"])
        if cached:
            return cached, True
    profile = provider.get_profile(username)
    previous = get_latest_snapshot(db_path, profile["username"])
    analytics = build_analytics(profile, previous)
    profile["analytics_updated_at"] = datetime.now(timezone.utc).isoformat()
    cache_profile(db_path, profile["username"], profile, analytics)
    save_search(db_path, profile)
    save_profile_snapshot(db_path, profile)
    return {"profile": profile, "analytics": analytics}, False


def provider_error_response(exc):
    if isinstance(exc, ProviderConfigurationError):
        return jsonify({"error": str(exc), "code": "provider_not_configured"}), 503
    if isinstance(exc, ProviderAuthenticationError):
        return jsonify({"error": str(exc), "code": "provider_authentication_failed"}), 502
    if isinstance(exc, ProviderRateLimitError):
        return jsonify({"error": str(exc), "code": "provider_rate_limited"}), 503
    if isinstance(exc, ProviderCreditError):
        return jsonify({"error": str(exc), "code": "provider_credits_exhausted"}), 402
    return jsonify({"error": str(exc), "code": "provider_unavailable"}), 502


@app.get("/api/profile/<username>")
def api_profile(username):
    username = clean_username(username)
    if not username:
        return jsonify({"error": "Enter a valid TikTok username."}), 400
    try:
        result, cached = fetch_profile(username, request.args.get("refresh") == "1")
        result["cached"] = cached
        return jsonify(result)
    except ProfileNotFound as exc:
        return jsonify({"error": str(exc), "code": "profile_not_found"}), 404
    except (ProviderConfigurationError, ProviderAuthenticationError, ProviderRateLimitError,
            ProviderCreditError, TikTokUnavailable) as exc:
        app.logger.warning("Upscrape lookup failed for @%s: %s", username, exc)
        return provider_error_response(exc)
    except Exception:
        app.logger.exception("Unexpected profile lookup error for @%s", username)
        return jsonify({"error": "An unexpected error occurred while retrieving this profile."}), 500


@app.get("/profile/<username>")
def profile_page(username):
    username = clean_username(username)
    if not username:
        abort(404)
    return render_template("profile.html", username=username)


@app.get("/compare")
def compare_page():
    return render_template("compare.html")


@app.get("/api/compare")
def api_compare():
    first, second = clean_username(request.args.get("a", "")), clean_username(request.args.get("b", ""))
    if not first or not second:
        return jsonify({"error": "Enter two valid usernames."}), 400
    if first.lower() == second.lower():
        return jsonify({"error": "Enter two different usernames to compare."}), 400
    try:
        a, cached_a = fetch_profile(first)
        b, cached_b = fetch_profile(second)
        comparison = compare_creators(a["profile"], a["analytics"], b["profile"], b["analytics"])
        return jsonify({
            "profiles": [a["profile"], b["profile"]],
            "analytics": [a["analytics"], b["analytics"]],
            "comparison": comparison,
            "cached": [cached_a, cached_b],
        })
    except ProfileNotFound as exc:
        return jsonify({"error": str(exc), "code": "profile_not_found"}), 404
    except (ProviderConfigurationError, ProviderAuthenticationError, ProviderRateLimitError,
            ProviderCreditError, TikTokUnavailable) as exc:
        app.logger.warning("Upscrape creator comparison failed: %s", exc)
        return provider_error_response(exc)
    except Exception:
        app.logger.exception("Unexpected creator comparison error")
        return jsonify({"error": "The comparison could not be completed."}), 500


@app.get("/discover")
def discover_page():
    return render_template("discover.html")


@app.get("/api/discover")
def api_discover():
    # This is a locally observed creator directory, not a global TikTok search endpoint.
    query = (request.args.get("q") or "").strip().lower()
    rows = get_creator_directory(app.config["DATABASE_PATH"], limit=200)
    category = (request.args.get("category") or "").strip().lower()
    if query:
        rows = [r for r in rows if query in r["username"].lower() or query in r["display_name"].lower()]
    if category:
        rows = [r for r in rows if (r.get("category") or "").lower() == category]
    sort = request.args.get("sort", "followers")
    allowed = {"followers", "likes", "video_count", "searched_at"}
    if sort not in allowed:
        sort = "followers"
    rows.sort(key=lambda r: (r.get(sort) or 0), reverse=True)
    return jsonify({
        "creators": rows,
        "count": len(rows),
        "scope": "Creators previously analyzed on this PROFILE-X installation",
        "global_trending_available": False,
    })


@app.post("/api/categories/<username>")
def api_set_category(username):
    username = clean_username(username)
    payload = request.get_json(silent=True) or {}
    category = str(payload.get("category") or "").strip()[:40]
    if not username or not category:
        return jsonify({"error": "Provide a valid username and a category (max 40 characters)."}), 400
    set_creator_category(app.config["DATABASE_PATH"], username, category)
    return jsonify({"ok": True, "username": username, "category": category})


@app.get("/api/history/<username>")
def api_history(username):
    username = clean_username(username)
    if not username:
        return jsonify({"error": "Invalid username."}), 400
    return jsonify({"username": username, "snapshots": get_profile_history(app.config["DATABASE_PATH"], username, 90)})


@app.get("/api/report/<username>.pdf")
def profile_report(username):
    username = clean_username(username)
    if not username:
        abort(404)
    try:
        result, _ = fetch_profile(username)
    except Exception as exc:
        return jsonify({"error": str(exc) or "Could not generate report."}), 502
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm, topMargin=18*mm, bottomMargin=18*mm)
        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(name="PXTitle", parent=styles["Title"], textColor=colors.HexColor("#7662d8"), alignment=0))
        p, a = result["profile"], result["analytics"]
        story = [
            Paragraph("PROFILE-X", styles["PXTitle"]),
            Paragraph("Creator intelligence report", styles["Heading2"]),
            Paragraph(f"{p['display_name']} (@{p['username']})", styles["Heading1"]),
            Paragraph(p.get("bio") or "No public bio returned.", styles["BodyText"]),
            Spacer(1, 8*mm),
        ]
        data = [["Profile metric", "Value"], ["Followers", f"{p['followers']:,}"],
                ["Following", f"{p['following']:,}"], ["Total likes", f"{p['likes']:,}"],
                ["Videos", f"{p['video_count']:,}"], ["Videos analyzed", str(a["videos_analyzed"])],
                ["Average views", f"{a['average_views']:,}"], ["Average likes", f"{a['average_likes']:,}"],
                ["Average comments", f"{a['average_comments']:,}"], ["Average shares", f"{a['average_shares']:,}"],
                ["Estimated engagement", "N/A" if a["estimated_engagement_rate"] is None else f"{a['estimated_engagement_rate']}%"]]
        table = Table(data, colWidths=[75*mm, 75*mm])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#211d35")),
            ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("GRID", (0,0), (-1,-1), .4, colors.HexColor("#dddddd")),
            ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f5f4fa")]),
            ("PADDING", (0,0), (-1,-1), 8),
        ]))
        story += [table, Spacer(1, 8*mm), Paragraph(a["engagement_note"], styles["Italic"]),
                  Paragraph("Data reflects public information returned by Upscrape at report generation time. PROFILE-X is independent and not affiliated with TikTok.", styles["BodyText"])]
        doc.build(story)
        buffer.seek(0)
        return send_file(buffer, mimetype="application/pdf", as_attachment=True,
                         download_name=f"profile-x-{p['username']}-report.pdf")
    except ImportError:
        return jsonify({"error": "PDF support is missing. Install reportlab using requirements.txt."}), 500


@app.get("/api/trends/<username>")
def api_trends(username):
    username = clean_username(username)
    if not username:
        return jsonify({"error": "Invalid username."}), 400
    snapshots = get_profile_history(app.config["DATABASE_PATH"], username, 90)
    return jsonify(build_trend_summary(snapshots))


@app.errorhandler(404)
def not_found(_):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Not found."}), 404
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=app.config["DEBUG"])
