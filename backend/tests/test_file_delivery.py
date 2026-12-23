"""Delivery semantics of /raw and /image: cache headers + 304s on the streaming
path, and 302s to the CDN / signed URLs when an object-storage backend is active."""

import io
import re

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.storage.s3 import S3Storage
from tests.fake_s3 import FakeS3Client


def _png(width: int = 64, height: int = 48) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), "#abcabc").save(buf, format="PNG")
    return buf.getvalue()


def _setup(
    admin_client: TestClient,
    filename: str = "art.png",
    content: bytes | None = None,
    content_type: str = "image/png",
) -> dict:
    res = admin_client.post(
        "/api/v1/commissions", json={"title": "Delivery test", "node_names": ["Delivered"]}
    )
    assert res.status_code == 201, res.text
    commission_id = res.json()["id"]
    node = next(item for item in res.json()["nodes"] if item["name"] == "Delivered")
    res = admin_client.post(
        f"/api/v1/nodes/{node['id']}/files",
        files={"upload": (filename, content if content is not None else _png(), content_type)},
    )
    assert res.status_code == 201, res.text
    return {**res.json(), "commission_id": commission_id}


def _checksum(admin_client: TestClient) -> str:
    return admin_client.get("/api/v1/exports/database.json").json()["storage_objects"][-1][
        "checksum"
    ]


# ---------------------------------------------------------------- local streaming


def test_public_raw_sets_validators_and_honors_if_none_match(
    client: TestClient, admin_client: TestClient
):
    file = _setup(admin_client)
    etag = f'"{_checksum(admin_client)}"'
    admin_client.post("/api/v1/auth/logout")

    res = client.get(f"/api/v1/files/{file['id']}/raw")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "public, max-age=86400"
    assert res.headers["etag"] == etag
    assert "last-modified" in res.headers

    res = client.get(f"/api/v1/files/{file['id']}/raw", headers={"If-None-Match": etag})
    assert res.status_code == 304
    assert res.content == b""

    # weak-validator and wildcard forms also revalidate
    res = client.get(f"/api/v1/files/{file['id']}/raw", headers={"If-None-Match": f"W/{etag}"})
    assert res.status_code == 304
    res = client.get(f"/api/v1/files/{file['id']}/raw", headers={"If-None-Match": '"nope"'})
    assert res.status_code == 200


def test_admin_only_raw_is_never_shared_cacheable(admin_client: TestClient):
    file = _setup(admin_client, "source.txt", b"layered secrets", "text/plain")
    res = admin_client.get(f"/api/v1/files/{file['id']}/raw")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "private, no-store"


def test_public_image_derivative_is_shared_cacheable(
    client: TestClient, admin_client: TestClient
):
    file = _setup(admin_client)
    admin_client.post("/api/v1/auth/logout")
    res = client.get(f"/api/v1/files/{file['id']}/image?size=thumb")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "public, max-age=86400"


def test_image_streaming_sets_validators_and_honors_if_none_match(
    client: TestClient, admin_client: TestClient
):
    file = _setup(admin_client)
    admin_client.post("/api/v1/auth/logout")
    res = client.get(f"/api/v1/files/{file['id']}/image?size=thumb")
    assert res.status_code == 200
    etag = res.headers["etag"]
    assert "last-modified" in res.headers

    res = client.get(
        f"/api/v1/files/{file['id']}/image?size=thumb", headers={"If-None-Match": etag}
    )
    assert res.status_code == 304
    assert res.content == b""

    # a different representation must not match the validator
    res = client.get(
        f"/api/v1/files/{file['id']}/image?size=small", headers={"If-None-Match": etag}
    )
    assert res.status_code == 200


def test_same_filename_uploads_no_longer_collide(admin_client: TestClient):
    file = _setup(admin_client)
    res = admin_client.post(
        f"/api/v1/nodes/{file['node_id']}/files",
        files={"upload": ("art.png", _png(), "image/png")},
    )
    assert res.status_code == 201, res.text


def test_upload_keys_carry_a_random_segment(admin_client: TestClient):
    _setup(admin_client)
    key = admin_client.get("/api/v1/exports/database.json").json()["storage_objects"][-1]["key"]
    assert re.fullmatch(r"commissions/\d+/nodes/\d+/[0-9a-f]{32}/art\.png", key), key


# ---------------------------------------------------------------- object storage 302s


@pytest.fixture
def s3_storage(monkeypatch: pytest.MonkeyPatch) -> S3Storage:
    """Swap the app's storage for a fake-client S3 driver with a CDN domain."""
    storage = S3Storage(
        FakeS3Client(),
        "test-bucket",
        cdn_base_url="https://cdn.example.com",
        signed_url_ttl=600,
    )
    monkeypatch.setattr("app.api.v1.routers.files.get_storage", lambda: storage)
    monkeypatch.setattr("app.images.get_storage", lambda: storage)
    monkeypatch.setattr("app.api.v1.crud.get_storage", lambda: storage)
    return storage


def test_public_raw_redirects_to_cdn(
    client: TestClient, admin_client: TestClient, s3_storage: S3Storage
):
    file = _setup(admin_client)
    admin_client.post("/api/v1/auth/logout")
    res = client.get(f"/api/v1/files/{file['id']}/raw", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["location"].startswith("https://cdn.example.com/commissions/")
    assert res.headers["cache-control"] == "public, max-age=300"


def test_private_raw_redirects_to_signed_url(admin_client: TestClient, s3_storage: S3Storage):
    file = _setup(admin_client, "source.txt", b"layered secrets", "text/plain")
    res = admin_client.get(f"/api/v1/files/{file['id']}/raw", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["location"].startswith("https://signed.example/test-bucket/")
    assert res.headers["location"].endswith("expires=600")
    assert res.headers["cache-control"] == "private, no-store"


def test_public_raw_without_cdn_falls_back_to_signed_url(
    client: TestClient, admin_client: TestClient, s3_storage: S3Storage
):
    s3_storage.cdn_base_url = None
    file = _setup(admin_client)
    admin_client.post("/api/v1/auth/logout")
    res = client.get(f"/api/v1/files/{file['id']}/raw", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["location"].startswith("https://signed.example/")
    assert res.headers["cache-control"] == "private, no-store"


def test_raw_redirect_opt_out_streams_bytes(admin_client: TestClient, s3_storage: S3Storage):
    content = _png()
    file = _setup(admin_client, content=content)
    res = admin_client.get(f"/api/v1/files/{file['id']}/raw?redirect=0")
    assert res.status_code == 200
    assert res.content == content


def test_public_image_redirects_to_cdn_derivative(
    client: TestClient, admin_client: TestClient, s3_storage: S3Storage
):
    file = _setup(admin_client)  # eager generation built derivatives into the fake bucket
    admin_client.post("/api/v1/auth/logout")
    res = client.get(f"/api/v1/files/{file['id']}/image?size=thumb", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["location"].startswith("https://cdn.example.com/derivatives/")


def test_private_image_redirects_to_signed_url(
    admin_client: TestClient, s3_storage: S3Storage
):
    file = _setup(admin_client)
    res = admin_client.patch(
        f"/api/v1/commissions/{file['commission_id']}/visibility",
        json={"files": {file["id"]: "private"}},
    )
    assert res.status_code == 200, res.text
    res = admin_client.get(f"/api/v1/files/{file['id']}/image?size=thumb", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["location"].startswith("https://signed.example/test-bucket/derivatives/")
    assert res.headers["cache-control"] == "private, no-store"


def test_image_redirect_opt_out_streams_bytes(admin_client: TestClient, s3_storage: S3Storage):
    file = _setup(admin_client)
    res = admin_client.get(f"/api/v1/files/{file['id']}/image?size=thumb&redirect=0")
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/webp"


def test_gallery_cdn_covers_skip_storage_probes_and_retain_api_fallback(
    admin_client: TestClient, s3_storage: S3Storage, monkeypatch: pytest.MonkeyPatch
):
    file = _setup(admin_client)

    def unexpected_probe(*args, **kwargs):
        pytest.fail("Gallery serialization should not probe object storage")

    monkeypatch.setattr(s3_storage, "exists", unexpected_probe)
    admin_client.post("/api/v1/auth/logout")
    cover = admin_client.get("/api/v1/commissions").json()[0]["cover"]
    assert set(cover["cdn_image_urls"]) == {"thumb", "small", "medium", "large"}
    for preset, url in cover["cdn_image_urls"].items():
        assert url.startswith("https://cdn.example.com/derivatives/")
        assert url.endswith(f"/{preset}.webp")
        assert cover["image_urls"][preset] == f"/api/v1/files/{file['id']}/image?size={preset}"
    s3_storage.cdn_base_url = None
    assert admin_client.get("/api/v1/commissions").json()[0]["cover"]["cdn_image_urls"] is None


@pytest.mark.parametrize("hide", ["commission", "file"])
def test_private_covers_never_expose_cdn_urls(
    admin_client: TestClient, s3_storage: S3Storage, hide: str
):
    file = _setup(admin_client)
    path = f"/api/v1/commissions/{file['commission_id']}"
    if hide == "commission":
        res = admin_client.patch(path, json={"visibility_override": "private"})
    else:
        res = admin_client.patch(path + "/visibility", json={"files": {file["id"]: "private"}})
    assert res.status_code == 200
    cover = admin_client.get(path).json()["cover"]
    assert cover["cdn_image_urls"] is None
    assert cover["image_urls"]["thumb"].startswith("/api/v1/files/")


def test_public_cdn_preview_lifetime_on_upload_and_rebuild(
    admin_client: TestClient, s3_storage: S3Storage
):
    file = _setup(admin_client)
    headers = s3_storage.client.cache_controls
    assert len(headers) == 4
    assert all(key.startswith("derivatives/") and key.endswith(".webp") for _, key in headers)
    assert set(headers.values()) == {"public, max-age=2592000"}

    thumb = next(key for _, key in headers if key.endswith("/thumb.webp"))
    s3_storage.delete(thumb)
    s3_storage.public_preview_ttl = 86400
    url = f"/api/v1/files/{file['id']}/image?size=thumb"
    assert admin_client.get(url).status_code == 202
    assert headers[(s3_storage.bucket, thumb)] == "public, max-age=86400"
    assert admin_client.get(url + "&format=png").status_code == 202
    assert len(headers) == 4


@pytest.mark.parametrize("mode", ["private", "signed-only"])
def test_signed_previews_do_not_get_public_cache_headers(
    admin_client: TestClient, s3_storage: S3Storage, mode: str
):
    if mode == "signed-only":
        s3_storage.cdn_base_url = None
    created = admin_client.post("/api/v1/commissions", json={
        "visibility_override": "private" if mode == "private" else "public",
        "node_names": ["Delivered"],
    }).json()
    node = next(n for n in created["nodes"] if not n["is_detached"])
    response = admin_client.post(
        f"/api/v1/nodes/{node['id']}/files", files={"upload": ("art.png", _png(), "image/png")}
    )
    assert response.status_code == 201
    assert len(s3_storage.client.objects) == 5
    assert not s3_storage.client.cache_controls
