"""Tell the player when a newer release is on GitHub. Notice only: nothing is downloaded or installed."""
import json
import os
import re
import urllib.request

from .version import REPO, VERSION

LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"


def version_tuple(text):
    """'v1.4.0' -> (1, 4, 0); anything unreadable -> ()"""
    m = re.match(r"v?(\d+(?:\.\d+)*)", str(text or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def latest_release(timeout=6):
    """The newest release as {version, url, notes}, or None if GitHub can't be reached.
    GOE_FAKE_LATEST=9.0.0 pretends a newer release exists (developer testing)."""
    fake = os.environ.get("GOE_FAKE_LATEST")
    if fake:
        return {"version": fake, "url": RELEASES_PAGE + "/latest", "notes": "Test notes.\n- First change"}
    request = urllib.request.Request(LATEST_URL, headers={"User-Agent": "GoE-Toolkit",
                                                          "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        if data.get("draft") or data.get("prerelease"):
            return None
        url = str(data.get("html_url") or "")
        if not url.startswith(f"https://github.com/{REPO}/"):
            url = RELEASES_PAGE + "/latest"
        return {"version": str(data.get("tag_name") or "").lstrip("v"), "url": url,
                "notes": str(data.get("body") or "")[:4000]}
    except (OSError, ValueError, AttributeError):
        return None


def check(skip_version=None):
    """{available, current, latest, url, notes}: available only for a newer version that was not skipped."""
    out = {"available": False, "current": VERSION}
    release = latest_release()
    if not release:
        return out
    out.update(latest=release["version"], url=release["url"], notes=release["notes"])
    newer = version_tuple(release["version"]) > version_tuple(VERSION)
    out["available"] = newer and release["version"] != skip_version
    return out
