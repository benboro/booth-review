"""RawCache: cached, manifest-recorded fetches on top of PoliteClient.

Every response ever fetched lands under data/vault/raw/ exactly once (unless
explicitly refreshed) and every fetch attempt is recorded in an append-only,
header-free JSONL manifest (FOUND-01). A frozen (source, season) refuses to
fetch at all (FOUND-02). Writes are atomic (temp file + Path.replace).
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from booth_review.config import HOST_SOURCE, DataPaths
from booth_review.errors import FetchError, FrozenSeasonError, VaultStateError
from booth_review.transport.client import PoliteClient
from booth_review.transport.types import (
    FetchGuard,
    FetchRequest,
    FetchResponse,
    Source,
    Validators,
)

CacheStatus = Literal["cached", "new", "frozen-miss"]
Outcome = Literal["cached", "fetched", "not_modified"]

# Sources whose refresh=True requests are allowed to pass a frozen season's
# guard (D-07/COLL-05). Ratings Reference revises and adds telecast records
# after the fact and needs to re-fetch specific records even in a frozen
# season; no other source has this need, so the exemption stays narrow.
# Which *individual* RR records actually qualify for a given refresh run
# (lastmod advanced, or newly listed in the sitemap) is decided one layer up,
# by RatingsRefCollector.refresh (Plan 03) -- this constant only says which
# source is ever allowed to attempt the request.
_REFRESH_EXEMPT_SOURCES = frozenset({"ratingsref", "nfl_ratingsref", "mlb_ratingsref"})

_MANIFEST_FIELDS = (
    "url",
    "source",
    "season",
    "kind",
    "fetched_at",
    "status",
    "etag",
    "last_modified",
    "sha256",
    "path",
    "bytes",
    "final_url",
)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Write `data` to `path` atomically: temp file in the same dir, then replace.

    On any exception the temp file is removed and `path` is left untouched.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    # delete=False: the file must survive its own close() so Path.replace can
    # rename it afterward; a `with` block would delete it on close instead.
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".tmp-", delete=False)  # noqa: SIM115
    tmp_path = Path(tmp.name)
    try:
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
        tmp.close()
        tmp_path.replace(path)
    except BaseException:
        tmp.close()
        tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, obj: object) -> None:
    """Write `obj` as indented, sorted-key JSON, atomically."""
    payload = json.dumps(obj, indent=2, sort_keys=True) + "\n"
    atomic_write_bytes(path, payload.encode("utf-8"))


@dataclass(frozen=True)
class CacheResult:
    content: bytes
    outcome: Outcome
    path: Path


@dataclass(frozen=True)
class ManifestEntry:
    """One line of the manifest. Never carries request or response headers."""

    url: str
    source: str
    season: int | None
    kind: str
    fetched_at: str
    status: int
    etag: str | None
    last_modified: str | None
    sha256: str | None
    path: str | None
    bytes: int | None
    final_url: str
    origin: str | None = None
    """Optional provenance tag (e.g. "manual" for hand-imported files). Omitted
    from the JSON line when None, so entries written by RawCache itself keep
    their existing fixed key set."""
    saved_at: str | None = None
    """The hand-saved file's own modified time (UTC, `%Y-%m-%dT%H:%M:%SZ`); the
    browser's save time, used by job.gaps506 for staleness (WR-07). Omitted from
    the JSON line when None."""
    redirect_location: str | None = None
    """The Location header of an unfollowed redirect, kept so a moved URL can be
    reviewed without another request. Omitted from the JSON line when None."""

    def to_json(self) -> str:
        payload: dict[str, Any] = {
            "url": self.url,
            "source": self.source,
            "season": self.season,
            "kind": self.kind,
            "fetched_at": self.fetched_at,
            "status": self.status,
            "etag": self.etag,
            "last_modified": self.last_modified,
            "sha256": self.sha256,
            "path": self.path,
            "bytes": self.bytes,
            "final_url": self.final_url,
        }
        if self.origin is not None:
            payload["origin"] = self.origin
        if self.saved_at is not None:
            payload["saved_at"] = self.saved_at
        if self.redirect_location is not None:
            payload["redirect_location"] = self.redirect_location
        return json.dumps(payload, sort_keys=True)


_PARSED_MANIFESTS: dict[Path, tuple[tuple[int, int], list[dict[str, Any]]]] = {}


class Manifest:
    """Append-only JSONL manifest at data/vault/ledger/requests.jsonl."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def append(self, entry: ManifestEntry) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # Single write call: two processes appending concurrently (D-04
        # parallel imports, T-02-05) must never have one process's line and
        # newline interleave with another's.
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(entry.to_json() + "\n")

    def entries(self) -> Iterator[dict[str, Any]]:
        """Every manifest line, parsed. A build reads the manifest several times,
        so the parsed lines are kept until the file's size or modified time
        changes; each caller gets its own copy of every line."""
        if not self._path.is_file():
            return
        stat = self._path.stat()
        key = (stat.st_mtime_ns, stat.st_size)
        cached = _PARSED_MANIFESTS.get(self._path)
        if cached is None or cached[0] != key:
            with self._path.open(encoding="utf-8") as fh:
                parsed = [json.loads(line) for line in fh if line.strip()]
            cached = (key, parsed)
            _PARSED_MANIFESTS[self._path] = cached
        for entry in cached[1]:
            yield dict(entry)

    def latest_validators(self, url: str) -> Validators | None:
        """The most recent successful (written) entry's etag/last_modified for `url`.

        A 304 whose confirmed bytes were rejected (an entry with no path and
        status 304) clears them until a write made after it: the validators
        described a body that is not acceptable, so the next request must be
        unconditional. Callers then see `None` exactly as for a never-fetched
        URL (AA crews re-checks report "rejected_body"; Retrosheet and Ratings
        Reference re-download without a condition), and the 200 that follows
        replaces the bad body.

        With no rejected 304 for the URL, the last written line supplies the
        validators, as for every other collector. After one, the comparison
        uses each entry's `fetched_at`, not line order, because the vault
        merges `ledger/*.jsonl` by union and two clones' lines can interleave:
        only writes dated after the newest rejection count, the latest of them
        wins, and writes that tie on that timestamp but disagree on the
        validators are ambiguous, so none are returned and the next request is
        unconditional. The timestamps have one-second resolution, so a write in
        the same second as a rejection counts as older, which costs at most one
        extra unconditional request.
        """
        written, latest_rejection = self._scan_validators(url)
        if not written:
            return None
        if not latest_rejection:
            return _validators_of(written[-1])
        newer = [e for e in written if _stamp(e) > latest_rejection]
        if not newer:
            return None
        top = max(_stamp(e) for e in newer)
        found = {_validators_of(e) for e in newer if _stamp(e) == top}
        return found.pop() if len(found) == 1 else None

    def validators_rejected(self, url: str) -> bool:
        """Whether a rejected 304 cleared `url`'s validators and no later write restored them.

        Tells "validators cleared because the cached body was rejected" apart from
        "never had validators" for a caller that must report which it is.
        """
        written, latest_rejection = self._scan_validators(url)
        return bool(latest_rejection) and not any(_stamp(e) > latest_rejection for e in written)

    def _scan_validators(self, url: str) -> tuple[list[dict[str, Any]], str]:
        """`url`'s written entries in line order, and the newest rejected-304 timestamp."""
        written: list[dict[str, Any]] = []
        latest_rejection = ""
        for entry in self.entries():
            if entry.get("url") != url:
                continue
            if entry.get("path") is not None:
                written.append(entry)
            elif entry.get("status") == 304:
                latest_rejection = max(latest_rejection, _stamp(entry))
        return written, latest_rejection


def _stamp(entry: dict[str, Any]) -> str:
    """An entry's `fetched_at`, or "" when it is missing or null."""
    return str(entry.get("fetched_at") or "")


def _validators_of(entry: dict[str, Any]) -> Validators:
    return Validators(etag=entry.get("etag"), last_modified=entry.get("last_modified"))


class FreezeGuard:
    """Answers whether a (source, season) is frozen (never re-fetched)."""

    def __init__(self, frozen: dict[str, list[int]]) -> None:
        self._frozen = frozen

    @classmethod
    def load(cls, path: Path) -> FreezeGuard:
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (FileNotFoundError, OSError, json.JSONDecodeError) as exc:
            raise VaultStateError(f"could not load frozen-season state from {path}") from exc
        if not isinstance(data, dict) or not all(
            isinstance(seasons, list) and all(isinstance(s, int) for s in seasons)
            for seasons in data.values()
        ):
            raise VaultStateError(f"invalid frozen-season state in {path}: expected {{str: [int]}}")
        return cls(data)

    def is_frozen(self, source: str, season: int | None, *, refresh: bool = False) -> bool:
        """Whether (source, season) refuses a fetch.

        `refresh=True` lets a source in `_REFRESH_EXEMPT_SOURCES` (ratingsref and
        nfl_ratingsref) through a frozen season (D-07); every other source
        still refuses regardless of `refresh`. Which individual records
        actually qualify for re-fetch is a collector-level decision
        (RatingsRefCollector.refresh, Plan 03), not this method's concern.
        """
        if season is None:
            return False
        if refresh and source in _REFRESH_EXEMPT_SOURCES:
            return False
        return season in self._frozen.get(source, [])


class RawCache:
    """The cache layer: serves hits offline, writes misses atomically, and
    refuses frozen-season misses before any request is sent.
    """

    def __init__(
        self,
        paths: DataPaths,
        client: PoliteClient,
        *,
        guards: Sequence[FetchGuard] = (),
        freeze: FreezeGuard | None = None,
    ) -> None:
        self._paths = paths
        self._client = client
        self._guards = list(guards)
        self._freeze = freeze if freeze is not None else FreezeGuard.load(paths.frozen)
        self._manifest = Manifest(paths.manifest)
        self.counters: dict[str, int] = {"cached": 0, "fetched": 0, "not_modified": 0}
        self._requesting_source: Source | None = None
        client.add_robots_listener(self._on_robots)

    def _resolve_cache_path(self, cache_path: str) -> Path:
        pure = PurePosixPath(cache_path)
        if pure.is_absolute() or ".." in pure.parts:
            raise ValueError(f"invalid cache_path: {cache_path!r}")
        raw_resolved = self._paths.raw.resolve()
        candidate = (self._paths.raw / cache_path).resolve()
        if candidate != raw_resolved and raw_resolved not in candidate.parents:
            raise ValueError(f"cache_path escapes raw/: {cache_path!r}")
        return self._paths.raw / cache_path

    def status(self, req: FetchRequest) -> CacheStatus:
        path = self._resolve_cache_path(req.cache_path)
        if path.exists():
            return "cached"
        if self._freeze.is_frozen(req.source, req.season):
            return "frozen-miss"
        return "new"

    def read_cached(self, req: FetchRequest) -> bytes | None:
        path = self._resolve_cache_path(req.cache_path)
        if path.exists():
            return path.read_bytes()
        return None

    def validators_rejected(self, req: FetchRequest) -> bool:
        """Whether ``req``'s validators were cleared by a rejected 304 (see Manifest)."""
        return self._manifest.validators_rejected(req.url)

    def stored_validators(self, req: FetchRequest) -> Validators | None:
        """The validators a conditional re-fetch of ``req`` would send, or None
        when no stored entry has an ETag or Last-Modified."""
        found = self._manifest.latest_validators(req.url)
        if found is None or (found.etag is None and found.last_modified is None):
            return None
        return found

    def get_or_fetch(
        self,
        req: FetchRequest,
        *,
        refresh: bool = False,
        bearer_token: str | None = None,
        conditional: bool = True,
        validate: Callable[[bytes], None] | None = None,
    ) -> CacheResult:
        """Serve `req` from the cache, or fetch it (always when `refresh`).

        A refresh sends the last stored validators unless `conditional` is
        False. `validate` checks the response bytes (a 200's new bytes, or the
        cached bytes a 304 confirms) before anything is written: when it
        raises, the cached file is left as it was and the manifest gets an
        entry with no path and no validators, so a later conditional request
        never builds on the rejected response.
        """
        path = self._resolve_cache_path(req.cache_path)

        if path.exists() and not refresh:
            self.counters["cached"] += 1
            return CacheResult(content=path.read_bytes(), outcome="cached", path=path)

        if self._freeze.is_frozen(req.source, req.season, refresh=refresh):
            raise FrozenSeasonError(f"cannot fetch frozen season: {req.source} {req.season}")

        for guard in self._guards:
            guard.before_fetch(req)

        validators = self._manifest.latest_validators(req.url) if refresh and conditional else None
        self._requesting_source = req.source
        try:
            resp = self._client.fetch(
                req.url,
                validators=validators,
                bearer_token=bearer_token,
                headers=dict(req.headers) or None,
                max_bytes=req.max_bytes,
            )
        finally:
            self._requesting_source = None

        for guard in self._guards:
            guard.after_fetch(req, resp)

        return self._handle_response(req, path, resp, validate)

    def _handle_response(
        self,
        req: FetchRequest,
        path: Path,
        resp: FetchResponse,
        validate: Callable[[bytes], None] | None = None,
    ) -> CacheResult:
        fetched_at = resp.fetched_at.strftime("%Y-%m-%dT%H:%M:%SZ")

        if resp.status_code == 200:
            self._validate(req, resp, fetched_at, resp.content, validate)
            atomic_write_bytes(path, resp.content)
            self._manifest.append(
                self._entry(req, resp, fetched_at, content=resp.content, path=path)
            )
            self.counters["fetched"] += 1
            return CacheResult(content=resp.content, outcome="fetched", path=path)

        if resp.status_code == 304:
            content = path.read_bytes()
            self._validate(req, resp, fetched_at, content, validate)
            # A 304 updates only the validators it sends; one it omits keeps the
            # stored value, so the next conditional request still carries it
            # (Phase 27 adversarial panel F7).
            prior = self._manifest.latest_validators(req.url)
            kept = Validators(
                etag=resp.etag or (prior.etag if prior else None),
                last_modified=resp.last_modified or (prior.last_modified if prior else None),
            )
            self._manifest.append(
                self._entry(req, resp, fetched_at, content=content, path=path, validators=kept)
            )
            self.counters["not_modified"] += 1
            return CacheResult(content=content, outcome="not_modified", path=path)

        self._manifest.append(
            ManifestEntry(
                url=req.url,
                source=req.source,
                season=req.season,
                kind=req.kind,
                fetched_at=fetched_at,
                status=resp.status_code,
                etag=resp.etag,
                last_modified=resp.last_modified,
                sha256=None,
                path=None,
                bytes=None,
                final_url=resp.final_url,
            )
        )
        raise FetchError(
            f"fetch failed with status {resp.status_code}: {req.url}",
            status_code=resp.status_code,
        )

    def _validate(
        self,
        req: FetchRequest,
        resp: FetchResponse,
        fetched_at: str,
        content: bytes,
        validate: Callable[[bytes], None] | None,
    ) -> None:
        if validate is None:
            return
        try:
            validate(content)
        except Exception:
            self._manifest.append(
                ManifestEntry(
                    url=req.url,
                    source=req.source,
                    season=req.season,
                    kind=req.kind,
                    fetched_at=fetched_at,
                    status=resp.status_code,
                    etag=None,
                    last_modified=None,
                    sha256=None,
                    path=None,
                    bytes=None,
                    final_url=resp.final_url,
                )
            )
            raise

    def _entry(
        self,
        req: FetchRequest,
        resp: FetchResponse,
        fetched_at: str,
        *,
        content: bytes,
        path: Path,
        validators: Validators | None = None,
    ) -> ManifestEntry:
        stored = validators or Validators(etag=resp.etag, last_modified=resp.last_modified)
        return ManifestEntry(
            url=req.url,
            source=req.source,
            season=req.season,
            kind=req.kind,
            fetched_at=fetched_at,
            status=resp.status_code,
            etag=stored.etag,
            last_modified=stored.last_modified,
            sha256=hashlib.sha256(content).hexdigest(),
            path=path.relative_to(self._paths.raw).as_posix(),
            bytes=len(content),
            final_url=resp.final_url,
        )

    def _on_robots(self, host: str, resp: FetchResponse) -> None:
        date_str = resp.fetched_at.strftime("%Y-%m-%d")
        source = HOST_SOURCE[host]
        folder = Path("_robots") / host
        requester = self._requesting_source
        if requester is not None and requester.startswith("mlb_") and source.startswith("nfl_"):
            # A host that NFL collection owns (Wikipedia) is also read for MLB. Keep
            # the MLB copy and its manifest row under MLB, so an MLB run neither
            # moves the NFL data stamp nor shows up as an NFL source.
            source = requester
            folder = Path("mlb") / requester.removeprefix("mlb_") / "_robots" / host
        path = self._paths.raw / folder / f"{date_str}.txt"
        atomic_write_bytes(path, resp.content)
        entry = ManifestEntry(
            url=f"https://{host}/robots.txt",
            source=source,
            season=None,
            kind="robots",
            fetched_at=resp.fetched_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            status=resp.status_code,
            etag=resp.etag,
            last_modified=resp.last_modified,
            sha256=hashlib.sha256(resp.content).hexdigest(),
            path=path.relative_to(self._paths.raw).as_posix(),
            bytes=len(resp.content),
            final_url=resp.final_url,
        )
        self._manifest.append(entry)
