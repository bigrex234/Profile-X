"""Upscrape-backed TikTok public profile provider for PROFILE-X."""
from __future__ import annotations

import logging
import time
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)


class ProfileNotFound(Exception):
    pass


class ProviderConfigurationError(Exception):
    pass


class ProviderAuthenticationError(Exception):
    pass


class ProviderRateLimitError(Exception):
    pass


class ProviderCreditError(Exception):
    pass


class TikTokUnavailable(Exception):
    pass


def _safe_int(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError, OverflowError):
        return 0


def _extract_result(payload: dict) -> dict:
    """Return Upscrape results[0].data, with a defensive direct-data fallback."""
    results = payload.get("results")
    if isinstance(results, list) and results:
        first = results[0] or {}
        data = first.get("data") if isinstance(first, dict) else None
        if isinstance(data, dict):
            return data
        if isinstance(data, list):
            return {"items": data}

    data = payload.get("data")
    if isinstance(data, dict):
        return data

    # Useful for compatible response changes, while refusing empty job envelopes.
    if any(key in payload for key in ("followers", "video_count", "items")):
        return payload
    raise TikTokUnavailable("Upscrape completed the request but returned no usable data.")


class UpscrapeService:
    BASE_URL = "https://data.upscrape.com"
    PROFILE_CAPABILITY = "tiktok.profile.get"
    VIDEOS_CAPABILITY = "tiktok.user.videos"

    def __init__(self, config):
        self.api_key = (config.get("UPSCRAPE_API_KEY") or "").strip()
        self.base_url = (config.get("UPSCRAPE_BASE_URL") or self.BASE_URL).rstrip("/")
        self.timeout = int(config.get("UPSCRAPE_TIMEOUT", 45))
        self.max_wait = int(config.get("UPSCRAPE_MAX_WAIT", 90))
        self.fetch_videos = max(0, min(20, int(config.get("UPSCRAPE_FETCH_VIDEOS", 8))))
        self.session = requests.Session()

    def get_profile(self, username: str) -> dict:
        if not self.api_key:
            raise ProviderConfigurationError(
                "Upscrape API key is missing. Add UPSCRAPE_API_KEY to your .env file."
            )

        profile_data = self._execute(
            self.PROFILE_CAPABILITY,
            {"handle": username},
            max_credits=1,
        )
        profile = self._normalize_profile(profile_data, username)

        # The documented profile endpoint does not return an avatar URL. Keep the
        # field in our app schema so the existing UI can render its fallback.
        profile["videos"] = []
        profile["videos_status"] = "not_requested"

        if self.fetch_videos:
            try:
                videos_data = self._execute(
                    self.VIDEOS_CAPABILITY,
                    {"handle": profile["username"], "count": self.fetch_videos, "sort_by": "latest"},
                    max_credits=1,
                )
                items = videos_data.get("items") or videos_data.get("videos") or videos_data.get("aweme_list") or []
                if not isinstance(items, list):
                    items = []
                profile["videos"] = [self._normalize_video(item) for item in items[:20] if isinstance(item, dict)]
                profile["videos_status"] = "available" if profile["videos"] else "empty"
            except Exception as exc:
                # Profile metrics remain useful even if the optional videos call fails
                # (for example, if video credits are exhausted or that endpoint is busy).
                logger.warning("Upscrape video lookup failed for @%s: %s", username, exc)
                profile["videos_status"] = "unavailable"

        return profile

    def _execute(self, capability: str, input_data: dict, max_credits: int = 1) -> dict:
        if not self.api_key:
            raise ProviderConfigurationError("Upscrape API key is not configured.")

        url = f"{self.base_url}/execute"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Prefer": "wait=30",
        }
        body = {"capability": capability, "input": input_data, "max_credits": max_credits}

        try:
            response = self.session.post(url, headers=headers, json=body, timeout=self.timeout)
        except requests.Timeout as exc:
            raise TikTokUnavailable("Upscrape timed out while retrieving TikTok data. Please try again shortly.") from exc
        except requests.RequestException as exc:
            raise TikTokUnavailable("Could not connect to Upscrape. Check the server network and try again.") from exc

        self._raise_for_http(response)
        try:
            payload = response.json()
        except ValueError as exc:
            raise TikTokUnavailable("Upscrape returned a non-JSON response.") from exc

        if response.status_code == 202 or payload.get("state") in {"queued", "running", "retrying"}:
            payload = self._poll_job(payload, headers)

        state = payload.get("state")
        if state == "failed" or payload.get("success") is False:
            error = payload.get("error") or {}
            code = str(error.get("code", "")) if isinstance(error, dict) else ""
            message = str(error.get("message", "Upscrape job failed.")) if isinstance(error, dict) else "Upscrape job failed."
            self._raise_for_provider_code(code, message)
            raise TikTokUnavailable(message)

        if state and state != "completed":
            raise TikTokUnavailable(f"Upscrape job ended in an unexpected state: {state}.")
        return _extract_result(payload)

    def _poll_job(self, payload: dict, headers: dict) -> dict:
        poll_url = payload.get("poll_url")
        if not poll_url:
            raise TikTokUnavailable("Upscrape returned a pending job without a polling URL.")

        parsed = urlparse(poll_url)
        base_host = urlparse(self.base_url).hostname
        if parsed.scheme != "https" or parsed.hostname != base_host:
            raise TikTokUnavailable("Upscrape returned an unsafe job polling URL; request stopped.")

        deadline = time.monotonic() + self.max_wait
        delay = max(0.25, min(float(payload.get("poll_after_ms", 1000)) / 1000, 10))
        while time.monotonic() < deadline:
            time.sleep(min(delay, max(0, deadline - time.monotonic())))
            try:
                response = self.session.get(poll_url, headers=headers, timeout=self.timeout)
            except requests.RequestException as exc:
                raise TikTokUnavailable("Could not retrieve the Upscrape job result.") from exc
            self._raise_for_http(response)
            try:
                current = response.json()
            except ValueError as exc:
                raise TikTokUnavailable("Upscrape returned an invalid job response.") from exc

            state = current.get("state")
            if state == "completed" or state == "failed":
                return current
            delay = min(delay * 1.7, 10)

        raise TikTokUnavailable("Upscrape is still processing this lookup. Please retry later; the job may still complete.")

    @staticmethod
    def _raise_for_provider_code(code: str, message: str):
        normalized = code.lower()
        if normalized in {"not_found", "profile_not_found", "user_not_found"}:
            raise ProfileNotFound("That public TikTok profile could not be found.")
        if normalized in {"unauthorized", "invalid_api_key"}:
            raise ProviderAuthenticationError("Upscrape rejected the API key. Check UPSCRAPE_API_KEY.")
        if normalized in {"forbidden", "api_key_forbidden"}:
            raise ProviderAuthenticationError("This Upscrape API key is not allowed to run the TikTok endpoint.")
        if normalized in {"insufficient_credits", "credit_limit_exceeded", "credits_exhausted"}:
            raise ProviderCreditError("Your Upscrape credits are insufficient for this lookup.")
        if normalized in {"rate_limited", "too_many_requests"}:
            raise ProviderRateLimitError("Upscrape rate limit reached. Please wait before trying again.")

    @classmethod
    def _raise_for_http(cls, response):
        if response.status_code < 400:
            return
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        error = payload.get("error") or {}
        code = error.get("code", "") if isinstance(error, dict) else ""
        message = error.get("message", "") if isinstance(error, dict) else ""
        cls._raise_for_provider_code(str(code), str(message))
        if response.status_code == 401:
            raise ProviderAuthenticationError("Upscrape rejected the API key. Check UPSCRAPE_API_KEY.")
        if response.status_code == 403:
            raise ProviderAuthenticationError("Your Upscrape API key does not have permission for this endpoint.")
        if response.status_code == 404:
            raise ProfileNotFound("That public TikTok profile or Upscrape resource could not be found.")
        if response.status_code == 429:
            raise ProviderRateLimitError("Upscrape rate limit reached. Please wait before trying again.")
        if response.status_code == 422:
            raise TikTokUnavailable(message or "Upscrape rejected the request input or credit limit.")
        raise TikTokUnavailable(f"Upscrape request failed with HTTP {response.status_code}.")

    @staticmethod
    def _normalize_profile(data: dict, requested_username: str) -> dict:
        profile_url = str(data.get("profile_url") or f"https://www.tiktok.com/@{requested_username}")
        parsed = urlparse(profile_url)
        returned_handle = ""
        if parsed.hostname and parsed.hostname.lower().endswith("tiktok.com"):
            path = parsed.path.strip("/")
            if path.startswith("@"):
                returned_handle = path[1:].split("/")[0]
        username = str(data.get("handle") or data.get("username") or data.get("unique_id") or returned_handle or requested_username).lstrip("@")

        # Accept documented fields and common provider aliases without fabricating missing values.
        return {
            "username": username,
            "display_name": str(data.get("display_name") or data.get("nickname") or username),
            "avatar_url": str(data.get("avatar_url") or data.get("avatar") or data.get("avatar_larger") or data.get("avatar_medium") or ""),
            "bio": str(data.get("bio") or data.get("signature") or ""),
            "verified": bool(data.get("verified", data.get("is_verified", False))),
            "followers": _safe_int(data.get("followers", data.get("follower_count"))),
            "following": _safe_int(data.get("following", data.get("following_count"))),
            "likes": _safe_int(data.get("likes", data.get("heart_count", data.get("total_likes")))),
            "video_count": _safe_int(data.get("video_count", data.get("videos", data.get("aweme_count")))),
            "profile_url": profile_url,
            "user_id": str(data.get("user_id") or ""),
        }

    @staticmethod
    def _normalize_video(item: dict) -> dict:
        video_id = str(item.get("id") or item.get("video_id") or item.get("aweme_id") or "")
        return {
            "id": video_id,
            "description": str(item.get("description") or item.get("caption") or item.get("title") or ""),
            "cover_url": str(item.get("cover_url") or item.get("cover") or item.get("thumbnail") or item.get("origin_cover") or ""),
            "views": _safe_int(item.get("play_count", item.get("views", item.get("view_count")))),
            "likes": _safe_int(item.get("like_count", item.get("likes"))),
            "comments": _safe_int(item.get("comment_count", item.get("comments"))),
            "shares": _safe_int(item.get("share_count", item.get("shares"))),
            "create_time": _safe_int(item.get("create_time", item.get("created_at", item.get("timestamp")))),
            "url": str(item.get("url") or (f"https://www.tiktok.com/@{item.get('author_handle') or ''}/video/{video_id}" if video_id else "")),
        }
