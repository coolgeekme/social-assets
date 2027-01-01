"""Link import: resume, refusals and redirects, against a local server."""
import http.server
import threading

import pytest

from vklab.fetch import _ok, drive_confirm, fetch
from vklab.video import VideoError

DATA = bytes(range(256)) * 9000


class H(http.server.BaseHTTPRequestHandler):
    cut, hits = 0, []
    def log_message(self, *a): pass
    def do_GET(self):
        H.hits.append((self.path, self.headers.get("Range"), self.headers.get("User-Agent")))
        if self.path == "/page": self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(b"<html>Sign in</html>"); return
        if self.path == "/away": self.send_response(302); self.send_header("Location", "http://169.254.169.254/latest"); self.end_headers(); return
        if self.path == "/gone": self.send_error(404); return
        a = int(self.headers["Range"][6:-1]) if self.headers.get("Range") else 0
        self.send_response(206 if a else 200); self.send_header("Content-Type", "video/mp4"); self.send_header("Content-Length", str(len(DATA) - a)); self.end_headers()
        b = DATA[a:]; n = H.cut; H.cut = 0
        try: self.wfile.write(b[:n] if n else b)
        except OSError: pass
        if n: self.connection.close()


@pytest.fixture
def host(monkeypatch):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); H.hits.clear(); H.cut = 0
    h = f"127.0.0.1:{s.server_port}"; monkeypatch.setenv("VK_TEST_FETCH_HOST", h); monkeypatch.setenv("no_proxy", "127.0.0.1"); yield f"http://{h}"; s.shutdown()


def test_download(host, tmp_path): assert fetch(host + "/film", tmp_path / "a/source") == len(DATA) and (tmp_path / "a/source").read_bytes() == DATA


def test_resumes_after_a_cut(host, tmp_path):
    H.cut = 1_000_000
    with pytest.raises(Exception): fetch(host + "/film", tmp_path / "source")
    assert (tmp_path / "source.part").stat().st_size > 0 and not (tmp_path / "source").exists(); fetch(host + "/film", tmp_path / "source")
    assert (tmp_path / "source").read_bytes() == DATA and H.hits[-1][1].startswith("bytes=")


@pytest.mark.parametrize("p,msg", [("/page", "web page"), ("/gone", "isn't public"), ("/away", "don't fetch from")])
def test_refusals(host, tmp_path, p, msg):
    with pytest.raises(VideoError, match=msg): fetch(host + p, tmp_path / "source")


@pytest.mark.parametrize("u", ["http://www.dropbox.com/a", "https://www.youtube.com/watch?v=x", "https://localhost/a", "https://10.0.0.1/a", "https://dropbox.com.evil.com/a", "https://evil.com/dropbox.com", "https://www.dropbox.com:22/a", "file:///etc/passwd"])
def test_only_listed_hosts(u): assert not _ok(u)


def test_drive_big_file_form():
    html = '<form id="download-form" action="https://drive.usercontent.google.com/download" method="get"><input type="hidden" name="id" value="ABC"><input type="hidden" name="confirm" value="t"><input type="hidden" name="uuid" value="u-1"></form>'
    u = drive_confirm(html); assert u == "https://drive.usercontent.google.com/download?id=ABC&confirm=t&uuid=u-1" and _ok(u)
