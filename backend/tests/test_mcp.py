import base64
from io import BytesIO

import pytest
from PIL import Image

from app.mcp.server import PATH


def key(client, scope):
    return client.post("/api/v1/api-keys", json={"name": scope, "scopes": [scope]}).json()


@pytest.fixture
def writer(admin_client):
    return key(admin_client, "write")["full_key"]


def rpc(client, token, method, params=None, **headers):
    return client.post(
        PATH,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            **headers,
        },
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
    )


def call(client, token, tool, *, fails=False, **arguments):
    response = rpc(client, token, "tools/call", {"name": tool, "arguments": arguments})
    assert response.status_code == 200, response.text
    body = response.json()
    assert "result" in body, body
    result = body["result"]
    assert result["isError"] == fails, result["content"][0]["text"][:300]
    return result["content"][0]["text"] if fails else result["structuredContent"]


def test_auth_and_discovery(admin_client, writer):
    assert admin_client.post(PATH).status_code == 401  # session cookie alone
    assert rpc(admin_client, "cmgr_invalid", "tools/list").status_code == 401
    assert (
        rpc(admin_client, writer, "tools/list", origin="https://foreign.example").status_code == 403
    )
    init = rpc(
        admin_client,
        writer,
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1"},
        },
    )
    assert init.json()["result"]["serverInfo"]["name"] == "commission-manager"
    tools = rpc(admin_client, writer, "tools/list").json()["result"]["tools"]
    by_name = {tool["name"]: tool for tool in tools}
    assert by_name["search"]["annotations"]["readOnlyHint"]
    assert not by_name["upload_bytes"]["annotations"]["readOnlyHint"]
    assert "visibility_override" not in by_name["update_commission"]["inputSchema"]["properties"]


def test_reads_do_not_inherit_admin_cookie_or_previous_writer(admin_client, writer):
    reader = key(admin_client, "read")
    token = reader["full_key"]
    call(admin_client, writer, "create_commission", title="Secret")
    assert call(admin_client, writer, "search")["total"] == 1
    assert call(admin_client, token, "search")["items"] == []
    call(admin_client, token, "create_commission", title="Blocked", fails=True)
    call(admin_client, token, "get_commission", commission_id=1, fails=True)
    admin_client.post(f"/api/v1/api-keys/{reader['id']}/revoke")
    assert rpc(admin_client, token, "tools/list").status_code == 401


def test_metadata_and_pagination(admin_client, writer):
    for title in ("Night sky", "Night owl"):
        work = call(admin_client, writer, "create_commission", title=title, artist_names=["Alice"])
        assert work["effective_visibility"] == "private"
    page = call(admin_client, writer, "search", q="Night", artists=["Alice"], limit=1)
    assert page["total"] == 2 and page["next_offset"] == 1
    assert call(admin_client, writer, "search", offset=1)["next_offset"] is None
    assert call(admin_client, writer, "taxonomy", q="Ali")["artists"][0]["name"] == "Alice"
    updated = call(
        admin_client, writer, "update_commission", commission_id=work["id"], tag_names=["bird"]
    )
    assert updated["tags"] == ["bird"] and updated["artists"] == ["Alice"]
    call(
        admin_client,
        writer,
        "update_commission",
        commission_id=work["id"],
        visibility_override="public",
        fails=True,
    )
    call(admin_client, writer, "search", limit=0, fails=True)
    call(admin_client, writer, "unknown", fails=True)


def test_upload_focus_and_cover(admin_client, writer):
    work = call(admin_client, writer, "create_commission", title="Sketch", node_names=["Final"])
    node = next(n for n in work["nodes"] if n["name"] == "Final")
    target = {"commission_id": work["id"], "node_id": node["id"]}
    png = BytesIO()
    Image.new("RGB", (18, 10)).save(png, "PNG")
    data = base64.b64encode(png.getvalue()).decode()
    for invalid in [{"node_id": 999}, {"file_name": "../test"}, {"data_base64": "invalid!"}]:
        args = {**target, "file_name": "a.png", "data_base64": data, **invalid}
        call(admin_client, writer, "upload_bytes", fails=True, **args)
    receipt = call(
        admin_client, writer, "upload_bytes", **target, file_name="a.png", data_base64=data
    )
    assert receipt["width"] == 18
    assert admin_client.get(receipt["url"]).content == png.getvalue()
    file_id = receipt["id"]
    focus = call(
        admin_client,
        writer,
        "set_focal_point",
        file_id=file_id,
        focal_x=0.2,
        focal_y=0.7,
        focal_zoom=2,
    )
    assert focus["focal_x"] == 0.2 and focus["focal_zoom"] == 2
    call(admin_client, writer, "update_commission", commission_id=work["id"], cover_file_id=file_id)
    result = call(admin_client, writer, "get_commission", commission_id=work["id"])
    assert [f["is_cover"] for n in result["nodes"] for f in n["files"]] == [True]


def test_public_upload_requires_explicit_opt_in(admin_client, writer):
    work = admin_client.post(
        "/api/v1/commissions", json={"visibility_override": "public", "node_names": ["Final"]}
    ).json()
    node = next(n for n in work["nodes"] if n["name"] == "Final")
    response = admin_client.patch(
        f"/api/v1/commissions/{work['id']}/visibility",
        json={"nodes": {node["id"]: "public"}},
    )
    assert response.status_code == 200
    args = dict(commission_id=work["id"], node_id=node["id"], file_name="a.txt", data_base64="YQ==")
    assert "public" in call(admin_client, writer, "upload_bytes", **args, fails=True)
    call(admin_client, writer, "upload_bytes", **args, allow_public=True)


def test_sdk_client(admin_client, writer):
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=admin_client.app),
            headers={"Authorization": f"Bearer {writer}"},
        ) as client:
            async with streamable_http_client(f"http://testserver{PATH}", http_client=client) as (
                read,
                write,
                _,
            ):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    assert (await session.list_tools()).tools
                    result = await session.call_tool("search", {})
                    assert result.structuredContent["total"] == 0

    admin_client.portal.call(exercise)


def test_attachment_contract_and_download(admin_client, writer, monkeypatch, caplog):
    import httpx

    from app.core.config import settings
    from app.mcp import attachments

    def discover():
        return {
            t["name"]: t for t in rpc(admin_client, writer, "tools/list").json()["result"]["tools"]
        }

    monkeypatch.setattr(settings, "mcp_file_hosts", "")
    assert "upload_file" not in discover()
    monkeypatch.setattr(settings, "mcp_file_hosts", "attachments.example.com")
    tool = discover()["upload_file"]
    assert tool["_meta"]["openai/fileParams"] == ["file"]
    schema = tool["inputSchema"]["$defs"]["FileReference"]
    assert set(schema["required"]) == {"download_url", "file_id"}
    assert set(schema["properties"]) == {"download_url", "file_id", "mime_type", "file_name"}
    work = call(admin_client, writer, "create_commission", node_names=["Final"])
    node = next(n for n in work["nodes"] if n["name"] == "Final")
    seen = []

    async def fetch(self, request):
        seen.append(request)
        return httpx.Response(200, stream=httpx.ByteStream(b"original"))

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", fetch)

    def upload(url, *, fails=False, token=writer):
        return call(
            admin_client,
            token,
            "upload_file",
            fails=fails,
            commission_id=work["id"],
            node_id=node["id"],
            file={"file_id": "file_1", "download_url": url, "file_name": "drawing.psd"},
        )

    url = "https://attachments.example.com/f?signature=temporary-secret"
    upload(url, token=key(admin_client, "read")["full_key"], fails=True)
    for invalid in (
        "http://attachments.example.com/f",
        "https://127.0.0.1/f",
        "https://attachments.example.com.evil.test/f",
        "https://user@attachments.example.com/f",
        "https://attachments.example.com:8000/f",
    ):
        upload(invalid, fails=True)
    assert not seen
    with caplog.at_level("INFO"):
        result = upload(url)
    assert "temporary-secret" not in caplog.text
    assert len(seen) == 1 and str(seen[0].url) == url
    assert not {"authorization", "cookie", "x-api-key"}.intersection(seen[0].headers)
    assert admin_client.get(result["url"]).content == b"original"

    monkeypatch.setattr(attachments, "MAX_BYTES", 3)
    assert "exceeds" in upload(url, fails=True)

    async def redirect(self, request):
        return httpx.Response(302, headers={"Location": "https://other.example/f"})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", redirect)
    assert "unavailable" in upload(url, fails=True)
    monkeypatch.setattr(settings, "mcp_file_hosts", "")
    assert "configured" in upload(url, fails=True)
