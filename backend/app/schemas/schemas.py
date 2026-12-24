from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import (
    CommissionStatus,
    LabelType,
    Rating,
    Visibility,
    VisibilityPreset,
    WebhookEvent,
)


# ---------------------------------------------------------------- auth
class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------------------------------------------------------------- lookups
def _strip_required(name: str) -> str:
    """
    Strip leading and trailing whitespace from `name` and ensure the result is not empty.
    
    Parameters:
        name (str): String to trim.
    
    Returns:
        str: The trimmed string.
    
    Raises:
        ValueError: If the trimmed string is empty.
    """
    name = name.strip()
    if not name:
        raise ValueError("name must not be empty")
    return name


def _strip_optional(name: str | None) -> str | None:
    """
    Return the given string with surrounding whitespace removed, or None if the input is None.
    
    Parameters:
        name (str | None): The input string to trim, or None.
    
    Returns:
        str | None: The trimmed string, or None when `name` is None.
    
    Raises:
        ValueError: If `name` is not None and is empty after trimming.
    """
    if name is None:
        return None
    return _strip_required(name)


class _AliasOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    alias: str


class LabelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    type: LabelType
    aliases: list[_AliasOut] = []


class LabelCreate(BaseModel):
    name: str
    type: LabelType

    @field_validator("name")
    @classmethod
    def _strip(cls, name: str) -> str:
        """
        Strip surrounding whitespace from `name` and ensure the result is not empty.
        
        Returns:
            The trimmed `name` string.
        """
        return _strip_required(name)


class LabelUpdate(BaseModel):
    name: str | None = None
    type: LabelType | None = None

    @field_validator("name")
    @classmethod
    def _strip(cls, name: str | None) -> str | None:
        """
        Trim a possibly-None string and enforce non-empty when present.
        
        If `name` is `None`, returns `None`. Otherwise strips surrounding whitespace and returns the result.
        Raises `ValueError("name must not be empty")` if the stripped string is empty.
        
        Parameters:
            name (str | None): The input string to normalize.
        
        Returns:
            str | None: The trimmed string, or `None` when input is `None`.
        
        Raises:
            ValueError: If the input is not `None` and the trimmed string is empty.
        """
        return _strip_optional(name)


class CharacterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    aliases: list[_AliasOut] = []
    # Frontend reads this to render the "has character page" marker on chips,
    # typeahead rows, and directory cards.
    has_page: bool = False


class CharacterCreate(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def _strip(cls, name: str) -> str:
        """
        Strip surrounding whitespace from `name` and ensure the result is not empty.
        
        Returns:
            The trimmed `name` string.
        """
        return _strip_required(name)


class CharacterUpdate(BaseModel):
    name: str | None = None

    @field_validator("name")
    @classmethod
    def _strip(cls, name: str | None) -> str | None:
        """
        Trim a possibly-None string and enforce non-empty when present.
        
        If `name` is `None`, returns `None`. Otherwise strips surrounding whitespace and returns the result.
        Raises `ValueError("name must not be empty")` if the stripped string is empty.
        
        Parameters:
            name (str | None): The input string to normalize.
        
        Returns:
            str | None: The trimmed string, or `None` when input is `None`.
        
        Raises:
            ValueError: If the input is not `None` and the trimmed string is empty.
        """
        return _strip_optional(name)


class ArtistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    info_xml: str | None = None
    aliases: list[_AliasOut] = []


class ArtistCreate(BaseModel):
    name: str
    info_xml: str | None = None

    @field_validator("name")
    @classmethod
    def _strip(cls, name: str) -> str:
        """
        Strip surrounding whitespace from `name` and ensure the result is not empty.
        
        Returns:
            The trimmed `name` string.
        """
        return _strip_required(name)


class ArtistUpdate(BaseModel):
    name: str | None = None
    info_xml: str | None = None

    @field_validator("name")
    @classmethod
    def _strip(cls, name: str | None) -> str | None:
        """
        Trim a possibly-None string and enforce non-empty when present.
        
        If `name` is `None`, returns `None`. Otherwise strips surrounding whitespace and returns the result.
        Raises `ValueError("name must not be empty")` if the stripped string is empty.
        
        Parameters:
            name (str | None): The input string to normalize.
        
        Returns:
            str | None: The trimmed string, or `None` when input is `None`.
        
        Raises:
            ValueError: If the input is not `None` and the trimmed string is empty.
        """
        return _strip_optional(name)


class AliasCreate(BaseModel):
    alias: str

    @field_validator("alias")
    @classmethod
    def _strip(cls, alias: str) -> str:
        """
        Strip whitespace from `alias` and ensure the result is not empty.
        
        Parameters:
            alias (str): The alias string to normalize.
        
        Returns:
            str: The alias with leading and trailing whitespace removed.
        
        Raises:
            ValueError: If the stripped alias is empty.
        """
        return _strip_required(alias)


# ---------------------------------------------------------------- files / nodes
class FileOut(BaseModel):
    id: int
    node_id: int
    position: int
    format: str
    label: str | None = None
    is_image: bool
    width: int | None = None
    height: int | None = None
    focal_x: float | None = None
    focal_y: float | None = None
    focal_zoom: float | None = None
    visibility: Visibility | None = None
    effective_visibility: Visibility | None = None
    url: str
    # preset name -> derivative URL (/files/{id}/image?size=...); None for non-images
    image_urls: dict[str, str] | None = None
    is_cover: bool = False


class FileMove(BaseModel):
    node_id: int


class UploadProgressOut(BaseModel):
    upload_id: str
    status: Literal["receiving", "processing", "completed", "failed"]
    received_bytes: int
    total_bytes: int | None = None
    percentage: int | None = None
    detail: str | None = None


class FileReorder(BaseModel):
    file_ids: list[int]


class NodeOut(BaseModel):
    id: int
    name: str
    position: int | None = None
    started_at: datetime | None = None
    is_detached: bool
    visibility: Visibility | None = None
    effective_visibility: Visibility | None = None
    files: list[FileOut] = []


class NodeCreate(BaseModel):
    name: str


class NodeUpdate(BaseModel):
    name: str | None = None
    started_at: datetime | None = None

    @field_validator("name")
    @classmethod
    def name_must_not_be_empty(cls, name: str | None) -> str | None:
        if name is None:
            return None
        name = name.strip()
        if not name:
            raise ValueError("name must not be empty")
        return name


class NodeReorder(BaseModel):
    node_ids: list[int]


class CoverOut(BaseModel):
    # Optional fast path. image_urls remains authoritative on a CDN miss.
    cdn_image_urls: dict[str, str] | None = None
    file_id: int
    url: str
    # preset name -> derivative URL (/files/{id}/image?size=...)
    image_urls: dict[str, str] | None = None
    width: int | None = None
    height: int | None = None
    focal_x: float | None = None
    focal_y: float | None = None
    focal_zoom: float | None = None


# ---------------------------------------------------------------- commission output
class CommissionLikeUpdate(BaseModel):
    token: UUID
    liked: bool


class CommissionListItem(BaseModel):
    id: int
    like_count: int
    can_like: bool
    title: str | None = None
    rating: Rating | None = None
    status: CommissionStatus | None = None
    visibility: Visibility | None = None
    effective_visibility: Visibility | None = None
    categories: list[str] = []
    tags: list[str] = []
    characters: list[str] = []
    artists: list[str] = []
    formats: list[str] = []
    cover: CoverOut | None = None


class CommissionDetail(CommissionListItem):
    description: str | None = None
    sources: list[str] = []
    source: str | None = None  # Compatibility for single-source clients.
    confirmed_at: datetime | None = None
    price_amount: Decimal | None = None
    price_currency: str | None = None
    nodes: list[NodeOut] = []
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------- commission input
def _clean_source(value: str) -> str | None:
    value = value.strip()
    if value.casefold() == "__none__":
        raise ValueError("Reserved for filtering commissions without a source")
    return value or None


SourceName = Annotated[str, AfterValidator(_strip_required), AfterValidator(_clean_source)]


class SourceNameIn(BaseModel):
    name: SourceName


class SourceAliasIn(BaseModel):
    alias: SourceName


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    aliases: list[_AliasOut] = []


class _SourceFields(BaseModel):
    source_names: list[SourceName] | None = None
    source: Annotated[str, AfterValidator(_clean_source)] | None = None

    @model_validator(mode="after")
    def normalize_source(self):
        if "source" in self.model_fields_set:
            if self.source_names is not None:
                raise ValueError("Specify either source_names or source")
            self.source_names = [self.source] if self.source else []
        return self


class CommissionCreate(_SourceFields):
    title: str | None = None
    description: str | None = None
    rating: Rating = Rating.general
    status: CommissionStatus = CommissionStatus.ongoing
    confirmed_at: datetime | None = None
    price_amount: Decimal | None = None
    price_currency: str | None = None
    visibility_override: Visibility | None = None
    category_names: list[str] = []
    tag_names: list[str] = []
    character_names: list[str] = []
    artist_names: list[str] = []
    node_names: list[str] = []

    @field_validator("title")
    @classmethod
    def blank_title_means_none(cls, title: str | None) -> str | None:
        if title is None:
            return None
        return title.strip() or None


class CommissionUpdate(_SourceFields):
    title: str | None = None
    description: str | None = None
    rating: Rating | None = None
    status: CommissionStatus | None = None
    confirmed_at: datetime | None = None
    price_amount: Decimal | None = None
    price_currency: str | None = None
    cover_file_id: int | None = None
    visibility_override: Visibility | None = None
    category_names: list[str] | None = None
    tag_names: list[str] | None = None
    character_names: list[str] | None = None
    artist_names: list[str] | None = None

    @field_validator("title")
    @classmethod
    def blank_title_means_none(cls, title: str | None) -> str | None:
        # omitting the field leaves the title unchanged (model_fields_set decides);
        # an explicit null or blank string clears it
        if title is None:
            return None
        return title.strip() or None


# ---------------------------------------------------------------- agent payload
class CopyJsonOut(BaseModel):
    id: int
    title: str
    sources: list[str] = []
    source: str | None = None  # Compatibility for single-source clients.
    confirmed_at: datetime | None = None
    category: str | None = None
    rating: Rating
    tags: list[str] = []
    characters: list[str] = []
    artists: list[str] = []
    files_endpoint: str
    public_images_endpoint: str


# ---------------------------------------------------------------- api keys
class ApiKeyCreate(BaseModel):
    name: str
    scopes: list[str] = ["read"]


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    prefix: str
    scopes: str
    created_at: datetime
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None


class ApiKeyCreated(ApiKeyOut):
    full_key: str


# ---------------------------------------------------------------- settings / visibility
class VisibilityFieldDefaults(BaseModel):
    title: bool
    description: bool
    labels: bool
    rating: bool
    characters: bool
    artists: bool
    source: bool
    confirmed_at: bool
    price: bool


class VisibilityFieldDefaultsPatch(BaseModel):
    title: bool | None = None
    description: bool | None = None
    labels: bool | None = None
    rating: bool | None = None
    characters: bool | None = None
    artists: bool | None = None
    source: bool | None = None
    confirmed_at: bool | None = None
    price: bool | None = None


class VisibilityStageDefaultIn(BaseModel):
    stage_name: str
    visibility: Visibility
    position: int = 0
    note: str | None = None


class VisibilityStageDefaultOut(VisibilityStageDefaultIn):
    id: int


class VisibilitySettingsOut(BaseModel):
    default_stage_names: list[str]
    allow_public_original_download: bool
    preset: VisibilityPreset
    default_commission_visibility: Visibility
    default_stage_visibility: Visibility
    fields: VisibilityFieldDefaults
    stage_defaults: list[VisibilityStageDefaultOut]
    updated_at: datetime | None = None


class _SharedSettingsUpdate(BaseModel):
    # Keep the original site PATCH compatible with older clients.
    default_stage_names: list[str] | None = None
    allow_public_original_download: bool | None = None

    @field_validator("default_stage_names")
    @classmethod
    def stage_names_must_not_be_blank(cls, names: list[str] | None) -> list[str] | None:
        if names is None:
            return None
        cleaned = [name.strip() for name in names if name.strip()]
        # the template persists comma-separated, so a comma inside a name would
        # split into separate stages on the way back out
        if any("," in name for name in cleaned):
            raise ValueError("stage names must not contain commas")
        # mirror the stored ", ".join(...) form: n - 1 two-character separators
        if sum(len(name) for name in cleaned) + 2 * max(0, len(cleaned) - 1) > 500:
            raise ValueError("default_stage_names is too long")
        return cleaned


class VisibilitySettingsUpdate(_SharedSettingsUpdate):
    preset: VisibilityPreset | None = None
    default_commission_visibility: Visibility | None = None
    default_stage_visibility: Visibility | None = None
    fields: VisibilityFieldDefaultsPatch | None = None
    stage_defaults: list[VisibilityStageDefaultIn] | None = None


DEFAULT_FILTER_ORDER = (
    "rating", "status", "sources", "categories", "characters", "tags", "artists",
)


class SiteSettingsOut(BaseModel):
    site_title: str
    filter_order: list[str]
    default_stage_names: list[str]
    allow_public_original_download: bool
    allow_direct_upload: bool
    updated_at: datetime | None = None


class SiteSettingsUpdate(_SharedSettingsUpdate):
    site_title: str | None = Field(default=None, max_length=120)
    allow_direct_upload: bool | None = None

    filter_order: list[str] | None = None

    @field_validator("filter_order")
    @classmethod
    def validate_filter_order(cls, order: list[str] | None) -> list[str] | None:
        if order is not None and sorted(order) != sorted(DEFAULT_FILTER_ORDER):
            raise ValueError("Include each gallery filter group exactly once")
        return order

    @field_validator("site_title")
    @classmethod
    def site_title_must_not_be_empty(cls, title: str | None) -> str | None:
        if title is None:
            return None
        title = title.strip()
        if not title:
            raise ValueError("site_title must not be empty")
        return title


class VisibilityFieldState(BaseModel):
    field: str
    public: bool | None = None
    effective_public: bool


class FileVisibilityState(BaseModel):
    id: int
    label: str | None = None
    format: str
    is_image: bool
    visibility: Visibility | None = None
    effective_visibility: Visibility


class NodeVisibilityState(BaseModel):
    id: int
    name: str
    is_detached: bool
    visibility: Visibility | None = None
    effective_visibility: Visibility
    files: list[FileVisibilityState]


class CommissionVisibilityOut(BaseModel):
    commission_id: int
    visibility: Visibility | None = None
    effective_visibility: Visibility
    fields: list[VisibilityFieldState]
    nodes: list[NodeVisibilityState]


class CommissionVisibilityUpdate(BaseModel):
    visibility: Visibility | None = None
    fields: VisibilityFieldDefaultsPatch | None = None
    nodes: dict[int, Visibility | None] | None = None
    files: dict[int, Visibility | None] | None = None


class StorageSettingsOut(BaseModel):
    backend: str
    local_root: str | None = None
    s3_bucket: str | None = None
    s3_endpoint: str | None = None
    cdn_base_url: str | None = None
    configurable_via: str = "environment"


class StorageCapabilitiesOut(BaseModel):
    """Runtime storage capabilities — drives whether the frontend uses the proxied
    multipart endpoint or the browser-direct upload flow."""

    backend: str
    # Whether browsers may begin direct uploads right now: requires the backend to
    # support it, the env-level kill switch to be on, and the admin toggle to be on.
    direct_upload_available: bool
    # Reflects the admin toggle alone — distinguishes "operator turned it off" from
    # "this backend can't support it" so the settings UI shows the right hint.
    direct_upload_enabled: bool
    # True when the runtime backend supports direct uploads at all (s3, with the
    # env kill switch on). Lets the settings UI explain why the toggle is disabled.
    direct_upload_supported: bool


class UploadSessionCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=512)
    content_type: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(gt=0)
    label: str | None = Field(default=None, max_length=255)

    @field_validator("filename")
    @classmethod
    def _strip_filename(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("filename must not be empty")
        # The filename becomes the trailing segment of the object key; '/'
        # would let the client point at a different directory than the
        # server-generated key prefix expects.
        if "/" in value or "\\" in value:
            raise ValueError("filename must not contain path separators")
        return value


class UploadSessionOut(BaseModel):
    session_id: str
    upload_url: str
    upload_method: str
    upload_headers: dict[str, str]
    expires_at: datetime


class UploadSessionStatusOut(BaseModel):
    """Agent-facing view of a pending or finalized upload session. The derived
    `is_expired` / `is_finalized` flags keep callers from having to compare
    timestamps client-side."""

    session_id: str
    node_id: int
    filename: str
    content_type: str
    expected_size_bytes: int
    created_at: datetime
    expires_at: datetime
    finalized_at: datetime | None
    commission_file_id: int | None
    is_expired: bool
    is_finalized: bool


class WebhookCreate(BaseModel):
    url: str
    events: list[WebhookEvent]
    is_enabled: bool = True

    @field_validator("events")
    @classmethod
    def events_must_not_be_empty(cls, events: list[WebhookEvent]) -> list[WebhookEvent]:
        if not events:
            raise ValueError("at least one webhook event is required")
        return events


class WebhookUpdate(BaseModel):
    url: str | None = None
    events: list[WebhookEvent] | None = None
    is_enabled: bool | None = None

    @field_validator("events")
    @classmethod
    def events_must_not_be_empty(cls, events: list[WebhookEvent] | None) -> list[WebhookEvent] | None:
        if events == []:
            raise ValueError("at least one webhook event is required")
        return events


class WebhookOut(BaseModel):
    id: int
    url: str
    events: list[WebhookEvent]
    is_enabled: bool
    status: str
    created_at: datetime
    updated_at: datetime
    last_delivery_at: datetime | None = None
    last_status_code: int | None = None
    last_error: str | None = None


# ---------------------------------------------------------------- character pages
class CharacterPageCommission(BaseModel):
    """A commission as it appears on a character page (its cover image + identity)."""

    commission_id: int
    title: str
    cover: CoverOut | None = None


class CharacterPageSetItemOut(BaseModel):
    id: int
    position: int
    commission: CharacterPageCommission


class CharacterPageSetOut(BaseModel):
    id: int
    title: str
    description: str | None = None
    position: int
    items: list[CharacterPageSetItemOut] = []


class CharacterPageOut(BaseModel):
    character_id: int
    character_name: str
    about: str | None = None
    main_reference: CharacterPageCommission | None = None
    sets: list[CharacterPageSetOut] = []
    commission_count: int = 0
    updated_at: datetime | None = None


class CharacterPageUpdate(BaseModel):
    about: str | None = None
    main_reference_commission_id: int | None = None


class CharacterPageSetCreate(BaseModel):
    title: str
    description: str | None = None

    @field_validator("title")
    @classmethod
    def _strip_title(cls, title: str) -> str:
        return _strip_required(title)


class CharacterPageSetUpdate(BaseModel):
    title: str | None = None
    description: str | None = None

    @field_validator("title")
    @classmethod
    def _strip_title(cls, title: str | None) -> str | None:
        return _strip_optional(title)


class CharacterPageSetReorder(BaseModel):
    set_ids: list[int]


class CharacterPageSetItemsAdd(BaseModel):
    commission_ids: list[int]


class CharacterPageSetItemsReorder(BaseModel):
    item_ids: list[int]


class CharacterPageListItem(BaseModel):
    character_id: int
    character_name: str
    set_count: int
    commission_count_total: int
    commission_count_in_db: int
    main_reference: CharacterPageCommission | None = None
    updated_at: datetime | None = None
