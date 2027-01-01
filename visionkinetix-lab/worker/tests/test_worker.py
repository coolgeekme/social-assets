"""Queue, retries, cancellation and deletion, against a real PostgreSQL. Skipped if none is reachable."""
import os
import time
import uuid
from pathlib import Path

import psycopg
import pytest

from vklab import worker as W
from vklab.pipeline import Result
from vklab.video import VideoError

BASE = os.environ.get("TEST_DATABASE_URL", "postgres://vklab:vklab@localhost:5432/postgres")
SQL = "\n".join(p.read_text() for p in sorted((Path(__file__).resolve().parents[2] / "web/db").glob("*.sql")))


@pytest.fixture(scope="module")
def url():
    name = f"vktest_{uuid.uuid4().hex[:8]}"
    try: admin = psycopg.connect(BASE, autocommit=True, connect_timeout=2)
    except psycopg.OperationalError: pytest.skip("no PostgreSQL")
    admin.execute(f"create database {name}"); u = BASE.rsplit("/", 1)[0] + "/" + name
    with psycopg.connect(u, autocommit=True) as c: c.execute(SQL)
    yield u
    admin.execute(f"drop database {name} with (force)"); admin.close()


@pytest.fixture
def env(url, tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", url); monkeypatch.setenv("VK_DATA_DIR", str(tmp_path)); monkeypatch.setenv("VK_RETRY_S", "0"); monkeypatch.delenv("STORAGE", raising=False)
    w = W.Worker(); w.db.execute("truncate users cascade"); yield w, tmp_path; w.db.close()


def film(w, tmp: Path, source="upload", key=True, **job):
    db = w.db; u = db.execute("insert into users (email, name, role, password_hash) values (%s, 'P', 'parent', 'x') returning id", (f"{uuid.uuid4().hex}@example.com",)).fetchone()["id"]
    a = db.execute("insert into athletes (owner_id, name, sport, position, level, jersey_number, consent_at, consent_version) values (%s, 'Test', 'basketball', 'PG', 'JV', '23', now(), 't') returning id", (u,)).fetchone()["id"]
    f = db.execute("insert into films (athlete_id, title, source, team_color, status, rights_confirmed_at) values (%s, 'vs Test', %s, 'white', 'queued', now()) returning id", (a, source)).fetchone()["id"]
    if key:
        p = tmp / f"films/{f}/source"; p.parent.mkdir(parents=True); p.write_bytes(b"x" * 5000); db.execute("update films set storage_key = %s where id = %s", (f"films/{f}/source", f))
    db.execute("insert into jobs (film_id) values (%s)", (f,))
    return f


def report(): return dict(sport="basketball", pipeline="t", coverage=dict(confirmed_s=100), skills=[], withheld=False, identity=[], observations=[dict(type="shot", skill="shooting", polarity=1, conf=.9, t0=1., t1=2., outcome="made", status="tested", note="n", detail={})])


def fake(result=None, error=None, seen=None, before=None):
    def run(path, prof, sport, work, fps, hooks, verdicts=None, **k):
        work.mkdir(parents=True, exist_ok=True); (work / "crops").mkdir(exist_ok=True); (work / "crops/1_1.jpg").write_bytes(b"frame")
        if seen is not None: seen.append((path, prof.number, verdicts))
        if before: before(hooks)
        if error: raise error
        return result or Result(report=report(), duration_s=60.)
    return run


def job(w, f): return w.db.execute("select j.*, f.status as film_status, f.storage_key, f.source_deleted_at from jobs j join films f on f.id = j.film_id where f.id = %s", (f,)).fetchone()
def left(tmp): return [p for p in tmp.rglob("*") if p.is_file()]


def test_success_saves_the_report_and_deletes_every_byte(env, monkeypatch):
    w, tmp = env; f = film(w, tmp); seen = []; monkeypatch.setattr(W, "run", fake(seen=seen)); assert w.once()
    j = job(w, f); assert (j["state"], j["film_status"], j["storage_key"]) == ("done", "ready", None) and j["source_deleted_at"]
    assert left(tmp) == [] and j["cleanup"]["verified"] and "film copy" in j["cleanup"]["removed"] and j["cleanup"]["bytes"] > 0
    assert w.db.execute("select count(*) as n from observations").fetchone()["n"] == 1 and seen[0][1] == "23"
    assert not w.once()


def test_original_in_the_film_folder_is_never_deleted(env, monkeypatch, tmp_path_factory):
    w, tmp = env; src = tmp_path_factory.mktemp("inbox") / "game.mp4"; src.write_bytes(b"precious"); f = film(w, tmp, "inbox", key=False)
    w.db.execute("update films set storage_key = %s where id = %s", (f"inbox:{src}", f)); monkeypatch.setattr(W, "run", fake()); w.once()
    assert src.read_bytes() == b"precious" and "wasn't touched" in job(w, f)["cleanup"]["original"] and left(tmp) == []


def test_crash_retries_then_fails_and_keeps_film_only_until_the_deadline(env, monkeypatch):
    w, tmp = env; f = film(w, tmp); monkeypatch.setattr(W, "run", fake(error=RuntimeError("boom")))
    w.once(); assert job(w, f)["state"] == "queued" and (tmp / f"work/{f}").exists()           # checkpoints survive a retry
    w.once(); w.once(); j = job(w, f); assert (j["state"], j["film_status"], j["attempts"]) == ("failed", "failed", 3) and (tmp / f"films/{f}/source").exists()
    assert w.janitor() == []; monkeypatch.setattr(W, "FAILED_TTL_H", 0); time.sleep(.01); assert w.janitor() and left(tmp) == [] and job(w, f)["cleanup"]["verified"]


def test_unreadable_video_fails_at_once_with_a_useful_message(env, monkeypatch):
    w, tmp = env; f = film(w, tmp); monkeypatch.setattr(W, "run", fake(error=VideoError("no readable video stream"))); w.once()
    j = job(w, f); assert j["state"] == "failed" and j["attempts"] == 1 and "no readable" in j["error"]


def test_dead_worker_is_taken_over_and_a_live_one_is_not(env, monkeypatch):
    w, tmp = env; f = film(w, tmp); monkeypatch.setattr(W, "run", fake())
    w.db.execute("update jobs set state = 'running', worker = 'dead:1', attempts = 1, lease_until = now() + interval '1 minute' where film_id = %s", (f,)); assert not w.once()
    w.db.execute("update jobs set lease_until = now() - interval '1 second' where film_id = %s", (f,)); assert w.once() and job(w, f)["state"] == "done"


def test_cancel_mid_run_saves_nothing_and_clears_scratch(env, monkeypatch):
    w, tmp = env; f = film(w, tmp); monkeypatch.setattr(W, "LEASE_S", 2)
    def cancel(h):
        w.db.execute("update jobs set state = 'canceled' where film_id = %s", (f,))
        for _ in range(40): time.sleep(.1); h.stop()
        raise AssertionError("never noticed")
    monkeypatch.setattr(W, "run", fake(before=cancel)); w.once()
    assert job(w, f)["state"] == "canceled" and not (tmp / f"work/{f}").exists() and w.db.execute("select count(*) as n from assessments").fetchone()["n"] == 0


def test_shutdown_requeues_without_using_up_a_try(env, monkeypatch):
    w, tmp = env; f = film(w, tmp)
    def bye(h): w.quit = True; h.progress("perceive", .4, "x")
    monkeypatch.setattr(W, "run", fake(before=bye)); w.once(); j = job(w, f); assert j["state"] == "queued" and j["attempts"] == 0 and (tmp / f"work/{f}").exists()


def test_confirmation_round_trip(env, monkeypatch):
    w, tmp = env; f = film(w, tmp); seen = []; crop = tmp / "c.jpg"; crop.write_bytes(b"jpg")
    monkeypatch.setattr(W, "run", fake(Result(needs_confirmation=True, candidates=[dict(sid=4, t=1., seconds=9., number=None, p=.4, path=str(crop)), dict(sid=7, t=2., seconds=9., number="11", p=.1, path=str(crop))], duration_s=60.), seen=seen)); w.once(); crop.unlink()
    j = job(w, f); assert j["state"] == "needs_confirmation" and j["film_status"] == "needs_confirmation" and (tmp / f"films/{f}/candidates/4.jpg").exists() and not w.once()
    w.db.execute("update candidates set verdict = case when sid = 4 then 1 else -1 end"); w.db.execute("update jobs set state = 'queued'"); monkeypatch.setattr(W, "run", fake(seen=seen)); w.once()
    assert seen[-1][2] == {4: 1, 7: -1} and job(w, f)["state"] == "done" and left(tmp) == [] and w.db.execute("select count(*) as n from candidates").fetchone()["n"] == 0


def test_report_appears_only_after_the_film_is_gone(env, monkeypatch):
    w, tmp = env; f = film(w, tmp); monkeypatch.setattr(W, "run", fake()); real = W.Worker.cleanup; seen = []
    monkeypatch.setattr(W.Worker, "cleanup", lambda self, fid: (seen.append((job(w, f)["film_status"], job(w, f)["stage"])), real(self, fid))[1]); w.once()
    assert seen == [("processing", "delete")] and job(w, f)["film_status"] == "ready" and job(w, f)["cleanup"]["verified"] and left(tmp) == []


def test_janitor_finishes_a_deletion_that_was_interrupted(env, monkeypatch):
    w, tmp = env; f = film(w, tmp); monkeypatch.setattr(W, "run", fake()); real = W.Worker.cleanup
    def broken(*a): raise OSError("disk went away")
    monkeypatch.setattr(W.Worker, "cleanup", broken); w.once(); assert left(tmp) and job(w, f)["film_status"] == "processing"       # no report while the film exists
    w.db.execute("update jobs set lease_until = now() - interval '1 second'"); assert not w.once()                                # and no second analysis
    monkeypatch.setattr(W.Worker, "cleanup", real); assert w.janitor() and left(tmp) == []
    j = job(w, f); assert j["cleanup"]["verified"] and (j["state"], j["film_status"]) == ("done", "ready") and w.db.execute("select count(*) as n from assessments").fetchone()["n"] == 1


def test_janitor_removes_leftovers_of_deleted_films_and_stale_uploads(env, monkeypatch):
    w, tmp = env; (tmp / "work/gone/crops").mkdir(parents=True); (tmp / "work/gone/crops/a.jpg").write_bytes(b"x"); (tmp / "films/gone").mkdir(parents=True); (tmp / "films/gone/source").write_bytes(b"x")
    f = film(w, tmp); w.db.execute("delete from jobs"); w.db.execute("update films set status = 'uploading'"); w.db.execute("insert into uploads (film_id, adapter, storage_key, filename, fingerprint, size_bytes, part_size, updated_at) values (%s, 'local', 'k', 'a', 'b', 1, 1, now() - interval '4 days')", (f,))
    assert len(w.janitor()) == 3 and left(tmp) == [] and w.db.execute("select status from films where id = %s", (f,)).fetchone()["status"] == "awaiting_file"


def owner(w, f): return w.db.execute("select a.owner_id as o, a.id as a from films f join athletes a on a.id = f.athlete_id where f.id = %s", (f,)).fetchone()


def test_one_family_cannot_hold_up_everyone_else(env):
    w, tmp = env; a1, a2, b = film(w, tmp), film(w, tmp), film(w, tmp); w.db.execute("update films set athlete_id = %s where id = %s", (owner(w, a1)["a"], a2))
    for i, f in enumerate((a1, a2, b)): w.db.execute("update jobs set run_after = now() - make_interval(mins => %s) where film_id = %s", (30 - i, f))
    got = [w.db.execute(W.CLAIM, dict(me=f"w{i}", lease=60)).fetchone()["film_id"] for i in range(3)]; assert got == [a1, b, a2]       # b arrived last, but a already has one running


def test_an_unreadable_file_is_not_counted_against_the_family(env, monkeypatch):
    w, tmp = env; bad, crash = film(w, tmp), film(w, tmp)
    for f in (bad, crash): w.db.execute("insert into film_uses (film_id, owner_id) values (%s, %s)", (f, owner(w, f)["o"]))
    w.db.execute("update jobs set run_after = now() - interval '1 hour' where film_id = %s", (bad,)); monkeypatch.setattr(W, "run", fake(error=VideoError("no"))); w.once()
    w.db.execute("update jobs set max_attempts = 1"); monkeypatch.setattr(W, "run", fake(error=RuntimeError("x"))); w.once()
    assert [r["film_id"] for r in w.db.execute("select film_id from film_uses")] == [crash]


def test_a_running_analyzer_checks_in(env):
    w, _ = env; W.seen(w.db); W.seen(w.db); assert w.db.execute("select count(*) as n from workers where seen_at > now() - interval '1 minute'").fetchone()["n"] == 1
