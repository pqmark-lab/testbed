# PQC testbed: the raw data (public export)

Made by `python -m orchestrator.release` from the testbed's `data/raw`, never by hand. This directory is that
`data/raw`: a path the testbed or the site's data bundle writes as `data/raw/<path>` (its `run_index`, a manifest's
notes) is `<path>` here. Licence: the data are under
CC BY 4.0 (`LICENSE-DATA`); the testbed's code is Apache-2.0; third-party software and what is not redistributed:
`NOTICE`.

Files left out of this copy (each run directory concerned has `RELEASE_STRIPPED.json`, listing every file removed with
its SHA-256 from the run's `manifest.json`):
- **Images that link wolfSSL** (GPLv3): the firmware images. To rebuild one, check out the testbed at the run's
  commit (`manifest.json`: `campaign.commit`), with its submodules, and run the build in `manifest.json` `commands`;
  the result's SHA-256 should equal the one recorded (the image embeds its commit, so the checkout must match).
- **Images with a build path in their flashed bytes** (62 libcrux images, whose assertion strings carry source paths):
  the firmware images. A rebuild will not reproduce these 62 hashes, because the build directory's path is part of
  the image; the measurements are unaffected, since the path only sits in strings that are never executed.

Every other file is the testbed's own, with private details (paths, host names, addresses, device serials) replaced
by placeholders from the ranges reserved for documentation. `EXPORT_SHA256SUMS.tsv` gives each file's SHA-256 in this
copy and, where the replacement changed it, the original's (the one the run's manifest records). In a firmware image
only debug information changes; its loadable bytes are checked identical.

**The export's hash** is the SHA-256 of the listing `<sha256>  <path>` (two spaces, one line per file, paths relative
to this directory, sorted by path as bytes, `LC_ALL=C`) of every file here, this README and `EXPORT_SHA256SUMS.tsv`
included: `find . -type f | sed 's|^./||' | LC_ALL=C sort | xargs -d '
' sha256sum | sha256sum`.

**The E1 raw captures** (`e1/.../serial.csv` here) are the board's serial output as captured: many begin with rows
printed by the previously flashed image, and a header line can start mid-line after such residue. Parse from the
**last** header line on, skip blank and `#` lines, and drop any row holding a NUL or an undecodable byte (line noise;
the rows carry no checksum), as `orchestrator/e1_summary.py` (`from_header`, `read_rows`) does; parsed from the first
line, the counts come out wrong.
