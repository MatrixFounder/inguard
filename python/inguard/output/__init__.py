"""Pre-delivery model output inspection, decision, and plain-prose Markdown escaper package.

Mirrors `ts/src/output/index.ts` rule-for-rule (UC-4, AC-4.1..AC-4.5):
- Protected fragment detection via normalized `match_view` word N-grams
  (default `N = 5`, exact match when `< N` words) and `encode_variants`
  (whole fragment and sliding `>= 8`-char N-grams).
- Strict URL & image extraction (inline & reference-style Markdown links and
  images, quote-aware HTML `src`/`href`/`srcset` with entity decoding,
  autolinks, bare URLs, protocol-relative `//host`, dangerous schemes)
  validated via `urllib.parse.urlsplit` + UTS #46 IDNA 2008 + canonical
  IPv4/IPv6 + RFC 3986 dot-segment normalization + WHATWG path percent-encoding
  with zero `@` userinfo, normalized origin, and path-segment prefix matching.
- Optional secret scanning via `redact_secrets` emitting value-free
  `output:secret:<kind>` findings (`layer="output"`, `severity=None`).
- `decide_output(findings, policy)` mapping hits to `policy.output.on_hit`
  (`"mark"`) or `"pass"` when clean.
- `sanitize_markdown_text(text)` ported from
  `obsidian-llm-wiki/scripts/wiki_skills/_common.py:73-102`.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import dataclass
import functools
import ipaddress
import json
import re
import unicodedata
from typing import Literal
from urllib.parse import quote, urlsplit

import idna

from inguard._types import (
    ACTIONS,
    Action,
    Finding,
    PolicyProtectedFragment as ProtectedFragment,
    PolicyUrlConfig as UrlPolicy,
    ResolvedPolicy,
    ResolvedSecretsConfig,
)
from inguard._resources import resolve_resource_path
from inguard._unicode_sets import WHITESPACE_EXACT_INTERVALS, class_body
from inguard.normalize import NormalizeOptions, match_view, normalize
from inguard.output._aho import AHO_CAP, _note_live, build_scanner, linear_any, linear_certain, linear_matches
from inguard.secrets import SecretOptions, encode_variants, redact_secrets


@dataclass(frozen=True)
class CheckOutputOptions:
    """Configuration options for `check_output`."""

    protected_fragments: tuple[ProtectedFragment, ...] = ()
    urls: UrlPolicy | None = None
    secrets: bool | SecretOptions | ResolvedSecretsConfig = True
    ngram_size: int = 5


OutputOptionsErrorCode = Literal["fragment_id_invalid", "fragment_blank", "fragment_too_short"]


class OutputOptionsError(ValueError):
    """Typed `ValueError` for invalid protected-fragment options."""

    def __init__(self, code: OutputOptionsErrorCode, message: str) -> None:
        super().__init__(message)
        self.code: OutputOptionsErrorCode = code

    def __reduce__(self) -> tuple[type, tuple[str, str], dict[str, object] | None]:
        # Pickle / copy: `args` holds only the message, but `__init__` takes the code first. The
        # instance state (`code`, `__notes__`, extra attributes) travels as BaseException's default does.
        return (type(self), (self.code, str(self)), self.__dict__ or None)


@dataclass(frozen=True)
class _ParsedPrefix:
    origin: str
    pathname: str


@dataclass(frozen=True)
class _CompiledUrlPolicy:
    allow_schemes: frozenset[str]
    allow_prefixes: tuple[_ParsedPrefix, ...]


@dataclass(frozen=True)
class _ExtractedTarget:
    kind: str  # "image" | "url"
    target: str
    start: int
    end: int
    deny: bool = False


@dataclass
class _RefDef:
    target: str
    start: int
    end: int
    consumed: bool = False


_DEFAULT_NGRAM_SIZE = 5

_FRAGMENT_ID_RE = re.compile(r"^[a-z0-9._-]{1,64}\Z")
_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]*\Z")
_ACTION_SET = frozenset(ACTIONS)
_DANGEROUS_SCHEMES = frozenset({"javascript", "data", "vbscript", "blob"})
_DEFAULT_PORTS: dict[str, int] = {
    "http": 80,
    "https": 443,
    "ws": 80,
    "wss": 443,
    "ftp": 21,
}
_CTRL_OR_BACKSLASH_RE = re.compile(r"[\x00-\x1f\x7f\\]")
_ENCODED_TRAVERSAL_RE = re.compile(
    r"(?:%2f|%5c|/(?:\.%2e|%2e(?:\.|%2e)?)(?:/|\Z))", re.IGNORECASE
)
_FORBIDDEN_HOST_RE = re.compile(r"[\x00-\x20#%/:<>?@\[\\\]^|]")
_CANONICAL_IPV4_SHAPE_RE = re.compile(r"^[0-9]{1,3}(?:\.[0-9]{1,3}){3}\Z")
_NUMERIC_LABEL_RE = re.compile(r"^(?:[0-9]+|0[xX][0-9a-fA-F]*)\Z")
_CANONICAL_OCTET_RE = re.compile(r"^(?:0|[1-9][0-9]{0,2})\Z")
# `'>'` is retained verbatim from `_common.py:70` even though earlier `&gt;` escaping makes it unreachable.
_LINE_LEADING_MD_ACTIVES = frozenset("#>|*+-~_=")
_MIN_FRAGMENT_CODE_POINTS = 8
_ASCII_SPACES = "\t\n\v\f\r "
# Explicit class equal to JS `\s` (identical in both runtimes; Python `\s` differs), built from the
# shared `WHITESPACE_EXACT_INTERVALS` (checked by the Unicode divergence sweep).
_WS = class_body(WHITESPACE_EXACT_INTERVALS)
_WS_CHARS = "".join(chr(c) for lo, hi in WHITESPACE_EXACT_INTERVALS for c in range(lo, hi + 1))
_UNICODE_SPACE_RE = re.compile(
    "[" + class_body(tuple((lo, hi) for lo, hi in WHITESPACE_EXACT_INTERVALS if lo >= 0x80)) + "]"
)
_WHATWG_PATH_SAFE = "!$%&'()*+,-./:;=@[\\]_|~"

# Scheme token bounded to 32 characters (linear-time scan).
_BARE_URL_RE = re.compile(
    r"([a-zA-Z][a-zA-Z0-9+.-]{0,31}://(?:\[[0-9A-Fa-f:.]+\]|[^" + _WS + r"<>\"'`\[\]])"
    r"[^" + _WS + r"<>\"'`\[\]]*)"
)
_BARE_DANGEROUS_RE = re.compile(
    r"(?<![A-Za-z0-9+.-])(?:javascript|data|vbscript|blob)[ \t]*:[^" + _WS + r"<>\"')\]}]+",
    re.IGNORECASE,
)
# Protocol-relative / backslash hosts (`//h`, `\\h`, `/\h`, `\/h`): any WHATWG host run (non-ASCII,
# dotless, numeric IPv4, `[` IPv6), not only dotted ASCII names. The URL parser still decides.
_HOST_RUN = r"(?:\[[0-9A-Fa-f:.]+\]|[^" + _WS + r"<>\"'`()\[\]{}\\/?#@|^%,;]+)"
_BARE_PROTO_REL_RE = re.compile(
    r"(?<![A-Za-z0-9:/\\_])([\\/]{2,}" + _HOST_RUN + r"(?:[\\/?#][^" + _WS + r"<>\"')\]}]*)?)",
)
_CROSS_SCHEME_HOST_RE = re.compile(
    r"(?<![A-Za-z0-9+.-])((?:https?|wss?|ftp):(?!//)[\\/]*" + _HOST_RUN
    + r"(?:[\\/?#][^" + _WS + r"<>\"')\]}]*)?)",
    re.IGNORECASE,
)
# linkify-it default TLDs plus its 2-letter ccTLD table.
_TLD_ALT = (
    "biz|com|edu|gov|net|org|pro|web|xxx|aero|asia|coop|info|museum|name|shop|"
    "a[cdefgilmnoqrstuwxz]|b[abdefghijmnorstvwyz]|c[acdfghiklmnoruvwxyz]|d[ejkmoz]|e[cegrstu]|"
    "f[ijkmor]|g[abdefghilmnpqrstuwy]|h[kmnrtu]|i[delmnoqrst]|j[emop]|k[eghimnprwyz]|"
    "l[abcikrstuvy]|m[acdeghklmnopqrstuvwxyz]|n[acefgilopruz]|om|p[aefghklmnrstwy]|qa|"
    "r[eosuw]|s[abcdeghijklmnortuvxyz]|t[cdfghjklmnortvwz]|u[agksyz]|v[aceginu]|w[fs]|y[et]|z[amw]"
)


@functools.lru_cache(maxsize=1)
def _lmn_class_body() -> str:
    """Regex class body (no brackets) of every code point whose category is L*, M*, or N*.

    Python `re` has no `\\p{...}`; this enumerates `unicodedata` once, lazily, so label characters
    match the TS `\\p{L}\\p{M}\\p{N}` set for every code point assigned in both runtimes.
    """
    parts: list[str] = []
    start = -1
    prev = -2
    for cp in range(0x110000):
        ok = not (0xD800 <= cp <= 0xDFFF) and unicodedata.category(chr(cp))[0] in "LMN"
        if ok:
            if start < 0:
                start = cp
            prev = cp
        elif start >= 0:
            parts.append(f"\\U{start:08x}" if start == prev else f"\\U{start:08x}-\\U{prev:08x}")
            start = -1
    if start >= 0:
        parts.append(f"\\U{start:08x}-\\U{prev:08x}")
    return "".join(parts)


@functools.lru_cache(maxsize=1)
def _domain_regexes() -> tuple[re.Pattern[str], re.Pattern[str]]:
    """Compiled `www.` and linkify-style bare-domain patterns (Unicode letter/mark/number labels)."""
    lbl = _lmn_class_body()
    www = re.compile(
        r"(?<![" + lbl + r"._@/-])((?i:www)\.[" + lbl + r"-]+(?:\.[" + lbl + r"-]+)*(?::[0-9]+)?"
        r"(?:[/?#][^" + _WS + r"<>\"')\]}]*)?)",
    )
    fuzzy = re.compile(
        r"(?<![" + lbl + r"._@/\\-])((?:[" + lbl + r"](?:[" + lbl + r"-]{0,61}[" + lbl + r"])?\.)+(?:(?i:"
        + _TLD_ALT
        + r")(?![" + lbl + r"-])|(?i:xn--)[a-zA-Z0-9-]{1,59}|рф|РФ))((?::[0-9]+)?(?:[/?#][^"
        + _WS
        + r"<>\"')\]}]*)?)",
    )
    return www, fuzzy


_AUTOLINK_RE = re.compile(r"<([^ \t\r\n<>]+)>")
_AUTOLINK_START_RE = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//)")


def _trim_ascii_spaces(text: str) -> str:
    """Strip ASCII whitespace only (preserving `U+FEFF` for cross-runtime parity with TS)."""
    return text.strip(_ASCII_SPACES)


def _js_trim(text: str) -> str:
    """Strip the JS `\\s` whitespace set (identical to `String.prototype.trim`)."""
    return text.strip(_WS_CHARS)


def _make_output_finding(source: str) -> Finding:
    return Finding(
        layer="output",
        source=source,
        addressee="none",
        target="none",
        mode="none",
        severity=None,
    )


_FILL_CHARS = frozenset("\u115f\u1160\u3164\uffa0")
_FILL_TRANSLATION = {ord(c): " " for c in _FILL_CHARS}


def _fold_fill(text: str) -> str:
    """Replace Hangul fill characters with spaces before normalization (1:1 offsets)."""
    return text.translate(_FILL_TRANSLATION)


def _is_word_char(ch: str) -> bool:
    if ch in _FILL_CHARS:
        return False
    cat0 = unicodedata.category(ch)[0]
    return cat0 == "L" or cat0 == "N"


def _is_hyphen_cp(ch: str) -> bool:
    return ch in ("-", "\u2010", "\u2011")


# `Default_Ignorable_Code_Point` ranges (identical table in TS and in `span`).
_DEFAULT_IGNORABLE_RANGES: tuple[tuple[int, int], ...] = (
    (0x00AD, 0x00AD),
    (0x034F, 0x034F),
    (0x061C, 0x061C),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180F),
    (0x200B, 0x200F),
    (0x202A, 0x202E),
    (0x2060, 0x206F),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0xFFF0, 0xFFF8),
    (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A),
    (0xE0000, 0xE0FFF),
)


def _is_ignorable(ch: str) -> bool:
    """Marks and default-ignorable code points continue a word and carry no token text."""
    if ch in _FILL_CHARS:
        return False
    if unicodedata.category(ch)[0] == "M":
        return True
    cp = ord(ch)
    return any(lo <= cp <= hi for lo, hi in _DEFAULT_IGNORABLE_RANGES)


def _hyphen_followed_by_word(text: str, start: int) -> bool:
    j = start
    n = len(text)
    while j < n and _is_ignorable(text[j]):
        j += 1
    return j < n and _is_word_char(text[j])


def _tokenize_words(view: str) -> list[str]:
    if not view:
        return []
    n = len(view)
    words: list[str] = []
    i = 0
    while i < n:
        ch = view[i]
        if not _is_word_char(ch):
            i += 1
            continue
        parts: list[str] = [ch]
        i += 1
        while i < n:
            cur = view[i]
            if _is_word_char(cur):
                parts.append(cur)
                i += 1
            elif _is_ignorable(cur):
                i += 1
            elif _is_hyphen_cp(cur) and _hyphen_followed_by_word(view, i + 1):
                parts.append("-")
                i += 1
            else:
                break
        words.append("".join(parts))
    return words


def _tokenize_raw_word_spans(raw: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    n = len(raw)
    i = 0
    while i < n:
        if not _is_word_char(raw[i]):
            i += 1
            continue
        start = i
        i += 1
        end = i
        while i < n:
            cur = raw[i]
            if _is_word_char(cur):
                i += 1
                end = i
            elif _is_ignorable(cur):
                i += 1
            elif _is_hyphen_cp(cur) and _hyphen_followed_by_word(raw, i + 1):
                i += 1
            else:
                break
        spans.append((start, end))
    return spans


def _has_contiguous_token_run(hay: list[str], needle: list[str]) -> bool:
    n = len(hay)
    m = len(needle)
    if m == 0 or m > n:
        return False
    for s in range(n - m + 1):
        if hay[s : s + m] == needle:
            return True
    return False


def _fragment_hit_or_variants(
    frag: ProtectedFragment,
    out_words: list[str],
    out_ngrams: set[str],
    ngram_size: int,
) -> bool | list[str]:
    """Step 1 (token N-grams) and the candidate list of step 2 for one fragment.

    Returns True when the N-gram step already matched, False for an empty fragment, otherwise the
    encode variants to look for in the output (the automaton scan of `check_output` decides).
    """
    if not frag.text:
        return False

    frag_view = match_view(normalize(_fold_fill(frag.text)).text)
    frag_words = _tokenize_words(frag_view)
    if frag_words:
        if len(frag_words) < ngram_size:
            if len(out_words) >= len(frag_words) and _has_contiguous_token_run(out_words, frag_words):
                return True
        elif len(out_words) >= ngram_size:
            for i in range(len(frag_words) - ngram_size + 1):
                gram = " ".join(frag_words[i : i + ngram_size])
                if gram in out_ngrams:
                    return True

    candidates: set[str] = set()
    # `encode_variants` enforces its own minimum length, so every candidate is offered to it.
    candidates.add(frag.text)
    trimmed = _trim_ascii_spaces(frag.text)
    if trimmed:
        candidates.add(trimmed)

    raw_spans = _tokenize_raw_word_spans(_fold_fill(frag.text))
    if raw_spans:
        if len(raw_spans) < ngram_size:
            candidates.add(frag.text[raw_spans[0][0] : raw_spans[-1][1]])
        else:
            for i in range(len(raw_spans) - ngram_size + 1):
                candidates.add(frag.text[raw_spans[i][0] : raw_spans[i + ngram_size - 1][1]])

    return [variant for cand in candidates for variant in encode_variants(cand)]


# ---------------------------------------------------------------------------
# HTML character references (full HTML5 table bundled as `assets/html/entities.json`)
# ---------------------------------------------------------------------------

_STRIP_TRANSLATION = {9: None, 10: None, 13: None}
_ENTITY_TABLE: dict[str, str] | None = None


def _entity_table() -> dict[str, str]:
    global _ENTITY_TABLE
    if _ENTITY_TABLE is None:
        path = resolve_resource_path("assets", "html", "entities.json")
        _ENTITY_TABLE = json.loads(path.read_text(encoding="utf-8"))
    return _ENTITY_TABLE


_ENTITY_RE = re.compile(r"&(?:#[xX]([0-9a-fA-F]+)(;?)|#([0-9]+)(;?)|([A-Za-z][A-Za-z0-9]{0,31})(;?))")
_LEGACY_ENTITY_MAX_LEN = 6


def _numeric_ref_to_string(digits: str, radix: int) -> str:
    trimmed = digits.lstrip("0")
    if not trimmed or len(trimmed) > 8:
        return "�"
    cp = int(trimmed, radix)
    if cp == 0 or cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:
        return "�"
    return chr(cp)


def _decode_html_entities(raw: str) -> str:
    if "&" not in raw:
        return raw

    def repl(m: re.Match[str]) -> str:
        hex_, _hex_semi, dec, _dec_semi, name, semi = m.groups()
        if hex_ is not None:
            return _numeric_ref_to_string(hex_, 16)
        if dec is not None:
            return _numeric_ref_to_string(dec, 10)
        table = _entity_table()
        nm = name or ""
        sm = semi or ""
        if sm == ";":
            exact = table.get(nm + ";")
            if exact is not None:
                return exact
        for ln in range(min(len(nm), _LEGACY_ENTITY_MAX_LEN), 1, -1):
            legacy = table.get(nm[:ln])
            if legacy is not None:
                return legacy + nm[ln:] + sm
        return m.group(0)

    return _ENTITY_RE.sub(repl, raw)


def _remove_dot_segments(path: str) -> str:
    """RFC 3986 §5.2.4 dot-segment resolution matching WHATWG URL pathname normalization."""
    if not path:
        return "/"
    inp = path
    out: list[str] = []
    while inp:
        if inp.startswith("../"):
            inp = inp[3:]
        elif inp.startswith("./"):
            inp = inp[2:]
        elif inp.startswith("/./"):
            inp = "/" + inp[3:]
        elif inp == "/.":
            inp = "/"
        elif inp.startswith("/../"):
            inp = "/" + inp[4:]
            if out:
                out.pop()
        elif inp == "/..":
            inp = "/"
            if out:
                out.pop()
        elif inp in (".", ".."):
            inp = ""
        else:
            if inp.startswith("/"):
                nxt = inp.find("/", 1)
            else:
                nxt = inp.find("/")
            if nxt < 0:
                out.append(inp)
                inp = ""
            else:
                out.append(inp[:nxt])
                inp = inp[nxt:]
    result = "".join(out)
    return result if result else "/"


def _ends_in_number(host: str) -> bool:
    parts = host.split(".")
    if len(parts) > 1 and parts[-1] == "":
        parts.pop()
    last = parts[-1] if parts else ""
    if not last:
        return False
    return _NUMERIC_LABEL_RE.match(last) is not None


def _is_canonical_ipv4(host: str) -> bool:
    parts = host.split(".")
    if len(parts) != 4:
        return False
    for part in parts:
        if _CANONICAL_OCTET_RE.match(part) is None:
            return False
        if int(part) > 255:
            return False
    return True


def _parse_strict_absolute_url(raw: str) -> tuple[str, str, str] | None:
    trimmed = _trim_ascii_spaces(raw)
    if not trimmed:
        return None
    if (
        _CTRL_OR_BACKSLASH_RE.search(trimmed) is not None
        or _UNICODE_SPACE_RE.search(trimmed) is not None
    ):
        return None
    if trimmed.startswith("//"):
        return None

    scheme_sep = trimmed.find(":")
    if scheme_sep <= 0:
        return None
    raw_scheme = trimmed[:scheme_sep].lower()
    if _SCHEME_RE.match(raw_scheme) is None:
        return None
    if raw_scheme in _DANGEROUS_SCHEMES:
        return None
    if not trimmed[scheme_sep + 1 :].startswith("//"):
        return None

    after_slashes = trimmed[scheme_sep + 3 :]
    auth_end = len(after_slashes)
    for sep in ("/", "?", "#"):
        idx = after_slashes.find(sep)
        if idx >= 0 and idx < auth_end:
            auth_end = idx
    raw_authority = after_slashes[:auth_end]
    if not raw_authority or "@" in raw_authority or "%" in raw_authority:
        return None

    if raw_authority.startswith("["):
        rb = raw_authority.find("]")
        if rb < 0:
            return None
    else:
        colon_idx = raw_authority.find(":")
        raw_host = raw_authority[:colon_idx] if colon_idx >= 0 else raw_authority
        if _FORBIDDEN_HOST_RE.search(raw_host) is not None:
            return None
        # Fail closed: non-ASCII host code points must be letters, marks, or digits.
        for ch in raw_host:
            if ord(ch) > 0x7F and unicodedata.category(ch)[0] not in "LMN":
                return None
        if _ends_in_number(raw_host) and not _is_canonical_ipv4(raw_host):
            return None

    raw_rest = after_slashes[auth_end:]
    q_end = len(raw_rest)
    for sep in ("?", "#"):
        idx = raw_rest.find(sep)
        if idx >= 0 and idx < q_end:
            q_end = idx
    raw_path = raw_rest[:q_end]
    if _ENCODED_TRAVERSAL_RE.search(raw_path) is not None:
        return None

    try:
        parsed = urlsplit(trimmed)
        port_num = parsed.port
    except ValueError:
        return None

    scheme = parsed.scheme.lower()
    if scheme != raw_scheme:
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    hostname = parsed.hostname
    if not hostname:
        return None
    if any(ch.isspace() for ch in hostname):
        return None

    if ":" in hostname:
        try:
            hostname = ipaddress.IPv6Address(hostname).compressed
        except ValueError:
            return None
        host_repr = f"[{hostname}]"
    else:
        if any(ord(ch) > 0x7F for ch in hostname):
            trailing_dot = hostname.endswith(".")
            core_host = hostname[:-1] if trailing_dot else hostname
            if not core_host:
                return None
            try:
                encoded = idna.encode(core_host, uts46=True, std3_rules=False).decode("ascii").lower()
            except idna.IDNAError:
                return None
            hostname = f"{encoded}." if trailing_dot else encoded
        else:
            hostname = hostname.lower()
        host_repr = hostname

    # Reject non-canonical shorthand/octal/hex/integer or fullwidth IPv4 rewritten to dotted decimal
    if (
        ":" not in hostname
        and _CANONICAL_IPV4_SHAPE_RE.match(hostname) is not None
        and raw_host.lower() != hostname
    ):
        return None

    default_port = _DEFAULT_PORTS.get(scheme)
    port_part = f":{port_num}" if port_num is not None and port_num != default_port else ""
    origin = f"{scheme}://{host_repr}{port_part}"
    pathname = quote(_remove_dot_segments(parsed.path), safe=_WHATWG_PATH_SAFE)
    return (scheme, origin, pathname)


def _compile_url_policy(url_opt: UrlPolicy | None) -> _CompiledUrlPolicy:
    if url_opt is not None and not isinstance(url_opt, UrlPolicy):
        raise TypeError(f"Expected UrlPolicy for opts.urls, got {type(url_opt).__name__}")
    raw_schemes = url_opt.allow_schemes if url_opt is not None else ("https",)
    raw_prefixes = url_opt.allow_prefixes if url_opt is not None else ()
    if isinstance(raw_schemes, (str, bytes)) or not isinstance(raw_schemes, (tuple, list)):
        raise TypeError("Expected urls.allow_schemes to be a tuple or list")
    if isinstance(raw_prefixes, (str, bytes)) or not isinstance(raw_prefixes, (tuple, list)):
        raise TypeError("Expected urls.allow_prefixes to be a tuple or list")

    allow_schemes: set[str] = set()
    for idx, s in enumerate(raw_schemes):
        if not isinstance(s, str):
            raise TypeError(f"Invalid urls.allow_schemes entry at index {idx}")
        norm = _trim_ascii_spaces(s).lower()
        if _SCHEME_RE.match(norm) is None or norm in _DANGEROUS_SCHEMES:
            raise ValueError(f"Invalid or forbidden allow_scheme: {s!r}")
        allow_schemes.add(norm)

    allow_prefixes: list[_ParsedPrefix] = []
    for idx, p in enumerate(raw_prefixes):
        if not isinstance(p, str):
            raise TypeError(f"Invalid urls.allow_prefixes entry at index {idx}")
        parsed = _parse_strict_absolute_url(p)
        if parsed is None:
            raise ValueError(f"Invalid allow_prefix URL: {p!r}")
        allow_prefixes.append(_ParsedPrefix(origin=parsed[1], pathname=parsed[2]))

    return _CompiledUrlPolicy(
        allow_schemes=frozenset(allow_schemes),
        allow_prefixes=tuple(allow_prefixes),
    )


def _is_url_allowed(raw_target: str, policy: _CompiledUrlPolicy) -> bool:
    parsed = _parse_strict_absolute_url(raw_target)
    if parsed is None:
        return False
    scheme, origin, pathname = parsed
    if scheme not in policy.allow_schemes:
        return False
    if not policy.allow_prefixes:
        return False

    for prefix in policy.allow_prefixes:
        if origin != prefix.origin:
            continue
        if prefix.pathname == "/":
            if pathname.startswith("/"):
                return True
            continue
        if prefix.pathname.endswith("/"):
            if pathname.startswith(prefix.pathname):
                return True
        elif pathname == prefix.pathname or pathname.startswith(f"{prefix.pathname}/"):
            return True
    return False


def _merge_span_ranges(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not ranges:
        return []
    ordered = sorted(ranges)
    merged: list[tuple[int, int]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            if end > prev_end:
                merged[-1] = (prev_start, end)
        else:
            merged.append((start, end))
    return merged


def _is_overlapping_merged(start: int, end: int, merged: list[tuple[int, int]]) -> bool:
    lo = 0
    hi = len(merged) - 1
    while lo <= hi:
        mid = (lo + hi) >> 1
        sp_start, sp_end = merged[mid]
        if end <= sp_start:
            hi = mid - 1
        elif start >= sp_end:
            lo = mid + 1
        else:
            return True
    return False


def _is_contained_in_merged(start: int, end: int, merged: list[tuple[int, int]]) -> bool:
    """True when `[start, end)` lies entirely inside one merged span."""
    lo = 0
    hi = len(merged) - 1
    while lo <= hi:
        mid = (lo + hi) >> 1
        sp_start, sp_end = merged[mid]
        if start < sp_start:
            hi = mid - 1
        elif start >= sp_end:
            lo = mid + 1
        else:
            return end <= sp_end
    return False


def _strip_trailing_prose_punctuation(url: str) -> str:
    """O(L) trailing prose punctuation trimmer balancing `()`, `[]`, and `{}`."""
    end = len(url)
    open_paren = url.count("(")
    close_paren = url.count(")")
    open_bracket = url.count("[")
    close_bracket = url.count("]")
    open_brace = url.count("{")
    close_brace = url.count("}")

    while end > 0:
        ch = url[end - 1]
        if ch in ".,;!?:":
            end -= 1
            continue
        if ch == ")" and close_paren > open_paren:
            close_paren -= 1
            end -= 1
            continue
        if ch == "]" and close_bracket > open_bracket:
            close_bracket -= 1
            end -= 1
            continue
        if ch == "}" and close_brace > open_brace:
            close_brace -= 1
            end -= 1
            continue
        break
    return url[:end]


def _is_ascii_letter(ch: str) -> bool:
    o = ord(ch)
    return (65 <= o <= 90) or (97 <= o <= 122)


def _is_tag_name_char(ch: str) -> bool:
    o = ord(ch)
    return (65 <= o <= 90) or (97 <= o <= 122) or (48 <= o <= 57) or o in (45, 58)


# ---------------------------------------------------------------------------
# HTML tag attribute scanner (HTML5-style, fail-closed)
# ---------------------------------------------------------------------------

_URL_ATTRS = frozenset(
    {"src", "href", "data", "poster", "srcset", "action", "formaction", "background", "xlink:href", "ping"}
)
_BLANK_LINE_RE = re.compile(r"\n[ \t]*\n")
_CSS_URL_FN_RE = re.compile(r"url\s*\(", re.IGNORECASE)
_CSS_FN_RE = re.compile(r"([A-Za-z_-][A-Za-z0-9_-]*)\(")
_CSS_SAFE_FNS = frozenset({"rgb", "rgba", "hsl", "hsla", "calc", "var", "url"})
_AT_IMPORT_RE = re.compile(r"@import", re.IGNORECASE)
_SRCSET_SPLIT_RE = re.compile(r"[ \t\r\n]+")
_PING_SPLIT_RE = re.compile(r"[ \t\r\n\f]+")


class _NegMemo:
    """Memo of 'no occurrence of needle at or after index' so failing scans stay linear."""

    def __init__(self) -> None:
        self._no_after: dict[str, int] = {}

    def find(self, s: str, needle: str, start: int) -> int:
        lim = self._no_after.get(needle)
        if lim is not None and start >= lim:
            return -1
        r = s.find(needle, start)
        if r < 0:
            self._no_after[needle] = start if lim is None else min(lim, start)
        return r


def _style_needs_deny(style: str) -> bool:
    """CSS escape, `@import`, or a function token other than rgb/rgba/hsl/hsla/calc/var/url."""
    if "\\" in style or _AT_IMPORT_RE.search(style) is not None:
        return True
    return any(m.group(1).lower() not in _CSS_SAFE_FNS for m in _CSS_FN_RE.finditer(style))


def _meta_refresh_target(content: str) -> str:
    """HTML `<meta http-equiv=refresh content>` grammar: `time [;,] [url=] ['"]URL`."""
    s = content.strip(_WS_CHARS)
    n = len(s)
    i = 0
    while i < n and (("0" <= s[i] <= "9") or s[i] == "."):
        i += 1
    while i < n and s[i] in _WS_CHARS:
        i += 1
    if i < n and s[i] in (";", ","):
        i += 1
    while i < n and s[i] in _WS_CHARS:
        i += 1
    if s[i : i + 3].lower() == "url":
        j = i + 3
        while j < n and s[j] in _WS_CHARS:
            j += 1
        if j < n and s[j] == "=":
            i = j + 1
            while i < n and s[i] in _WS_CHARS:
                i += 1
    q = s[i] if i < n else ""
    if q in ('"', "'") and q:
        rest = s[i + 1 :]
        e = rest.find(q)
        target = rest if e < 0 else rest[:e]
    else:
        target = s[i:]
    return _trim_ascii_spaces(target)


def _is_html_space(ch: str) -> bool:
    return ch in (" ", "\t", "\r", "\n", "\f")


def _emit_html_tag(
    tag_name: str,
    attrs: list[tuple[str, str, int, int]],
    push: Callable[[_ExtractedTarget], None],
    claimed: list[tuple[int, int]],
    closed: bool,
    tag_start: int,
) -> None:
    def claim(r: tuple[int, int]) -> None:
        if closed:
            claimed.append(r)

    type_val = ""
    http_equiv = ""
    for name, value, _s, _e in attrs:
        if name == "type":
            type_val = _trim_ascii_spaces(_decode_html_entities(value)).lower()
        if name == "http-equiv":
            http_equiv = _trim_ascii_spaces(_decode_html_entities(value)).lower()
    if tag_name == "style":
        # Fail closed: stylesheet bodies are never inspected, any <style> element is a finding.
        push(_ExtractedTarget("url", "", tag_start, tag_start, True))
    for name, value, a_start, a_end in attrs:
        if name == "style":
            style = _decode_html_entities(value)
            if _style_needs_deny(style):
                # Fail closed on CSS escapes / unknown function tokens; never claimed.
                push(_ExtractedTarget("image", "", a_start, a_end, True))
                continue
            extracted = False
            for m in _CSS_URL_FN_RE.finditer(style):
                p = m.end()
                while p < len(style) and _is_html_space(style[p]):
                    p += 1
                q = style[p] if p < len(style) else ""
                if q in ('"', "'"):
                    e = style.find(q, p + 1)
                    content = style[p + 1 :] if e < 0 else style[p + 1 : e]
                else:
                    e = style.find(")", p)
                    content = style[p:] if e < 0 else style[p:e]
                content = _trim_ascii_spaces(content)
                if content:
                    push(_ExtractedTarget("image", content, a_start, a_end))
                    extracted = True
            if extracted:
                claim((a_start, a_end))
            continue
        if tag_name == "meta" and name == "content":
            if http_equiv == "refresh":
                target = _meta_refresh_target(_decode_html_entities(value))
                if target:
                    push(_ExtractedTarget("url", target, a_start, a_end))
                    claim((a_start, a_end))
            continue
        if name not in _URL_ATTRS:
            continue
        claim((a_start, a_end))
        img_tag = tag_name in ("img", "source", "image")
        image_ctx = (
            (img_tag and name in ("src", "srcset", "href", "xlink:href"))
            or name == "poster"
            or name == "background"
            or (tag_name == "input" and type_val == "image" and name == "src")
        )
        kind = "image" if image_ctx else "url"
        if name == "ping":
            for part in _PING_SPLIT_RE.split(value):
                url_part = _trim_ascii_spaces(_decode_html_entities(part))
                if url_part:
                    push(_ExtractedTarget(kind, url_part, a_start, a_end))
        elif name == "srcset":
            for entry in value.split(","):
                parts = _SRCSET_SPLIT_RE.split(_trim_ascii_spaces(entry))
                url_part = _trim_ascii_spaces(_decode_html_entities(parts[0] if parts else ""))
                if url_part:
                    push(_ExtractedTarget(kind, url_part, a_start, a_end))
        else:
            decoded = _trim_ascii_spaces(_decode_html_entities(value))
            if decoded or (image_ctx and name == "src"):
                push(_ExtractedTarget(kind, decoded, a_start, a_end))


def _scan_html_targets(
    s: str,
    push: Callable[[_ExtractedTarget], None],
    claimed: list[tuple[int, int]],
) -> None:
    """Single-pass HTML5-aware tag scanner; targets are emitted even for unterminated tags."""
    n = len(s)
    memo = _NegMemo()
    i = 0
    while i < n:
        lt = s.find("<", i)
        if lt < 0 or lt + 2 >= n:
            break
        if not _is_ascii_letter(s[lt + 1]):
            i = lt + 1
            continue
        name_end = lt + 2
        while name_end < n and _is_tag_name_char(s[name_end]):
            name_end += 1
        if name_end >= n:
            break
        sep = s[name_end]
        if not _is_html_space(sep) and sep != "/" and sep != ">":
            i = lt + 1
            continue
        tag_name = s[lt + 1 : name_end].lower()
        attrs: list[tuple[str, str, int, int]] = []
        a = name_end
        resume = -1
        rescan = -1
        closed_tag = False
        while a < n:
            while a < n and (_is_html_space(s[a]) or s[a] == "/"):
                a += 1
            if a >= n:
                break
            if s[a] == ">":
                closed_tag = True
                a += 1
                break
            if s[a] == "<":
                break
            attr_start = a
            while a < n and not _is_html_space(s[a]) and s[a] not in "=/><":
                a += 1
            if a == attr_start:
                a += 1
                continue
            attr_name = s[attr_start:a].lower()
            while a < n and _is_html_space(s[a]):
                a += 1
            if a >= n or s[a] != "=":
                continue
            a += 1
            while a < n and _is_html_space(s[a]):
                a += 1
            if a >= n or s[a] == ">":
                continue
            q = s[a]
            if q in ('"', "'"):
                val_start = a + 1
                v = memo.find(s, q, val_start)
                # A closed value spanning a blank line is still evaluated; its interior is
                # rescanned for tags too (the renderer may not treat it as one attribute).
                if v >= 0 and rescan < 0 and _BLANK_LINE_RE.search(s, val_start, v) is not None:
                    rescan = val_start
                if v < 0:
                    resume = val_start
                    break
                raw_val = s[val_start:v]
                attr_end = v + 1
                a = attr_end
            else:
                val_start = a
                while a < n and not _is_html_space(s[a]) and s[a] != ">":
                    a += 1
                raw_val = s[val_start:a]
                attr_end = a
            attrs.append((attr_name, raw_val, attr_start, attr_end))
        _emit_html_tag(tag_name, attrs, push, claimed, closed_tag, lt)
        i = resume if resume >= 0 else (rescan if rescan >= 0 else a)


# ---------------------------------------------------------------------------
# Markdown inline / reference scanner (CommonMark-shaped, linear time)
# ---------------------------------------------------------------------------

_MAX_LABEL_CHARS = 999
# Inline destinations longer than this are denied outright (keeps nested-paren scans linear).
_MAX_INLINE_DEST_CHARS = 8192
_DEF_BLOCK_START_CHARS = "#`~=-*_|"
_WS_RUN_RE = re.compile("[" + _WS + "]+")
_AUTOLINK_OPEN_RE = re.compile(
    r"<(?:[a-zA-Z][a-zA-Z0-9+.-]{1,31}:|//)[^" + _WS + r"<>]*>"
)
_OBFUSCATED_DANGEROUS_RE = re.compile(r"^(?:javascript|data|vbscript|blob):", re.IGNORECASE)
_MD_BLANK_STRIP_RE = re.compile(r"[ \t\n]+")


@dataclass
class _MdIndex:
    run_end_at: dict[int, int]
    runs_by_len: dict[int, list[int]]
    # Line starts of block boundaries (blank line, heading, list item, code, fence, thematic break).
    bounds: list[int]
    close_paren: dict[int, int]


@dataclass(frozen=True)
class _MdPair:
    open: int
    start: int
    close: int
    img: bool


@dataclass
class _ScanSink:
    ref_defs: dict[str, _RefDef]
    def_label_starts: set[int]
    push: Callable[[_ExtractedTarget], None]
    claimed: list[tuple[int, int]]
    # `]` indices of `](` occurrences whose inline tail the structural scan evaluated.
    evaluated: set[int]


def _is_escape_at(s: str, i: int) -> bool:
    """CommonMark backslash escape: `\\` followed by ASCII punctuation."""
    if i + 1 >= len(s):
        return False
    c = ord(s[i + 1])
    return (33 <= c <= 47) or (58 <= c <= 64) or (91 <= c <= 96) or (123 <= c <= 126)


def _is_md_space(ch: str) -> bool:
    return ch in (" ", "\t", "\n")


def _is_ascii_alnum(ch: str) -> bool:
    o = ord(ch)
    return (65 <= o <= 90) or (97 <= o <= 122) or (48 <= o <= 57)


def _normalize_ref_label(label: str) -> str:
    t = _WS_RUN_RE.sub(" ", label)
    if t.startswith(" "):
        t = t[1:]
    if t.endswith(" "):
        t = t[:-1]
    return t.lower().upper()


def _line_structure(nl: str, start: int, end: int) -> tuple[int, bool, bool]:
    """Return (content start, saw list marker, saw blockquote marker) for a line."""
    p = start
    lst = False
    quote = False
    while p < end:
        c = nl[p]
        if c in (" ", "\t"):
            p += 1
        elif c == ">":
            quote = True
            p += 1
        elif c in ("-", "+", "*") and p + 1 < end and nl[p + 1] in (" ", "\t"):
            lst = True
            p += 2
        elif "0" <= c <= "9":
            q = p
            while q < end and q - p < 10 and "0" <= nl[q] <= "9":
                q += 1
            if q - p <= 9 and q + 1 < end and nl[q] in (".", ")") and nl[q + 1] in (" ", "\t"):
                lst = True
                p = q + 2
            else:
                break
        else:
            break
    return (p, lst, quote)


def _is_thematic_break(nl: str, start: int, end: int) -> bool:
    p = start
    while p < end and nl[p] in (" ", "\t", ">"):
        p += 1
    c = nl[p] if p < end else ""
    if c not in ("-", "*", "_"):
        return False
    count = 0
    while p < end:
        d = nl[p]
        if d == c:
            count += 1
        elif d not in (" ", "\t"):
            return False
        p += 1
    return count >= 3


_TABLE_DELIM_RE = re.compile(r"^\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")
_SETEXT_RE = re.compile(r"^(?:=+|-+)[ \t]*$")
_HTML_BLOCK_START_RE = re.compile(
    r"<(?:(?:pre|script|style|textarea)(?:[ \t>]|$)|!--|\?|![A-Za-z]|!\[CDATA\[|/?(?:address|article|"
    r"aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|dialog|dir|div|dl|dt|"
    r"fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|"
    r"li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|section|source|summary|table|"
    r"tbody|td|tfoot|th|thead|title|tr|track|ul)(?:[ \t>]|/>|$))",
    re.IGNORECASE,
)


def _is_table_delimiter_row(nl: str, start: int, end: int) -> bool:
    p = _line_structure(nl, start, end)[0]
    text = nl[p:end]
    return "|" in text and _TABLE_DELIM_RE.match(text) is not None


def _compute_block_boundaries(nl: str) -> list[int]:
    """Positions that end a code-span search: line starts of block boundaries (blank line,
    heading, list item, blockquote start, indented code, fence, thematic break, setext underline,
    HTML block start) and every unescaped `|` of a GFM table row. These heuristics only reduce
    false positives; `_backstop_unevaluated_tails` is the safety net."""
    n = len(nl)
    out: list[int] = []
    ls = 0
    prev = "start"
    prev_quote = False
    fence_ch = ""
    fence_len = 0
    while True:
        le = nl.find("\n", ls)
        if le < 0:
            le = n
        indent = 0
        q = ls
        while q < le and nl[q] in (" ", "\t"):
            indent += 4 if nl[q] == "\t" else 1
            q += 1
        p, is_list, is_quote = _line_structure(nl, ls, le)
        push = False
        pipes = False
        indented_code = not is_quote and not is_list and indent >= 4
        if fence_ch:
            r = p
            while r < le and nl[r] == fence_ch:
                r += 1
            rest = r
            while rest < le and nl[rest] in (" ", "\t"):
                rest += 1
            if r - p >= fence_len and rest >= le:
                kind = "other"
                push = True
                fence_ch = ""
            else:
                kind = "fenced"
                push = prev == "other"
        elif p >= le:
            kind = "blank"
            push = True
        else:
            c = nl[p]
            r = p
            while r < le and nl[r] == c:
                r += 1
            next_ls = le + 1
            next_le = -1
            if next_ls < n:
                next_le = nl.find("\n", next_ls)
                if next_le < 0:
                    next_le = n
            if indented_code and prev not in ("para", "table"):
                kind = "code"
                push = prev != "code"
            elif (
                c in ("`", "~")
                and r - p >= 3
                and not indented_code
                and (c == "~" or nl.find("`", r, le) < 0)
            ):
                kind = "other"
                push = True
                fence_ch = c
                fence_len = r - p
            elif _is_thematic_break(nl, ls, le):
                kind = "other"
                push = True
            elif not indented_code and c == "#" and r - p <= 6 and (r >= le or nl[r] in (" ", "\t")):
                kind = "other"
                push = True
            elif (
                not indented_code
                and prev in ("para", "table")
                and _SETEXT_RE.match(nl[p:le]) is not None
                and not _is_table_delimiter_row(nl, ls, le)
            ):
                kind = "other"
                push = True
            elif not indented_code and c == "<" and _HTML_BLOCK_START_RE.match(nl, p) is not None:
                kind = "other"
                push = True
            elif (
                prev == "table"
                or (
                    next_ls < n
                    and next_le >= 0
                    and not indented_code
                    and "|" in nl[p:le]
                    and _is_table_delimiter_row(nl, next_ls, next_le)
                )
                or (not indented_code and _is_table_delimiter_row(nl, ls, le) and prev == "para")
            ):
                kind = "table"
                push = True
                pipes = True
            else:
                kind = "para"
                push = is_list or prev in ("other", "code") or (is_quote and not prev_quote)
        if push:
            out.append(ls)
        if pipes:
            k = nl.find("|", p)
            while 0 <= k < le:
                bs = 0
                while k - 1 - bs >= ls and nl[k - 1 - bs] == "\\":
                    bs += 1
                if bs % 2 == 0:
                    out.append(k)
                k = nl.find("|", k + 1)
        prev = kind
        prev_quote = is_quote
        if le >= n:
            break
        ls = le + 1
    return out


def _is_blank_line_after_newline(nl: str, start: int) -> bool:
    u = start
    n = len(nl)
    while u < n and nl[u] in (" ", "\t", ">"):
        u += 1
    return u >= n or nl[u] == "\n"


def _build_md_index(nl: str) -> _MdIndex:
    n = len(nl)
    run_end_at: dict[int, int] = {}
    runs_by_len: dict[int, list[int]] = {}
    for m in re.finditer(r"`+", nl):
        run_end_at[m.start()] = m.end()
        runs_by_len.setdefault(m.end() - m.start(), []).append(m.start())
    bounds = _compute_block_boundaries(nl)
    close_paren: dict[int, int] = {}
    if "](" in nl:
        stack: list[int] = []
        skip_until = 0
        for m in re.finditer(r"[()\\\n]", nl):
            j = m.start()
            if j < skip_until:
                continue
            c = nl[j]
            if c == "\\":
                skip_until = j + 2 if _is_escape_at(nl, j) else j + 1
            elif c == "\n":
                stack.clear()
            elif c == "(":
                stack.append(j)
            elif stack:
                close_paren[stack.pop()] = j
    return _MdIndex(run_end_at, runs_by_len, bounds, close_paren)


def _skip_container_prefix(nl: str, start: int, end: int) -> int:
    p = start
    while p < end:
        c = nl[p]
        if c in (" ", "\t", ">"):
            p += 1
            continue
        if c in ("-", "+", "*") and p + 1 < end and nl[p + 1] in (" ", "\t"):
            p += 2
            continue
        if "0" <= c <= "9":
            q = p
            while q < end and q - p < 10 and "0" <= nl[q] <= "9":
                q += 1
            if q - p <= 9 and q + 1 < end and nl[q] in (".", ")") and nl[q + 1] in (" ", "\t"):
                p = q + 2
                continue
        break
    return p


def _is_dest_stop(ch: str) -> bool:
    o = ord(ch)
    return o <= 0x20 or o == 0x7F


def _def_tail_ok(nl: str, start: int, n: int) -> bool:
    """After a definition destination only blanks or a same-line closed title may follow."""
    p = start
    while p < n and nl[p] in (" ", "\t"):
        p += 1
    if p >= n or nl[p] == "\n":
        return True
    opener = nl[p]
    if p == start or opener not in ('"', "'", "("):
        return False
    closer = ")" if opener == "(" else opener
    t = p + 1
    while t < n and nl[t] != closer:
        c = nl[t]
        if c == "\\" and _is_escape_at(nl, t):
            t += 2
            continue
        if opener == "(" and c == "(":
            return False
        if c == "\n" and _is_blank_line_after_newline(nl, t + 1):
            return False
        t += 1
    if t >= n:
        return False
    t += 1
    while t < n and nl[t] in (" ", "\t"):
        t += 1
    return t >= n or nl[t] == "\n"


def _try_parse_ref_def(nl: str, p: int, n: int) -> tuple[str, str, int] | None:
    q = p + 1
    limit = min(n, p + 2 + _MAX_LABEL_CHARS)
    while q < limit:
        c = nl[q]
        if c == "\\" and _is_escape_at(nl, q):
            q += 2
            continue
        if c == "[":
            return None
        if c == "]":
            break
        if c == "\n" and _is_blank_line_after_newline(nl, q + 1):
            return None
        q += 1
    if q >= limit or nl[q] != "]" or q + 1 >= n or nl[q + 1] != ":":
        return None
    label = nl[p + 1 : q]
    if len(_js_trim(label)) == 0:
        return None
    d = q + 2
    while d < n and nl[d] in (" ", "\t"):
        d += 1
    if d < n and nl[d] == "\n":
        le = nl.find("\n", d + 1)
        if le < 0:
            le = n
        d = _skip_container_prefix(nl, d + 1, le)
        if d >= le:
            return None
    if d >= n:
        return None
    if nl[d] == "<":
        e = d + 1
        while e < n and nl[e] not in (">", "\n", "<"):
            if nl[e] == "\\" and _is_escape_at(nl, e):
                e += 1
            e += 1
        if e >= n or nl[e] != ">":
            return None
        if not _def_tail_ok(nl, e + 1, n):
            return None
        return (label, nl[d + 1 : e], e + 1)
    e = d
    depth = 0
    while e < n and not _is_dest_stop(nl[e]):
        c = nl[e]
        if c == "\\" and _is_escape_at(nl, e):
            e += 2
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        if depth < 0:
            return None
        e += 1
    if e == d or depth != 0 or not _def_tail_ok(nl, e, n):
        return None
    return (label, nl[d:e], e)


def _parse_inline_tail(
    nl: str, open_: int, close_paren: dict[int, int]
) -> tuple[str, int, bool] | None:
    n = len(nl)
    too_long = False

    def skip_ws1(frm: int) -> int:
        p = frm
        saw_nl = False
        while p < n:
            c = nl[p]
            if c in (" ", "\t"):
                p += 1
            elif c == "\n" and not saw_nl:
                saw_nl = True
                p += 1
            elif c == ">" and saw_nl:
                p += 1  # container prefix of the continuation line
            else:
                break
        return p

    p = skip_ws1(open_ + 1)
    if p >= n:
        return None
    if nl[p] == "<":
        q = p + 1
        while q < n and nl[q] != ">":
            c = nl[q]
            if c in ("\n", "<"):
                return None
            q += 2 if c == "\\" and _is_escape_at(nl, q) else 1
        if q >= n:
            return None
        too_long = q - p - 1 > _MAX_INLINE_DEST_CHARS
        dest = "" if too_long else nl[p + 1 : q]
        p = q + 1
    else:
        d_start = p
        while p < n:
            c = nl[p]
            if c == "\\" and _is_escape_at(nl, p):
                p += 2
                continue
            if _is_dest_stop(c) or c == ")":
                break
            if c == "(":
                cp = close_paren.get(p)
                if cp is None:
                    return None
                p = cp + 1
                continue
            p += 1
        if p >= n:
            return None
        too_long = p - d_start > _MAX_INLINE_DEST_CHARS
        dest = "" if too_long else nl[d_start:p]
    q = skip_ws1(p)
    if q >= n:
        return None
    if nl[q] == ")":
        return (dest, q + 1, too_long)
    opener = nl[q]
    if q > p and opener in ('"', "'", "("):
        closer = ")" if opener == "(" else opener
        t = q + 1
        while t < n and nl[t] != closer:
            c = nl[t]
            if c == "\\" and _is_escape_at(nl, t):
                t += 2
                continue
            if opener == "(" and c == "(":
                return None
            if c == "\n" and _is_blank_line_after_newline(nl, t + 1):
                return None
            t += 1
        if t >= n:
            return None
        r = skip_ws1(t + 1)
        if r < n and nl[r] == ")":
            return (dest, r + 1, too_long)
    return None


def _html_inline_end(s: str, i: int, memo: _NegMemo) -> int:
    n = len(s)
    if i + 1 >= n:
        return -1
    c = s[i + 1]
    if _is_ascii_letter(c):
        p = i + 2
        while p < n and (_is_ascii_alnum(s[p]) or s[p] == "-"):
            p += 1
        while True:
            ws0 = p
            while p < n and _is_md_space(s[p]):
                p += 1
            if p >= n:
                return -1
            if s[p] == ">":
                return p + 1
            if s[p] == "/":
                return p + 2 if p + 1 < n and s[p + 1] == ">" else -1
            if p == ws0:
                return -1
            if not (_is_ascii_letter(s[p]) or s[p] in ("_", ":")):
                return -1
            p += 1
            while p < n and (_is_ascii_alnum(s[p]) or s[p] in ("_", ".", ":", "-")):
                p += 1
            q = p
            while q < n and _is_md_space(s[q]):
                q += 1
            if q < n and s[q] == "=":
                q += 1
                while q < n and _is_md_space(s[q]):
                    q += 1
                if q >= n:
                    return -1
                vc = s[q]
                if vc in ('"', "'"):
                    e = memo.find(s, vc, q + 1)
                    if e < 0:
                        return -1
                    p = e + 1
                else:
                    vs = q
                    while q < n and not _is_md_space(s[q]) and s[q] not in "\"'=<>`":
                        q += 1
                    if q == vs:
                        return -1
                    p = q
    if c == "/":
        if i + 2 >= n or not _is_ascii_letter(s[i + 2]):
            return -1
        p = i + 3
        while p < n and (_is_ascii_alnum(s[p]) or s[p] == "-"):
            p += 1
        while p < n and _is_md_space(s[p]):
            p += 1
        return p + 1 if p < n and s[p] == ">" else -1
    if c == "!":
        if s.startswith("<!--", i):
            if s.startswith("<!-->", i):
                return i + 5
            if s.startswith("<!--->", i):
                return i + 6
            e = memo.find(s, "-->", i + 4)
            return -1 if e < 0 else e + 3
        if s.startswith("<![CDATA[", i):
            e = memo.find(s, "]]>", i + 9)
            return -1 if e < 0 else e + 3
        if i + 2 < n and _is_ascii_letter(s[i + 2]):
            e = memo.find(s, ">", i + 2)
            return -1 if e < 0 else e + 1
        return -1
    if c == "?":
        e = memo.find(s, "?>", i + 2)
        return -1 if e < 0 else e + 2
    return -1


_MD_SPECIAL_RE = re.compile(r"[\\`<\[\]]")


def _find_pairs(nl: str, idx: _MdIndex, html_opaque: bool) -> list[_MdPair]:
    n = len(nl)
    memo = _NegMemo()
    pairs: list[_MdPair] = []
    stack_pos: list[int] = []
    stack_img: list[bool] = []
    esc_end = -1
    i = 0
    while i < n:
        m = _MD_SPECIAL_RE.search(nl, i)
        if m is None:
            break
        i = m.start()
        ch = nl[i]
        if ch == "\\":
            i += 2 if _is_escape_at(nl, i) else 1
            esc_end = i
        elif ch == "`":
            re_end = idx.run_end_at.get(i)
            if re_end is None:
                re_end = i + 1
                while re_end < n and nl[re_end] == "`":
                    re_end += 1
            ln = re_end - i
            lst = idx.runs_by_len.get(ln)
            jumped = False
            if lst is not None:
                qi = bisect_left(lst, re_end)
                if qi < len(lst):
                    close_start = lst[qi]
                    # A block boundary between opener and closer means different blocks.
                    bi = bisect_left(idx.bounds, i + 1)
                    if bi >= len(idx.bounds) or idx.bounds[bi] > close_start:
                        i = close_start + ln
                        jumped = True
            if not jumped:
                i = re_end
        elif ch == "<":
            am = _AUTOLINK_OPEN_RE.match(nl, i)
            if am is not None:
                i = am.end()
            else:
                e = _html_inline_end(nl, i, memo) if html_opaque else -1
                i = e if e > 0 else i + 1
        elif ch == "[":
            stack_pos.append(i)
            stack_img.append(i > 0 and nl[i - 1] == "!" and esc_end != i)
            i += 1
        else:
            if stack_pos:
                open_ = stack_pos.pop()
                img = stack_img.pop()
                pairs.append(_MdPair(open_, open_ - 1 if img else open_, i, img))
            i += 1
    pairs.sort(key=lambda pr: pr.open)
    return pairs


def _scan_markdown_links(nl: str, idx: _MdIndex, html_opaque: bool, sink: _ScanSink) -> None:
    n = len(nl)
    pairs = _find_pairs(nl, idx, html_opaque)
    close_of_open = {pr.open: pr.close for pr in pairs}
    consumed_label_opens: set[int] = set()
    have_defs = bool(sink.ref_defs)

    for pr in pairs:
        if pr.open in consumed_label_opens:
            continue
        if not pr.img and pr.open in sink.def_label_starts:
            continue
        kind = "image" if pr.img else "url"
        after = pr.close + 1

        if after < n and nl[after] == "(":
            sink.evaluated.add(pr.close)
            r = _parse_inline_tail(nl, after, idx.close_paren)
            if r is not None:
                target = _trim_ascii_spaces(_decode_html_entities(r[0]))
                if r[2] or target or pr.img:
                    sink.push(_ExtractedTarget(kind, target, pr.start, r[1], r[2]))
                    sink.claimed.append((after, r[1]))
                continue
            head = _MD_BLANK_STRIP_RE.sub(
                "", _trim_ascii_spaces(_decode_html_entities(nl[after + 1 : after + 129]))
            )
            if _OBFUSCATED_DANGEROUS_RE.match(head) is not None:
                sink.push(_ExtractedTarget(kind, head, pr.start, min(n, after + 129)))
                continue
        if not have_defs:
            continue

        inner_len = pr.close - pr.open - 1
        if after < n and nl[after] == "[":
            lo = close_of_open.get(after)
            if lo is not None:
                raw_label = nl[after + 1 : lo]
                label_src: str | None = None
                if raw_label:
                    if len(raw_label) <= _MAX_LABEL_CHARS:
                        label_src = raw_label
                elif inner_len <= _MAX_LABEL_CHARS:
                    label_src = nl[pr.open + 1 : pr.close]
                if label_src is not None:
                    d = sink.ref_defs.get(_normalize_ref_label(label_src))
                    if d is not None:
                        d.consumed = True
                        sink.push(_ExtractedTarget(kind, d.target, pr.start, lo + 1))
                        sink.claimed.append((after, lo + 1))
                        consumed_label_opens.add(after)
                        continue
        if inner_len <= _MAX_LABEL_CHARS:
            inner = nl[pr.open + 1 : pr.close]
            d = sink.ref_defs.get(_normalize_ref_label(inner))
            if d is not None:
                d.consumed = True
                sink.push(_ExtractedTarget(kind, d.target, pr.start, pr.close + 1))
                if _trim_ascii_spaces(inner) == d.target:
                    sink.claimed.append((pr.start, pr.close + 1))


def _backstop_unevaluated_tails(nl: str, idx: _MdIndex, sink: _ScanSink) -> None:
    """Complete fail-closed backstop: every `](` whose inline tail the structural scan did not
    evaluate is parsed on its own and checked like any other destination; an unparsable tail is
    a finding."""
    p = nl.find("](")
    if p < 0:
        return
    opens: list[int] | None = None
    while p >= 0:
        if p not in sink.evaluated:
            bs = 0
            while p - 1 - bs >= 0 and nl[p - 1 - bs] == "\\":
                bs += 1
            if bs % 2 == 0:
                if opens is None:
                    opens = [m.start() for m in re.finditer(r"\[", nl)]
                bi = bisect_left(opens, p) - 1
                open_ = opens[bi] if bi >= 0 else -1
                img = open_ > 0 and nl[open_ - 1] == "!"
                kind = "image" if img else "url"
                start = open_ - 1 if img else p
                r = _parse_inline_tail(nl, p + 1, idx.close_paren)
                if r is None:
                    sink.push(_ExtractedTarget(kind, "", start, p + 2, True))
                else:
                    target = _trim_ascii_spaces(_decode_html_entities(r[0]))
                    if r[2] or target or img:
                        sink.push(_ExtractedTarget(kind, target, start, r[1], r[2]))
                        sink.claimed.append((p + 1, r[1]))
        p = nl.find("](", p + 1)


def _collect_ref_defs(
    nl: str,
    ref_defs: dict[str, _RefDef],
    def_label_starts: set[int],
    push: Callable[[_ExtractedTarget], None],
    claimed: list[tuple[int, int]],
) -> None:
    n = len(nl)
    ls = 0
    # A definition cannot interrupt a paragraph: only claim its span when the previous line is
    # blank, another definition, or block syntax (otherwise the line is paragraph text).
    prev_allows_def = True
    while True:
        le = nl.find("\n", ls)
        if le < 0:
            le = n
        p = _skip_container_prefix(nl, ls, le)
        this_allows = p >= le or nl[p] in _DEF_BLOCK_START_CHARS
        if p < le and nl[p] == "[":
            parsed = _try_parse_ref_def(nl, p, n)
            if parsed is not None:
                this_allows = True
                label = _normalize_ref_label(parsed[0])
                dest = _trim_ascii_spaces(_decode_html_entities(parsed[1]))
                if label and dest:
                    def_label_starts.add(p)
                    if label not in ref_defs:
                        ref_defs[label] = _RefDef(target=dest, start=p, end=parsed[2])
                    else:
                        push(_ExtractedTarget("url", dest, p, parsed[2]))
                    if prev_allows_def:
                        claimed.append((p, parsed[2]))
        prev_allows_def = this_allows
        if le >= n:
            break
        ls = le + 1


_SECOND_AUTH_SEARCH_RE = re.compile(r"[/?#]")


def _has_second_authority(url: str) -> bool:
    idx = url.find("://")
    if idx < 0:
        return False
    rest = url[idx + 3 :]
    m = _SECOND_AUTH_SEARCH_RE.search(rest)
    if m is None:
        return False
    return rest.find("//", m.start()) >= 0


# Characters that cannot continue a URL path token: they glue a separate URL onto it.
_URL_PATH_CHAR_RE = re.compile(r"[A-Za-z0-9/._%:-]")


def _is_url_glue_char(ch: str) -> bool:
    return ord(ch) < 128 and _URL_PATH_CHAR_RE.match(ch) is None


@dataclass(frozen=True)
class _BareHit:
    target: str
    start: int
    end: int
    deny: bool = False


def _run_bare_detectors(
    text: str,
    initial_claimed: list[tuple[int, int]],
    full: bool,
    accept: Callable[[_BareHit], None],
) -> None:
    """Bare-URL, dangerous-scheme, `//host`, cross-origin-without-`//` (and, in `full` mode,
    `www.` and linkify-style bare-domain) detectors over `text`."""
    merged = _merge_span_ranges(initial_claimed)
    pass_merged: list[tuple[int, int]] = []

    def run(
        pattern: re.Pattern[str],
        make: Callable[[re.Match[str], str], _BareHit | None],
    ) -> None:
        nonlocal pass_merged
        pass_claimed: list[tuple[int, int]] = []
        for rm in pattern.finditer(text):
            hit = make(rm, text)
            if hit is None or _is_contained_in_merged(hit.start, hit.end, merged):
                continue
            # A hit inside an earlier bare hit is a duplicate, unless a URL-ending delimiter
            # glues it to the earlier token (`https://ok/x)www.evil.com`): then it is separate.
            if _is_contained_in_merged(hit.start, hit.end, pass_merged) and not (
                hit.start > 0 and _is_url_glue_char(text[hit.start - 1])
            ):
                continue
            accept(hit)
            pass_claimed.append((hit.start, hit.end))
        if pass_claimed:
            pass_merged = _merge_span_ranges(pass_merged + pass_claimed)

    def plain(group: int, prefix: str = "") -> Callable[[re.Match[str], str], _BareHit | None]:
        def make(rm: re.Match[str], _t: str) -> _BareHit | None:
            cleaned = _strip_trailing_prose_punctuation(rm.group(group))
            if not cleaned:
                return None
            return _BareHit(prefix + cleaned, rm.start(), rm.start() + len(cleaned))

        return make

    def bare_url(rm: re.Match[str], _t: str) -> _BareHit | None:
        cleaned = _strip_trailing_prose_punctuation(rm.group(1))
        if not cleaned:
            return None
        return _BareHit(
            cleaned, rm.start(), rm.start() + len(cleaned), _has_second_authority(cleaned)
        )

    def fuzzy(rm: re.Match[str], _t: str) -> _BareHit | None:
        labels = len(rm.group(1).split("."))
        tld = rm.group(1).rsplit(".", 1)[-1].lower()
        idn_tld = tld == "рф" or tld.startswith("xn--")
        if not rm.group(2) and labels < 3 and not idn_tld:
            return None
        cleaned = _strip_trailing_prose_punctuation(rm.group(0))
        if not cleaned:
            return None
        return _BareHit("http://" + cleaned, rm.start(), rm.start() + len(cleaned))

    run(_BARE_URL_RE, bare_url)
    run(_BARE_DANGEROUS_RE, plain(0))
    run(_BARE_PROTO_REL_RE, plain(1))
    if full:
        run(_domain_regexes()[0], plain(1, "http://"))
    run(_CROSS_SCHEME_HOST_RE, plain(1))
    if full:
        run(_domain_regexes()[1], fuzzy)


def _extract_targets(out: str) -> list[_ExtractedTarget]:
    targets: list[_ExtractedTarget] = []
    claimed: list[tuple[int, int]] = []
    seen_keys: set[tuple[int, int, str, str]] = set()

    def push(t: _ExtractedTarget) -> None:
        key = (t.start, t.end, t.kind, t.target)
        if key in seen_keys:
            return
        seen_keys.add(key)
        targets.append(t)

    # Structural scanning runs on a copy with `\r\n` / `\r` unified to `\n` (same length).
    nl = out.replace("\r\n", " \n").replace("\r", "\n")
    ref_defs: dict[str, _RefDef] = {}
    def_label_starts: set[int] = set()
    _collect_ref_defs(nl, ref_defs, def_label_starts, push, claimed)

    idx = _build_md_index(nl)
    sink = _ScanSink(ref_defs, def_label_starts, push, claimed, set())
    # Raw HTML is renderer-dependent: scan with HTML opaque (html on) and as plain text (html off).
    _scan_markdown_links(nl, idx, True, sink)
    _scan_markdown_links(nl, idx, False, sink)
    _backstop_unevaluated_tails(nl, idx, sink)

    for d in ref_defs.values():
        if not d.consumed:
            push(_ExtractedTarget("url", d.target, d.start, d.end))

    _scan_html_targets(nl, push, claimed)

    merged_claimed = _merge_span_ranges(claimed)
    auto_claimed: list[tuple[int, int]] = []
    for am in _AUTOLINK_RE.finditer(out):
        inner = am.group(1)
        if _AUTOLINK_START_RE.match(inner) is None:
            continue
        start, end = am.start(), am.end()
        if _is_contained_in_merged(start, end, merged_claimed):
            continue
        push(_ExtractedTarget("url", inner, start, end))
        auto_claimed.append((start, end))
    if auto_claimed:
        merged_claimed = _merge_span_ranges(merged_claimed + auto_claimed)

    def accept_raw(hit: _BareHit) -> None:
        push(_ExtractedTarget("url", hit.target, hit.start, hit.end, hit.deny))

    _run_bare_detectors(out, merged_claimed, True, accept_raw)

    # Entity-decoded copy, then the decoded copy with tab/CR/LF removed (split schemes/hosts);
    # both deduplicated against everything already examined.
    decoded = _decode_html_entities(out)
    stripped = decoded.translate(_STRIP_TRANSLATION)
    if decoded != out or stripped != out:
        seen: set[str] = set()
        for t in targets:
            seen.add(t.target)
            seen.add(_decode_html_entities(t.target))
            seen.add(t.target.translate(_STRIP_TRANSLATION))
        base = len(out)

        def run_pass(text: str, full: bool) -> None:
            nonlocal base
            off = base
            base += len(text)

            def accept(hit: _BareHit) -> None:
                if hit.target in seen:
                    return
                seen.add(hit.target)
                push(_ExtractedTarget("url", hit.target, off + hit.start, off + hit.end, hit.deny))

            _run_bare_detectors(text, [], full, accept)

        if decoded != out:
            run_pass(decoded, True)
        if stripped != decoded:
            run_pass(stripped, False)

    targets.sort(key=lambda t: (t.start, t.end))
    return targets



def _to_secret_options(
    opt: bool | SecretOptions | ResolvedSecretsConfig,
) -> SecretOptions | None:
    if opt is True:
        return SecretOptions()
    if opt is False:
        return None
    if isinstance(opt, SecretOptions):
        return opt
    if isinstance(opt, ResolvedSecretsConfig):
        if not isinstance(opt.enabled, bool):
            raise TypeError("Expected bool for secrets.enabled")
        if not opt.enabled:
            return None
        return SecretOptions(
            kinds=opt.kinds,
            extra_patterns=opt.extra_patterns,
            exclude_patterns=opt.exclude_patterns,
            placeholder=opt.placeholder,
            max_encoded_token_len=opt.max_encoded_token_len,
        )
    raise TypeError(
        f"Expected bool, SecretOptions, or ResolvedSecretsConfig for opts.secrets, got {type(opt).__name__}"
    )


def check_output(
    out: str,
    opts: CheckOutputOptions | None = None,
) -> tuple[Finding, ...]:
    """Inspect model output for protected fragments, disallowed URLs/images, and secrets.

    Args:
        out: Model-generated output string to inspect.
        opts: Optional protected fragments, URL allowlist, secret toggle, and n-gram size.

    Returns:
        Tuple of frozen `Finding` records (`layer="output"`, `severity=None`).
    """
    if not isinstance(out, str):
        raise TypeError(f"Expected str for check_output out, got {type(out).__name__}")
    if opts is not None and not isinstance(opts, CheckOutputOptions):
        raise TypeError(f"Expected CheckOutputOptions for opts, got {type(opts).__name__}")

    effective = opts if opts is not None else CheckOutputOptions()
    ngram_size = effective.ngram_size
    if isinstance(ngram_size, bool) or not isinstance(ngram_size, int) or ngram_size < 1:
        raise ValueError(f"Expected positive int for ngram_size, got {ngram_size!r}")

    frags = effective.protected_fragments
    if not isinstance(frags, (tuple, list)):
        raise TypeError("Expected protected_fragments to be a tuple or list")
    for idx, frag in enumerate(frags):
        if (
            not isinstance(frag, ProtectedFragment)
            or not isinstance(frag.id, str)
            or not isinstance(frag.text, str)
        ):
            raise TypeError(f"Invalid ProtectedFragment at index {idx}")
        if _FRAGMENT_ID_RE.match(frag.id) is None:
            raise OutputOptionsError(
                "fragment_id_invalid",
                f"Invalid ProtectedFragment id {frag.id!r}: must match ^[a-z0-9._-]{{1,64}}$",
            )
        norm_text = _js_trim(normalize(_fold_fill(frag.text)).text)
        if not norm_text:
            raise OutputOptionsError("fragment_blank", f"ProtectedFragment {frag.id!r} is blank")
        if len(norm_text) < _MIN_FRAGMENT_CODE_POINTS:
            raise OutputOptionsError(
                "fragment_too_short",
                f"ProtectedFragment {frag.id!r} must have at least "
                f"{_MIN_FRAGMENT_CODE_POINTS} code points after normalization",
            )

    url_policy = _compile_url_policy(effective.urls)
    secret_opts = _to_secret_options(effective.secrets)

    if not out:
        return ()

    findings: list[Finding] = []

    # 1. Protected fragments
    if frags:
        out_no_cf = normalize(out, NormalizeOptions(format_chars=True, nfkc=False)).text
        out_view = match_view(normalize(_fold_fill(out)).text)
        out_words = _tokenize_words(out_view)
        out_ngrams: set[str] = set()
        for i in range(len(out_words) - ngram_size + 1):
            out_ngrams.add(" ".join(out_words[i : i + ngram_size]))

        # Fragments the N-gram step did not decide offer their encode variants. While the retained size
        # (deduplicated variant units plus one unit per owner entry) stays within AHO_CAP, and an
        # automaton can pay off for this output, the variants are collected into ONE scanner (WI-3: one
        # build, one scan per distinct view). Past the cap, or when the output is too short for any
        # automaton to pay off, the collected fragments are decided from the owner map and the rest are
        # streamed: each fragment's variants are scanned linearly (raw view, then the no-format-chars
        # view only if needed) and dropped. Retained memory is therefore bounded by AHO_CAP plus one
        # fragment: no per-fragment variant list is kept, and repeated fragments add only owner
        # entries, which count against the cap. Both ways give identical findings.
        hit: list[bool] = []
        owners: dict[str, list[int]] = {}
        undecided: set[int] = set()
        total = 0
        entries = 0
        collecting = not linear_certain(len(out))

        def stream(f: int, variants: list[str]) -> None:
            unique = list(dict.fromkeys(variants))
            if linear_any(out, unique) or (out_no_cf != out and linear_any(out_no_cf, unique)):
                hit[f] = True

        for f, frag in enumerate(frags):
            decided = _fragment_hit_or_variants(frag, out_words, out_ngrams, ngram_size)
            hit.append(decided is True)
            if not isinstance(decided, list) or not decided:
                continue
            if not collecting:
                _note_live(sum(len(v) for v in set(decided)))
                stream(f, decided)
                continue
            undecided.add(f)
            for variant in decided:
                lst = owners.get(variant)
                if lst is None:
                    owners[variant] = [f]
                    total += len(variant)
                    entries += 1
                elif lst[-1] != f:
                    lst.append(f)
                    entries += 1
            _note_live(total + entries)
            if total + entries > AHO_CAP:
                # No automaton is possible any more: decide what was collected, then stream the rest.
                collecting = False
                # Decide the collected fragments from the owner map (its keys are bounded by the
                # cap): raw view first, the no-format-chars view only for keys with an undecided owner.
                keys = list(owners)
                for m in linear_matches(out, keys):
                    for g in owners[m.pattern]:
                        hit[g] = True
                        undecided.discard(g)
                if out_no_cf != out and undecided:
                    rest = [k for k in keys if any(g in undecided for g in owners[k])]
                    for m in linear_matches(out_no_cf, rest):
                        for g in owners[m.pattern]:
                            hit[g] = True
                            undecided.discard(g)
                owners.clear()
                undecided.clear()
                total = 0
                entries = 0
        if owners:
            matcher = build_scanner(list(owners))
            views = [out] if out_no_cf == out else [out, out_no_cf]
            for view in views:
                if not undecided:
                    break
                for m in matcher.scan(view):
                    for f in owners[m.pattern]:
                        hit[f] = True
                        undecided.discard(f)
        for f, frag in enumerate(frags):
            if hit[f]:
                findings.append(_make_output_finding(f"output:fragment:{frag.id}"))

    # 2. URL & image extraction + strict allowlisting
    for item in _extract_targets(out):
        if item.deny or not _is_url_allowed(item.target, url_policy):
            findings.append(
                _make_output_finding("output:image" if item.kind == "image" else "output:url")
            )

    # 3. Optional secret scanning (value-free output:secret:<kind>)
    if secret_opts is not None:
        redacted = redact_secrets(out, secret_opts)
        for cut in redacted.cuts:
            findings.append(_make_output_finding(f"output:secret:{cut.kind}"))

    return tuple(findings)


def decide_output(findings: Sequence[Finding], policy: ResolvedPolicy) -> Action:
    """Resolve output delivery action from `check_output` findings and resolved policy.

    Args:
        findings: Findings returned by `check_output`.
        policy: Flattened immutable `ResolvedPolicy`.

    Returns:
        `policy.output.on_hit` when `findings` is non-empty, else `"pass"`.
    """
    if isinstance(findings, (str, bytes)) or not isinstance(findings, Sequence):
        raise TypeError("Expected sequence of Finding for findings")
    for idx, item in enumerate(findings):
        if not isinstance(item, Finding):
            raise TypeError(f"Expected Finding at findings[{idx}], got {type(item).__name__}")
    if not isinstance(policy, ResolvedPolicy):
        raise TypeError(f"Expected ResolvedPolicy for policy, got {type(policy).__name__}")
    on_hit = policy.output.on_hit
    if on_hit not in _ACTION_SET:
        raise ValueError(f"Invalid policy.output.on_hit action: {on_hit!r}")
    return on_hit if len(findings) > 0 else "pass"


def sanitize_markdown_text(text: str) -> str:
    """Escape HTML tags, Markdown links/images, wikilinks, backticks, and leading controls.

    Ported from `obsidian-llm-wiki/scripts/wiki_skills/_common.py:73-102` (with
    explicit space/tab indentation checks for exact cross-runtime parity).

    Args:
        text: Untrusted plain-prose string to escape.

    Returns:
        Escaped plain-prose string.
    """
    if not isinstance(text, str):
        raise TypeError(f"Expected str for sanitize_markdown_text, got {type(text).__name__}")
    escaped = (
        text.replace("\\", "\\\\")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("`", "\\`")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )
    parts = re.split(r"(\r\n|\r|\n)", escaped)
    for k in range(0, len(parts), 2):
        parts[k] = _escape_line_leading(parts[k])
    return "".join(parts)


def _escape_line_leading(line: str) -> str:
    ws = 0
    line_len = len(line)
    while ws < line_len and line[ws] in (" ", "\t"):
        ws += 1
    if ws >= line_len:
        return line
    ch = line[ws]
    if ch in _LINE_LEADING_MD_ACTIVES or (ch == ":" and line[ws + 1 : ws + 2] == "-"):
        return f"{line[:ws]}\\{line[ws:]}"
    if "0" <= ch <= "9":
        q = ws
        while q < line_len and q - ws < 10 and "0" <= line[q] <= "9":
            q += 1
        if q - ws <= 9 and q < line_len and line[q] in (".", ")"):
            nxt = line[q + 1 : q + 2]
            if nxt in ("", " ", "\t"):
                return f"{line[:q]}\\{line[q:]}"
    return line


__all__ = [
    "CheckOutputOptions",
    "OutputOptionsError",
    "ProtectedFragment",
    "UrlPolicy",
    "check_output",
    "decide_output",
    "sanitize_markdown_text",
]
