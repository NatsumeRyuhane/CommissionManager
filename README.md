# Ryuhane's Commission Manager

Single-owner commission-art management app — metadata, multi-dimensional filtering,
lifecycle stages, a FurAffinity-style gallery, and a REST API for agent automation.
Visitors can browse and like public works. Admins sign in to edit, and agents use scoped API keys.

Select **Popular** to see the most liked commissions first. Tap a heart in the
gallery or on a commission to like it, then tap again to undo. Each like uses a
separate random token saved in that browser. Clearing site data leaves existing
likes in the total and removes the ability to undo them. Counts are just for fun.

## Layout

```
main.py     Management CLI — start/stop/restart/status/logs/test (reads CMGR_ENV)
backend/    FastAPI + SQLAlchemy 2 + Alembic, Postgres (Python 3.12, managed with uv)
frontend/   React 18 + Vite + TypeScript (managed with pnpm)
deploy/     Docker Compose + Dockerfiles, plus setup.py + helpers used by main.py
docs/       requirements.xml, schema.dbml, architecture.md, TODO.md, commit-convention.md
```

## Prerequisites

- **Docker** (Desktop or Engine) — for Postgres in dev, the test database, and the prod stack.
- **[uv](https://docs.astral.sh/uv/)** — backend Python toolchain (pins Python 3.12 itself).
- **[pnpm](https://pnpm.io/)** + **Node 22** — frontend. The repo pins `pnpm@10.23.0` via
  `packageManager`, so `corepack enable` will use the right version automatically.
- **Python 3** on the host — only to run the `deploy/setup.py` / `main.py` management scripts
  (stdlib only, no virtualenv of their own).

## Configuration

All backend configuration is read from the environment (prefix `CMGR_`) or a local `.env`
file — **there are no in-code defaults**, so a missing value fails fast at startup rather than
silently falling back to insecure dev values. The full set of variables is documented in
[`backend/.env.example`](backend/.env.example).

> Tests do **not** need a `.env` — the pytest harness supplies its own deterministic config.

---

## Remote MCP access

Connect a Streamable HTTP client to `https://your-gallery.example/api/v1/mcp`
with a dedicated gallery API key in the **Authorization** header as `Bearer <key>`.
Use the client's secret store. Keep keys out of prompts and URLs. The existing
`/api/` reverse proxy covers this endpoint. Serve it over HTTPS. Browser clients
that send an Origin must match an entry in `CMGR_CORS_ORIGINS` exactly.

- A read key can use `search`, `taxonomy` and `get_commission` with public visibility.
- A write key also sees private work. Use `create_commission` for private intake,
  `update_commission` for metadata and covers, and `set_focal_point` for image framing.
  Lists replace all names in that field. These tools do not delete or publish works.
- Use `get_commission` to choose a regular stage, then `upload_bytes` with
  `commission_id`, `node_id`, `file_name` and standard `data_base64` (up to 2 MiB
  decoded). Use a client that encodes the original bytes. Uploads inherit visibility.
  A public destination requires explicit `allow_public: true`. Inspect the result
  before retrying a write. Use the CLI below for large files and duplicate checks.

Writes take effect immediately. Require confirmation in the client. A write key also
grants broad REST access, so revoke it in **Settings → API keys** when finished.

### OAuth for ChatGPT web

[Custom MCP connections in ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
depend on plan and workspace permissions and are currently web-only. The native mobile
app still needs a separate route such as Codex Remote.

The gallery can act as an [OAuth resource server](https://developers.openai.com/plugins/build/auth).
You need an external authorization server with discovery, authorization code + PKCE,
and a registered client or supported dynamic registration. Only use a trusted issuer
that limits the gallery scope to your owner account. The gallery never handles your
provider password or issues OAuth tokens.

1. Register the exact resource audience `https://your-gallery.example/api/v1/mcp`
   and the `gallery.manage` scope at the provider. Configure RS256 JWT access tokens
   with `iss`, `sub`, `aud`, `iat`, `exp` and a space-separated `scope` claim.
2. In `deploy/.env`, set the five OAuth variables from [the example](deploy/.env.example).
   `MCP_PUBLIC_ORIGIN` is the HTTPS gallery origin without a path. Use the provider's
   exact issuer, HTTPS JWKS URL, and your stable `sub`. Set `MCP_OAUTH_API_KEY` to a
   dedicated gallery key. A read key limits access to public data. A write key enables
   private access and edits. For direct backend configuration, prefix each name with
   `CMGR_`. Leave all five empty to disable OAuth.
3. Configure attachment hosts below if needed. Rebuild the API and web containers.
   A request without credentials to `/api/v1/mcp` should return 401 and point to
   `/.well-known/oauth-protected-resource/api/v1/mcp`. Ensure your proxy serves this
   JSON endpoint and forwards the Authorization header to the API.
4. Add the MCP URL using OAuth in ChatGPT web, sign in as the owner, scan tools
   and test `search` before enabling writes. Revoke the dedicated key to cut off the
   connection immediately, even for unexpired access tokens. API-key clients continue
   to work independently.

### File attachments

For clients supporting [OpenAI file references](https://developers.openai.com/plugins/reference),
set `MCP_FILE_HOSTS` in `deploy/.env` (or `CMGR_MCP_FILE_HOSTS` in the backend environment)
to a comma-separated list of exact trusted download hostnames. Restart the API and
refresh the client's tools. Leave it empty to disable `upload_file`. Only allow hosts
dedicated to serving trusted attachments. A write client can request any path on them.
Never log request bodies or paste temporary download URLs into chat.

Use `upload_file` with the original attachment, commission ID and stage ID. Supply
`file_name` if the host omits the original name. Downloads use HTTPS on port 443
with no redirects, a 45-second timeout and a 32 MiB limit. Files pass through the
backend and inherit the same visibility rules as `upload_bytes`.

## Agent uploads

Create a dedicated write key in **Settings → API keys** on the running site.
In a local terminal, replace the example origin and paste the key at the hidden prompt.

```sh
uv run --project backend python backend/agent.py configure https://gallery.example
uv run --project backend python backend/agent.py status
uv run --project backend python backend/agent.py search --categories __none__
uv run --project backend python backend/agent.py duplicates ~/Desktop/1
```

The client verifies the key before saving it with the site origin in
`~/.config/commission-manager/agent.json` in plaintext. On POSIX systems,
the client creates the file with mode `0600` and rejects group or other access.
On Windows, restrict the folder and file to your account using the Security
tab in Properties. The client does not check Windows access control lists.
Alternatively, supply both `CMGR_AGENT_URL` and `CMGR_AGENT_KEY` through your environment.
Revoke the key in Settings when finished. Write keys have broad edit access.

`duplicates` reads the database export in memory and checks local files and
folders recursively. It skips hidden entries and symlinks within folders.
`duplicate_of` points to the first identical local file. `gallery` lists
size and checksum matches by commission, stage and file ID. Treat single-PUT
ETag matches as candidates. Resized copies, different encodings and missing
or multipart checksums need visual review. The command never uploads or deletes.

See the [upload workflow](.agents/skills/commission-manager/SKILL.md) for batch
uploads and categorization. Writes default to previews. Run
`upload COMMISSION_ID NODE_ID FILE [FILE ...]` to check the destination
and transport, then append `--apply` to upload.

With S3 or R2 and **Settings → Storage → Direct uploads** enabled, the CLI
streams each file to a short-lived signed PUT URL. Only the gallery receives
the API key. The gallery checks the stored size before registering the file.
Local storage, disabled direct uploads and older servers use the bundled
nginx proxy, which limits requests to 100 MiB. A failed direct transfer
stops the batch without resending the file through the proxy.

Run the included Alembic migration before starting the updated API.
Write keys can see and manage their own upload sessions. Admins can manage
all sessions, including those created before the migration. Revoking a key
blocks further API calls. An already issued signed URL can still be used
until it expires.

## Quick start (managed scripts)

Two stdlib-only Python helpers wrap the whole workflow — no virtualenv needed, just Python 3
on the host. `CMGR_ENV` in `backend/.env` (`dev` | `test` | `prod`) decides what they do.

```sh
python3 deploy/setup.py --env dev   # checks tools, installs deps, scaffolds backend/.env
python3 main.py start               # dev: Postgres + migrate + uvicorn + vite (prints URLs)
python3 main.py status              # what's running
python3 main.py logs                # tail the dev server logs
python3 main.py stop                # stop the dev servers
python3 main.py upgrade             # prod: stop app containers, sync repo, rebuild, start
python3 main.py uninstall --yes     # prod: remove local containers, DB volume, and built images
python3 main.py test                # run the backend suite (any env)
```

`main.py` reads config from `backend/.env` and announces where it loaded it from. By mode:
`start` runs **dev** servers on the host (background, hot reload, tracked in `deploy/.run/`),
runs the **test** suite, or builds & launches the full **prod** Docker stack. The manual steps
below are what these scripts automate.

---

## DEV — run it locally with hot reload

1. **Start the dev Postgres** (compose project `deploy`; host port `55432` to avoid clashing
   with a system Postgres on 5432):
   ```sh
   docker compose -f deploy/docker-compose.dev.yml up -d
   ```
2. **Backend** (from `backend/`):
   ```sh
   cp .env.example .env          # required — config is env-only (the dev values match the dev Postgres)
   uv sync                       # create .venv and install deps
   uv run alembic upgrade head   # apply migrations
   uv run python -m app.seed     # optional: sample commissions + placeholder cover images
   uv run uvicorn app.main:app --reload
   ```
   API at <http://localhost:8000>, interactive OpenAPI docs at <http://localhost:8000/docs>.

   > If `VIRTUAL_ENV` is set in your shell, prefix commands with `env -u VIRTUAL_ENV …` so uv
   > targets the project's `.venv` (Python 3.12).
3. **Frontend** (from `frontend/`):
   ```sh
   corepack enable               # one-time; selects the pinned pnpm
   pnpm install
   pnpm dev                      # :5173, proxies /api -> :8000
   ```
   App at <http://localhost:5173>.

**Dev admin login:** `admin` / `changeme` (from `.env.example`). Public pages need no login;
the admin login unlocks editing.

---

## TEST — lint, types, and the API suite

**Backend** (from `backend/`):
```sh
uv run ruff check app tests       # lint
uv run pytest -q                  # API + behavior coverage
```
The suite is **self-contained**: it spins up a throwaway `postgres:16-alpine` for the session
via [testcontainers](https://testcontainers.com/) (so it needs Docker running, but **not** the
dev compose stack) and tears it down afterwards. To run against an existing Postgres instead
(e.g. a CI service container), set `CMGR_TEST_DATABASE_URL`:
```sh
CMGR_TEST_DATABASE_URL=postgresql+psycopg://user:pass@host:5432/db uv run pytest -q
```

**Frontend** (from `frontend/`):
```sh
pnpm typecheck                    # tsc --noEmit
pnpm build                        # production build (also type-checks)
```

---

## PROD — full self-hosted stack via Docker Compose

The production stack (Compose project `cmgr`) builds and runs the API + an nginx container that
serves the built SPA and proxies `/api` to the API. It uses the bundled Postgres service by
default, or an external database when selected in `deploy/.env`. The bundled database is isolated
from the dev Postgres (project `deploy`), so the two can run side by side.

1. **Set up production mode and strong secrets.** The setup script checks Docker and deployment
   assets, sets `CMGR_ENV=prod` in `backend/.env`, and skips host development dependencies:
   ```sh
   python3 deploy/setup.py --env prod
   cp deploy/.env.example deploy/.env
   openssl rand -hex 32  # generate ADMIN_PASSWORD
   openssl rand -hex 32  # generate SECRET_KEY
   openssl rand -hex 32  # generate external DB_PASSWORD, if needed
   ```
   Add the generated values to the matching keys in `deploy/.env`; `ADMIN_PASSWORD` and
   `SECRET_KEY` are required for every production deployment. Compose auto-loads the file for
   variable substitution.
   By default, the stack starts a bundled Postgres container and the commented `DB_*` settings
   are ignored. To use an external database without starting the bundled container, uncomment
   `COMPOSE_FILE` and all `DB_*` settings in `deploy/.env`. Set `CORS_ORIGINS` to a JSON array
   containing the public app origin. Set `APP_PORT` to the host port where the app should listen;
   it defaults to `8080`. The compose file has insecure fallback values for convenience, so
   **override every required value for any real deployment**.
2. **Build and start** with the managed script:
   ```sh
   python3 main.py start
   ```
   The API container runs `alembic upgrade head` on startup, then serves on the internal
   network; the web container publishes the app on `http://localhost:<APP_PORT>`.

   To run Compose directly instead:
   ```sh
   docker compose --project-directory deploy up -d --build --remove-orphans
   ```
3. **Upgrade an existing deployment** from the checked-out branch's upstream:
   ```sh
   python3 main.py upgrade
   ```
   In `CMGR_ENV=prod`, this stops the `api` and `web` containers, discards tracked local changes
   plus untracked non-ignored files (`git reset --hard` + `git clean -fd`), fetches/prunes, resets
   the repo to upstream `main`, and rebuilds/starts the stack. Ignored runtime data such as
   `data/`, `.env`, Docker volumes, and `deploy/.run/` is preserved.
4. **Data** lives outside rebuilt containers. Bundled Postgres uses the named Docker volume
   `cmgr_cmgr_pgdata`; an external database must be backed up separately. Uploaded files are
   bind-mounted from repo-root `data/storage` into the API container at `/data/storage`. Back up
   the applicable database and uploaded files to preserve commissions and their files.

   If upgrading an older deployment that used the former `cmgr_cmgr_storage` Docker volume for
   uploads, copy that volume's contents into `data/storage` before switching to this compose file;
   otherwise the app will start with an empty upload directory.
5. **Stop or uninstall.** `python3 main.py stop` removes the production containers and network,
   but retains the bundled database volume, uploaded files, env files, and built images so the
   stack can be started again. To permanently remove the local production containers, network,
   bundled database volume, and built images:
   ```sh
   python3 main.py uninstall --yes
   ```
   Uninstall deliberately retains `deploy/.env`, `backend/.env`, `data/storage`, and any external
   database. Delete retained files manually only after confirming they are no longer needed.

### Object storage + CDN (optional)

By default uploaded files live on local disk (`data/storage`) and the API streams every byte.
To serve files from an S3-compatible bucket behind a CDN instead (e.g. Cloudflare R2 with a
custom domain), set `STORAGE_BACKEND=s3` and the `STORAGE_S3_*` / `STORAGE_CDN_BASE_URL` keys
in `deploy/.env` (see the commented block in [`deploy/.env.example`](deploy/.env.example)),
restart the stack, then move the existing bytes.

**R2 walkthrough:** [`docs/object-storage-r2.md`](docs/object-storage-r2.md) covers the full
setup — bucket, scoped API token, the mapping from Cloudflare's one-time token screen to the
app's config keys (the `cfat_…` API Token is *not* used), the optional CDN custom domain, and
which env-name dialect goes where (`CMGR_`-prefixed in `backend/.env` vs unprefixed in
`deploy/.env` and GitHub secrets/variables).

```sh
python3 main.py storage status             # per-backend object counts
python3 main.py storage migrate --dry-run  # preview what would move
python3 main.py storage migrate            # copy into the bucket (source bytes retained)
```

**Keep the S3 credentials out of the repository.** On the server, real values live only in the
gitignored `deploy/.env` / `backend/.env` — never in `.env.example`, compose files, or anything
committed. If you automate deployments or storage migrations with GitHub Actions, configure the
repository in two places (names match the `deploy/.env` keys 1:1):

**Repository secrets** — the two credentials, nothing else (GitHub → repo **Settings → Secrets
and variables → Actions → Secrets**, or with the `gh` CLI):

```sh
gh secret set STORAGE_S3_ACCESS_KEY --body "<access-key-id>"
gh secret set STORAGE_S3_SECRET_KEY --body "<secret-access-key>"
```

**Repository variables** — the non-sensitive knobs (same settings page → **Variables**):

```sh
gh variable set STORAGE_BACKEND        --body "s3"
gh variable set STORAGE_S3_BUCKET      --body "commission-files"
gh variable set STORAGE_S3_ENDPOINT    --body "https://<account-id>.r2.cloudflarestorage.com"
gh variable set STORAGE_S3_REGION      --body "auto"  # R2: auto; AWS: e.g. us-east-1
gh variable set STORAGE_CDN_BASE_URL   --body "https://files.example.com"
gh variable set STORAGE_SIGNED_URL_TTL --body "600"
```

In a workflow, read them as `${{ secrets.STORAGE_S3_ACCESS_KEY }}` / `${{ vars.STORAGE_S3_BUCKET }}`
when writing `deploy/.env` on the runner. The CI workflow in this repo needs none of these to
pass — the test suite covers the S3 driver with a fake client; optionally set the separate
`TEST_S3_*` secrets/variables (pointing at a dedicated test bucket) to also run the driver
tests against live S3, as described in [`docs/object-storage-r2.md`](docs/object-storage-r2.md).
Use a bucket-scoped API token (R2: "Object Read & Write" on the one bucket); rotate it by
updating the repo secret and `deploy/.env`, then restarting the stack.

---

## Agent / automation API

- REST API under `/api/v1` (OpenAPI at `/docs`).
- `GET /api/v1/commissions/{id}/copy-json` returns an agent-friendly payload (internal id, key
  metadata, and endpoint URLs) — **never credentials**.
- Machine access uses scoped API keys (`read` / `write`) via `Authorization: Bearer cmgr_…`.
- Agents can monitor a file upload by generating a unique UUID, sending it as `X-Upload-ID` on
  `POST /api/v1/nodes/{node_id}/files`, and polling `GET /api/v1/uploads/{upload_id}/progress`
  with the same write credentials. The progress response reports server-received multipart request bytes,
  percentage when `Content-Length` is known, and `receiving`, `processing`, `completed`, or
  `failed` status. The upload and polling requests must run concurrently:
  ```sh
  UPLOAD_ID="$(uuidgen)"
  curl -X POST "https://commission.example/api/v1/nodes/42/files" \
    -H "Authorization: Bearer $CMGR_API_KEY" -H "X-Upload-ID: $UPLOAD_ID" \
    -F "upload=@final.png" &
  curl -H "Authorization: Bearer $CMGR_API_KEY" \
    "https://commission.example/api/v1/uploads/$UPLOAD_ID/progress"
  ```
  Records are retained for about one hour and are process-local; clients should still retain the
  final upload response as the source of truth.

See [docs/TODO.md](docs/TODO.md) for the roadmap/status and
[docs/architecture.md](docs/architecture.md) for design notes.
