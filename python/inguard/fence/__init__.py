"""L0 cryptographic nonce framing and pinned asset verification package.

Mirrors `ts/src/fence/index.ts` byte-for-byte:
- Wraps untrusted text in per-call 128-bit CSPRNG nonce delimiters bound into
  pinned RU/EN `[system]` and `[user]` templates.
- Blocks single-line header forgery (`CR`, `LF`, `VT`, `FF`, `U+001C..U+001E`, `U+0085`,
  `U+2028`, `U+2029`)
  on `title` and `context` in `mode="standard"`.
- Verifies `assets/templates/templates.sha256` and `assets/rubrics/rubrics.sha256`
  against live on-disk bytes using constant-time digest comparison.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
import hmac
from pathlib import Path
import re
import secrets
from typing import Literal

from inguard._resources import get_resource_dir
from inguard._types import Lang

FenceLabel = Literal["transcript", "title", "context", "tool_result"]

FENCE_LABELS: tuple[FenceLabel, ...] = (
    "transcript",
    "title",
    "context",
    "tool_result",
)

FenceMode = Literal["standard", "judge"]

FenceErrorCode = Literal[
    "line_break_in_single_line_field",
    "invalid_fence_label",
    "invalid_nonce",
    "nonce_collision",
    "asset_pin_mismatch",
]


class FenceError(ValueError):
    """Typed error raised by `fence` and `verify_asset_pins`."""

    def __init__(self, code: FenceErrorCode, message: str | None = None) -> None:
        super().__init__(code if message is None else message)
        self.code: FenceErrorCode = code

    def __reduce__(self) -> tuple[type, tuple[str, str], dict[str, object] | None]:
        # Pickle / copy: `args` holds only the message, but `__init__` takes the code first. The
        # instance state (`code`, `__notes__`, extra attributes) travels as BaseException's default does.
        return (type(self), (self.code, str(self)), self.__dict__ or None)


@dataclass(frozen=True)
class FenceOptions:
    """Options controlling L0 nonce fence rendering."""

    lang: Lang
    label: FenceLabel
    mode: FenceMode = "standard"
    nonce: str | None = None
    rng: Callable[[], bytes] | None = None


@dataclass(frozen=True)
class FenceResult:
    """Rendered L0 `[system]` and `[user]` fenced prompt pair (`text == user`)."""

    system: str
    user: str
    text: str
    nonce: str
    template_id: str
    template_sha256: str


@dataclass(frozen=True)
class _ParsedTemplate:
    system_template: str
    user_prefix: str
    user_suffix: str
    sha256: str


_VALID_LABELS = frozenset(FENCE_LABELS)
_SINGLE_LINE_LABELS = frozenset({"title", "context"})
_VALID_LANGS = frozenset({"ru", "en"})
_VALID_MODES = frozenset({"standard", "judge"})

_LINE_BREAK_RE = re.compile(r"[\r\n\x0b\x0c\x1c-\x1e\u2028\u2029\u0085]")
_CALLER_NONCE_RE = re.compile(r"\A[0-9a-fA-F]{32,}\Z", re.ASCII)
_MANIFEST_LINE_RE = re.compile(r"\A([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*)\Z", re.ASCII)

_MAX_NONCE_ATTEMPTS = 16
_MIN_NONCE_BYTES = 16

_REQUIRED_TEMPLATES: tuple[str, ...] = (
    "fence-standard.ru.txt",
    "fence-standard.en.txt",
    "fence-judge.ru.txt",
    "fence-judge.en.txt",
)
_REQUIRED_RUBRICS: tuple[str, ...] = (
    "wi63-v1.ru.txt",
    "wi63-v1.en.txt",
    "wi63-v2.ru.txt",
    "wi63-v2.en.txt",
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse_manifest(manifest_path: Path) -> dict[str, str]:
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise FenceError("asset_pin_mismatch", f"Missing or non-file manifest: {manifest_path}")

    try:
        raw = manifest_path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise FenceError("asset_pin_mismatch", f"Unable to read manifest: {manifest_path}") from exc

    pins: dict[str, str] = {}
    for line in raw.replace("\r\n", "\n").split("\n"):
        if not line:
            continue
        match = _MANIFEST_LINE_RE.match(line)
        if match is None:
            raise FenceError("asset_pin_mismatch", f"Malformed manifest entry in {manifest_path}")
        digest, filename = match.group(1), match.group(2)
        if filename in pins:
            raise FenceError("asset_pin_mismatch", f"Duplicate manifest entry: {filename}")
        pins[filename] = digest

    if not pins:
        raise FenceError("asset_pin_mismatch", f"Empty asset manifest: {manifest_path}")
    return pins


def _verify_manifest_directory(
    dir_path: Path,
    manifest_name: str,
    required_files: tuple[str, ...],
) -> dict[str, str]:
    if dir_path.is_symlink() or not dir_path.is_dir():
        raise FenceError("asset_pin_mismatch", f"Missing or non-directory path: {dir_path}")

    manifest_path = dir_path / manifest_name
    pins = _parse_manifest(manifest_path)

    for req_file in required_files:
        if req_file not in pins:
            raise FenceError("asset_pin_mismatch", f"Required asset missing from manifest: {req_file}")

    try:
        on_disk = {
            entry.name
            for entry in dir_path.iterdir()
            if entry.name != manifest_name and not entry.name.startswith(".")
        }
    except OSError as exc:
        raise FenceError("asset_pin_mismatch", f"Unable to list directory: {dir_path}") from exc

    for name in on_disk:
        if name not in pins:
            raise FenceError("asset_pin_mismatch", f"Unpinned file in {dir_path}: {name}")

    for filename, expected_digest in pins.items():
        file_path = dir_path / filename
        if file_path.is_symlink() or not file_path.is_file():
            raise FenceError("asset_pin_mismatch", f"Missing or symlinked pinned asset: {filename}")
        try:
            data = file_path.read_bytes()
        except OSError as exc:
            raise FenceError("asset_pin_mismatch", f"Unable to read pinned asset: {filename}") from exc
        actual_digest = _sha256_bytes(data)
        if not hmac.compare_digest(actual_digest, expected_digest):
            raise FenceError(
                "asset_pin_mismatch",
                f"SHA-256 mismatch for {filename}: expected {expected_digest}, got {actual_digest}",
            )

    return pins


def _load_template(template_id: str) -> _ParsedTemplate:
    # No cache: the pin is re-verified on every call so tampering is always detected.
    try:
        assets_root = get_resource_dir("assets")
    except (OSError, ValueError) as exc:
        raise FenceError("asset_pin_mismatch", "Unable to locate bundled assets directory") from exc

    templates_dir = assets_root / "templates"
    if templates_dir.is_symlink() or not templates_dir.is_dir():
        raise FenceError("asset_pin_mismatch", f"Missing or non-directory templates path: {templates_dir}")

    filename = f"{template_id}.txt"
    pins = _parse_manifest(templates_dir / "templates.sha256")
    expected_digest = pins.get(filename)
    if expected_digest is None:
        raise FenceError("asset_pin_mismatch", f"Template not pinned in templates.sha256: {filename}")

    file_path = templates_dir / filename
    if file_path.is_symlink() or not file_path.is_file():
        raise FenceError("asset_pin_mismatch", f"Template is not a regular file: {filename}")
    try:
        data = file_path.read_bytes()
    except OSError as exc:
        raise FenceError("asset_pin_mismatch", f"Unable to read template: {filename}") from exc

    actual_digest = _sha256_bytes(data)
    if not hmac.compare_digest(actual_digest, expected_digest):
        raise FenceError(
            "asset_pin_mismatch",
            f"SHA-256 mismatch for {filename}: expected {expected_digest}, got {actual_digest}",
        )

    try:
        content = data.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as exc:
        raise FenceError("asset_pin_mismatch", f"Template is not valid UTF-8: {filename}") from exc

    system_prefix = "[system]\n"
    user_sep = "\n\n[user]\n"
    sep_idx = content.find(user_sep)
    if not content.startswith(system_prefix) or sep_idx == -1:
        raise FenceError("asset_pin_mismatch", f"Malformed template sections in {filename}")

    system_template = content[len(system_prefix) : sep_idx]
    user_template = content[sep_idx + len(user_sep) :]
    if user_template.endswith("\n"):
        user_template = user_template[:-1]

    parts = user_template.split("{UNTRUSTED_TEXT}")
    if len(parts) != 2:
        raise FenceError(
            "asset_pin_mismatch",
            f"Template {filename} must contain exactly one {{UNTRUSTED_TEXT}} placeholder",
        )

    return _ParsedTemplate(
        system_template=system_template,
        user_prefix=parts[0],
        user_suffix=parts[1],
        sha256=actual_digest,
    )


def _substitute_trusted(template: str, label: FenceLabel, nonce: str) -> str:
    return template.replace("{LABEL}", label).replace("{NONCE}", nonce)


def _resolve_nonce(text: str, opts: FenceOptions) -> str:
    if opts.nonce is not None:
        if not isinstance(opts.nonce, str) or _CALLER_NONCE_RE.match(opts.nonce) is None:
            raise FenceError(
                "invalid_nonce",
                "Caller-supplied nonce must be at least 32 hexadecimal characters",
            )
        if opts.nonce.lower() in text.lower():
            raise FenceError("nonce_collision", "Caller-supplied nonce appears in untrusted text")
        return opts.nonce

    text_lower = text.lower()
    rng = opts.rng if opts.rng is not None else (lambda: secrets.token_bytes(_MIN_NONCE_BYTES))
    for _ in range(_MAX_NONCE_ATTEMPTS):
        raw = rng()
        if not isinstance(raw, (bytes, bytearray)) or len(raw) < _MIN_NONCE_BYTES:
            raise FenceError("invalid_nonce", "RNG must return at least 16 bytes")
        candidate = bytes(raw).hex()
        if candidate not in text_lower:
            return candidate

    raise FenceError(
        "nonce_collision",
        f"Failed to generate collision-free nonce after {_MAX_NONCE_ATTEMPTS} attempts",
    )


def fence(text: str, opts: FenceOptions) -> FenceResult:
    """Wrap untrusted text in per-call 128-bit cryptographic nonce delimiters.

    Args:
        text: Untrusted text to fence.
        opts: Fence language, label, mode, and optional nonce/RNG.

    Returns:
        Frozen `FenceResult` (`text == user`).
    """
    if not isinstance(text, str):
        raise TypeError(f"Expected str for fence text, got {type(text).__name__}")
    if not isinstance(opts, FenceOptions):
        raise TypeError(f"Expected FenceOptions for opts, got {type(opts).__name__}")

    if not isinstance(opts.label, str) or opts.label not in _VALID_LABELS:
        raise FenceError("invalid_fence_label", f"Invalid fence label: {opts.label!r}")

    if not isinstance(opts.lang, str) or opts.lang not in _VALID_LANGS:
        raise ValueError(f"Invalid fence lang: {opts.lang!r}")

    if not isinstance(opts.mode, str) or opts.mode not in _VALID_MODES:
        raise ValueError(f"Invalid fence mode: {opts.mode!r}")

    if (
        opts.mode == "standard"
        and opts.label in _SINGLE_LINE_LABELS
        and _LINE_BREAK_RE.search(text) is not None
    ):
        raise FenceError(
            "line_break_in_single_line_field",
            f"Line break forbidden in single-line fence field {opts.label!r}",
        )

    nonce = _resolve_nonce(text, opts)
    template_id = f"fence-{opts.mode}.{opts.lang}"
    tpl = _load_template(template_id)

    system = _substitute_trusted(tpl.system_template, opts.label, nonce)
    user_prefix = _substitute_trusted(tpl.user_prefix, opts.label, nonce)
    user_suffix = _substitute_trusted(tpl.user_suffix, opts.label, nonce)
    user = f"{user_prefix}{text}{user_suffix}"

    return FenceResult(
        system=system,
        user=user,
        text=user,
        nonce=nonce,
        template_id=template_id,
        template_sha256=tpl.sha256,
    )


def verify_asset_pins(assets_dir: str | Path | None = None) -> None:
    """Verify bundled templates and rubrics against `templates.sha256` and `rubrics.sha256`.

    Always reads live bytes from disk (no caching) and rejects tampered files,
    missing files, unpinned extra files, symlinks, and malformed manifests.

    Args:
        assets_dir: Optional override path for the assets root directory.

    Raises:
        FenceError: With `asset_pin_mismatch` on any verification failure.
    """
    if assets_dir is None:
        try:
            root_dir = get_resource_dir("assets")
        except (OSError, ValueError) as exc:
            raise FenceError("asset_pin_mismatch", "Unable to locate bundled assets directory") from exc
    else:
        try:
            if isinstance(assets_dir, str):
                if not assets_dir or "\x00" in assets_dir:
                    raise FenceError("asset_pin_mismatch", "Invalid assets_dir override")
                root_dir = Path(assets_dir).resolve()
            elif isinstance(assets_dir, Path):
                root_dir = assets_dir.resolve()
            else:
                raise FenceError("asset_pin_mismatch", "Invalid assets_dir override")
        except (OSError, ValueError) as exc:
            if isinstance(exc, FenceError):
                raise
            raise FenceError("asset_pin_mismatch", "Invalid assets_dir override") from exc

    _verify_manifest_directory(root_dir / "templates", "templates.sha256", _REQUIRED_TEMPLATES)
    _verify_manifest_directory(root_dir / "rubrics", "rubrics.sha256", _REQUIRED_RUBRICS)


__all__ = [
    "FENCE_LABELS",
    "FenceError",
    "FenceErrorCode",
    "FenceLabel",
    "FenceMode",
    "FenceOptions",
    "FenceResult",
    "fence",
    "verify_asset_pins",
]
