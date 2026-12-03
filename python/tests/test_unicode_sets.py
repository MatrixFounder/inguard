"""Task 002-21 review fixes: the shared Unicode sets are the ones the library really uses."""

from __future__ import annotations

from inguard import _redos, _unicode_sets, tool_policy

SURROGATES = range(0xD800, 0xE000)
WS = {cp for lo, hi in _unicode_sets.WHITESPACE_EXACT_INTERVALS for cp in range(lo, hi + 1)}


def test_library_binds_the_shared_objects() -> None:
    assert _redos._WHITESPACE_EXACT_INTERVALS is _unicode_sets.WHITESPACE_EXACT_INTERVALS
    assert tool_policy._is_trimmable is _unicode_sets.is_trimmable


def test_portable_s_and_S_equal_the_intervals_over_every_code_point() -> None:
    s_re = _redos.compile_portable_ecma_regex(r"^\s$")
    big_s_re = _redos.compile_portable_ecma_regex(r"^\S$")
    in_class = _redos.compile_portable_ecma_regex(r"^[\s]$")
    in_class_neg = _redos.compile_portable_ecma_regex(r"^[\S]$")
    for cp in range(0x110000):
        ch = chr(cp)
        want = cp in WS
        assert bool(s_re.match(ch)) is want, hex(cp)
        assert bool(big_s_re.match(ch)) is (not want), hex(cp)
        assert bool(in_class.match(ch)) is want, hex(cp)
        assert bool(in_class_neg.match(ch)) is (not want), hex(cp)


def test_lang_trim_re_equals_the_intervals_over_every_code_point() -> None:
    for cp in range(0x110000):
        ch = chr(cp)
        assert (_redos._LANG_TRIM_RE.sub("", ch) == "") is (cp in WS), hex(cp)


def test_tool_policy_translator_equals_the_shared_one_over_every_code_point() -> None:
    patterns = [r"^\s$", r"^\S$", r"^[\s]$", r"^[\S]$", r"^[^\s]$", r"^[^\S]$", r"^[a\s]$", r"^\s+$"]
    for pat in patterns:
        mine = tool_policy._compile_portable_ecma_regex(pat)
        shared = _redos.compile_portable_ecma_regex(pat)
        for cp in range(0x110000):
            ch = chr(cp)
            assert bool(mine.match(ch)) is bool(shared.match(ch)), (pat, hex(cp))
    ws = tool_policy._compile_portable_ecma_regex(r"^\s$")
    nonws = tool_policy._compile_portable_ecma_regex(r"^[\S]$")
    for cp in range(0x110000):
        assert bool(ws.match(chr(cp))) is (cp in WS), hex(cp)
        assert bool(nonws.match(chr(cp))) is (cp not in WS), hex(cp)


def test_every_hand_held_copy_of_js_s_equals_the_shared_intervals() -> None:
    import re

    from inguard import output, rules, secrets

    assert set(map(ord, output._WS_CHARS)) == WS
    ws_class = re.compile("[" + output._WS + "]")
    space_re = output._UNICODE_SPACE_RE
    assert rules._WS_SET == WS
    for cp in range(0x110000):
        ch = chr(cp)
        assert bool(ws_class.match(ch)) is (cp in WS), hex(cp)
        assert bool(space_re.match(ch)) is (cp in WS and cp >= 0x80), hex(cp)
        assert secrets._is_ecma_ws(cp) is (cp in WS), hex(cp)
