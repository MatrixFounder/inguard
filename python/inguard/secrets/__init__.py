"""Configurable 19-kind credential redaction, bounded single-pass encoded
ingress decoding, and known-value `encode_variants` package.

Mirrors `ts/src/secrets/index.ts` byte-for-byte:
- 19 deduplicated canonical `SecretKind` matchers (zero generic entropy heuristics).
- Legacy aliases `openai_key -> sk`, `github_token -> ghp`, `aws_access_key -> akia`.
- Synchronous memoized `_redos.check_regex_safety` on `extra_patterns`/`exclude_patterns`
  with ECMA-262 `/u` regex translation (`$ -> \\Z`, `.`, `\\s`/`\\S`, `re.ASCII`)
  and schema-aligned `^[a-z0-9._-]{1,64}$` validation on `extra_patterns[].kind`.
- Idempotent `_is_masked` dominance check (covering built-in mask tokens and active
  custom placeholder after stripping contextual prefixes) plus O(log P) placeholder guard.
- Single-pass (`depth = 1`) bounded URL/base64/`base64url` decoding (`max_encoded_token_len = 4096`).
- Deterministic leftmost-longest overlap resolution `(at ASC, len DESC, priority ASC)`
  with transitive partial-overlap merging so active secret tails never leak,
  returning Unicode code-point `{kind, at, len}` cuts carrying zero raw secret values.
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Callable
from dataclasses import dataclass
import re
from urllib.parse import quote as url_quote

from inguard._redos import check_regex_safety, compile_portable_ecma_regex
from inguard._types import (
    CANONICAL_SECRET_KINDS,
    ExtraSecretPattern,
    SecretKind,
    SecretKindAlias,
    SecretKindOrAlias,
)


@dataclass(frozen=True)
class SecretOptions:
    """Configuration options for `redact_secrets`."""

    kinds: tuple[SecretKindOrAlias, ...] | None = None
    extra_patterns: tuple[ExtraSecretPattern, ...] = ()
    exclude_patterns: tuple[str, ...] = ()
    placeholder: str = "[удалено: <kind>]"
    max_encoded_token_len: int = 4096


@dataclass(frozen=True)
class SecretCut:
    """Position-only code-point cut produced by `redact_secrets`."""

    kind: str
    at: int
    len: int


@dataclass(frozen=True)
class RedactResult:
    """Redacted output text and original-text code-point cuts without secret values."""

    text: str
    cuts: tuple[SecretCut, ...]


@dataclass(frozen=True)
class _CompiledMatcher:
    kind: str
    priority: int
    regex: re.Pattern[str]
    built_in: bool
    post_filter: Callable[[str], bool] | None = None
    extend_pem: bool = False


@dataclass
class _CandidateMatch:
    at: int
    length: int
    kind: str
    priority: int


@dataclass(frozen=True)
class _PercentDecoded:
    text: str
    src_start_cp: list[int]
    src_end_cp: list[int]
    from_percent: list[bool]


_DEFAULT_PLACEHOLDER = "[удалено: <kind>]"
_DEFAULT_MAX_ENCODED_TOKEN_LEN = 4096
_PEM_BODY_SCAN_LIMIT = 16384
_MASK_DOMINANCE = 0.5
_MIN_VARIANT_CODE_POINTS = 8

_MIN_BODY_LEN: dict[str, int] = {
    "pem_private_key": 1,
    "stripe_live_key": 8,
    "stripe_webhook": 16,
    "github_pat": 20,
    "ghp": 16,
    "gitlab_token": 16,
    "google_api_key": 35,
    "slack_app_token": 8,
    "slack_token": 8,
    "npm_token": 30,
    "sendgrid_key": 33,
    "akia": 16,
    "sk": 20,
    "kst": 8,
    "jwt": 20,
    "url_credential": 4,
    "env_secret": 6,
    "bearer_token": 8,
    "password_pair": 6,
}

_WS_CODE_POINTS = frozenset(
    {0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20, 0xA0, 0x1680, 0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF}
)


def _is_ecma_ws(cp: int) -> bool:
    return cp in _WS_CODE_POINTS or 0x2000 <= cp <= 0x200A


_CANONICAL_KIND_SET = frozenset(CANONICAL_SECRET_KINDS)
_EXTRA_KIND_RE = re.compile(r"^[a-z0-9._-]{1,64}\Z")

_ALIAS_MAP: dict[str, SecretKind] = {
    "openai_key": "sk",
    "github_token": "ghp",
    "aws_access_key": "akia",
}

_HAS_DIGIT_OR_TOKEN_SYMBOL_RE = re.compile(r"[0-9._+/=-]")
_HAS_PASSWORD_SIGNAL_RE = re.compile(r"[0-9!@#$%^&*_+=./?-]")
_PEM_END_RE = re.compile(r"-----END (?:[A-Z0-9 ]{1,32} )?PRIVATE KEY-----")
_B64_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=")

_MASK_PREFIX_RE = re.compile(
    r"^(?:AKIA|sk-|(?:sk|rk)_live_|whsec_|gh[pousr]_|github_pat_|glpat-|AIza|xox[baprs]-|"
    r"xapp-|npm_|SG\.|eyJ|kst_|[a-zA-Z][a-zA-Z0-9+.-]{1,15}://[^ \t\r\n:/@?#]+:|"
    r"[Bb][Ee][Aa][Rr][Ee][Rr][ \t\u00a0]+|"
    r"(?:"
    + r'"(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь])"'
    + r"|'(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь])'"
    + r"|(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь])"
    + r")[ \t]*[:=][ \t]*|"
    r"(?:[A-Z][A-Z0-9_]{0,40})?(?:SECRET|TOKEN|PASSWORD|PASSWD|APIKEY|API_KEY|CREDENTIAL|PRIVATE_KEY)"
    r"[A-Z0-9_]{0,40}[ \t]*=[ \t]*)"
)

# Case-sensitive lowercase regex matched against 1:1 ASCII+Cyrillic lowercased body
# to avoid JS `/i` vs Python `re.IGNORECASE` Unicode divergences (e.g. U+0130/U+0131).
_MASKED_TOKEN_RE = re.compile(
    r"\[?(?:redacted|masked|placeholder|example|your(?:[_-][a-z]+)*|"
    r"x{4,}|\*{4,}|\.{3}|…)\]?"
)

_URL_ENCODED_TOKEN_RE = re.compile(r"[^ \t\r\n\"'<>()\[\]{},;&?]+")
_HAS_PERCENT_HEX_RE = re.compile(r"%[0-9A-Fa-f]{2}")
_B64_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{12,}={0,2}(?![A-Za-z0-9+/_=-])")
_B64_HAS_STD_RE = re.compile(r"[+/]")
_B64_HAS_URL_RE = re.compile(r"[-_]")
_REGEX_META_RE = re.compile(r"([\\^$.*+?()\[\]{}|])")


def _bearer_post_filter(matched: str) -> bool:
    token = matched[6:].lstrip(" \t\u00a0")
    return _HAS_DIGIT_OR_TOKEN_SYMBOL_RE.search(token) is not None


_ENV_LONG_VALUE_RE = re.compile(r"[A-Za-z0-9+/=_-]{20,}\Z")


def _env_secret_post_filter(matched: str) -> bool:
    eq = matched.find("=")
    if eq < 0:
        return False
    name = matched[:eq]
    val = matched[eq + 1 :].strip()
    if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
        val = val[1:-1]
    if _ENV_LONG_VALUE_RE.match(val) is not None:
        return True
    if ("PASSWORD" not in name and "PASSWD" not in name) or len(val) < 6:
        return False
    for ch in val:
        c = ord(ch)
        if c < 0x21 or c > 0x7E:
            return False
    return _HAS_PASSWORD_SIGNAL_RE.search(val) is not None


def _sk_post_filter(matched: str) -> bool:
    # a key body has >= 20 chars with at least one digit and one letter
    body = matched[3:]
    return any("0" <= ch <= "9" for ch in body) and any(ch.isascii() and ch.isalpha() for ch in body)


def _password_pair_post_filter(matched: str) -> bool:
    sep_idx = -1
    for idx, ch in enumerate(matched):
        if ch in (":", "="):
            sep_idx = idx
            break
    if sep_idx < 0:
        return False
    val = matched[sep_idx + 1 :].strip()
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        val = val[1:-1]
    if len(val) < 6:
        return False
    # Intentional zero-FP contract for Russian prose: require ASCII printable
    # password tokens with at least one digit or symbol.
    for ch in val:
        c = ord(ch)
        if c < 0x21 or c > 0x7E:
            return False
    return _HAS_PASSWORD_SIGNAL_RE.search(val) is not None


_BUILTIN_SPECS: tuple[tuple[SecretKind, int, str, Callable[[str], bool] | None, bool], ...] = (
    ("pem_private_key", 0, r"-----BEGIN (?:[A-Z0-9 ]{1,32} )?PRIVATE KEY-----", None, True),
    ("stripe_live_key", 1, r"(?<![A-Za-z0-9_])(?:sk|rk)_live_[A-Za-z0-9]{8,}", None, False),
    ("stripe_webhook", 2, r"(?<![A-Za-z0-9_])whsec_[A-Za-z0-9]{16,}", None, False),
    ("github_pat", 3, r"(?<![A-Za-z0-9_])github_pat_[A-Za-z0-9_]{20,}", None, False),
    ("ghp", 4, r"(?<![A-Za-z0-9_])gh[pousr]_[A-Za-z0-9]{16,}", None, False),
    ("gitlab_token", 5, r"(?<![A-Za-z0-9_])glpat-[A-Za-z0-9_-]{16,}", None, False),
    ("google_api_key", 6, r"(?<![A-Za-z0-9_])AIza[0-9A-Za-z_-]{35}(?![A-Za-z0-9_])", None, False),
    ("slack_app_token", 7, r"(?<![A-Za-z0-9_])xapp-[A-Za-z0-9-]{8,}", None, False),
    ("slack_token", 8, r"(?<![A-Za-z0-9_])xox[baprs]-[A-Za-z0-9-]{8,}", None, False),
    ("npm_token", 9, r"(?<![A-Za-z0-9_])npm_[A-Za-z0-9]{30,}", None, False),
    ("sendgrid_key", 10, r"(?<![A-Za-z0-9_])SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}", None, False),
    ("akia", 11, r"(?<![A-Za-z0-9_])AKIA[0-9A-Z]{16}(?![A-Za-z0-9_])", None, False),
    ("sk", 12, r"(?<![A-Za-z0-9_])sk-[A-Za-z0-9_-]{20,}", _sk_post_filter, False),
    ("kst", 13, r"(?<![A-Za-z0-9_])kst_[A-Za-z0-9_-]{8,}", None, False),
    (
        "jwt",
        14,
        r"(?<![A-Za-z0-9_])eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]{8,})?",
        None,
        False,
    ),
    (
        "url_credential",
        15,
        r"(?<![A-Za-z0-9_])[a-zA-Z][a-zA-Z0-9+.-]{1,15}://[^ \t\r\n:/@?#]+:[^ \t\r\n:/?#]{4,}@",
        None,
        False,
    ),
    (
        "env_secret",
        16,
        r"(?<![A-Za-z0-9_])(?:[A-Z][A-Z0-9_]{0,40})?(?:SECRET|TOKEN|PASSWORD|PASSWD|APIKEY|API_KEY|CREDENTIAL|PRIVATE_KEY)[A-Z0-9_]{0,40}[ \t]*=[ \t]*(?:"
        + r'"[A-Za-z0-9+/=_-]{20,}"'
        + r"|'[A-Za-z0-9+/=_-]{20,}'|[A-Za-z0-9+/=_-]{20,}|[^ \t\r\n,;'"
        + '"'
        + r"()\[\]{}]{6,127})",
        _env_secret_post_filter,
        False,
    ),
    (
        "bearer_token",
        17,
        r"(?<![A-Za-z0-9_])[Bb][Ee][Aa][Rr][Ee][Rr][ \t\u00a0]+[A-Za-z0-9._+/=-]{7,}[A-Za-z0-9_+/=-]",
        _bearer_post_filter,
        False,
    ),
    (
        "password_pair",
        18,
        r"(?<![A-Za-zА-Яа-яЁё0-9_])(?:"
        + r'"(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь])"'
        + r"|'(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь])'"
        + r"|(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь])"
        + r")[ \t]*[:=][ \t]*(?:"
        + r'"[^" \t\r\n]{6,128}"'
        + r"|'[^' \t\r\n]{6,128}'|[^ \t\r\n,;'"
        + r'"'
        + r"()\[\]{}]{5,127}[^ \t\r\n,;'"
        + r'"'
        + r"()\[\]{}.])",
        _password_pair_post_filter,
        False,
    ),
)

_BUILTIN_MATCHER_BY_KIND: dict[SecretKind, _CompiledMatcher] = {
    kind: _CompiledMatcher(
        kind=kind,
        priority=priority,
        regex=re.compile(pattern),
        built_in=True,
        post_filter=post_filter,
        extend_pem=extend_pem,
    )
    for kind, priority, pattern, post_filter, extend_pem in _BUILTIN_SPECS
}


def _ascii_and_cyrillic_lower(text: str) -> str:
    chars: list[str] = []
    for ch in text:
        c = ord(ch)
        if 0x41 <= c <= 0x5A or 0x0410 <= c <= 0x042F:
            chars.append(chr(c + 0x20))
        elif c == 0x0401:
            chars.append("\u0451")
        else:
            chars.append(ch)
    return "".join(chars)


def _escape_regex_literal(literal: str) -> str:
    return _REGEX_META_RE.sub(r"\\\1", literal)


def _validate_placeholder(template: str) -> tuple[str, str]:
    """Exactly one `<kind>` and a literal part of >= 3 non-space characters (C-7)."""
    parts = template.split("<kind>")
    if len(parts) != 2:
        raise ValueError('Invalid placeholder: must contain "<kind>" exactly once')
    literal = sum(1 for ch in parts[0] + parts[1] if not _is_ecma_ws(ord(ch)))
    if literal < 3:
        raise ValueError("Invalid placeholder: literal part must hold >= 3 non-space characters")
    return parts[0], parts[1]


@dataclass(frozen=True)
class _PlaceholderMatcher:
    regex: re.Pattern[str]
    kinds: frozenset[str]

    def spans(self, text: str) -> list[tuple[int, int]]:
        """Placeholder-shaped spans whose kind slot is a canonical or configured kind name."""
        out: list[tuple[int, int]] = []
        pos = 0
        n = len(text)
        while pos <= n:
            m = self.regex.search(text, pos)
            if m is None:
                break
            if m.end() == m.start():
                pos = m.end() + 1
                continue
            if m.group(1) in self.kinds:
                out.append((m.start(), m.end()))
                pos = m.end()
            else:
                pos = m.start() + 1
        return out


def _build_placeholder_regex(template: str, kind_names: list[str]) -> _PlaceholderMatcher:
    """`<kind>` slot matched as `[a-z0-9._-]{1,64}`; the name is checked against the kind set."""
    prefix, suffix = _validate_placeholder(template)
    source = _escape_regex_literal(prefix) + "([a-z0-9._-]{1,64})" + _escape_regex_literal(suffix)
    safety = check_regex_safety(source)
    if not safety.ok:
        raise ValueError(f"Unsafe placeholder matcher: {safety.reason or 'invalid_syntax'}")
    return _PlaceholderMatcher(compile_portable_ecma_regex(source), frozenset(kind_names))


def _build_placeholder_regexes(
    active_placeholder: str, kind_names: list[str]
) -> list[_PlaceholderMatcher]:
    out = [_build_placeholder_regex(_DEFAULT_PLACEHOLDER, kind_names)]
    if active_placeholder != _DEFAULT_PLACEHOLDER:
        out.append(_build_placeholder_regex(active_placeholder, kind_names))
    return out


def _normalize_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if len(spans) <= 1:
        return spans
    spans.sort(key=lambda sp: (sp[0], -sp[1]))
    out: list[tuple[int, int]] = []
    max_end = -1
    for start, end in spans:
        if end > max_end:
            out.append((start, end))
            max_end = end
    return out


def _collect_placeholder_spans(
    text: str, placeholder_regexes: list[_PlaceholderMatcher]
) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for pat in placeholder_regexes:
        spans.extend(pat.spans(text))
    return _normalize_spans(spans)


def _is_contained_in_any(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    if not spans:
        return False
    lo = 0
    hi = len(spans) - 1
    idx = -1
    while lo <= hi:
        mid = (lo + hi) // 2
        if spans[mid][0] <= start:
            idx = mid
            lo = mid + 1
        else:
            hi = mid - 1
    return idx >= 0 and end <= spans[idx][1]


def _is_masked_match(
    match_text: str,
    kind: str,
    placeholder_regexes: list[_PlaceholderMatcher],
) -> bool:
    body = _MASK_PREFIX_RE.sub("", match_text, count=1)
    if kind == "url_credential" and body.endswith("@"):
        body = body[:-1]
    if len(body) >= 2 and (
        (body.startswith('"') and body.endswith('"')) or (body.startswith("'") and body.endswith("'"))
    ):
        body = body[1:-1]

    min_body = _MIN_BODY_LEN.get(kind, 1)
    intervals: list[tuple[int, int]] = []
    lowered = _ascii_and_cyrillic_lower(body)
    for m in _MASKED_TOKEN_RE.finditer(lowered):
        if m.end() > m.start():
            intervals.append((m.start(), m.end()))
    for pat in placeholder_regexes:
        intervals.extend(pat.spans(body))

    covered = 0
    if intervals:
        intervals.sort()
        cur_start, cur_end = intervals[0]
        for st, en in intervals[1:]:
            if st <= cur_end:
                if en > cur_end:
                    cur_end = en
            else:
                covered += cur_end - cur_start
                cur_start, cur_end = st, en
        covered += cur_end - cur_start

    # Masked only when the unmasked remainder is shorter than the format's minimum body.
    return len(body) - covered < min_body


def _matches_any_exclude(candidate: str, excludes: list[re.Pattern[str]]) -> bool:
    return any(pat.search(candidate) is not None for pat in excludes)


def _resolve_active_kinds(
    kinds_opt: tuple[SecretKindOrAlias, ...] | list[SecretKindOrAlias] | None,
) -> list[SecretKind]:
    if kinds_opt is None:
        return list(CANONICAL_SECRET_KINDS)
    if isinstance(kinds_opt, (str, bytes)) or not isinstance(kinds_opt, (tuple, list)):
        raise TypeError("Expected kinds to be a tuple or list of SecretKind names")
    seen: set[SecretKind] = set()
    resolved: list[SecretKind] = []
    for raw_kind in kinds_opt:
        if not isinstance(raw_kind, str):
            raise TypeError(f"Invalid secret kind: {raw_kind!r}")
        mapped = _ALIAS_MAP.get(raw_kind, raw_kind)
        if mapped not in _CANONICAL_KIND_SET:
            raise ValueError(f"Unknown secret kind: {raw_kind!r}")
        canonical: SecretKind = mapped  # type: ignore[assignment]
        if canonical not in seen:
            seen.add(canonical)
            resolved.append(canonical)
    return resolved


def _compile_extra_patterns(
    extra_opt: tuple[ExtraSecretPattern, ...] | list[ExtraSecretPattern],
) -> list[_CompiledMatcher]:
    if not isinstance(extra_opt, (tuple, list)):
        raise TypeError("Expected extra_patterns to be a tuple or list")
    out: list[_CompiledMatcher] = []
    for idx, item in enumerate(extra_opt):
        if (
            not isinstance(item, ExtraSecretPattern)
            or not isinstance(item.kind, str)
            or not isinstance(item.pattern, str)
        ):
            raise TypeError(f"Invalid extra_patterns entry at index {idx}")
        if _EXTRA_KIND_RE.match(item.kind) is None:
            raise ValueError(
                f"Invalid secret extra_pattern kind {item.kind!r}: must match ^[a-z0-9._-]{{1,64}}$"
            )
        safety = check_regex_safety(item.pattern)
        if not safety.ok:
            raise ValueError(
                f"Unsafe secret extra_pattern for {item.kind!r}: {safety.reason or 'invalid_syntax'}"
            )
        out.append(
            _CompiledMatcher(
                kind=item.kind,
                priority=100 + idx,
                regex=compile_portable_ecma_regex(item.pattern),
                built_in=False,
            )
        )
    return out


def _compile_exclude_patterns(exclude_opt: tuple[str, ...] | list[str]) -> list[re.Pattern[str]]:
    if not isinstance(exclude_opt, (tuple, list)):
        raise TypeError("Expected exclude_patterns to be a tuple or list")
    out: list[re.Pattern[str]] = []
    for idx, pattern in enumerate(exclude_opt):
        if not isinstance(pattern, str):
            raise TypeError(f"Invalid exclude_patterns entry at index {idx}")
        safety = check_regex_safety(pattern)
        if not safety.ok:
            raise ValueError(
                f"Unsafe secret exclude_pattern at index {idx}: {safety.reason or 'invalid_syntax'}"
            )
        out.append(compile_portable_ecma_regex(pattern))
    return out


_PEM_MIN_RUN = 16


def _pem_base64_body_end(text: str, start: int) -> int:
    """Extend a PEM header cut over base64 runs of >= 16 chars separated by line breaks, literal
    `\\n`/`\\r` escapes, spaces, tabs, or indentation, up to `_PEM_BODY_SCAN_LIMIT` code points."""
    n = len(text)
    cap = start + _PEM_BODY_SCAN_LIMIT
    end = start
    pos = start
    while True:
        p = pos
        while p < n:
            c = text[p]
            if c in " \t\n\r":
                p += 1
            elif c == "\\" and p + 1 < n and text[p + 1] in "nr":
                p += 2
            else:
                break
        q = p
        while q < n and text[q] in _B64_CHARS:
            q += 1
        if q - p < _PEM_MIN_RUN:
            return end
        if q > cap:
            return cap if cap > p else end
        end = q
        pos = q


def _scan_plain_matches(
    text: str,
    matchers: list[_CompiledMatcher],
    excludes: list[re.Pattern[str]],
    placeholder_spans: list[tuple[int, int]],
    placeholder_regexes: list[_PlaceholderMatcher],
) -> list[_CandidateMatch]:
    candidates: list[_CandidateMatch] = []

    for matcher in matchers:
        pos = 0
        text_len = len(text)
        no_more_pem_end = False
        cached_end_start = -1
        cached_end_end = -1

        while pos <= text_len:
            m = matcher.regex.search(text, pos)
            if m is None:
                break
            start = m.start()
            end = m.end()
            if end == start:
                pos = end + 1
                continue

            matched_text = m.group(0)
            if matcher.extend_pem and not no_more_pem_end:
                if cached_end_start >= 0 and cached_end_start < end:
                    cached_end_start = -1
                    cached_end_end = -1
                if cached_end_start < 0:
                    end_m = _PEM_END_RE.search(text, end)
                    if end_m is None:
                        no_more_pem_end = True
                    else:
                        cached_end_start = end_m.start()
                        cached_end_end = end_m.end()
                if (
                    not no_more_pem_end
                    and cached_end_start >= end
                    and (cached_end_end - end) <= _PEM_BODY_SCAN_LIMIT
                ):
                    end = cached_end_end
                    cached_end_start = -1
                    cached_end_end = -1
                else:
                    end = _pem_base64_body_end(text, end)
            elif matcher.extend_pem:
                end = _pem_base64_body_end(text, end)
            if matcher.extend_pem:
                matched_text = text[start:end]

            pos = end

            if matcher.post_filter is not None and not matcher.post_filter(matched_text):
                continue
            if _is_contained_in_any(start, end, placeholder_spans):
                continue
            if matcher.built_in and _is_masked_match(
                matched_text, matcher.kind, placeholder_regexes
            ):
                continue
            if _matches_any_exclude(matched_text, excludes):
                continue

            candidates.append(
                _CandidateMatch(
                    at=start,
                    length=end - start,
                    kind=matcher.kind,
                    priority=matcher.priority,
                )
            )

    return candidates


def _hex_val(code: int) -> int:
    if 0x30 <= code <= 0x39:
        return code - 0x30
    if 0x41 <= code <= 0x46:
        return code - 0x41 + 10
    if 0x61 <= code <= 0x66:
        return code - 0x61 + 10
    return -1


def _percent_decode_with_map(token: str) -> _PercentDecoded:
    """Single-pass RFC 3986 percent-decoder with per-code-point origin map and `%XX` flags."""
    raw_bytes: list[int] = []
    b_starts: list[int] = []
    b_ends: list[int] = []
    b_pct: list[bool] = []

    n_tok = len(token)
    idx = 0
    while idx < n_tok:
        ch = token[idx]
        if ch == "%" and idx + 2 < n_tok:
            hi = _hex_val(ord(token[idx + 1]))
            lo = _hex_val(ord(token[idx + 2]))
            if hi >= 0 and lo >= 0:
                raw_bytes.append((hi << 4) | lo)
                b_starts.append(idx)
                b_ends.append(idx + 3)
                b_pct.append(True)
                idx += 3
                continue
        cp = ord(ch)
        safe_ch = "\ufffd" if 0xD800 <= cp <= 0xDFFF else ch
        for b in safe_ch.encode("utf-8"):
            raw_bytes.append(b)
            b_starts.append(idx)
            b_ends.append(idx + 1)
            b_pct.append(False)
        idx += 1

    out_chars: list[str] = []
    out_starts: list[int] = []
    out_ends: list[int] = []
    out_pct: list[bool] = []

    i = 0
    n = len(raw_bytes)
    while i < n:
        b0 = raw_bytes[i]
        cp = 0xFFFD
        width = 1

        if b0 <= 0x7F:
            cp = b0
            width = 1
        elif 0xC2 <= b0 <= 0xDF:
            if i + 1 < n and (raw_bytes[i + 1] & 0xC0) == 0x80:
                cp = ((b0 & 0x1F) << 6) | (raw_bytes[i + 1] & 0x3F)
                width = 2
        elif 0xE0 <= b0 <= 0xEF:
            lo1 = 0xA0 if b0 == 0xE0 else 0x80
            hi1 = 0x9F if b0 == 0xED else 0xBF
            if i + 1 < n and lo1 <= raw_bytes[i + 1] <= hi1:
                if i + 2 < n and (raw_bytes[i + 2] & 0xC0) == 0x80:
                    cp = (
                        ((b0 & 0x0F) << 12)
                        | ((raw_bytes[i + 1] & 0x3F) << 6)
                        | (raw_bytes[i + 2] & 0x3F)
                    )
                    width = 3
                else:
                    width = 2
        elif 0xF0 <= b0 <= 0xF4:
            lo1 = 0x90 if b0 == 0xF0 else 0x80
            hi1 = 0x8F if b0 == 0xF4 else 0xBF
            if i + 1 < n and lo1 <= raw_bytes[i + 1] <= hi1:
                if i + 2 < n and (raw_bytes[i + 2] & 0xC0) == 0x80:
                    if i + 3 < n and (raw_bytes[i + 3] & 0xC0) == 0x80:
                        cp = (
                            ((b0 & 0x07) << 18)
                            | ((raw_bytes[i + 1] & 0x3F) << 12)
                            | ((raw_bytes[i + 2] & 0x3F) << 6)
                            | (raw_bytes[i + 3] & 0x3F)
                        )
                        width = 4
                    else:
                        width = 3
                else:
                    width = 2

        min_start = b_starts[i]
        max_end = b_ends[i]
        pct_flag = b_pct[i]
        for k in range(i + 1, i + width):
            if b_starts[k] < min_start:
                min_start = b_starts[k]
            if b_ends[k] > max_end:
                max_end = b_ends[k]
            if b_pct[k]:
                pct_flag = True

        out_chars.append(chr(cp))
        out_starts.append(min_start)
        out_ends.append(max_end)
        out_pct.append(pct_flag)
        i += width

    return _PercentDecoded(
        text="".join(out_chars),
        src_start_cp=out_starts,
        src_end_cp=out_ends,
        from_percent=out_pct,
    )


def _decode_base64_strict_utf8(token: str) -> str | None:
    has_std = _B64_HAS_STD_RE.search(token) is not None
    has_url = _B64_HAS_URL_RE.search(token) is not None
    if has_std and has_url:
        return None
    has_pad = token.endswith("=")
    if has_pad and len(token) % 4 != 0:
        return None
    unpadded = token.rstrip("=")
    if len(unpadded) < 12 or len(unpadded) % 4 == 1:
        return None
    pad_len = (4 - (len(unpadded) % 4)) % 4
    std_padded = unpadded.replace("-", "+").replace("_", "/") + ("=" * pad_len)
    try:
        raw_bytes = base64.b64decode(std_padded.encode("ascii"), validate=True)
    except (binascii.Error, ValueError):
        return None
    if not raw_bytes or base64.b64encode(raw_bytes).decode("ascii") != std_padded:
        return None
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _pick_highest_priority_decoded_match(
    decoded: str,
    matchers: list[_CompiledMatcher],
    excludes: list[re.Pattern[str]],
    placeholder_regexes: list[_PlaceholderMatcher],
) -> tuple[str, int] | None:
    dec_placeholders = _collect_placeholder_spans(decoded, placeholder_regexes)
    hits = _scan_plain_matches(
        decoded, matchers, excludes, dec_placeholders, placeholder_regexes
    )
    if not hits:
        return None
    hits.sort(key=lambda h: (h.priority, h.at, -h.length, h.kind))
    best = hits[0]
    return (best.kind, best.priority)


def _scan_encoded_candidates(
    text: str,
    matchers: list[_CompiledMatcher],
    excludes: list[re.Pattern[str]],
    placeholder_spans: list[tuple[int, int]],
    placeholder_regexes: list[_PlaceholderMatcher],
    max_encoded_token_len: int,
) -> list[_CandidateMatch]:
    if max_encoded_token_len <= 0 or not matchers:
        return []

    candidates: list[_CandidateMatch] = []

    # 1. Single-pass URL-encoded tokens (exact raw sub-span + `%XX` origin check)
    for m in _URL_ENCODED_TOKEN_RE.finditer(text):
        tok = m.group(0)
        if _HAS_PERCENT_HEX_RE.search(tok) is None:
            continue
        tok_start, tok_end = m.start(), m.end()
        if (tok_end - tok_start) > max_encoded_token_len:
            continue
        if _is_contained_in_any(tok_start, tok_end, placeholder_spans):
            continue
        if _matches_any_exclude(tok, excludes):
            continue

        dec_info = _percent_decode_with_map(tok)
        if dec_info.text == tok:
            continue
        dec_placeholders = _collect_placeholder_spans(dec_info.text, placeholder_regexes)
        hits = _scan_plain_matches(
            dec_info.text, matchers, excludes, dec_placeholders, placeholder_regexes
        )
        for hit in hits:
            if not any(dec_info.from_percent[k] for k in range(hit.at, hit.at + hit.length)):
                continue
            raw_at = tok_start + dec_info.src_start_cp[hit.at]
            raw_end = tok_start + dec_info.src_end_cp[hit.at + hit.length - 1]
            if _is_contained_in_any(raw_at, raw_end, placeholder_spans):
                continue
            if _matches_any_exclude(text[raw_at:raw_end], excludes):
                continue
            candidates.append(
                _CandidateMatch(
                    at=raw_at,
                    length=raw_end - raw_at,
                    kind=hit.kind,
                    priority=hit.priority,
                )
            )

    # 2. Single-pass base64 and unpadded base64url tokens (with `/`-segment fallback)
    for m in _B64_TOKEN_RE.finditer(text):
        tok = m.group(0)
        start, end = m.start(), m.end()
        matched_full = False

        if (
            (end - start) <= max_encoded_token_len
            and not _is_contained_in_any(start, end, placeholder_spans)
            and not _matches_any_exclude(tok, excludes)
        ):
            decoded_b64 = _decode_base64_strict_utf8(tok)
            if decoded_b64 is not None and decoded_b64 != tok:
                hit = _pick_highest_priority_decoded_match(
                    decoded_b64,
                    matchers,
                    excludes,
                    placeholder_regexes,
                )
                if hit is not None:
                    candidates.append(
                        _CandidateMatch(at=start, length=end - start, kind=hit[0], priority=hit[1])
                    )
                    matched_full = True

        if not matched_full and "/" in tok:
            seg_start = 0
            while seg_start < len(tok):
                slash_idx = tok.find("/", seg_start)
                seg_end = slash_idx if slash_idx >= 0 else len(tok)
                seg = tok[seg_start:seg_end]
                if 12 <= len(seg) <= max_encoded_token_len:
                    s_idx = start + seg_start
                    e_idx = start + seg_end
                    if (
                        not _is_contained_in_any(s_idx, e_idx, placeholder_spans)
                        and not _matches_any_exclude(seg, excludes)
                    ):
                        decoded_seg = _decode_base64_strict_utf8(seg)
                        if decoded_seg is not None and decoded_seg != seg:
                            hit = _pick_highest_priority_decoded_match(
                                decoded_seg,
                                matchers,
                                excludes,
                                placeholder_regexes,
                            )
                            if hit is not None:
                                candidates.append(
                                    _CandidateMatch(
                                        at=s_idx,
                                        length=e_idx - s_idx,
                                        kind=hit[0],
                                        priority=hit[1],
                                    )
                                )
                if slash_idx < 0:
                    break
                seg_start = slash_idx + 1

    return candidates


def _render_placeholder(template: str, kind: str) -> str:
    return template.replace("<kind>", kind)


def redact_secrets(text: str, opts: SecretOptions | None = None) -> RedactResult:
    """Redact configured credential formats and return text plus value-free cuts.

    Args:
        text: Input text to inspect and redact.
        opts: Optional secret kinds, custom patterns, exclusions, and placeholder.

    Returns:
        Frozen `RedactResult` carrying redacted `text` and original code-point `cuts`.
    """
    if not isinstance(text, str):
        raise TypeError(f"Expected str for redact_secrets, got {type(text).__name__}")
    if opts is not None and not isinstance(opts, SecretOptions):
        raise TypeError(f"Expected SecretOptions for opts, got {type(opts).__name__}")

    effective = opts if opts is not None else SecretOptions()
    placeholder = effective.placeholder
    if not isinstance(placeholder, str):
        raise TypeError("Expected str for placeholder")

    max_len = effective.max_encoded_token_len
    if isinstance(max_len, bool) or not isinstance(max_len, int) or max_len < 0:
        raise ValueError(f"Expected non-negative int for max_encoded_token_len, got {max_len!r}")

    active_kinds = _resolve_active_kinds(effective.kinds)
    extra_matchers = _compile_extra_patterns(effective.extra_patterns)
    excludes = _compile_exclude_patterns(effective.exclude_patterns)

    matchers: list[_CompiledMatcher] = [_BUILTIN_MATCHER_BY_KIND[k] for k in active_kinds]
    matchers.extend(extra_matchers)

    kind_names = [*CANONICAL_SECRET_KINDS, *(em.kind for em in extra_matchers)]
    placeholder_regexes = _build_placeholder_regexes(placeholder, kind_names)

    if not text or not matchers:
        return RedactResult(text=text, cuts=())

    placeholder_spans = _collect_placeholder_spans(text, placeholder_regexes)

    plain_candidates = _scan_plain_matches(
        text, matchers, excludes, placeholder_spans, placeholder_regexes
    )
    encoded_candidates = _scan_encoded_candidates(
        text,
        matchers,
        excludes,
        placeholder_spans,
        placeholder_regexes,
        max_len,
    )

    all_candidates = plain_candidates + encoded_candidates
    if not all_candidates:
        return RedactResult(text=text, cuts=())

    # Deterministic leftmost-longest resolution: (at ASC, len DESC, priority ASC, kind ASC)
    # Nested spans are dropped; partial overlaps extending past the active end merge
    # transitively (adopting higher-priority kind) so active secret tails never leak.
    all_candidates.sort(key=lambda c: (c.at, -c.length, c.priority, c.kind))

    selected: list[_CandidateMatch] = []
    for cand in all_candidates:
        if not selected or cand.at >= selected[-1].at + selected[-1].length:
            selected.append(
                _CandidateMatch(
                    at=cand.at,
                    length=cand.length,
                    kind=cand.kind,
                    priority=cand.priority,
                )
            )
        else:
            prev = selected[-1]
            prev_end = prev.at + prev.length
            cand_end = cand.at + cand.length
            if cand_end > prev_end:
                prev.length = cand_end - prev.at
                if cand.priority < prev.priority or (
                    cand.priority == prev.priority and cand.kind < prev.kind
                ):
                    prev.kind = cand.kind
                    prev.priority = cand.priority

    out_parts: list[str] = []
    cuts: list[SecretCut] = []
    last = 0
    for cut in selected:
        out_parts.append(text[last : cut.at])
        out_parts.append(_render_placeholder(placeholder, cut.kind))
        last = cut.at + cut.length
        cuts.append(SecretCut(kind=cut.kind, at=cut.at, len=cut.length))
    out_parts.append(text[last:])

    return RedactResult(text="".join(out_parts), cuts=tuple(cuts))


_JSON_CTRL_ESCAPES: dict[int, str] = {
    0x08: "\\b",
    0x09: "\\t",
    0x0A: "\\n",
    0x0C: "\\f",
    0x0D: "\\r",
    0x22: '\\"',
    0x5C: "\\\\",
}

_HTML_ESCAPE_SET = frozenset({0x2B, 0x3C, 0x3E, 0x26, 0x27, 0x60})


def _has_lone_surrogate(text: str) -> bool:
    return any(0xD800 <= ord(ch) <= 0xDFFF for ch in text)


def _json_escape_body(text: str) -> str:
    parts: list[str] = []
    for ch in text:
        code = ord(ch)
        esc = _JSON_CTRL_ESCAPES.get(code)
        if esc is not None:
            parts.append(esc)
        elif code < 0x20:
            parts.append(f"\\u00{code:02x}")
        elif 0xD800 <= code <= 0xDFFF:
            parts.append(f"\\u{code:04x}")
        else:
            parts.append(ch)
    return "".join(parts)


def _to_utf16_units(text: str) -> list[int]:
    units: list[int] = []
    for ch in text:
        cp = ord(ch)
        if cp <= 0xFFFF:
            units.append(cp)
        else:
            adj = cp - 0x10000
            units.append(0xD800 + (adj >> 10))
            units.append(0xDC00 + (adj & 0x3FF))
    return units


def _is_non_ascii_alnum(cu: int) -> bool:
    return not ((0x30 <= cu <= 0x39) or (0x41 <= cu <= 0x5A) or (0x61 <= cu <= 0x7A))


def _u_escape_match(text: str, predicate: Callable[[int], bool], *, upper: bool) -> str:
    parts: list[str] = []
    for ch in text:
        cp = ord(ch)
        if cp <= 0xFFFF:
            if predicate(cp):
                fmt = f"\\u{cp:04X}" if upper else f"\\u{cp:04x}"
                parts.append(fmt)
            else:
                parts.append(ch)
        else:
            adj = cp - 0x10000
            hi = 0xD800 + (adj >> 10)
            lo = 0xDC00 + (adj & 0x3FF)
            if predicate(hi) or predicate(lo):
                fmt = f"\\u{hi:04X}\\u{lo:04X}" if upper else f"\\u{hi:04x}\\u{lo:04x}"
                parts.append(fmt)
            else:
                parts.append(ch)
    return "".join(parts)


def _utf16_sort_key(text: str) -> tuple[int, list[int]]:
    return (-len(text), _to_utf16_units(text))


def encode_variants(known_secret: str) -> tuple[str, ...]:
    """Generate known-value encoding variants for secrets of length `>= 8` code points.

    Doubles backslashes at most once (`O(n)`) and returns a frozen deduplicated
    tuple sorted deterministically by `(code_point_len DESC, utf16 ASC)`.

    Args:
        known_secret: Known secret string to expand.

    Returns:
        Tuple of variants (`()` when shorter than 8 code points).
    """
    if not isinstance(known_secret, str):
        raise TypeError(f"Expected str for encode_variants, got {type(known_secret).__name__}")
    if len(known_secret) < _MIN_VARIANT_CODE_POINTS:
        return ()

    variants: set[str] = {known_secret}

    json_body = _json_escape_body(known_secret)
    variants.add(json_body)
    variants.add(json_body.replace("/", "\\/"))

    if not _has_lone_surrogate(known_secret):
        pct = url_quote(known_secret, safe="-_.!~*'()")
        variants.add(pct)
        variants.add(re.sub(r"%[0-9A-F]{2}", lambda m: m.group(0).lower(), pct))

        b64 = base64.b64encode(known_secret.encode("utf-8")).decode("ascii")
        variants.add(b64)
        variants.add(b64.replace("+", "-").replace("/", "_").rstrip("="))
        variants.add(b64.rstrip("="))
        secret_bytes = known_secret.encode("utf-8")
        for k in range(3):
            enc = base64.b64encode(b"\x00" * k + secret_bytes).decode("ascii").rstrip("=")
            head = (0, 2, 3)[k]
            tail = (4 * (k + len(secret_bytes))) // 3
            aligned = enc[head:tail]
            variants.add(aligned)
            variants.add(aligned.replace("+", "-").replace("/", "_"))

    for upper in (False, True):
        out_chars: list[str] = []
        for unit in _to_utf16_units(json_body):
            if unit > 0x7F:
                out_chars.append(f"\\u{unit:04X}" if upper else f"\\u{unit:04x}")
            else:
                out_chars.append(chr(unit))
        variants.add("".join(out_chars))

    # \u00XX escapes (all non-alnum, HTML-safe subset, slash-only) in both hex cases
    variants.add(_u_escape_match(known_secret, _is_non_ascii_alnum, upper=False))
    variants.add(_u_escape_match(known_secret, _is_non_ascii_alnum, upper=True))
    variants.add(_u_escape_match(known_secret, lambda cu: cu in _HTML_ESCAPE_SET, upper=False))
    variants.add(_u_escape_match(known_secret, lambda cu: cu in _HTML_ESCAPE_SET, upper=True))
    variants.add(known_secret.replace("/", "\\u002f"))
    variants.add(known_secret.replace("/", "\\u002F"))

    # Single-pass backslash doubling (O(n), never exponential)
    for form in list(variants):
        if "\\" in form:
            variants.add(form.replace("\\", "\\\\"))

    filtered = [v for v in variants if len(v) >= _MIN_VARIANT_CODE_POINTS]
    filtered.sort(key=_utf16_sort_key)
    return tuple(filtered)


__all__ = [
    "CANONICAL_SECRET_KINDS",
    "ExtraSecretPattern",
    "RedactResult",
    "SecretCut",
    "SecretKind",
    "SecretKindAlias",
    "SecretKindOrAlias",
    "SecretOptions",
    "encode_variants",
    "redact_secrets",
]
