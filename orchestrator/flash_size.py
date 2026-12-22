"""Flash footprint per algorithm, from a harness build's linker map.

Counts what the linker kept (after --gc-sections) in the flash-resident
output sections (.text, which holds code and .rodata, and the .data load
image), attributed by input object and section name:

  scheme   the algorithm's own code and constants: PQClean's per-scheme
           objects, or mlkem-native / mldsa-native minus their FIPS202 part.
           Same scope as pqm4's size benchmark (`.text` of the scheme
           library, without the shared FIPS202 / Keccak code).
  fips202  FIPS202 / Keccak code and constants linked for it (shared by
           all algorithms in a PQClean build).

The algorithm comes from the object path for PQClean
(crypto_kem/ml-kem-512/...) and, for the one-parameter-set unity builds of
mlkem-native / mldsa-native, from the namespace in their section names
(.text.mlkem1024_keypair, .text.mldsa44_...). A vendor archive
(libSTM32Cryptographic_<core>.a, one set per image) has neither, so its members
are attributed to the build's one algorithm, given by the caller (`vendor_alg`): the
Keccak / FIPS202 members to fips202, the rest to scheme. Member names come from
our own linker map, not from the archive.

Harness, startup and newlib code are not counted.

    python -m orchestrator.flash_size build/harness/l552zeq-pqclean/harness_l552zeq.map
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

FLASH_OUTPUT = {".text", ".data", ".ARM.exidx"}
_ALG_PATH = re.compile(r"/crypto_(?:kem|sign)/(ml-(?:kem|dsa)-\d+)/")
_UNITY_FAMILY = {"mlkem": "ML-KEM", "mldsa": "ML-DSA"}
_UNITY_SET = re.compile(r"\b(mlkem|mldsa)(\d+)_")
_FIPS_PATH = re.compile(r"/common/fips202\.c\.o$|/common/keccakf1600\.S\.o$")
_UNITY = re.compile(r"/(mlkem|mldsa)_native\.c\.o$")
_FIPS_SECTION = re.compile(r"keccak|shake|sha3|fips202", re.IGNORECASE)
_VENDOR = re.compile(r"libSTM32Cryptographic_\w+\.a\((\w+)\.obj\)$")
_INPUT = re.compile(r"^ (\S+)\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+(\S+)$")
_CONT = re.compile(r"^\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+(\S+)$")


def sections(map_text: str):
    """(output section, input section, size, object path) for each kept input section."""
    body = map_text.split("Linker script and memory map", 1)[-1]
    out = pending = None
    for line in body.splitlines():
        if line and not line[0].isspace():
            out = line.split()[0]
            pending = None
            continue
        m = _INPUT.match(line)
        if m:
            yield out, m.group(1), int(m.group(3), 16), m.group(4)
            pending = None
            continue
        if line.startswith(" ") and not line.startswith("  ") and len(line.split()) == 1:
            pending = line.strip()  # long section name; numbers on the next line
            continue
        m = _CONT.match(line)
        if m and pending is not None:
            yield out, pending, int(m.group(2), 16), m.group(3)
        pending = None


def _unity_alg(kept: list[tuple[str, str, int, str]]) -> dict[str, str]:
    """unity object path -> algorithm, from the parameter set in its namespaced section names."""
    sets: dict[str, set[str]] = {}
    for _, sec, _, obj in kept:
        m = _UNITY.search(obj)
        s = _UNITY_SET.search(sec)
        if m and s and s.group(1) == m.group(1):
            sets.setdefault(obj, set()).add(f"{_UNITY_FAMILY[s.group(1)]}-{s.group(2)}")
    out = {}
    for obj, algs in sets.items():
        if len(algs) != 1:
            raise ValueError(f"flash_size: {obj} has sections of several parameter sets: {sorted(algs)}")
        out[obj] = algs.pop()
    return out


def flash_by_alg(map_text: str, vendor_alg: str | None = None) -> dict[str, dict[str, int]]:
    """{alg: {"scheme", "fips202"}}; `vendor_alg`: the one algorithm of a vendor-archive build (else not counted)."""
    res: dict[str, dict[str, int]] = {}
    fips = 0
    kept = [(o, sec, size, obj) for o, sec, size, obj in sections(map_text)
            if o in FLASH_OUTPUT and size != 0 and not sec.startswith("*fill*")]
    unity = _unity_alg(kept)
    for out, sec, size, obj in kept:
        v = _VENDOR.search(obj)
        if v:
            if vendor_alg:
                d = res.setdefault(vendor_alg, {"scheme": 0, "fips202": 0})
                d["fips202" if _FIPS_SECTION.search(v.group(1)) else "scheme"] += size
            continue
        if _FIPS_PATH.search(obj) or (_UNITY.search(obj) and _FIPS_SECTION.search(sec)):
            fips += size
            continue
        m = _ALG_PATH.search(obj)
        alg = m.group(1).upper() if m else unity.get(obj)
        if alg:
            res.setdefault(alg, {"scheme": 0, "fips202": 0})["scheme"] += size
    for a, d in res.items():
        if a != vendor_alg or fips:
            d["fips202"] = fips
    return res


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    for p in args:
        print(p, json.dumps(flash_by_alg(Path(p).read_text())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
