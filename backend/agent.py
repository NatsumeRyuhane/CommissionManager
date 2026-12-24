"""Local JSON CLI for the Commission Manager REST API. Run with uv run agent.py."""

import argparse
import getpass
import hashlib
import json
import mimetypes
import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

import httpx

CONFIG = Path.home() / ".config" / "commission-manager" / "agent.json"
TAXONOMY = ("categories", "tags", "artists", "characters")


def connect(url, key):
    target = httpx.URL(url)
    if (
        not target.host
        or target.userinfo
        or target.query
        or target.fragment
        or target.path != "/"
        or not (
            target.scheme == "https"
            or (target.scheme == "http" and target.host in {"localhost", "127.0.0.1", "::1"})
        )
    ):
        raise ValueError("Use the HTTPS site origin or a local development server.")
    if not key.startswith("cmgr_") or not key.isprintable() or not key.isascii():
        raise ValueError("Expected a Commission Manager API key.")
    return httpx.Client(
        base_url=target.join("/api/v1/"),
        headers={"X-API-Key": key},
        follow_redirects=False,
        timeout=httpx.Timeout(180, connect=15),
    )


def configure(url):
    key = getpass.getpass("Commission Manager API key: ").strip()
    with connect(url, key) as client:
        identity = check_key(client)
    CONFIG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=CONFIG.parent) as directory:
        path = Path(directory) / CONFIG.name
        path.touch(mode=0o600)
        path.write_text(json.dumps({"url": url, "key": key}))
        path.replace(CONFIG)
    return identity


def configured_client():
    url, key = os.getenv("CMGR_AGENT_URL"), os.getenv("CMGR_AGENT_KEY")
    if url is not None or key is not None:
        if not url or not key:
            raise ValueError("Set CMGR_AGENT_URL and CMGR_AGENT_KEY together.")
        return connect(url, key)
    if not CONFIG.exists():
        raise ValueError("Run configure with the site origin first.")
    if os.name == "posix" and CONFIG.stat().st_mode & 0o077:
        raise ValueError(f"Restrict {CONFIG} to the owner (chmod 600).")
    config = json.loads(CONFIG.read_text())
    return connect(config["url"], config["key"])


def request(client, method, path, **kwargs):
    response = client.request(method, path, **kwargs)
    response.raise_for_status()
    return response.json()


def check_key(client):
    me = request(client, "GET", "auth/me")
    if not me.get("authenticated") or me.get("kind") != "api_key":
        raise ValueError("API key was rejected. Check the site, key and revocation status.")
    return {**me, "site": str(client.base_url)}


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("configure").add_argument("url")
    commands.add_parser("status")
    commands.add_parser("taxonomy")
    duplicates = commands.add_parser("duplicates", help="Check local files against gallery checksums")
    duplicates.add_argument("paths", type=Path, nargs="+")
    search = commands.add_parser("search")
    search.add_argument("--q")
    search.add_argument("--sources", action="append")
    search.add_argument("--limit", type=int, default=60)
    search.add_argument("--offset", type=int, default=0)
    for field in TAXONOMY:
        search.add_argument("--" + field, action="append")
    commands.add_parser("show").add_argument("commission", type=int)
    for name in ("create", "update", "upload"):
        command = commands.add_parser(name)
        command.add_argument("--apply", action="store_true", help="Send changes to the site")
        if name != "create":
            command.add_argument("commission", type=int)
        if name == "upload":
            command.add_argument("node", type=int)
            command.add_argument("files", type=Path, nargs="+")
            continue
        command.add_argument("--title")
        command.add_argument("--description")
        command.add_argument("--rating", choices=["general", "mature", "adult"])
        command.add_argument("--status", choices=["ongoing", "completed"])
        for field in ("category", "tag", "artist", "character", "source"):
            command.add_argument("--" + field, action="append", dest=field + "_names")
        if name == "create":
            command.add_argument("--stage", action="append", dest="node_names")
        else:
            command.add_argument("--cover", type=int, dest="cover_file_id")
    return parser.parse_args(argv)


def duplicates(client, paths):
    """Compare bytes locally. No filenames or file contents are sent to the gallery."""
    index = request(client, "GET", "exports/database.json")
    objects = {obj["id"]: obj for obj in index["storage_objects"]}
    matches = {}
    for item in index["commissions"]:
        for node in item["nodes"]:
            for file in node["files"]:
                obj = objects[file["storage_object_id"]]
                checksum = (obj["checksum"] or "").strip('"').lower()
                key = (obj["size_bytes"], checksum)
                matches.setdefault(key, []).append(
                    {"commission": item["id"], "stage": node["name"], "file": file["id"]}
                )

    files = {}
    for root in paths:
        if root.is_symlink():
            raise ValueError(f"Expected a regular file or directory: {root}")
        if root.is_dir():
            for path in sorted(root.rglob("*")):
                if any(part.startswith(".") for part in path.relative_to(root).parts):
                    continue
                if not path.is_symlink() and path.is_file():
                    files.setdefault(path.resolve(), path)
        elif root.is_file():
            files.setdefault(root.resolve(), root)
        else:
            raise ValueError(f"Expected a regular file or directory: {root}")

    first = {}
    results = []
    for path in files.values():
        sha = hashlib.sha256()
        # Single PUTs can use the object's ETag as their checksum.
        md5 = hashlib.md5(usedforsecurity=False)
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                sha.update(chunk)
                md5.update(chunk)
            size = stream.tell()
        hits = [
            {**hit, "match": algorithm}
            for algorithm, checksum in (("sha256", sha.hexdigest()), ("etag", md5.hexdigest()))
            for hit in matches.get((size, checksum), ())
        ]
        results.append({"path": str(path), "duplicate_of": first.get(sha.digest()), "gallery": hits})
        first.setdefault(sha.digest(), str(path))
    return results


def direct_upload_available(client):
    try:
        caps = request(client, "GET", "settings/storage/capabilities")
    except httpx.HTTPStatusError as exc:
        # Older servers omit this endpoint or reserve it for browser admins.
        if exc.response.status_code in (403, 404):
            return False
        raise
    return caps["direct_upload_available"]


def upload_direct(client, node, path, stream, size):
    # Photoshop sources are attachments. An image/* type would trigger a full
    # read-back and image processing on the gallery server.
    content_type = mimetypes.guess_type(path.name)[0]
    if not content_type or path.suffix.lower() in {".psd", ".psb"}:
        content_type = "application/octet-stream"
    session = request(
        client, "POST", f"nodes/{node}/uploads",
        json={"filename": path.name, "content_type": content_type, "size_bytes": size},
    )
    endpoint = f"uploads/{session['session_id']}"
    try:
        target = httpx.URL(session["upload_url"])
        if session["upload_method"] != "PUT" or target.userinfo or not target.host or not (
            target.scheme == "https"
            or (target.scheme == "http" and target.host in {"localhost", "127.0.0.1", "::1"})
        ):
            raise ValueError("Invalid direct upload target")
        # Keep gallery credentials and cookies off the signed storage request.
        response = httpx.put(
            target, content=stream, headers=session["upload_headers"],
            timeout=httpx.Timeout(300, connect=15), follow_redirects=False,
        )
        response.raise_for_status()
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError) as exc:
        try:
            client.delete(endpoint).raise_for_status()
        except httpx.HTTPError:
            pass  # The server can sweep expired pending sessions.
        # HTTP errors can include the full presigned URL.
        reason = type(exc).__name__
        if isinstance(exc, httpx.HTTPStatusError):
            reason = f"HTTP {exc.response.status_code}"
        raise ValueError(f"Storage PUT failed for {path.name} ({reason}).") from None
    # A lost finalize response may already have committed the file. Keep the
    # session for status checks and idempotent finalization in that case.
    try:
        return request(client, "POST", f"{endpoint}/finalize")
    except (httpx.HTTPError, ValueError) as exc:
        raise ValueError(
            f"Could not confirm {path.name}. Check GET /{endpoint} before retrying."
        ) from exc


@contextmanager
def open_upload(path, direct):
    if not path.is_file():
        raise ValueError(f"Expected a regular file: {path}")
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        if size == 0:
            raise ValueError(f"Expected a nonempty file: {path}")
        if not direct and size >= 100 * 1024**2 - 1024:
            raise ValueError(f"File exceeds the 100 MiB proxy limit. Enable direct uploads: {path}")
        yield stream, size


def upload(client, args):
    detail = request(client, "GET", f"commissions/{args.commission}")
    node = next((n for n in detail["nodes"] if n["id"] == args.node), None)
    if not node or node["is_detached"]:
        raise ValueError("Choose a regular stage on the specified commission.")
    if len(set(p.resolve() for p in args.files)) != len(args.files):
        raise ValueError("Duplicate path in upload batch.")
    direct = direct_upload_available(client)
    # Check the entire batch before writing, then recheck each file on reopen.
    for path in args.files:
        with open_upload(path, direct):
            pass
    if not args.apply:
        return {
            "commission": args.commission,
            "visibility": detail["effective_visibility"],
            "stage": node["name"],
            "stage_visibility": node["effective_visibility"],
            "transport": "direct" if direct else "proxy",
            "files": [path.name for path in args.files],
        }
    for path in args.files:
        with open_upload(path, direct) as (stream, size):
            if direct:
                result = upload_direct(client, args.node, path, stream, size)
            else:
                result = request(
                    client, "POST", f"nodes/{args.node}/files", files={"upload": (path.name, stream)}
                )
        # Flush each receipt so a failed later file doesn't hide earlier successes.
        emit({"name": path.name, "file": result})


def run(client, args):
    me = check_key(client)
    if args.command == "status":
        return {**me, "site": str(client.base_url)}
    if args.command == "taxonomy":
        kinds = ["labels", "artists", "characters"]
        if me["can_write"]:
            kinds.append("sources")
        return {k: request(client, "GET", k) for k in kinds}
    if args.command == "show":
        return request(client, "GET", f"commissions/{args.commission}")
    fields = {
        k: v
        for k, v in vars(args).items()
        if k not in {"command", "apply", "commission"} and v is not None
    }
    if "source_names" in fields:
        fields["source_names"] = [s.strip() for s in fields["source_names"] if s.strip()]
    if args.command == "search":
        return request(client, "GET", "commissions", params=fields)
    if not me["can_write"]:
        raise ValueError("A write-scoped API key is required.")
    if args.command == "duplicates":
        return duplicates(client, args.paths)
    if args.command == "upload":
        return upload(client, args)
    if args.command == "create":
        fields["visibility_override"] = "private"
        method, path = "POST", "commissions"
    else:
        if not fields:
            raise ValueError("Supply at least one field to update.")
        method, path = "PATCH", f"commissions/{args.commission}"
    if not args.apply:
        return {"method": method, "path": path, "body": fields}
    return request(client, method, path, json=fields)


def emit(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


def main():
    args = parse_args(sys.argv[1:])
    try:
        if args.command == "configure":
            return emit(configure(args.url))
        with configured_client() as client:
            result = run(client, args)
            if result is not None:
                emit(result)
    except httpx.HTTPStatusError as exc:
        sys.exit(
            f"HTTP {exc.response.status_code} on {exc.request.url.path}. Check before retrying."
        )
    except (httpx.RequestError, httpx.InvalidURL) as exc:
        sys.exit(f"{type(exc).__name__}. Check the server state before retrying writes.")
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
