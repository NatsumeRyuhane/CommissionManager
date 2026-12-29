"""Receive temporary file references from a configured MCP host."""

import asyncio
import mimetypes

import httpx
from typing_extensions import NotRequired, TypedDict

from app.core.config import settings
from app.mcp.tools import ToolError, Upload

MAX_BYTES = 32 * 1024 * 1024


class FileReference(TypedDict):
    download_url: str
    file_id: str
    file_name: NotRequired[str]
    mime_type: NotRequired[str]


def trusted_hosts() -> set[str]:
    return {h.strip().lower() for h in settings.mcp_file_hosts.split(",") if h.strip()}


async def download(source: str) -> bytes:
    try:
        url = httpx.URL(source)
    except httpx.InvalidURL:
        raise ToolError("Invalid attachment URL.") from None
    if (
        url.scheme != "https"
        or url.port is not None
        or url.userinfo
        or url.fragment
        or url.raw_host.decode("ascii") not in trusted_hosts()
    ):
        raise ToolError("Use an HTTPS attachment from a configured file host.")

    # A single transport request avoids redirects, cookies, gallery credentials
    # and the HTTP client's INFO log of the complete signed URL.
    request = httpx.Request("GET", url, headers={"Accept-Encoding": "identity"})
    async with asyncio.timeout(45), httpx.AsyncHTTPTransport(trust_env=False) as transport:
        response = await transport.handle_async_request(request)
        try:
            if (
                response.status_code != 200
                or response.headers.get("content-encoding", "identity") != "identity"
            ):
                raise ToolError("Attachment unavailable. Reattach the original file.")
            data = bytearray()
            async for chunk in response.aiter_raw():
                if len(data) + len(chunk) > MAX_BYTES:
                    raise ToolError("Attachment exceeds 32 MiB. Use the gallery uploader.")
                data.extend(chunk)
            return bytes(data)
        finally:
            await response.aclose()


class UploadFile(Upload):
    """Upload one attached file (32 MiB maximum) to a stage. Only use user-provided attachments."""

    file: FileReference
    file_name: str | None = None

    async def run(self, api: httpx.AsyncClient) -> dict:
        name = self.file_name or self.file.get("file_name")
        if not name:
            extension = mimetypes.guess_extension(self.file.get("mime_type", ""))
            if not extension:
                raise ToolError("Supply file_name with the original extension.")
            name = "attachment" + extension
        await self.check_destination(api)
        try:
            data = await download(self.file["download_url"])
        except (httpx.HTTPError, TimeoutError):
            raise ToolError("Download failed. Reattach the original file.") from None
        # The stage may have changed while waiting on an external service.
        await self.check_destination(api)
        return await self.save(api, name, data)
