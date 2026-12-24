import hashlib
import json
from types import SimpleNamespace

import httpx
import pytest
from PIL import Image

import agent


@pytest.fixture
def cli(admin_client):
    key = admin_client.post("/api/v1/api-keys", json={"name": "Agent", "scopes": ["write"]}).json()[
        "full_key"
    ]
    admin_client.post("/api/v1/auth/logout")
    admin_client.headers["X-API-Key"] = key
    admin_client.base_url = "http://testserver/api/v1/"

    def invoke(*argv):
        return agent.run(admin_client, agent.parse_args(argv))

    return invoke


def test_agent_workflow(cli, tmp_path, capsys, client):
    args = ("create", "--title", "Winter", "--stage", "Final", "--artist", "Star")
    assert cli(*args)["body"]["visibility_override"] == "private"
    assert cli("search") == []
    item = cli(*args, "--apply")
    assert item["effective_visibility"] == "private"
    cid = str(item["id"])
    node = next(n for n in item["nodes"] if not n["is_detached"])
    assert cli("taxonomy")["artists"][0]["name"] == "Star"
    assert cli("search", "--artists", "Star", "--tags", "__none__")[0]["id"] == item["id"]
    assert cli("update", cid, "--tag", "Snow")["body"] == {"tag_names": ["Snow"]}
    assert cli("show", cid)["tags"] == []
    assert cli("update", cid, "--tag", "Snow", "--apply")["artists"] == ["Star"]

    path = tmp_path / "雪.png"
    Image.new("RGB", (10, 20)).save(path)
    upload = ("upload", cid, str(node["id"]), str(path))
    preview = cli(*upload)
    assert preview["stage"] == "Final"
    assert preview["transport"] == "proxy"
    with pytest.raises(ValueError, match="regular file"):
        cli(*upload, str(tmp_path / "missing"), "--apply")
    with pytest.raises(ValueError, match="Duplicate"):
        cli(*upload, str(path), "--apply")
    with pytest.raises(ValueError, match="regular stage"):
        cli("upload", cid, "9999", str(path), "--apply")
    assert all(not n["files"] for n in cli("show", cid)["nodes"])
    cli(*upload, "--apply")
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["file"]["width"] == 10
    assert receipt["name"] == path.name
    assert cli("show", cid)["cover"]["file_id"] == receipt["file"]["id"]
    client.headers.pop("X-API-Key")
    assert client.get(f"commissions/{cid}").status_code == 404
    with pytest.raises(ValueError, match="rejected"):
        cli("status")


def test_configuration(tmp_path, monkeypatch):
    config = tmp_path / "config" / "agent.json"
    monkeypatch.setattr(agent, "CONFIG", config)
    monkeypatch.delenv("CMGR_AGENT_URL", raising=False)
    monkeypatch.delenv("CMGR_AGENT_KEY", raising=False)
    monkeypatch.setattr(agent.getpass, "getpass", lambda _: "cmgr_dummy")
    monkeypatch.setattr(agent, "check_key", lambda _: {"can_write": True})
    agent.configure("https://gallery.example")
    if agent.os.name == "posix":
        assert config.stat().st_mode & 0o777 == 0o600
    with agent.configured_client() as client:
        assert str(client.base_url) == "https://gallery.example/api/v1/"
        assert not client.follow_redirects
        assert client.headers["X-API-Key"] == "cmgr_dummy"
    monkeypatch.setenv("CMGR_AGENT_URL", "")
    monkeypatch.setenv("CMGR_AGENT_KEY", "")
    with pytest.raises(ValueError, match="together"):
        agent.configured_client()
    monkeypatch.delenv("CMGR_AGENT_KEY")
    monkeypatch.setenv("CMGR_AGENT_URL", "https://other.example")
    with pytest.raises(ValueError, match="together"):
        agent.configured_client()


def test_config_mode_check_is_posix_only(tmp_path, monkeypatch):
    config = tmp_path / "agent.json"
    config.write_text(json.dumps({"url": "https://gallery.example", "key": "cmgr_dummy"}))
    config.chmod(0o666)
    monkeypatch.setattr(agent, "CONFIG", config)
    # Simulate each platform without changing the OS seen by pathlib or pytest.
    platform = SimpleNamespace(name="posix", getenv=lambda name: None)
    monkeypatch.setattr(agent, "os", platform)
    with pytest.raises(ValueError, match="chmod 600"):
        agent.configured_client()
    platform.name = "nt"
    with agent.configured_client() as client:
        assert client.headers["X-API-Key"] == "cmgr_dummy"


@pytest.mark.parametrize("url", ["http://gallery.example", "https://user@host", "https://host/api"])
def test_invalid_origin(url):
    with pytest.raises(ValueError, match="origin"):
        agent.connect(url, "cmgr_dummy")


def test_batch_opens_one_file_at_a_time(tmp_path, monkeypatch):
    paths = [tmp_path / str(i) for i in range(3)]
    for path in paths:
        path.write_bytes(b"data")
    opened = []
    posted = []
    original = agent.Path.open

    def track(path, mode):
        assert all(stream.closed for stream in opened)
        opened.append(original(path, mode))
        return opened[-1]

    def request(client, method, path, **kwargs):
        if path == "settings/storage/capabilities":
            return {"direct_upload_available": False}
        if method == "GET":
            node = {"id": 2, "name": "Final", "is_detached": False, "effective_visibility": "private"}
            return {"nodes": [node], "effective_visibility": "private"}
        name, stream = kwargs["files"]["upload"]
        assert stream.read() == b"data"
        posted.append(name)
        return {"id": len(posted)}

    monkeypatch.setattr(agent.Path, "open", track)
    monkeypatch.setattr(agent, "request", request)
    args = agent.parse_args(["upload", "1", "2", *map(str, paths)])
    assert agent.upload(None, args)["files"] == ["0", "1", "2"]
    assert not posted
    args.apply = True
    agent.upload(None, args)
    assert posted == ["0", "1", "2"]
    assert all(stream.closed for stream in opened)


@pytest.mark.parametrize("status", [403, 404])
def test_legacy_capabilities_keep_proxy_limit(tmp_path, status):
    def handle(req):
        assert req.method == "GET"
        if req.url.path.endswith("/capabilities"):
            return httpx.Response(status)
        node = {"id": 2, "name": "Final", "is_detached": False, "effective_visibility": "private"}
        return httpx.Response(200, json={"nodes": [node], "effective_visibility": "private"})

    path = tmp_path / "art.psd"
    args = agent.parse_args(["upload", "1", "2", str(path)])
    with httpx.Client(base_url="https://site.test", transport=httpx.MockTransport(handle)) as c:
        path.write_bytes(b"ok")
        assert agent.upload(c, args)["transport"] == "proxy"
        with path.open("wb") as stream:
            stream.truncate(101 * 1024**2)
        args.apply = True
        with pytest.raises(ValueError, match="100 MiB"):
            agent.upload(c, args)


def test_large_upload_keeps_gallery_key_off_storage(tmp_path, monkeypatch, capsys):
    size = 101 * 1024**2
    path = tmp_path / "layers.PSD"
    with path.open("wb") as f:
        f.truncate(size)
    calls = []

    def handle(req):
        calls.append((req.method, req.url.path))
        assert req.headers["X-API-Key"] == "cmgr_test"
        if req.url.path.endswith("/capabilities"):
            return httpx.Response(200, json={"direct_upload_available": True})
        if req.url.path == "/commissions/1":
            node = {"id": 2, "name": "Final", "is_detached": False, "effective_visibility": "private"}
            return httpx.Response(200, json={"nodes": [node], "effective_visibility": "private"})
        if req.url.path == "/nodes/2/uploads":
            assert json.loads(req.content) == {
                "filename": path.name, "size_bytes": size, "content_type": "application/octet-stream"
            }
            return httpx.Response(201, json={
                "session_id": "a", "upload_method": "PUT",
                "upload_url": "https://bucket.test/key?signature=secret",
                "upload_headers": {"Content-Type": "application/octet-stream"},
            })
        assert req.url.path == "/uploads/a/finalize"
        return httpx.Response(201, json={"id": 5})

    def storage(self, req):
        calls.append((req.method, req.url.path))
        assert req.url.host == "bucket.test"
        assert not {"x-api-key", "cookie", "authorization"}.intersection(req.headers)
        assert req.headers["content-type"] == "application/octet-stream"
        assert int(req.headers["content-length"]) == size
        assert sum(len(chunk) for chunk in req.stream) == size
        return httpx.Response(200)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", storage)
    with httpx.Client(
        base_url="https://site.test", transport=httpx.MockTransport(handle),
        headers={"X-API-Key": "cmgr_test"},
    ) as c:
        args = agent.parse_args(["upload", "1", "2", str(path)])
        assert agent.upload(c, args)["transport"] == "direct"
        assert all(method == "GET" for method, _ in calls)
        args.apply = True
        agent.upload(c, args)
    assert calls[-3:] == [("POST", "/nodes/2/uploads"), ("PUT", "/key"), ("POST", "/uploads/a/finalize")]
    assert json.loads(capsys.readouterr().out) == {"name": path.name, "file": {"id": 5}}


@pytest.mark.parametrize("failure", ["put", "redirect", "finalize"])
def test_direct_failure_never_reuploads(tmp_path, monkeypatch, failure):
    calls = []

    def handle(req):
        calls.append((req.method, req.url.path))
        if req.url.path == "/nodes/2/uploads":
            return httpx.Response(201, json={
                "session_id": "a", "upload_method": "PUT",
                "upload_url": "https://bucket.test/key?signature=secret", "upload_headers": {},
            })
        if req.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(503)

    def storage(self, req):
        calls.append((req.method, req.url.path))
        if failure == "redirect":
            return httpx.Response(307, headers={"Location": "https://elsewhere.test/"})
        return httpx.Response(403 if failure == "put" else 200)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", storage)
    path = tmp_path / "one.png"
    path.write_bytes(b"1")
    with httpx.Client(base_url="https://site.test", transport=httpx.MockTransport(handle)) as c:
        with path.open("rb") as stream, pytest.raises(ValueError) as err:
            agent.upload_direct(c, 2, path, stream, 1)
    assert "secret" not in str(err.value)
    if failure == "finalize":
        assert "GET /uploads/a" in str(err.value)
    last = ("POST", "/uploads/a/finalize") if failure == "finalize" else ("DELETE", "/uploads/a")
    assert calls == [("POST", "/nodes/2/uploads"), ("PUT", "/key"), last]


def test_upload_revalidates_next_file_after_preflight(cli, tmp_path, monkeypatch):
    item = cli("create", "--apply")
    node = next(n for n in item["nodes"] if not n["is_detached"])
    first, second = tmp_path / "first", tmp_path / "second"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    receipts = []

    def truncate_next(receipt):
        receipts.append(receipt["name"])
        second.write_bytes(b"")

    monkeypatch.setattr(agent, "emit", truncate_next)
    with pytest.raises(ValueError, match="nonempty"):
        cli("upload", str(item["id"]), str(node["id"]), str(first), str(second), "--apply")
    assert receipts == ["first"]
    assert sum(len(n["files"]) for n in cli("show", str(item["id"]))["nodes"]) == 1


def test_duplicates(cli, tmp_path, capsys):
    item = cli("create", "--apply")
    node = next(n for n in item["nodes"] if not n["is_detached"])
    batch = tmp_path / "batch"
    batch.mkdir()
    path = batch / "a.png"
    Image.new("RGB", (6, 7)).save(path)
    cli("upload", str(item["id"]), str(node["id"]), str(path), "--apply")
    file = json.loads(capsys.readouterr().out)["file"]
    (batch / ".hidden").write_bytes(b"ignore")
    (batch / "link").symlink_to(path)
    nested = batch / "nested"
    nested.mkdir()
    (nested / "copy").write_bytes(path.read_bytes())
    (nested / "other").write_bytes(b"different")
    original, copy, other = cli("duplicates", str(batch), str(path))
    assert original["duplicate_of"] is None
    assert copy["duplicate_of"] == str(path)
    assert original["gallery"] == copy["gallery"] == [
        {"commission": item["id"], "stage": node["name"], "file": file["id"], "match": "sha256"}
    ]
    assert other["gallery"] == [] and other["duplicate_of"] is None
    assert sum(len(n["files"]) for n in cli("show", str(item["id"]))["nodes"]) == 1


def test_duplicates_etag(tmp_path, monkeypatch):
    path = tmp_path / "one"
    path.write_bytes(b"abc")
    etag = hashlib.md5(b"abc", usedforsecurity=False).hexdigest()
    objects = [
        {"id": 1, "size_bytes": 3, "checksum": etag},
        {"id": 2, "size_bytes": 4, "checksum": etag},
        {"id": 3, "size_bytes": 3, "checksum": None},
    ]
    files = [{"id": obj["id"], "storage_object_id": obj["id"]} for obj in objects]
    node = {"name": "Draft", "files": files}

    def request(client, method, endpoint):
        assert method == "GET" and endpoint == "exports/database.json"
        return {"storage_objects": objects, "commissions": [{"id": 7, "nodes": [node]}]}

    monkeypatch.setattr(agent, "request", request)
    assert agent.duplicates(None, [path])[0]["gallery"] == [
        {"commission": 7, "stage": "Draft", "file": 1, "match": "etag"}
    ]


def test_commission_source(cli):
    created = cli("create", "--source", "  QQ  ", "--apply")
    cid = str(created["id"])
    assert created["source"] == "QQ"
    assert cli("update", cid, "--title", "Art", "--apply")["source"] == "QQ"
    assert cli("search", "--sources", "qq")[0]["id"] == created["id"]
    assert cli("update", cid, "--source", "  ", "--apply")["source"] is None
    assert cli("search", "--sources", "QQ") == []
    assert cli("search", "--sources", "__none__")[0]["id"] == created["id"]
    updated = cli("update", cid, "--source", "QQ", "--source", "Bluesky", "--apply")
    assert set(updated["sources"]) == {"QQ", "Bluesky"}
    assert {s["name"] for s in cli("taxonomy")["sources"]} == {"QQ", "Bluesky"}
