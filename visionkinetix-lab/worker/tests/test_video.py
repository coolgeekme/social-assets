"""Anyone can upload a file to a public site, so the video reader has to refuse anything that isn't plainly a video."""
import os
import subprocess

import pytest

from vklab import video
from vklab.video import VideoError, frames, probe


@pytest.fixture(scope="module")
def clips(tmp_path_factory):
    d = tmp_path_factory.mktemp("clips"); mp4 = d / "a.mp4"
    subprocess.check_call(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=15", "-f", "lavfi", "-i", "sine", "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(mp4)])
    for e in ("ts", "mkv", "mov"): subprocess.check_call(["ffmpeg", "-v", "error", "-i", str(mp4), "-c", "copy", str(d / f"a.{e}")])
    subprocess.check_call(["ffmpeg", "-v", "error", "-i", str(mp4), "-c:v", "mpeg4", "-c:a", "mp3", str(d / "a.avi")]); return d


@pytest.mark.parametrize("e", ["mp4", "mov", "mkv", "ts", "avi"])
def test_real_recordings_open_whatever_they_are_named(clips, e, tmp_path):
    f = tmp_path / "source"; f.write_bytes((clips / f"a.{e}").read_bytes())
    assert abs(probe(str(f)).duration - 2) < .2 and sum(1 for _ in frames(str(f), 5, (160, 90))) >= 10


@pytest.mark.parametrize("name", ["source", "source.m3u8", "source.mp4"])
@pytest.mark.parametrize("text", ["ffconcat version 1.0\nfile {f}\nduration 2\n", "#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\n{f}\n#EXT-X-ENDLIST\n", "#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\nhttp://127.0.0.1:9/x.ts\n#EXT-X-ENDLIST\n"])
def test_a_list_posing_as_a_video_cannot_open_other_files(clips, tmp_path, name, text):
    (tmp_path / "other.ts").write_bytes((clips / "a.ts").read_bytes()); f = tmp_path / name; f.write_text(text.format(f="other.ts"))
    with pytest.raises(VideoError): probe(str(f))
    with pytest.raises(VideoError): list(frames(str(f), 5, (160, 90)))


def test_length_limit(clips, monkeypatch):
    monkeypatch.setattr(video, "MAX_HOURS", 1 / 3600)
    with pytest.raises(VideoError, match="Split it"): probe(str(clips / "a.mp4"))


def test_a_stuck_file_is_given_up_on(tmp_path, monkeypatch):
    f = tmp_path / "pipe"; os.mkfifo(f); monkeypatch.setattr(video, "STALL_S", .4)      # opens, then never sends anything
    with pytest.raises(OSError, match="stopped sending"): list(frames(str(f), 5, (160, 90)))
    with pytest.raises(VideoError, match="too long"): probe(str(f))


def test_ffmpeg_never_sees_our_secrets(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "x"); monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "x"); e = video._env(); assert "PATH" in e and not {"DATABASE_URL", "S3_SECRET_ACCESS_KEY"} & set(e)
