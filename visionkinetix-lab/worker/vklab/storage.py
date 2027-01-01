"""Where temporary film lives. Mirrors web/src/lib/storage: same keys, same two adapters."""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def data_dir() -> Path:
    return Path(os.environ.get("VK_DATA_DIR") or Path(__file__).resolve().parents[2] / ".data").resolve()


def _size(p: Path) -> int:
    """Bytes really on disk (an unfinished upload is a sparse file)."""
    fs = [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file()]
    return sum(f.stat().st_blocks * 512 for f in fs)


class Local:
    name = "local"

    def path(self, key: str) -> Path:
        b = data_dir(); p = (b / key).resolve()
        if b not in p.parents: raise ValueError("storage key escapes the data directory")
        return p

    def source(self, key: str) -> str: return str(self.path(key))

    def put(self, key: str, data: bytes) -> None:
        p = self.path(key); p.parent.mkdir(parents=True, exist_ok=True, mode=0o700); p.write_bytes(data)

    def remove(self, prefix: str) -> int:
        """Delete and verify. Returns bytes freed; raises if anything is left."""
        p = self.path(prefix)
        if not p.exists(): return 0
        n = _size(p); shutil.rmtree(p) if p.is_dir() else p.unlink()
        if p.exists(): raise OSError(f"could not delete {prefix}")
        return n

    def films(self) -> list[str]:
        p = data_dir() / "films"; return [d.name for d in p.iterdir() if d.is_dir()] if p.exists() else []


class S3:
    """Any S3-compatible private bucket. The worker streams from a signed URL, so no full local copy is made."""
    name = "s3"

    def __init__(self):
        import boto3
        from botocore.config import Config
        self.bucket = os.environ["S3_BUCKET"]
        self.c = boto3.client("s3", region_name=os.environ.get("S3_REGION", "auto"), endpoint_url=os.environ.get("S3_ENDPOINT") or None,
                              aws_access_key_id=os.environ.get("S3_ACCESS_KEY_ID"), aws_secret_access_key=os.environ.get("S3_SECRET_ACCESS_KEY"), config=Config(signature_version="s3v4"))

    def source(self, key: str) -> str:
        return self.c.generate_presigned_url("get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=7 * 86400 - 60)

    def put(self, key: str, data: bytes) -> None: self.c.put_object(Bucket=self.bucket, Key=key, Body=data)

    def remove(self, prefix: str) -> int:
        n = 0
        while True:
            r = self.c.list_objects_v2(Bucket=self.bucket, Prefix=prefix + "/").get("Contents", [])
            if not r: break
            n += sum(o["Size"] for o in r); self.c.delete_objects(Bucket=self.bucket, Delete={"Objects": [{"Key": o["Key"]} for o in r]})
        for u in self.c.list_multipart_uploads(Bucket=self.bucket, Prefix=prefix + "/").get("Uploads", []):      # parts of an unfinished upload don't show up as files, but they're still film
            self.c.abort_multipart_upload(Bucket=self.bucket, Key=u["Key"], UploadId=u["UploadId"])
        return n

    def films(self) -> list[str]:
        out, tok = set(), None
        while True:
            r = self.c.list_objects_v2(Bucket=self.bucket, Prefix="films/", Delimiter="/", **({"ContinuationToken": tok} if tok else {}))
            out |= {p["Prefix"].split("/")[1] for p in r.get("CommonPrefixes", [])}; tok = r.get("NextContinuationToken")
            if not tok: return sorted(out)


def storage(name: str | None = None):
    return S3() if (name or os.environ.get("STORAGE", "local")) == "s3" else Local()
