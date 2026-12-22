"""Bundle schema 0.1.8 (2026-12-14): the bench in the registry. Each value is read from a tracked file (the boards'
linker scripts, the link-profile files, NOTICE, the ground registry, the released runs' manifests); these tests read
the same files another way and compare, and check that no private ground value reaches the bundle."""
import json
import re
from pathlib import Path

import pytest

from emulator.profile import load_profile
from orchestrator import bundle
from orchestrator.registry import load

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_RUNS = {  # one released run per experiment and board, as the run index names them
    "e1": "data/raw/e1/l4r5zi", "e2": "data/raw/e2/l552zeq", "e3": "data/raw/e3/l552zeq", "e4": "data/raw/e4/l552zeq"}


def _some_manifests() -> dict[str, dict]:
    out = {}
    for exp, d in SAMPLE_RUNS.items():
        ms = sorted((ROOT / d).rglob("manifest.json"))
        ms = [m for m in ms if json.loads(m.read_text()).get("clock", {}).get("sysclk_hz")]
        assert ms, d
        out[f"r_{exp}"] = {"manifest": str(ms[0].relative_to(ROOT))}
    return out


def test_run_experiment_is_the_raw_directory() -> None:
    assert bundle.run_experiment("data/raw/e2/l552zeq/final_e2_main-x/manifest.json") == "E2"
    assert bundle.run_experiment("data/raw/e1/pico2/mlkem_native/abc/r/manifest.json") == "E1"


def test_linker_memory_matches_the_scripts() -> None:
    boards = load().boards
    for board in ("l4r5zi", "l552zeq", "l552zeq_b", "pico2", "pico2_rv"):  # the boards of release 1.0
        b = boards[board]
        fw = boards[b["build_as"]]["firmware_dir"] if b.get("build_as") else b["firmware_dir"]
        m = bundle.linker_memory(fw)
        for ld in m["memory_source"]:
            text = (ROOT / ld).read_text()
            for region, kib in (("FLASH", m["flash_kib"]), ("RAM", m["sram_kib"])):
                n, unit = re.search(rf"\b{region}\s*\([a-z]+\)\s*:.*LENGTH\s*=\s*(\d+)\s*([KM])", text).groups()
                assert int(n) * (1024 if unit == "M" else 1) == kib, (ld, region)


def test_linker_memory_refuses_a_layout_it_does_not_know(tmp_path, monkeypatch) -> None:
    """A script with RRAM and two RAM regions (as on the nRF54L15): no single flash and SRAM figure is read from it."""
    (tmp_path / "fw").mkdir()
    (tmp_path / "fw" / "x.ld").write_text("MEMORY\n{\n    RRAM (rx)  : ORIGIN = 0x00000000, LENGTH = 1524K\n"
                                          "    RAM  (rwx) : ORIGIN = 0x20000000, LENGTH = 128K\n"
                                          "    RAM2 (rwx) : ORIGIN = 0x20020000, LENGTH = 128K\n}\n")
    monkeypatch.setattr(bundle, "ROOT", tmp_path)
    with pytest.raises(SystemExit, match="no FLASH and RAM lengths"):
        bundle.linker_memory("fw")


def test_profile_ranges_match_the_emulator() -> None:
    for name in ("ideal", "leo_narrow", "leo_broad", "nb_iot", "ot_serial"):
        p = load_profile(name)
        got = bundle.profile_parameters(f"emulator/profiles/{name}.yaml")
        assert got["mtu_bytes"] == p.mtu_bytes and got["pass"] == bool(p.breakpoints)
        if not p.breakpoints:
            assert got["rate_bps"] == [p.rate_bps] * 2 and got["delay_ms"] == [p.delay_ms] * 2
            continue
        # the emulator's own state over the pass, every 0.5 s: its extremes are the bundle's range
        states = [p.state_at(t / 2) for t in range(0, int(got["pass_duration_s"]) * 2 + 1)]
        assert [min(s.rate_bytes_per_s for s in states) * 8, max(s.rate_bytes_per_s for s in states) * 8] == \
            [float(x) for x in got["rate_bps"]]
        assert [round(min(s.delay_s for s in states) * 1000, 6), round(max(s.delay_s for s in states) * 1000, 6)] == \
            [float(x) for x in got["delay_ms"]]
        for k in ("p_loss_good", "p_loss_bad"):
            assert [min(getattr(s, k) for s in states), max(getattr(s, k) for s in states)] == got["loss"][k], k


def test_bench_registry_from_manifests_and_no_private_ground_value() -> None:
    reg = {"boards": [{"id": "l4r5zi", "name": "x", "core": "cortex-m4"}, {"id": "l552zeq", "name": "y", "core": "m33"}],
           "grounds": [{"id": "pi4b", "name": "Raspberry Pi 4 ground station"}],
           "libraries": [{"id": "mlkem_native", "kind": "open", "source": "libs/mlkem-native", "version": "v", "hash": "h"}],
           "link_profiles": [{"id": "nb_iot", "name": "nb_iot"}]}
    runs = _some_manifests()
    out = bundle.bench_registry(reg, runs)
    seen = {}
    for e in runs.values():
        m = json.loads((ROOT / e["manifest"]).read_text())
        seen.setdefault(m["board"]["id"], set()).add(int(m["clock"]["sysclk_hz"]))
    for b in out["boards"]:
        assert {c["hz"] for c in b["clocks"]} == seen.get(b["id"], set()), b["id"]
    assert out["libraries"][0]["licence_note"] == "Apache-2.0 OR ISC OR MIT (LICENSE)"
    g, = out["grounds"]
    assert set(g) == {"id", "name", "hardware", "roles", "experiments"}
    private = load().grounds["pi4b"]
    text = json.dumps(out)

    def leaves(x, path=""):
        if isinstance(x, dict):
            for k, v in x.items():
                yield from leaves(v, f"{path}/{k}")
        elif isinstance(x, list):
            for v in x:
                yield from leaves(v, path)
        elif isinstance(x, str) and len(x) >= 4:
            yield path, x
    # every value of the ground's entry stays out of the bundle, apart from the three meant for it
    public = {"/public_name", "/public_roles", "/platform/model"}
    leaked = [(k, v) for k, v in leaves(private) if k not in public and v in text]
    assert not leaked, leaked
    assert g["hardware"] == private["platform"]["model"] and g["roles"] == private["public_roles"]
