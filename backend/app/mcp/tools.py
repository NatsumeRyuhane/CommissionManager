"""Narrow gallery operations. All storage and visibility decisions stay in REST."""

import base64
import binascii
from typing import ClassVar

import httpx
from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from app.models import CommissionStatus, Rating
from app.schemas import CommissionDetail, CommissionListItem, FileOut


class ToolError(Exception):
    """A message safe to return to an MCP client."""


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    read_only: ClassVar[bool] = False
    replaces: ClassVar[bool] = False
    output: ClassVar[type[BaseModel] | None] = None

    async def run(self, api: httpx.AsyncClient) -> dict:
        raise NotImplementedError


class SearchPage(BaseModel):
    items: list[CommissionListItem]
    total: int
    next_offset: int | None


class Search(Operation):
    """Find commissions by title/description and taxonomy names. Use __none__ for missing labels."""

    read_only = True
    output = SearchPage
    q: str | None = None
    categories: list[str] = []
    tags: list[str] = []
    artists: list[str] = []
    characters: list[str] = []
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)

    async def run(self, api: httpx.AsyncClient) -> dict:
        response = await api.get("commissions", params=self.model_dump(exclude_none=True))
        items = response.raise_for_status().json()
        total = int(response.headers["X-Total-Count"])
        end = self.offset + len(items)
        return {"items": items, "total": total, "next_offset": end if end < total else None}


class GetCommission(Operation):
    """Inspect metadata, stage (node) IDs, file IDs, cover and visibility before editing."""

    read_only = True
    output = CommissionDetail
    commission_id: PositiveInt

    async def run(self, api: httpx.AsyncClient) -> dict:
        return (await api.get(f"commissions/{self.commission_id}")).raise_for_status().json()


class Taxonomy(Operation):
    """Look up existing labels, characters, artists and aliases by name before assigning names."""

    read_only = True
    q: str = ""

    async def run(self, api: httpx.AsyncClient) -> dict:
        return {
            path: (await api.get(path, params={"q": self.q})).raise_for_status().json()
            for path in ("labels", "characters", "artists")
        }


class Metadata(Operation):
    output = CommissionDetail
    title: str | None = None
    description: str | None = None
    rating: Rating | None = None
    status: CommissionStatus | None = None
    category_names: list[str] | None = None
    tag_names: list[str] | None = None
    artist_names: list[str] | None = None
    character_names: list[str] | None = None


class CreateCommission(Metadata):
    """Create a private commission. Omit node_names to use default stages. Returns stage IDs."""

    node_names: list[str] | None = None

    async def run(self, api: httpx.AsyncClient) -> dict:
        body = self.model_dump(mode="json", exclude_none=True)
        body["visibility_override"] = "private"
        return (await api.post("commissions", json=body)).raise_for_status().json()


class UpdateCommission(Metadata):
    """Edit metadata or cover. Omitted/null fields stay unchanged. Lists replace all names."""

    replaces = True
    commission_id: PositiveInt
    cover_file_id: PositiveInt | None = None

    async def run(self, api: httpx.AsyncClient) -> dict:
        body = self.model_dump(mode="json", exclude_none=True, exclude={"commission_id"})
        if not body:
            raise ToolError("Supply at least one field to change.")
        response = await api.patch(f"commissions/{self.commission_id}", json=body)
        return response.raise_for_status().json()


class SetFocalPoint(Operation):
    """Set image focus from the upper left using normalized coordinates and optional zoom."""

    replaces = True
    output = FileOut
    file_id: PositiveInt
    focal_x: float = Field(ge=0, le=1)
    focal_y: float = Field(ge=0, le=1)
    focal_zoom: float | None = Field(None, ge=1, le=3)

    async def run(self, api: httpx.AsyncClient) -> dict:
        data = self.model_dump(exclude_none=True, exclude={"file_id"})
        response = await api.patch(f"files/{self.file_id}/focal", data=data)
        return response.raise_for_status().json()


class Upload(Operation):
    output = FileOut
    commission_id: PositiveInt
    node_id: PositiveInt
    allow_public: bool = Field(False, description="Only true with approval for a public stage.")

    async def check_destination(self, api: httpx.AsyncClient) -> None:
        detail = await GetCommission(commission_id=self.commission_id).run(api)
        node = next((n for n in detail["nodes"] if n["id"] == self.node_id), None)
        if not node or node["is_detached"]:
            raise ToolError("Choose a regular stage belonging to this commission.")
        if (
            detail["effective_visibility"] != "private"
            and node["effective_visibility"] != "private"
            and not self.allow_public
        ):
            raise ToolError(
                "This stage may be public. Confirm visibility before setting allow_public."
            )

    async def save(self, api: httpx.AsyncClient, name: str, data: bytes) -> dict:
        if (
            not name
            or len(name.encode()) > 200
            or name in (".", "..")
            or any(c in name for c in '/\\:"')
            or not name.isprintable()
        ):
            raise ToolError("Provide a short plain filename without paths or control characters.")
        if not data:
            raise ToolError("The file is empty.")
        response = await api.post(f"nodes/{self.node_id}/files", files={"upload": (name, data)})
        return response.raise_for_status().json()


class UploadBytes(Upload):
    """Append one base64-encoded file (2 MiB maximum) to a stage. Check before retrying."""

    file_name: str
    data_base64: str = Field(max_length=2_796_204)

    async def run(self, api: httpx.AsyncClient) -> dict:
        try:
            data = base64.b64decode(self.data_base64, validate=True)
        except (binascii.Error, ValueError):
            raise ToolError("Provide standard base64 without a data URL prefix.") from None
        if len(data) > 2 * 1024 * 1024:
            raise ToolError("File exceeds 2 MiB. Use the gallery uploader.")
        await self.check_destination(api)
        return await self.save(api, self.file_name, data)
