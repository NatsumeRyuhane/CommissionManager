from __future__ import annotations

from datetime import date
from hashlib import blake2s

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, contains_eager, selectinload

from app import images
from app.api.v1 import crud
from app.auth.deps import Principal, get_principal, require_edit
from app.db import get_db
from app.models import (
    Commission,
    CommissionFile,
    CommissionLike,
    CommissionMetadata,
    CommissionNode,
    Source,
    StorageObject,
    Visibility,
)
from app.schemas import (
    CommissionCreate,
    CommissionDetail,
    CommissionLikeUpdate,
    CommissionListItem,
    CommissionUpdate,
    CommissionVisibilityOut,
    CommissionVisibilityUpdate,
    CopyJsonOut,
    FileOut,
)
from app.storage import get_storage

router = APIRouter(prefix="/commissions", tags=["commissions"])


def _load_all(db: Session) -> list[Commission]:
    # Python's stable sort keeps this order when titles, dates or like counts tie.
    stmt = select(Commission).order_by(Commission.id).options(
        selectinload(Commission.meta),
        selectinload(Commission.labels),
        selectinload(Commission.characters),
        selectinload(Commission.artists),
        selectinload(Commission.sources),
        selectinload(Commission.nodes)
        .selectinload(CommissionNode.files)
        .joinedload(CommissionFile.storage_object)
        .load_only(StorageObject.checksum),
    )
    return list(db.scalars(stmt).unique())


def _get_one(db: Session, commission_id: int) -> Commission:
    commission = db.scalar(
        select(Commission)
        .where(Commission.id == commission_id)
        .options(
            selectinload(Commission.meta),
            selectinload(Commission.labels),
            selectinload(Commission.characters),
            selectinload(Commission.artists),
            selectinload(Commission.sources),
            selectinload(Commission.nodes),
        )
    )
    if commission is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commission not found")
    return commission


def _can_view_private(principal: Principal | None) -> bool:
    return principal is not None and principal.can_write


def _assert_commission_visible(
    commission: Commission,
    visibility_context: crud.VisibilityContext,
    principal: Principal | None,
) -> None:
    if _can_view_private(principal):
        return
    if not crud.publicly_visible(commission, visibility_context):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commission not found")


@router.get("", response_model=list[CommissionListItem])
def list_commissions(
    response: Response,
    db: Session = Depends(get_db),
    principal: Principal | None = Depends(get_principal),
    q: str | None = None,
    search_in: str = "title,description",
    categories: list[str] = Query(default=[]),
    tags: list[str] = Query(default=[]),
    rating: list[str] = Query(default=[]),
    status: list[str] = Query(default=[]),
    characters: list[str] = Query(default=[]),
    artists: list[str] = Query(default=[]),
    sources: list[str] = Query(default=[]),
    formats: list[str] = Query(default=[]),
    date_from: date | None = None,
    date_to: date | None = None,
    char_min: int | None = None,
    char_max: int | None = None,
    sort: str = "date",
    order: str = "desc",
    seed: int = Query(default=0, ge=0, le=2**32 - 1, description="Reuse for every random page"),
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    items = _load_all(db)
    visibility_context = crud.load_visibility_context(db)
    fields = {s.strip() for s in search_in.split(",") if s.strip()}

    selected_sources = [s.casefold() for s in sources]

    def keep(c: Commission) -> bool:
        meta = c.meta
        if q:
            needle = q.lower()
            haystack = []
            if "title" in fields and meta:
                haystack.append(meta.title or "")
            if "description" in fields and meta:
                haystack.append(meta.description or "")
            if needle not in " \n".join(haystack).lower():
                return False
        # taxonomy filters support the "(none)" sentinel (match records with
        # nothing set) alongside concrete values, combined with OR
        if not crud.matches_multi_filter(categories, crud.categories_of(c)):
            return False
        if not crud.matches_multi_filter(tags, crud.tags_of(c)):
            return False
        if not crud.matches_multi_filter(characters, [ch.name for ch in c.characters]):
            return False
        if not crud.matches_multi_filter(artists, [a.name for a in c.artists]):
            return False
        if selected_sources:
            visible = crud.visible_sources(c, visibility_context, _can_view_private(principal))
            if not crud.matches_multi_filter(selected_sources, [s.casefold() for s in visible]):
                return False
        if rating and (not meta or meta.rating.value not in rating):
            return False
        # status is always set, so it has no "(none)" option — plain membership
        if status and (not meta or meta.status.value not in status):
            return False
        if formats and not set(formats) & set(crud.formats_of(c)):
            return False
        if date_from or date_to:
            commission_date = crud.commission_date(c)
            if date_from and (commission_date is None or commission_date < date_from):
                return False
            if date_to and (commission_date is None or commission_date > date_to):
                return False
        n_chars = len(c.characters)
        if char_min is not None and n_chars < char_min:
            return False
        if char_max is not None and n_chars > char_max:
            return False
        return True

    filtered = [c for c in items if keep(c)]
    if not _can_view_private(principal):
        filtered = [c for c in filtered if crud.publicly_visible(c, visibility_context)]

    def sort_key(c: Commission):
        if sort == "popular":
            return c.like_count
        if sort == "random":
            # A rank per ID keeps the same relative order across pages, filters
            # and workers, regardless of the order PostgreSQL returned the rows.
            return blake2s(f"{seed}:{c.id}".encode(), digest_size=8).digest(), c.id
        meta = c.meta
        if sort == "title":
            return (meta.title or "").lower() if meta else ""
        # "date" sorts by the latest update: the topmost stage's start date
        return crud.commission_date(c) or date.min

    filtered.sort(key=sort_key, reverse=(order == "desc"))
    response.headers["X-Total-Count"] = str(len(filtered))
    page = filtered[offset : offset + limit]
    return [
        crud.serialize_list_item(c, visibility_context, include_private=_can_view_private(principal))
        for c in page
    ]


@router.post("", response_model=CommissionDetail, status_code=status.HTTP_201_CREATED)
def create_commission(
    body: CommissionCreate,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_edit),
):
    commission = crud.create_commission(db, body)
    return crud.serialize_detail(
        commission, crud.load_visibility_context(db), include_private=True
    )


@router.get("/sources")
def list_sources(
    db: Session = Depends(get_db),
    principal: Principal | None = Depends(get_principal),
) -> list[str]:
    """Only suggest sources the caller can see, independent of gallery pagination."""
    meta = CommissionMetadata
    if _can_view_private(principal):
        sources = db.scalars(select(Source.name).select_from(Commission).join(Commission.sources).distinct())
    else:
        context = crud.load_visibility_context(db)
        # Skip private fields before loading the stages needed to check public visibility.
        stmt = (
            select(Commission)
            .join(Commission.meta)
            .where(
                Commission.sources.any(),
                func.coalesce(meta.source_public_override, context.fields["source"]),
            )
            .options(
                contains_eager(Commission.meta),
                selectinload(Commission.sources),
                selectinload(Commission.nodes).selectinload(CommissionNode.files),
            )
        )
        sources = {
            source.name for c in db.scalars(stmt) if crud.publicly_visible(c, context)
            for source in c.sources
        }
    return sorted(sources, key=str.casefold)


@router.get("/{commission_id}", response_model=CommissionDetail)
def get_commission(
    commission_id: int,
    db: Session = Depends(get_db),
    principal: Principal | None = Depends(get_principal),
):
    commission = _get_one(db, commission_id)
    visibility_context = crud.load_visibility_context(db)
    _assert_commission_visible(commission, visibility_context, principal)
    return crud.serialize_detail(
        commission, visibility_context, include_private=_can_view_private(principal)
    )


@router.put("/{commission_id}/like")
def set_like(
    commission_id: int,
    body: CommissionLikeUpdate,
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Set a single anonymous like. Replaying the same request is safe."""
    commission = _get_one(db, commission_id)
    _assert_commission_visible(commission, crud.load_visibility_context(db), principal=None)
    if body.liked:
        db.execute(
            insert(CommissionLike)
            .values(commission_id=commission_id, token=body.token)
            .on_conflict_do_nothing()
        )
    else:
        db.execute(
            delete(CommissionLike).where(
                CommissionLike.commission_id == commission_id,
                CommissionLike.token == body.token,
            )
        )
    db.commit()
    db.refresh(commission, ["like_count"])
    return {"like_count": commission.like_count}


@router.patch("/{commission_id}", response_model=CommissionDetail)
def update_commission(
    commission_id: int,
    body: CommissionUpdate,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_edit),
):
    commission = _get_one(db, commission_id)
    if body.cover_file_id is not None:
        image_file_ids = {f.id for n in commission.nodes for f in n.files if f.is_image}
        if body.cover_file_id not in image_file_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="cover_file_id must reference an image file belonging to this commission",
            )
    return crud.serialize_detail(
        crud.update_commission(db, commission, body),
        crud.load_visibility_context(db),
        include_private=True,
    )


@router.delete("/{commission_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_commission(
    commission_id: int,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_edit),
):
    commission = _get_one(db, commission_id)
    object_ids = {
        file.storage_object_id for node in commission.nodes for file in node.files
    }
    # cover_file_id references a file we're about to cascade-delete; clear it first
    if commission.meta:
        commission.meta.cover_file_id = None
        db.flush()
    db.delete(commission)
    db.flush()
    # clean up stored bytes (originals + cached derivatives) for storage objects
    # that no remaining file references
    if object_ids:
        still_used = set(
            db.scalars(
                select(CommissionFile.storage_object_id).where(
                    CommissionFile.storage_object_id.in_(object_ids)
                )
            )
        )
        storage = get_storage()
        for object_id in object_ids - still_used:
            obj = db.get(StorageObject, object_id)
            if obj is None:
                continue
            try:
                storage.delete(obj.key, bucket=obj.bucket)
            except OSError:
                pass
            images.delete_derivatives(storage, obj.id, obj.checksum)
            db.delete(obj)
    db.commit()


@router.get("/{commission_id}/copy-json", response_model=CopyJsonOut)
def copy_json(
    commission_id: int,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_edit),
):
    """Agent-friendly payload: internal id + endpoint URLs, never API credentials."""
    return crud.serialize_copy_json(_get_one(db, commission_id))


@router.get("/{commission_id}/files", response_model=list[FileOut])
def commission_files(
    commission_id: int,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_edit),
):
    commission = _get_one(db, commission_id)
    cover_id = commission.meta.cover_file_id if commission.meta else None
    visibility_context = crud.load_visibility_context(db)
    return [
        crud.file_out(f, cover_id, visibility_context)
        for n in commission.nodes
        for f in n.files
    ]


@router.get("/{commission_id}/images", response_model=list[FileOut])
def commission_images(
    commission_id: int,
    visibility: Visibility = Visibility.public,
    db: Session = Depends(get_db),
    principal: Principal | None = Depends(get_principal),
):
    if visibility != Visibility.public and (principal is None or not principal.can_write):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Private images require admin login or a write-scoped API key.",
        )
    commission = _get_one(db, commission_id)
    cover_id = commission.meta.cover_file_id if commission.meta else None
    visibility_context = crud.load_visibility_context(db)
    if visibility == Visibility.public:
        _assert_commission_visible(commission, visibility_context, principal)
    out = []
    for n in crud.ordered_nodes(commission):
        for f in n.files:
            if f.is_image and crud.effective_file_visibility(f, visibility_context) == visibility:
                out.append(crud.file_out(f, cover_id, visibility_context))
    return out


@router.get("/{commission_id}/visibility", response_model=CommissionVisibilityOut)
def get_commission_visibility(
    commission_id: int,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_edit),
):
    commission = _get_one(db, commission_id)
    return crud.serialize_commission_visibility(
        commission, crud.load_visibility_context(db)
    )


@router.patch("/{commission_id}/visibility", response_model=CommissionVisibilityOut)
def update_commission_visibility(
    commission_id: int,
    body: CommissionVisibilityUpdate,
    db: Session = Depends(get_db),
    _: Principal = Depends(require_edit),
):
    commission = _get_one(db, commission_id)
    if "visibility" in body.model_fields_set and commission.meta is not None:
        commission.meta.visibility_override = body.visibility
    if body.fields is not None and commission.meta is not None:
        provided = body.fields.model_dump(exclude_unset=True)
        # Per-commission overrides don't make sense for these fields: title
        # and description live tightly with the commission's overall public/
        # private state, so configuring them independently per-record only
        # creates inconsistent surfaces (a "public" commission with a hidden
        # title looks broken to readers). The site-wide default still applies;
        # only the per-record override is locked. `null` is allowed because
        # the frontend sends the full field map on Save and inherit-as-null
        # is the legitimate value here.
        for immutable in ("title", "description"):
            if immutable in provided and provided[immutable] is not None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        f"Per-commission visibility override for '{immutable}' "
                        "is not configurable; the site-wide default applies."
                    ),
                )
        for field, value in provided.items():
            setattr(commission.meta, crud.FIELD_OVERRIDE_ATTRS[field], value)

    nodes_by_id = {node.id: node for node in commission.nodes}
    files_by_id = {
        file.id: file for node in commission.nodes for file in node.files
    }
    if body.nodes is not None:
        missing = set(body.nodes) - set(nodes_by_id)
        if missing:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="nodes contains ids outside this commission",
            )
        if any(
            nodes_by_id[node_id].is_detached and visibility == Visibility.public
            for node_id, visibility in body.nodes.items()
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="The detached node must remain private",
            )
        for node_id, visibility in body.nodes.items():
            nodes_by_id[node_id].visibility_override = visibility
    if body.files is not None:
        missing = set(body.files) - set(files_by_id)
        if missing:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="files contains ids outside this commission",
            )
        if any(
            files_by_id[file_id].node.is_detached and visibility == Visibility.public
            for file_id, visibility in body.files.items()
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Files in the detached node must remain private",
            )
        for file_id, visibility in body.files.items():
            files_by_id[file_id].visibility_override = visibility

    db.commit()
    commission = _get_one(db, commission_id)
    return crud.serialize_commission_visibility(
        commission, crud.load_visibility_context(db)
    )
