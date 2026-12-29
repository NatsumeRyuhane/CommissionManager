"""Stateless Streamable HTTP. Each request owns its authenticated REST client."""

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from mcp import types
from mcp.server import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from app.auth.security import API_KEY_PREFIX
from app.core.config import settings
from app.mcp import attachments, tools
from app.mcp.oauth import SCOPE, OAuth

server = Server("commission-manager")
OPERATIONS = {
    "search": tools.Search,
    "get_commission": tools.GetCommission,
    "taxonomy": tools.Taxonomy,
    "create_commission": tools.CreateCommission,
    "update_commission": tools.UpdateCommission,
    "set_focal_point": tools.SetFocalPoint,
    "upload_bytes": tools.UploadBytes,
    "upload_file": attachments.UploadFile,
}


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name=name,
            description=op.__doc__,
            inputSchema=op.model_json_schema(),
            outputSchema=op.output.model_json_schema(mode="serialization") if op.output else None,
            _meta={"openai/fileParams": ["file"]} if op is attachments.UploadFile else None,
            annotations=types.ToolAnnotations(
                readOnlyHint=op.read_only,
                destructiveHint=op.replaces,
                idempotentHint=op.read_only or op.replaces,
                openWorldHint=op is attachments.UploadFile,
            ),
        )
        for name, op in OPERATIONS.items()
        if op is not attachments.UploadFile or attachments.trusted_hosts()
    ]


def error(message: str) -> types.CallToolResult:
    return types.CallToolResult(
        isError=True, content=[types.TextContent(type="text", text=message)]
    )


# Validate with Pydantic so input errors never echo attachment data to the model.
@server.call_tool(validate_input=False)
async def call_tool(name: str, arguments: dict) -> dict | types.CallToolResult:
    op = OPERATIONS.get(name)
    if op is None:
        return error("Unknown gallery tool. Refresh the tool list.")
    state = server.request_context.request.state
    if not op.read_only and not state.can_write:
        return error("This operation requires a write-scoped gallery key.")
    try:
        operation = op.model_validate(arguments)
    except ValidationError as exc:
        issue = exc.errors(include_input=False)[0]
        return error(f"Invalid {'.'.join(map(str, issue['loc']))}: {issue['msg']}")
    try:
        return await operation.run(state.gallery)
    except tools.ToolError as exc:
        return error(str(exc))
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        if code < 500:
            return error(f"Gallery HTTP {code}. Check access, IDs and fields with get_commission.")
    except Exception:
        # Storage errors and download exceptions can contain sensitive URLs or paths.
        pass
    return error("Gallery request failed. Inspect the commission before retrying any write.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.mcp_oauth = OAuth.configured(settings)
    manager = StreamableHTTPSessionManager(server, stateless=True, json_response=True)
    async with manager.run():
        app.state.mcp = manager
        yield


class Endpoint:
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope)
        origin = request.headers.get("origin")
        if origin is not None and origin not in settings.cors_origins:
            await JSONResponse({"detail": "Untrusted origin"}, 403)(scope, receive, send)
            return

        # Never forward cookies, arbitrary client headers or a user-supplied base URL.
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        oauth = request.app.state.mcp_oauth
        challenge = "Bearer"
        if oauth:
            challenge += f' resource_metadata="{oauth.metadata_url}", scope="{SCOPE}"'
        key = None
        if scheme.lower() == "bearer" and token.isascii() and token.isprintable():
            if token.startswith(API_KEY_PREFIX):
                key = token
            elif oauth and token.count(".") == 2:
                credential = await run_in_threadpool(oauth.authorize, token)
                if credential:
                    key = credential.get_secret_value()

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=request.app, raise_app_exceptions=False),
            base_url="http://gallery/api/v1/",
        ) as api:
            if key:
                api.headers["X-API-Key"] = key
                me = await api.get("auth/me")
                if me.is_success and me.json().get("kind") == "api_key":
                    request.state.gallery = api
                    request.state.can_write = me.json()["can_write"]
                    await request.app.state.mcp.handle_request(scope, receive, send)
                    return
            await JSONResponse(
                {"detail": "A valid bearer token is required."},
                401,
                headers={"WWW-Authenticate": challenge},
            )(scope, receive, send)
