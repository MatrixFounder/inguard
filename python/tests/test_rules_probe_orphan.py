"""P-4: a ReDoS probe child ends on its own (kernel RLIMIT_CPU) when its parent is SIGKILLed.

A parent process runs `lint_rule_pack` on a catastrophic pattern. The test waits until the probe
child has burned >= 0.3 s of CPU (proof that it read its whole stdin and the regex is running),
SIGKILLs the parent, asserts the child is still alive, then samples the child's CPU time until it
is gone. Verdict: gone with last CPU >= N - 1 s = pass; CPU > N + 2 s = fail (limit too high or
absent); wall guard expiry = fail "starved, no verdict".
"""

from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest

PYTHON_DIR = str(Path(__file__).resolve().parents[1])
# Passes the static checks, catastrophic in the probe.
PATTERN = "a{0,32}a{0,32}bc" * 5 + "z"
START_ALLOWANCE_MS = 3000  # parent timeout T = 50 + 3000 = 3050 ms
CPU_LIMIT_S = 2 * 4 + 1  # N = 2 * ceil(3.05) + 1, mirrors _run_probe_batch
WALL_GUARD_S = 300

_BODY = f"""
from inguard.rules import CompiledRule, LintOptions, RulePack, lint_rule_pack
pack = RulePack(schema="inguard.rules/1", pack="p", lang="en", version="1.0.0",
                rules=(CompiledRule(id="x", family="t", pattern={PATTERN!r}),))
lint_rule_pack(pack, LintOptions(probe_ms=50, start_allowance_ms={START_ALLOWANCE_MS}))
"""
_IGNORE_XCPU = """
import signal
signal.signal(signal.SIGXCPU, signal.SIG_IGN)
signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGXCPU})
"""


def _ps(*args: str) -> str:
    return subprocess.run(["ps", *args], capture_output=True, text=True).stdout


def _children(pid: int) -> list[int]:
    out = subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout
    return [int(x) for x in out.split()]


def _start_time(pid: int) -> str:
    return _ps("-o", "lstart=", "-p", str(pid)).strip()


def _alive(pid: int) -> bool:
    """A zombie counts as gone (it already ended; only the reaping is pending)."""
    st = _ps("-o", "stat=", "-p", str(pid)).strip()
    return bool(st) and not st.startswith("Z")


def _cpu_seconds(pid: int) -> float | None:
    if sys.platform.startswith("linux"):
        try:
            data = Path(f"/proc/{pid}/stat").read_text()
        except OSError:
            return None
        rest = data[data.rindex(")") + 2 :].split()
        return (int(rest[11]) + int(rest[12])) / os.sysconf("SC_CLK_TCK")
    t = _ps("-o", "time=", "-p", str(pid)).strip()  # [[H:]M:]SS[.cc]
    if not t:
        return None
    acc = 0.0
    for part in t.split(":"):
        acc = acc * 60 + float(part)
    return acc


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX RLIMIT_CPU / pgrep")
@pytest.mark.parametrize("ignore_xcpu", [False, True], ids=["plain", "sigxcpu-ignored-and-blocked"])
def test_probe_child_ends_on_its_own_after_parent_sigkill(ignore_xcpu: bool) -> None:
    src = (_IGNORE_XCPU if ignore_xcpu else "") + _BODY
    env = {**os.environ, "PYTHONPATH": PYTHON_DIR}
    parent = subprocess.Popen([sys.executable, "-c", src], env=env)
    recorded = {parent.pid: _start_time(parent.pid)}
    try:
        child = None
        deadline = time.monotonic() + 30
        while child is None and time.monotonic() < deadline:
            time.sleep(0.05)
            kids = _children(parent.pid)
            child = kids[0] if kids else None
        assert child is not None, "probe child found under the parent"
        recorded[child] = _start_time(child)
        cpu = 0.0
        deadline = time.monotonic() + 30
        while cpu < 0.3 and time.monotonic() < deadline:
            assert _alive(child), "probe child must still run before the parent is killed"
            time.sleep(0.05)
            c = _cpu_seconds(child)
            # CPU time only grows; a zombie reads 0, so keep the maximum (Q-16).
            cpu = max(cpu, c) if c is not None else cpu
        assert cpu >= 0.3, f"probe child never reached 0.3 CPU-s ({cpu})"
        os.kill(parent.pid, signal.SIGKILL)
        parent.wait(timeout=30)
        assert _alive(child), "probe child must outlive the killed parent (else the test proves nothing)"

        last = cpu
        t0 = time.monotonic()
        while _alive(child):
            c = _cpu_seconds(child)
            if c is not None:
                # Max, not last: the child can end between _alive() and this read (Q-16).
                last = max(last, c)
            assert last <= CPU_LIMIT_S + 2, (
                f"orphan used {last} CPU-s, limit N = {CPU_LIMIT_S}: the child-side limit is missing or too high"
            )
            assert time.monotonic() - t0 < WALL_GUARD_S, f"starved, no verdict: orphan at {last} CPU-s"
            time.sleep(0.2)
        assert last >= CPU_LIMIT_S - 1, (
            f"orphan ended at {last} CPU-s, before N - 1 = {CPU_LIMIT_S - 1}: limit too low or worker died early"
        )
    finally:
        for pid, st in recorded.items():
            if _alive(pid) and _start_time(pid) == st:
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
