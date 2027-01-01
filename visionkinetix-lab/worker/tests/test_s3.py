"""S3 mode against a local S3-compatible server (moto). Nothing leaves the machine. No real bucket has been used yet."""
import subprocess

import pytest

moto = pytest.importorskip("moto.server")


@pytest.fixture(scope="module")
def s3():
    from moto.server import ThreadedMotoServer
    import boto3, os
    srv = ThreadedMotoServer(port=0); srv.start(); host, port = srv.get_host_and_port(); url = f"http://127.0.0.1:{port}"
    env = dict(STORAGE="s3", S3_BUCKET="vk-test", S3_REGION="us-east-1", S3_ENDPOINT=url, S3_ACCESS_KEY_ID="test", S3_SECRET_ACCESS_KEY="test"); old = {k: os.environ.get(k) for k in env}; os.environ.update(env)
    boto3.client("s3", endpoint_url=url, region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test").create_bucket(Bucket="vk-test")
    from vklab.storage import storage
    yield storage("s3")
    srv.stop()
    for k, v in old.items(): os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)


def test_read_over_signed_url_and_delete_everything(s3, tmp_path):
    from vklab.video import frames, probe, work_size
    f = tmp_path / "a.mp4"; subprocess.check_call(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30:duration=2", "-pix_fmt", "yuv420p", str(f)])
    s3.put("films/one/source", f.read_bytes()); s3.put("films/one/thumb.jpg", b"x"); s3.put("films/two/source", b"y"); assert s3.films() == ["one", "two"]
    url = s3.source("films/one/source"); p = probe(url); assert abs(p.duration - 2) < .1 and sum(1 for _ in frames(url, 15, work_size(p))) in (30, 31)
    assert s3.remove("films/one") == f.stat().st_size + 1 and s3.films() == ["two"]


def test_delete_also_drops_parts_of_an_unfinished_upload(s3):
    u = s3.c.create_multipart_upload(Bucket="vk-test", Key="films/half/source")["UploadId"]; s3.c.upload_part(Bucket="vk-test", Key="films/half/source", UploadId=u, PartNumber=1, Body=b"z" * 100)
    assert s3.c.list_multipart_uploads(Bucket="vk-test", Prefix="films/half/").get("Uploads"); s3.remove("films/half"); assert not s3.c.list_multipart_uploads(Bucket="vk-test", Prefix="films/half/").get("Uploads")
