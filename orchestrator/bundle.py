"""The PQMark site's data bundle (the decision of 2026-11-11; schema 0.1.3, release/pqmark_schema.json):
pqmark-data/bundle.json plus one rows file per experiment, from the tagged final campaign.

    python -m orchestrator.release --bundle OUT_DIR [--tag final-2026-11-07-complete]

What goes in (the project, 16:35Z and 17:05Z):
- the registry: boards (with their core), cores, libraries (kind open/vendor, version, hash; a vendor library only what
  the vendor publishes: package, version, the SHA-256 of the archive as downloaded, a licence note), stacks, grounds,
  link profiles, protocols;
- rows for E1-E4 from the final campaigns only (final_*), as the index selects them: superseded and side runs are out;
  every row names the run that produced its headline measure, and the run index lists every run of the final
  campaigns with its manifest's path (relative to source.manifest_base_url, the tag's tree on GitHub);
- findings, figures: empty in this first bundle; no publications;
- source: synthetic false, data_status "development" (schema 0.1.3 has no "candidate"), the tag and its commit; a
  release's bundle (release set) says "final": its data are frozen by the release's scope (the decision of 2026-12-13
  22:15 ET, ruling 2; the DOI is filled separately).
Nothing of a vendor's is written: the bundle holds numbers, names and hashes.

Run ids: a run is its campaign run id (final_e2_main-86b1a06-0054); a run split across segments (-s00, -s01) is one
run, its manifest the first segment's.
"""

from __future__ import annotations

import csv
import functools
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


from orchestrator import campaign as cmp
from orchestrator import qualified_at as qualification  # the rule, or its table where the rule is absent
from orchestrator import e1_summary as es
from orchestrator.optional import optional as _optional

_V = _optional("vendor")  # the vendor names and tables (ruling 2(a), 2026-12-12); absent from a public tree


def _vendor(name: str, default):
    return getattr(_V, name, default) if _V is not None else default

ROOT = Path(__file__).resolve().parents[1]
# The schema's version is the pinned schema file's (the decision of 2026-11-29: the two disagreed, 0.1.3 here
# and 0.1.4 in the file; tests/orchestrator/test_bundle_ext.py keeps them equal)
SCHEMA_VERSION = json.loads((ROOT / "release" / "pqmark_schema.json").read_text())["x-version"]
# the public repository (named 2026-12-11; ruling 7 of 2026-12-12): the manifests' base unless a build sets another
BASE_URL = "https://github.com/pqmark-lab/testbed/blob/{tag}/"
CORES = {"cortex-m4": "Arm Cortex-M4F", "cortex-m33": "Arm Cortex-M33F", "hazard3": "Hazard3 (RISC-V RV32IMAC+)"}
BOARD_CORE = {"l4r5zi": "cortex-m4", "l552zeq": "cortex-m33", "l552zeq_b": "cortex-m33", "pico2": "cortex-m33",
              "pico2_rv": "hazard3"}
SEG = re.compile(r"-s\d\d$")
# Readable names (the site, 2026-11-11: the site shows a registry entry's name); the descriptions are the registry's notes.
PROFILE_NAMES = {"ideal": "Ideal link (no limit, no loss)", "leo_narrow": "LEO pass, narrowband", "leo_broad": "LEO pass, broadband",
                 "nb_iot": "NB-IoT", "ot_serial": "OT serial link"}
# Libraries: display name, publisher (origin) and its page (the vendor's product page; for the open ones the submodule
# URL in .gitmodules); the project, 2026-11-11 and the site: short names, detail in descriptions.
LIB_INFO = {
    "pqclean": ("PQClean", "PQClean project", "https://github.com/PQClean/PQClean"),
    "mlkem_native": ("mlkem-native", "PQ Code Package (Linux Foundation)", "https://github.com/pq-code-package/mlkem-native"),
    "mldsa_native": ("mldsa-native", "PQ Code Package (Linux Foundation)", "https://github.com/pq-code-package/mldsa-native"),
    "pqm4": ("pqm4", "pqm4 project (mupq)", "https://github.com/mupq/pqm4"),
    "wolfssl": ("wolfSSL", "wolfSSL Inc.", "https://github.com/wolfSSL/wolfssl"),
    "wolfcrypt": ("wolfCrypt", "wolfSSL Inc.", "https://github.com/wolfSSL/wolfssl"),
    "wolfcrypt_lms": ("wolfCrypt LMS", "wolfSSL Inc.", "https://github.com/wolfSSL/wolfssl"),
    "libcrux": ("libcrux", "Cryspen", "https://github.com/cryspen/libcrux"),
    "frodokem": ("FrodoKEM reference", "Microsoft Research (PQCrypto-LWEKE)", "https://github.com/microsoft/PQCrypto-LWEKE"),
    "slhdsa_c": ("slhdsa-c", "PQ Code Package (Linux Foundation)", "https://github.com/pq-code-package/slhdsa-c"),
}
LIB_INFO.update(_vendor("BUNDLE_LIB_INFO", {}))
# Implementations as the E1 rows name them (registry impls): short name, one line
IMPLS = {
    "c": ("C", "the library's portable C"),
    "pqclean_c": ("clean C", "PQClean's clean C with its own FIPS 202"),
    "pqclean_m4keccak": ("clean C, pqm4 Keccak", "PQClean's clean C with pqm4's Arm Keccak (Arm boards only)"),
    "fast_generic": ("fast generic C", "the reference's optimised portable C (_FAST_GENERIC_)"),
    "libcrux": ("-O3", "libcrux's C build at -O3"),
    "libcrux_os": ("-Os", "libcrux's C build at -Os"),
    "wolfcrypt_asm": ("Thumb-2 asm", "wolfCrypt with its Arm assembly"),
    "wolfcrypt_generic": ("generic C", "wolfCrypt's portable C (sha3.c)"),
}
if _vendor("BUNDLE_IMPLS", None):  # in the registry's order: after BUNDLE_IMPLS_AFTER
    _k = list(IMPLS).index(_vendor("BUNDLE_IMPLS_AFTER", None)) + 1
    IMPLS = dict([*list(IMPLS.items())[:_k], *_vendor("BUNDLE_IMPLS", {}).items(), *list(IMPLS.items())[_k:]])
OPERATIONS = {
    "keypair": ("key generation", "KEM or signature key pair"),
    "encaps": ("encapsulation", "KEM encapsulation"),
    "decaps": ("decapsulation", "KEM decapsulation of a valid ciphertext"),
    "decaps_invalid": ("decapsulation (invalid)", "KEM decapsulation of a tampered ciphertext (implicit rejection)"),
    "sign": ("signing", "signature over the message"),
    "sign_mu": ("signing (external μ)", "signature from a precomputed message representative μ"),
    "verify": ("verification", "signature verification"),
}
# E3's idle states (registry boards' idle_ma_*; docs/e3_report.md): how the client waits between events
IDLE_STATES = {
    "busy": ("busy wait", "the core spins between events (no sleep)"),
    "wfi": ("Light sleep (WFI)", "Sleep mode: the core halts on WFI, clocks running"),
    "stop1": ("Stop 1", "STM32L5 Stop 1 between events; the USART's HSI16 kept running (HSIKERON) to wake on a frame"),
    "stop1lp": ("Stop 1, UART clock on demand (HSI16)", "Stop 1 with the USART's HSI16 started on demand; the ground sends a 20 ms wake preamble"),
}
# the project, 2026-11-12 (from the site's UX review): names for the last raw values, a classification per cell
# (a category, nothing that ranks), and the "unqualified" note explained.
KEX = {"X25519MLKEM768": ("X25519 + ML-KEM-768", "hybrid", "hybrid key exchange: X25519 and ML-KEM-768 together"),
       "ML-KEM-768": ("ML-KEM-768", "post-quantum", "post-quantum key exchange (FIPS 203)"),
       "X25519": ("X25519", "classical", "classical elliptic-curve key exchange")}
AUTH = {"p256": ("ECDSA P-256", "classical", "a certificate chain signed with ECDSA P-256"),
        "mldsa44": ("ML-DSA-44", "post-quantum", "a certificate chain signed with ML-DSA-44 (FIPS 204)"),
        "mldsa65": ("ML-DSA-65", "post-quantum", "a certificate chain signed with ML-DSA-65 (FIPS 204)"),
        "psk": ("pre-shared key", "pre-shared key", "no certificate: a key both ends already hold")}
CELL_CLASS = {"a": ("X25519MLKEM768", "p256"), "b": ("X25519MLKEM768", "mldsa44"), "c": ("X25519MLKEM768", "mldsa65"),
              "d": ("ML-KEM-768", "p256"), "e": ("X25519MLKEM768", "psk"), "f": ("X25519", "p256"),
              "g": ("ML-KEM-768", "psk"), "h": ("ML-KEM-768", "mldsa44")}
CRYPTO_BUILDS = {"asm": ("wolfCrypt, Arm assembly", "the client's own crypto: wolfCrypt with its Thumb-2 assembly"),
                 **_vendor("BUNDLE_CRYPTO_BUILDS", {})}
CRYPTO_LIBRARY = {"asm": "wolfcrypt", **_vendor("BUNDLE_CRYPTO_LIBRARY", {})}
VERIFIER_INFO = {"ecdsa": ("ECDSA P-256", "classical signature, 64-byte signature"),
                 "lms": ("LMS", "stateful hash-based signature (LMS L1 H10 W8)"),
                 "mldsa44": ("ML-DSA-44", "lattice signature (FIPS 204)"),
                 "mldsa44_extmu": ("ML-DSA-44, external μ", "ML-DSA-44 hashing the image while it arrives"),
                 "slhdsa128s": ("SLH-DSA-SHAKE-128s", "stateless hash-based signature (SLH-DSA-SHAKE-128s, FIPS 205)")}
PHASES = {"restart": ("start of the profile", "each trial starts the link profile over (phase 0); the profiles without "
                                             "a pass do not change over time"),
          "0.0": ("0 s into the pass", "every trial starts at the beginning of the satellite pass"),
          "120.0": ("120 s into the pass", "every trial starts 120 s into the satellite pass"),
          "240.0": ("240 s into the pass", "every trial starts 240 s into the satellite pass")}
CONDITIONS = {"single pass": ("one pass", "the whole delivery within one link condition"),
              "phase 240": ("240 s into the pass", "delivery starting 240 s into the satellite pass"),
              "phase 240 + 2nd pass after 40 s (new session after loss of signal)":
                  ("two passes, 40 s apart", "from 240 s into one pass, then a second pass 40 s after loss of signal; "
                                             "a new session resumes the delivery")}
# The E2 rows a note explains by their link profile and pass phase (release 1.0.1; the note rests on the released
# link.csv and e2.csv of the eight leo_broad runs 240 s into the pass)
BURST_NOTE = "burst-leo_broad-240"
PHASE_NOTES = {("leo_broad", "240.0"): BURST_NOTE}
NOTES = {"unqualified": ("unqualified at measurement",
                         "the row's own library and implementation, board, server or ground was not yet qualified "
                         "(docs/ONBOARDING.md) in the testbed's registry at the commit its run was built from. "
                         "Measured the same way as every other row."),
         # release 1.0.1: the leo_broad rows 240 s into the pass
         BURST_NOTE: ("Trials start inside the pass's loss burst",
                      "At this point of the pass every trial starts inside the profile's short loss burst, and each "
                      "trial's losses are seeded. Every configuration therefore loses its first ClientHello in the same "
                      "trials and waits for the retransmission timer. Whether the server's first reply also meets the "
                      "burst decides the median: for the hybrid key exchange with a certificate it leaves just after "
                      "the burst ends; for the other configurations it leaves while the burst is still on, so more of "
                      "their trials wait for the timer. The difference is timing against the burst, not the cost of the "
                      "key exchange (see the finding \"A seeded link fixes the loss draws, not which packet is lost\").")}
# The handshake cells, as firmware/e2_client/e2_cells.c defines them: (key exchange, authentication)
CELLS = {"a": ("X25519MLKEM768", "ECDSA P-256 certificate"), "b": ("X25519MLKEM768", "ML-DSA-44 certificate"),
         "c": ("X25519MLKEM768", "ML-DSA-65 certificate"), "d": ("ML-KEM-768", "ECDSA P-256 certificate"),
         "e": ("X25519MLKEM768", "PSK (psk_dhe_ke), no certificate"),
         "f": ("X25519", "ECDSA P-256 certificate (classical reference)"),
         "g": ("ML-KEM-768", "PSK (psk_dhe_ke), no certificate"), "h": ("ML-KEM-768", "ML-DSA-44 certificate")}


# Private rows per experiment and a vendor-free cut's registry entries: orchestrator/vendor.py's (empty without it).
VENDOR_FREE: dict[str, frozenset[str]] = _vendor("BUNDLE_VENDOR_FREE", {})


def vendor_run(manifest: str) -> bool:
    """A run of a vendor library (orchestrator/vendor.py decides; a tree without it has none)."""
    return _V is not None and _V.bundle_vendor_run((ROOT / manifest).read_text())


PRIVATE_LIBS: dict[str, frozenset[str]] = _vendor("BUNDLE_PRIVATE_LIBS", {})
PRIVATE_OPEN, PRIVATE_CLOSE = _vendor("BUNDLE_PRIVATE_MARKERS", (None, None))


def strip_private(text: str) -> str:
    """The text without its private blocks (PRIVATE_OPEN ... PRIVATE_CLOSE); an unclosed block is an error. A tree
    without orchestrator/vendor.py has no markers and no private blocks: the text is returned as it is."""
    if PRIVATE_OPEN is None:
        return text
    out, i = [], 0
    while True:
        a = text.find(PRIVATE_OPEN, i)
        if a < 0:
            out.append(text[i:])
            return "".join(out)
        b = text.find(PRIVATE_CLOSE, a)
        if b < 0:
            raise ValueError("an unclosed private block")
        out.append(text[i:a])
        i = b + len(PRIVATE_CLOSE)


def public_rows(experiment: str, rows: list[dict]) -> list[dict]:
    """An experiment's rows without its private libraries' (by the row's `lib` / `library`, or an `impl` /
    `implementation` that starts with the library's id)."""
    priv = PRIVATE_LIBS.get(experiment.lower(), frozenset())
    def private(r: dict) -> bool:
        d = r.get("dimensions", r)
        lib = d.get("lib", d.get("library"))
        impl = str(d.get("impl", d.get("implementation", "")))
        return lib in priv or any(impl.startswith(l) for l in priv)
    return [r for r in rows if not private(r)]


def t1_public_rows(rows: list[dict]) -> list[dict]:
    """T1's public rows (public_rows("t1", ...))."""
    return public_rows("t1", rows)


def git(*a: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=True).stdout.strip()


def run_id_of(seg: Path) -> str:
    """The campaign run id from a segment directory's manifest, else the directory name without its segment."""
    man = seg / "manifest.json"
    if man.exists():
        rid = (json.loads(man.read_text()).get("campaign") or {}).get("run_id")
        if rid:
            return rid
    return SEG.sub("", seg.name)


# Campaigns that replace part of the final matrix by a ruling, each with the campaign it replaces and why. Only these
# join the final_* runs; every other extension campaign stays out of the bundle.
REPLACEMENTS = {
    "e4_g2p240_rerun": ("final_e4_main_g2", "the leo_narrow phase-240 arm re-measured after the ground's late-server fix "
                        "(decided 2026-11-17); the original runs are superseded in run_validity.csv"),
}


def final_runs() -> dict[str, dict[str, Any]]:
    """Every final_* run, and the runs of REPLACEMENTS: run id -> {"manifest": path of the first segment's manifest,
    relative to the repo}."""
    out: dict[str, dict[str, Any]] = {}
    mans = list(ROOT.glob("data/raw/e*/*/*/*/final_*-s[0-9][0-9]/manifest.json"))
    for camp in REPLACEMENTS:
        mans += ROOT.glob(f"data/raw/e*/*/*/*/{camp}-*-s[0-9][0-9]/manifest.json")
    for man in sorted(mans):
        if (man.parent / "INTERRUPTED").exists() and not (man.parent / "e2.csv").exists():
            continue
        rid = run_id_of(man.parent)
        out.setdefault(rid, {"manifest": str(man.relative_to(ROOT)), "raw_data_url": None})
    return out


WITHHELD_REASONS = {
    **_vendor("BUNDLE_WITHHELD_REASONS", {}),
    "gpl_image": ("GPL-linked image: not redistributed",
                  "The firmware image links wolfSSL, under the GNU GPL version 3. It is not in the public export; its "
                  "SHA-256 and the build commands are, and it can be rebuilt from the testbed at the run's commit."),
    "build_path": ("Build path in the image: not redistributed",
                   "The firmware image carries the path of the directory it was built in, inside the bytes that were "
                   "flashed (libcrux's assertion strings). Changing them would change what was measured, so the image "
                   "is kept privately and its SHA-256 is published. A rebuild elsewhere gives a different hash for "
                   "that reason; the measurements are unaffected."),
}
WHY_ID = {"vendor": "vendor_licence", "gpl": "gpl_image", "build_path": "build_path"}


def withheld(manifest: str) -> list[dict[str, str]]:
    """The files of a run (all its segments) that the public export leaves out, by orchestrator/release.py's own rule:
    [{file (repo-relative, as under manifest_base_url), sha256 (from the segment's manifest), why_id}] (the site,
    2026-11-14: a reader following run id -> manifest -> evidence is not left at a dead path).

    Where release.py (export tooling, private) is absent, the public copy's own record answers: each segment's
    RELEASE_STRIPPED.json, written by that rule, its directory-rule lines (the decision of 2026-12-12 09:45 ET, 1(a))."""
    from orchestrator.optional import optional
    release = optional("release")
    seg0 = ROOT / manifest
    segs = sorted(seg0.parent.parent.glob(seg0.parent.name.rsplit("-s", 1)[0] + "-s[0-9][0-9]"))
    if release is None:
        return withheld_from_records(segs)
    strip, crypto = release.stripped_libs(), release.crypto_vendors()
    out = []
    for seg in segs:
        name = release.vendor_of(seg, seg.relative_to(ROOT / "data" / "raw"), strip, crypto)
        files = json.loads((seg / "manifest.json").read_text()).get("files", {}) if (seg / "manifest.json").is_file() else {}
        # names from the manifest, which records every file with its hash, never from
        # the builder's disk: a fresh clone builds the same list (a review's note 1, 2026-11-15)
        if name is None:
            from orchestrator import scrub
            names, kind = sorted(n for n in files if n.endswith(".elf") and (seg / n).is_file()
                                 and scrub.build_path_in_image(seg / n)), "build_path"
        else:
            names, kind = sorted(n for n in files if Path(n).suffix in strip[name]["suffixes"]
                                 and n not in release.CAPTURES), strip[name]["kind"]
        for f in names:
            out.append({"file": str((seg / f).relative_to(ROOT)), "sha256": str(files.get(f, "")).lower(),
                        "why_id": WHY_ID[kind]})
    return out


def withheld_from_records(segs: list[Path]) -> list[dict[str, str]]:
    """withheld() from the public copy's RELEASE_STRIPPED.json files: the lines of the directory's rule (vendor, gpl,
    build_path), sorted per segment as withheld() sorts them; the per-file private-value lines (their own "why") are
    not image withholdings and are left out, as withheld() leaves them out."""
    out = []
    for seg in segs:
        rec_p = seg / "RELEASE_STRIPPED.json"
        if not rec_p.is_file():
            continue
        rec = json.loads(rec_p.read_text())
        m = re.match(r"strip \((\w+)[;)]", rec.get("rule", ""))  # "strip (gpl)", or earlier "strip (gpl; <file>)"
        kind = m.group(1) if m else None
        if kind not in WHY_ID:
            continue
        for f in sorted(r["file"] for r in rec["removed"] if "why" not in r):
            sha = next(r["sha256"] for r in rec["removed"] if r["file"] == f and "why" not in r)
            out.append({"file": str((seg / f).relative_to(ROOT)), "sha256": str(sha).lower(), "why_id": WHY_ID[kind]})
    return out


DEFAULT_TAG = "final-2026-11-07-complete-2"

# The source record (the decision of 2026-12-12 09:45 ET, 1(a): what the public tree regenerates must be the released
# bundle): the four fields the git environment gives a build (the tag's commit, the submodules' pins at the tag, the
# bundle date) as data, {"testbed_tag", "testbed_commit", "bundle_date", "submodules": {path: commit}}. Written by a
# build here (build(write_source=...)), read by a build in the public tree (build(source=...)); None: from git.
_SOURCE: dict[str, Any] | None = None
UNPINNED = "unpinned-in-source-record"
# Submodules the public commands build with that are not a library row (the decision of 2026-12-13, N4): the
# Pico 2's register and boot headers (firmware/harness/Makefile) and the host KATs (scripts/build_host.sh). The source
# record pins them beside the libraries, so the public tree names every submodule commit it builds with.
BUILD_SUBMODULES = ("libs/liboqs", "libs/pico-sdk")


def submodule_commit(path: str, tag: str) -> str:
    """The commit a submodule is pinned at in the tag's tree (its gitlink), so a fresh clone without submodules builds
    the same bundle. Fails, never falls back: `git -C <path> rev-parse HEAD` in a directory that is not a checked-out
    submodule silently answers with the superproject's commit (a review's note 1, 2026-11-15). With a source
    record (build(source=...)), the record's pin: the public tree has the record, not the tag."""
    if _SOURCE is not None:
        # the record carries the released libraries' pins only; a held-back library's entry is marked, and the build
        # refuses if a marked entry survives the scope (build())
        return _SOURCE["submodules"].get(path, UNPINNED)
    out = git("ls-tree", f"{tag}^{{tree}}", "--", path).split()
    if len(out) < 3 or out[1] != "commit":
        raise SystemExit(f"bundle: {path} is not a submodule (gitlink) in {tag}'s tree")
    return out[2]


def registry(tag: str = DEFAULT_TAG, vendor_free: bool = False) -> dict[str, list[dict[str, Any]]]:
    reg = _registry(tag)
    if vendor_free:
        reg = {k: [e for e in v if e.get("id") not in VENDOR_FREE.get(k, frozenset())] for k, v in reg.items()}
    return reg


def _registry(tag: str) -> dict[str, list[dict[str, Any]]]:
    from orchestrator.registry import load
    r = load()
    boards = [{"id": b, "name": r.boards[b]["name"],
               "core": BOARD_CORE[b], "mcu": r.boards[b].get("mcu", ""),
               **({"unit_of": r.boards[b]["unit_of"]} if r.boards[b].get("unit_of") else {})} for b in BOARD_CORE]
    libs = []
    for lid, lib in r.libraries.items():
        if "vendor_bin" in lib:
            v = lib["vendor_bin"]
            # a vendor library enters only with the SHA-256 of its archive as downloaded (the bundle's rule, 2026-11-11);
            # one pinned otherwise waits for a ruling on how it is named
            if not re.fullmatch(r"[0-9a-f]{64}", str(v.get("zip_sha256", "")).lower()):
                continue
            name, origin, url = LIB_INFO.get(lid, (v["package"], None, None))
            libs.append({"id": lid, "name": name, "kind": "vendor", "package": v["package"],
                         **({"origin": origin, "origin_url": url} if origin else {}),
                         "version": str(v["version"]), "hash": v["zip_sha256"],
                         "licence_note": "Closed object code under the vendor's licence (" +
                                         lib.get("note", v["package"]) + "); figures are our own measurements; "
                                         "no vendor file is distributed"})
        elif lib.get("submodule"):
            commit = submodule_commit(lib["submodule"], tag)
            name, origin, url = LIB_INFO.get(lid, (lid, None, None))
            libs.append({"id": lid, "name": name, "kind": "open", "version": commit[:12], "hash": commit,
                         "source": lib["submodule"], **({"origin": origin, "origin_url": url} if origin else {})})
    return {"boards": boards,
            "cores": [{"id": k, "name": v} for k, v in CORES.items()],
            "libraries": libs,
            "stacks": [{"id": "wolfssl_dtls13", "name": "wolfSSL DTLS 1.3 client"}],
            # B4 (a review, 2026-11-15): only the public role name, never the registry's machine-facing name
            "grounds": [{"id": g, "name": r.grounds[g]["public_name"]} for g in r.grounds],
            "link_profiles": [{"id": p, "name": PROFILE_NAMES.get(p, p), "description": r.profiles[p].get("note", p)}
                              for p in r.profiles],
            "implementations": [{"id": k, "name": n, "description": d} for k, (n, d) in IMPLS.items()],
            "idle_states": [{"id": k, "name": n, "description": d} for k, (n, d) in IDLE_STATES.items()],
            "operations": [{"id": k, "name": n, "description": d} for k, (n, d) in OPERATIONS.items()],
            "cells": [{"id": c, "name": f"{k} + {a.split(' (')[0].replace(' certificate', '')}",
                       "description": f"Key exchange {k}; authentication {a}",
                       "key_exchange": CELL_CLASS[c][0], "authentication": CELL_CLASS[c][1],
                       "key_exchange_class": KEX[CELL_CLASS[c][0]][1],
                       "authentication_class": AUTH[CELL_CLASS[c][1]][1]} for c, (k, a) in CELLS.items()],
            "key_exchanges": [{"id": k, "name": n, "class": c, "description": d} for k, (n, c, d) in KEX.items()],
            "authentications": [{"id": k, "name": n, "class": c, "description": d} for k, (n, c, d) in AUTH.items()],
            "crypto_builds": [{"id": k, "name": n, "description": d} for k, (n, d) in CRYPTO_BUILDS.items()],
            "verifiers": [{"id": k, "name": n, "description": d} for k, (n, d) in VERIFIER_INFO.items()],
            "conditions": [{"id": k, "name": n, "description": d} for k, (n, d) in CONDITIONS.items()],
            "pass_phases": [{"id": k, "name": n, "description": d} for k, (n, d) in PHASES.items()],
            "notes": [{"id": k, "name": n, "description": d} for k, (n, d) in {**NOTES, **e2_failure_notes()}.items()],
            "withheld_reasons": [{"id": k, "name": n, "description": d} for k, (n, d) in WITHHELD_REASONS.items()],
            "protocols": [{"id": p, "name": (r.protocols[p].get("name") or p)} for p in r.protocols]}


def rounded(name: str, v: float | int | None) -> float | int | None:
    """The precision the reports use (the site, 2026-11-11: the site prints every digit it is given): ms to 3 decimals,
    mJ and mW to 4 significant figures, s to 0.1 s; counts and cycles as they are (a median of an even count may end
    in .5)."""
    if not isinstance(v, float):
        return v
    if name.endswith("_ms"):
        v = round(v, 3)
    elif name.endswith(("_mj", "_mw", "_mj_20mhz", "_mj_nominal")):
        v = float(f"{v:.4g}")
    elif name.endswith("_s"):
        v = round(v, 1)
    return int(v) if v.is_integer() else v


def num(x: Any) -> float | int | None:
    if x in (None, "", "None"):
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return int(f) if f.is_integer() else f


def _sort(o: Any) -> Any:
    if isinstance(o, dict):
        return {k: _sort(o[k]) for k in sorted(o)}
    if isinstance(o, list):
        return [_sort(x) for x in o]
    return o


def keys_sorted(bundle: dict) -> dict:
    """bundle.json's key order: sorted everywhere (as json.dumps(sort_keys=True) wrote it), except each registry cell,
    whose fields keep the order they are built in, so the site's columns read as the cell's name does (key exchange
    before authentication; the decision of 2026-11-13, ruling 2)."""
    out = _sort(bundle)
    out["registry"]["cells"] = [{k: _sort(v) for k, v in c.items()} for c in bundle["registry"]["cells"]]
    return out


@functools.cache
def run_commit(run_id: str) -> str:
    """The firmware commit a run was built at (its manifest's campaign.commit)."""
    m = json.loads((ROOT / final_runs()[run_id]["manifest"]).read_text())
    return m["campaign"]["commit"]


unqualified_at = qualification.unqualified_at  # one rule with e1_summary (a review)


def row_note(run_id: str, parts: list[tuple[str, ...]]) -> str | None:
    return "unqualified" if unqualified_at(run_commit(run_id), parts) else None


def ram_mode(g: dict, extra: dict | None) -> float | None:
    """E1 RAM in the bundle: the stack's mode plus the buffer the summary adds to the peak stack (C-4)."""
    if g.get("stack_mode") is None:
        return None
    return g["stack_mode"] + ((extra or {}).get(g["op"]) or 0)


def e1_rows() -> tuple[list[dict], list[str]]:
    """E1 from data/processed/e1/e1_summary.json; a group's run is the 20 MHz harness run of a final_* campaign that
    supplied its cycles (the summary's harness inputs); groups without one stay out."""
    j = json.loads((ROOT / "data" / "processed" / "e1" / "e1_summary.json").read_text())
    src: dict[tuple, str] = {}
    for p in j["inputs"].get("harness", []):
        seg = (ROOT / p).parent
        if not seg.name.startswith("final_"):
            continue
        for r in es.read_rows(ROOT / p):
            src.setdefault((r["board"], r["lib"], r["impl"], r["alg"], r["op"]), run_id_of(seg))
    extra = {(r["board"], r["lib"], r["impl"], r["alg"]): r["extra"] for r in j.get("ram_stack_plus_buffer", [])}
    rows, skipped = [], []
    for g in j["groups"]:
        key = (g["board"], g["lib"], g["impl"], g["alg"], g["op"])
        rid = src.get(key)
        if rid is None:
            skipped.append("/".join(key))
            continue
        flash = None if g.get("flash_scheme") is None else (g["flash_scheme"] or 0) + (g.get("flash_fips202") or 0)
        rows.append({"run_id": rid,
                     "dimensions": {"board": g["board"], "library": g["lib"], "core": BOARD_CORE[g["board"]],
                                    "implementation": g["impl"], "parameter_set": g["alg"], "operation": g["op"]},
                     "measures": {"cycles": num(g["median"]), "time_ms": num(g.get("median_ms")),
                                  # C-4 (a review, the ruling 2026-11-15): the mode, as labelled; the
                                  # maximum's +104 B is the harness's own interrupt frame
                                  "stack_bytes": num(g.get("stack_mode")),
                                  # RAM: the stack's mode plus wolfCrypt's heap peak / ST's work buffer (the extra
                                  # the summary adds to the peak stack), else the stack's mode
                                  "ram_bytes": num(ram_mode(g, extra.get(key[:4]))),
                                  "flash_bytes": num(flash),
                                  "energy_mj_20mhz": num(g.get("energy_mj_ref")),
                                  "energy_mj_nominal": num(g.get("energy_mj_nominal")), "iterations": num(g["n"])},
                     "note": row_note(rid, [("libraries", g["lib"], "impls", g["impl"]), ("boards", g["board"])])})
    return rows, skipped


E2_SERVER_ENTRY = {"e2_server": "own", "example": "example"}  # as orchestrator/e2_summary.py
GROUND = "pi4b"  # the final campaigns' ground (campaigns/final/README.md)


E2_RESULT = {"hs_fail": "the handshake failed", "app_timeout": "the handshake completed and the application "
              "exchange timed out"}


E2_WHY = {"hs_fail": "The same trials fail identically in the earlier handshake campaign: deterministic in their seeds "
                     "(the handshake report, `docs/e2_report.md`).",
          "app_timeout": "The same seed succeeded in the earlier handshake campaign; the faster ground moved the seeded losses "
                         "onto the echo (the handshake report, `docs/e2_report.md`)."}


def e2_failures(run_id: str) -> list[tuple[int, int, str]]:
    """(trial, seed, result) of every trial of the run that did not end ok, from its segments' e2.csv."""
    out = []
    for f in sorted((ROOT / "data" / "raw" / "e2").glob(f"**/{run_id}-s*/e2.csv")):
        with f.open(newline="") as fh:
            out += [(int(r["trial"]), int(r["seed"]), r["result"]) for r in csv.DictReader(fh) if r["result"] != "ok"]
    return sorted(out)


def e2_failure_notes() -> dict[str, tuple[str, str]]:
    """A registry note per final E2 run with failures (a review): which trials, which seeds, what happened."""
    j = json.loads((ROOT / "data" / "processed" / "e2" / "e2_summary.json").read_text())
    notes = {}
    for g in j["groups"]:
        if g["campaign"] != "final_e2_main" or g["ok"] == g["trials"]:
            continue
        f = e2_failures(g["run_id"])
        parts = [f"trial {t} (seed {sd}): {E2_RESULT.get(res, res)}" for t, sd, res in f]
        notes[f"failures-{g['run_id']}"] = (
            f"{len(f)} of {g['trials']} trials did not complete",
            "; ".join(parts) + ". \"Completed\" does not count these trials; \"Handshake time\" includes those whose "
            "handshake completed. " + " ".join(E2_WHY[k] for k in dict.fromkeys(res for _, _, res in f) if k in E2_WHY))
    return notes


def e2_rows() -> list[dict]:
    j = json.loads((ROOT / "data" / "processed" / "e2" / "e2_summary.json").read_text())
    rows = []
    for g in j["groups"]:
        if g["campaign"] != "final_e2_main":
            continue
        rows.append({"run_id": g["run_id"],
                     "dimensions": {"cell": g["cell"], "link_profile": g["profile"], "pass_phase": g["trial_phase"],
                                    "board": g["board"], "key_exchange": g["kex"], "authentication": g["auth"]},
                     "measures": {"handshake_ms": num(g["handshake_ms_median"]), "round_trips": num(g["round_trips"]),
                                  "flights": num(g["flights"]), "bytes_up": num(g["bytes_up"]),
                                  "bytes_down": num(g["bytes_down"]), "retransmissions": num(g["retransmissions"]),
                                  "trials": num(g["trials"]), "completed": num(g["ok"])},
                     "note": (f"failures-{g['run_id']}" if g["ok"] != g["trials"] else None)
                     or PHASE_NOTES.get((g["profile"], g["trial_phase"])) or row_note(g["run_id"], [("libraries", "wolfssl", "impls", g["crypto"]),
                                                    ("boards", g["board"]),
                                                    ("servers", E2_SERVER_ENTRY.get(g["server_impl"], g["server_impl"])),
                                                    ("grounds", g.get("ground") or GROUND)])})
    return rows


def e3_rows() -> list[dict]:
    """E3 from the final runs tables of final_e3_main, final_e3b_main and final_e3b_lp; each table also lists its
    baselines' runs (e3_report --baseline), so a run is taken once, from its own campaign's table."""
    rows, seen = [], set()
    for camp in ("final_e3_main", "final_e3b_main", "final_e3b_lp"):
        with (ROOT / "data" / "processed" / "e3" / f"{camp}_runs.csv").open() as fh:
            for g in csv.DictReader(fh):
                if not g["run"].startswith(camp + "-") or g["run"] in seen:
                    continue
                seen.add(g["run"])
                rows.append({"run_id": SEG.sub("", g["run"]),
                             "dimensions": {"cell": g["cell"], "idle_state": g["idle"], "link_profile": g["profile"],
                                            "crypto": g["crypto"], "library": CRYPTO_LIBRARY[g["crypto"]]},
                             "measures": {"handshake_ms": num(g["hs_ms"]), "handshake_mj": num(g["hs_mj"]),
                                          "echo_mj": num(g["echo_mj"]), "key_update_mj": num(g["key_update_mj"]),
                                          "idle_mw": num(g["idle_mw"]), "trials": num(g["trials"]),
                                          "used": num(g["used"])}})
    return rows

def e4_rows() -> list[dict]:
    rows = []
    with (ROOT / "data" / "processed" / "e4" / "final_e4_arms.csv").open() as fh:
        for g in csv.DictReader(fh):
            rows.append({"run_id": SEG.sub("", g["run"]),
                         "dimensions": {"verifier": g["scheme"], "link_profile": g["arm"].split(",")[0].strip(),
                                        "condition": g["arm"].split(",", 1)[1].strip() if "," in g["arm"] else "single pass"},
                         "measures": {"delivery_s": num(g["delivery_s_median"]),
                                      "delivery_mj": num(g["delivery_mj_median"]),
                                      "verify_mj": num(g["verify_mj_median"]), "delivered": num(g["delivered"]),
                                      "trials": num(g["trials"])}})
    return rows


def D(name: str, label: str, reg: str | None = None) -> dict:
    return {"name": name, "label": label, **({"registry": reg} if reg else {})}


def M(name: str, label: str, unit: str, kind: str, agg: str) -> dict:
    return {"name": name, "label": label, "unit": unit, "kind": kind, "aggregate": agg}


LIB, NEU, MED = "lower_is_better", "neutral", "median"
# One line per measure, in the reader's words, no numbers (the site for Group B item 5; the definitions,
# 2026-11-12 14:5xZ). Keyed by (experiment, measure); applied in build().
MEASURE_DESC = {
    ("E1", "cycles"): "Processor cycles for one operation, counted by the chip's own cycle counter at the reference "
                      "clock; the median over the iterations.",
    ("E1", "time_ms"): "The same operation's cycles divided by the measured reference clock: time at the reference "
                       "clock, not at the chip's full speed.",
    ("E1", "stack_bytes"): "How deep the operation's stack goes, found by filling the stack with a known pattern "
                           "beforehand (painted stack); the most frequent value over the iterations (the mode).",
    ("E1", "ram_bytes"): "The stack's depth as above (the mode), plus the library's own heap peak or work buffer where "
                         "it has one (wolfCrypt's heap); the stack alone for the other libraries.",
    ("E1", "flash_bytes"): "Program memory the parameter set adds: the scheme's code and constants plus the SHA-3 / "
                           "SHAKE functions it uses, from the linker's map; the harness and C library not counted.",
    ("E1", "energy_mj_20mhz"): "Energy the chip draws for one operation at the reference clock, measured at its supply; "
                               "the median over the iterations.",
    ("E1", "energy_mj_nominal"): "Energy the chip draws for one operation at its nominal clock, measured at its "
                                 "supply; the median over the iterations.",
    ("E1", "iterations"): "How many times the operation ran in the measured run.",
    ("E2", "handshake_ms"): "From just before the client generates its key share until its handshake call returns, on "
                            "the device's clock; waiting and retransmissions included. The median over the trials whose "
                            "handshake completed, including any whose application exchange then failed (see the row's "
                            "note).",
    ("E2", "round_trips"): "Times the ground's flight answers one from the device during the handshake.",
    ("E2", "flights"): "Groups of messages sent in one direction before the other side answers, during one handshake.",
    ("E2", "bytes_up"): "DTLS datagrams the device sends during a handshake, counted whole, retransmissions counted "
                        "again; the serial link's own framing not counted.",
    ("E2", "bytes_down"): "DTLS datagrams the device receives during a handshake, counted whole; datagrams lost before "
                          "reaching the device and the serial link's framing not counted.",
    ("E2", "retransmissions"): "Times the device resent a flight after a timeout, during one handshake.",
    ("E2", "trials"): "Handshakes attempted in the run, each on its own seed.",
    ("E2", "completed"): "Trials in which both the handshake and the application exchange after it completed. A "
                         "trial whose handshake completed but whose application exchange did not is not counted here "
                         "(the row's note names it).",
    ("E3", "handshake_ms"): "The session's handshake, timed as in the handshake experiment.",
    ("E3", "handshake_mj"): "Energy the device draws during the handshake, measured at its supply.",
    ("E3", "echo_mj"): "Energy of one application exchange within the open session.",
    ("E3", "key_update_mj"): "Energy of the session's key update, from its start until the other side acknowledges it.",
    ("E3", "idle_mw"): "Mean power while the device waits between events, in its idle state.",
    ("E3", "trials"): "Sessions measured in the run, each on its own seed.",
    ("E3", "used"): "Sessions whose energy record is complete, the ones the medians use.",
    ("E4", "delivery_s"): "From the first chunk of the image's arrival to the last chunk of image and signature, on "
                          "the device's clock; the median of delivered trials.",
    ("E4", "delivery_mj"): "Energy the device draws over the delivery, measured at its supply.",
    ("E4", "verify_mj"): "Energy of verifying the signature after the last chunk arrives.",
    ("E4", "delivered"): "Trials in which the image and signature arrived and were verified (the deliberately "
                         "corrupted one counts when it is rejected).",
    ("E4", "trials"): "Deliveries attempted in the run.",
}
EXPERIMENTS = [
    ("E1", "Primitive cost", "primitive cost", e1_rows,
     [D("board", "Board", "boards"), D("library", "Library", "libraries"), D("core", "Core", "cores"),
      D("implementation", "Implementation", "implementations"), D("parameter_set", "Parameter set"),
      D("operation", "Operation", "operations")],
     [M("cycles", "Cycles at 20 MHz", "cycles", LIB, MED), M("time_ms", "Time at 20 MHz (reference clock)", "ms", LIB, MED),
      M("stack_bytes", "Stack", "bytes", LIB, "mode"), {**M("ram_bytes", "RAM", "bytes", LIB, "mode"), "description": "painted stack, plus the library's own heap peak or work buffer where it has one"}, M("flash_bytes", "Flash (scheme + FIPS 202)", "bytes", LIB, "mode"),
      M("energy_mj_20mhz", "Energy at 20 MHz", "mJ", LIB, MED),
      M("energy_mj_nominal", "Energy at the nominal clock", "mJ", LIB, MED),
      M("iterations", "Iterations", "runs", NEU, "count")]),
    ("E2", "Handshake over the link", "handshake", e2_rows,
     [D("cell", "Cell", "cells"), D("link_profile", "Link profile", "link_profiles"), D("pass_phase", "Pass phase", "pass_phases"),
      D("board", "Board", "boards"), D("key_exchange", "Key exchange", "key_exchanges"),
      D("authentication", "Authentication", "authentications")],
     [M("handshake_ms", "Handshake time", "ms", LIB, MED), M("round_trips", "Round trips", "round trips", NEU, "mode"),
      M("flights", "Flights", "flights", NEU, "mode"), M("bytes_up", "Bytes up", "bytes", LIB, "mode"),
      M("bytes_down", "Bytes down", "bytes", LIB, "mode"), M("retransmissions", "Retransmissions", "datagrams", LIB, MED),
      M("trials", "Trials", "runs", NEU, "count"), M("completed", "Completed", "runs", NEU, "count")]),
    ("E3", "Energy per session", "energy per session", e3_rows,
     [D("cell", "Cell", "cells"), D("idle_state", "Idle state", "idle_states"), D("link_profile", "Link profile", "link_profiles"),
      D("crypto", "Crypto build", "crypto_builds"), D("library", "Library", "libraries")],
     [M("handshake_ms", "Handshake time", "ms", LIB, MED), M("handshake_mj", "Handshake energy", "mJ", LIB, MED),
      M("echo_mj", "Echo energy", "mJ", LIB, MED), M("key_update_mj", "Key update energy", "mJ", LIB, MED),
      M("idle_mw", "Idle power", "mW", LIB, "mean"), M("trials", "Trials", "runs", NEU, "count"),
      M("used", "Trials used", "runs", NEU, "count")]),
    ("E4", "Firmware-signature delivery", "firmware signature", e4_rows,
     [D("verifier", "Verifier", "verifiers"), D("link_profile", "Link profile", "link_profiles"),
      D("condition", "Pass condition", "conditions")],
     [M("delivery_s", "Delivery time", "s", LIB, MED), M("delivery_mj", "Delivery energy", "mJ", LIB, MED),
      M("verify_mj", "Verify energy", "mJ", LIB, MED), M("delivered", "Delivered", "runs", NEU, "count"),
      M("trials", "Trials", "runs", NEU, "count")]),
]


# Neutral tags (the maintainer's rule of 2026-12-02): a bundle's public tag is pqmark-data-v<N>, and the source tag its
# manifest_base_url shows is pqmark-source-v<N>; nothing in a public field names an occasion, venue, paper or person.
# The scope of each cut is recorded privately (docs/bundle_cuts.md), never in the bundle.
BUNDLE_TAG = re.compile(r"pqmark-data-v\d+")
SOURCE_TAG = re.compile(r"pqmark-source-v\d+")


def check_tags(tag: str, bundle_tag: str) -> None:
    """Refuse a public bundle tag or a source tag outside the neutral patterns."""
    if not BUNDLE_TAG.fullmatch(bundle_tag):
        raise SystemExit(f"bundle: the bundle tag {bundle_tag!r} is not pqmark-data-v<N> (neutral tags, 2026-12-02)")
    if not SOURCE_TAG.fullmatch(tag):
        raise SystemExit(f"bundle: the source tag {tag!r} is not pqmark-source-v<N>: manifest_base_url shows it")


PUBLIC_TAG = re.compile(r"v\d+(\.\d+)*")


def link_tag(tag: str, release: str | None, public_tag: str | None) -> str:
    """The tag manifest_base_url links to: a release's public tag (v1.0, the one the archive and the papers cite) when
    the bundle is built for a release, the source tag otherwise (2026-12-13). The source tag stays in the source record; a
    release's links never show it."""
    if release:
        if not public_tag or not PUBLIC_TAG.fullmatch(public_tag):
            raise SystemExit(f"bundle: release {release!r} needs a public tag v<N>[.<M>] for its links, not {public_tag!r}")
        return public_tag
    return tag


# ---------------------------------------------------------------------------- schema 0.1.8: the bench in the registry
# 2026-12-14 (the site's Testbed page): the facts the page shows, each read here from a tracked file of the release
# tree (the released runs' manifests, the boards' linker scripts, the link-profile files, NOTICE's library table, the
# ground registry), never typed into this module.
_LD_LENGTH = re.compile(r"^\s*(FLASH|RAM)\s*\([a-z]+\)\s*:\s*ORIGIN\s*=\s*0x[0-9A-Fa-f]+\s*,\s*LENGTH\s*=\s*(\d+)\s*([KM])\s*$", re.M)


def run_experiment(manifest: str) -> str:
    """The experiment a run was recorded under: its directory in data/raw (data/raw/<e1>/... -> E1; in development
    bundles also R1, T1, V1). A row set such as E2-paired or R1-streams draws on runs of that experiment."""
    parts = manifest.split("/")
    if parts[:2] != ["data", "raw"] or len(parts) < 4:
        raise SystemExit(f"bundle: {manifest}: not a manifest under data/raw/<experiment>/")
    return parts[2].upper()


def linker_memory(firmware_dir: str) -> dict[str, Any]:
    """Flash and RAM as the board's linker scripts declare them (KiB): what the firmware may use. Every script in the
    board's firmware directory must declare the same two lengths."""
    seen = {}
    for ld in sorted((ROOT / firmware_dir).glob("*.ld")):
        m = {k: int(n) * (1024 if u == "M" else 1) for k, n, u in _LD_LENGTH.findall(ld.read_text())}
        if set(m) != {"FLASH", "RAM"}:
            raise SystemExit(f"bundle: {ld.relative_to(ROOT)}: no FLASH and RAM lengths in MEMORY")
        seen[str(ld.relative_to(ROOT))] = (m["FLASH"], m["RAM"])
    if len(set(seen.values())) != 1:
        raise SystemExit(f"bundle: {firmware_dir}: the linker scripts disagree on memory: {seen}")
    (flash, ram), = set(seen.values())
    return {"flash_kib": flash, "sram_kib": ram, "memory_source": sorted(seen)}


def notice_licences() -> dict[str, str]:
    """NOTICE's third-party table: submodule path -> its licence column (as the project states it)."""
    out = {}
    for line in (ROOT / "NOTICE").read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| libs/") and len(cells) == 4:
            out[cells[0].split()[0]] = cells[3]
    return out


def profile_parameters(path: str) -> dict[str, Any]:
    """A link profile's parameters from its file: rate, one-way delay, MTU, the Gilbert-Elliott loss model and, for a
    pass, its length. A pass profile's rate, delay and good/bad-state loss give the range over its breakpoints."""
    import yaml
    y = yaml.safe_load((ROOT / path).read_text())
    ge, ps = y["gilbert_elliott"], y.get("pass")
    pts = (ps or {}).get("breakpoints") or [{}]

    def span(key: str, base: Any) -> list:
        vals = [b.get(key, base) for b in pts]
        return [min(vals), max(vals)]
    return {"rate_bps": span("rate_bps", y["rate_bps"]), "delay_ms": span("delay_ms", y["delay_ms"]),
            "mtu_bytes": y["mtu_bytes"],
            "loss": {"model": "gilbert_elliott", "p_good_to_bad": ge["p_good_to_bad"], "p_bad_to_good": ge["p_bad_to_good"],
                     "p_loss_good": span("p_loss_good", ge["p_loss_good"]), "p_loss_bad": span("p_loss_bad", ge["p_loss_bad"])},
            "pass": bool(ps), "pass_duration_s": ps["duration_s"] if ps else None, "source": path}


def bench_registry(reg: dict[str, list], runs: dict[str, dict]) -> dict[str, list]:
    """Schema 0.1.8's additions to the registry, from the run index's manifests and the registry's files."""
    from orchestrator.registry import load
    r = load()
    clocks: dict[str, dict[int, set[str]]] = {}
    grounds: dict[str, set[str]] = {}
    for e in runs.values():
        m = json.loads((ROOT / e["manifest"]).read_text())
        exp = run_experiment(e["manifest"])
        clocks.setdefault(m["board"]["id"], {}).setdefault(int(m["clock"]["sysclk_hz"]), set()).add(exp)
        g = (m.get("ground") or {}).get("id")
        if g:
            grounds.setdefault(g, set()).add(exp)
    lic = notice_licences()
    out = dict(reg)
    boards = []
    for b in reg.get("boards", []):
        rb = r.boards[b["id"]]
        names = {hz: n for n, hz in rb["clocks_hz"].items()}
        fw = r.boards[rb["build_as"]]["firmware_dir"] if rb.get("build_as") else rb["firmware_dir"]
        boards.append({**b, **linker_memory(fw),
                       "clocks": [{"name": names.get(hz, "other"), "hz": hz, "experiments": sorted(ex)}
                                  for hz, ex in sorted(clocks.get(b["id"], {}).items())]})
    out["boards"] = boards
    out["libraries"] = [{**lib, "licence_note": lib.get("licence_note") or lic[lib["source"]]}
                        if lib.get("kind") == "open" else lib for lib in reg.get("libraries", [])]
    out["link_profiles"] = [{**p, "parameters": profile_parameters(r.profiles[p["id"]]["file"])}
                            for p in reg.get("link_profiles", [])]
    out["grounds"] = [{**g, "hardware": r.grounds[g["id"]]["platform"]["model"],
                       "roles": r.grounds[g["id"]]["public_roles"], "experiments": sorted(grounds.get(g["id"], ()))}
                      for g in reg.get("grounds", [])]
    return out


def _scoped_registry(reg: dict[str, list], exclude_libraries: set[str] | None) -> dict[str, list]:
    """The registry without a scope's held-back libraries (and their implementations)."""
    if not exclude_libraries:
        return reg
    return {k: [e for e in v if not (k == "libraries" and e.get("id") in exclude_libraries)
                and not (k == "implementations" and any(e.get("id", "").startswith(f"{l}_") or e.get("id") == l
                                                        for l in exclude_libraries))]
            for k, v in reg.items()}


def _profiles_used(reg: dict[str, list], used: set[str] | None) -> dict[str, list]:
    """A release scope's registry lists only the link profiles its rows use (1.0: the CCSDS profiles of held-back work
    were listed with no row; the clean-room comparison, 2026-12-12). None: every profile, as earlier cuts."""
    if used is None:
        return reg
    return {k: ([e for e in v if e.get("id") in used] if k == "link_profiles" else v) for k, v in reg.items()}


def build(out: Path, tag: str, public: bool = False, bundle_tag: str | None = None,
          base_url: str | None = None, vendor_free: bool = False, e2_paired: bool = False,
          e2_paired_findings: bool = False, release: str | None = None, public_tag: str | None = None,
          experiments: set[str] | None = None, exclude_libraries: set[str] | None = None,
          source: Path | None = None, write_source: Path | None = None,
          dataset_doi: str | None = None) -> dict[str, Any]:
    """Write OUT/bundle.json and OUT/rows/<E>.json; returns a short summary. `public`: a bundle for the public release,
    refused while manifest_base_url points at the private repository (agreed with the site, 2026-11-14). `bundle_tag`: the
    public tag (pqmark-data-v<N>), required with a neutral source tag from the next cut on; without it an earlier cut
    is rebuilt as it was (its source tag in the tag field). `base_url`: the manifests' base, a format string with
    {tag} (default BASE_URL, the public repository); a public bundle is refused while it points at the private one,
    whose address only the release tooling knows (orchestrator/release.py, absent from the public tree).
    `source`: a source record (_SOURCE) to build from instead of git (the public tree; its tag replaces `tag`);
    `write_source`: write the record this build used (here, for the public tree). `dataset_doi`: the release's
    dataset DOI, bare (10.5281/...), or None until it has one (the decision of 2026-12-13: in rc2 on)."""
    if dataset_doi is not None and not re.fullmatch(r"10\.\d{4,9}/\S+", dataset_doi):
        raise SystemExit(f"bundle: dataset_doi {dataset_doi!r}: a bare DOI (10.<registrant>/<suffix>)")
    global _SOURCE
    _SOURCE = json.loads(Path(source).read_text()) if source is not None else None
    if _SOURCE is not None:
        tag = _SOURCE["tag"]
    if bundle_tag is not None:
        check_tags(tag, bundle_tag)
    base = base_url or BASE_URL
    if "{tag}" not in base:
        raise SystemExit(f"bundle: base_url {base!r} has no {{tag}}")
    private_repo = getattr(_optional("release"), "PRIVATE_REPO", None)
    if public and private_repo and private_repo in base:
        raise SystemExit("bundle: manifest_base_url points at the private repository; set the public export's "
                         "location before building a public bundle")
    commit = _SOURCE["commit"] if _SOURCE is not None else git("rev-parse", f"{tag}^{{commit}}")
    bundle_date = (_SOURCE["bundle_date"] if _SOURCE is not None
                   else datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "rows").mkdir(exist_ok=True)
    runs = final_runs()
    # bundle v7: the extension set (orchestrator/bundle_ext.py), its runs added to the index
    # Optional (orchestrator/optional.py): a tree without it builds no extension experiment; a scope naming one refuses.
    from orchestrator.optional import NOT_IN_RELEASE, optional
    bundle_ext = optional("bundle_ext")
    if bundle_ext is not None:
        ext, ext_runs, ext_reg = bundle_ext.experiments(run_id_of, public_rows, strip_private)
    else:
        ext, ext_runs, ext_reg = [], {}, {}
        known = {e[0] for e in EXPERIMENTS} | ({"E2-paired"} if e2_paired else set())
        if experiments is not None and set(experiments) - known:
            raise SystemExit(f"bundle: {sorted(set(experiments) - known)} {NOT_IN_RELEASE}")
    extra_figs = []
    if e2_paired:  # the launch bundle (schema 0.1.6): the dedicated run's paired comparisons; off for earlier cuts
        from orchestrator import bundle_e2paired
        p_exp, p_runs, p_reg, p_fig = bundle_e2paired.experiment(run_id_of)
        ext = [*ext, p_exp]
        ext_runs = {**ext_runs, **p_runs}
        ext_reg = {**ext_reg, "value_lists": [*ext_reg.get("value_lists", []), *p_reg["value_lists"]]}
        extra_figs.append(p_fig)
    extra_findings = []
    if e2_paired and e2_paired_findings:  # decided with the paper's venue (the decision of 2026-12-08 11:40 ET)
        from orchestrator import bundle_e2paired
        extra_findings = bundle_e2paired.findings(run_id_of)
    if experiments is not None:  # a release's scope (release/scopes/<v>.yaml): only these experiments, their runs, sections
        dropped = {e[0] for e in ext} - experiments
        ext = [e for e in ext if e[0] in experiments]
        cited = {x for e in ext for r in e[4] for x in (r.get("run_ids") or [r["run_id"]])}
        ext_runs = {rid: e for rid, e in ext_runs.items() if rid in cited}
        prefixes = tuple(f"{d.split('-')[0].lower()}_" for d in dropped)
        ext_reg = {k: (v if k != "value_lists" else [x for x in v if not x["id"].startswith(prefixes)])
                   for k, v in ext_reg.items() if not k.startswith(prefixes)}
    for rid, entry in ext_runs.items():
        runs.setdefault(rid, {"raw_data_url": None, **entry})
    if vendor_free:  # no vendor run in the index, and no row citing one (below)
        runs = {rid: e for rid, e in runs.items() if not vendor_run(e["manifest"])}
    if exclude_libraries:  # E1 runs of a held-back library (data/raw/e1/<board>/<library>/...)
        runs = {rid: e for rid, e in runs.items()
                if not (e["manifest"].startswith("data/raw/e1/") and e["manifest"].split("/")[4] in exclude_libraries)}
    for rid, entry in runs.items():
        w = withheld(entry["manifest"])
        if w:
            entry["withheld"] = w
        entry["experiment"] = run_experiment(entry["manifest"])  # schema 0.1.8
    exps, counts, skipped = [], {}, []
    used_profiles: set[str] = set()  # link profiles some row names (a release scope keeps only these)
    for eid, title, family, fn, dims, meas in EXPERIMENTS:
        if experiments is not None and eid not in experiments:
            continue
        res = fn()
        rows, sk = res if isinstance(res, tuple) else (res, [])
        skipped += sk
        for r in rows:
            if r.get("note") is None:
                r.pop("note", None)
            r["measures"] = {k: rounded(k, v) for k, v in r["measures"].items()}
        if vendor_free:
            rows = [r for r in rows if r["run_id"] in runs]
        if exclude_libraries:  # a release scope's held-back libraries (FrodoKEM for 1.0): their rows go
            rows = [r for r in rows if r["dimensions"].get("library") not in exclude_libraries]
        missing = sorted({r["run_id"] for r in rows} - set(runs))
        if missing:
            raise SystemExit(f"bundle: {eid} rows name runs that are not final_* runs (or REPLACEMENTS'): {missing[:5]}")
        (out / "rows" / f"{eid}.json").write_text(json.dumps(
            {"schema_version": SCHEMA_VERSION, "experiment": eid, "rows": rows}, indent=1, sort_keys=True) + "\n")
        meas = [{**m, "description": MEASURE_DESC.get((eid, m["name"]), m.get("description"))}
                if MEASURE_DESC.get((eid, m["name"])) or m.get("description") else m for m in meas]
        exps.append({"id": eid, "title": title, "family": family, "dimensions": dims, "measures": meas,
                     "rows_url": f"rows/{eid}.json"})
        counts[eid] = len(rows)
        used_profiles |= {r["dimensions"]["link_profile"] for r in rows if r["dimensions"].get("link_profile")}
    for eid, title, family, desc, rows, dims, meas in ext:
        for r in rows:
            if r.get("note") is None:
                r.pop("note", None)
        if vendor_free:
            rows = [r for r in rows if r["run_id"] in runs]
        missing = sorted({r["run_id"] for r in rows} - set(runs))
        if missing:
            raise SystemExit(f"bundle: {eid} rows name runs not in the index: {missing[:5]}")
        (out / "rows" / f"{eid}.json").write_text(json.dumps(
            {"schema_version": SCHEMA_VERSION, "experiment": eid, "rows": rows}, indent=1, sort_keys=True) + "\n")
        exps.append({"id": eid, "title": title, "family": family, "description": desc, "dimensions": dims,
                     "measures": meas, "rows_url": f"rows/{eid}.json"})
        counts[eid] = len(rows)
        used_profiles |= {r["dimensions"]["link_profile"] for r in rows if r["dimensions"].get("link_profile")}
    bundle = {"schema_version": SCHEMA_VERSION,
              "source": {"synthetic": False, "data_status": "final" if release else "development",
                         "testbed_tag": bundle_tag or tag,
                         **({"release": release} if release else {}),
                         # the public tag that publishes the source of every commit the bundle names (schema 0.1.7;
                         # the decision of 2026-12-12 12:40 ET, ruling 5): testbed_commit stays the development commit
                         **({"public_tag": public_tag} if public_tag else {}),
                         "testbed_commit": commit,
                         "bundle_date": bundle_date, "dataset_doi": dataset_doi,
                         "manifest_base_url": base.format(tag=link_tag(tag, release, public_tag))},
              "registry": {**bench_registry(_profiles_used(_scoped_registry(registry(tag, vendor_free), exclude_libraries),
                                                           used_profiles if experiments is not None else None), runs),
                           **ext_reg}, "experiments": exps, "figures": figures() + extra_figs, "findings": findings() + extra_findings,
              "run_index": runs}
    if release:  # a release bundle defines only what its rows and runs use (2026-12-14): no note definition no row
        # carries (1.0: "unqualified"), no ground no released run names (1.0: the laptop ground)
        used_notes = {r.get("note") for e in exps for r in json.loads((out / e["rows_url"]).read_text())["rows"]}
        reg = bundle["registry"]
        if "notes" in reg:
            reg["notes"] = [n for n in reg["notes"] if n["id"] in used_notes]
        reg["grounds"] = [g for g in reg.get("grounds", []) if g.get("experiments")]
    unpinned = [lib["id"] for lib in bundle["registry"].get("libraries", []) if lib.get("hash") == UNPINNED]
    if unpinned:
        raise SystemExit(f"bundle: {unpinned}: in the bundle but without a pin in the source record")
    (out / "bundle.json").write_text(json.dumps(keys_sorted(bundle), indent=1) + "\n")
    if write_source is not None:
        subs = {lib["source"]: lib["hash"] for lib in bundle["registry"].get("libraries", []) if lib.get("kind") == "open"}
        subs.update({p: submodule_commit(p, tag) for p in BUILD_SUBMODULES})
        opts = {"public": public, "bundle_tag": bundle_tag, "base_url": base_url, "vendor_free": vendor_free,
                "e2_paired": e2_paired, "e2_paired_findings": e2_paired_findings, "release": release,
                **({"public_tag": public_tag} if public_tag else {}),
                **({"dataset_doi": dataset_doi} if dataset_doi else {}),
                "experiments": sorted(experiments) if experiments is not None else None,
                "exclude_libraries": sorted(exclude_libraries) if exclude_libraries is not None else None}
        Path(write_source).write_text(json.dumps({"tag": tag, "commit": commit, "bundle_date": bundle_date,
                                                  "submodules": dict(sorted(subs.items())), "options": opts},
                                                 indent=1) + "\n")
    _SOURCE = None
    return {"rows": counts, "runs": len(runs), "e1_groups_left_out": len(skipped), "commit": commit}


# ---------------------------------------------------------------------------------------- findings and figures (v2)
# Bundle v2 (the decision of 2026-11-12): findings and figures from the four reports. Every number a finding
# states is computed here from the processed tables, except the cross-campaign E2 decomposition, which only
# docs/e2_report.md holds (its runs are outside the final matrix); that one is quoted with its source. Evidence and
# points name final runs only (the run index holds the final matrix).

def _csv(path: Path) -> list[dict[str, str]]:
    with path.open() as fh:
        return list(csv.DictReader(fh))


def _rid(seg: str) -> str:
    return SEG.sub("", seg)


def _e3_budget() -> dict[str, dict[str, str]]:
    """idle state -> budget row for cell a, ideal, asm, each run once, from the three final E3 budget tables."""
    out: dict[str, dict[str, str]] = {}
    for camp in ("final_e3_main", "final_e3b_main", "final_e3b_lp"):
        for r in _csv(ROOT / "data" / "processed" / "e3" / f"{camp}_budget.csv"):
            if r["run"].startswith(camp + "-") and r["cell"] == "a" and r["profile"] == "ideal" and r["crypto"] == "asm":
                out.setdefault(r["idle"], r)
    return out


def _e3_pair(metric: str, a_idle_campaign: str) -> dict[str, str]:
    for r in _csv(ROOT / "data" / "processed" / "e3" / "final_e3b_lp_pairs.csv"):
        if r["metric"] == metric and f"({a_idle_campaign})" in r["comparison"].split(" vs ")[1]:
            return r
    raise KeyError((metric, a_idle_campaign))


IDLE_ORDER = ["busy", "wfi", "stop1", "stop1lp"]
VERIFIERS = {"ecdsa": "ECDSA P-256", "lms": "LMS", "mldsa44": "ML-DSA-44", "mldsa44_extmu": "ML-DSA-44, external μ",
             "slhdsa128s": "SLH-DSA-SHAKE-128s"}
IDLE_NAME = {k: v[0] for k, v in IDLE_STATES.items()}


def figures() -> list[dict]:
    figs = []
    # E2: handshake time per cell on the ideal link
    e2 = [r for r in e2_rows() if r["dimensions"]["link_profile"] == "ideal"]
    cname = {c: f"{c}: {KEX[CELL_CLASS[c][0]][0]} + {AUTH[CELL_CLASS[c][1]][0]}" for c in CELL_CLASS}
    pts = [{"x": cname[r["dimensions"]["cell"]], "y": r["measures"]["handshake_ms"], "run_ids": [r["run_id"]]}
           for r in sorted(e2, key=lambda r: r["dimensions"]["cell"])]
    figs.append({"id": "e2_ideal_handshake", "experiment": "E2", "chart": "bar", "basis": "measured",
                 "caption": "Handshake time per configuration on the ideal link (median of 100 completed handshakes).",
                 "x_axis": {"label": "Cell", "unit": None}, "y_axis": {"label": "Handshake time", "unit": "ms"},
                 "series": [{"label": "wolfSSL DTLS 1.3 client", "basis": "measured", "library": "wolfssl",
                             "points": pts}]})
    # E3: idle power and the handshake's share of a pass, per idle state (cell a, ideal)
    b = _e3_budget()
    e3 = {r["dimensions"]["idle_state"]: r for r in e3_rows()
          if r["dimensions"]["cell"] == "a" and r["dimensions"]["link_profile"] == "ideal"
          and r["dimensions"]["crypto"] == "asm"}
    figs.append({"id": "e3_idle_power", "experiment": "E3", "chart": "bar", "basis": "measured",
                 "caption": "Idle power per idle state (X25519MLKEM768 + ECDSA P-256, ideal link, 3.3 V).",
                 "x_axis": {"label": "Idle state", "unit": None}, "y_axis": {"label": "Idle power", "unit": "mW"},
                 "series": [{"label": "L552, wolfSSL client", "basis": "measured",
                             "points": [{"x": IDLE_NAME[i], "y": e3[i]["measures"]["idle_mw"], "run_ids": [e3[i]["run_id"]]}
                                        for i in IDLE_ORDER]}]})
    figs.append({"id": "e3_handshake_share", "experiment": "E3", "chart": "bar", "basis": "measured",
                 "caption": "The handshake's share of a 15-minute pass's energy, per idle state (X25519MLKEM768 + ECDSA P-256, ideal link): "
                            "it rises as idle power falls.",
                 "x_axis": {"label": "Idle state", "unit": None}, "y_axis": {"label": "Handshake share", "unit": "%"},
                 "series": [{"label": "L552, wolfSSL client", "basis": "measured",
                             "points": [{"x": IDLE_NAME[i], "y": round(100 * float(b[i]["handshake_share"]), 3),
                                         "run_ids": [_rid(b[i]["run"])]} for i in IDLE_ORDER]}]})
    # E4: deliveries completed in one pass on leo_narrow, per verifier, and with a second pass
    arms = _csv(ROOT / "data" / "processed" / "e4" / "final_e4_arms.csv")
    one = [a for a in arms if a["arm"] == "leo_narrow, phase 240"]
    two = [a for a in arms if a["arm"].startswith("leo_narrow, phase 240 + 2nd pass")]
    ser = [{"label": "one pass", "basis": "measured",
            "points": [{"x": VERIFIERS[a["scheme"]], "y": round(100 * int(a["delivered"]) / int(a["trials"]), 1),
                        "run_ids": [_rid(a["run"])]} for a in one]},
           {"label": "a second pass after 40 s", "basis": "measured",
            "points": [{"x": VERIFIERS[a["scheme"]], "y": round(100 * int(a["delivered"]) / int(a["trials"]), 1),
                        "run_ids": [_rid(a["run"])]} for a in two]}]
    figs.append({"id": "e4_leo_narrow_delivered", "experiment": "E4", "chart": "bar", "basis": "measured",
                 "caption": "Firmware images delivered and verified on the narrowband LEO pass, starting 240 s into the pass, "
                            "per verifier: one pass, "
                            "and with a second pass 40 s after loss of signal.",
                 "x_axis": {"label": "Verifier", "unit": None}, "y_axis": {"label": "Delivered", "unit": "%"},
                 "series": ser})
    return figs


def findings() -> list[dict]:
    b = _e3_budget()
    share = {i: 100 * float(b[i]["handshake_share"]) for i in IDLE_ORDER}
    pw = {i: float(b[i]["pass_mj"]) for i in IDLE_ORDER}
    e3runs = sorted({_rid(b[i]["run"]) for i in IDLE_ORDER})
    hs_ms = _e3_pair("hs_ms", "final_e3b_main")
    hs_mj = _e3_pair("hs_mj", "final_e3b_main")
    arms = _csv(ROOT / "data" / "processed" / "e4" / "final_e4_arms.csv")
    one = {a["scheme"]: a for a in arms if a["arm"] == "leo_narrow, phase 240"}
    two = {a["scheme"]: a for a in arms if a["arm"].startswith("leo_narrow, phase 240 + 2nd pass")}
    ideal = [a for a in arms if a["arm"] == "ideal"]
    e2 = {(r["dimensions"]["cell"], r["dimensions"]["link_profile"], r["dimensions"]["pass_phase"]): r for r in e2_rows()}
    rid2 = lambda c, p, ph: e2[(c, p, ph)]["run_id"]  # noqa: E731
    f = []
    f.append({"id": "handshake_share_by_idle_state",
              "title": "The handshake's share of a pass rises as idle power falls",
              "text": (f"Over a 15-minute pass on the L552 the handshake is {share['busy']:.3f} % of the energy when the "
                       f"device is in busy wait, {share['wfi']:.3f} % in light sleep, {share['stop1']:.2f} % in Stop 1 and "
                       f"{share['stop1lp']:.2f} % in Stop 1, UART clock on demand. Idle dominates in every "
                       "state, but the cheaper the idle, the more the handshake counts.\n\n"
                       f"Energy per pass: {pw['busy']:,.0f} mJ busy wait, {pw['wfi']:,.0f} mJ light sleep, "
                       f"{pw['stop1']:,.0f} mJ Stop 1, {pw['stop1lp']:,.0f} mJ Stop 1, UART clock on demand "
                       "(X25519MLKEM768 + ECDSA P-256, ideal link, one handshake, one key update and an echo every 10 s)."),
              "design_rule": "State the handshake's cost per idle state, never as one bound for all.",
              "evidence": {"run_ids": e3runs, "figure_ids": ["e3_handshake_share", "e3_idle_power"]}})
    f.append({"id": "deep_idle_wake_cost",
              "title": "The deepest idle state tested costs time and energy at every wake, and still wins over a pass",
              "text": (f"Against Stop 1 on the same 30 seeds, Stop 1, UART clock on demand (HSI16), adds "
                       f"{float(hs_ms['median_diff']):.1f} ms and {float(hs_mj['median_diff']):.3f} mJ to every "
                       f"handshake (longer in {int(hs_ms['n']) - int(hs_ms['b_lower'])} of {hs_ms['n']} pairs). Its lower idle current repays "
                       f"that many times over a pass: {pw['stop1lp']:,.0f} mJ against {pw['stop1']:,.0f} mJ."),
              "statistic": (f"paired by seed, n = {hs_ms['n']}: handshake time +{float(hs_ms['median_diff']):.3f} ms "
                            f"(range {float(hs_ms['min_diff']):+.2f} to {float(hs_ms['max_diff']):+.2f}), sign test "
                            f"p = {float(hs_ms['sign_p']):.1e}"),
              "evidence": {"run_ids": sorted({hs_ms["a"].rsplit("-s", 1)[0], hs_ms["b"].rsplit("-s", 1)[0]}),
                           "figure_ids": ["e3_idle_power"]}})
    order = ["ecdsa", "lms", "mldsa44", "mldsa44_extmu", "slhdsa128s"]
    f.append({"id": "one_pass_not_enough_narrowband",
              "title": "On a narrowband pass, one pass delivers a 64 KiB update only some of the time",
              "text": ("On the narrowband LEO pass, starting 240 s into the pass, a single pass delivered and verified the image in "
                       + ", ".join(f"{one[s]['delivered']} of {one[s]['trials']}" for s in order)
                       + " trials for ECDSA P-256, LMS, ML-DSA-44, ML-DSA-44 with external μ and SLH-DSA-SHAKE-128s, "
                       "falling with the signature's size. With a second pass 40 s later, "
                       + " and ".join(f"{two[s]['delivered']} of {two[s]['trials']}" for s in ("ecdsa", "slhdsa128s"))
                       + " delivered (ECDSA, SLH-DSA): every delivery that crossed the gap finished in a new session, "
                       "resuming from the chunks already received.\n\n"
                       "On the ideal and the broadband links every verifier delivered every image."),
              "design_rule": "On a narrowband pass, plan for delivery across passes, resumable by chunk.",
              "evidence": {"run_ids": sorted({_rid(a["run"]) for a in list(one.values()) + list(two.values())}),
                           "figure_ids": ["e4_leo_narrow_delivered"]}})
    ver = {a["scheme"]: float(a["verify_mj_median"]) for a in ideal}
    dlv = [float(a["delivery_mj_median"]) for a in ideal]
    f.append({"id": "verification_small_against_delivery",
              "title": "Verifying the signature costs little next to delivering the image",
              "text": (f"On the ideal link, verification after delivery takes {min(ver.values()):.2f} to "
                       f"{max(ver.values()):.1f} mJ (ECDSA lowest, SLH-DSA highest), against {min(dlv):.0f} to "
                       f"{max(dlv):.0f} mJ to deliver the 64 KiB image. ML-DSA-44 with external μ verifies for "
                       f"{ver['mldsa44_extmu']:.2f} mJ against {ver['mldsa44']:.2f} mJ, because it hashes the image "
                       "while the chunks arrive."),
              "evidence": {"run_ids": sorted({_rid(a["run"]) for a in ideal}), "figure_ids": []}})
    f.append({"id": "ideal_link_three_effects",
              "title": "The final campaign's handshakes are faster for three measured reasons",
              "text": ("On the ideal link the final campaign's handshakes are 51 to 85 ms faster than the earlier handshake "
                       "campaign's. Three effects, each measured in its own paired check, account for it: the client's "
                       "stack in the faster memory region, the ground station moved to its own computer, and the "
                       "serial adapter's 1 ms latency setting. For a small and a large handshake they sum to within "
                       "0.7 ms of what was observed (the handshake report, `docs/e2_report.md`)."),
              "evidence": {"run_ids": sorted({rid2(c, "ideal", "restart") for c in "ah"}),
                           "figure_ids": ["e2_ideal_handshake"]}})
    f.append({"id": "seeded_links_move_losses",
              "title": "A seeded link fixes the loss draws, not which packet is lost",
              "text": ("Three of the 4,400 handshakes failed the same way, on the same seeds, in both the earlier and the final "
                       "campaign: "
                       "deterministic in the seed, and not rescued by the resend rate limit. Two others completed the "
                       "handshake but lost the application exchange, where the same seeds had succeeded before: with "
                       "the ground answering faster, the same seeded losses fell on other packets.\n\n"
                       "Each trial draws its losses from a seeded generator, one draw per frame, with probabilities "
                       "that follow the pass; a change in timing moves the losses between packets."),
              "evidence": {"run_ids": sorted({rid2("c", "ot_serial", "restart"), rid2("a", "leo_narrow", "0.0"),
                                              rid2("b", "leo_narrow", "0.0")}), "figure_ids": []}})
    l552b = sorted(k for k in final_runs() if k.startswith(("final_e1_l552b_open-", "final_e1_pico2_m33-",
                                                             "final_e1_pico2_rv-")))
    f.append({"id": "boards_reproduce_to_the_cycle",
              "title": "Two units of one board, and one board across days, agree to the cycle",
              "text": ("Two NUCLEO-L552ZE-Q units running the identical image gave the same cycle count for every "
                       "operation in every one of 400 paired iterations. The Pico 2's final runs reproduce its first "
                       "measurement to the cycle across days, a reseated cable and a change of power supply. Cycle "
                       "counts here are a property of the code and the chip, not of the unit or the day."),
              "evidence": {"run_ids": l552b, "figure_ids": []}})
    return f


def build_from_source(out: Path, source: Path) -> dict[str, Any]:
    """The released bundle again, from its source record alone (the public tree's command; the clean-room test)."""
    o = json.loads(Path(source).read_text())["options"]
    return build(out, "", public=o["public"], bundle_tag=o["bundle_tag"], base_url=o["base_url"],
                 vendor_free=o["vendor_free"], e2_paired=o["e2_paired"], e2_paired_findings=o["e2_paired_findings"],
                 release=o["release"], public_tag=o.get("public_tag"), experiments=set(o["experiments"]) if o["experiments"] is not None else None,
                 exclude_libraries=set(o["exclude_libraries"]) if o["exclude_libraries"] is not None else None,
                 source=source, dataset_doi=o.get("dataset_doi"))


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m orchestrator.bundle",
                                 description="Rebuild a released bundle from its source record (release/sources/).")
    ap.add_argument("out", type=Path, help="output directory (bundle.json, rows/)")
    ap.add_argument("--source", type=Path, required=True, help="the release's source record, e.g. release/sources/1.0.json")
    a = ap.parse_args(argv)
    print(f"bundle: {a.out}: {build_from_source(a.out, a.source)}")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv[1:]))
