"""The registry: boards, libraries, link profiles, protocols, ground servers and ground platforms.

One YAML file per kind in this directory. The campaign validator
(orchestrator/campaign.py) and the runner read it, and a future UI is meant
to read it too. Adding a board or a library means adding one entry here and
one firmware or adapter folder.

    from orchestrator.registry import load
    reg = load()
    reg.boards["l552zeq"]["by_id"]["ftdi"]
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OPTIONAL_KINDS = ("host_stacks",)
KINDS = ("boards", "libraries", "profiles", "protocols", "servers", "grounds", "host_stacks", "toolchains")
REQUIRED = {
    "boards": ("name", "mcu", "firmware_dir", "flash", "usb", "trigger_pin", "energy_capable", "clocks_hz",
               "experiments"),
    "libraries": ("impls", "algs"),  # and one of submodule | vendor_bin
    "profiles": ("file", "pass"),
    "protocols": ("experiment", "unit", "params"),
    "servers": ("binary", "takes", "seeded"),
    "grounds": ("name", "host", "repo", "platform", "network"),
    # 2026-11-04 (stage G2): a TLS stack that runs on the hosts only, no board (docs/ONBOARDING.md "A host stack")
    "host_stacks": ("name", "submodule", "build", "provider", "groups", "used_by"),
    # 2026-11-05 (the Pico 2 scaffold): compilers and SDKs a build uses, pinned (a path with its release and checksum,
    # or a submodule at a tag)
    "toolchains": ("name", "version", "used_by"),
}


class RegistryError(ValueError):
    pass


@dataclass(frozen=True)
class Registry:
    boards: dict[str, dict[str, Any]]
    libraries: dict[str, dict[str, Any]]
    profiles: dict[str, dict[str, Any]]
    protocols: dict[str, dict[str, Any]]
    servers: dict[str, dict[str, Any]]
    grounds: dict[str, dict[str, Any]]
    host_stacks: dict[str, dict[str, Any]]
    toolchains: dict[str, dict[str, Any]]

    def protocol_for(self, experiment: str) -> tuple[str, dict[str, Any]]:
        for name, p in self.protocols.items():
            if p["experiment"] == experiment:
                return name, p
        raise RegistryError(f"no protocol for experiment {experiment!r}")


def reference_ground(reg: "Registry") -> str:
    """The id of the reference ground (grounds.yaml `reference: true`; pi4b since 2026-11-01)."""
    return next(n for n, e in reg.grounds.items() if e.get("reference") is True)


def validate(kind: str, entries: dict[str, Any]) -> None:
    if not isinstance(entries, dict) or not entries:
        raise RegistryError(f"{kind}.yaml: expected a mapping of entries")
    for name, e in entries.items():
        missing = [k for k in REQUIRED[kind] if k not in e]
        if missing:
            raise RegistryError(f"{kind}.yaml: {name}: missing {', '.join(missing)}")
        if kind == "libraries":
            _check_library(name, e)
        for key in ("firmware_dir", "file", "submodule", "adapter"):
            path = e.get(key)
            if path and not (ROOT / path).exists():
                raise RegistryError(f"{kind}.yaml: {name}: {key} {path} does not exist")
        quals = ({f"{name}.impls.{i}": v for i, v in (e.get("impls") or {}).items()} if kind == "libraries"
                 else {name: e} if kind in ("servers", "grounds", "host_stacks") else {})
        for where, q in quals.items():
            if not isinstance(q.get("qualified"), bool):
                raise RegistryError(f"{kind}.yaml: {where}: qualified must be true or false (docs/ONBOARDING.md)")
            # the checklists are the quality system's (docs/qualification/, not in the public release): where the tree
            # has them, each named file must exist; the field itself is always required
            if not q.get("qualified_by") or ((ROOT / "docs" / "qualification").is_dir()
                                             and not (ROOT / q["qualified_by"]).exists()):
                raise RegistryError(f"{kind}.yaml: {where}: qualified_by {q.get('qualified_by')!r} must name an "
                                    "existing checklist file (docs/qualification/)")
        if kind == "boards":
            for dev, u in e["usb"].items():
                if not isinstance(u.get("vid_pid"), str) or len(u["vid_pid"].split(":")) != 2:
                    raise RegistryError(f"boards.yaml: {name}.usb.{dev}: vid_pid must be 'vvvv:pppp'")
    if kind == "grounds":  # 2026-11-01: one reference ground, qualified (pi4b)
        refs = [n for n, g in entries.items() if g.get("reference") is True]
        if len(refs) != 1 or not entries[refs[0]].get("qualified"):
            raise RegistryError(f"grounds.yaml: exactly one qualified ground must have reference: true, not {refs}")


VENDOR_REQUIRED = ("package", "version", "dir", "zip_sha256", "hashes", "archives", "licence", "notice", "release")


def _check_library(name: str, e: dict[str, Any]) -> None:
    if "release" in e and e["release"] not in ("strip_gpl_images",):
        raise RegistryError(f"libraries.yaml: {name}: release must be strip_gpl_images")
    """A library is a submodule under libs/ or a vendor binary (vendor_bin, docs/ONBOARDING.md)."""
    if ("submodule" in e) == ("vendor_bin" in e):
        raise RegistryError(f"libraries.yaml: {name}: give exactly one of submodule, vendor_bin")
    v = e.get("vendor_bin")
    if v is not None:
        missing = [k for k in VENDOR_REQUIRED if k not in v]
        if missing:
            raise RegistryError(f"libraries.yaml: {name}.vendor_bin: missing {', '.join(missing)}")
        # The package dir is git-ignored and absent outside the bench; the committed records must exist.
        for key in ("hashes", "licence", "notice"):
            if not (ROOT / v[key]).exists():
                raise RegistryError(f"libraries.yaml: {name}.vendor_bin: {key} {v[key]} does not exist")
        if v["release"] not in ("strip_images",):
            raise RegistryError(f"libraries.yaml: {name}.vendor_bin: release must be strip_images")
    for impl, q in (e.get("impls") or {}).items():
        extra = [a for a in q.get("algs", []) if a not in e["algs"]]
        if extra:
            raise RegistryError(f"libraries.yaml: {name}.impls.{impl}: algs {extra} not in the library's algs")


def lib_algs(reg: "Registry", lib: str, impl: str) -> list[str]:
    """The algorithms an impl provides: its own algs list, else the library's."""
    e = reg.libraries[lib]
    return list(e["impls"][impl].get("algs", e["algs"]))


def load(directory: Path = HERE) -> Registry:
    data = {}
    for kind in KINDS:
        # host stacks are optional: the public release carries none (its only stack serves held-back work); a file
        # that is present must still hold entries
        if kind in OPTIONAL_KINDS and not (directory / f"{kind}.yaml").exists():
            data[kind] = {}
            continue
        entries = yaml.safe_load((directory / f"{kind}.yaml").read_text())
        validate(kind, entries)
        data[kind] = entries
    return Registry(**data)


def unqualified(p: dict[str, Any], reg: Registry) -> list[str]:
    """The impls and stacks of a campaign run that are not qualified (docs/ONBOARDING.md), as lib/impl names."""
    need = []
    if p["experiment"] == "e1":
        need.append((f"{p['lib']}/{p['impl']}", reg.libraries[p["lib"]]["impls"][p["impl"]]))
    elif p["experiment"] == "e2":
        need.append((f"wolfssl/{p['crypto']}", reg.libraries["wolfssl"]["impls"][p["crypto"]]))
        need.append((f"server/{p['server']}", reg.servers[p["server"]]))
        if "ground" in p:  # campaigns before 2026-10-27 name none: the laptop
            need.append((f"ground/{p['ground']}", reg.grounds[p["ground"]]))
    elif p["experiment"] == "r1":  # a generator driver, per board and configuration (docs/ONBOARDING.md "Generator drivers")
        cfg = p.get("config") or "default"
        done = reg.boards[p["board"]].get("r1_qualified") or []
        need.append((f"r1/{p['board']}/{cfg}", {"qualified": cfg in done}))
        if p.get("stream_bytes"):  # a quality stream: its (link, rate) must have carried a 1 MB qualification stream
            b = reg.boards[p["board"]]
            # the host side of the link: a board with a data_port (the Pico 2: ftdi or probe, step 1b of 2026-11-20)
            # keys its links by that port, so a link qualified on one port never stands for another
            uart, baud = b.get("data_port") or p.get("uart") or b.get("e1_uart"), p.get("baud") or 115200
            # a link qualified through the acknowledged transport (ack: true) stands only for acknowledged streams,
            # and a plain link only for plain ones (the design of 2026-11-19: "(pico2, ..., ack), separate")
            ack = bool(p.get("ack"))
            ok = any(l.get("uart") == uart and l.get("baud") == baud and bool(l.get("ack")) == ack
                     for l in (b.get("r1_stream_links") or []))
            need.append((f"r1_link/{p['board']}/{uart}/{baud}{'/ack' if ack else ''}", {"qualified": ok}))
    return [n for n, q in need if not q.get("qualified")]


def windows_devices(reg: Registry | None = None) -> list[dict[str, str]]:
    """The USB devices the Windows-side watcher keeps attached to WSL
    (scripts/windows/devices.json, generated by `python -m orchestrator.registry`)."""
    reg = reg or load()
    out = []
    for board, b in reg.boards.items():
        for dev, u in b["usb"].items():
            if u.get("serial"):
                vid, pid = u["vid_pid"].lower().split(":")
                out.append({"board": board, "device": dev, "vid": vid, "pid": pid, "serial": u["serial"]})
    return out

