"""Loopback classifier shared by the detector clients and the sidecar `--host` guard.

Rule C-10, AD-1. Internal leaf module: the sidecar imports it without importing the detector
package. The grammar below is implemented here.

One raw grammar decides every static defect and the host, in both runtimes; no DNS lookup and
no library `is_loopback`. The runtime parser only confirms loopback (step 7).

`URL_BAD_CHARS` (named once, reused by the per-call `_resolve_endpoint`): U+0000..U+0020,
U+007F..U+00A0, U+1680, U+2000..U+200A, U+2028, U+2029, U+202F, U+205F, U+3000, U+FEFF and every lone surrogate U+D800..U+DFFF.

Static defects (construction errors; `ValueError` in Python):

- S1 scheme (ASCII-lowercased text before the first `:`) is not `http`/`https`;
- S2 the remainder does not start with `//`;
- S3 `@` in the authority (text after `//` up to the first `/`, `?`, `#`);
- S4 a backslash anywhere in the URL;
- S5 a `URL_BAD_CHARS` code point anywhere in the URL;
- S6 empty host;
- S7 host defect, never waived by the opt-in: unbracketed `[A-Za-z0-9._-]+` with no empty label
  (no leading, double or trailing dot) and no `xn--` label (ASCII case-insensitive); when the
  last label starts with a digit or is `0x`/`0X...`, the whole host must be a canonical dotted
  quad (four decimal octets 0..255, no leading zero), so `127.0.0.01`, `127.0.0.256`,
  `0177.0.0.1`, `127.1`, `0x7f.0.0.1`, `2130706433`, `1.2.3.4.5`, `1.2.3.0x100` and
  `localhost.` are defects; a bracketed host closes with `]` and matches `[0-9A-Fa-f:.]+`
  (no zone id), an unterminated `[` is S7;
- S8 port not absent or `:` + `[1-9][0-9]{0,4}` with value <= 65535;
- S9 the runtime parser throws after S1..S8 passed (only malformed IPv6 reaches it, e.g. `[1::2::3]`);
- S11 URL length above 2048 code points (`len(url)`), checked before everything else;
- S10 `http:` with a non-loopback host: the only defect `allow_insecure_http is True` waives.

Loopback hosts (step 4): `localhost` (ASCII case-insensitive, no trailing dot); a dotted quad of
four decimal octets in 0..255 without leading zeros whose first octet is `127`; `[::1]` or
`[0:0:0:0:0:0:0:1]` (hex case-insensitive). For `--host` the IPv6 forms are bare and brackets
make the host non-loopback. Everything else that passed S7 is non-loopback (`0.0.0.0`,
`10.0.0.5`, `127.0.0.1.evil.com`, `[::ffff:127.0.0.1]`). The `--host` guard has no S7: there
`127.1`, `0x7f.0.0.1`, `2130706433`, `0177.0.0.1`, `127.0.0.01`, `127.0.0.256`, `localhost.`,
`[::1]`, `::ffff:127.0.0.1`, `0.0.0.0`, `::` and the empty string are simply non-loopback.

Step 7 parser agreement: a host called loopback counts only if `httpx.URL(url).host`, compared on
the lowercased parser host, is `localhost`, a `127.x.x.x` quad, `::1`, or `0:0:0:0:0:0:0:1`.

S11 (checked first, step 0): a URL above `MAX_DETECTOR_URL_CODE_POINTS` (2048) code points is a static
defect (`len(url)`).

The opt-in is read strictly: `True` waives S10; `None`/`False` mean off; any other value
(`"false"`, `1`) is a construction error.
"""

from __future__ import annotations

import re
from typing import Literal

# S11: longest accepted URL, in code points.
MAX_DETECTOR_URL_CODE_POINTS = 2048

# The bad-character class `URL_BAD_CHARS` (rule C-10 S5), named once and reused by `_resolve_endpoint`.
URL_BAD_CHARS = re.compile(
    "[\\x00-\\x20\\x7f-\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000\\ufeff\\ud800-\\udfff]"
)

_SCHEME_RE = re.compile(r"[Hh][Tt][Tt][Pp]([Ss]?)")
_HOST_CHARS_RE = re.compile(r"[A-Za-z0-9._-]+")
_IPV6_CHARS_RE = re.compile(r"[0-9A-Fa-f:.]+")
_OCTET_RE = re.compile(r"0|[1-9][0-9]{0,2}")
_PORT_RE = re.compile(r":([1-9][0-9]{0,4})")
_LOCALHOST_RE = re.compile(r"[Ll][Oo][Cc][Aa][Ll][Hh][Oo][Ss][Tt]")
_DIGIT_START_RE = re.compile(r"[0-9]")
_PARSER_QUAD_RE = re.compile(r"127\.[0-9]+\.[0-9]+\.[0-9]+")


def _is_canonical_quad(host: str) -> bool:
    parts = host.split(".")
    return len(parts) == 4 and all(_OCTET_RE.fullmatch(p) is not None and int(p) <= 255 for p in parts)


def _unbracketed_host_ok(host: str) -> bool:
    """S7 for an unbracketed, non-empty host."""
    if _HOST_CHARS_RE.fullmatch(host) is None:
        return False
    labels = host.split(".")
    for label in labels:
        if label == "" or label[:4].lower() == "xn--":
            return False
    if _DIGIT_START_RE.match(labels[-1]):
        return _is_canonical_quad(host)
    return True


def parser_host_is_loopback(parser_host: str) -> bool:
    """Rule C-10 step 7 on the lowercased `httpx.URL(..).host`.

    Args:
        parser_host: Host as httpx reports it (IPv6 without brackets, written form kept).

    Returns:
        `True` when the parser agrees the host is loopback: `localhost`, a `127.x.x.x` quad, `::1`,
        or `0:0:0:0:0:0:0:1`.
    """
    h = parser_host.lower()
    if h in ("localhost", "::1", "0:0:0:0:0:0:0:1"):
        return True
    return _PARSER_QUAD_RE.fullmatch(h) is not None and _is_canonical_quad(h)


def classify_detector_url(url: str, *, allow_insecure_http: object) -> Literal["allowed", "rejected"]:
    """Classify a detector client URL by the rule C-10 grammar (see module docs).

    Args:
        url: Client URL (untrusted text).
        allow_insecure_http: Waives only S10 (remote `http:`); only `True` counts.

    Returns:
        `"allowed"` or `"rejected"` (a construction error).
    """
    if allow_insecure_http is not None and type(allow_insecure_http) is not bool:
        return "rejected"
    if not isinstance(url, str):
        return "rejected"
    # S11 (step 0): `len` counts code points, a lone surrogate included
    if len(url) > MAX_DETECTOR_URL_CODE_POINTS:
        return "rejected"
    # S4, S5
    if "\\" in url or URL_BAD_CHARS.search(url) is not None:
        return "rejected"
    # S1, S2
    colon = url.find(":")
    if colon < 0:
        return "rejected"
    scheme = _SCHEME_RE.fullmatch(url[:colon])
    if scheme is None:
        return "rejected"
    is_http = scheme.group(1) == ""
    rest = url[colon + 1 :]
    if not rest.startswith("//"):
        return "rejected"
    # authority, S3
    after = rest[2:]
    end = next((i for i, ch in enumerate(after) if ch in "/?#"), -1)
    authority = after if end < 0 else after[:end]
    if "@" in authority:
        return "rejected"
    # host and port, S6, S7, S8
    bracketed = False
    if authority.startswith("["):
        close = authority.find("]")
        if close < 0:
            return "rejected"
        host = authority[: close + 1]
        port_text = authority[close + 1 :]
        if _IPV6_CHARS_RE.fullmatch(host[1:-1]) is None:
            return "rejected"
        bracketed = True
    else:
        c = authority.find(":")
        host = authority if c < 0 else authority[:c]
        port_text = "" if c < 0 else authority[c:]
        if host == "" or not _unbracketed_host_ok(host):
            return "rejected"
    if port_text != "":
        m = _PORT_RE.fullmatch(port_text)
        if m is None or int(m.group(1)) > 65535:
            return "rejected"
    # S9
    import httpx

    try:
        parser_host = httpx.URL(url).host
    except Exception:
        return "rejected"
    # step 4 and step 7
    if bracketed:
        candidate = host.lower() in ("[::1]", "[0:0:0:0:0:0:0:1]")
    else:
        candidate = _LOCALHOST_RE.fullmatch(host) is not None or (
            host.startswith("127.") and _is_canonical_quad(host)
        )
    loopback = candidate and parser_host_is_loopback(parser_host)
    # S10
    if is_http and not loopback and allow_insecure_http is not True:
        return "rejected"
    return "allowed"


def is_loopback_bind_host(host: str) -> bool:
    """Tell whether a sidecar `--host` value is loopback (rule C-10 steps 4 and 5).

    Args:
        host: Bind host as given on the command line.

    Returns:
        `True` for loopback.
    """
    if not isinstance(host, str):
        return False
    return (
        _LOCALHOST_RE.fullmatch(host) is not None
        or host in ("::1", "0:0:0:0:0:0:0:1")
        or (host.startswith("127.") and _is_canonical_quad(host))
    )
