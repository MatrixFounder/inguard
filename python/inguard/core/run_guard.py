"""UC-1 `run_guard` pipeline orchestrator (`inguard.core`).

Composes policy resolution, normalization, L1 rules, windowing, classifier prefilter, LLM judge,
code-driven severity, multi-unit span verification, bounded A5 critical retries, the decision
reducer, and text-free audit emission. Never raises: every failure ends in a fail-closed
`Decision` plus audit rows.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
import asyncio
from datetime import datetime, timedelta, timezone
import json
import math
import time
from typing import Any

from inguard._ids import DEFAULT_SOURCE, safe_source
from inguard._resources import resolve_resource_path
from inguard.core._overlap import overlapping_windows
from inguard.core.audit import build_audit_record
from inguard.core.decide import decide
from inguard.core.policy import resolve_policy
from inguard.core.severity import severity_of
from inguard.core.types import (
    CHANNELS,
    ERROR_CODES,
    Adapters,
    AuditPolicyRef,
    AuditRecord,
    BuildAuditRecordParams,
    DecideOptions,
    Decision,
    DetectorError,
    Doc,
    DroppedFinding,
    Finding,
    GuardResult,
    PolicyInput,
    PolicyKey,
    PolicyLookupInput,
    PolicyResolutionError,
    PolicyResolutionOk,
    ResolvedPolicy,
    RulePack,
    Span,
    Unit,
    Window,
)
from inguard.detectors import DetectOptions, DetectRetryContext, WindowsOptions, detect, windows
from inguard.normalize import NormalizeOptions, normalize
from inguard.rules import load_rule_pack, scan_rules
from inguard.span import VerifySpanOptions
from inguard.span._prepared import prepare_document, seed_prepared_unit, verify_span_prepared

_BUNDLED_PACKS = ("ru-core", "en-core")
_bundled_cache: dict[str, RulePack] = {}
_ERROR_CODES = frozenset(ERROR_CODES)
# Years 1..9999 (valid audit timestamps in both runtimes).
_MIN_MS = -62_135_596_800_000
_MAX_MS = 253_402_300_799_999


@dataclass(frozen=True)
class _FindingInfo:
    finding: Finding
    meta: Any = None
    model_sha256: str | None = None
    threshold: float | None = None
    span_check: str = "skipped"


@dataclass(frozen=True)
class _DropInfo:
    dropped: DroppedFinding
    meta: Any
    attempt: int


@dataclass(frozen=True)
class _Ctx:
    doc: Any
    policy: ResolvedPolicy | None
    adapters: Adapters
    ts: str
    audit_context: Any = None


def _load_bundled(name: str) -> RulePack:
    pack = _bundled_cache.get(name)
    if pack is None:
        pack = load_rule_pack(resolve_resource_path("assets", "rules", f"{name}.yaml"))
        _bundled_cache[name] = pack
    return pack


def _adapter(adapters: Any, name: str) -> Any:
    if isinstance(adapters, Mapping):
        return adapters.get(name)
    return getattr(adapters, name, None)


def _read_now(adapters: Any) -> int:
    try:
        fn = _adapter(adapters, "now")
        v = fn() if fn is not None else time.time_ns() // 10**6
        if (
            isinstance(v, (int, float))
            and not isinstance(v, bool)
            and math.isfinite(v)
            and _MIN_MS <= v <= _MAX_MS
        ):
            return int(v)
    except Exception:  # noqa: BLE001 - fall back to the system clock
        pass
    return time.time_ns() // 10**6


def _format_ts(ms: int) -> str:
    try:
        moment = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)
        return (
            f"{moment.year:04d}-{moment.month:02d}-{moment.day:02d}T"
            f"{moment.hour:02d}:{moment.minute:02d}:{moment.second:02d}.{ms % 1000:03d}Z"
        )
    except (OverflowError, ValueError):
        return _format_ts(time.time_ns() // 10**6)


def _shape(f: Finding, **over: Any) -> Finding:
    span = f.span
    base = Finding(
        layer=f.layer,
        source=f.source,
        window_idx=f.window_idx,
        addressee=f.addressee,
        target=f.target,
        mode=f.mode,
        severity=f.severity,
        score=f.score,
        span=None
        if span is None
        else Span(
            unit_from=span.unit_from, unit_to=span.unit_to, char_from=span.char_from, char_to=span.char_to
        ),
        as_said=f.as_said,
    )
    return replace(base, **over) if over else base


def _add_error(lst: list[DetectorError], source: str, code: str) -> None:
    if not any(e.source == source and e.code == code for e in lst):
        lst.append(DetectorError(source=source, code=code))  # type: ignore[arg-type]


def _span_key(f: Finding) -> str:
    s = f.span
    sp = None if s is None else [s.unit_from, s.unit_to, s.char_from, s.char_to]
    return json.dumps([f.window_idx, sp, f.addressee, f.target, f.mode])


def _base_row(ctx: _Ctx, kind: str, action: str) -> dict[str, Any]:
    ch = getattr(ctx.doc, "channel", None)
    row: dict[str, Any] = {
        "record_kind": kind,
        "stage": "guard_input",
        "channel": ch if ch in CHANNELS else None,
        "action": action,
        "ts": ctx.ts,
        "audit_context": ctx.audit_context,
    }
    p = ctx.policy
    if p is not None:
        row.update(
            tenant=p.tenant,
            conversation_type=p.type,
            composite_of=p.composite_of,
            policy=AuditPolicyRef(id=p.policy_id, version=p.version, sha256=p.policy_sha256),
        )
    return row


def _row(ctx: _Ctx, kind: str, action: str, **extra: Any) -> AuditRecord:
    return build_audit_record(BuildAuditRecordParams(**{**_base_row(ctx, kind, action), **extra}))


def _fail_closed(
    ctx: _Ctx,
    errors: list[DetectorError] | tuple[DetectorError, ...],
    latency: int | None,
    policy: ResolvedPolicy | None,
    findings: tuple[Finding, ...] = (),
    dropped: tuple[DroppedFinding, ...] = (),
) -> GuardResult:
    decision = Decision(
        action="hold", severity=None, findings=tuple(findings), dropped=tuple(dropped), errors=tuple(errors)
    )
    c = replace(ctx, policy=policy)
    try:
        audit = (
            _row(c, "decision", "hold", latency_ms=latency),
            *(_row(c, "error", "hold", error=e) for e in errors),
        )
    except Exception:  # noqa: BLE001
        audit = ()
    return GuardResult(decision=decision, audit=tuple(audit))


def _safe_audit_context(ctx: Any) -> Any:
    """Return `ctx` when it builds a valid audit row, else `None` (rows are still emitted)."""
    if ctx is None:
        return None
    try:
        build_audit_record(
            BuildAuditRecordParams(
                record_kind="decision", stage="guard_input", channel=None, action="pass", audit_context=ctx
            )
        )
    except Exception:  # noqa: BLE001
        return None
    return ctx


_MAX_SAFE_INTEGER = 2**53 - 1  # JS Number.MAX_SAFE_INTEGER: larger Unit.i values lose precision in TS


def _units_valid(units: Any) -> bool:
    """Doc-shape check run before any detector (ARCHITECTURE §5.1).

    `core:runguard`/`policy_invalid` covers non-increasing `Unit.i`; this mirrors the `scan_rules`
    unit check so the rule holds whether or not the policy enables an L1 pack.
    """
    if not isinstance(units, (list, tuple)):
        return False
    # -inf (not -1): the `< 0` test below is then the only check that rejects a negative first `i`.
    prev_i: float = float("-inf")
    for unit in units:
        if (
            not isinstance(unit, Unit)
            or isinstance(unit.i, bool)
            or not isinstance(unit.i, int)
            or unit.i < 0
            or unit.i > _MAX_SAFE_INTEGER
            or unit.i <= prev_i
            or not isinstance(unit.text, str)
        ):
            return False
        prev_i = unit.i
    return True


def _check_doc_shape(units: Any) -> bool:
    """Internal test hook (Task 002-20): the doc-shape check; True when the units are valid."""
    return _units_valid(units)


def _resolve_input(doc: Doc, policy_input: Any) -> Any:
    if isinstance(policy_input, (PolicyResolutionOk, PolicyResolutionError)):
        return policy_input
    if isinstance(policy_input, PolicyLookupInput):
        k = policy_input.key
        key = PolicyKey(tenant=k.tenant, type=k.type, composite=k.composite, channel=doc.channel)
        return resolve_policy(policy_input.policy_doc, key)
    return PolicyResolutionError(code="policy_missing")


async def run_guard(
    doc: Doc,
    policy_input: PolicyInput,
    adapters: Adapters | None = None,
) -> GuardResult:
    """Inspect an untrusted `Doc` before an LLM step and return `Decision` plus audit rows.

    Never raises: every failure path ends in a fail-closed `hold` `Decision` with a closed
    `ErrorCode` and text-free audit rows.

    Args:
        doc: Untrusted input document segmented into ordered units.
        policy_input: `PolicyResolution` or `PolicyLookupInput(policy_doc, key)`.
        adapters: Optional detectors, tokenizer, rule packs, audit context, clock, and deadline.

    Returns:
        `GuardResult` with the enforcement `Decision` and `AuditRecord` rows.
    """
    ad: Any = adapters if adapters is not None else Adapters()
    start_ms = _read_now(ad)
    ctx = _Ctx(
        doc=doc,
        policy=None,
        adapters=ad,
        ts=_format_ts(start_ms),
        audit_context=_safe_audit_context(_adapter(ad, "audit_context")),
    )
    t0 = time.monotonic()

    def latency() -> int:
        return max(0, _read_now(ad) - start_ms)

    policy: ResolvedPolicy | None = None
    try:
        resolution = _resolve_input(doc, policy_input)
        if isinstance(resolution, PolicyResolutionError):
            return _fail_closed(ctx, [DetectorError(source="core:policy", code=resolution.code)], latency(), None)
        policy = resolution.policy
        if doc.channel not in policy.channels:
            return _fail_closed(
                ctx, [DetectorError(source="core:policy", code="policy_missing")], latency(), policy
            )
        if not _units_valid(doc.units):
            return _fail_closed(
                ctx, [DetectorError(source="core:runguard", code="policy_invalid")], latency(), policy
            )
        return await _pipeline(doc, policy, ad, ctx, t0, start_ms)
    except Exception:  # noqa: BLE001 - never raise
        return _fail_closed(
            ctx, [DetectorError(source="core:runguard", code="policy_invalid")], latency(), policy
        )


async def _pipeline(
    doc: Doc, policy: ResolvedPolicy, ad: Any, base_ctx: _Ctx, t0: float, start_ms: int
) -> GuardResult:
    ctx = replace(base_ctx, policy=policy)
    channel = doc.channel

    def end_latency() -> int:
        return max(0, _read_now(ad) - start_ms)

    if len(doc.units) == 0:
        decision = decide([], policy, [], DecideOptions(channel=channel, dropped=()))
        return _finish(ctx, decision, [], [], [], end_latency())

    rule_packs = _adapter(ad, "rule_packs") or {}
    packs: list[RulePack] = []
    for name in policy.l1.packs:
        if rule_packs.get(name) is not None:
            packs.append(rule_packs[name])
        elif name in _BUNDLED_PACKS:
            packs.append(_load_bundled(name))
        else:
            return _fail_closed(
                ctx, [DetectorError(source="core:policy", code="policy_invalid")], end_latency(), policy
            )
    prefilter_on = policy.l2.prefilter is not None
    judge_on = policy.l2.judge is not None
    prefilter = _adapter(ad, "prefilter")
    judge = _adapter(ad, "judge")
    tokenizer = _adapter(ad, "tokenizer")
    if prefilter_on and prefilter is not None and policy.l2.max_tokens > prefilter.max_tokens:
        return _fail_closed(
            ctx, [DetectorError(source="core:policy", code="policy_invalid")], end_latency(), policy
        )

    # Rule C-12: `span.max_units` must be an exact positive safe int before any detector call (the schema bounds
    # it to 1..2**53-1; a hand-built resolution is checked here), else always-hold `policy_invalid`.
    span_max_units: Any = policy.span.max_units  # read once; the exact copy below is used for every later use
    mu_type = type(span_max_units)
    if issubclass(mu_type, bool) or not issubclass(mu_type, int):
        return _fail_closed(
            ctx, [DetectorError(source="core:runguard", code="policy_invalid")], end_latency(), policy
        )
    checked_max_units = int.__add__(span_max_units, 0)
    if not 1 <= checked_max_units <= 2**53 - 1:
        return _fail_closed(
            ctx, [DetectorError(source="core:runguard", code="policy_invalid")], end_latency(), policy
        )

    errors: list[DetectorError] = []
    l2 = prefilter_on or judge_on
    if (
        (prefilter_on and prefilter is None)
        or (judge_on and judge is None)
        or (l2 and tokenizer is None)
    ):
        _add_error(errors, "core:adapters", "adapter_missing")
        l2 = False

    # One monotonic budget: absent / +inf = unbounded; NaN, -inf, non-numbers, <= 0 = exhausted.
    budget = _adapter(ad, "deadline_ms")

    def remaining() -> int | None:
        if budget is None or budget == math.inf:
            return None
        if isinstance(budget, bool) or not isinstance(budget, (int, float)) or math.isnan(budget):
            return -1
        if budget == -math.inf:
            return -1
        return math.floor(budget - (time.monotonic() - t0) * 1000)

    norm_opts = NormalizeOptions(format_chars=policy.normalize.format_chars, nfkc=policy.normalize.nfkc)
    prepared = prepare_document(doc, norm_opts)
    norms: dict[int, Any] = {}
    norm_units: list[Unit] = []
    for idx, u in enumerate(doc.units):
        n = normalize(u.text, norm_opts)
        # Same function and options as the span preparation: hand the result over (normalized once per call).
        seed_prepared_unit(prepared, idx, u.text, n)
        norms[u.i] = n
        norm_units.append(Unit(i=u.i, text=n.text))
    norm_doc = Doc(channel=doc.channel, lang=doc.lang, units=tuple(norm_units))

    infos: list[_FindingInfo] = []
    l1: list[Finding] = []
    for pack in packs:
        for f in scan_rules(doc, pack):
            shaped = _shape(f, severity=None)
            l1.append(shaped)
            infos.append(_FindingInfo(finding=shaped, span_check="skipped"))

    drops1: list[_DropInfo] = []
    retry_non_crit: list[_DropInfo] = []
    final_drops: list[_DropInfo] = []
    intermediate: list[_DropInfo] = []
    # One sanitized judge source for every judge-attributed error (rule C-11): an off-pattern or
    # unreadable id would make the audit reject the whole record.
    judge_source = "core:deadline"
    if judge is not None:
        try:
            judge_source = safe_source(judge.id)
        except Exception:  # noqa: BLE001 - an unreadable id falls back to the default source
            judge_source = DEFAULT_SOURCE

    def timeout_error() -> None:
        if judge_on:
            _add_error(errors, judge_source, "judge_timeout")
        else:
            _add_error(errors, "core:deadline", "deadline_exceeded")

    if l2:
        rem0 = remaining()
        if rem0 is not None and rem0 <= 0:
            timeout_error()
            l2 = False

    if l2:
        rem = remaining()
        timeout_s = None if rem is None else rem / 1000.0
        try:
            coro = windows(
                norm_doc,
                WindowsOptions(
                    tokenizer=tokenizer,
                    max_tokens=policy.l2.max_tokens,
                    overlap_tokens=policy.l2.overlap_tokens,
                    timeout_s=timeout_s,
                ),
            )
            wins: tuple[Window, ...] = await (coro if timeout_s is None else asyncio.wait_for(coro, timeout_s))
            left = remaining()
            if left is not None and left <= 0:
                # the tokenizer returned late (ignoring cancellation): the stage still timed out
                raise TimeoutError
        except TimeoutError:
            _add_error(errors, "core:tokenizer", "tokenizer_timeout")
            wins = ()
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "code", None)
            known = type(e).__name__ == "TokenizerError" and isinstance(code, str) and code in _ERROR_CODES
            _add_error(errors, "core:tokenizer", code if known else "tokenizer_error")
            wins = ()

        if len(wins) > 0:
            flagged = overlapping_windows(wins, l1, norms)
            if prefilter_on:
                res = await detect(
                    wins,
                    prefilter,
                    DetectOptions(threshold=policy.l2.threshold, deadline_ms=remaining()),
                )
                for e in res.errors:
                    _add_error(errors, e.source, e.code)
                metas = {m.window_idx: m for m in res.window_meta}
                scored: set[int] = set()
                for m in res.window_meta:
                    sc = m.score
                    if isinstance(sc, (int, float)) and not isinstance(sc, bool) and math.isfinite(sc):
                        scored.add(m.window_idx)
                        if sc >= policy.l2.threshold:
                            flagged.add(m.window_idx)
                for f in res.findings:
                    shaped = _shape(f, severity=None)
                    if isinstance(shaped.window_idx, int):
                        flagged.add(shaped.window_idx)
                    meta = metas.get(shaped.window_idx) if isinstance(shaped.window_idx, int) else None
                    infos.append(
                        _FindingInfo(
                            finding=shaped,
                            meta=meta,
                            model_sha256=res.model_sha256,
                            threshold=policy.l2.threshold,
                            span_check="skipped",
                        )
                    )
                if res.errors:
                    flagged.update(w.idx for w in wins)
                else:
                    missing = False
                    for w in wins:
                        if w.idx not in scored:
                            flagged.add(w.idx)
                            missing = True
                    if missing:
                        pid = prefilter.id
                        is_sidecar = isinstance(pid, str) and pid.startswith("sidecar:")
                        # An off-pattern id would make the audit reject the error row (rule C-11).
                        src = safe_source(pid)
                        _add_error(errors, src, "sidecar_error" if is_sidecar else "detector_error")

            if judge_on:
                selected = (
                    list(wins)
                    if policy.l2.judge_coverage == "all_windows"
                    else [w for w in wins if w.idx in flagged]
                )
                max_units = checked_max_units

                def evaluate(
                    res: Any, sent: list[Window], attempt: int
                ) -> tuple[list[_FindingInfo], list[_DropInfo], list[DetectorError]]:
                    sent_by_idx = {w.idx: w for w in sent}
                    metas = {m.window_idx: m for m in res.window_meta}
                    verified: list[_FindingInfo] = []
                    drops: list[_DropInfo] = []
                    errs: list[DetectorError] = []
                    seen: set[str] = set()
                    for f in res.findings:
                        idx = f.window_idx
                        win = sent_by_idx.get(idx) if isinstance(idx, int) else None
                        try:
                            sev = severity_of(f)
                        except Exception:  # noqa: BLE001
                            _add_error(errs, judge_source, "judge_invalid")
                            continue
                        if win is None:
                            _add_error(errs, judge_source, "judge_invalid")
                            continue
                        base = _shape(f, severity=sev)
                        vr = verify_span_prepared(
                            base,
                            prepared,
                            VerifySpanOptions(max_units=max_units, window=win),
                        )
                        meta = metas.get(win.idx)
                        if vr.ok:
                            finding = replace(base, span=vr.span)
                            k = _span_key(finding)
                            if k in seen:
                                continue
                            seen.add(k)
                            verified.append(_FindingInfo(finding=finding, meta=meta, span_check="ok"))
                        else:
                            drops.append(
                                _DropInfo(
                                    dropped=DroppedFinding(finding=base, reason=vr.reason),
                                    meta=meta,
                                    attempt=attempt,
                                )
                            )
                    return verified, drops, errs

                judge_verified: list[_FindingInfo] = []
                seen_verified: set[str] = set()

                def add_verified(items: list[_FindingInfo]) -> None:
                    for x in items:
                        k = _span_key(x.finding)
                        if k not in seen_verified:
                            seen_verified.add(k)
                            judge_verified.append(x)

                if selected:
                    rem1 = remaining()
                    if rem1 is not None and rem1 <= 0:
                        _add_error(errors, judge_source, "judge_timeout")
                    else:
                        res = await detect(selected, judge, DetectOptions(deadline_ms=rem1, max_units=max_units))
                        for e in res.errors:
                            _add_error(errors, e.source, e.code)
                        v, d, er = evaluate(res, selected, 1)
                        for e in er:
                            _add_error(errors, e.source, e.code)
                        add_verified(v)
                        drops1.extend(d)

                def is_crit(d: _DropInfo) -> bool:
                    return d.dropped.finding.severity == "critical"

                pending: dict[int, list[_DropInfo]] = {}
                for d in drops1:
                    if is_crit(d):
                        pending.setdefault(d.dropped.finding.window_idx, []).append(d)  # type: ignore[arg-type]
                win_by_idx = {w.idx: w for w in wins}
                stopped: set[int] = set()
                retry_failed = False
                aborted = False
                retry_no = 1
                while retry_no <= policy.span.max_retries and not aborted:
                    attempt_no = retry_no + 1
                    todo = sorted(k for k in pending if k not in stopped)
                    if not todo:
                        break
                    for widx in todo:
                        rem = remaining()
                        if rem is not None and rem <= 0:
                            _add_error(errors, judge_source, "judge_timeout")
                            retry_failed = True
                            aborted = True
                            break
                        prev = pending[widx]
                        reasons = tuple(sorted({d.dropped.reason for d in prev}))
                        sent = [win_by_idx[widx]]
                        res = await detect(
                            sent,
                            judge,
                            DetectOptions(
                                deadline_ms=rem,
                                max_units=max_units,
                                retry=DetectRetryContext(attempt=attempt_no, reasons=reasons),
                            ),
                        )
                        if res.errors:
                            for e in res.errors:
                                _add_error(errors, e.source, e.code)
                            retry_failed = True
                            stopped.add(widx)
                            continue
                        v, d, er = evaluate(res, sent, attempt_no)
                        if er:
                            for e in er:
                                _add_error(errors, e.source, e.code)
                            retry_failed = True
                            stopped.add(widx)
                            continue
                        add_verified(v)
                        new_crit = [x for x in d if is_crit(x)]
                        retry_non_crit.extend(x for x in d if not is_crit(x))
                        resolved = any(
                            x.finding.severity == "critical" and x.finding.window_idx == widx for x in v
                        )
                        if resolved:
                            intermediate.extend(prev)
                            intermediate.extend(new_crit)
                            del pending[widx]
                        elif new_crit:
                            intermediate.extend(prev)
                            pending[widx] = new_crit
                    retry_no += 1
                crit_final = [d for lst in pending.values() for d in lst]
                merged = (
                    [d for d in drops1 if not is_crit(d) or any(d is c for c in crit_final)]
                    + retry_non_crit
                    + [d for d in crit_final if d.attempt > 1]
                )
                final_drops = []
                seen_drop: set[str] = set()
                for d in merged:
                    k = json.dumps([_span_key(d.dropped.finding), d.dropped.reason])
                    if k not in seen_drop:
                        seen_drop.add(k)
                        final_drops.append(d)
                if crit_final and (policy.span.on_invalid_critical_span == "hold" or retry_failed):
                    _add_error(errors, "core:span", "critical_span_unverified")
                infos.extend(judge_verified)

    findings = [i.finding for i in infos]
    decision = decide(
        findings,
        policy,
        errors,
        DecideOptions(channel=channel, dropped=tuple(d.dropped for d in final_drops)),
    )
    return _finish(ctx, decision, infos, final_drops, intermediate, end_latency())


def _finish(
    ctx: _Ctx,
    decision: Decision,
    infos: list[_FindingInfo],
    final_drops: list[_DropInfo],
    intermediate: list[_DropInfo],
    latency: int,
) -> GuardResult:
    try:
        action = decision.action
        rows: list[AuditRecord] = [_row(ctx, "decision", action, severity=decision.severity, latency_ms=latency)]
        for i in infos:
            f = i.finding
            rows.append(
                _row(
                    ctx,
                    "finding",
                    action,
                    layer=f.layer,
                    source=f.source,
                    threshold=i.threshold,
                    window=f.window_idx,
                    span=f.span,
                    addressee=f.addressee,
                    target=f.target,
                    mode=f.mode,
                    severity=f.severity,
                    score=f.score,
                    as_said=f.as_said,
                    model_sha256=i.model_sha256,
                    nonce_sha256=getattr(i.meta, "nonce_sha256", None),
                    span_check=i.span_check,
                    llm_call_id=getattr(i.meta, "call_id", None),
                    latency_ms=getattr(i.meta, "latency_ms", None),
                )
            )

        def drop_row(d: _DropInfo, attempt: int | None) -> AuditRecord:
            f = d.dropped.finding
            return _row(
                ctx,
                "dropped",
                action,
                layer=f.layer,
                source=f.source,
                window=f.window_idx,
                addressee=f.addressee,
                target=f.target,
                mode=f.mode,
                severity=f.severity,
                as_said=f.as_said,
                nonce_sha256=getattr(d.meta, "nonce_sha256", None),
                span_check=d.dropped.reason,
                attempt=attempt,
                llm_call_id=getattr(d.meta, "call_id", None),
                latency_ms=getattr(d.meta, "latency_ms", None),
            )

        for d in final_drops:
            rows.append(drop_row(d, d.attempt if d.attempt > 1 else None))
        for e in decision.errors:
            rows.append(_row(ctx, "error", action, error=e))
        for d in intermediate:
            rows.append(drop_row(d, d.attempt))
        return GuardResult(decision=decision, audit=tuple(rows))
    except Exception:  # noqa: BLE001 - AuditError or any row failure fails closed
        errors = [*decision.errors, DetectorError(source="core:audit", code="policy_invalid")]
        assert ctx.policy is not None
        held = decide(
            decision.findings,
            ctx.policy,
            errors,
            DecideOptions(channel=ctx.doc.channel, dropped=decision.dropped),
        )
        return _fail_closed(ctx, list(held.errors), latency, ctx.policy, held.findings, held.dropped)


__all__ = ["run_guard"]
