"""Copy a film from a link the owner shared (Dropbox, Google Drive). Nothing else is fetchable.

YouTube and Hudl are deliberately absent: neither lets other apps download video.
"""
from __future__ import annotations

import os
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
from html import unescape
from pathlib import Path
from typing import Callable

from .video import VideoError

ALLOWED = ("www.dropbox.com", "dropbox.com", "drive.google.com", "drive.usercontent.google.com")
ALLOWED_SUFFIX = (".dropboxusercontent.com", ".dl.dropboxusercontent.com", ".googleusercontent.com")
MAX = 60 * 10 ** 9


def _ok(url: str) -> bool:
    u = urllib.parse.urlsplit(url); h = (u.hostname or "").lower()
    if os.environ.get("VK_TEST_FETCH_HOST") and u.netloc == os.environ["VK_TEST_FETCH_HOST"]: return True    # test suite only
    return u.scheme == "https" and u.port in (None, 443) and not u.username and (h in ALLOWED or h.endswith(ALLOWED_SUFFIX))


class _Redirect(urllib.request.HTTPRedirectHandler):
    """Every hop has to stay on the provider's own hosts, so a link can't point us at a private address."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _ok(newurl): raise VideoError("That link sends us to a site we don't fetch from. Share the file directly from Dropbox or Google Drive.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def drive_confirm(html: str) -> str | None:
    """Google shows a 'can't scan for viruses' form for big files; follow its download form."""
    f = re.search(r'<form[^>]+action="([^"]+)"[^>]*>(.*?)</form>', html, re.S)
    if not f or "download" not in f[1]: return None
    q = {k: unescape(v) for k, v in re.findall(r'<input[^>]+name="([^"]+)"[^>]+value="([^"]*)"', f[2])}
    return unescape(f[1]) + "?" + urllib.parse.urlencode(q)


def fetch(url: str, dst: Path, progress: Callable[[float], None] = lambda p: None, stop: Callable[[], bool] = lambda: False) -> int:
    """Download with resume. Returns size in bytes."""
    if not _ok(url): raise VideoError("We can only copy files from Dropbox or Google Drive links.")
    dst.parent.mkdir(parents=True, exist_ok=True, mode=0o700); tmp = dst.with_suffix(".part"); op = urllib.request.build_opener(_Redirect)
    for hop in range(3):
        have = tmp.stat().st_size if tmp.exists() else 0
        rq = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; film-import)", **({"Range": f"bytes={have}-"} if have else {})})
        try: r = op.open(rq, timeout=60)
        except urllib.error.HTTPError as e:
            if e.code == 416 and have: break
            if e.code in (401, 403, 404, 410): raise VideoError("The link isn't public or has expired. Set sharing to \"Anyone with the link\" and try again.") from None
            raise
        with r:
            if "text/html" in r.headers.get("Content-Type", ""):
                nxt = drive_confirm(r.read(2_000_000).decode("utf8", "replace"))
                if nxt and _ok(nxt) and nxt != url: url = nxt; continue
                raise VideoError("That link opens a web page, not a video file. Check that it's shared with \"Anyone with the link\" and isn't over its download limit.")
            if r.status != 206: have = 0
            total = have + int(r.headers.get("Content-Length") or 0)
            if total > MAX: raise VideoError("That file is over 60 GB.")
            if shutil.disk_usage(tmp.parent).free < total - have + 2 * 10 ** 9: raise VideoError(f"Not enough free disk space for this {total / 1e9:.0f} GB film.")
            with open(tmp, "ab" if have else "wb") as f:
                while b := r.read(1 << 20):
                    f.write(b); have += len(b)
                    if have > MAX: raise VideoError("That file is over 60 GB.")
                    if stop(): raise InterruptedError
                    if total: progress(have / total)
            if total and have != total: raise OSError("the download was cut off")       # retried later, resumes from here
        break
    else: raise VideoError("Google Drive keeps asking for confirmation. Download the file yourself and upload it here.")
    tmp.rename(dst); return dst.stat().st_size
