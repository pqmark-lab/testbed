"""orchestrator.bundle: the PQMark site's bundle from the tagged final campaign (2026-11-11, the decision 16:35Z)."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from orchestrator import bundle
from tests import needs

ROOT = Path(__file__).resolve().parents[2]


def _has_tag(tag: str) -> bool:
    return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "-q", "--verify", f"{tag}^{{commit}}"],
                          capture_output=True).returncode == 0


@pytest.mark.skipif(not _has_tag("final-2026-11-07-complete-2"), reason="allowed-skip: the tag is not in this clone")
def test_bundle_rows_name_indexed_final_runs_and_carry_no_vendor_files(tmp_path: Path) -> None:
    res = bundle.build(tmp_path, "final-2026-11-07-complete-2")
    b = json.loads((tmp_path / "bundle.json").read_text())
    assert b["source"]["synthetic"] is False and b["source"]["data_status"] == "development"
    assert "publications" not in b  # findings and figures: bundle v2, tested below
    # E1-E4: final_* runs, and only the named replacement campaigns' (bundle.REPLACEMENTS: E4's leo_narrow rerun,
    # 2026-11-17); bundle v7's extension experiments add their own runs (tests/orchestrator/test_bundle_ext.py)
    ext = {r["run_id"] for e in b["experiments"] if e["id"] in ("R1-timing", "R1-streams", "V1", "T1")
            for r in json.loads((tmp_path / e["rows_url"]).read_text())["rows"]}
    ids = set(b["run_index"]) - ext
    assert all(i.startswith("final_") or i.rsplit("-", 2)[0] in bundle.REPLACEMENTS for i in ids)
    assert any(i.startswith("e4_g2p240_rerun-") for i in ids)
    for e in b["experiments"]:
        rows = json.loads((tmp_path / e["rows_url"]).read_text())["rows"]
        assert rows and all(r["run_id"] in ids | ext for r in rows)
        assert {d["name"] for d in e["dimensions"]} >= set().union(*(r["dimensions"] for r in rows))
    assert res["rows"]["E2"] == 72 and res["rows"]["E3"] == 16 and res["rows"]["E4"] == 17 and len(ids) == 289  # 284 final_* + the 5 runs of e4_g2p240_rerun
    files = {p.suffix for p in tmp_path.rglob("*") if p.is_file()}
    assert files == {".json"}


def test_rounding_follows_the_reports_precision() -> None:
    assert bundle.rounded("time_ms", 33.51397450388569) == 33.514
    assert bundle.rounded("energy_mj_nominal", 0.24261234) == 0.2426
    assert bundle.rounded("verify_mj", 21.14378) == 21.14
    assert bundle.rounded("delivery_s", 208.6612) == 208.7
    assert bundle.rounded("cycles", 670726.5) == 670726.5 and bundle.rounded("iterations", 400) == 400


@pytest.mark.skipif(not _has_tag("final-2026-11-07-complete-2"), reason="allowed-skip: the tag is not in this clone")
def test_no_two_values_of_a_dimension_share_a_display_name(tmp_path: Path) -> None:
    """the site, 2026-11-12: two implementations named "C" gave two indistinguishable filter controls."""
    from collections import Counter
    bundle.build(tmp_path, "final-2026-11-07-complete-2")
    b = json.loads((tmp_path / "bundle.json").read_text())
    for e in b["experiments"]:
        rows = json.loads((tmp_path / e["rows_url"]).read_text())["rows"]
        for d in e["dimensions"]:
            if not d.get("registry"):
                continue
            names = {x["id"]: x["name"] for x in b["registry"][d["registry"]]}
            used = {r["dimensions"][d["name"]] for r in rows}
            assert used <= set(names), (e["id"], d["name"], used - set(names))
            dup = [n for n, c in Counter(names[u] for u in used).items() if c > 1]
            assert not dup, (e["id"], d["name"], dup)


@pytest.mark.skipif(not _has_tag("final-2026-11-07-complete-2"), reason="allowed-skip: the tag is not in this clone")
def test_findings_and_figures_name_indexed_runs_and_existing_figures(tmp_path: Path) -> None:
    """Bundle v2 (the decision of 2026-11-12): every run a finding or a point names is in the run index."""
    bundle.build(tmp_path, "final-2026-11-07-complete-2")
    b = json.loads((tmp_path / "bundle.json").read_text())
    ids, figs = set(b["run_index"]), {f["id"] for f in b["figures"]}
    assert b["findings"] and b["figures"]
    for f in b["findings"]:
        assert f["evidence"]["run_ids"] and set(f["evidence"]["run_ids"]) <= ids
        assert set(f["evidence"]["figure_ids"]) <= figs
        assert "at most 1 %" not in f["text"]  # the energy claim is stated per idle state (the project, 18:54Z)
    for fig in b["figures"]:
        for ser in fig["series"]:
            for pt in ser["points"]:
                assert pt["run_ids"] and set(pt["run_ids"]) <= ids


@pytest.mark.skipif(not _has_tag("final-2026-11-07-complete-2"), reason="allowed-skip: the tag is not in this clone")
def test_every_e2_row_agrees_with_its_cell(tmp_path: Path) -> None:
    """the site, 2026-11-13: cells carry key_exchange and authentication ids; the rows must agree with them."""
    bundle.build(tmp_path, "final-2026-11-07-complete-2")
    b = json.loads((tmp_path / "bundle.json").read_text())
    cells = {c["id"]: c for c in b["registry"]["cells"]}
    for r in json.loads((tmp_path / "rows" / "E2.json").read_text())["rows"]:
        c = cells[r["dimensions"]["cell"]]
        assert (r["dimensions"]["key_exchange"], r["dimensions"]["authentication"]) == (c["key_exchange"], c["authentication"])


def test_cell_fields_read_key_exchange_before_authentication() -> None:
    """the project's ruling 2 (2026-11-13): key_exchange_class before authentication_class on each cell; every other
    object stays key-sorted."""
    needs.history(bundle.DEFAULT_TAG)
    from orchestrator import bundle as b
    out = b.keys_sorted({"registry": {"cells": [{"id": "a", "key_exchange_class": "h", "authentication_class": "c",
                                                  "z": {"b": 1, "a": 2}}], "zz": 1, "aa": 2}, "b": 1, "a": 2})
    assert list(out) == ["a", "b", "registry"] and list(out["registry"]) == ["aa", "cells", "zz"]
    cell = out["registry"]["cells"][0]
    assert list(cell) == ["id", "key_exchange_class", "authentication_class", "z"]
    assert list(cell["z"]) == ["a", "b"]
    real = b.registry()["cells"][0]
    assert list(real).index("key_exchange_class") < list(real).index("authentication_class")


def test_row_note_follows_the_registry_at_the_runs_commit() -> None:
    """the project's ruling 1 (option b, 2026-11-13): no row carries "unqualified" whose own library,
    implementation, board (and, in E2, server and ground) were qualified in the registry at its run's commit."""
    from orchestrator import bundle as b
    e1, _ = b.e1_rows()
    for r in e1:
        d = r["dimensions"]
        parts = [("libraries", d["library"], "impls", d["implementation"]), ("boards", d["board"])]
        assert (r.get("note") == "unqualified") == bool(b.unqualified_at(b.run_commit(r["run_id"]), parts))
    assert not [r for r in e1 if r.get("note")]  # every component qualified at its run, today
    e2 = b.e2_rows()
    assert all(r["note"].startswith("failures-") or r["note"] in b.PHASE_NOTES.values() for r in e2 if r.get("note"))
    # the failure notes, and (release 1.0.1) the burst note on every leo_broad row 240 s into the pass that has no failure
    burst = [r for r in e2 if r.get("note") == b.BURST_NOTE]
    assert len(burst) == 8 and all((r["dimensions"]["link_profile"], r["dimensions"]["pass_phase"])
                                   == ("leo_broad", "240.0") for r in burst)


def test_a_row_unqualified_at_its_commit_carries_the_note(monkeypatch) -> None:
    """The synthetic case: pqclean_m4keccak at 9f02e938 (2026-11-05, qualified: false; qualified 2026-11-06 at
    266f7409), and at the commit its final runs were built (c6d5627, 2026-11-08)."""
    needs.history("9f02e938")
    from orchestrator import bundle as b
    parts = [("libraries", "pqclean", "impls", "pqclean_m4keccak"), ("boards", "l4r5zi")]
    monkeypatch.setattr(b, "run_commit", lambda run_id: "9f02e938")
    assert b.row_note("any", parts) == "unqualified"
    monkeypatch.setattr(b, "run_commit", lambda run_id: "c6d56271a2a7988bfb8cdf99d74960e42fa8c58f")
    assert b.row_note("any", parts) is None
    assert b.unqualified_at("c6d56271a2a7988bfb8cdf99d74960e42fa8c58f", [("boards", "no_such_board")]) == \
        ["no_such_board"]


def test_e1_summary_and_bundle_agree_on_qualified() -> None:
    """The a review (2026-11-13): one rule for "qualified" (orchestrator/qualification.py). Every E1 bundle row's
    note agrees with its summary group's `qualified`."""
    import json
    from orchestrator import bundle as b
    j = json.loads((b.ROOT / "data" / "processed" / "e1" / "e1_summary.json").read_text())
    q = {(g["board"], g["lib"], g["impl"], g["alg"], g["op"]): g["qualified"] for g in j["groups"]}
    rows, _ = b.e1_rows()
    for r in rows:
        d = r["dimensions"]
        key = (d["board"], d["library"], d["implementation"], d["parameter_set"], d["operation"])
        assert (q[key] == "yes") == (r.get("note") is None), key


def test_the_l4r5_open_groups_are_qualified_whatever_the_campaign_flag_says() -> None:
    """final_e1_l4r5_open's 8 runs carry campaign.qualified false (allow_unqualified), but every component was
    qualified at c6d56271: their 66 groups are qualified in the summary."""
    import json
    from orchestrator import bundle as b
    j = json.loads((b.ROOT / "data" / "processed" / "e1" / "e1_summary.json").read_text())
    groups = [g for g in j["groups"] if g["board"] == "l4r5zi" and (g["lib"], g["impl"]) in
              {("pqclean", "pqclean_c"), ("pqclean", "pqclean_m4keccak"), ("mlkem_native", "c"), ("mldsa_native", "c")}]
    assert len(groups) == 66 and all(g["qualified"] == "yes" for g in groups)


def test_e2_rows_with_failures_carry_a_note_naming_them() -> None:
    """The a review (2026-11-13): `completed` is the trials whose handshake and application exchange both completed;
    a row with fewer than its trials carries a note naming every failed trial and its seed."""
    from orchestrator import bundle as b
    notes = b.e2_failure_notes()
    for r in b.e2_rows():
        failed = b.e2_failures(r["run_id"])
        assert (r["measures"]["completed"] < r["measures"]["trials"]) == bool(failed)
        if failed:
            name, desc = notes[r["note"]]
            assert name.startswith(f"{len(failed)} of ")
            assert all(f"trial {t} (seed {sd})" in desc for t, sd, _ in failed)


def test_withheld_lists_follow_the_release_rule() -> None:
    """Agreed with the site (2026-11-14): a run whose files the public export leaves out names them, with the manifest's
    SHA-256 (64 lowercase hex) and a reason id from registry.withheld_reasons."""
    import re
    from orchestrator import bundle as b
    runs = b.final_runs()
    reasons = set(b.WITHHELD_REASONS)
    seen = set()
    for rid, e in runs.items():
        for w in b.withheld(e["manifest"]):
            assert re.fullmatch(r"[0-9a-f]{64}", w["sha256"]), (rid, w["file"])
            assert w["why_id"] in reasons and w["file"].startswith("data/raw/")
            seen.add(w["why_id"])
    assert "gpl_image" in seen and seen <= set(reasons)
    if needs.development_repo():  # the public tree carries no vendor run
        assert "vendor_licence" in seen  # both kinds are in the final matrix
    e2 = next(e for rid, e in runs.items() if rid.startswith("final_e2_main"))
    assert any(w["file"].endswith(".elf") and w["why_id"] == "gpl_image" for w in b.withheld(e2["manifest"]))


def test_the_manifests_point_at_the_public_repository_by_default() -> None:
    """Ruling 7 of 2026-12-12: BASE_URL is the public repository's; the refusal of a public bundle that points at the
    private one is test_the_manifest_base_url_is_a_parameter's."""
    from orchestrator import bundle as b
    assert b.BASE_URL == "https://github.com/pqmark-lab/testbed/blob/{tag}/"


def test_e1_stack_is_the_mode_as_labelled() -> None:
    """C-4 (a review, the ruling 2026-11-15): stack_bytes is e1_summary's stack_mode in every row."""
    import json
    from orchestrator import bundle as b
    j = json.loads((b.ROOT / "data" / "processed" / "e1" / "e1_summary.json").read_text())
    G = {(g["board"], g["lib"], g["impl"], g["alg"], g["op"]): g for g in j["groups"]}
    rows, _ = b.e1_rows()
    for r in rows:
        d = r["dimensions"]
        assert r["measures"]["stack_bytes"] == G[(d["board"], d["library"], d["implementation"], d["parameter_set"],
                                                  d["operation"])]["stack_mode"]


def test_grounds_publish_a_role_name_only() -> None:
    """B4 (a review, 2026-11-15): the bundle names a ground by its public role name, never the registry's name."""
    needs.history(bundle.DEFAULT_TAG)
    from orchestrator import bundle as b
    from orchestrator.registry import load
    r = load()
    for g in b.registry()["grounds"]:
        assert g["name"] == r.grounds[g["id"]]["public_name"] != r.grounds[g["id"]]["name"]


def test_e1_ram_is_one_measure_in_summary_and_bundle() -> None:
    """the project, 2026-11-15: RAM is the stack's mode plus the buffer in the report, the summary and the
    bundle alike; the bundle's ram_bytes equals the summary's RAM wherever the summary has one."""
    import json
    from orchestrator import bundle as b
    j = json.loads((b.ROOT / "data" / "processed" / "e1" / "e1_summary.json").read_text())
    ram = {(r["board"], r["lib"], r["impl"], r["alg"]): r["ram"] for r in j["ram_stack_plus_buffer"]}
    rows, _ = b.e1_rows()
    checked = 0
    for r in rows:
        d = r["dimensions"]
        v = (ram.get((d["board"], d["library"], d["implementation"], d["parameter_set"])) or {}).get(d["operation"])
        if v is not None:
            assert r["measures"]["ram_bytes"] == v, (r["run_id"], d["operation"])
            checked += 1
    assert checked >= 96  # the 1.0 rows check 96; here, with every final row, more



def test_library_versions_are_the_tags_gitlinks_and_never_a_fallback() -> None:
    """A review's note: without checked-out submodules, `git -C <path> rev-parse HEAD` answered with the
    superproject's commit. The version is the gitlink in the tag's tree, and a non-submodule path is refused."""
    needs.history(bundle.DEFAULT_TAG)
    import pytest
    from orchestrator import bundle as b
    tag_commit = b.git("rev-parse", f"{b.DEFAULT_TAG}^{{commit}}")
    for lib in b.registry()["libraries"]:
        if lib["kind"] == "open":
            assert lib["hash"] != tag_commit and len(lib["hash"]) == 40
    with pytest.raises(SystemExit):
        b.submodule_commit("orchestrator", b.DEFAULT_TAG)


def test_tags_outside_the_neutral_patterns_are_refused() -> None:
    """The maintainer's rule of 2026-12-02: a bundle's public tag is pqmark-data-v<N>; its source tag, shown in
    manifest_base_url, is pqmark-source-v<N>."""
    bundle.check_tags("pqmark-source-v11", "pqmark-data-v11")
    for src, pub in (("pqmark-source-v11", "final-2026-12-01-v10"), ("pqmark-source-v11", "pqmark-data-v11-x"),
                     ("final-2026-12-01-v10", "pqmark-data-v11"), ("pqmark-source-v11", "pqmark-data-")):
        with pytest.raises(SystemExit):
            bundle.check_tags(src, pub)


def test_a_release_links_to_its_public_tag_and_any_other_build_to_its_source_tag() -> None:
    """2026-12-13: a release's manifest_base_url is at source.public_tag (one public tag, the one the archive and the
    papers cite); without a release, at the source tag. A release without a v<N> public tag is refused."""
    assert bundle.link_tag("pqmark-source-v11", "1.0", "v1.0") == "v1.0"
    assert bundle.link_tag("pqmark-source-v11", None, None) == "pqmark-source-v11"
    assert bundle.link_tag("pqmark-source-v11", None, "v1.0") == "pqmark-source-v11"
    for bad in (None, "pqmark-source-v11", "1.0", "v1.0-rc1"):
        with pytest.raises(SystemExit):
            bundle.link_tag("pqmark-source-v11", "1.0", bad)


def test_the_released_source_record_links_to_v1_0(tmp_path: Path) -> None:
    """The released bundle, rebuilt from release/sources/1.0.json, links every manifest under the v1.0 tag."""
    bundle.build_from_source(tmp_path, bundle.ROOT / "release" / "sources" / "1.0.json")
    src = json.loads((tmp_path / "bundle.json").read_text())["source"]
    assert src["public_tag"] == "v1.0" and src["manifest_base_url"].endswith("/blob/v1.0/")
    # ruling 2 (the decision of 2026-12-13): a release's bundle is final and its record public; no DOI yet
    rec = json.loads((bundle.ROOT / "release" / "sources" / "1.0.json").read_text())
    assert src["data_status"] == "final" and rec["options"]["public"] is True
    # the reserved DOI of version 1.0 (the decision of 2026-12-13), bare in the record and the bundle
    assert src["dataset_doi"] == rec["options"]["dataset_doi"] == "10.5281/zenodo.25175173"


def test_a_dataset_doi_is_bare(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="bare DOI"):
        bundle.build(tmp_path, "", dataset_doi="https://doi.org/10.5281/zenodo.25175173")


def test_the_manifest_base_url_is_a_parameter(tmp_path) -> None:
    """2026-12-03: manifest_base_url points where the export says (by default the public repository, ruling 7 of
    2026-12-12); a public bundle is refused while it points at the private repository, whose address only the release
    tooling holds, and a base without {tag} is refused."""
    needs.history(bundle.DEFAULT_TAG)
    from orchestrator.optional import optional
    release = optional("release")  # the private address is known only to the release tooling
    if release is not None:
        with pytest.raises(SystemExit):
            bundle.build(tmp_path, "final-2026-11-07-complete-2", public=True,
                         base_url=f"https://{release.PRIVATE_REPO}blob/{{tag}}/")
        assert release.PRIVATE_REPO not in bundle.BASE_URL
    with pytest.raises(SystemExit):
        bundle.build(tmp_path, "final-2026-11-07-complete-2", base_url="https://example.invalid/tree/")
    bundle.build(tmp_path, "final-2026-11-07-complete-2", base_url="https://example.invalid/blob/{tag}/")
    b = json.loads((tmp_path / "bundle.json").read_text())
    assert b["source"]["manifest_base_url"] == "https://example.invalid/blob/final-2026-11-07-complete-2/"


def test_readme_bundle_command_names_this_release() -> None:
    """The README's bundle command rebuilds this release's bundle: the source record it names has options.release equal
    to CITATION.cff's version (release 1.0.1: a command left at 1.0.json built a bundle that was neither release's)."""
    version = re.search(r'^version: "([^"]+)"$', (bundle.ROOT / "CITATION.cff").read_text(), re.M).group(1)
    readmes = [bundle.ROOT / "README.md", bundle.ROOT / "release" / "export" / "release_files" / "README.md"]
    named = [m for f in readmes if f.exists()
             for m in re.findall(r"-m orchestrator\.bundle \S+ --source (release/sources/\S+\.json)", f.read_text())]
    assert named, "no bundle command in the README"
    for src in named:
        assert json.loads((bundle.ROOT / src).read_text())["options"]["release"] == version, src


def test_release_titles_name_this_release() -> None:
    """The README's title carries CITATION.cff's version (release 1.0.1: NOTICE's title was left at 1.0); NOTICE's title
    names no version (release 1.0.2: data/raw/NOTICE is its copy, so a version there would change data/ in every
    patch release). In the development tree they are the release's own files under release_files/."""
    version = re.search(r'^version: "([^"]+)"$', (bundle.ROOT / "CITATION.cff").read_text(), re.M).group(1)
    overlay = bundle.ROOT / "release" / "export" / "release_files"
    base = overlay if overlay.is_dir() else bundle.ROOT
    first = (base / "README.md").read_text().split("\n", 1)[0]
    assert first == "# PQMark Testbed, release " + version, first
    if overlay.is_dir():  # the development tree's own NOTICE is the development title; the release's is version-free
        assert (overlay / "NOTICE").read_text().split("\n", 1)[0] == "PQMark Testbed"
    else:
        assert (base / "NOTICE").read_text().split("\n", 1)[0] == "PQMark Testbed"
