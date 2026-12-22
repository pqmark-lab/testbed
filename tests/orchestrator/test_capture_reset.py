"""orchestrator/capture.py reset_only (R1's reset group): provenance-checked, never programs, nrfutil refused."""

from __future__ import annotations

from pathlib import Path

from orchestrator import capture


def test_reset_only_is_refused_for_an_image_not_built_here(monkeypatch, tmp_path):
    monkeypatch.setattr("orchestrator.provenance.check", lambda p: "fw_commit.h is not HEAD")
    r = capture.reset_only(["interface/stlink.cfg"], tmp_path / "x.elf", None)
    assert r.returncode == 97 and "refused to reset" in r.stderr


def test_reset_only_refuses_nrfutil_boards(monkeypatch, tmp_path):
    monkeypatch.setattr("orchestrator.provenance.check", lambda p: None)
    r = capture.reset_only([capture.NRFUTIL_PREFIX + "nrf54l"], tmp_path / "x.elf", None)
    assert r.returncode == 96


def test_reset_only_resets_and_runs_without_programming(monkeypatch, tmp_path):
    monkeypatch.setattr("orchestrator.provenance.check", lambda p: None)
    seen = {}

    def fake(cmd, **kw):
        seen["cmd"] = cmd
        return capture.subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(capture.subprocess, "run", fake)
    capture.reset_only(["interface/stlink.cfg", "target/stm32l5x.cfg"], Path("x.elf"), None, adapter_serial="066C")
    cmd = " ".join(seen["cmd"])
    assert "-c init -c reset run -c shutdown" in cmd and "adapter serial 066C" in cmd
    assert "program" not in cmd
