"""e3_report.run_params: a campaign file that is not the one the runs recorded (blocks removed, indices shifted)
resolves each run from its own record to the same parameters the index gives."""
from pathlib import Path

import pytest

from orchestrator import e3_report

ROOT = Path(__file__).resolve().parents[2]
CAMPAIGNS = ["final_e3_main", "final_e3b_main", "final_e3b_lp"]


@pytest.mark.parametrize("name", CAMPAIGNS)
def test_a_changed_campaign_file_gives_each_run_the_parameters_its_index_gives(tmp_path, monkeypatch, name):
    runs = e3_report.campaign_runs(name)
    assert runs, name
    want = {r: e3_report.run_params(r) for r in runs}
    # the same campaign with a line added: its SHA-256 differs, so run_params cannot use the recorded index
    src = (ROOT / "campaigns" / "final" / f"{name}.yaml").read_text()
    (tmp_path / "campaigns" / "final").mkdir(parents=True)
    (tmp_path / "campaigns" / "final" / f"{name}.yaml").write_text(src + "\n# changed\n")
    monkeypatch.setattr(e3_report, "ROOT", tmp_path)
    for r in runs:
        assert e3_report.run_params(r) == want[r], r.name


def test_no_unique_match_is_refused(tmp_path, monkeypatch):
    run = e3_report.campaign_runs("final_e3_main")[0]
    (tmp_path / "campaigns" / "final").mkdir(parents=True)
    (tmp_path / "campaigns" / "final" / "final_e3_main.yaml").write_text("changed\n")
    real = e3_report.cmp.load(ROOT / "campaigns" / "final" / "final_e3_main.yaml")
    for p in real.runs:  # a copy in which no run has this run's cell
        p["cell"] = "z"
    monkeypatch.setattr(e3_report.cmp, "load", lambda f, *a, **k: real)
    monkeypatch.setattr(e3_report, "ROOT", tmp_path)
    with pytest.raises(SystemExit, match="0 runs"):
        e3_report.run_params(run)
