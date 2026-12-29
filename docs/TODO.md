# Commission Manager — Build TODO

> Persistent roadmap across sessions. Source of truth for what's done and what's next.
> Design inputs: `docs/requirements.xml`, `docs/schema.dbml`, wireframes (Claude Design handoff).
> `docs/requirements.xml` is the original design brief; `docs/schema.dbml` is the current backend
> schema reference. See `docs/architecture.md` for documented drift.

## Decisions (locked)

- **Backend:** Python 3.12 + FastAPI + SQLAlchemy 2.x + Alembic, Postgres 16.
- **Frontend:** React 18 + Vite + TypeScript. Styling ported from the wireframe `styles.css` (Notion low-fi, warm paper palette). Plain CSS + CSS vars, no UI framework.
- **Storage:** abstracted layer; `local` filesystem backend first, `s3`/`gcs` later with no schema change.
- **Auth:** public read; password/session login for admin edit; scoped API keys for machine/agent access.
- **Deploy:** Docker Compose, single-owner self-host. Dev-first.
- **Agents:** REST and Streamable HTTP MCP with scoped API keys.

## Phase 1 — Core MVP (complete)

### Backend
- [x] Project scaffold (`backend/app`, config, db session)
- [x] SQLAlchemy models for all tables in `docs/schema.dbml`
- [x] Alembic baseline migration
- [x] Storage abstraction + local backend
- [x] Auth: admin password/session + API-key dependency (scopes: read / write)
- [x] Local agent CLI and shared skill for API-key setup, search, taxonomy,
  private commission creation, metadata edits, direct S3 or proxied uploads with
  batch preflight and per-file revalidation, and read-only duplicate checks
  against the gallery and within a local batch
- [x] Saved agent credentials load on Windows with filesystem ACLs and
  retain owner-only mode checks on POSIX
- [x] REST API v1:
  - [x] `commissions` CRUD (+ metadata, labels, characters, artists)
  - [x] `commissions/{id}/files`, `/images?visibility=`
  - [x] `commissions/{id}/copy-json` (the documented agent payload, no credentials)
  - [x] list endpoint with search / filter / sort
  - [x] Seeded random ordering across commission pages and filtered subsets
  - [x] Anonymous likes for publicly visible commissions, reversible by token, with
    counts on list and detail responses and popularity sorting before pagination
  - [x] list pagination (`limit`/`offset`) + `X-Total-Count` header
  - [x] `labels`, `characters`, `artists` read
  - [x] Case-insensitive taxonomy uniqueness and literal typeahead matching
  - [x] file upload -> storage object, image dimension probe
  - [x] agent-queryable file upload progress via optional upload ID
  - [x] lifecycle node management (add/rename/reorder/delete + detached reparenting)
  - [x] `cover_file_id` validation (must be an image file of the commission; cleared on file delete)
- [x] Seed script with sample data for dev
- [x] Pytest harness + API coverage (auth, API keys, CRUD, filters/sort, files, nodes, cover, lookups, pagination)
- [x] Self-contained tests: ephemeral Postgres via `testcontainers` (no dependency on the dev
  compose stack; `CMGR_TEST_DATABASE_URL` overrides for CI)
- [x] GitHub Actions CI on pull requests and pushes to `main`: backend `ruff check` + `pytest`
  (against a Postgres service container) and frontend `pnpm build` (typecheck + bundle) run in
  parallel
- [x] Config: all settings required from env / `.env` (no in-code defaults); `.env.example` committed
- [x] Gallery starts on Random. Each browser keeps its shuffle across navigation,
  reloads, filters, and 24-item pages. Selecting Random always reshuffles,
  including when switching from another sort or using the gallery menu.
  Opening a tab leaves an existing saved shuffle untouched.
  Only the selected sort shows an icon, placed after its label.
- [x] Wire frontend gallery to read `X-Total-Count` (paginate beyond 60)
- [x] Revalidate the gallery HTML on reload so new builds replace stale menus.

### Frontend
- [x] Vite + React + TS scaffold
- [x] Port `styles.css` + fonts
- [x] Primitives: Chip, Cover/ImgPh, FaGallery, filter popover, buttons
- [x] Pages: Auth gate, Home/Gallery, Detail, Add/Edit
- [x] API client + types (commissions, nodes, files, paged list)
- [x] Router + public-read / admin-edit gating
- [x] Edit page: lifecycle stage management (add/rename/reorder/delete)
- [x] Edit page: per-stage file upload/delete + set cover
- [x] Edit page: per-file upload percentage previews + red failure state
- [x] Lifecycle images: node-scoped viewer with keyboard/thumbnail navigation and
  original/large/medium/small image downloads
- [x] Edit page: Firefox-compatible drag-and-drop uploads + persisted file reorder within a stage
- [x] Gallery: total count (X-Total-Count) + load-more pagination
- [x] Gallery tiles open in a new tab by default. Right-click a tile or press
  Shift+F10 to open or edit it in the current tab, copy its link, or filter
  by artist or character. Right-click empty space or focus the gallery after
  the toolbar and press Shift+F10 for gallery actions.
  Escape returns focus to the tile or gallery. Shift-right-click keeps the browser menu.
- [x] Context menus fade and scale from the pointer, including near viewport
  edges. Reduced-motion preferences skip the animation.
- [x] Character cards link directly to pinned references from their context
  menus. Pinned and curated artwork use the gallery's new-tab and link actions.
- [x] Stage thumbnails open or copy a link to a specific image in the viewer.
  Links respect existing visibility rules. Editors can also set the cover.
- [x] Right-click inside the viewer to zoom around a point, fit the image to
  the window, copy its link, or save at the selected resolution.
- [x] Gallery and detail hearts with browser-local undo, plus a remembered Popular
  sort that starts with the most liked works
- [x] Focal-point reticle editor on uploaded images (Phase 2)
- [x] Mobile layouts (Phase 2)
- [x] Interaction polish: covers fade in once painted, gallery tiles rise in as they
  scroll into view, stale results dim while filters refetch, filtered "no matches"
  empty state with reset, top bar floats as a frosted card that outdents past the
  content gutter, lets artwork scroll behind it to the viewport edge, and
  carries the breadcrumb trail, laid out in
  context/tools/account zones that give way by usage priority, commission
  detail page laid out as resting cards, eased hover states, consistent keyboard
  focus rings, softer field focus

### Deploy
- [x] `deploy/docker-compose.dev.yml` (Postgres for local dev)
- [x] `deploy/docker-compose.yml` (full stack: db + api + web)
- [x] `deploy/.env.example` production configuration template with configurable app port and
  optional external database mode that skips bundled Postgres
- [x] Backend + frontend Dockerfiles, nginx for web
- [x] Reproducible frontend image: pin `packageManager` (pnpm) + `.npmrc` so the build doesn't
  float pnpm versions or fail on the minimum-release-age supply-chain gate
- [x] End-to-end verify of the full-stack compose build (db migrates + api serves + web/nginx
  proxies `/api`; verified `X-Total-Count` through the proxy)
- [x] Prod uploaded files bind-mount to repo-root `data/storage`; Postgres remains in a Docker
  named volume
- [x] `python3 main.py upgrade` for prod: stop app containers, discard non-runtime local changes,
  sync to upstream `main`, rebuild, and start
- [x] `python3 main.py uninstall --yes` removes local production containers, bundled database
  volume, and built images while retaining env files, uploads, and external databases
- [x] `python3 main.py` with no arguments prints the management CLI usage guide

## Phase 2 — Breadth (deferred)
- [x] Backend settings/admin surface:
  - [x] Site title setting
  - [x] Visibility preset settings + stage defaults
  - [x] Save the stage template and original download permission in the same transaction as visibility rules
  - [x] Webhook endpoint config CRUD (delivery worker remains below)
  - [x] Storage config summary endpoint (env-driven, read-only)
- [x] Settings (admin): frontend UI for site title, API keys, visibility defaults, and storage config
- [ ] Settings (admin): frontend UI for webhooks (excluded from this round)
- [x] Backend visibility/privacy: global preset -> per-commission -> per-stage -> per-file
  precedence, public metadata redaction, public lifecycle stage/file omission, raw-file privacy,
  and `/images?visibility=` filtering
- [x] Visibility/privacy: frontend controls for global defaults and per-commission/stage/file
  overrides
- [x] Reorder stages in Visibility settings and individual commissions using touch buttons,
  keyboard arrows or desktop drag. Detached files stay pinned.
- [x] Lifecycle: shared component, draggable stage reorder handle, drag-and-drop files between
  stages, detached-first exception handling
- [x] Design polish to match the wireframe handoff: detail page hero + side rail (breadcrumb,
  privacy-marked meta rows, chip blocks); edit page two-column layout (borderless title, sticky
  meta rail with chip previews + inline price/confirmed fields); filter popover arrow
- [x] Factory lifecycle stage defaults use chronological order
- [x] Character pages: shareable profile, main ref, curated commission "bookshelves" + picker
  - Sets and the main reference reference whole commissions; each tile renders that
    commission's cover image. `CharacterOut.has_page` is now truthful and drives the
    page marker on character chips, the taxonomy management panel, and the directory.
  - Public viewers see only commissions whose effective visibility is public; admins see
    everything in the picker (defaulting to commissions tagged with the character).
  - Still to do: drag-to-reorder of sets and tiles from the UI (backend endpoints exist),
    typeahead/picker `has_page` marker.
- [x] Artist management: multi-platform handles, paste-to-match, no-match resolve dialog
- [x] Mobile views for every section: responsive gallery columns, wrapping topbar
  with space for simultaneous upload and save errors,
  bottom-sheet filter popover, horizontal settings tabs, stacked rails/grids, clamped
  modals, iOS-safe field sizing, coarse-pointer touch targets
- [x] UI polish pass: uniform button heights (`<a>`/`<button>` parity), lucide icons in
  place of emoji glyphs, entrance/hover/focus motion with `prefers-reduced-motion` support
- [x] Focal-point reticle editor on cover image
  - Focal edits now stage in the edit form and commit with Save (failed saves keep the
    staged values); editor actions are Center focal / Revert; `focal_zoom` (1.0–3.0)
    crops toward the focal point everywhere covers render
- [x] Export: DB export + file-export `.zip` (`{artists}-{id}/{node}/`, node-dated dirs)
- [x] Image derivatives: in-app surfaces load server-generated variants instead of original
  bytes (issue #19)
  - `/api/v1/files/{id}/image?size=thumb|small|medium|large[&format=webp|jpeg|png]` behind
    the same visibility gate as `/raw`; derivatives cache through the storage abstraction
    under `derivatives/{storage_object_id}/` (pure cache, no schema change)
  - Eager generation at upload (background task) + async build on cache miss: the endpoint
    answers 202 and the frontend `DerivedImg` shows a placeholder and retries with backoff
  - `FileOut`/`CoverOut` expose an `image_urls` preset map; `url` still points at `/raw`
  - Surfaces: gallery/lifecycle/bookshelf/picker/visibility tiles `thumb`, focal editor
    canvas + previews `small` (picking is percentage-based, so no precision loss), hero +
    character main ref `medium` (+`srcset`), viewer defaults `medium` and downloads
    server-rendered variants (client canvas resize removed); only downloads still
    touch `/raw`
  - Deleting a file/commission removes its derivatives; commission delete also stops
    leaking original bytes + `storage_objects` rows; export zip stays originals-only
- [x] New public WebP previews on CDN-backed S3 get a configurable 30-day
  cache lifetime. Signed URL lifetimes remain unchanged.
- [x] Public gallery covers can load all responsive WebP sizes directly from the
  CDN. Missing objects fall back to the API for regeneration and streaming.
  Private covers retain the visibility-checked API path.
- [x] CDN-backed file delivery (issue #20, Option 2 — object storage + CDN)
  - `S3Storage` driver (S3-compatible: Cloudflare R2 / AWS S3 / MinIO) behind the existing
    storage abstraction; selected via `CMGR_STORAGE_BACKEND=s3` + `CMGR_STORAGE_S3_*` /
    `CMGR_STORAGE_CDN_BASE_URL` settings (boto3, lazily imported)
  - `/files/{id}/raw` and `/files/{id}/image` now 302 to the CDN (public files) or a
    signed URL (private files) when the backend provides URLs; `?redirect=0` opts back
    into streaming (used by the viewer's blob downloads — fetch() can't carry credentials
    across a cross-origin redirect)
  - Streaming path got the Option-1 header work: `ETag` (checksum) + `If-None-Match` →
    304, `Last-Modified`, `Cache-Control: public, max-age=86400` for public files,
    `private, no-store` for admin-only files
  - Upload keys + derivative cache keys carry an unguessable random/checksum segment:
    safe behind a public bucket domain, busts caches on re-upload, and fixes the
    duplicate-filename unique-constraint collision
  - `python3 main.py storage <status|migrate> [--dry-run]` wraps
    `python -m app.storage.migrate`: copies objects (and cached derivatives) into the
    configured backend, verifies checksums, re-keys legacy predictable keys, commits
    per object (resumable); source bytes are never deleted
  - Settings → Storage panel now shows bucket / endpoint / CDN base URL
  - CI: dedicated `S3 integration (live driver tests)` job runs the driver-contract tests
    against a real bucket when the `TEST_S3_*` repo secrets/variables are set (gated on the
    `TEST_S3_BUCKET` variable, skipped otherwise); the Backend job stays hermetic on the
    fake S3 client
- [ ] Webhooks delivery (`commission.created/updated/delivered`)
- [x] UX streamline pass (creation friction, viewer, detail layout)
  - Stage edits respect the draft fallback and preserve matching rules and notes on rename.
    Template length validation counts Unicode code points like the API.
  - Public and Private appear side by side for global and per-stage defaults, with native
    keyboard navigation and a compact phone layout.
  - Visibility shows the effective default controls without conflicting preset cards. A sticky
    save bar reports pending edits, validation errors and save results, with discard and retry.
  - Settings → Site saves only the title. Visibility groups stage names, order and access
    with download permissions. Stored stage notes are preserved without editable note fields.
  - Site-level stage template: `app_settings.default_stage_names` (comma-separated, display
    order, first = topmost), editable under Settings → Visibility; `POST /commissions` applies it
    when `node_names` is omitted (explicit `[]` still opts out)
  - "+ New" creates an Untitled commission from the template and lands directly on the edit
    page; the separate create form and `/commissions/new` route are gone (EditPage is
    edit-only)
  - Dropped `current_stage` everywhere (API list/detail, copy-json, chips, crumb, rail block):
    the topmost stage conveys progress — **breaking API change**
  - Image viewer reworked Preview-style: floats over the page on a translucent backdrop,
    controls on top, thumbnail pill at the bottom, click the dark area to dismiss,
    wheel/trackpad + touch pinch zoom with pan and double-click zoom; resolution choice
    persists in localStorage and re-applies across image switches (clamped per file)
  - Detail page: in-page cover removed (stage tiles open the viewer); lifecycle joined the
    left column and the metadata rail is sticky on desktop
  - Title nullable: omitted/blank/null titles store NULL (migration folds existing
    "Untitled" rows into NULL); PATCH distinguishes omitted (unchanged) from explicit
    null/blank (cleared) via `model_fields_set`. Gallery covers hide a null title;
    detail/visibility pages and character-page tiles fall back to the commission number
  - Gallery cover overlays: file type moved to a monospace badge pinned bottom-right
    (lifecycle tiles share it; their text label shows image dimensions instead of the
    format); rating chip replaced by tile border color (mature = yellow, adult = red,
    general = neutral) with capitalized rating text in the filter popover and detail
    page. Phone-size viewports hide categories and captions but keep hearts and privacy badges.
  - Original-download gate: `app_settings.allow_public_original_download` (Settings → Visibility
    toggle, default on); when off, `/files/{id}/raw` and lossless `format=png` derivatives
    require write access — visitors get lossy (jpeg/webp) derivatives only, the viewer hides
    "Original" and saves jpeg for png sources. GIFs are exempt in all circumstances: re-encodes
    can't preserve animation, so visible gifs are always served raw
- [x] Public gallery gating + SFW mode
  - Visitors only see commissions with ≥1 effectively-public file (no files, or only
    private/detached ones → hidden from list and 404 on detail/images); admins see all,
    with a dark translucent overlay and an eye-off Private badge on effectively-private tiles
  - Coverless tiles render a square no-image placeholder
  - **Breaking:** `commission_metadata.completed_at` dropped (with its visibility field
    plumbing) — the topmost stage is the most recent update, so the "date" sort,
    date_from/date_to filters, and character-page recency derive from the topmost stage's
    start date. Copy-JSON loses its `date` key
  - [x] Missing topmost stage dates and commissions without stages sort last in
    both directions and in the character picker. Date filters exclude them.
    Record creation time no longer supplies a missing stage date.
  - The toolbar and popup share independent General, Mature and Adult filters.
    The gallery starts on General and resets to General. Turning all ratings
    off shows a prompt to select a rating.
  - Search & filter popover gains Tags, Characters, and Artists chip groups
- [x] Live-togglable direct-to-S3 uploads (issue #26)
  - `app_settings.allow_direct_upload` (Settings → Storage toggle, default off);
    when on and the configured backend is `s3`, browsers and write keys `PUT` file bytes straight
    to the bucket via a short-lived presigned URL (15-min TTL by default,
    `CMGR_STORAGE_UPLOAD_URL_TTL`) instead of routing them through the app
  - `POST /nodes/{id}/uploads` mints the session + presigned PUT;
    `POST /uploads/{sid}/finalize` verifies the object via `HeadObject`, probes
    image metadata, and creates the `storage_objects` + `commission_files` rows
    transactionally (idempotent on retry);
    `DELETE /uploads/{sid}` cancels and cleans up the orphan bytes;
    `POST /uploads/cleanup` sweeps expired-unfinalized sessions (also runs
    opportunistically on session create)
  - Storage abstraction grew `presign_upload` + `head_object` —
    `LocalStorage.presign_upload` returns `None` so the proxied path keeps
    working; `S3Storage` signs Content-Type so the browser must declare it,
    and Etag-driven verification fills in for a checksum during finalize
  - `GET /settings/storage/capabilities` drives the frontend path choice;
    the upload session toggle remains read per-request from the DB so a
    multi-worker deployment observes flips without restarts. The
    `CMGR_STORAGE_DIRECT_UPLOAD_ALLOWED` env kill switch blocks the toggle
    from being enabled in deployments where bucket CORS isn't configured
  - Frontend `StagesEditor` branches on capabilities: direct path is
    presign → XHR PUT (progress) → finalize; failures during PUT cancel the
    session instead of silently falling back to proxied uploads (bytes may
    already be in S3 under the same key). New `processing` upload status
    holds the tile at "Processing…" until finalize confirms registration
  - Provider CORS configuration (Cloudflare R2 / AWS S3 / MinIO) is
    documented in `docs/direct-upload-cors.md`
  - Pending-upload tiles are first-class on the lifecycle grid:
    cross-stage drag (deferred `moveFile` after the file lands),
    click-to-retry on failure (resets the preview and re-runs the same
    transport), and Save gated until every tile drains. Still locked out
    of viewer, set-cover, and file-delete because `LifecycleUploadTile` is a
    distinct component from `LifecycleFileTile`
  - Write keys can discover capabilities and create direct upload sessions.
    Listing, status, cancellation and finalization are scoped to the creating
    key. Admins retain access to all sessions and exclusive manual cleanup.
    The CLI integration test verifies the upload and resulting cover URL
    with a single fake storage backend and no cloud credentials.
    `GET /nodes/{id}/uploads` lists pending sessions and `GET /uploads/{sid}` returns
    a single session with server-derived `is_expired` / `is_finalized` so
    callers never parse timestamps. `delete_node` best-effort drops bytes
    for the node's pending sessions before the FK cascade so the keys
    never become permanent orphans
- [x] Edit-page UX overhaul (companion to #26)
  - Uploads no longer flip the shared `busy` flag — the rest of the editor
    stays interactive (rename, reorder, more uploads) while bytes are in
    flight; per-tile preview state communicates progress
  - Admins clicking a commission card land directly on `/edit` (the edit
    view is a strict superset of the read-only detail view); the catch-all
    `/visibility` redirect preserves existing bookmarks
  - **Breaking:** standalone `/commissions/{id}/visibility` page removed;
    every visibility override is now an inline Public/Private/Inherit
    toggle next to its component (commission, fields, stages, files). One
    Save commits metadata + focal + visibility together
- [x] Commission ongoing/completed status + "none" search filter
  - `commission_metadata.status` enum (`ongoing` / `completed`): commission-
    level lifecycle state, returned on list/detail, editable via create/update.
    New commissions default to `ongoing`; the migration backfilled pre-existing
    rows to `completed` (assumed delivered). No per-field visibility plumbing —
    status is shown to everyone. Edit-rail picker + detail chip + a Status group
    in the gallery search popover; `GET /commissions?status=` filters by membership
  - Generic `__none__` sentinel on the categories/tags/characters/artists list
    filters matches commissions with nothing set for that field; ORs with any
    concrete values supplied alongside it. Surfaced as a `(none)` chip in each
    of those popover groups (`crud.matches_multi_filter`)
- [x] UX pass: persistent gallery filters + edit-page auto-save
  - Commission sources use reusable names and aliases with multiple selections,
    private defaults, per-work visibility, and filtering including unset values.
    Existing values migrate automatically. The API accepts `source_names` and
    returns `sources`. The CLI accepts repeated `--source` options.
  - Source uses the same chip picker as tags and appears directly below Artists
    when editing or viewing a commission. Manage names and aliases in Settings → Sources.
  - The editor flags missing platform handles under Source and links to the
    artist in Settings. Handles use the canonical source name (e.g. 米画师).
    Source aliases are for picker searches only.
  - The mobile toolbar fade stays inside the rounded corner during horizontal scrolling.
  - The gallery filter menu scrolls within the viewport and puts rating and status
    first, followed by sources, categories, characters, tags and artists.
    Admins can reorder groups in Settings → Site. The gallery uses that order for
    everyone while filter selections stay local to each browser.
  - Gallery search/filter selections (query, category/tag/character/artist
    chips, rating + status picks, sort/order) persist to `localStorage`
    (`cmgr:gallery-filters`) so reopening the gallery restores the last view.
    Existing explicit rating picks carry over to the shared selector.
  - **Breaking (UX):** the edit page has no manual Save. Metadata, the staged
    cover focal, and visibility edits are buffered and flushed 5 s after the
    last change, applied to the backend one unit at a time. A passive status
    indicator (Saved / Unsaved / Saving / failed) replaces the Save button;
    "Done" flushes then returns to the read-only view. A unit that fails to
    apply is shown as an out-of-sync warning and left on the page (continuing
    to edit retries it); "Discard & refresh" reloads authoritative server state
    and drops the buffered/out-of-sync edits. `beforeunload` and an unmount
    flush guard against losing edits to a tab close or in-app navigation inside
    the idle window. The stages editor keeps persisting its structural edits
    immediately, independent of this buffer

## Phase 3 — Optional / advanced (deferred)
- [x] MCP server at `/api/v1/mcp` for search, detail, taxonomy, private creation,
  metadata and cover edits, small base64 uploads and focal points
- [x] Optional MCP `upload_file` for OpenAI attachment references with an exact
  host allowlist and bounded downloads
- [x] Optional single-owner MCP OAuth resource server with external issuer, discovery,
  and revocable gallery key mapping
- [ ] Advanced search syntax (`tag:x character:"y" -tag:z …`) — proposal in issue #29
- [ ] Tag i18n: locale-bound translations alongside aliases, surfaced in autocomplete — issue #30
- [ ] CLIP image2txt accessibility
- [ ] PSD layer extraction for export
- [ ] Physical / digital watermarking
- [ ] "Safe mode"
- [ ] Pinyin-aware title sort
- [ ] Species filtering via XML parse at app layer

## Notes / gotchas
- `commission_metadata.rating` is the single rating source for a commission; `commission_labels`
  currently stores categories and tags.
- Each commission has exactly one system-managed **detached node** (`is_detached=true`),
  auto-created and forced private; deleting a node reparents its files to detached.
- `cover_file_id` must point to a `commission_files` row with `is_image=true`; deleting that file clears the explicit cover so fallback cover selection can run.
- Public image listing shows displayable images in **timeline (stage) order**, ignoring detached,
  and filters by effective file visibility.
- API copy-JSON requires edit access and must include internal id + endpoint URLs, never API
  credentials.
- Exports require edit access: `/api/v1/exports/database.json` exports metadata/storage records
  without physical file bytes; `/api/v1/exports/files.zip` packages stored files under
  `{artists}-{id}/{node}/` and accepts `commission_id` for a single-work zip.
- Prod uploaded files live under repo-root `data/storage` via the API container's `/data/storage`
  bind mount; this path is gitignored runtime data. Postgres remains in Docker volume
  `cmgr_cmgr_pgdata`.
- Prod upgrade is intentionally destructive to repo-local drift: `python3 main.py upgrade` hard
  resets to upstream `main` and runs `git clean -fd`; ignored runtime data is preserved.
- **Compose projects are isolated by explicit name:** both compose files live in `deploy/`, so
  without explicit names they'd share the directory-derived project name and the same `postgres`
  service — bringing up the full stack would recreate the dev container `cmgr-postgres-dev`. Fixed
  via top-level `name:` — full stack is project `cmgr`, dev is `deploy` (kept so its existing
  container + `deploy_cmgr_pgdata_dev` volume are preserved). The two now run side by side.
