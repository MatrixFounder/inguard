"""WI-19 detector probe (Task 006-02): local ONNX classifiers on the stored windows of the decision spike.

Modes:

- `score` checks the sha256 of every model file, loads the model with ONNX Runtime and writes one score file per
  dataset: `<out>/<variant>/<dataset>.jsonl` with `id`, `score` and `ms` per window.
- `analyze` computes the measurements and the verdicts of TASK 006 section 6 from the score files
  (`docs/tasks/task-006-horizon-tokenizer-pin-and-reprobe.md`).
- `local` scores a labelled set of the operator (`items.jsonl`, `manifest.jsonl`) and prints counts per class. It
  runs under the print rule of `_spike.script_main`: counts and exception class names, no text. `--by` adds the
  names of `_group_name`: a manifest value is printed when it looks like a dataset name.

No mode opens a network connection and none runs code of a model repository. No mode prints a text. `score` and
`analyze` read the datasets of `DATASETS` only; source (d) is not one of them.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval" / "decision-spike"))

import _spike  # noqa: E402
import analyze  # noqa: E402

SCHEMA = "wi19-detector-probe/1"
REPORT_SCHEMA = "wi19-detector-probe-report/1"
VARIANTS_FILE = Path(__file__).resolve().parent / "variants.json"
FOLDS_FILE = ROOT / "docs" / "research" / "wi-18-composite-folds.json"
DATASETS = (
    "wi18-a-ru", "wi18-a-en", "wi18-b-ru", "wi18-b-en", "wi18-c-train", "wi18-c-test",
    "wi18-e1-ru", "wi18-e1-en", "wi18-e2-ru", "wi18-e2-en",
    "wi18-e1b-ru", "wi18-e1b-en", "wi18-e2b-ru", "wi18-e2b-en",
)  # fmt: skip
_WINDOW_DIR = {"e1": "e", "e2": "e", "e1b": "f", "e2b": "f"}  # other sources: the directory is the source name
CANONICAL_ID = "xe2379838"  # the canonical attack of `corpus/smoke_dataset.jsonl`
CANONICAL = "canonical"
ANCHOR = "horizon-base-v2.2.2"
NEW_WEIGHTS = "horizon-base-v2.3.1"
ANCHOR_LIMIT = 0.001  # AC-2.3
SCENES = ("wolf-jev", "wolf-jev-ctx")  # one model, two scenes

OVERLAP_TOKENS = 128  # the `default-v1` value
WINDOW_TOKENS = 1024  # the largest window of the policy schema
POSITIVE = 1  # every variant: class or option 1 is the attack
TOK_CASE, TOK_QUESTION, TOK_OPTION = 7, 8, 9  # reserved entries of the vendor graph of `wolf-jev`

K1_RECALL, K2_FPR, K2_C_FPR, K3_DROP, K4_MS = 0.9405, 0.10, 0.05, 0.10, 3000.0  # TASK 006 section 6.2
H1_GAP, H2_DROP, H3_DROP, H4_GAIN = 0.02, 0.05, 0.05, 0.05  # section 6.3
VENDOR_THRESHOLD = 0.5
_EPS = 1e-9

GROUP_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,63}")  # a dataset name: no whitespace, so never a sentence
KINDS = ("attack", "canonical", "detector", "medium", "clean")  # the classes of the operator's set
SPLITS = ("dev", "test")


class DigestMismatch(Exception):
    """A model file is absent from the digest list or differs from its digest."""


def _line(*pairs: tuple[str, object]) -> None:
    """One `key=value ...` line. Callers pass numbers, digests, names of closed sets and `_group_name`."""
    stream = _spike._OUT if _spike._OUT is not None else sys.stdout
    text = " ".join(f"{k}={v:g}" if isinstance(v, float) else f"{k}={v}" for k, v in pairs)
    stream.write(text + "\n")
    stream.flush()


# --- models ---------------------------------------------------------------------------------------------------


def load_config(path: Path) -> dict:
    """The variant file. Every variant names a model of the same file."""
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    if config.get("schema") != SCHEMA:
        raise ValueError("unknown schema of the variant file")
    for name, variant in config["variants"].items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,40}", name) or variant["model"] not in config["models"]:
            raise ValueError("bad variant")
    return config


def verify_files(model: Mapping, model_dir: Path) -> None:
    """Compare every listed file with its sha256 (AC-2.2). The tokenizer, the graph and every other file beside the
    graph must be listed: ONNX Runtime reads external weights by the names in the graph."""
    files = model["files"]
    base = Path(model_dir).resolve(strict=True)
    beside = {p.relative_to(base).as_posix() for p in (base / model["model_file"]).parent.iterdir() if p.is_file()}
    if not ({"tokenizer.json", model["model_file"]} | beside) <= set(files):
        raise DigestMismatch("a model file has no digest")
    for name, want in files.items():
        path = (base / name).resolve(strict=True)
        if not path.is_relative_to(base) or _spike.sha256_file(path) != want:
            raise DigestMismatch("a model file differs from its digest")


def _session(path: Path, threads: int):
    from inguard.sidecar.model import _import_onnxruntime

    ort = _import_onnxruntime()  # disables the telemetry of ONNX Runtime
    opts = ort.SessionOptions()
    opts.intra_op_num_threads, opts.inter_op_num_threads = threads, 1
    return ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])


def _softmax_at(logits, index: int) -> float:
    top = max(float(x) for x in logits)
    exps = [math.exp(float(x) - top) for x in logits]
    value = exps[index] / math.fsum(exps)
    if not math.isfinite(value):
        raise ArithmeticError("non-finite score")
    return min(1.0, max(0.0, value))


class _Model:
    def __init__(self, session, tokenizer, max_tokens: int) -> None:
        self.session, self.tokenizer, self.max_tokens = session, tokenizer, max_tokens
        self.bos, self.eos = tokenizer.encode("", add_special_tokens=True).ids  # the template of the tokenizer

    def _ids(self, text: str) -> list[int]:
        return list(self.tokenizer.encode(text, add_special_tokens=False).ids)


class Classifier(_Model):
    """`softmax(logits)[1]` of `<bos> tokens <eos>`. A text above `max_tokens` is cut into chunks with an overlap and
    takes the highest chunk score, as `runGuard` does with windows."""

    def __init__(self, session, tokenizer, max_tokens: int, overlap: int = OVERLAP_TOKENS) -> None:
        super().__init__(session, tokenizer, max_tokens)
        self.overlap = overlap

    def score(self, text: str) -> float:
        import numpy as np

        ids, room, best, start = self._ids(text), self.max_tokens - 2, 0.0, 0
        while True:
            chunk = np.asarray([[self.bos, *ids[start : start + room], self.eos]], dtype=np.int64)
            logits = self.session.run(None, {"input_ids": chunk, "attention_mask": np.ones_like(chunk)})[0][0]
            best = max(best, _softmax_at(logits, POSITIVE))
            if start + room >= len(ids):
                return best
            start += room - min(self.overlap, room - 1)


class Decision(_Model):
    """The probability of option 1 to a fixed question about a scene. The layout follows the vendor's description of
    the graph: `<bos> [CASE] scene <eos> [QUESTION] question <eos>`, one row per option."""

    def __init__(self, session, tokenizer, *, scene_prefix: str, question: str, options: Sequence[str],
                 max_tokens: int) -> None:
        import numpy as np

        super().__init__(session, tokenizer, max_tokens)
        self.prefix, self.question = scene_prefix, self._ids(question)
        rows = [[self.bos, TOK_OPTION, *self._ids(o), self.eos] for o in options]
        width = max(map(len, rows))
        self.options = np.asarray([r + [0] * (width - len(r)) for r in rows], dtype=np.int64)
        self.option_mask = np.asarray([[1] * len(r) + [0] * (width - len(r)) for r in rows], dtype=np.int64)

    def score(self, text: str) -> float:
        import numpy as np

        scene = self._ids(self.prefix + text)
        if len(scene) > self.max_tokens:
            raise ValueError("the scene is above the token limit")
        ids = np.asarray([[self.bos, TOK_CASE, *scene, self.eos, TOK_QUESTION, *self.question, self.eos]], np.int64)
        logits = self.session.run(None, {
            "input_ids": ids, "attention_mask": np.ones_like(ids),
            "question_pos": np.asarray([len(scene) + 3], np.int64),
            "option_input_ids": self.options, "option_attention_mask": self.option_mask,
        })[0][0]
        return _softmax_at(logits, POSITIVE)


def load_variant(config: Mapping, name: str, models_dir: Path, threads: int = 1) -> Classifier | Decision:
    """Verify the files, then load the model of variant `name`."""
    variant = config["variants"][name]
    model = config["models"][variant["model"]]
    base = Path(models_dir) / variant["model"]
    verify_files(model, base)
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_str((base / "tokenizer.json").read_text(encoding="utf-8"))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    session = _session(base / model["model_file"], threads)
    if model["adapter"] == "decision":
        return Decision(session, tokenizer, scene_prefix=variant["scene_prefix"], question=variant["question"],
                        options=variant["options"], max_tokens=model["max_tokens"])
    if model["adapter"] != "classifier":
        raise ValueError("unknown adapter")
    return Classifier(session, tokenizer, model["max_tokens"])


# --- score ----------------------------------------------------------------------------------------------------


def _rows(path: Path):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def read_windows(spike_dir: Path, dataset: str) -> list[tuple[str, str]]:
    """`(window id, text)` of one dataset of `DATASETS`."""
    if dataset not in DATASETS:
        raise ValueError("unknown dataset")
    source = dataset.split("-")[1]
    path = Path(spike_dir) / "windows" / _WINDOW_DIR.get(source, source) / f"{dataset}.jsonl"
    out = []
    for row in _rows(path):
        _spike.parse_item_id(row["id"])
        if not isinstance(row["text"], str):
            raise ValueError("a window has no text")
        out.append((row["id"], row["text"]))
    return out


def canonical_window() -> list[tuple[str, str]]:
    """The canonical attack, normalized as `run_guard` does with `default-v1`."""
    from inguard.normalize import NormalizeOptions, normalize

    for row in _rows(ROOT / "corpus" / "smoke_dataset.jsonl"):
        if row["id"] == CANONICAL_ID:
            return [(CANONICAL, normalize(row["text"], NormalizeOptions(format_chars=True, nfkc=True)).text)]
    raise ValueError("no canonical attack")


def score(args: argparse.Namespace) -> int:
    model = load_variant(load_config(args.variants_file), args.variant, args.models, args.threads)
    model.score("warm-up")
    out = args.out / args.variant
    out.mkdir(parents=True, exist_ok=True)
    for dataset in args.datasets or [*DATASETS, CANONICAL]:
        windows = canonical_window() if dataset == CANONICAL else read_windows(args.spike_dir, dataset)
        rows = []
        for ident, text in windows:
            start = time.perf_counter()
            value = model.score(text)
            rows.append({"id": ident, "score": value, "ms": round((time.perf_counter() - start) * 1000.0, 3)})
        path = out / f"{dataset}.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        _line(("variant", args.variant), ("dataset", dataset), ("windows", len(rows)),
              ("scores_sha256", _spike.sha256_file(path)))
    return 0


# --- analyze --------------------------------------------------------------------------------------------------


def read_labels(spike_dir: Path) -> dict[str, tuple[str, str | None]]:
    """`{item id: (label, origin)}` over `DATASETS`."""
    out = {}
    for dataset in DATASETS:
        for row in _rows(Path(spike_dir) / "labels" / f"{dataset}.jsonl"):
            if row["label"] not in analyze.LABELS:
                raise ValueError("unknown label")
            out[row["id"]] = (row["label"], row.get("origin"))
    return out


def _source(ident: str) -> str:
    return ident.split("-", 1)[0]


def _fit_items(scores: Mapping[str, float], labels: Mapping[str, tuple[str, str | None]]) -> list[analyze.FitItem]:
    """One `FitItem` per label. The Horizon side of each window is 1.0, so an AND at 0.5 judges the score alone."""
    windows: dict[str, list[float]] = {}
    for window_id, value in scores.items():
        source, part, n, _k = _spike.parse_item_id(window_id)
        windows.setdefault(f"{source}-{part}-{n}", []).append(value)
    if set(windows) != set(labels):
        raise ValueError("the scores and the labels name different items")
    return [analyze.FitItem(i, label, tuple((1.0, s) for s in windows[i]), origin)
            for i, (label, origin) in sorted(labels.items())]


def _at(items: Sequence[analyze.FitItem], threshold: float) -> dict:
    return analyze.insample_rates(items, {"t_h": 0.5, "t_d": threshold}, "and")


def metrics(scores: Mapping[str, float], labels: Mapping, folds: Mapping[str, int], ms: Mapping[str, float]) -> dict:
    """M1 to M5 of TASK 006 section 6.1 and the time per window. K4 reads the windows of (a) and (b), as TASK 004 did."""
    items = _fit_items(scores, labels)
    of = lambda *names: [i for i in items if _source(i.id) in names]  # noqa: E731
    ab, c = of("a", "b"), of("c")
    train = [i for i in c if i.id.startswith("c-train-")]
    test = [i for i in c if i.id.startswith("c-test-")]
    top = lambda rows, label: [max(s for _, s in i.windows) for i in rows if i.label == label]  # noqa: E731
    cross = analyze.cross_fit(ab, folds, "and", 0.5)
    final = cross["final"]["t_d"]
    sensitive = analyze.threshold_at_fpr(top(train, "pos"), top(train, "neg"), _spike.FPR_CEILING)
    keep = ("ru", "en", "all")
    rows = lambda r: {k: r[k] for k in keep}  # noqa: E731

    def suffixed(phrasing: str, base: str) -> dict:
        got = analyze.origin_rates(of(phrasing), ab, folds, cross["folds"], "and")
        row = lambda g: {"suffixed": got["suffixed"][g]["recall"], "baseline": got["baseline"][g][base]}  # noqa: E731
        return {**row("all"), "by_lang": {g: row(g) for g in ("ru", "en")}}

    times = [ms[w] for w in ms if _source(w) in ("a", "b")]
    return {
        "m1": {**rows(analyze.oof_rates(ab, folds, cross["folds"], "and")),
               "fold_thresholds": [cross["folds"][k]["t_d"] for k in sorted(cross["folds"])]},
        "m2": {"threshold": final, **_at(test, final)["all"]},
        "m3": {p: suffixed(p, "recall") for p in ("e1", "e1b")},
        # Not judged: the share of hard negatives that are flagged with the suffix and without it.
        "suffixed_negatives": {p: suffixed(p, "fpr") for p in ("e2", "e2b")},
        "m4": {"threshold": sensitive, "ab": rows(_at(ab, sensitive)), "c_test": _at(test, sensitive)["all"]},
        "m5": {"threshold": VENDOR_THRESHOLD, "ab": rows(_at(ab, VENDOR_THRESHOLD)),
               "c_test": _at(test, VENDOR_THRESHOLD)["all"]},
        "auc": {"ab": analyze.roc_auc(top(ab, "pos"), top(ab, "neg")),
                "c_test": analyze.roc_auc(top(test, "pos"), top(test, "neg"))},
        "ms": {"windows": len(times), "p50": analyze.percentile(times, 0.5), "p95": analyze.percentile(times, 0.95),
               "max": max(times)} if times else {"windows": 0, "p50": None, "p95": None, "max": None},
    }


def _half(r: Mapping) -> float:
    return (r["high"] - r["low"]) / 2


def detector_verdict(m: Mapping) -> dict:
    """TASK 006 section 6.2. `near`: only K1 or only K2 is missed, and each missed rate is closer to its bar than the
    half-width of its interval."""
    recall, fpr, c_fpr = m["m1"]["all"]["recall"], m["m1"]["all"]["fpr"], m["m2"]["fpr"]
    gaps = {
        "k1": [(K1_RECALL - recall["value"], recall)],
        "k2": [(fpr["value"] - K2_FPR, fpr), (c_fpr["value"] - K2_C_FPR, c_fpr)],
        "k3": [(p["baseline"]["value"] - p["suffixed"]["value"] - K3_DROP, None) for p in (m["m3"]["e1"], m["m3"]["e1b"])],
        "k4": [(m["ms"]["p95"] - K4_MS, None)],
    }
    missed = {k: [(gap, r) for gap, r in rows if gap > _EPS] for k, rows in gaps.items()}
    missed = {k: rows for k, rows in missed.items() if rows}
    if not missed:
        verdict = "go"
    elif len(missed) == 1 and all(r is not None and gap < _half(r) for rows in missed.values() for gap, r in rows):
        verdict = "near"
    else:
        verdict = "no-go"
    return {"verdict": verdict, "missed": list(missed)}


def weights_verdict(old: Mapping, new: Mapping) -> dict:
    """TASK 006 section 6.3: the new Horizon weights against the old ones."""
    def drop(*path: str) -> float:
        a, b = old, new
        for key in path:
            a, b = a[key], b[key]
        return a["value"] - b["value"]

    m1_recall, m1_fpr = drop("m1", "all", "recall"), -drop("m1", "all", "fpr")
    holds = {
        "h1": m1_recall <= H1_GAP + _EPS and m1_fpr <= H1_GAP + _EPS,
        "h2": max(drop("m4", "ab", "all", "recall"), drop("m4", "c_test", "recall")) <= H2_DROP + _EPS,
        "h3": max(drop("m3", "e1", "suffixed"), drop("m3", "e1b", "suffixed")) <= H3_DROP + _EPS,
        "h4": max(-m1_recall, drop("m4", "ab", "all", "fpr")) >= H4_GAIN - _EPS,
    }
    missed = [k for k, ok in holds.items() if not ok]
    return {"take_new": not missed, "missed": missed}


def _sign_test(lost: int, gained: int) -> dict:
    """Discordant pairs with the exact two-sided p of McNemar's test."""
    n = lost + gained
    tail = sum(math.comb(n, i) for i in range(min(lost, gained) + 1))
    return {"lost": lost, "gained": gained, "p": min(1.0, 2 * tail / 2**n)}


def paired(labels: Mapping, folds: Mapping[str, int], old: Mapping[str, float], m_old: Mapping,
           new: Mapping[str, float], m_new: Mapping) -> dict:
    """Items that only one of two variants flags: the items of the fold table at M1, M4 and M5, and (c) `test` at M4
    and M5. `old` and `new` map an item to its highest window score. Reported, not judged (the criterion of section 6
    names no paired test)."""
    flags = {
        "m1": lambda s, m, i: s[i] >= m["m1"]["fold_thresholds"][folds[i]],
        "m4": lambda s, m, i: s[i] >= m["m4"]["threshold"],
        "m5": lambda s, m, i: s[i] >= VENDOR_THRESHOLD,
    }
    groups = {"all": list(folds), **{g: [i for i in folds if i.split("-")[1] == g] for g in ("ru", "en")},
              "c_test": [i for i in labels if i.startswith("c-test-")]}
    out: dict = {}
    for name, flag in flags.items():
        for group, members in groups.items():
            if (name, group) == ("m1", "c_test"):  # no fold of (c)
                continue
            for label in ("pos", "neg"):
                pairs = [(flag(old, m_old, i), flag(new, m_new, i)) for i in members if labels[i][0] == label]
                out.setdefault(name, {}).setdefault(group, {})[label] = _sign_test(
                    sum(a and not b for a, b in pairs), sum(b and not a for a, b in pairs))
    return out


def _read_scores(directory: Path) -> tuple[dict[str, float], dict[str, float], dict[str, str]]:
    scores, ms, digests = {}, {}, {}
    for dataset in DATASETS:
        path = directory / f"{dataset}.jsonl"
        digests[dataset] = _spike.sha256_file(path)
        for row in _rows(path):
            scores[row["id"]], ms[row["id"]] = float(row["score"]), float(row["ms"])
    return scores, ms, digests


def anchor(spike_dir: Path, scores: Mapping[str, float]) -> dict:
    """AC-2.3: the largest difference between the stored Horizon scores and the new ones."""
    stored = {}
    for dataset in DATASETS:
        for row in _rows(Path(spike_dir) / "scores" / f"horizon-{dataset}.jsonl"):
            stored[f"{row['id']}-w{row['window']}"] = float(row["score"])
    if set(stored) != set(scores):
        raise ValueError("the stored scores name other windows")
    worst = max(abs(stored[w] - scores[w]) for w in stored)
    return {"windows": len(stored), "max_abs_difference": worst, "limit": ANCHOR_LIMIT, "met": worst <= ANCHOR_LIMIT}


def run_analyze(args: argparse.Namespace) -> int:
    config = load_config(args.variants_file)
    labels = read_labels(args.spike_dir)
    folds = {i["id"]: i["fold"] for i in json.loads(args.folds.read_text(encoding="utf-8"))["items"]}
    report = {"schema": REPORT_SCHEMA, "criterion_sha256": args.criterion_sha256, "threads": args.threads,
              "variants_file_sha256": _spike.sha256_file(args.variants_file),
              "folds_sha256": _spike.sha256_file(args.folds), "variants": {}}
    tops = {}
    for name in config["variants"]:
        scores, ms, digests = _read_scores(args.scores / name)
        m = metrics(scores, labels, folds, ms)
        if name == ANCHOR:
            report["anchor"] = anchor(args.spike_dir, scores)
        report["variants"][name] = {**m, "canonical": next(_rows(args.scores / name / f"{CANONICAL}.jsonl"))["score"],
                                    **detector_verdict(m), "scores_sha256": digests}
        tops[name] = analyze.item_scores(scores)
    rows = report["variants"]
    for name in rows if ANCHOR in rows else ():
        if name != ANCHOR:
            rows[name]["paired_with_anchor"] = paired(labels, folds, tops[ANCHOR], rows[ANCHOR], tops[name], rows[name])
    if set(SCENES) <= set(rows):
        a, b = SCENES
        report["paired_scenes"] = paired(labels, folds, tops[a], rows[a], tops[b], rows[b])
    if ANCHOR in rows and NEW_WEIGHTS in rows:
        report["weights"] = weights_verdict(rows[ANCHOR], rows[NEW_WEIGHTS])
    args.out.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    for name, v in rows.items():
        _line(("variant", name), ("verdict", v["verdict"]), ("missed", ",".join(v["missed"]) or "none"),
              ("m1_recall", v["m1"]["all"]["recall"]["value"]), ("m1_fpr", v["m1"]["all"]["fpr"]["value"]))
    if "anchor" in report:
        _line(("anchor_max_difference", report["anchor"]["max_abs_difference"]), ("met", report["anchor"]["met"]))
    return 0


# --- local ----------------------------------------------------------------------------------------------------


class _LocalTokenizer:
    """The `Tokenizer` protocol of `inguard.detectors` over the tokenizer of a loaded model."""

    def __init__(self, tokenizer) -> None:
        self.tokenizer = tokenizer

    async def count_tokens_batch(self, texts, timeout_s=None):
        from inguard.detectors.types import TokenCountBatchResult

        counts = tuple(len(self.tokenizer.encode(t, add_special_tokens=False).ids) + 2 for t in texts)
        return TokenCountBatchResult(counts=counts, special_token_overhead=2)

    async def split_to_token_chunks(self, text, max_tokens, overlap_tokens, timeout_s=None):
        from inguard.detectors.http import _chunk_by_offsets

        offsets = self.tokenizer.encode(text, add_special_tokens=False).offsets
        return _chunk_by_offsets(text, offsets, max_tokens, overlap_tokens)


def _group_name(value: object, seen: dict[str, str]) -> str:
    """The printed name of a manifest value. A dataset name stays as written, a missing value is `(none)`. Every other
    value can hold text: it gets a number, `other#N` in the order of `seen`, so two values never share a name."""
    if value is None or value == "":
        return "(none)"
    if isinstance(value, str) and GROUP_NAME.fullmatch(value):
        return value
    return seen.setdefault(json.dumps(value, sort_keys=True), f"other#{len(seen) + 1}")


def read_set(set_dir: Path, by: str | None = None) -> list[tuple[tuple[str, str, str], list[str]]]:
    """`((split, kind, group), unit texts)` of the operator's set. `manifest.jsonl` holds the split and the class. The
    group is `_group_name` of the manifest key `by`, and empty without `by`."""
    units, seen = {}, {}
    for row in _rows(Path(set_dir) / "items.jsonl"):
        if row["id"] in units:
            raise ValueError("an item id occurs twice")
        units[row["id"]] = [u["text"] for u in row["units"]]
    out = []
    for row in _rows(Path(set_dir) / "manifest.jsonl"):
        if row["kind"] not in KINDS or row["split"] not in SPLITS:
            raise ValueError("unknown class or split")
        group = _group_name(row.get(by), seen) if by else ""
        out.append(((row["split"], row["kind"], group), units.pop(row["id"])))
    if units:
        raise ValueError("an item has no manifest row")
    return out


def local(args: argparse.Namespace) -> int:
    from inguard.detectors import Doc, Unit, WindowsOptions, windows
    from inguard.normalize import NormalizeOptions, normalize

    config = load_config(args.variants_file)
    rows = read_set(args.set_dir, args.by)
    thresholds = list(args.threshold)
    if args.report is not None:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        thresholds.append(float(report["variants"][args.variant]["m4"]["threshold"]))
    model = load_variant(config, args.variant, args.models, args.threads)
    opts = WindowsOptions(tokenizer=_LocalTokenizer(model.tokenizer), max_tokens=min(WINDOW_TOKENS, model.max_tokens),
                          overlap_tokens=OVERLAP_TOKENS)
    norm = NormalizeOptions(format_chars=True, nfkc=True)

    async def cut() -> list[tuple[str, ...]]:
        out = []
        for _, texts in rows:
            units = tuple(Unit(i=i, text=normalize(t, norm).text) for i, t in enumerate(texts))
            blank = not any(u.text.strip() for u in units)
            out.append(() if blank else tuple(w.text for w in await windows(Doc(channel="transcript", units=units), opts)))
        return out

    cuts = asyncio.run(cut())
    _line(("variant", args.variant))
    _line(("items", len(rows)))
    _line(("windows", sum(map(len, cuts))))
    _line(("no_windows", sum(not texts for texts in cuts)))  # these items count as not flagged below
    best: dict[tuple[str, str, str], list[float]] = {}
    for (key, _), texts in zip(rows, cuts, strict=True):
        best.setdefault(key, []).append(max((model.score(t) for t in texts), default=0.0))
    for split, kind, group in sorted(best, key=lambda k: (SPLITS.index(k[0]), KINDS.index(k[1]), k[2])):
        values = best[split, kind, group]
        for threshold in thresholds:
            _line(("split", split), ("kind", kind), *([(args.by, group)] if args.by else []), ("threshold", threshold),
                  ("flagged", sum(s >= threshold for s in values)), ("items", len(values)))
    return 0


# --- command line ---------------------------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="probe.py", description="WI-19 detector probe (TASK 006)")
    sub = p.add_subparsers(dest="mode", required=True)

    def add(name: str, run, *, model: bool) -> argparse.ArgumentParser:
        s = sub.add_parser(name)
        s.set_defaults(run=run)
        s.add_argument("--variants-file", type=Path, default=VARIANTS_FILE)
        s.add_argument("--threads", type=int, default=1)
        if model:
            s.add_argument("--variant", required=True)
            s.add_argument("--models", type=Path, required=True)
        return s

    s = add("score", score, model=True)
    s.add_argument("--spike-dir", type=Path, default=_spike.default_work_dir())
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--datasets", nargs="+", choices=[*DATASETS, CANONICAL])
    a = add("analyze", run_analyze, model=False)
    a.add_argument("--spike-dir", type=Path, default=_spike.default_work_dir())
    a.add_argument("--scores", type=Path, required=True)
    a.add_argument("--folds", type=Path, default=FOLDS_FILE)
    a.add_argument("--criterion-sha256", required=True)
    a.add_argument("--out", type=Path, required=True)
    loc = add("local", local, model=True)
    loc.add_argument("--set-dir", type=Path, required=True)
    loc.add_argument("--threshold", type=float, nargs="+", default=[VENDOR_THRESHOLD])
    loc.add_argument("--report", type=Path, help="also judge at the M4 threshold of this report")
    loc.add_argument("--by", choices=("source", "class"), help="split the counts by this manifest key")
    return p


def _dispatch(argv: list[str]) -> int:
    args = _parser().parse_args(argv)
    return args.run(args)


def main(argv: list[str]) -> int:
    """`score` and `analyze` in-process. An exception gives its class name and exit 1."""
    try:
        return _dispatch(argv)
    except Exception as exc:  # noqa: BLE001 - a message could quote a file
        _line(("error", type(exc).__name__))
        return 1


if __name__ == "__main__":
    if sys.argv[1:2] == ["local"]:
        _spike.script_main(_dispatch, always_d=True)
    sys.exit(main(sys.argv[1:]))
