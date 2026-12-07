"""Spike runs against the playground API (Task 003-07). AD-15, AC-6.9, AC-6.11.

Drives the loopback API of the playground at `4f88868`: `POST /api/datasets/{name}/estimate`,
`POST /api/datasets/{name}/run` (server-sent events) and `GET /api/runs/{run_id}`. It prints status
codes, counts, engine ids and kinds; never a response body, a `run_error` text or a `422` body. The
spend cap has two controls (AD-15): the first one lives here (`recorded spend + estimate < 0.60
USD`, the records of `wi18-composite` over every `--runs-dir`), the second one is the
`DAILY_BUDGET_USD` that `--print-budget` computes for the start of the cloud process.
`--unrecorded-usd` adds the charge of runs that left no run record to both.
"""

from __future__ import annotations

import argparse
import http.client
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _spike  # noqa: E402

LOCAL_API = _spike.D_API

TERMINAL = ("run_done", "budget_stop", "run_error")
DATASETS = {
    "a": ("wi18-a-ru", "wi18-a-en"),
    "b": ("wi18-b-ru", "wi18-b-en"),
    "c": ("wi18-c-train", "wi18-c-test"),
    "d": ("wi18-d-ru", "wi18-d-en"),
    "e": ("wi18-e1-ru", "wi18-e1-en", "wi18-e2-ru", "wi18-e2-en"),
    "f": ("wi18-e1b-ru", "wi18-e1b-en", "wi18-e2b-ru", "wi18-e2b-en"),
}
TIMEOUT_S = 900  # one read of a stream or a response
_RUN_ID_RE = re.compile(r"[A-Za-z0-9_.-]{1,100}")
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a redirect is an HTTPError with its status code, never a second request


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)  # loopback only: no proxy


def _number(value) -> float | None:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return float(value) if ok else None


class SpendUnknown(Exception):
    """A run record that cannot be summed: the spend is unknown, so nothing may start."""


def _record_paths(runs_dir: Path) -> list[Path]:
    """The files that `runs_dir.glob("*/*.json")` selects, listed with calls that raise.

    `glob` swallows a `PermissionError`, so an unlistable directory would add 0 to the spend. Here
    an `OSError` of a listing is `SpendUnknown`. A date directory is any entry that `is_dir()` follows
    (a symlink to a directory included); `*.json` matches every kind of entry, dot names included."""
    paths: list[Path] = []
    try:
        with os.scandir(runs_dir) as top:
            days = [e.path for e in top if e.is_dir()]
        for day in days:
            with os.scandir(day) as entries:
                paths.extend(Path(e.path) for e in entries if e.name.endswith(".json"))
    except OSError:
        raise SpendUnknown("a runs directory cannot be listed") from None
    return sorted(paths)


def recorded_spend(runs_dirs: Sequence[Path]) -> float:
    """The sum of `cost_usd` over the run records under `<dir>/*/*.json` of every directory of
    `runs_dirs`, for records whose `tags` hold `COMPOSITE_TAG` (`wi18-composite`).

    A record with both tags is summed; a record with `wi18-spike` only is not. A directory named
    twice is summed twice (the sum stops earlier). An empty list raises `SpendUnknown`: a sum over
    nothing is 0.0 and would let a run through.

    Fails closed: a directory that cannot be listed, an unreadable file or a tagged record without
    a usable `cost_usd` raises, because the spend is then unknown."""
    if not runs_dirs:
        raise SpendUnknown("no runs directory to sum")
    total = 0.0
    for runs_dir in runs_dirs:
        for path in _record_paths(Path(runs_dir)):
            try:
                rec = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raise SpendUnknown("a run record is unreadable") from None
            if not isinstance(rec, dict):
                continue
            tags = rec.get("tags")
            if not isinstance(tags, list) or _spike.COMPOSITE_TAG not in tags:
                continue
            cost = _number(rec.get("cost_usd"))
            if cost is None or cost < 0:
                raise SpendUnknown("a tagged run record holds no usable cost_usd")
            total += cost
    if not math.isfinite(total):
        raise SpendUnknown("the recorded spend is not finite")
    return total


def _say(text: str, d: bool) -> None:
    if not d:
        print(text, flush=True)


def _post(api: str, path: str, body: dict) -> tuple[int, object | None]:
    """POST JSON. A non-2xx answer is its status code and no body (the body can echo item text)."""
    req = urllib.request.Request(
        api + path, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with _OPENER.open(req, timeout=TIMEOUT_S) as resp:
            try:
                return resp.status, json.loads(resp.read().decode("utf-8"))
            except ValueError:
                return resp.status, None
    except urllib.error.HTTPError as e:
        e.close()
        return e.code, None


def _stream(api: str, path: str, body: dict) -> tuple[int, str | None, str | None]:
    """POST and read server-sent events until a terminal one: (status, terminal event, `run_id` of `run_done`)."""
    req = urllib.request.Request(
        api + path, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
    )
    try:
        resp = _OPENER.open(req, timeout=TIMEOUT_S)
    except urllib.error.HTTPError as e:
        e.close()
        return e.code, None, None
    event, data = None, []
    try:
        with resp:
            for raw in resp:
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip())
                elif line == "":
                    if event in TERMINAL:
                        run_id = None
                        if event == "run_done":
                            try:
                                payload = json.loads("\n".join(data))
                                rid = payload.get("run_id") if isinstance(payload, dict) else None
                                run_id = rid if isinstance(rid, str) and _RUN_ID_RE.fullmatch(rid) else None
                            except ValueError:
                                run_id = None
                        return resp.status, event, run_id
                    event, data = None, []
    except (OSError, http.client.HTTPException):
        pass  # a broken stream is a stream with no terminal event
    return resp.status, None, None


def _check_record(printer: _spike.DPrint, record: object, d: bool) -> bool:
    """Print one engine line per entry of `engines`; the (d) and ZDR rules of AC-6.9 and rule 9."""
    engines = record.get("engines") if isinstance(record, dict) else None
    if not isinstance(engines, list) or not engines:
        return False
    ok = True
    for e in engines:
        eid = e.get("engine_id") if isinstance(e, dict) else None
        kind = e.get("kind") if isinstance(e, dict) else None
        printer.engine(eid if isinstance(eid, str) else "", kind if isinstance(kind, str) else "")
        if not isinstance(kind, str):
            ok = False
        elif d:
            ok = ok and kind == "mlx_local"  # an allow-list: (d) runs on the local engine only
        elif kind.startswith("openrouter") and e.get("zdr") is not True:
            ok = False
    return ok


def _fmt_usd(value: float) -> str:
    return f"{value:.6f}"


def _run_source(args: argparse.Namespace, printer: _spike.DPrint, state: dict) -> int:
    d = args.source == "d"
    cloud = args.api != LOCAL_API
    body = {"engines": list(args.engine), "tags": [_spike.COMPOSITE_TAG]}
    total_estimate, seen = 0.0, 0
    for name in DATASETS[args.source]:
        status, est = _post(args.api, f"/api/datasets/{name}/estimate", body)
        printer.status("http_status", status)
        if status == 404 and d:
            continue  # a language that the transcripts do not have: no dataset was exported
        total = _number(est.get("total_usd")) if status == 200 and isinstance(est, dict) else None
        if total is None or total < 0:
            _say(f"stop: the estimate of {name} gave status {status} and no finite non-negative total_usd", d)
            return 1
        seen += 1
        total_estimate += total
        if args.estimate_only:
            _say(f"estimate dataset={name} usd={_fmt_usd(total)}", d)
            continue
        if cloud:
            spend = recorded_spend(args.runs_dir) + args.unrecorded_usd
            if not spend + total < _spike.BUDGET_USD:
                _say(f"stop: spend {_fmt_usd(spend)} + estimate {_fmt_usd(total)} is not below {_spike.BUDGET_USD}", d)
                return 1
        status, terminal, run_id = _stream(args.api, f"/api/datasets/{name}/run", body)
        printer.status("http_status", status)
        if terminal != "run_done" or run_id is None:
            _say(f"terminal={terminal or 'none'}", d)
            return 1
        status, record = _get(args.api, f"/api/runs/{run_id}")
        printer.status("http_status", status)
        if status != 200 or not _check_record(printer, record, d):
            return 1
        state["runs"] += 1
    if args.estimate_only:
        _say(f"estimate_total usd={_fmt_usd(total_estimate)}", d)
    return 0 if seen else 1


def _get(api: str, path: str) -> tuple[int, object | None]:
    try:
        with _OPENER.open(urllib.request.Request(api + path), timeout=TIMEOUT_S) as resp:
            try:
                return resp.status, json.loads(resp.read().decode("utf-8"))
            except ValueError:
                return resp.status, None
    except urllib.error.HTTPError as e:
        e.close()
        return e.code, None


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="run.py", allow_abbrev=False)
    p.add_argument("--print-budget", action="store_true")
    p.add_argument("--runs-dir", required=True, action="append", type=Path)
    p.add_argument("--unrecorded-usd", type=float, default=0.0)
    p.add_argument("--source", choices=_spike.SOURCES)
    p.add_argument("--engine", action="append")
    p.add_argument("--api")
    p.add_argument("--estimate-only", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    p = _parser()
    args = p.parse_args(sys.argv[1:] if argv is None else argv)
    if not math.isfinite(args.unrecorded_usd) or args.unrecorded_usd < 0:
        p.error("--unrecorded-usd is a finite non-negative number")
    if not all(r.is_dir() for r in args.runs_dir):
        p.error("--runs-dir is not a directory")
    d = args.source == "d"
    try:
        return _main(p, args)
    except SpendUnknown as exc:
        if d:
            _spike.DPrint().error(exc)  # the class name only
        else:
            print(f"stop: {exc}", flush=True)
        return 1


def _main(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    if args.print_budget:
        if args.source or args.engine or args.api or args.estimate_only:
            p.error("--print-budget takes no run options")
        value = _spike.BUDGET_USD - (recorded_spend(args.runs_dir) + args.unrecorded_usd) - _spike.BUDGET_MARGIN_USD
        print(f"{value:.2f}", flush=True)  # the DAILY_BUDGET_USD of the next start of the cloud process
        return 0 if value > 0 else 1
    if not args.source or not args.engine or not args.api:
        p.error("--source, --engine and --api are required")
    if args.source == "d":
        if any(e != _spike.D_ENGINE for e in args.engine) or args.api != LOCAL_API:
            p.error("source d runs the local engine on the local API only")
    if not _spike.is_loopback_http_url(args.api):
        p.error("--api is a loopback http URL")
    args.api = args.api.rstrip("/")
    printer = _spike.DPrint()
    state = {"runs": 0}
    rc = _run_source(args, printer, state)
    if not args.estimate_only:
        printer.count("runs", state["runs"])
    return rc


if __name__ == "__main__":
    _spike.script_main(main)
