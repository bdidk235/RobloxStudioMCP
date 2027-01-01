"""Download and cache Roblox place files by place id.

``make_place`` copies a cached place file to a unique temp path, so Studio
always opens a private copy. The default place is ``DEFAULT_PLACE_ID``
(95206881, the baseplate template); callers can pass any place id.

Downloading uses Roblox's asset delivery API. A signed-in Studio cookie is
required: ``ROBLOSECURITY`` or ``ROBLOX_COOKIE_FILE`` (plain text cookie or a
``RobloxCookies.dat`` DPAPI store) when set; otherwise the Windows Studio
cookie store is read through DPAPI. The cookie is only ever sent to a Roblox
host, never returned, logged, or put in an error message.

Measured 2026-12-17: v2 ``/assetId/<id>`` returns a JSON list with a
pre-signed CDN location; that response is gzip-compressed and decodes to a
``<roblox!`` binary place file. The cache is per-user and keyed by place id.
"""

from __future__ import annotations

import base64
import gzip
import io
import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from . import platform
from .errors import CAPABILITY_DENIED, INVALID_ARGUMENT, NOT_FOUND, UNKNOWN

#: Stable error code used when a download exceeds the safety limit.
SIZE_LIMIT = "SIZE_LIMIT"

#: The baseplate template place used when ``make_place`` gets no place id.
DEFAULT_PLACE_ID = 95206881

#: Explicit cookie sources, in precedence order, then the Windows Studio store.
ROBLOSECURITY_ENV = "ROBLOSECURITY"
COOKIE_FILE_ENV = "ROBLOX_COOKIE_FILE"

PLACE_DOWNLOAD_API = "https://assetdelivery.roblox.com/v2/assetId/{place_id}"
PLACE_DIRECT_URL = "https://assetdelivery.roblox.com/v1/asset/?id={place_id}"
_COOKIE_MARKER = "_|WARNING:-DO-NOT-SHARE-THIS"
_COOKIE_CHARS = re.compile(r"^[A-Za-z0-9+/=_.|:\-]+$")
_COOKIE_STOP = set('";\' \t\r\n<>,]}')
_CACHE_NAME = re.compile(r"^place-(\d+)\.rbxl$")

#: DPAPI decrypts on stdin/stdout so the ciphertext and cookie never appear on
#: a command line or in a log.
_DPAPI_SCRIPT = (
    "$b64=[Console]::In.ReadToEnd();"
    "$bytes=[Convert]::FromBase64String($b64.Trim());"
    "Add-Type -AssemblyName System.Security;"
    "$plain=[System.Security.Cryptography.ProtectedData]::Unprotect("
    "$bytes,$null,"
    "[System.Security.Cryptography.DataProtectionScope]::CurrentUser);"
    "[Console]::Out.Write([Convert]::ToBase64String($plain))"
)


class PlaceDownloadError(RuntimeError):
    """A place could not be downloaded or cached, with a stable error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _positive_place_id(place_id: Any) -> int:
    if isinstance(place_id, bool) or not isinstance(place_id, int) or place_id <= 0:
        raise PlaceDownloadError(
            INVALID_ARGUMENT,
            "place_id must be a positive integer, got %r." % (place_id,),
        )
    return place_id


def _is_roblox_host(url: str) -> bool:
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        return False
    return host in ("roblox.com", "rbxcdn.com", "rbx.com") or host.endswith(
        (".roblox.com", ".rbxcdn.com", ".rbx.com")
    )


def extract_cookie_value(text: str) -> Optional[str]:
    """Extract a ``.ROBLOSECURITY`` value from decrypted cookie-store text."""
    index = text.find(_COOKIE_MARKER)
    if index < 0:
        return None
    end = index
    while (
        end < len(text)
        and 32 <= ord(text[end]) < 127
        and text[end] not in _COOKIE_STOP
    ):
        end += 1
    candidate = text[index:end]
    if not (200 <= len(candidate) <= 4000):
        return None
    if not _COOKIE_CHARS.match(candidate):
        return None
    return candidate


def _dpapi_unprotect(blob: bytes) -> bytes:
    if not (platform.is_windows() or platform.is_wsl()):
        raise PlaceDownloadError(
            CAPABILITY_DENIED,
            "DPAPI decrypt needs Windows. Set ROBLOX_COOKIE_FILE to a "
            "plaintext cookie file, or set ROBLOSECURITY.",
        )
    try:
        proc = subprocess.run(
            [
                platform._powershell_exe(),
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                _DPAPI_SCRIPT,
            ],
            input=base64.b64encode(blob).decode("ascii"),
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PlaceDownloadError(
            CAPABILITY_DENIED,
            "could not decrypt the Roblox cookie store: %s" % exc,
        ) from None
    if proc.returncode != 0 or not proc.stdout.strip():
        raise PlaceDownloadError(
            CAPABILITY_DENIED,
            "could not decrypt the Roblox cookie store (wrong Windows user "
            "or a corrupted store).",
        )
    try:
        return base64.b64decode(proc.stdout.strip())
    except (ValueError, TypeError):
        raise PlaceDownloadError(
            CAPABILITY_DENIED,
            "could not decode the decrypted Roblox cookie store.",
        ) from None


def _read_cookie_file(path: str) -> str:
    if not os.path.isfile(path):
        raise PlaceDownloadError(
            CAPABILITY_DENIED,
            "cookie file does not exist: %s" % path,
        )
    if path.lower().endswith(".dat"):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                parsed = json.load(handle)
        except (OSError, ValueError):
            raise PlaceDownloadError(
                CAPABILITY_DENIED,
                "could not read the Roblox cookie store %s." % path,
            ) from None
        data = parsed.get("CookiesData") if isinstance(parsed, dict) else None
        if not isinstance(data, str) or not data:
            raise PlaceDownloadError(
                CAPABILITY_DENIED,
                "Roblox cookie store %s has no CookiesData entry." % path,
            )
        try:
            blob = base64.b64decode(data)
        except (ValueError, TypeError):
            raise PlaceDownloadError(
                CAPABILITY_DENIED,
                "Roblox cookie store %s has malformed CookiesData." % path,
            ) from None
        plain = _dpapi_unprotect(blob)
        for encoding in ("latin-1", "utf-8"):
            cookie = extract_cookie_value(plain.decode(encoding, errors="ignore"))
            if cookie:
                return cookie
        raise PlaceDownloadError(
            CAPABILITY_DENIED,
            "Roblox cookie store %s has no usable .ROBLOSECURITY cookie." % path,
        )
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = handle.read().strip()
    except OSError:
        raise PlaceDownloadError(
            CAPABILITY_DENIED,
            "could not read cookie file %s." % path,
        ) from None
    cookie = extract_cookie_value(raw)
    if cookie:
        return cookie
    if len(raw) >= 100 and _COOKIE_CHARS.match(raw):
        return raw
    raise PlaceDownloadError(
        CAPABILITY_DENIED,
        "cookie file %s has no usable .ROBLOSECURITY cookie." % path,
    )


def get_cookie() -> Optional[Tuple[str, str]]:
    """Return ``(cookie, source_label)`` or ``None``; never log the value."""
    direct = os.environ.get(ROBLOSECURITY_ENV, "").strip()
    if len(direct) >= 100:
        return direct, ROBLOSECURITY_ENV
    file_var = os.environ.get(COOKIE_FILE_ENV, "").strip()
    if file_var:
        return _read_cookie_file(file_var), COOKIE_FILE_ENV
    store = platform.studio_cookie_store()
    if store and os.path.isfile(store):
        return _read_cookie_file(store), "Studio cookie store"
    return None


def _auth_error(
    place_id: int, status: int, auth: Optional[Tuple[str, str]]
) -> PlaceDownloadError:
    if auth is None:
        return PlaceDownloadError(
            CAPABILITY_DENIED,
            "Roblox requires authentication to download place %d (HTTP %d). "
            "Set ROBLOX_COOKIE_FILE to Studio's RobloxCookies.dat (or a "
            "plaintext cookie file) or ROBLOSECURITY." % (place_id, status),
        )
    return PlaceDownloadError(
        CAPABILITY_DENIED,
        "Roblox rejected the cookie from %s when downloading place %d "
        "(HTTP %d). Refresh Studio sign-in or point ROBLOX_COOKIE_FILE at a "
        "valid RobloxCookies.dat or cookie file." % (auth[1], place_id, status),
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


def _http_get(
    url: str, *, cookie: Optional[str], timeout: float
) -> Tuple[int, bytes]:
    if not _is_roblox_host(url):
        raise PlaceDownloadError(
            CAPABILITY_DENIED,
            "refused non-Roblox or insecure URL: %s" % url,
        )
    headers = {"User-Agent": "RobloxStudioMCP"}
    if cookie:
        headers["Cookie"] = ".ROBLOSECURITY=" + cookie
    current = url
    opener = urllib.request.build_opener(_NoRedirect)
    for _ in range(5):
        request = urllib.request.Request(current, headers=headers)
        try:
            with opener.open(request, timeout=timeout) as response:
                # Bound reads defensively (supports file-like mocks with/without size arg).
                limit = 256 * 1024 * 1024
                read = getattr(response, "read")
                chunks: list[bytes] = []
                total = 0
                try:
                    while total <= limit:
                        chunk = read(min(1024 * 1024, limit - total + 1))
                        if not chunk:
                            break
                        if not isinstance(chunk, (bytes, bytearray)):
                            chunk = bytes(chunk)
                        chunks.append(bytes(chunk))
                        total += len(chunk)
                        if total > limit:
                            raise PlaceDownloadError(
                                SIZE_LIMIT,
                                "place download exceeded 256MB safety limit for %s" % url,
                            )
                except TypeError:
                    # Fallback for odd read() signatures: still bounded.
                    raw = read()
                    raw_bytes = bytes(raw) if isinstance(raw, (bytes, bytearray)) else bytes(raw or b"")
                    if len(raw_bytes) > limit:
                        raise PlaceDownloadError(
                            SIZE_LIMIT,
                            "place download exceeded 256MB safety limit for %s" % url,
                        )
                    chunks = [raw_bytes]
                    total = len(raw_bytes)
                raw_bytes = b"".join(chunks)
                status = int(getattr(response, "status", 200) or 200)
                encoding = str(response.headers.get("Content-Encoding") or "")
                break
        except urllib.error.HTTPError as exc:
            # Manual redirect handling: validate every hop before following.
            if exc.code in (301, 302, 303, 307, 308):
                location = exc.headers.get("Location") if exc.headers else None
                if not location:
                    return int(exc.code), b""
                next_url = urllib.parse.urljoin(current, location)
                if not _is_roblox_host(next_url):
                    raise PlaceDownloadError(
                        CAPABILITY_DENIED,
                        "refused redirect to non-Roblox or insecure URL: %s" % next_url,
                    )
                # Never carry cookie across hosts.
                old_host = (urllib.parse.urlsplit(current).hostname or "").lower()
                new_host = (urllib.parse.urlsplit(next_url).hostname or "").lower()
                if old_host != new_host:
                    headers.pop("Cookie", None)
                    cookie = None
                current = next_url
                continue
            try:
                body = exc.read()
            except Exception:  # noqa: BLE001 - error body is optional; status is the fact
                body = b""
            return int(exc.code), bytes(body) if isinstance(body, (bytes, bytearray)) else b""
        except (urllib.error.URLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise PlaceDownloadError(
                UNKNOWN, "could not reach Roblox asset delivery: %s" % reason
            ) from None
    else:
        raise PlaceDownloadError(UNKNOWN, "too many redirects while downloading place")
    if encoding.lower() == "gzip" or raw_bytes[:2] == b"\x1f\x8b":
        limit = 256 * 1024 * 1024 + 1
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw_bytes)) as gz:
                raw_bytes = gz.read(limit)
                if gz.read(1):
                    raise PlaceDownloadError(
                        SIZE_LIMIT,
                        "place download exceeded 256MB safety limit for %s" % url,
                    )
        except PlaceDownloadError:
            raise
        except (OSError, EOFError):
            raise PlaceDownloadError(
                UNKNOWN, "Roblox asset delivery returned invalid gzip data."
            ) from None
        if len(raw_bytes) > 256 * 1024 * 1024:
            raise PlaceDownloadError(
                SIZE_LIMIT,
                "place download exceeded 256MB safety limit for %s" % url,
            )
    return status, raw_bytes


def looks_like_place(data: bytes) -> bool:
    head = data[:256].lstrip()
    return (
        head.startswith(b"<roblox!")
        or head.startswith(b"<roblox")
        or head.startswith(b"<?xml")
    )


def download_place_bytes(place_id: int = DEFAULT_PLACE_ID, *, timeout: float = 30.0) -> bytes:
    """Fetch a place file's bytes through Roblox asset delivery."""
    pid = _positive_place_id(place_id)
    auth = get_cookie()
    cookie = auth[0] if auth else None

    status, body = _http_get(
        PLACE_DOWNLOAD_API.format(place_id=pid), cookie=cookie, timeout=timeout
    )
    if status in (401, 403):
        raise _auth_error(pid, status, auth)
    if status == 404:
        raise PlaceDownloadError(
            NOT_FOUND, "Roblox has no place %d (HTTP 404)." % pid
        )
    if status == 200:
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            payload = None
        locations = payload.get("locations") if isinstance(payload, dict) else None
        if isinstance(locations, list):
            for entry in locations:
                if not isinstance(entry, dict):
                    continue
                location = entry.get("location")
                if not isinstance(location, str) or not location:
                    continue
                if not _is_roblox_host(location):
                    raise PlaceDownloadError(
                        UNKNOWN,
                        "asset delivery for place %d returned a non-Roblox "
                        "download URL." % pid,
                    )
                location_status, data = _http_get(
                    location, cookie=None, timeout=timeout
                )
                if location_status == 200:
                    return data
                if location_status == 404:
                    raise PlaceDownloadError(
                        NOT_FOUND,
                        "download location for place %d returned HTTP 404." % pid,
                    )

    direct_status, direct_body = _http_get(
        PLACE_DIRECT_URL.format(place_id=pid), cookie=cookie, timeout=timeout
    )
    if direct_status == 200:
        return direct_body
    if direct_status in (401, 403):
        raise _auth_error(pid, direct_status, auth)
    if direct_status == 404:
        raise PlaceDownloadError(
            NOT_FOUND, "Roblox has no place %d (HTTP 404)." % pid
        )
    raise PlaceDownloadError(
        UNKNOWN,
        "could not download place %d: asset delivery returned HTTP %d."
        % (pid, direct_status),
    )


def cache_dir() -> str:
    return platform.place_cache_dir()


def cached_place_path(place_id: int = DEFAULT_PLACE_ID) -> str:
    pid = _positive_place_id(place_id)
    return os.path.join(cache_dir(), "place-%d.rbxl" % pid)


def ensure_place(
    place_id: int = DEFAULT_PLACE_ID, *, force_download: bool = False
) -> Tuple[str, bool]:
    """Return ``(cached_path, was_cached)``, downloading on a cache miss."""
    pid = _positive_place_id(place_id)
    path = cached_place_path(pid)
    if not force_download and os.path.isfile(path) and os.path.getsize(path) > 0:
        return path, True
    data = download_place_bytes(pid)
    if not looks_like_place(data):
        raise PlaceDownloadError(
            UNKNOWN,
            "asset delivery returned something that is not a place file for "
            "place %d (%d bytes)." % (pid, len(data)),
        )
    folder = os.path.dirname(path)
    try:
        os.makedirs(folder, exist_ok=True)
        handle, temporary = tempfile.mkstemp(
            prefix="place-download-", suffix=".tmp", dir=folder
        )
        try:
            with os.fdopen(handle, "wb") as output:
                output.write(data)
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)
    except OSError as exc:
        raise PlaceDownloadError(
            UNKNOWN, "could not write place cache %s: %s" % (path, exc)
        ) from None
    return path, False


def list_cached_places() -> List[Dict[str, Any]]:
    """Cached place files, newest first; never touches the network."""
    folder = cache_dir()
    if not os.path.isdir(folder):
        return []
    rows: List[Dict[str, Any]] = []
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    for name in names:
        match = _CACHE_NAME.match(name)
        if not match:
            continue
        path = os.path.join(folder, name)
        try:
            stat = os.stat(path)
        except OSError:
            continue
        rows.append(
            {
                "place_id": int(match.group(1)),
                "path": path,
                "bytes": stat.st_size,
                "modified": stat.st_mtime,
                "kind": "cached Roblox place",
            }
        )
    rows.sort(key=lambda row: row["modified"], reverse=True)
    return rows