"""orchestrator.clockcheck: residual limit, retries, rejection; the runner refuses a rejected check."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from orchestrator import clockcheck, manifest, run
from tests import needs

HZ = 110_000_000


def points(late_ms: float = 0.0) -> list[tuple[int, int]]:
    """11 lines one second apart; line 5 arrives late by late_ms."""
    return [(k, int(k * 1e9 + (late_ms * 1e6 if k == 5 else 0))) for k in range(11)]


def fake(monkeypatch: pytest.MonkeyPatch, lates: list[float]) -> list[int]:
    calls: list[int] = []

    def attempt(args):
        calls.append(1)
        pts = points(lates[len(calls) - 1])
        return 0, f"ocd {len(calls)}\n", [(ns, b"#clk,%d" % k) for k, ns in pts], pts

    monkeypatch.setattr(clockcheck, "attempt", attempt)
    return calls


ARGS = ["--cfg", "x.cfg", "--image", "x.elf", "--nominal-hz", str(HZ)]


def test_a_late_line_is_rejected_and_the_retry_accepted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake(monkeypatch, [20.0, 0.0])
    assert clockcheck.main(ARGS + ["--out-dir", str(tmp_path)]) == 0
    assert len(calls) == 2
    res = json.loads((tmp_path / "clockcheck.json").read_text())
    assert res["accepted"] and res["max_residual_limit_s"] == clockcheck.MAX_RESIDUAL_S
    assert [(a["attempt"], a["accepted"]) for a in res["attempts"]] == [(1, False), (2, True)]
    assert res["attempts"][0]["max_residual_s"] > 4e-3 and res["max_residual_s"] < 1e-9
    assert (tmp_path / "openocd_attempt1.log").read_text() == "ocd 1\n"
    assert (tmp_path / "openocd.log").read_text() == "ocd 2\n"
    assert (tmp_path / "clockcheck_attempt1.log").exists() and not (tmp_path / "clockcheck_rejected.json").exists()


def test_every_attempt_rejected_writes_the_rejected_file_and_exits_5(tmp_path: Path,
                                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake(monkeypatch, [20.0] * 4)
    assert clockcheck.main(ARGS + ["--out-dir", str(tmp_path)]) == 5
    assert len(calls) == 1 + clockcheck.RETRIES
    assert not (tmp_path / "clockcheck.json").exists()
    rej = tmp_path / "clockcheck_rejected.json"
    res = json.loads(rej.read_text())
    assert not res["accepted"] and len(res["attempts"]) == 4
    assert sorted(p.name for p in tmp_path.glob("clockcheck_attempt*.log")) == [
        f"clockcheck_attempt{n}.log" for n in (1, 2, 3)]
    m = manifest.clock_check(rej)["clock_check"]
    assert m["accepted"] is False and [a["attempt"] for a in m["attempts"]] == [1, 2, 3, 4]


def test_a_limit_from_the_command_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake(monkeypatch, [3.0])
    assert clockcheck.main(ARGS + ["--out-dir", str(tmp_path), "--max-residual-ms", "1", "--retries", "0"]) == 5


def test_the_threshold_is_the_one_derived_from_the_clean_checks() -> None:
    d = clockcheck.derive_threshold(until=clockcheck.DERIVED_UNTIL)
    needs.present(len(d["checks"]) >= 26, "the 26 clock checks the threshold was derived from")
    assert (d["clean"], len(d["checks"])) == (16, 26)
    assert d["threshold_s"] == clockcheck.MAX_RESIDUAL_S
    # Every L552 nominal check (the campaign clock) that is not clean is over the limit.
    assert all(r["max_residual_s"] > clockcheck.MAX_RESIDUAL_S
               for r in d["checks"] if (r["board"], r["clock"]) == ("l552zeq", "nominal") and not r["clean"])


def test_old_results_without_attempts_still_go_into_a_manifest(tmp_path: Path) -> None:
    f = tmp_path / "clockcheck.json"
    f.write_text(json.dumps({"measured_hz": 110.2e6, "deviation": 0.0018, "max_residual_s": 1e-3}))
    assert "attempts" not in manifest.clock_check(f)["clock_check"]


def test_the_runner_refuses_to_start_on_a_rejected_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(run, "git", lambda *a: "0" * 12)
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 5))
    with pytest.raises(run.ClockCheckRejected):
        run.ensure_clockcheck("l552zeq", "nominal", host=False)
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 2))
    with pytest.raises(subprocess.CalledProcessError):
        run.ensure_clockcheck("l552zeq", "nominal", host=False)
