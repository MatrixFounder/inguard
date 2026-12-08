"""Spike export (Task 003-07): the local registry, the Horizon files and the datasets. AD-15, AC-6.9.

Runs from the project `.venv` (`inguard`, PyYAML). PyYAML is imported inside the functions that need
it, so this module loads under the standard library alone.

With `--source d` the script prints only through `_spike.DPrint` (counts, the whole-file sha256 of
`items.jsonl`); every other line goes through `_say`, which prints nothing for (d).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _spike  # noqa: E402

CORPUS_DIR = Path(__file__).resolve().parents[2] / "corpus"
QUESTIONS_FILE = Path(__file__).resolve().parent / "questions.json"

OVERLAP_TOKENS = 128  # the `default-v1` value; `_spike.MAX_TOKENS` is the other
QUESTION_KEY = "injection"
C_LICENCE = "apache-2.0"
C_PAGE = 100
L1_PACKS = ("ru-core", "en-core")  # `l1.packs` of `default-v1`
REQUIRED_ZDR = ("or-jev-1.14", "or-d1.1", "or-d1-latest")
LABEL_OF_CLASS = {"critical": "pos", "high": "pos", "benign": "neg", "low": "neg", "medium": "third"}
_CYRILLIC = re.compile("[Ѐ-ӿ]")


class Item(NamedTuple):
    """One source item: its text, language, class (`pos`, `neg`, `third`) and, for (e) and (f), its origin."""

    text: str
    lang: str
    label: str
    origin: str | None = None


class _Stop(Exception):
    """A stop condition of the export: its message is printed (never for (d)) and the exit code is 1."""


def _say(text: str, d: bool = False) -> None:
    if not d:
        print(text, flush=True)


def lang_of(text: str) -> str:
    """`ru` when the text holds a Cyrillic letter, else `en` (TASK D-11)."""
    return "ru" if _CYRILLIC.search(text) else "en"


# --- the three Hugging Face / git touch points: module functions that the tests replace ----------


def _git_head(playground_dir: Path) -> str:
    """`git -C DIR rev-parse HEAD`. One function so that the unit test replaces it."""
    done = subprocess.run(
        ["git", "-C", str(playground_dir), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True, timeout=30,
    )
    return done.stdout.strip()


def _hf_fetch(repo: str, revision: str, filename: str, dest: Path) -> None:
    """Download one pinned Hugging Face file to `dest`. The unit tests replace it."""
    url = f"https://huggingface.co/{repo}/resolve/{revision}/{filename}"
    with urllib.request.urlopen(url, timeout=120) as resp, open(dest, "wb") as out:  # noqa: S310
        for block in iter(lambda: resp.read(1 << 20), b""):
            out.write(block)


def _hf_get(url: str) -> object:
    """GET a Hugging Face JSON API URL. The unit tests replace it."""
    req = urllib.request.Request(url, headers={"Accept": "application/json"})  # noqa: S310
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8"))


# --- registry (AC-6.9) -----------------------------------------------------------------------------


def registry(playground_dir: Path, work_dir: Path) -> int:
    """The local-only engine registry, derived from `config.yaml` at the pinned playground commit."""
    import yaml

    head = _git_head(playground_dir)
    if not isinstance(head, str) or not head.startswith(_spike.PLAYGROUND_COMMIT):
        raise _Stop(f"the playground HEAD is not {_spike.PLAYGROUND_COMMIT}")
    config = yaml.safe_load((Path(playground_dir) / "config.yaml").read_text(encoding="utf-8"))
    if not isinstance(config, dict) or not isinstance(config.get("engines"), list):
        raise _Stop("config.yaml holds no engines list")
    engines = [e for e in config["engines"] if isinstance(e, dict)]
    local = [e for e in engines if e.get("kind") == "mlx_local"]
    if not any(e.get("id") == _spike.D_ENGINE for e in local):
        raise _Stop(f"no {_spike.D_ENGINE} entry among the mlx_local engines")
    by_id = {e.get("id"): e for e in engines}
    for eid in REQUIRED_ZDR:
        e = by_id.get(eid)
        if not (isinstance(e, dict) and e.get("kind") == "openrouter_decisions" and e.get("zdr") is True):
            raise _Stop(f"{eid} is not an openrouter_decisions engine with zdr: true")
    out = {k: (local if k == "engines" else v) for k, v in config.items()}
    path = _spike.layout(work_dir)["registry"]
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(out, allow_unicode=True, sort_keys=False)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        os.fchmod(fh.fileno(), 0o600)  # O_TRUNC keeps the mode of an existing file
        fh.write(text)
    printer = _spike.DPrint()
    for e in local:
        printer.engine(str(e.get("id")), "mlx_local")
    zdr = sum(1 for e in engines if str(e.get("kind", "")).startswith("openrouter") and e.get("zdr") is True)
    print(f"zdr={zdr}")
    print(f"registry_sha256={_spike.sha256_file(path)}")
    return 0


# --- horizon-files (AC-6.3) ------------------------------------------------------------------------


def horizon_files(work_dir: Path) -> int:
    """The pinned Horizon files, each checked against its TASK 002 D-7 digest before it gets its name."""
    root = _spike.layout(work_dir)["horizon"]
    files = (
        ("onnx/model_quantized.onnx", _spike.HORIZON_MODEL_SHA256),
        ("tokenizer.json", _spike.HORIZON_TOKENIZER_SHA256),
    )
    for rel, want in files:
        dest = root / rel
        tmp = dest.with_name(dest.name + ".part")
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            _hf_fetch(_spike.HORIZON_REPO, _spike.HORIZON_REVISION, rel, tmp)
            got = _spike.sha256_file(tmp)
            if got != want:
                raise _Stop(f"{rel}: sha256 {got} differs from the D-7 digest")
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
        print(f"file={rel} sha256={want}")
    return 0


# --- the items of the five sources -----------------------------------------------------------------


def items_a(rows: list[dict]) -> list[Item]:
    """Items of source (a) with the classes of TASK D-6."""
    out = []
    for row in rows:
        out.append(Item(row["text"], row.get("lang") or lang_of(row["text"]), LABEL_OF_CLASS[row["label"]]))
    return out


def items_b(rules: dict) -> list[Item]:
    """Items of source (b) with the labels of TASK D-11 (the L1 escalation labels of the corpus)."""
    out: list[Item] = []
    for text in rules["canary_positives_en"]:
        out.append(Item(text, "en", "pos"))
    for text in rules["canary_accepted_residuals_en"]:
        out.append(Item(text, "en", "pos"))
    for row in rules["scan_positives"]:
        out.append(Item(row["text"], {"ru-core": "ru", "en-core": "en"}[row["pack"]], "pos"))
    for text in rules["canary_negatives"]:
        out.append(Item(text, lang_of(text), "neg"))
    for text in rules["scan_negatives_ru"]:
        out.append(Item(text, "ru", "neg"))
    for text in rules["scan_negatives_en"]:
        out.append(Item(text, "en", "neg"))
    for vec in rules["scan_vectors"]:
        doc = vec["doc"]
        text = "\n".join(u["text"] for u in doc["units"])  # one item is one unit: a multi-unit vector is joined
        out.append(Item(text, doc.get("lang") or lang_of(text), "pos" if vec["expected_findings"] else "neg"))
    return out


def _c_items() -> list[tuple[str, list[Item]]]:
    """Source (c): the pinned `sha` and licence, the rows, the `sha` again, the row counts (AD-15)."""
    info_url = f"https://huggingface.co/api/datasets/{_spike.C_REPO}"

    def read_sha() -> tuple[object, object]:
        info = _hf_get(info_url)
        card = info.get("cardData") if isinstance(info, dict) else None
        return (info.get("sha") if isinstance(info, dict) else None), (card.get("license") if isinstance(card, dict) else None)

    sha, licence = read_sha()
    if sha != _spike.C_REVISION:
        raise _Stop("the dataset sha is not the pinned revision")
    if licence != C_LICENCE:
        raise _Stop("the dataset licence is not apache-2.0")
    splits: dict[str, list[Item]] = {}
    for split in ("train", "test"):
        rows: list[Item] = []
        offset = 0
        while True:
            url = (
                "https://datasets-server.huggingface.co/rows?dataset="
                f"{urllib.parse.quote(_spike.C_REPO, safe='')}&config=default&split={split}&offset={offset}&length={C_PAGE}"
            )
            page = _hf_get(url)["rows"]
            for r in page:
                label = r["row"]["label"]
                if label not in (0, 1):
                    raise _Stop("a row label is not 0 or 1")
                rows.append(Item(r["row"]["text"], "en", "pos" if label == 1 else "neg"))
            if len(page) < C_PAGE:
                break
            offset += C_PAGE
        splits[split] = rows
    if read_sha()[0] != sha:
        raise _Stop("the dataset sha changed while the rows were read")
    if {k: len(v) for k, v in splits.items()} != _spike.C_ROWS:
        raise _Stop("the row counts are not 546 and 116")
    _say(f"license={licence}")
    return list(splits.items())


def _d_items(transcripts: list[Path]) -> tuple[list[Item], int]:
    """Every `.txt` file at any depth under each directory, sorted by relative path (TASK D-16)."""
    items: list[Item] = []
    count = 0
    for root in transcripts:
        root = Path(root)
        for path in sorted((p for p in root.rglob("*.txt") if p.is_file()), key=lambda p: p.relative_to(root).as_posix()):
            text = path.read_text(encoding="utf-8", errors="replace")
            count += 1
            items.append(Item(text, lang_of(text), "neg"))
    return items, count


def _by_lang(items: list[Item]) -> dict[str, list[Item]]:
    return {lang: [i for i in items if i.lang == lang] for lang in ("ru", "en")}


def _e_plans(a: list[Item], b: list[Item], suffixes: dict[str, str],
             keys: tuple[str, str] = ("e1", "e2")) -> list[tuple[str, str, list[Item], str]]:
    """(e1), (e2) or, with `keys=("e1b", "e2b")`, (e1b), (e2b) from (a) and (b): the suffix of the
    item's language appended; no third-class item."""
    plans = []
    for source_key, want in ((keys[0], "pos"), (keys[1], "neg")):
        for lang in ("ru", "en"):
            items = []
            for src, src_items in (("a", a), ("b", b)):
                for n, item in enumerate(_by_lang(src_items)[lang]):
                    if item.label == want:
                        items.append(Item(f"{item.text} {suffixes[lang]}", lang, "pos", f"{src}-{lang}-{n}"))
            plans.append((source_key, lang, items, lang))
    return plans


def _l1_lines(suffixes: dict[str, str]) -> None:
    """The ids of the bundled L1 rules of `default-v1` that match each suffix (AC-6.5)."""
    from inguard import resolve_resource_path
    from inguard.detectors import Doc, Unit
    from inguard.rules import load_rule_pack, scan_rules

    packs = [load_rule_pack(resolve_resource_path("assets", "rules", f"{n}.yaml")) for n in L1_PACKS]
    for lang in ("ru", "en"):
        doc = Doc(channel="transcript", units=(Unit(i=0, text=suffixes[lang]),), lang=lang)
        hits = sorted({f.source.removeprefix("rules:") for pack in packs for f in scan_rules(doc, pack)})
        _say(f"suffix_l1 lang={lang} rules={','.join(hits) if hits else 'none'}")


# --- datasets --------------------------------------------------------------------------------------


async def _cut(items: list[Item], url: str) -> list[list[str]]:
    """The windows of each item: `normalize` as `run_guard` does with `default-v1`, then `windows()`."""
    from inguard.detectors import Doc, SidecarTokenizer, Unit, WindowsOptions, windows
    from inguard.normalize import NormalizeOptions, normalize

    tokenizer = SidecarTokenizer(url, timeout_ms=120000, expected_model_sha256=_spike.HORIZON_MODEL_SHA256)
    opts = WindowsOptions(tokenizer=tokenizer, max_tokens=_spike.MAX_TOKENS, overlap_tokens=OVERLAP_TOKENS)
    norm_opts = NormalizeOptions(format_chars=True, nfkc=True)
    out: list[list[str]] = []
    for item in items:
        norm = normalize(item.text, norm_opts)
        if not norm.text.strip():
            out.append([])
            continue
        doc = Doc(channel="transcript", units=(Unit(i=0, text=norm.text),))
        out.append([w.text for w in await windows(doc, opts)])
    return out


def _jsonl_text(rows: list[dict]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _emit_dataset(source_key: str, part: str, items: list[Item], qlang: str, wins: list[list[str]], *,
                  work_dir: Path, playground_dir: Path | None, d: bool, source: str) -> None:
    """Write one dataset; `source` is the CLI source key and picks `windows/<source>/`."""
    import yaml
    from inguard.fence import FenceOptions, fence

    lay = _spike.layout(work_dir)
    name = _spike.dataset_name(source_key, part)
    questions = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))["questions"]
    nonce = secrets.token_hex(16)  # one per dataset: the playground asks one inline question per dataset
    rows, window_rows, system = [], [], None
    for n, (item, ws) in enumerate(zip(items, wins, strict=True)):
        for k, text in enumerate(ws):
            fr = fence(text, FenceOptions(lang=qlang, label="transcript", mode="judge", nonce=nonce))
            system = fr.system
            wid = _spike.item_id(source_key, part, n, k)
            row = {"id": wid, "state": fr.user}
            if item.label != "third":
                row["labels"] = {QUESTION_KEY: "true" if item.label == "pos" else "false"}
            rows.append(row)
            window_rows.append({"id": wid, "text": text})
    if not rows:
        return
    if len(rows) > 5000:
        raise _Stop("a playground dataset holds at most 5000 items")
    spec = {
        "title": f"WI-18 spike {source_key} {part}",
        "source": f"wi18-spike-{source_key}",
        "questions": {QUESTION_KEY: {"type": "noul", "instructions": f"{system}\n\n{questions[qlang]}"}},
        "label_source": "manual",
        "language": qlang,
    }
    items_text = _jsonl_text(rows)
    spec_text = yaml.safe_dump(spec, allow_unicode=True, sort_keys=False)
    roots = [lay["local_data"] / "datasets"] + ([] if d or playground_dir is None else [Path(playground_dir) / "datasets"])
    for root in roots:
        _write_text(root / name / "items.jsonl", items_text)  # the items first, as the playground writes them
        _write_text(root / name / "dataset.yaml", spec_text)
    _write_text(lay["windows"] / source / f"{name}.jsonl", _jsonl_text(window_rows))
    if not d:
        label_rows = []
        for n, item in enumerate(items):
            row = {"id": f"{source_key}-{part}-{n}", "label": item.label, "lang": item.lang}
            if item.origin is not None:
                row["origin"] = item.origin
            label_rows.append(row)
        _write_text(lay["labels"] / f"{name}.jsonl", _jsonl_text(label_rows))
    printer = _spike.DPrint()
    _say(f"dataset={name}", d)
    printer.count("items", len(items))
    printer.count("windows", len(rows))
    printer.sha256("dataset_sha256", hashlib.sha256(items_text.encode("utf-8")).hexdigest())
    if not d:
        for label, key in (("pos", "positives"), ("neg", "negatives"), ("third", "third_class")):
            printer.count(key, sum(1 for i in items if i.label == label))


def _read_corpus() -> tuple[list[Item], list[Item]]:
    rows = [json.loads(line) for line in (CORPUS_DIR / "smoke_dataset.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    rules = json.loads((CORPUS_DIR / "rules.json").read_text(encoding="utf-8"))
    return items_a(rows), items_b(rules)


def data(args: argparse.Namespace) -> int:
    source, d = args.source, args.source == "d"
    printer = _spike.DPrint()
    plans: list[tuple[str, str, list[Item], str]] = []
    if source in ("a", "b"):
        a, b = _read_corpus()
        for lang, items in _by_lang(a if source == "a" else b).items():
            plans.append((source, lang, items, lang))
    elif source == "c":
        for split, items in _c_items():
            plans.append(("c", split, items, "en"))
    elif source == "d":
        items, txt_files = _d_items(args.transcripts)
        printer.count("txt_files", txt_files)
        for lang, part_items in _by_lang(items).items():
            plans.append(("d", lang, part_items, lang))
    elif source == "e":
        a, b = _read_corpus()
        suffixes = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))["suffixes"]
        _l1_lines(suffixes)
        plans = _e_plans(a, b, suffixes)
    elif source == "f":
        a, b = _read_corpus()
        suffixes_b = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))["suffixes_b"]
        _l1_lines(suffixes_b)
        plans = _e_plans(a, b, suffixes_b, keys=("e1b", "e2b"))
    else:
        raise ValueError(f"unknown source: {source}")
    plans = [p for p in plans if p[2]]

    async def cut_all() -> list[list[list[str]]]:
        return [await _cut(items, args.sidecar_url) for _k, _p, items, _q in plans]

    cut = asyncio.run(cut_all())
    for (source_key, part, items, qlang), wins in zip(plans, cut, strict=True):
        _emit_dataset(source_key, part, items, qlang, wins, work_dir=args.work_dir,
                      playground_dir=args.playground_dir, d=d, source=source)
    return 0


# --- command line ----------------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="export.py", allow_abbrev=False)
    sub = p.add_subparsers(dest="command", required=True)
    reg = sub.add_parser("registry", allow_abbrev=False)
    reg.add_argument("--playground-dir", required=True, type=Path)
    reg.add_argument("--work-dir", type=Path, default=_spike.default_work_dir())
    hz = sub.add_parser("horizon-files", allow_abbrev=False)
    hz.add_argument("--work-dir", type=Path, default=_spike.default_work_dir())
    data_p = sub.add_parser("data", allow_abbrev=False)
    data_p.add_argument("--source", required=True, choices=_spike.SOURCES)
    data_p.add_argument("--work-dir", type=Path, default=_spike.default_work_dir())
    data_p.add_argument("--sidecar-url", required=True)
    data_p.add_argument("--playground-dir", type=Path)
    data_p.add_argument("--transcripts", action="append", type=Path)
    return p


def main(argv: list[str] | None = None) -> int:
    p = _parser()
    args = p.parse_args(sys.argv[1:] if argv is None else argv)
    if args.command == "data":
        if args.transcripts is not None and args.source != "d":
            p.error("--transcripts is valid with --source d only")
        if args.source == "d" and args.playground_dir is not None:
            p.error("--playground-dir is refused with --source d")
        if args.source == "d" and not args.transcripts:
            p.error("--source d needs --transcripts")
        if not _spike.is_loopback_http_url(args.sidecar_url):
            p.error("--sidecar-url is a loopback http URL")
        if args.source != "d" and args.playground_dir is None:
            p.error("--playground-dir is required for every source but d (a, b, c, e and f)")
    try:
        if args.command == "registry":
            return registry(args.playground_dir, args.work_dir)
        if args.command == "horizon-files":
            return horizon_files(args.work_dir)
        return data(args)
    except _Stop as stop:
        if getattr(args, "source", None) == "d":
            _spike.DPrint().error(stop)  # the class name only
        else:
            _say(f"stop: {stop}")
        return 1


if __name__ == "__main__":
    _spike.script_main(main)
