"""Optional modules (the decision of 2026-12-12 09:45 ET, ruling 1(a)): the public release copy leaves out the quality
system, vendor integration, automation and unpublished experiments (docs/RELEASE_PROCESS.md section 2), and the public
modules that import them import them through here: present, they behave as before; absent, each caller has a defined
behaviour, and anything a private module contributes to a released file reaches the public tree as data.

    optional("qualification")  ->  the module, or None when it is not in this tree

PQC_MASK_PRIVATE=1 makes every module in PRIVATE read as absent, so the test suite can prove the "absent" behaviour in
this repository (tests/orchestrator/test_optional.py, and the suite's masked mode).
"""

from __future__ import annotations

import importlib
import os
from types import ModuleType

# The modules the public release copy does not carry, by the boundary of docs/RELEASE_PROCESS.md section 2.
PRIVATE = frozenset({"qualification", "vendor", "rig_lock", "scrub", "release", "bundle_ext", "rng_ack", "rng_stream",
                     "experiments.r1", "experiments.t1", "experiments.v1", "lab_storage"})


def masked() -> bool:
    return os.environ.get("PQC_MASK_PRIVATE", "") == "1"


def optional(name: str) -> ModuleType | None:
    """orchestrator.<name>, or None when it is absent from this tree (or masked)."""
    if masked() and name in PRIVATE:
        return None
    try:
        return importlib.import_module(f"orchestrator.{name}")
    except ModuleNotFoundError as e:
        if e.name not in (f"orchestrator.{name}", f"orchestrator.{name.split('.')[0]}"):
            raise  # a missing dependency of a present module is an error, not absence
        return None


NOT_IN_RELEASE = "is not part of this release (docs/RELEASE_PROCESS.md section 2)"
