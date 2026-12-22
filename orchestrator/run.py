"""Run a campaign: expand it, run what is not done yet, resume after any interruption.

    python -m orchestrator.run campaigns/<name>.yaml [--dry-run] [--only 0,3-5] [--from N]
                               [--host] [--device-wait 1800] [--retries 2] [--new]

What a run is. campaigns/<name>.yaml is expanded (orchestrator/campaign.py)
into runs with every parameter explicit; run i at commit C is
`<name>-<C7>-<iiii>`. Each attempt at a run is a *segment*, a complete run
directory of the existing tools (scripts/e2_run.sh, scripts/e1_harness.sh)
named `<run_id>-s<NN>`:

    data/raw/e2/<board>/wolfssl/<wolfssl commit>/<run_id>-s00/
    data/raw/e1/<board>/<lib>/<lib commit>/<run_id>-s00/
    runs/campaigns/<name>/<run_id>-s00/        (--host: E2 on the host, not data)

and its manifest carries {"campaign": {name, run_id, segment, first_trial,
file_sha256, commit}}.

Resume. State is kept in campaigns/<name>.state.json (atomic writes), but
the segment directories are the truth: at every start the runner re-reads
them, so a crash between a capture and a state write loses nothing.
  * E2 (unit: trial): a trial is done when a segment has its row. A run
    resumes at the first trial without one, with an image built for
    FIRST_TRIAL = that trial; trial t keeps seed seed_base + t and its trial
    marker, so the resumed run repeats exactly what the interrupted one
    would have done, and the same run_id, with no duplicated trial.
  * E1 (unit: run): a run is done when a segment completed (#end, exit 0).
    After an interrupted or failed segment the run starts over in the next
    segment; the index (orchestrator/index.py) takes an E1 run's last
    complete segment only, so nothing has to be written to the tracked
    validity ledger mid-campaign (the scripts need a clean tree).
  * A segment left without a manifest (the runner or the machine died) is
    finished first: vcp.live (the bytes captured so far) becomes vcp.log,
    e2_capture recovers the complete trials, and a manifest says it was
    interrupted.
The state also records the commit and the campaign file's SHA-256; a rerun
at another commit or with a changed file is refused (--new starts over
under the new commit's run ids, keeping the old state file aside).

Devices. Before each segment, and after a failed one, the runner checks the
board's USB devices (orchestrator/registry boards.yaml by_id) under
/dev/serial/by-id. Missing devices are waited for (--device-wait seconds,
polling every 5 s; the Windows-side scripts/windows/usbipd_watch.ps1
re-attaches them), then the run resumes. A segment that fails with the
devices present counts against --retries.

Images. The image of each run (campaign image_key, plus FIRST_TRIAL on
resume) is built once; its ELF SHA-256 is recorded in the state, and the
scripts' own `make` is then a no-op. Flashing happens for every segment
(each capture starts from reset).

Time cap (run_cap_h, E2): the board time of a run's segments is summed in
the state (elapsed_s). A segment gets at most the time left (RUN_CAP_S,
which e2_run.sh takes as its capture TIMEOUT when shorter); a run whose
time is used up stops with status "capped", its trials kept, and a segment
cut short by the cap is not a failure. Capped runs do not make the exit
status 1.

Clock checks: the scripts need an accepted one at the current fw per board
and clock; the runner makes any that is missing first, and refuses to
start if it is rejected (orchestrator.clockcheck: every attempt's fit over
the residual limit).

Exit status: 0 every selected run done; 1 some failed; 2 refused (dirty
tree, invalid commit, state mismatch, campaign error); 3 devices did not
come back in time; 4 refused, clock check rejected; 5 refused, not enough
free disk (disk_preflight: on the working copy's disk and the lab's, 5 GB plus
the runs' estimated raw footprint, orchestrator.campaign.raw_footprint).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from orchestrator import campaign as cmp
from orchestrator import provenance
from orchestrator.experiments import e1 as exp_e1, e2 as exp_e2
from orchestrator.optional import optional
from orchestrator.registry import load as load_registry

# Optional (orchestrator/optional.py): the rig lock's peer-aware tooling and R1 are not in every tree. Without
# rig_lock the runner keeps the same plain file lock (an flock on RIG_LOCK), with no check of other checkouts' runners.
rig_lock = optional("rig_lock")
exp_r1 = optional("experiments.r1")

ROOT = Path(__file__).resolve().parents[1]
PY = str(ROOT / ".venv" / "bin" / "python")
# The rig lock, one for every checkout and worktree: ~/.pqc_testbed/rig.lock (orchestrator/rig_lock.py; before
# 2026-11-01 it was <checkout>/runs/.lock). {"pid", "campaign", "started_utc", "checkout"} while a runner holds it.
RIG_LOCK = rig_lock.RIG_LOCK if rig_lock is not None else Path.home() / ".pqc_testbed" / "rig.lock"


def _plain_holder(lock: Path) -> dict[str, Any] | None:
    """The plain file lock's holder, without rig_lock: an flock on the file (released when its holder dies)."""
    import fcntl
    if not lock.exists():
        return None
    try:
        info = json.loads(lock.read_text() or "{}")
    except (OSError, ValueError):
        info = {}
    try:
        with lock.open("a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fh, fcntl.LOCK_UN)
        return None
    except BlockingIOError:
        return info or {"pid": None, "campaign": "?"}
# The runner's own lock: the rig's, unless PQC_RUN_LOCK names another (the test suite, tests/conftest.py, so that a
# test runner never writes or takes the rig's lock).
LOCK = Path(os.environ["PQC_RUN_LOCK"]) if os.environ.get("PQC_RUN_LOCK") else RIG_LOCK
# Disks a board run writes to: the working copy's own disk (data/raw), and the lab's, where its private module is
# present (orchestrator/lab_storage.py; ruling 7 of 2026-12-12: the lab's disk paths are not in the public tree).
_LAB = optional("lab_storage")


def disks_of(lab) -> dict[str, Path]:
    """The disks the preflight checks: the working copy's, and the lab module's where it is present."""
    return {(lab.ROOT_DISK if lab else "working copy"): ROOT, **(lab.DISKS if lab else {})}


DISKS = disks_of(_LAB)
DISK_RESERVE_BYTES = 5_000_000_000
CAP_SLACK_S = 120.0  # a run this close to its time cap counts as capped (a segment's build and flash take ~30 s)
# The processes an interrupted run can leave behind, matched on their exact argument vector (2026-11-01, the project:
# never substrings, so a shell or editor whose command line merely names a module is never a match):
# ("-m", module, *leading args) is `<python> -m module args...`; ("exe", path) is an executable whose argv[0] is that
# path or ends with "/path".
STALE = (("-m", "emulator", "--profile"), ("-m", "orchestrator.e2_servers"), ("-m", "orchestrator.energy", "hold"),
         ("-m", "orchestrator.capture"), ("-m", "orchestrator.e2_host"),
         ("exe", "build/ground/e2_server"), ("exe", "examples/server/server"))


def stale_match(argv: list[str], rule: tuple[str, ...]) -> bool:
    """Whether a process's argument vector is the stale process `rule` describes (STALE)."""
    if not argv:
        return False
    if rule[0] == "-m":
        return Path(argv[0]).name.startswith("python") and argv[1:1 + len(rule)] == list(rule)
    return argv[0] == rule[1] or argv[0].endswith("/" + rule[1])


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(msg: str) -> None:
    print(f"run [{now()}] {msg}", flush=True)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


# ------------------------------------------------------------------- state --

class State:
    def __init__(self, path: Path, data: dict[str, Any]):
        self.path, self.data = path, data

    @classmethod
    def open(cls, camp: cmp.Campaign, commit: str, new: bool) -> "State":
        path = ROOT / "campaigns" / f"{camp.name}.state.json"
        if path.exists():
            data = json.loads(path.read_text())
            same = data["commit"] == commit and data["file_sha256"] == camp.file_sha256
            if not same and not new:
                raise SystemExit(f"run: {path.name} belongs to commit {data['commit'][:7]} / campaign file "
                                 f"{data['file_sha256'][:12]}; now {commit[:7]} / {camp.file_sha256[:12]}. "
                                 "Check out that commit to resume, or pass --new to start this commit's runs.")
            if not same:
                aside = path.with_name(f"{camp.name}.state.{data['commit'][:7]}.json")
                path.rename(aside)
                log(f"previous state kept as {aside.name}")
            else:
                return cls(path, data)
        data = {"campaign": camp.name, "commit": commit, "file_sha256": camp.file_sha256, "created_utc": now(),
                "images": {}, "runs": {}}
        st = cls(path, data)
        st.save()
        return st

    def save(self) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        with tmp.open("w") as fh:
            json.dump(self.data, fh, indent=1, sort_keys=True)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.path)
        dfd = os.open(self.path.parent, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)

    def run(self, rid: str) -> dict[str, Any]:
        return self.data["runs"].setdefault(rid, {"status": "pending", "segments": [], "failures": 0})


# ----------------------------------------------------------------- layout --

def base_dir(p: dict[str, Any], host: bool, camp_name: str) -> Path:
    if host:
        return ROOT / "runs" / "campaigns" / camp_name
    if p["experiment"] == "t1":  # T1: data/raw/t1/<board>/<lib>/<alg>/<test>/
        return ROOT / "data" / "raw" / "t1" / p["board"] / p["lib"] / p["alg"].lower() / p["test"]
    if p["experiment"] == "v1":  # V1: data/raw/v1/<board>/<lib>/<alg>/
        return ROOT / "data" / "raw" / "v1" / p["board"] / p["lib"] / p["alg"].lower()
    if p["experiment"] == "r1":  # R1: scripts/e1_harness.sh rng's layout, data/raw/r1/<board>/<config>/
        return ROOT / "data" / "raw" / "r1" / p["board"] / (f"config_{p['config']}" if p.get("config") else "default")
    if p["experiment"] == "e2":  # an E3 session run (session_ms, stage 16) is E3 data: data/raw/e3/...
        exp = "e4" if p.get("e4") else "e3" if p.get("session_ms") else "e2"
        return ROOT / "data" / "raw" / exp / p["board"] / "wolfssl" / git("-C", "libs/wolfssl", "rev-parse",
                                                                              "--short=12", "HEAD")
    lib = load_registry().libraries[p["lib"]]
    if "vendor_bin" in lib:  # a vendor binary has a version, not a commit (orchestrator/vendor.py)
        return ROOT / "data" / "raw" / "e1" / p["board"] / p["lib"] / f"v{lib['vendor_bin']['version']}"
    return ROOT / "data" / "raw" / "e1" / p["board"] / p["lib"] / git("-C", lib["submodule"], "rev-parse",
                                                                       "--short=12", "HEAD")


def impl_args(p: dict[str, Any], reg) -> tuple[list[str], list[str]]:
    """(make variables, e1_harness.sh extra argument) of an E1 run's impl: pqclean's FIPS202, wolfcrypt's
    CRYPTO, libcrux's LCX_OPT, frodokem's FRODO_PROF, or a vendor binary's options (orchestrator/vendor.py make-args)."""
    q = reg.libraries[p["lib"]]["impls"][p["impl"]]
    if "vendor_bin" in reg.libraries[p["lib"]]:
        from orchestrator.optional import NOT_IN_RELEASE
        vendor = optional("vendor")
        if vendor is None:
            raise SystemExit(f"run: {p['lib']}: vendor integration {NOT_IN_RELEASE}")
        return vendor.run_args(p["lib"], p["impl"], p["algs"][0], reg)
    if q.get("crypto"):  # wolfcrypt: the E2 client's CRYPTO= (asm | generic)
        return [f"CRYPTO={q['crypto']}"], [q["crypto"]]
    if q.get("lcx_opt"):  # libcrux: LCX_OPT= (O3 | Os), e1_harness.sh's o3 | os
        return [f"LCX_OPT={q['lcx_opt']}"], [q["lcx_opt"].lower()]
    if q.get("frodo_prof"):  # frodokem's profile image: FRODO_PROF=1, e1_harness.sh's prof
        return ["FRODO_PROF=1"], ["prof"]
    fips = q.get("fips202")
    return ([f"FIPS202={fips}"], [fips]) if fips else ([], [])


def segments(base: Path, rid: str) -> list[Path]:
    return sorted(d for d in base.glob(f"{rid}-s[0-9][0-9]") if d.is_dir())


def rows_of(seg: Path) -> set[int]:
    f = seg / "e2.csv"
    if not f.exists():
        return set()
    with f.open(newline="") as fh:
        return {int(r["trial"]) for r in csv.DictReader(fh)}


def e1_done(seg: Path) -> bool:
    """A segment completed: captured to #end with exit 0, or recorded every set of its image as
    unsupported without running (e1_harness.sh: the image does not fit the board)."""
    man, ser = seg / "manifest.json", seg / "serial.csv"
    if not man.exists():
        return False
    m = json.loads(man.read_text())
    if any(n.startswith("T1 ") for n in m.get("notes", [])):  # a T1 run (orchestrator/t1.py): done when valid
        return m.get("valid") is True
    if "V1 vectors:" in " ".join(m.get("notes", [])):  # a V1 run (orchestrator/v1_run.py, no serial.csv): done when
        return m.get("valid") is True                   # valid (2026-11-20: checked after serial.csv, it never was)
    if not ser.exists():
        return bool(m.get("algs")) and set(m["algs"]) <= set(m.get("unsupported") or {})
    notes = " ".join(m.get("notes", []))
    # and not declared invalid by the script (R1: rng_stream refused the stream; 2026-11-18, run 9 counted done)
    return "capture exit status 0" in notes and b"#end," in ser.read_bytes() and m.get("valid", True) is not False


def no_retry(seg: Path, p: dict[str, Any]) -> str | None:
    """Why a finished E1/R1 segment must not be retried with the same image, or None (the decision of 2026-11-18
    22:55Z): it ended on the capture timeout (a hang repeats: r1_main's Stop runs used three 1 h timeouts each), or,
    for R1, the script declared it invalid (a stream that lost characters is not retried: stop and post)."""
    man = seg / "manifest.json"
    if not man.exists():
        return None
    m = json.loads(man.read_text())
    notes = " ".join(m.get("notes", []))
    if "capture exit status 2" in notes:
        return "it ended on the capture timeout"
    if p["experiment"] in ("r1", "v1", "t1") and m.get("valid") is False:
        return f"the script declared it invalid ({m.get('valid_reason', '')})"
    return None


# ---------------------------------------------------------------- devices --

def devices_present(board: dict[str, Any], ground: str = "laptop", ftdi: bool = True) -> list[str]:
    """by-id names of the board's devices that are missing here (on a remote ground the FTDI is there,
    checked by orchestrator.ground_check; with ftdi=False the run does not use it: a UART=vcp E1 run, or an ST
    board's clock check, which reads the VCP; 2026-11-06, L552 #1 on vcp while FTDI #1 is on the Pi)."""
    return [n for k, n in board.get("by_id", {}).items()
            if not (k == "ftdi" and (ground != "laptop" or not ftdi)) and not (Path("/dev/serial/by-id") / n).exists()]


def wait_devices(board: dict[str, Any], wait_s: float, ground: str = "laptop", ftdi: bool = True) -> bool:
    missing = devices_present(board, ground, ftdi)
    if not missing:
        return True
    log(f"waiting up to {wait_s:.0f} s for {', '.join(missing)} (scripts/windows/usbipd_watch.ps1 re-attaches them)")
    t0 = time.monotonic()
    while time.monotonic() - t0 < wait_s:
        time.sleep(5)
        missing = devices_present(board, ground, ftdi)
        if not missing:
            log(f"devices back after {time.monotonic() - t0:.0f} s; settling 3 s")
            time.sleep(3)
            return True
    log(f"devices still missing after {wait_s:.0f} s: {', '.join(missing)}")
    return False


def client_gap_ms(makefile: Path | None = None) -> int | None:
    """The E2 client's gap between trials (firmware/e2_client/Makefile GAP_MS, E2_GAP_MS in the image), or None."""
    import re
    text = (makefile or ROOT / "firmware" / "e2_client" / "Makefile").read_text()
    m = re.search(r"^GAP_MS\s*\?=\s*(\d+)\s*$", text, re.M)
    return int(m.group(1)) if m else None


def grace_preflight(gap_ms: int | None = None, grace_s: float | None = None, factor: float | None = None) -> str | None:
    """Why no E2 run may start, or None: the ground controller's session grace (orchestrator/e2_servers.py) must be
    well under the client's gap between trials, or a trial's first ClientHello can meet the previous trial's server
    (the late swap of 2026-11-05 to 2026-11-16; the decision of 2026-11-16)."""
    from orchestrator import e2_servers
    gap = client_gap_ms() if gap_ms is None else gap_ms
    grace = e2_servers.SESSION_END_GRACE_S if grace_s is None else grace_s
    k = e2_servers.GRACE_GAP_FACTOR if factor is None else factor
    if gap is None:
        return "the E2 client's GAP_MS is not readable from firmware/e2_client/Makefile"
    if gap / 1000.0 < k * grace:
        return (f"the client's gap between trials ({gap} ms) is not at least {k:g} x the controller's session grace "
                f"({grace * 1000:.0f} ms): a trial could start against the previous trial's server")
    return None


def disk_preflight(camp: cmp.Campaign, indices: list[int], disks: dict[str, Path] | None = None) -> list[str]:
    """Why the runs `indices` must not start for lack of disk, one line per disk ([] = enough everywhere):
    each disk needs DISK_RESERVE_BYTES plus the runs' estimated raw footprint free. A disk that cannot be
    read (a drive not mounted) refuses too: its copies would fail."""
    need = cmp.raw_footprint(camp, indices)["bytes"]
    out = []
    for name, path in (DISKS if disks is None else disks).items():
        try:
            free = shutil.disk_usage(path).free
        except OSError as e:
            out.append(f"{name} ({path}): free space unreadable ({e.strerror})")
            continue
        if free < DISK_RESERVE_BYTES + need:
            out.append(f"{name} ({path}): {free / 1e9:.1f} GB free, needs {(DISK_RESERVE_BYTES + need) / 1e9:.1f} GB "
                       f"(5 GB reserve + {need / 1e9:.2f} GB estimated for {len(indices)} run(s))")
    return out


def storage_report(*args, **kwargs) -> tuple[list[str], list[str]]:
    """(report lines, warnings) on the lab's storage (orchestrator/lab_storage.py); ([], []) without that module.
    Nothing here refuses a run: disk_preflight decides."""
    return _LAB.storage_report(*args, **kwargs) if _LAB else ([], [])


def lock_holder(lock: Path | None = None) -> dict[str, Any] | None:
    """The live runner holding the lock (default LOCK), or None (orchestrator/rig_lock.py)."""
    lk = LOCK if lock is None else lock
    return rig_lock.holder(lk) if rig_lock is not None else _plain_holder(lk)


def kill_stale() -> None:
    """Processes of an earlier, killed runner (emulator, servers, PPK2 hold) would hold the ports.

    Only processes working in this checkout (cwd at or below ROOT) are
    stopped: another checkout's runner or test suite (a worktree, a CI
    clone) must not stop this one's live segment, nor this one stop its.
    Nothing is stopped while another live process holds this runner's lock
    or the rig's (~/.pqc_testbed/rig.lock, when PQC_RUN_LOCK points elsewhere): its
    segment is not stale.
    """
    me = os.getpid()
    for lock in dict.fromkeys((LOCK, RIG_LOCK)):
        holder = lock_holder(lock)
        if holder is not None and holder.get("pid") != me:
            log(f"kill_stale: {lock.name if lock != RIG_LOCK else str(RIG_LOCK)} is held by pid {holder.get('pid')} "
                f"(campaign {holder.get('campaign')}); stopping nothing")
            return
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit() or int(proc.name) == me:
            continue
        try:
            argv = [a.decode(errors="replace") for a in (proc / "cmdline").read_bytes().split(b"\0") if a]
            cwd = Path(os.readlink(proc / "cwd"))
        except OSError:
            continue
        if not cwd.is_relative_to(ROOT) or not any(stale_match(argv, rule) for rule in STALE):
            continue
        log(f"stopping a stale process from an interrupted run: {proc.name} {' '.join(argv)[:100]}")
        try:
            os.kill(int(proc.name), signal.SIGTERM)
        except ProcessLookupError:
            pass
    time.sleep(1.0)


# ------------------------------------------------------------------ build --

# the linker messages scripts/e1_harness.sh records as an unsupported image (its FIT grep)
NO_FIT = re.compile(r"not enough RAM.*|region .FLASH. overflowed by [0-9]+ bytes")


def build_image(p: dict[str, Any], first_trial: int) -> tuple[str, str]:
    """(ELF path, SHA-256) of the run's image; builds it (make is incremental)."""
    if p["experiment"] == "e2":
        args = exp_e2.make_args(p, first_trial)
    elif p["experiment"] == "r1":  # the same make arguments as scripts/e1_harness.sh rng
        args = exp_r1.make_args(p)
    else:
        reg = load_registry()
        args = exp_e1.make_args(p) + impl_args(p, reg)[0]
    env = {**os.environ, "PATH": f"/opt/arm-gnu-toolchain-13.3.rel1/bin:{os.environ['PATH']}"}
    r = subprocess.run(args, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env=env)
    if r.returncode:
        sys.stderr.write(r.stderr)
        fit = NO_FIT.search(r.stderr) if p["experiment"] == "e1" else None
        if fit is None:
            raise subprocess.CalledProcessError(r.returncode, args, stderr=r.stderr)
        # the image does not fit the board: scripts/e1_harness.sh records it as unsupported, so the run goes ahead
        log(f"image does not fit (linker: {fit.group(0)}); e1_harness records it as unsupported")
        elf = subprocess.run(args + ["elf-path"], cwd=ROOT, check=True, capture_output=True, text=True,
                             env=env).stdout.strip()
        return elf, "unsupported"
    elf = subprocess.run(args + ["elf-path"], cwd=ROOT, check=True, capture_output=True, text=True,
                         env=env).stdout.strip()
    # Provenance guard (2026-11-01): an image not built at this checkout's commit is never flashed.
    why = provenance.check(Path(elf))
    if why:
        raise RuntimeError(f"provenance: refused: {why}")
    sha = subprocess.run(["sha256sum", elf], capture_output=True, text=True, check=True).stdout.split()[0]
    return elf, sha


def ensure_clockcheck(board: str, clock: str, host: bool, usb: dict[str, str] | None = None) -> None:
    if host:
        return
    fw = git("rev-parse", "--short=12", "HEAD")
    if list((ROOT / "data" / "raw" / "e1" / board / "clockcheck").glob(f"*_{clock}_fw{fw}/clockcheck.json")):
        return
    log(f"clock check {board} {clock} at fw {fw}")
    rc = subprocess.run(["bash", "scripts/e1_harness.sh", "clockcheck", board], cwd=ROOT,
                        env={**os.environ, **(usb or {}), "CLOCK": clock}).returncode
    if rc == 5:
        raise ClockCheckRejected(f"clock check {board} {clock} at fw {fw} rejected: every attempt's fit residual "
                                 "was over the limit (clockcheck_rejected.json); the campaign does not start")
    if rc:
        raise subprocess.CalledProcessError(rc, "scripts/e1_harness.sh clockcheck")


class ClockCheckRejected(RuntimeError):
    """No accepted clock check at this fw (orchestrator.clockcheck exit 5)."""


# ------------------------------------------------------------ one segment --

def usb_env(board: dict[str, Any]) -> dict[str, str]:
    """STLINK_SERIAL, FTDI_SERIAL and PROBE_SERIAL (JLINK_SERIAL for a J-Link board) from the board's registry entry, so the scripts
    pick that board's devices when several are attached."""
    usb, env = board.get("usb", {}), {}
    if usb.get("stlink", {}).get("serial"):
        env["STLINK_SERIAL"] = usb["stlink"]["serial"]
    if usb.get("ftdi", {}).get("serial"):
        env["FTDI_SERIAL"] = usb["ftdi"]["serial"]
    if usb.get("probe", {}).get("serial"):  # the Pico 2's Debug Probe (scripts/e1_harness.sh PROBE_SERIAL)
        # the nRF54L15 DK's J-Link OB (registry flash.method jlink, 2026-11-13): JLINK_SERIAL, nrfutil's --serial-number
        key = "JLINK_SERIAL" if board.get("flash", {}).get("method") == "jlink" else "PROBE_SERIAL"
        env[key] = usb["probe"]["serial"]
    return env


# scripts/e1_harness.sh's exit status when orchestrator.provenance refused the image before flashing it (as capture.flash's
# returncode 97); the runner stops the campaign on it
PROVENANCE_REFUSED = 97


def script_env(p: dict[str, Any], board: dict[str, Any], out: Path, first_trial: int, info: dict) -> dict[str, str]:
    env = {**os.environ, "OUT_DIR": str(out.relative_to(ROOT)), "CAMPAIGN_JSON": json.dumps(info, sort_keys=True),
           "SEED": str(p["seed"])}
    env.update(usb_env(board))
    if p["experiment"] == "e2":
        exp_e2.script_env(p, first_trial, env)
    elif p["experiment"] == "r1":  # scripts/e1_harness.sh rng (its make arguments: build_image's r1 branch)
        exp_r1.script_env(p, board, env, r1_timeout(p))
    elif p["experiment"] in ("v1", "t1"):  # orchestrator/v1_run.py, t1.py take their parameters as arguments
        for k in ("IDLE_MS", "RNG_TRIGGER_OPS", "ALGS", "ITERATIONS"):
            env.pop(k, None)
    else:
        exp_e1.script_env(p, board, env, e1_timeout(p))
    return env


E1_TIMEOUT_S = 7200  # scripts/e1_harness.sh's own default capture timeout


def r1_timeout(p: dict[str, Any]) -> int:
    """Capture timeout of an R1 segment: three times the run's expected duration, at least 5 min (the decision,
    2026-11-18 22:55Z; it was twice the upper estimate plus 10 min, and a fixed 1 h in the script)."""
    return max(R1_TIMEOUT_MIN_S, int(3 * cmp.estimate_run(p)["expected_s"]) + 1)


R1_TIMEOUT_MIN_S = 300


def e1_timeout(p: dict[str, Any]) -> int:
    """Capture timeout of an E1 run: e1_harness.sh's 2 h, or twice the estimator's upper board time when
    that is longer (2026-10-28: one FrodoKEM set, 100 iterations at 20 MHz, can outlast 2 h)."""
    return max(E1_TIMEOUT_S, int(2 * cmp.estimate_run(p, cmp.e1_op_cycles())["upper_s"]) + 1)


def finish_interrupted(seg: Path, p: dict[str, Any], host: bool, info: dict) -> None:
    """A segment with no manifest (board) / no e2.csv (host): recover what it captured."""
    log(f"{seg.name}: interrupted earlier; recovering what it captured")
    if p["experiment"] in ("e1", "r1", "v1", "t1"):  # one capture, no trial resume: marked, and the run is repeated
        (seg / "INTERRUPTED").write_text(f"interrupted; noticed by orchestrator.run at {now()}\n")
        return
    log_file = seg / ("client.log" if host else "vcp.log")
    live = seg / "vcp.live"
    if not host and not log_file.exists() and live.exists():
        live.rename(log_file)  # the bytes captured so far, as received
    if not log_file.exists():
        (seg / "INTERRUPTED").write_text(f"interrupted before any output; noticed at {now()}\n")
        return
    cc = sorted((ROOT / "data" / "raw" / "e1" / p["board"] / "clockcheck").glob(
        f"*_nominal_fw{git('rev-parse', '--short=12', 'HEAD')}/clockcheck.json"))
    hz = "1e9" if host else (str(json.loads(cc[-1].read_text())["measured_hz"]) if cc else "110000000")
    cap = [PY, "-m", "orchestrator.e2_capture", "--log", str(log_file), "--run-dir", str(seg), "--profile",
           p["profile"], "--link-seed", str(p["link_seed"]), "--cookie", p["cookie"], "--clock-hz", hz,
           "--trials", str(p["trials"] - info["first_trial"])]
    # the run's tags, as scripts/e2_run.sh passes them (campaign tags, then its own)
    cap += ["--tags", ";".join(t for t in (p.get("tags") or "", "allow_rto_collapse" if p.get("allow_rto_collapse") else "") if t)]
    if (seg / "server.csv").exists():
        cap += ["--server-log", str(seg / "server.csv")]
    elfs = list(seg.glob("*.elf"))
    if elfs and not host:
        cap += ["--elf", str(elfs[0]), "--map", str(elfs[0].with_suffix(".map"))]
    subprocess.run(cap, cwd=ROOT)
    if host:
        return
    n = len(rows_of(seg))
    man = [PY, "-m", "orchestrator.manifest", "--run-dir", str(seg), "--board", p["board"], "--clock-hz", "110000000",
           "--lib", "wolfssl=libs/wolfssl", "--campaign-json", json.dumps(info, sort_keys=True),
           "--valid", "true", "--valid-reason", f"campaign segment, interrupted: {n} complete trial rows recovered "
           "from vcp.live by orchestrator.run; the run continues in its next segment",
           "--note", f"interrupted segment, finished by orchestrator.run at {now()}"]
    if cc:
        man += ["--clock-check", str(cc[-1])]
    for e in elfs:
        man += ["--image", str(e)]
    subprocess.run(man, cwd=ROOT)


AMBIENT_SOURCES = ("typed", "sensor")


def set_ambient(value: float | None, source: str | None, env: dict | None = None) -> str | None:
    """Export AMBIENT_C and AMBIENT_SOURCE to the scripts (orchestrator/manifest.py records them); the value from
    --ambient-c, else from $AMBIENT_C. None when set, else why the run is refused."""
    env = os.environ if env is None else env
    if value is None and env.get("AMBIENT_C"):
        try:
            value = float(env["AMBIENT_C"])
        except ValueError:
            return f"the AMBIENT_C value {env['AMBIENT_C']!r} is not a number"
    if value is None:
        return ("no ambient temperature: type it at the session's start (--ambient-c 21.5, or the AMBIENT_C variable); every "
                "board run's manifest records it (the decision of 2026-12-02, D3)")
    if not -10.0 <= value <= 50.0:
        return f"ambient {value} C is outside -10..50: a typing error?"
    env["AMBIENT_C"] = f"{value:g}"
    env["AMBIENT_SOURCE"] = source or env.get("AMBIENT_SOURCE") or "typed"
    if env["AMBIENT_SOURCE"] not in AMBIENT_SOURCES:
        return f"the AMBIENT_SOURCE value {env['AMBIENT_SOURCE']!r} is not one of {', '.join(AMBIENT_SOURCES)}"
    return None


def segment_cmd(p: dict[str, Any], seg: Path, host: bool) -> list[str]:
    """The command run_segment runs for a run (also the campaign dump's, orchestrator/campaign_dump.py)."""
    if p["experiment"] == "e2":
        return ["bash", "scripts/e2_run.sh", "host" if host else "board", p["cell"], p["profile"]]
    elif p["experiment"] == "r1":
        return ["bash", "scripts/e1_harness.sh", "rng", p["board"]] + ([p["config"]] if p.get("config") else [])
    elif p["experiment"] == "t1":  # T1 builds its own image: orchestrator/t1.py
        return [PY, "-m", "orchestrator.t1", "--board", p["board"], "--lib", p["lib"], "--alg", p["alg"], "--test",
               p["test"], "--n", str(p["n"]), "--seed", str(p["seed"]), "--clock", p["clock"], "--timeout",
               str(p["timeout_s"]), "--rel-gap", str(p["rel_gap"]), "--out", str(seg.relative_to(ROOT))] + \
              [x for m in p["make_args"] for x in ("--make-arg", m)]
    elif p["experiment"] == "v1":  # V1 builds an image per segment of hangs and crashes: orchestrator/v1_run.py
        return [PY, "-m", "orchestrator.v1_run", "--board", p["board"], "--lib", p["lib"], "--alg", p["alg"],
               "--budget", str(p["budget"]), "--per-test-timeout", str(p["per_test_timeout_s"]), "--clock", p["clock"],
               "--out", str(seg.relative_to(ROOT))] + (["--qual"] if p["qual"] else []) + \
              (["--expand-seeds"] if p.get("expand_seeds") else []) + \
              [x for m in p["make_args"] for x in ("--make-arg", m)]
    return ["bash", "scripts/e1_harness.sh", "run", p["board"], p["lib"]] + impl_args(p, load_registry())[1]


def run_segment(p: dict[str, Any], board: dict[str, Any], seg: Path, first_trial: int, info: dict,
                host: bool) -> int:
    seg.parent.mkdir(parents=True, exist_ok=True)
    env = script_env(p, board, seg, first_trial, info)
    cmd = segment_cmd(p, seg, host)
    log(f"{seg.name}: {' '.join(cmd)} (FIRST_TRIAL={first_trial})")
    logf = (ROOT / "runs" / "campaigns" / f"{info['campaign']}.log")
    logf.parent.mkdir(parents=True, exist_ok=True)
    with logf.open("a") as fh:
        fh.write(f"\n==== {now()} {seg.name} {' '.join(cmd)}\n")
        fh.flush()
        r = subprocess.run(cmd, cwd=ROOT, env=env, stdout=fh, stderr=subprocess.STDOUT)
    return r.returncode


# ------------------------------------------------------------------- main --

def select(indices: str | None, start: int | None, n: int) -> list[int]:
    if indices:
        out: list[int] = []
        for part in indices.split(","):
            a, _, b = part.partition("-")
            out += list(range(int(a), int(b) + 1)) if b else [int(a)]
        return sorted(set(i for i in out if 0 <= i < n))
    return list(range(start or 0, n))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("campaign", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="print the runs, their state and the estimate; run nothing")
    ap.add_argument("--only", help="run indices, e.g. 0,3-5")
    ap.add_argument("--from", dest="start", type=int, help="first run index")
    ap.add_argument("--host", action="store_true", help="E2 runs on the host (scripts/e2_run.sh host), not data")
    ap.add_argument("--device-wait", type=float, default=1800.0, help="seconds to wait for missing USB devices")
    ap.add_argument("--retries", type=int, default=2, help="failed segments allowed per run (devices present)")
    ap.add_argument("--new", action="store_true", help="start over at this commit (old state kept aside)")
    ap.add_argument("--ambient-c", type=float, default=None,
                    help="the bench's ambient temperature in degrees C, typed at the session's start (or $AMBIENT_C); a "
                         "board run is refused without it (the decision of 2026-12-02, D3); every manifest records it")
    ap.add_argument("--ambient-source", default=None, choices=AMBIENT_SOURCES,
                    help="how it was read (default typed; sensor once the bench has one)")
    args = ap.parse_args(argv)

    try:
        camp = cmp.load(args.campaign)
    except cmp.CampaignError as e:
        print(f"run: {e}", file=sys.stderr)
        return 2
    commit = cmp.head_commit()
    reg = load_registry()
    picked = select(args.only, args.start, len(camp.runs))
    if args.dry_run:
        state_path = ROOT / "campaigns" / f"{camp.name}.state.json"
        st = json.loads(state_path.read_text()) if state_path.exists() else {"runs": {}, "commit": commit}
        est = cmp.estimate(camp)
        print(f"campaign {camp.name} at {commit[:7]}; state: {state_path.name if state_path.exists() else 'none'}"
              + (f" (commit {st['commit'][:7]})" if state_path.exists() else ""))
        for i in picked:
            p = camp.runs[i]
            rid = cmp.run_id(camp, commit, i)
            s = st["runs"].get(rid, {}).get("status", "pending")
            print(f"  {rid}  [{s}]  {cmp.describe(p)}  ~{cmp._fmt_s(est['per_run'][i]['expected_s'])}")
        print(f"{len(picked)} of {est['runs']} runs selected; whole campaign ~{cmp._fmt_s(est['expected_s'])} "
              f"expected (upper ~{cmp._fmt_s(est['upper_s'])}); raw footprint of the selected runs "
              f"~{cmp.raw_footprint(camp, picked, est)['bytes'] / 1e9:.2f} GB per disk")
        rep_lines, rep_warn = storage_report()
        for line in rep_lines + [f"WARNING {w}" for w in rep_warn]:
            print(f"storage: {line}")
        return 0
    if camp.draft:  # campaigns/final/ (2026-11-05, the decision): reviewed before any run
        print(f"run: refused: {camp.name} is a draft (draft: true); it is reviewed before any run "
              "(--dry-run plans and estimates it)", file=sys.stderr)
        return 6

    if any(p["experiment"] not in ("e1", "e2", "r1", "v1", "t1") for p in camp.runs):
        print("run: e3/e4 runs are not implemented", file=sys.stderr)
        return 2
    # One ground per campaign file: the FTDI is on one side per session (the project's USB policy rule), so a
    # cross-check of grounds is two run groups (2026-10-30; docs/ground_station.md).
    grounds = sorted({p.get("ground", "laptop") for p in camp.runs})
    if len(grounds) > 1:
        print(f"run: grounds {', '.join(grounds)} in one campaign file: one ground per run group (the FTDI "
              "cannot change sides mid-session)", file=sys.stderr)
        return 2
    ground = grounds[0] if grounds else "laptop"
    if ground != "laptop":
        g = reg.grounds[ground]
        if not g["network"].get("measurement_ok") and not camp.allow_unqualified:
            print(f"run: ground {ground}: measurement_ok is false; "
                  "set allow_unqualified: true to run it anyway (its runs are tagged unqualified)", file=sys.stderr)
            return 2
    if not cmp.commit_is_valid(camp, commit):
        print(f"run: {commit[:7]} is not {camp.valid_from_commit} or a descendant (valid_from_commit)", file=sys.stderr)
        return 2
    if not args.host and git("status", "--porcelain", "--untracked-files=no", "--", ".", ":(exclude)data/processed",
                             ":(exclude)data/run_validity.csv", ":(exclude)data/archive_index.csv"):
        print("run: the working tree has uncommitted changes; a run must be a function of a commit", file=sys.stderr)
        return 2
    if not args.host:  # the ambient temperature, typed at the session's start (D3, 2026-12-02): refused when missing
        why = set_ambient(args.ambient_c, args.ambient_source)
        if why:
            print(f"run: refused: {why}", file=sys.stderr)
            return 2
    bad = sorted({n for i in picked for n in camp.runs[i]["unqualified"]})
    if bad and not camp.allow_unqualified:
        print(f"run: not qualified (docs/ONBOARDING.md; registry qualified: false): {', '.join(bad)}. Qualify "
              "them, or set allow_unqualified: true in the campaign file (its runs are then tagged unqualified)",
              file=sys.stderr)
        return 2
    import fcntl

    LOCK.parent.mkdir(parents=True, exist_ok=True)
    lock = LOCK.open("a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        h = lock_holder() or {}
        print(f"run: {LOCK.relative_to(ROOT) if LOCK.is_relative_to(ROOT) else LOCK} is held by pid {h.get('pid')} (campaign {h.get('campaign')}, since "
              f"{h.get('started_utc')}); one runner per rig", file=sys.stderr)
        return 2
    lock.seek(0)
    lock.truncate()
    lock.write(json.dumps({"pid": os.getpid(), "campaign": camp.name, "started_utc": now(), "checkout": str(ROOT)}) + "\n")
    lock.flush()
    state = State.open(camp, commit, args.new)
    if any(camp.runs[i]["experiment"] in ("e2", "e3", "e4") for i in picked):
        why = grace_preflight()
        if why:
            print(f"run: refused: {why}", file=sys.stderr)
            return 5
    if not args.host:
        todo = [i for i in picked if state.data["runs"].get(cmp.run_id(camp, commit, i), {}).get("status")
                != "done"]
        rep_lines, rep_warn = storage_report()
        for line in rep_lines:
            log(f"storage: {line}")
        for w in rep_warn:
            log(f"storage: WARNING {w}")
        short = disk_preflight(camp, todo)
        if short:
            print("run: refused, not enough free disk:\n  " + "\n  ".join(short), file=sys.stderr)
            return 5
    info0 = {"campaign": camp.name, "commit": commit, "file_sha256": camp.file_sha256, "summarise": camp.summarise,
             "qualified": not camp.allow_unqualified}
    kill_stale()
    for clk in sorted({(p["board"], p.get("clock", "nominal") if p["experiment"] in ("e1", "r1", "v1", "t1") else "nominal")
                       for i, p in enumerate(camp.runs) if i in picked}):
        cb = reg.boards[clk[0]]  # an ST board's clock check reads the VCP; the Pico's reads the FTDI
        # the clock check reads the board's data link: the FTDI only for a board whose link it is (not with an ST-LINK
        # VCP, not with the Pico's link on the Debug Probe's UART: data_port probe, 2026-11-23)
        if not args.host and not wait_devices(cb, args.device_wait, ground,
                                              ftdi="stlink" not in cb.get("usb", {}) and cb.get("data_port", "ftdi") != "probe"):
            return 3
        try:
            ensure_clockcheck(clk[0], clk[1], args.host, usb_env(reg.boards[clk[0]]))
        except ClockCheckRejected as e:
            log(str(e))
            return 4

    failed = 0
    for i in picked:
        p = camp.runs[i]
        if args.host and p["experiment"] != "e2":
            log(f"{cmp.run_id(camp, commit, i)}: skipped in --host mode ({p['experiment'].upper()} needs the board)")
            continue
        rid = cmp.run_id(camp, commit, i)
        rs = state.run(rid)
        board = reg.boards[p["board"]]
        base = base_dir(p, args.host, camp.name)
        while True:
            segs = segments(base, rid)
            for seg in segs:  # finish segments a dead runner left behind
                closed = (seg / "e2.csv").exists() if args.host else (seg / "manifest.json").exists()
                if not closed and not (seg / "INTERRUPTED").exists():
                    first = int(json.loads((seg / "segment.json").read_text())["first_trial"]) \
                        if (seg / "segment.json").exists() else 0
                    finish_interrupted(seg, p, args.host, {**info0, "run_id": rid, "segment": seg.name,
                                                           "first_trial": first})
            if p["experiment"] == "e2":
                done = set().union(*(rows_of(s) for s in segs)) if segs else set()
                todo = [t for t in range(p["trials"]) if t not in done]
                rs["trials_done"] = sorted(done)
                if not todo:
                    rs["status"] = "done"
                    break
                first = todo[0]
            else:
                if any(e1_done(s) for s in segs):
                    rs["status"] = "done"
                    break
                why = next((w for w in (no_retry(s, p) for s in segs) if w), None)
                if why:
                    log(f"{rid}: not retried: {why}")
                    rs["status"] = "failed"
                    rs["segments"] = [s.name for s in segs]
                    failed += 1
                    state.save()
                    break
                first = 0
            rs["status"] = "partial" if segs else "running"
            rs["segments"] = [s.name for s in segs]
            state.save()
            cap_s = p["run_cap_h"] * 3600 if p.get("run_cap_h") else None
            if cap_s is not None and rs.get("elapsed_s", 0.0) >= cap_s - CAP_SLACK_S:
                log(f"{rid}: time cap {p['run_cap_h']:g} h used ({rs['elapsed_s'] / 3600:.2f} h); "
                    f"{len(rs.get('trials_done', []))} of {p['trials']} trials kept")
                rs["status"] = "capped"
                break
            if rs["failures"] > args.retries:
                log(f"{rid}: {rs['failures']} failed segments; giving up on this run")
                rs["status"] = "failed"
                failed += 1
                break
            uses_ftdi = (p["experiment"] not in ("e1", "r1", "v1", "t1") or (p.get("uart") or board.get("e1_uart")) == "ftdi") \
                and board.get("data_port", "ftdi") != "probe"  # the Pico's link on the Debug Probe's UART (2026-11-22)
            if not args.host and not wait_devices(board, args.device_wait, ground, ftdi=uses_ftdi):
                state.save()
                return 3
            key = f"{p['image_key']}-from{first}" if p["experiment"] == "e2" else p.get("image_key", "")
            if args.host:  # the host client (make -C firmware/e2_client host), no board image
                key = "host"
                state.data["images"].setdefault(key, {"elf": f"build/e2_client/host{'-thr' if p['throttle'] == 'on' else ''}/e2_client_host_slip",
                                                      "sha256": "host"})
            if p["experiment"] in ("v1", "t1"):  # V1/T1 build their own images (orchestrator/v1_run.py, t1.py;
                key = f"{p['experiment']}-own"   # each checked against HEAD by capture.flash; hashed in the manifest)
                state.data["images"].setdefault(key, {"elf": "built by the run (its manifest)", "sha256": "per run"})
            if key not in state.data["images"]:
                elf, sha = build_image(p, first)
                state.data["images"][key] = {"elf": str(Path(elf).relative_to(ROOT)), "sha256": sha}
                log(f"image {key}: {Path(elf).relative_to(ROOT)} sha256 {sha[:12]}")
            seg = base / f"{rid}-s{len(segs):02d}"
            info = {**info0, "run_id": rid, "segment": seg.name, "first_trial": first, "index": i,
                    "image_sha256": state.data["images"][key]["sha256"]}
            seg.mkdir(parents=True)
            (seg / "segment.json").write_text(json.dumps(info, indent=1, sort_keys=True) + "\n")
            state.save()
            if cap_s is not None:
                os.environ["RUN_CAP_S"] = str(int(cap_s - rs.get("elapsed_s", 0.0)))
            t_seg = time.monotonic()
            try:
                rc = run_segment(p, board, seg, first, info, args.host)
            finally:
                os.environ.pop("RUN_CAP_S", None)
            rs["elapsed_s"] = rs.get("elapsed_s", 0.0) + time.monotonic() - t_seg
            state.save()
            kill_stale()
            if rc == PROVENANCE_REFUSED:  # the script refused the image before flashing it: retrying cannot help
                log(f"{seg.name}: REFUSED: the image is not the one the runner built (exit {rc}); stopping the campaign")
                rs["status"] = "failed"
                state.save()
                return 7
            if rc != 0:
                # the same devices wait_devices required (2026-11-08: without the ground, a pi4b run's FTDI read as
                # missing here, so its failures were never counted and the runner retried without end)
                gone = devices_present(board, ground, ftdi=uses_ftdi) if not args.host else []
                capped = cap_s is not None and rs["elapsed_s"] >= cap_s - CAP_SLACK_S
                log(f"{seg.name}: exit {rc}" + (f"; devices missing: {', '.join(gone)}" if gone else "")
                    + ("; stopped by the time cap" if capped else ""))
                if not gone and not capped:
                    rs["failures"] += 1
            elif p["experiment"] in ("v1", "t1") and not e1_done(seg):
                # exit 0 but not done is a failed segment too (2026-11-20: v1_qual looped 20 segments on the L4R5,
                # never counted, while e1_done missed V1's manifest)
                log(f"{seg.name}: exit 0 but not done (manifest missing or not valid)")
                rs["failures"] += 1
            man = seg / "manifest.json"
            if man.exists() and not args.host and p["experiment"] not in ("v1", "t1"):  # V1: an image per segment, each checked
                got = json.loads(man.read_text()).get("images", {})               # against HEAD by capture.flash
                if got and state.data["images"][key]["sha256"] not in got.values():
                    # the provenance rule broken: the image flashed is not the one built (the decision of 2026-11-18
                    # 12:00Z item 1: refuse, not warn); the segment stays as captured, the campaign stops
                    log(f"{seg.name}: REFUSED: the flashed image differs from the one the runner built; "
                        "stopping the campaign")
                    rs["status"] = "failed"
                    state.save()
                    return 7
        rs["segments"] = [s.name for s in segments(base, rid)]
        state.save()
        log(f"{rid}: {rs['status']} ({len(rs['segments'])} segment(s))")
        if not args.host:  # results index and the summaries derived from it (data/processed, ignored by the dirty checks)
            r = subprocess.run([PY, "-m", "orchestrator.index", "--summaries"], cwd=ROOT, capture_output=True, text=True)
            log("index: " + (r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip()
                              else f"FAILED ({r.returncode}): {r.stderr.strip()[-300:]}"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
