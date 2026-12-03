"""Raw YAML gates shared by `load_policy` and `load_rule_pack` (rule C-13, AD-3, Amendment 9).

Internal leaf module: imports nothing from the package. The rule, its inputs and its outcomes are
specified once in rule C-13 (see `docs/architectures/interfaces-and-contract-rules.md`); this file
implements, in the order A, B, parse, C, D:

- Gate A, `has_yaml_raw_hazard`: A1 characters, A2 surrogate escapes, A3 key-indicator lines,
  A4 document-end lines.
- Gate B, `has_yaml_directive`: a leading `%` directive line (line model: LF and CRLF only).
- Gate C, `has_explicit_yaml_tag`: an explicit tag on the parse events.
- Gate D, `violates_yaml_structure`: the strict portable subset on the parse events (D1 to D6),
  read before anything is composed.

Every gate answers `True` when the caller must reject the text.
"""

from __future__ import annotations

import re

import yaml

# A1: every C0 control except LF and CR (CR is checked on its own), DEL, C1, U+2028, U+2029,
# U+FEFF (the single leading one is removed first), U+FFFE, U+FFFF, and unpaired surrogates.
_FORBIDDEN_CHAR_RE = re.compile(
    "[\u0000-\u0009\u000b\u000c\u000e-\u001f\u007f-\u009f\u2028\u2029\ufeff\ufffe\uffff]"
    "|\r(?!\n)|[\ud800-\udfff]"
)
_SURROGATE_ESCAPE_RE = re.compile(r"\\(?:u[dD][89a-fA-F][0-9a-fA-F]{2}|U0000[dD][89a-fA-F][0-9a-fA-F]{2})")
_KEY_LINE_RE = re.compile(r"^ *(?:- +)*[?:](?: |$)")
_DOC_END_RE = re.compile(r"^\.\.\.(?: |$)")

# D6: most nested collections (block or flow, the root counts) Gate D accepts.
YAML_MAX_COLLECTION_DEPTH = 64
# D7: most code points from a mapping key's first code point to its `:` (both runtimes count code points).
YAML_MAX_KEY_CODE_POINTS = 512


def _strip_bom(text: str) -> str:
    return text[1:] if text.startswith("\ufeff") else text


def _has_forbidden_character(text: str) -> bool:
    return _FORBIDDEN_CHAR_RE.search(_strip_bom(text)) is not None


def _has_forbidden_line(text: str) -> bool:
    for raw in _strip_bom(text).split("\n"):
        line = raw[:-1] if raw.endswith("\r") else raw
        if _DOC_END_RE.match(line) or _KEY_LINE_RE.match(line):
            return True
    return False


def has_yaml_raw_hazard(text: str) -> bool:
    """Gate A: report a forbidden character, a surrogate escape, or a forbidden line shape.

    A1 characters (C0 controls including TAB, bare CR, DEL, C1, `U+2028`, `U+2029`, `U+FFFE`,
    `U+FFFF`, unpaired surrogates, a `U+FEFF` that is not the single first code point), A2
    surrogate escapes, A3 key-indicator lines, A4 `...` document-end lines.

    Args:
        text: Untrusted policy or rule-pack text (YAML, not JSON).

    Returns:
        `True` when the loader must reject the text.
    """
    return _has_forbidden_character(text) or _SURROGATE_ESCAPE_RE.search(text) is not None or _has_forbidden_line(text)


def has_yaml_directive(text: str) -> bool:
    """Gate B: report whether the raw text opens with a YAML `%` directive (rule C-13).

    Strips one leading `U+FEFF`, reads lines split on `\\n` and `\\r\\n` only (lazily, only the
    leading run), skips empty, `U+0020` / `U+0009`-only and `#` lines; the first other line
    decides: a `%` first code point is a reject.

    Args:
        text: Untrusted policy or rule-pack text.

    Returns:
        `True` when the loader must reject the text.
    """
    i = 1 if text.startswith("\ufeff") else 0
    n = len(text)
    while i < n:
        j = text.find("\n", i)
        if j < 0:
            j = n
        end = j - 1 if j > i and text[j - 1] == "\r" else j
        k = i
        while k < end and text[k] in " \t":
            k += 1
        if k < end and text[k] != "#":
            return text[i] == "%"
        i = j + 1
    return False


def has_explicit_yaml_tag(text: str, loader: type[yaml.SafeLoader] = yaml.SafeLoader) -> bool:
    """Gate C: report whether any node of the parse events carries an explicit tag.

    A `ScalarEvent`, `MappingStartEvent` or `SequenceStartEvent` reports `tag` only for an explicit
    tag (`!`, `!!`, `!<...>`, `!foo`); implicit resolution leaves it `None`. PyYAML's scanner
    raises on the empty verbatim tag `!<>`.

    Args:
        text: Untrusted policy or rule-pack text.
        loader: Loader class whose scanner and parser read the text.

    Returns:
        `True` when the loader must reject the text.

    Raises:
        yaml.YAMLError: The text is not valid YAML (the caller maps it).
    """
    for event in yaml.parse(text, Loader=loader):
        if isinstance(event, (yaml.ScalarEvent, yaml.MappingStartEvent, yaml.SequenceStartEvent)) and (
            event.tag is not None
        ):
            return True
    return False


def violates_yaml_structure(text: str, loader: type[yaml.SafeLoader] = yaml.SafeLoader) -> bool:
    """Gate D: report a node outside the portable subset, on the parse events (nothing composed).

    D1 quoted scalars on one line and not followed by `#`; D2 only empty one-line flow collections,
    not followed by `#`; D3 scalar keys; D4 no block scalars; D5 no anchors or aliases; D6 at most
    64 nested collections; D7 no mapping key whose span to its `:` holds more than 512 code points.

    Args:
        text: Untrusted policy or rule-pack text.
        loader: Loader class whose scanner and parser read the text.

    Returns:
        `True` when the loader must reject the text.

    Raises:
        yaml.YAMLError: The text is not valid YAML (the caller maps it).
    """
    return scan_yaml_events(text, loader, check_tags=False) is not None


def scan_yaml_events(
    text: str, loader: type[yaml.SafeLoader] = yaml.SafeLoader, *, check_tags: bool = True
) -> str | None:
    """Gates C and D in ONE pass over the `yaml.parse` events, leaving at the first violation.

    A deep or flow-heavy text is rejected at the first offending event (D2 at the first child of a
    flow collection, D6 at the 65th collection) instead of after the whole text is parsed.

    Args:
        text: Untrusted policy or rule-pack text.
        loader: Loader class whose scanner and parser read the text.
        check_tags: Also apply Gate C (an explicit tag).

    Returns:
        `"tag"` for a Gate C reject, `"structure"` for a Gate D reject, `None` when the text passes.

    Raises:
        yaml.YAMLError: The text is not valid YAML (the caller maps it).
    """
    # frame: [kind, next child is a key, flow style, start line]
    stack: list[list[object]] = []

    def on_node(ev: yaml.Event, is_scalar: bool) -> bool:
        if stack:
            frame = stack[-1]
            if frame[0] == "map":
                if frame[1]:
                    if not is_scalar:
                        return True  # D3
                    end = ev.end_mark.index
                    while text[end : end + 1] == " ":
                        end += 1
                    if text[end : end + 1] != ":":
                        end = ev.end_mark.index
                    if end - ev.start_mark.index > YAML_MAX_KEY_CODE_POINTS:
                        return True  # D7: key text plus the spaces before `:`
                frame[1] = not frame[1]
            if frame[2]:
                return True  # D2: a flow collection with a child, left at the first child
        return False

    for ev in yaml.parse(text, Loader=loader):
        if isinstance(ev, yaml.AliasEvent):
            return "structure"  # D5
        if isinstance(ev, (yaml.ScalarEvent, yaml.MappingStartEvent, yaml.SequenceStartEvent)):
            if check_tags and ev.tag is not None:
                return "tag"
            if ev.anchor is not None:
                return "structure"  # D5
        if isinstance(ev, yaml.ScalarEvent):
            if ev.style in ("|", ">"):
                return "structure"  # D4
            if on_node(ev, True):
                return "structure"
            if ev.style in ('"', "'"):
                if ev.start_mark.line != ev.end_mark.line:
                    return "structure"  # D1(a)
                if text[ev.end_mark.index : ev.end_mark.index + 1] == "#":
                    return "structure"  # D1(c)
        elif isinstance(ev, (yaml.MappingStartEvent, yaml.SequenceStartEvent)):
            if on_node(ev, False):
                return "structure"
            if len(stack) >= YAML_MAX_COLLECTION_DEPTH:
                return "structure"  # D6
            stack.append(
                ["map" if isinstance(ev, yaml.MappingStartEvent) else "seq", True, ev.flow_style, ev.start_mark.line]
            )
        elif isinstance(ev, (yaml.MappingEndEvent, yaml.SequenceEndEvent)):
            frame = stack.pop()
            if frame[2]:
                if frame[3] != ev.end_mark.line:
                    return "structure"  # D2
                if text[ev.end_mark.index : ev.end_mark.index + 1] == "#":
                    return "structure"  # D2 hash-adjacent
    return None
