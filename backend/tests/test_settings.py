import io

from fastapi.testclient import TestClient
from PIL import Image


def _create_key(admin_client: TestClient, *, name: str, scopes: list[str]) -> dict:
    res = admin_client.post("/api/v1/api-keys", json={"name": name, "scopes": scopes})
    assert res.status_code == 201, res.text
    return res.json()


def _png(color: str) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (20, 20), color).save(buf, format="PNG")
    return buf.getvalue()


def test_site_settings_are_public_with_default(client: TestClient):
    initial = client.get("/api/v1/settings/site")
    assert initial.status_code == 200, initial.text
    assert initial.json()["site_title"] == "Commissions"
    assert initial.json()["default_stage_names"] == [
        "Delivered",
        "Color",
        "Lineart",
        "Sketching",
    ]


def test_site_settings_are_admin_patchable(admin_client: TestClient):
    key = _create_key(admin_client, name="writer", scopes=["write"])
    blocked = admin_client.patch(
        "/api/v1/settings/site",
        json={"site_title": "Private header"},
        headers={"X-API-Key": key["full_key"]},
    )
    assert blocked.status_code == 403

    blank = admin_client.patch("/api/v1/settings/site", json={"site_title": "  "})
    assert blank.status_code == 422

    patched = admin_client.patch(
        "/api/v1/settings/site",
        json={"site_title": "Heiyao's commissions"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["site_title"] == "Heiyao's commissions"

    fetched = admin_client.get("/api/v1/settings/site")
    assert fetched.status_code == 200
    assert fetched.json()["site_title"] == "Heiyao's commissions"


def test_gallery_filter_order_is_site_wide_and_requires_a_permutation(admin_client: TestClient):
    url = "/api/v1/settings/site"
    default = ["rating", "status", "sources", "categories", "characters", "tags", "artists"]
    assert admin_client.get(url).json()["filter_order"] == default
    custom = default[::-1]
    key = _create_key(admin_client, name="writer", scopes=["write"])
    denied = admin_client.patch(
        url, json={"filter_order": custom}, headers={"X-API-Key": key["full_key"]}
    )
    assert denied.status_code == 403
    saved = admin_client.patch(url, json={"filter_order": custom})
    assert saved.status_code == 200, saved.text
    assert saved.json()["filter_order"] == custom
    for invalid in ([], custom[:-1], custom + ["status"], custom[:-1] + ["other"],
                    custom[:-1] + [custom[0]]):
        assert admin_client.patch(url, json={"filter_order": invalid}).status_code == 422
    renamed = admin_client.patch(url, json={"site_title": "New title"})
    assert renamed.json()["filter_order"] == custom
    export = admin_client.get("/api/v1/exports/database.json").json()
    assert export["settings"]["filter_order"] == custom
    admin_client.cookies.clear()
    assert admin_client.get(url).json()["filter_order"] == custom
    assert admin_client.patch(url, json={"filter_order": default}).status_code == 401


def test_default_stage_template_applies_to_new_commissions(admin_client: TestClient):
    templated = admin_client.post("/api/v1/commissions", json={"title": "From template"})
    assert templated.status_code == 201, templated.text
    assert [n["name"] for n in templated.json()["nodes"] if not n["is_detached"]] == [
        "Delivered",
        "Color",
        "Lineart",
        "Sketching",
    ]

    patched = admin_client.patch(
        "/api/v1/settings/site",
        json={"default_stage_names": ["Done", "  WIP  ", ""]},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["default_stage_names"] == ["Done", "WIP"]

    # commas can't survive the comma-separated storage round-trip
    rejected = admin_client.patch(
        "/api/v1/settings/site",
        json={"default_stage_names": ["Done, almost"]},
    )
    assert rejected.status_code == 422, rejected.text

    custom = admin_client.post("/api/v1/commissions", json={"title": "From custom template"})
    assert custom.status_code == 201, custom.text
    assert [n["name"] for n in custom.json()["nodes"] if not n["is_detached"]] == ["Done", "WIP"]

    # an explicit empty list opts out of the template
    bare = admin_client.post(
        "/api/v1/commissions", json={"title": "No stages", "node_names": []}
    )
    assert bare.status_code == 201, bare.text
    assert [n for n in bare.json()["nodes"] if not n["is_detached"]] == []


def test_original_download_gate(admin_client: TestClient):
    created = admin_client.post(
        "/api/v1/commissions",
        json={"title": "Download gate", "node_names": ["Delivered"]},
    )
    assert created.status_code == 201, created.text
    node = next(n for n in created.json()["nodes"] if n["name"] == "Delivered")
    uploaded = admin_client.post(
        f"/api/v1/nodes/{node['id']}/files",
        files={"upload": ("art.png", _png("#aa3322"), "image/png")},
    )
    assert uploaded.status_code == 201, uploaded.text
    file_id = uploaded.json()["id"]

    gif_buf = io.BytesIO()
    Image.new("RGB", (20, 20), "#3322aa").save(gif_buf, format="GIF")
    gif_uploaded = admin_client.post(
        f"/api/v1/nodes/{node['id']}/files",
        files={"upload": ("anim.gif", gif_buf.getvalue(), "image/gif")},
    )
    assert gif_uploaded.status_code == 201, gif_uploaded.text
    gif_id = gif_uploaded.json()["id"]

    # default: originals are open to visitors
    assert admin_client.get("/api/v1/settings/site").json()[
        "allow_public_original_download"
    ] is True

    patched = admin_client.patch(
        "/api/v1/settings/site", json={"allow_public_original_download": False}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["allow_public_original_download"] is False

    # write access keeps originals and lossless derivatives
    assert admin_client.get(f"/api/v1/files/{file_id}/raw").status_code == 200
    assert admin_client.get(
        f"/api/v1/files/{file_id}/image?size=small&format=png"
    ).status_code in (200, 202)

    admin_client.cookies.clear()

    # visitors lose original bytes and lossless (png) derivatives...
    assert admin_client.get(f"/api/v1/files/{file_id}/raw").status_code == 403
    assert admin_client.get(
        f"/api/v1/files/{file_id}/image?size=small&format=png"
    ).status_code == 403
    # ...but lossy derivatives stay open
    assert admin_client.get(
        f"/api/v1/files/{file_id}/image?size=small&format=jpeg"
    ).status_code in (200, 202)
    assert admin_client.get(
        f"/api/v1/files/{file_id}/image?size=small&format=webp"
    ).status_code in (200, 202)
    # gifs are exempt: animation only exists in the original bytes
    assert admin_client.get(f"/api/v1/files/{gif_id}/raw").status_code == 200


def test_visibility_settings_are_admin_only_and_patchable(admin_client: TestClient):
    key = _create_key(admin_client, name="writer", scopes=["write"])
    headers = {"X-API-Key": key["full_key"]}

    blocked = admin_client.get("/api/v1/settings/visibility", headers=headers)
    assert blocked.status_code == 403

    initial = admin_client.get("/api/v1/settings/visibility")
    assert initial.status_code == 200, initial.text
    data = initial.json()
    assert data["preset"] == "public_by_default"
    assert data["default_commission_visibility"] == "public"
    assert data["default_stage_visibility"] == "private"
    assert data["fields"]["confirmed_at"] is False
    assert [row["stage_name"] for row in data["stage_defaults"]] == [
        "Sketching",
        "Lineart",
        "Color",
        "Delivered",
    ]
    assert {row["stage_name"]: row["visibility"] for row in data["stage_defaults"]}[
        "Delivered"
    ] == "public"

    patched = admin_client.patch(
        "/api/v1/settings/visibility",
        json={
            "preset": "custom",
            "default_stage_visibility": "public",
            "fields": {"price": True},
            "stage_defaults": [
                {
                    "stage_name": "Review",
                    "visibility": "private",
                    "position": 10,
                    "note": "client review",
                }
            ],
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["preset"] == "custom"
    assert body["default_stage_visibility"] == "public"
    assert body["fields"]["price"] is True
    assert {row["stage_name"]: row["visibility"] for row in body["stage_defaults"]}[
        "Review"
    ] == "private"


def test_visibility_saves_template_and_download_permission_together(admin_client: TestClient):
    url = "/api/v1/settings/visibility"
    changes = {
        "default_stage_names": ["  Final  ", "Draft"],
        "allow_public_original_download": False,
        "stage_defaults": [
            {"stage_name": "Final", "visibility": "public", "position": 4, "note": "Keep this"},
            {"stage_name": "Draft", "visibility": "private", "position": 5},
        ],
    }
    result = admin_client.patch(url, json=changes)
    assert result.status_code == 200, result.text
    saved = result.json()
    assert saved["default_stage_names"] == ["Final", "Draft"]
    assert saved["allow_public_original_download"] is False
    final = next(r for r in saved["stage_defaults"] if r["stage_name"] == "Final")
    assert final["note"] == "Keep this"

    # Reject invalid templates and roll back changes if a later stage fails.
    before = admin_client.get(url).json()
    for invalid in (
        {"default_stage_names": ["Final, Draft"]},
        {"default_stage_names": [], "stage_defaults": [{"stage_name": " ", "visibility": "public"}]},
    ):
        rejected = admin_client.patch(url, json={"allow_public_original_download": True, **invalid})
        assert rejected.status_code == 422, rejected.text
        assert admin_client.get(url).json() == before

    admin_client.patch("/api/v1/settings/site", json={"site_title": "Gallery"})
    site = admin_client.get("/api/v1/settings/site").json()
    assert site["default_stage_names"] == ["Final", "Draft"]
    assert site["allow_public_original_download"] is False


def test_storage_settings_are_read_only_environment_summary(admin_client: TestClient):
    res = admin_client.get("/api/v1/settings/storage")
    assert res.status_code == 200
    assert res.json()["backend"] == "local"
    assert res.json()["configurable_via"] == "environment"


def test_webhook_crud_is_admin_only(admin_client: TestClient):
    key = _create_key(admin_client, name="writer", scopes=["write"])
    headers = {"Authorization": f"Bearer {key['full_key']}"}

    blocked = admin_client.post(
        "/api/v1/settings/webhooks",
        json={"url": "https://example.com/hook", "events": ["commission.created"]},
        headers=headers,
    )
    assert blocked.status_code == 403

    created = admin_client.post(
        "/api/v1/settings/webhooks",
        json={
            "url": "https://example.com/hook",
            "events": ["commission.created", "commission.updated"],
        },
    )
    assert created.status_code == 201, created.text
    webhook = created.json()
    assert webhook["status"] == "active"
    assert webhook["events"] == ["commission.created", "commission.updated"]

    updated = admin_client.patch(
        f"/api/v1/settings/webhooks/{webhook['id']}",
        json={"is_enabled": False, "events": ["commission.delivered"]},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "disabled"
    assert updated.json()["events"] == ["commission.delivered"]

    listed = admin_client.get("/api/v1/settings/webhooks")
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [webhook["id"]]

    deleted = admin_client.delete(f"/api/v1/settings/webhooks/{webhook['id']}")
    assert deleted.status_code == 204
    assert admin_client.get("/api/v1/settings/webhooks").json() == []
