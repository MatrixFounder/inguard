"""Live sidecar on a byte-level BPE fixture, Python clients (Task 002-22, R-10, AC-10.10, AC-10.12).

A byte-level BPE tokenizer turns every non-ASCII code point into several byte tokens that share one
`[cp, cp + 1]` offset pair; one merge (`¢` + `å`) makes a token whose pair spans 漢字 and overlaps its
neighbours partially. `windows` and the tokenizer client must merge those tokens into atoms,
so a cut never falls inside a code point's tokens. The fixture is `build_synthetic_model_dir(root,
"bpe")`. CI (gate 5) builds it once and exports `INGUARD_BPE_MODEL_DIR`,
`INGUARD_BPE_MODEL_SHA256` and `INGUARD_BPE_TOKENIZER_SHA256`; with all three set the tests use
that directory, with none set they build their own into a temp directory. A partial set is a
configuration error, not a silent fallback.

TS twin: `ts/test/sidecar-bpe.test.mjs`. Both read the text, the budgets and the expected chunk
bounds from `synthetic/bpe_windows.json` (one shared expected vector).
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
import contextlib
import dataclasses
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from typing import Any

from _sidecar_ready import wait_ready
from synthetic.make_synthetic_onnx import SyntheticModelArtifacts, build_synthetic_model_dir
import httpx
import pytest

from inguard.detectors.http import SidecarTokenizer, WindowsOptions, windows
from inguard.detectors.types import Doc, Unit

PY_DIR = Path(__file__).resolve().parents[1]
VECTOR = json.loads((Path(__file__).parent / "synthetic" / "bpe_windows.json").read_text("utf-8"))
ENV_NAMES = ("INGUARD_BPE_MODEL_DIR", "INGUARD_BPE_MODEL_SHA256", "INGUARD_BPE_TOKENIZER_SHA256")
MODEL_REL_PATH = "onnx/model_quantized.onnx"
SAMPLE = "ok 😀 ё 漢字 done"


# ------------------------------------------------------------------ fixture resolution


def resolve_bpe_fixture(
    environ: Mapping[str, str], work: Path
) -> tuple[SyntheticModelArtifacts, str]:
    """`(artifacts, "env" | "built")`: the CI fixture when all three variables are set, else a fresh build."""
    present = [n for n in ENV_NAMES if environ.get(n)]
    if not present:
        return build_synthetic_model_dir(work, "bpe"), "built"
    if len(present) != len(ENV_NAMES):
        missing = [n for n in ENV_NAMES if n not in present]
        raise RuntimeError(f"BPE fixture override is partial, missing {missing}")
    model_dir = Path(environ[ENV_NAMES[0]])
    return (
        SyntheticModelArtifacts(
            model_dir=model_dir,
            model_path=model_dir / MODEL_REL_PATH,
            model_rel_path=MODEL_REL_PATH,
            tokenizer_path=model_dir / "tokenizer.json",
            model_sha256=environ[ENV_NAMES[1]],
            tokenizer_sha256=environ[ENV_NAMES[2]],
        ),
        "env",
    )


# ------------------------------------------------------------------ live loopback sidecar


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _stop(proc: subprocess.Popen[bytes], log: Any) -> None:
    """Stop our own child by its handle only."""
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    log.close()


@contextlib.contextmanager
def live_sidecar(art: SyntheticModelArtifacts, work: Path) -> Iterator[str]:
    """Start the sidecar on port 0 (a free port, retried on a lost race); ready = `/healthz` digest."""
    last = ""
    for attempt in range(5):
        port = _free_port()
        env = {
            **os.environ,
            "INGUARD_MODEL_DIR": str(art.model_dir),
            "INGUARD_MODEL_FILE": art.model_rel_path,
            "INGUARD_MODEL_SHA256": art.model_sha256,
            "INGUARD_TOKENIZER_SHA256": art.tokenizer_sha256,
            "PYTHONPATH": str(PY_DIR),
        }
        log_path = work / f"bpe-sidecar-{attempt}.log"
        log = log_path.open("wb")
        proc = subprocess.Popen(
            [sys.executable, "-m", "inguard.sidecar", "--port", str(port)],
            env=env,
            stdout=log,
            stderr=log,
            stdin=subprocess.DEVNULL,
        )
        url = f"http://127.0.0.1:{port}"
        try:
            ready = wait_ready(
                url,
                art.model_sha256,
                timeout_s=60,
                alive=lambda p=proc: p.poll() is None,
                log_path=log_path,
            )
        except BaseException:  # a malformed env digest (ValueError) or Ctrl-C: never leave the child running
            _stop(proc, log)
            raise
        if ready:
            try:
                yield url
            finally:
                _stop(proc, log)
            return
        exited = proc.poll() is not None  # an early exit is a lost port race: retry; a live, unready child is not
        last = log_path.read_text(errors="replace")
        _stop(proc, log)
        if not exited:
            break
    raise RuntimeError(f"sidecar did not start: {last}")


@pytest.fixture(scope="module")
def live(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    work = tmp_path_factory.mktemp("bpe-live")
    art, _ = resolve_bpe_fixture(os.environ, work)
    with live_sidecar(art, work) as url:
        yield url


def _tokenize_offsets(url: str, text: str) -> list[list[int]]:
    r = httpx.post(
        f"{url}/v1/tokenize", json={"texts": [text], "return_offsets": True}, timeout=30
    )
    assert r.status_code == 200, r.text
    return r.json()["offsets"][0]


# ------------------------------------------------------------------ TC-UNIT-01


def test_unit_bpe_tokenizer_json_is_byte_level_bpe(tmp_path: Path) -> None:
    """TC-UNIT-01: model type BPE, ByteLevel pre-tokenizer and decoder, ids below 2**24."""
    art = build_synthetic_model_dir(tmp_path, "bpe")
    data = json.loads(art.tokenizer_path.read_text("utf-8"))
    assert data["model"]["type"] == "BPE"
    assert data["pre_tokenizer"]["type"] == "ByteLevel"
    assert data["decoder"]["type"] == "ByteLevel"
    ids = data["model"]["vocab"].values()
    assert len(set(ids)) == len(data["model"]["vocab"]) and max(ids) < 2**24
    assert data["post_processor"] is None  # no special tokens: overhead 0


def test_unit_wordpiece_default_digests_unchanged(tmp_path: Path) -> None:
    """TC-UNIT-01: the default (WordPiece) output did not move; `"wordpiece"` equals the default."""
    default = build_synthetic_model_dir(tmp_path / "a")
    explicit = build_synthetic_model_dir(tmp_path / "b", "wordpiece")
    # The tokenizer digest is the tokenizers==0.23.3 serialization (pyproject and ci/locks pin it). A deliberate
    # tokenizers bump that moves it re-pins here only; the BPE digest is never pinned (computed at build time).
    assert (
        default.model_sha256
        == "8a66745dd7c3260386e96d0276003d53a1cbff134a29074e2c7d87f81ffed6d2"
    )
    assert (
        default.tokenizer_sha256
        == "313f968b4ad653dfb7bdf081366a661ddc0698385eede075ba40899e0d6593a5"
    )
    assert (explicit.model_sha256, explicit.tokenizer_sha256) == (
        default.model_sha256,
        default.tokenizer_sha256,
    )
    data = json.loads(default.tokenizer_path.read_text("utf-8"))
    assert data["model"]["type"] == "WordPiece"


def test_unit_bpe_build_is_deterministic_across_processes(tmp_path: Path) -> None:
    """Same bytes on every build, also across interpreters with different hash seeds."""
    code = (
        "import sys; from pathlib import Path; "
        "from synthetic.make_synthetic_onnx import build_synthetic_model_dir as b; "
        "a = b(Path(sys.argv[1]), 'bpe'); print(a.model_sha256, a.tokenizer_sha256)"
    )
    seen = set()
    for seed in ("1", "2", "random"):
        out = subprocess.run(
            [sys.executable, "-c", code, str(tmp_path / f"seed-{seed}")],
            cwd=Path(__file__).parent,
            env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(PY_DIR)},
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        ).stdout
        seen.add(out.strip())
    assert len(seen) == 1
    art = build_synthetic_model_dir(tmp_path / "in-process", "bpe")
    assert seen == {f"{art.model_sha256} {art.tokenizer_sha256}"}


@pytest.mark.parametrize("kw", [{"truncation_max_length": 8}, {"padding": True}, {"bos_only": True}])
def test_unit_bpe_rejects_wordpiece_only_options(tmp_path: Path, kw: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="wordpiece"):
        build_synthetic_model_dir(tmp_path, "bpe", **kw)


def test_unit_unknown_tokenizer_kind_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="tokenizer must be"):
        build_synthetic_model_dir(tmp_path, "unigram")  # type: ignore[arg-type]


def test_live_sidecar_stops_its_child_when_readiness_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    art = build_synthetic_model_dir(tmp_path, "bpe")
    bad = dataclasses.replace(art, model_sha256=art.model_sha256.upper())  # sidecar accepts it, wait_ready does not
    seen: list[subprocess.Popen[bytes]] = []
    real = subprocess.Popen

    def launch(*a: Any, **k: Any) -> subprocess.Popen[bytes]:
        proc = real(*a, **k)
        if "inguard.sidecar" in a[0]:  # count only the sidecar launch
            seen.append(proc)
        return proc

    monkeypatch.setattr(subprocess, "Popen", launch)
    try:
        with pytest.raises(ValueError), live_sidecar(bad, tmp_path):
            pass
        assert len(seen) == 1, seen
        assert seen[0].poll() is not None, "live_sidecar left its sidecar running"
    finally:
        for p in seen:  # a regression must not leave the sidecar running: stop it by its own handle
            if p.poll() is None:
                p.kill()
                p.wait(timeout=10)


# ------------------------------------------------------------------ env override and fallback


def test_unit_env_override_and_fallback_resolution(tmp_path: Path) -> None:
    built = build_synthetic_model_dir(tmp_path / "ci", "bpe")
    env = {
        "INGUARD_BPE_MODEL_DIR": str(built.model_dir),
        "INGUARD_BPE_MODEL_SHA256": built.model_sha256,
        "INGUARD_BPE_TOKENIZER_SHA256": built.tokenizer_sha256,
    }
    art, source = resolve_bpe_fixture(env, tmp_path / "unused")
    assert source == "env" and art.model_dir == built.model_dir
    assert not (tmp_path / "unused").exists()  # the override builds nothing
    art, source = resolve_bpe_fixture({}, tmp_path / "own")
    assert source == "built" and art.model_dir.is_relative_to(tmp_path / "own")
    for name in env:
        partial = {k: v for k, v in env.items() if k != name}
        with pytest.raises(RuntimeError, match="partial"):
            resolve_bpe_fixture(partial, tmp_path / "x")


@pytest.mark.parametrize("path", ["env", "built"])
def test_e2e_both_fixture_paths_start_a_ready_sidecar(
    path: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both paths, whatever the ambient environment: a sidecar becomes ready on the fixture digest."""
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    environ: dict[str, str] = {}
    if path == "env":
        pre = build_synthetic_model_dir(tmp_path / "ci", "bpe")
        environ = {
            ENV_NAMES[0]: str(pre.model_dir),
            ENV_NAMES[1]: pre.model_sha256,
            ENV_NAMES[2]: pre.tokenizer_sha256,
        }
    art, source = resolve_bpe_fixture(environ, tmp_path / "own")
    assert source == path
    with live_sidecar(art, tmp_path) as url:
        r = httpx.get(f"{url}/healthz", timeout=10)
        assert r.json()["model_sha256"] == art.model_sha256
        assert _tokenize_offsets(url, "ok")[0] == [0, 2]


# ------------------------------------------------------------------ TC-E2E-01


def test_e2e_tokenize_offsets_are_code_point_pairs(live: str) -> None:
    """TC-E2E-01 (AC-10.10): offsets are code-point pairs in range; none splits the emoji."""
    pairs = _tokenize_offsets(live, SAMPLE)
    n = len(SAMPLE)  # Python str: code points
    assert n == 14 and len(SAMPLE.encode("utf-8")) > n
    assert pairs and all(
        isinstance(a, int) and isinstance(b, int) and 0 <= a <= b <= n for a, b in pairs
    )
    emoji = SAMPLE.index("😀")
    for a, b in pairs:
        assert not (a < emoji < b) and not (a < emoji + 1 < b), "a pair splits the emoji"
    on_emoji = [p for p in pairs if p[0] <= emoji < p[1]]
    assert len(on_emoji) == 4 and all(p == [emoji, emoji + 1] for p in on_emoji)  # 4 UTF-8 bytes
    i = SAMPLE.index("ё")  # byte tokens of one code point share a pair
    assert [p for p in pairs if p[0] <= i < p[1]] == [[i, i + 1]] * 2
    h = SAMPLE.index("漢")  # partial overlap: the ("¢", "å") token spans the last byte of 漢 and the first of 字
    assert [p for p in pairs if h <= p[0] and p[1] <= h + 2 and p[0] < p[1]] == (
        [[h, h + 1]] * 2 + [[h, h + 2]] + [[h + 1, h + 2]] * 2
    )


# ------------------------------------------------------------------ TC-E2E-02


def _cp_overlap_tokens(pairs: list[list[int]], lo: int, hi: int) -> int:
    return sum(1 for a, b in pairs if a >= lo and b <= hi)


async def _chunk_bounds(url: str, text: str) -> list[tuple[int, int]]:
    tok = SidecarTokenizer(url, timeout_ms=30000)
    doc = Doc(channel="transcript", units=(Unit(i=0, text=text),))
    ws = await windows(
        doc,
        WindowsOptions(
            tokenizer=tok, max_tokens=VECTOR["maxTokens"], overlap_tokens=VECTOR["overlapTokens"]
        ),
    )
    bounds = []
    for w in ws:
        assert w.unit_from == w.unit_to == 0
        assert w.sub_char_from is not None and w.sub_char_to is not None
        assert w.text == text[w.sub_char_from : w.sub_char_to]
        assert w.token_count <= VECTOR["maxTokens"]
        bounds.append((w.sub_char_from, w.sub_char_to))
    return bounds


def chunk_problems(
    text: str, bounds: list[tuple[int, int]], pairs: list[list[int]], max_tokens: int, overlap: int
) -> list[str]:
    """Structural rules of TC-E2E-02, judged from the full-text offsets (not from the client)."""
    n = len(text)
    out: list[str] = []
    if len(bounds) < 3:
        out.append(f"fewer than 3 chunks: {len(bounds)}")
    if not bounds or bounds[0][0] != 0 or bounds[-1][1] != n:
        out.append("chunks do not cover the text from 0 to the end")
    for k, (a, b) in enumerate(bounds):
        if not (0 <= a < b <= n):
            out.append(f"chunk {k} bounds {(a, b)} not a code-point range of the text")
        if _cp_overlap_tokens(pairs, a, b) > max_tokens:
            out.append(f"chunk {k} holds more than {max_tokens} tokens")
        for cut in (a, b):  # a cut inside a token's own span
            if any(f < cut < t for f, t in pairs):
                out.append(f"chunk {k} cut {cut} falls inside a token span")
        if k:
            pa, pb = bounds[k - 1]
            if not (pa < a <= pb and pb < b):
                out.append(f"chunk {k} does not advance without a gap or a repeat: {(a, b)}")
            elif _cp_overlap_tokens(pairs, a, pb) > overlap:
                out.append(f"chunk {k} duplicates more than {overlap} tokens")
    return out


async def test_e2e_windows_chunks_on_code_point_boundaries(live: str) -> None:
    """TC-E2E-02 (AC-10.10): >= 3 chunks, cuts on code points, tiling with overlap only, shared vector."""
    text = VECTOR["text"]
    bounds = await _chunk_bounds(live, text)
    pairs = _tokenize_offsets(live, text)
    problems = chunk_problems(text, bounds, pairs, VECTOR["maxTokens"], VECTOR["overlapTokens"])
    assert problems == []
    assert [list(b) for b in bounds] == VECTOR["bounds"]
