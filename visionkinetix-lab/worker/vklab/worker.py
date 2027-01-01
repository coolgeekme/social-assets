"""Background job runner: claims films from Postgres, analyzes them, stores the result, deletes the film.

State lives in Postgres and checkpoints on disk, so killing this process at any point is safe: the
lease expires, another run claims the job, and it continues from the last finished minute of film.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import threading
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from . import __version__
from .fetch import fetch
from .identity import Profile
from .pipeline import Hooks, run
from .storage import _size, data_dir, storage
from .video import VideoError

LEASE_S = int(os.environ.get("VK_LEASE_S", 60))
FAILED_TTL_H = float(os.environ.get("VK_FAILED_TTL_HOURS", 24))
CONFIRM_TTL_H = float(os.environ.get("VK_CONFIRM_TTL_HOURS", 168))
UPLOAD_TTL_H = float(os.environ.get("VK_UPLOAD_TTL_HOURS", 72))
ME = f"{socket.gethostname()}:{os.getpid()}"


def connect() -> psycopg.Connection:
    return psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, row_factory=dict_row, prepare_threshold=None, connect_timeout=15)    # no prepared statements: hosted databases often sit behind a pooler that drops them


def work_dir(film_id) -> Path: return data_dir() / "work" / str(film_id)


CLAIM = """
update jobs set state = 'running', worker = %(me)s, attempts = attempts + 1, lease_until = now() + make_interval(secs => %(lease)s), started_at = coalesce(started_at, now()), error = null, error_code = null
where id = (select id from jobs where (state = 'queued' and run_after <= now()) or (state = 'running' and stage is distinct from 'delete' and lease_until < now() and attempts < max_attempts)
            order by (select count(*) from jobs r join films rf on rf.id = r.film_id join athletes ra on ra.id = rf.athlete_id
                      where r.state = 'running' and r.lease_until > now() and ra.owner_id = (select a.owner_id from films f join athletes a on a.id = f.athlete_id where f.id = jobs.film_id)), run_after
            limit 1 for update skip locked)
returning *"""


def seen(db: psycopg.Connection) -> None:
    db.execute("insert into workers (name, version) values (%s, %s) on conflict (name) do update set seen_at = now(), version = excluded.version", (ME, __version__))


class Lost(InterruptedError):
    """The job was canceled, deleted or taken over."""


class Lease(threading.Thread):
    """Heartbeat on its own connection. Notices cancellation within a few seconds."""
    def __init__(self, job_id):
        super().__init__(daemon=True); self.id, self.lost, self.end = job_id, False, threading.Event(); self.state: dict | None = None; self.start()

    def run(self):
        db = None
        while not self.end.wait(min(5., LEASE_S / 4)):
            try:
                db = db or connect(); s = self.state or {}
                r = db.execute("update jobs set lease_until = now() + make_interval(secs => %s), stage = coalesce(%s, stage), progress = greatest(progress, coalesce(%s, 0)), message = coalesce(%s, message) where id = %s and worker = %s and state = 'running' returning 1",
                               (LEASE_S, s.get("stage"), s.get("p"), s.get("msg"), self.id, ME)).fetchone()
                if r is None: self.lost = True; return
                seen(db)
            except psycopg.Error: db = None        # database hiccup: keep working, try again next beat
        if db: db.close()


class Worker:
    def __init__(self, fps: float | None = None, threads: int | None = None):
        self.db = connect(); self.quit = False
        self.fps = fps or float(os.environ.get("VK_FPS", 15)); self.threads = threads

    def once(self) -> bool:
        job = self.db.execute(CLAIM, dict(me=ME, lease=LEASE_S)).fetchone()
        if not job: return False
        film = self.db.execute("select f.*, a.sport, a.jersey_number, a.shoe_color, a.sleeve from films f join athletes a on a.id = f.athlete_id where f.id = %s", (job["film_id"],)).fetchone()
        self.db.execute("update films set status = 'processing' where id = %s", (film["id"],))
        lease = Lease(job["id"]); print(f"[{film['id']}] attempt {job['attempts']}: {film['title']}", flush=True)
        try: self.process(job, film, lease)
        except Lost: print(f"[{film['id']}] canceled", flush=True); shutil.rmtree(work_dir(film["id"]), ignore_errors=True)
        except InterruptedError: self.db.execute("update jobs set state = 'queued', attempts = attempts - 1, lease_until = null where id = %s and worker = %s and state = 'running'", (job["id"], ME))
        except VideoError as e: self.fail(job, film, "bad_video", str(e), final=True)
        except Exception as e:
            traceback.print_exc(); self.fail(job, film, "crash", f"The analyzer hit a problem ({type(e).__name__}).", final=job["attempts"] >= job["max_attempts"])
        finally: lease.end.set()
        return True

    # -- one job
    def process(self, job: dict, film: dict, lease: Lease) -> None:
        fid = film["id"]; work = work_dir(fid); st = storage(); t0 = time.time(); last = [0.]

        def stop() -> bool:
            if lease.lost: raise Lost
            return self.quit
        def progress(stage, p, msg):
            lease.state = dict(stage=stage, p=float(p), msg=msg)
            if stop(): raise InterruptedError
            if time.time() - last[0] > 1:
                last[0] = time.time(); self.db.execute("update jobs set stage = %s, progress = greatest(progress, %s), message = %s where id = %s and worker = %s and state = 'running'", (stage, float(p), msg, job["id"], ME))

        key = film["storage_key"]
        if not key and film["source"] == "link" and film["provider"] in ("dropbox", "google_drive"):
            key = f"films/{fid}/source"; name = {"dropbox": "Dropbox", "google_drive": "Google Drive"}[film["provider"]]
            loc = data_dir() / key                       # links are always copied to this machine, never to a bucket
            progress("fetch", 0., f"Copying from {name}")
            if not loc.exists(): fetch(film["source_url"], loc, lambda p: progress("fetch", 0., f"Copying from {name}: {p:.0%}"), stop)
            self.db.execute("update films set storage_key = %s, size_bytes = %s, source_deleted_at = null where id = %s", (key, loc.stat().st_size, fid)); path = str(loc)
        elif key and key.startswith("inbox:"): path = key[6:]
        elif key: path = str(data_dir() / key) if film["source"] == "link" else st.source(key)
        else: raise VideoError("The film file is missing. Add it again.")
        if not path.startswith("http") and not Path(path).exists(): raise VideoError("The film file is missing. Add it again.")

        prof = Profile(film["jersey_number"], film["team_color"], film["opponent_color"], film["shoe_color"], film["sleeve"])
        v = {r["sid"]: r["verdict"] for r in self.db.execute("select sid, verdict from candidates where film_id = %s and verdict <> 0", (fid,))}
        R = run(path, prof, film["sport"], work, self.fps, Hooks(progress, stop), v or None, threads=self.threads)
        if stop(): raise InterruptedError
        if R.needs_confirmation: return self.ask(job, film, R, st)

        timings = {**(job["timings"] or {}), **{k: max(x, (job["timings"] or {}).get(k, 0)) for k, x in R.timings.items()}}
        with self.db.transaction():
            own = self.db.execute("select 1 from jobs where id = %s and worker = %s and state = 'running' for update", (job["id"], ME)).fetchone()
            if not own: raise Lost
            self.save(film, R)
            self.db.execute("update jobs set stage = 'delete', progress = .99, message = 'Deleting the film', timings = %s where id = %s", (json.dumps(timings), job["id"]))
            self.db.execute("update films set duration_s = %s where id = %s", (R.duration_s, fid))
        # The analysis is safe now, so nothing below may send the job back for another try. The janitor finishes an interrupted deletion.
        try: self.finish(fid); print(f"[{fid}] done in {time.time() - t0:.0f}s", flush=True)
        except Exception: traceback.print_exc()

    def finish(self, fid) -> None:
        """Delete the film, then show the report. In that order, so a report on screen means the film is gone."""
        self.cleanup(fid)
        with self.db.transaction():
            self.db.execute("update jobs set state = 'done', stage = 'done', progress = 1, message = 'Report ready', finished_at = now(), lease_until = null where film_id = %s and state = 'running' and stage = 'delete'", (fid,))
            self.db.execute("update films set status = 'ready' where id = %s and status = 'processing'", (fid,))

    def save(self, film: dict, R) -> None:
        r = R.report; self.db.execute("delete from assessments where film_id = %s", (film["id"],))
        cov = {**r["coverage"], "identity": r["identity"][:400]}
        a = self.db.execute("insert into assessments (film_id, athlete_id, sport, pipeline, coverage, skills, withheld) values (%s,%s,%s,%s,%s,%s,%s) returning id",
                            (film["id"], film["athlete_id"], r["sport"], r["pipeline"], json.dumps(cov), json.dumps(r["skills"]), r["withheld"])).fetchone()["id"]
        with self.db.cursor() as c:
            c.executemany("insert into observations (assessment_id, type, skill, polarity, conf, t0, t1, outcome, status, note, detail) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                          [(a, o["type"], o["skill"], o["polarity"], o["conf"], o["t0"], o["t1"], o["outcome"], o["status"], o["note"], json.dumps(o["detail"])) for o in r["observations"]])

    def ask(self, job: dict, film: dict, R, st) -> None:
        fid = film["id"]
        with self.db.transaction():
            self.db.execute("delete from candidates where film_id = %s", (fid,))
            for c in R.candidates:
                k = f"films/{fid}/candidates/{c['sid']}.jpg"; st.put(k, Path(c["path"]).read_bytes())
                self.db.execute("insert into candidates (film_id, sid, t, seconds, number, p, image_key) values (%s,%s,%s,%s,%s,%s,%s)", (fid, c["sid"], c["t"], c["seconds"], c["number"], c["p"], k))
            self.db.execute("update jobs set state = 'needs_confirmation', lease_until = null, message = 'Point out the athlete once', timings = %s, progress = greatest(progress, .95) where id = %s and worker = %s", (json.dumps(R.timings), job["id"], ME))
            self.db.execute("update films set status = 'needs_confirmation', duration_s = %s where id = %s", (R.duration_s, fid))

    def fail(self, job: dict, film: dict, code: str, msg: str, final: bool) -> None:
        if final:
            if code == "bad_video": self.db.execute("delete from film_uses where film_id = %s", (film["id"],))      # an unreadable file doesn't use up one of the family's films
            self.db.execute("update jobs set state = 'failed', error_code = %s, error = %s, finished_at = now(), lease_until = null where id = %s and worker = %s", (code, msg, job["id"], ME))
            self.db.execute("update films set status = 'failed' where id = %s", (film["id"],)); shutil.rmtree(work_dir(film["id"]), ignore_errors=True)
        else:
            self.db.execute("update jobs set state = 'queued', run_after = now() + make_interval(secs => %s), lease_until = null, error_code = %s, error = %s, message = 'Hit a snag. Trying again shortly' where id = %s and worker = %s",
                            (float(os.environ.get("VK_RETRY_S", 20)) * 2 ** (job["attempts"] - 1), code, msg, job["id"], ME))
        print(f"[{film['id']}] {'failed' if final else 'will retry'}: {code} {msg}", flush=True)

    # -- deletion
    def cleanup(self, fid) -> dict:
        """Delete our copy of the film, all frames and all crops, check they're gone, and record it."""
        f = self.db.execute("select storage_key, source from films where id = %s", (fid,)).fetchone(); removed, n = [], 0
        inbox = bool(f and (f["storage_key"] or "").startswith("inbox:"))
        w = work_dir(fid)
        if w.exists():
            n += _size(w); shutil.rmtree(w); removed.append("frames and player crops")
        b = storage("local").remove(f"films/{fid}"); b += storage().remove(f"films/{fid}") if os.environ.get("STORAGE") == "s3" else 0
        if b: n += b
        if b and not inbox: removed.append("film copy")
        ok = not w.exists() and not (data_dir() / "films" / str(fid)).exists()
        rec = dict(at=datetime.now(timezone.utc).isoformat(timespec="seconds"), removed=removed, bytes=n, original="The original in your film folder wasn't touched" if inbox else None, verified=ok)
        self.db.execute("delete from candidates where film_id = %s", (fid,))
        self.db.execute("update films set storage_key = null, source_deleted_at = now() where id = %s", (fid,))
        self.db.execute("update jobs set cleanup = %s where film_id = %s", (json.dumps(rec), fid)); return rec

    def janitor(self) -> list[str]:
        """Everything that could leave film behind: crashes between save and delete, abandoned or failed jobs, deleted films."""
        out = []
        for r in self.db.execute("select film_id as id from jobs where state = 'running' and stage = 'delete' and lease_until < now()"): self.finish(r["id"]); out.append(f"finished {r['id']}")
        for r in self.db.execute("select j.film_id as id from jobs j join films f on f.id = j.film_id where j.state = 'failed' and j.cleanup is null and j.finished_at < now() - make_interval(secs => %s)", (FAILED_TTL_H * 3600,)): self.cleanup(r["id"]); out.append(f"failed {r['id']}")
        for r in self.db.execute("select film_id as id from jobs where state = 'running' and lease_until < now() and attempts >= max_attempts"):
            self.db.execute("update jobs set state = 'failed', error_code = 'crash', error = 'The analyzer stopped three times on this film.', finished_at = now() where film_id = %s", (r["id"],))
            self.db.execute("update films set status = 'failed' where id = %s", (r["id"],)); out.append(f"gave up {r['id']}")
        for r in self.db.execute("select f.id from films f join jobs j on j.film_id = f.id where f.status = 'needs_confirmation' and j.finished_at is null and j.started_at < now() - make_interval(secs => %s)", (CONFIRM_TTL_H * 3600,)):
            self.db.execute("update jobs set state = 'failed', error_code = 'confirm_expired', error = 'Nobody picked the athlete in time, so the film was deleted.', finished_at = now() where film_id = %s", (r["id"],))
            self.db.execute("update films set status = 'failed' where id = %s", (r["id"],)); self.cleanup(r["id"]); out.append(f"unanswered {r['id']}")
        for r in self.db.execute("select film_id as id, adapter from uploads where completed_at is null and updated_at < now() - make_interval(secs => %s)", (UPLOAD_TTL_H * 3600,)):
            storage(r["adapter"]).remove(f"films/{r['id']}"); self.db.execute("delete from film_uses where film_id = %s", (r["id"],)); self.db.execute("delete from uploads where film_id = %s", (r["id"],))
            self.db.execute("update films set status = 'awaiting_file' where id = %s and status = 'uploading'", (r["id"],)); out.append(f"abandoned upload {r['id']}")
        self.db.execute("delete from rate_hits where at < now() - interval '1 day'"); self.db.execute("delete from email_tokens where expires_at < now()"); self.db.execute("delete from workers where seen_at < now() - interval '1 day'")
        known = {str(r["id"]) for r in self.db.execute("select id from films")}; w = data_dir() / "work"
        for d in (w.iterdir() if w.exists() else []):
            if d.name not in known: shutil.rmtree(d, ignore_errors=True); out.append(f"orphan work {d.name}")
        for d in storage("local").films():
            if d not in known: storage("local").remove(f"films/{d}"); out.append(f"orphan film {d}")
        return out

    def loop(self, poll: float = 2.) -> None:
        def bye(*_): self.quit = True; print("stopping after this step; progress is saved", flush=True)
        signal.signal(signal.SIGTERM, bye); signal.signal(signal.SIGINT, bye)
        print(f"worker {ME} v{__version__} | storage {os.environ.get('STORAGE', 'local')} | data {data_dir()}", flush=True); nxt = 0.
        while not self.quit:
            try:
                if time.time() > nxt:
                    seen(self.db)
                    for x in self.janitor(): print("cleaned:", x, flush=True)
                    nxt = time.time() + 60
                if not self.once(): time.sleep(poll)
            except psycopg.OperationalError as e:
                print("database unavailable, retrying:", str(e).splitlines()[0], flush=True); time.sleep(5)
                try: self.db = connect()
                except psycopg.Error: pass
