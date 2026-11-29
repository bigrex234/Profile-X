import re

def clean_username(value):
    value = (value or "").strip()
    value = re.sub(r"^https?://(www\.)?tiktok\.com/@", "", value, flags=re.I)
    value = value.split("?")[0].strip().strip("/")
    value = value.lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9._]{2,24}", value):
        return ""
    return value
