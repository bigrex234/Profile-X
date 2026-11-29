from statistics import mean


def _number(value):
    try:
        if value is None or value == "":
            return 0
        if isinstance(value, str):
            value = value.replace(",", "").strip()
            for suffix, factor in (("K", 1000), ("M", 1000000), ("B", 1000000000)):
                if value.upper().endswith(suffix):
                    return int(float(value[:-1]) * factor)
        return max(0, int(float(value)))
    except (ValueError, TypeError, OverflowError):
        return 0


def build_analytics(profile, previous_snapshot=None):
    videos = profile.get("videos") or []
    count = len(videos)
    totals = {key: sum(_number(v.get(key)) for v in videos) for key in ("views", "likes", "comments", "shares")}
    average = lambda value: round(value / count) if count else 0
    engagement = round(((totals["likes"] + totals["comments"] + totals["shares"]) / totals["views"]) * 100, 2) if totals["views"] else None
    ordered = sorted(videos, key=lambda v: _number(v.get("views")), reverse=True)
    top = ordered[0] if ordered else None
    growth = {"followers": None, "following": None, "likes": None, "video_count": None, "captured_at": None}
    if previous_snapshot:
        for key in ("followers", "following", "likes", "video_count"):
            growth[key] = _number(profile.get(key)) - _number(previous_snapshot.get(key))
        growth["captured_at"] = previous_snapshot.get("captured_at")
    return {
        "videos_analyzed": count,
        "average_views": average(totals["views"]),
        "average_likes": average(totals["likes"]),
        "average_comments": average(totals["comments"]),
        "average_shares": average(totals["shares"]),
        "total_sample_views": totals["views"],
        "total_sample_likes": totals["likes"],
        "estimated_engagement_rate": engagement,
        "engagement_basis": "(likes + comments + shares) / views across returned recent videos",
        "engagement_note": "Estimated from the recent public videos returned by Upscrape; this is a sample-based estimate, not an official TikTok metric.",
        "growth_since_previous_snapshot": growth,
        "top_video": top,
        "median_views": sorted(totals_for(videos, "views"))[count // 2] if count else 0,
        "performance_score": creator_score(profile, totals, engagement),
        "performance_score_basis": "Transparent heuristic based on engagement rate, average views and audience size; not an official platform score.",
    }


def totals_for(videos, key):
    return sorted(_number(v.get(key)) for v in videos)


def creator_score(profile, totals, engagement):
    # A descriptive 0-100 heuristic, deliberately not represented as an official rating.
    engagement_component = min((engagement or 0) / 10, 1) * 40
    view_component = min((totals["views"] / max(len(profile.get("videos") or []), 1)) / 100000, 1) * 35
    audience_component = min(_number(profile.get("followers")) / 100000, 1) * 25
    return round(engagement_component + view_component + audience_component, 1)


def compare_creators(profile_a, analytics_a, profile_b, analytics_b):
    keys = ("followers", "following", "likes", "video_count")
    metrics = {}
    for key in keys:
        av, bv = _number(profile_a.get(key)), _number(profile_b.get(key))
        metrics[key] = {"a": av, "b": bv, "leader": "a" if av > bv else "b" if bv > av else "tie",
                        "difference": abs(av - bv)}
    for key in ("average_views", "average_likes", "average_comments", "average_shares"):
        av, bv = _number(analytics_a.get(key)), _number(analytics_b.get(key))
        metrics[key] = {"a": av, "b": bv, "leader": "a" if av > bv else "b" if bv > av else "tie",
                        "difference": abs(av - bv)}
    av, bv = analytics_a.get("estimated_engagement_rate"), analytics_b.get("estimated_engagement_rate")
    metrics["estimated_engagement_rate"] = {"a": av, "b": bv,
        "leader": "unknown" if av is None or bv is None else "a" if av > bv else "b" if bv > av else "tie"}
    sa, sb = analytics_a.get("performance_score", 0), analytics_b.get("performance_score", 0)
    return {"metrics": metrics, "score": {"a": sa, "b": sb, "leader": "a" if sa > sb else "b" if sb > sa else "tie"},
            "winner": "a" if sa > sb else "b" if sb > sa else "tie",
            "note": "The score is a PROFILE-X heuristic, not an official TikTok ranking."}


def build_trend_summary(snapshots):
    if not snapshots:
        return {"snapshots": [], "change": None, "message": "No historical snapshots yet. Refresh this profile over time to build a trend."}
    first, last = snapshots[0], snapshots[-1]
    changes = {k: _number(last.get(k)) - _number(first.get(k)) for k in ("followers", "following", "likes", "video_count")}
    projection = None
    try:
        from datetime import datetime
        start = datetime.fromisoformat(str(first["captured_at"]).replace("Z", "+00:00"))
        end = datetime.fromisoformat(str(last["captured_at"]).replace("Z", "+00:00"))
        days = max((end - start).total_seconds() / 86400, 0)
        if days >= 1:
            daily = changes["followers"] / days
            projection = {"average_daily_follower_change": round(daily, 2),
                          "projected_followers_30_days": max(0, round(_number(last["followers"]) + daily * 30))}
    except (ValueError, TypeError, KeyError):
        projection = None
    return {"snapshots": snapshots, "change": changes, "first_captured": first.get("captured_at"),
            "last_captured": last.get("captured_at"), "projection": projection,
            "message": "Changes compare the earliest and latest snapshots stored on this PROFILE-X installation. Projections extrapolate the observed average and are not predictions."}
