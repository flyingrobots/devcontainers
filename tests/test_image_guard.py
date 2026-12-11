"""Cancellation keeps the guard alive until its shell and child exit."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest


class ImageGuard(unittest.TestCase):
    def test_worker_terminates_its_process_group_on_sigterm(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "operation"
            script.write_text('sleep 60 &\nchild=$!\ntrap \'wait "$child"; exit 0\' TERM\necho "$child" > "$1"\nwait "$child"\n')
            ready = root / "ready"
            worker = Path(__file__).resolve().parents[1] / "libexec/guard-image"
            env = dict(os.environ, DEVCONTAINERS_GUARD_EVENTS=str(root / "events"),
                       DEVCONTAINERS_CANCEL_FILE=str(root / "cancelled"))
            with subprocess.Popen([sys.executable, str(worker), "worker", str(script), str(ready)], env=env) as process:
                try:
                    end = time.monotonic() + 10
                    while not ready.exists() and time.monotonic() < end:
                        time.sleep(0.05)
                    self.assertTrue(ready.is_file())
                    process.send_signal(signal.SIGTERM)
                    self.assertEqual(process.wait(timeout=10), 130)
                    with self.assertRaises(ProcessLookupError):
                        os.kill(int(ready.read_text()), 0)
                finally:
                    if process.poll() is None:
                        process.terminate()
