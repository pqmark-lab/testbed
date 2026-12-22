"""E2-paired (orchestrator/bundle_e2paired.py; schema 0.1.6): one row per pair of trials on the same seed, durations only
where both sessions completed, and one figure point per comparison inside its own interval."""

from pathlib import Path

import json
import subprocess

import pytest

from orchestrator import bundle_e2paired as bp
from orchestrator import bundle, e2_pair

ROOT = bundle.ROOT



def _rid(d: Path) -> str:
    return d.name.removesuffix("-s00")


def test_every_new_comparison_pairs_the_trials_present_in_both_arms():
    rows, runs = bp.rows(_rid)
    cs = bp.new_comparisons()
    assert len(cs) == 17 and {c["group"] for c in cs} == {"B1", "B2", "B3", "B4"}
    for c in cs:
        da, db = bp.pp.run_dir(str(c["run_a"])), bp.pp.run_dir(str(c["run_b"]))
        n = len(set(e2_pair.trials([da])) & set(e2_pair.trials([db])))
        mine = [r for r in rows if r["run_ids"] == [_rid(da), _rid(db)] and r["dimensions"]["group"] == c["group"]]
        assert len(mine) == n, (c["run_a"], c["run_b"])
    assert {x for r in rows for x in r["run_ids"]} <= set(runs) and all(r["run_id"] == r["run_ids"][0] for r in rows)
    assert all("run_b" not in r["dimensions"] and isinstance(r["dimensions"]["trial"], int) and r["note"].startswith("trial ")
               for r in rows)
    assert len(runs) == 23 and all(k.startswith("paper1_run-85230a6-") for k in runs)


def test_durations_only_where_both_sessions_completed():
    rows, _ = bp.rows(_rid)
    for r in rows:
        m = r["measures"]
        both = m["session_a"] == m["session_b"] == "ok"
        assert (m["handshake_s_a"] is not None and m["handshake_s_b"] is not None) == both or not both
        if not both:
            assert m["handshake_s_a"] is None and m["handshake_s_b"] is None
        assert {m["late_a"], m["late_b"]} <= {"yes", "no"}


def test_the_figure_points_sit_in_their_intervals_and_cite_both_runs():
    f = bp.figure(_rid)
    pts = [p for s in f["series"] for p in s["points"]]
    assert pts and f["comparison"] == bp.COMPARISON
    for p in pts:
        assert p["low"] <= p["y"] <= p["high"] and len(p["run_ids"]) == 2


def test_the_findings_numbers_are_the_csvs():
    """The decision of 2026-12-09 09:00 ET, ruling 1: the four findings, their numbers equal paper1_pairs.csv's, the cells
    named in words, design_rule None, each citing the ratio figure."""
    fs = bp.findings(_rid)
    assert [f["id"] for f in fs] == ["e2p_rate_limit_shortens", "e2p_window_with_limit", "e2p_cookie", "e2p_rto"]
    R = bp._csv_rows()
    for f in fs:
        assert f["design_rule"] is None and f["evidence"]["figure_ids"] == ["e2_paired_ratio"] and f["evidence"]["run_ids"]
        assert "cell a" not in f["text"] and "cell b" not in f["text"] and "cell f" not in f["text"]
        assert f["comparison"] == bp.COMPARISON
    b240 = R[("B1", "rate limit off -> on, window 3", "b", "240")]
    t = fs[0]["text"]
    assert f"{float(b240['dur_median_ratio']):.3f} (95 % interval {float(b240['dur_ratio_ci_low']):.3f}–" in t
    assert f"the {b240['hs_b_only']} handshakes that failed" in t
    k3 = R[("B3", "cookie off -> on (the lost HelloRetryRequest)", "a", "0")]
    assert f"exact McNemar p {k3['hs_in_step_mcnemar_p']})" in fs[2]["text"] and k3["hs_mcnemar_p"] not in fs[2]["text"]
    assert fs[2]["text"].startswith("With the server's cookie exchange on")


def test_the_findings_keep_the_algorithm_names_case():
    for f in bp.findings(_rid):
        for t in (f["text"], f["statistic"]):
            assert "x25519" not in t and "ml-kem" not in t and "ml-dsa" not in t and "ecdsa" not in t


def test_e2_paired_rows_have_unique_keys_and_trial_is_not_a_filter():
    """The decision of 2026-12-11 21:45 ET, item 2: the pair's trial index is a dimension (filter false), so every row's
    key (its dimensions) is unique."""
    rows, _ = bp.rows(_rid)
    keys = [tuple(sorted(r["dimensions"].items())) for r in rows]
    assert len(keys) == len(set(keys))
    exp = bp.experiment(_rid)[0]
    trial = next(d for d in exp[5] if d["name"] == "trial")
    assert trial["filter"] is False


@pytest.fixture(scope="module")
def launch(tmp_path_factory):
    """The launch-style bundle: vendor-free, with E2-paired and its findings."""
    import subprocess
    from orchestrator import bundle
    tag = "pqmark-source-v11"
    if subprocess.run(["git", "-C", str(bundle.ROOT), "rev-parse", "-q", "--verify", f"{tag}^{{commit}}"],
                      capture_output=True).returncode:
        pytest.skip("allowed-skip: the tag is not in this clone")
    out = tmp_path_factory.mktemp("launch")
    bundle.build(out, tag, vendor_free=True, e2_paired=True, e2_paired_findings=True, release="1.0",
                 public_tag="v1.0", experiments={"E1", "E2", "E3", "E4", "E2-paired"}, write_source=out / "source.json")
    return out


def test_the_source_carries_the_public_tag_beside_the_development_commit(launch):
    """The decision of 2026-12-12 12:40 ET, ruling 5: source.public_tag names the public tree; testbed_commit stays the
    development commit, and the source record ties the two (its commit and its options' public_tag)."""
    src = json.loads((launch / "bundle.json").read_text())["source"]
    rec = json.loads((launch / "source.json").read_text())
    assert src["public_tag"] == "v1.0" and src["release"] == "1.0"
    assert src["testbed_commit"] == rec["commit"] and rec["options"]["public_tag"] == "v1.0"


def test_the_source_record_pins_the_build_submodules(launch):
    """N4 (the decision of 2026-12-13): the record pins every submodule the public commands build with, the
    libraries' and the build dependencies' (pico-sdk, liboqs), at the tag; the committed record carries the same pins."""
    rec = json.loads((launch / "source.json").read_text())
    committed = json.loads((ROOT / "release/sources/1.0.json").read_text())
    for p in bundle.BUILD_SUBMODULES:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-tree", f"{rec['tag']}^{{tree}}", "--", p],
                             capture_output=True, text=True, check=True).stdout.split()
        assert rec["submodules"][p] == out[2] == committed["submodules"][p], p


def test_every_row_key_in_every_experiment_is_unique(launch):
    """The decision of 2026-12-11 21:45 ET, item 2: the site's loader refuses duplicate keys; a row's key is its run id
    and its dimensions."""
    import json
    for f in sorted((launch / "rows").glob("*.json")):
        rows = json.loads(f.read_text())["rows"]
        keys = [(r["run_id"], tuple(sorted(r["dimensions"].items()))) for r in rows]
        assert len(keys) == len(set(keys)), (f.name, len(keys) - len(set(keys)))



def test_a_held_back_library_leaves_rows_runs_and_registry(tmp_path):
    """Release 1.0 (the decision of 2026-12-10 22:45 ET, item 3): FrodoKEM is held back; its E1 rows, runs and registry
    entry leave the bundle."""
    import json
    import subprocess
    from orchestrator import bundle
    tag = "pqmark-source-v11"
    if subprocess.run(["git", "-C", str(bundle.ROOT), "rev-parse", "-q", "--verify", f"{tag}^{{commit}}"],
                      capture_output=True).returncode:
        pytest.skip("allowed-skip: the tag is not in this clone")
    bundle.build(tmp_path, tag, vendor_free=True, e2_paired=True, experiments={"E1"}, exclude_libraries={"frodokem"})
    b = json.loads((tmp_path / "bundle.json").read_text())
    rows = json.loads((tmp_path / "rows" / "E1.json").read_text())["rows"]
    assert rows and not any(r["dimensions"].get("library") == "frodokem" for r in rows)
    assert not any("/frodokem/" in e["manifest"] for e in b["run_index"].values())
    assert not any(e["id"] == "frodokem" for e in b["registry"]["libraries"])


def test_a_scoped_bundle_lists_only_the_link_profiles_its_rows_use(launch):
    """The clean-room comparison (2026-12-12): the 1.0 registry listed the CCSDS profiles of held-back work with no
    row; a release scope's registry names only the profiles some row uses."""
    out = launch
    b = json.loads((out / "bundle.json").read_text())
    used = {r["dimensions"]["link_profile"] for e in b["experiments"]
            for r in json.loads((out / e["rows_url"]).read_text())["rows"] if r["dimensions"].get("link_profile")}
    listed = {p["id"] for p in b["registry"]["link_profiles"]}
    assert listed == used and not any(p.startswith("ccsds") for p in listed)


def test_a_release_defines_only_the_notes_and_grounds_it_uses(launch):
    """2026-12-14: a release bundle carries no note definition that no row uses and no ground that no released run
    names (1.0: "unqualified" and the laptop ground went); development bundles keep the full registry."""
    b = json.loads((launch / "bundle.json").read_text())
    used = {r.get("note") for e in b["experiments"]
            for r in json.loads((launch / e["rows_url"]).read_text())["rows"]}
    assert {n["id"] for n in b["registry"].get("notes", [])} <= used
    assert all(g["experiments"] for g in b["registry"]["grounds"])
    named = {json.loads((ROOT / v["manifest"]).read_text()).get("ground", {}).get("id")
             for v in b["run_index"].values()} - {None}
    assert {g["id"] for g in b["registry"]["grounds"]} == named
