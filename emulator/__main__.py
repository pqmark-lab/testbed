"""Allow ``python -m emulator``."""

import os
import sys
import traceback

from .cli import main

try:
    rc = main()
except Exception:
    # A fatal error (e.g. the serial port vanished: SerialException) must end
    # the process: interpreter shutdown can block on a reader thread or a close
    # of the dead port, and e2_run.sh takes the emulator's exit as the link
    # fault that stops the capture (stage 10b).
    traceback.print_exc()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(3)
sys.exit(rc)
