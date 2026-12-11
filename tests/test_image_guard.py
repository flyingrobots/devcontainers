"""Cancellation keeps the guard alive until its shell and child exit."""
import os
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest


class ImageGuard(unittest.TestCase):
    def test_cancel_while_waiting_for_workstation_lock_records_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / "git"
            fake.write_text('#!/bin/sh\ntouch "$GUARD_READY"\necho \'{"event":"refused","path":"host/heavy-work"}\' >&2\nexit 1\n')
            fake.chmod(0o755)
            script = root / "operation"
            script.write_text('touch "$1"\n')
            guard = Path(__file__).resolve().parents[1] / "libexec/guard-image"
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"],
                       TMPDIR=str(root), GUARD_READY=str(root / "waiting"), GITHUB_ACTIONS="false")
            with subprocess.Popen([sys.executable, str(guard), "guard", str(script), str(root / "ran")], env=env) as outer:
                deadline = time.monotonic() + 5
                while not (root / "waiting").exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue((root / "waiting").exists())
                outer.terminate()
                self.assertEqual(outer.wait(timeout=5), 130)
            receipt = json.loads(next(root.glob("devcontainers-image-*/receipt.json")).read_text())
            self.assertFalse(receipt["registered"])
            self.assertEqual(receipt["exit_code"], 130)
            self.assertFalse((root / "ran").exists())

    def test_unavailable_git_locks_returns_immediately_without_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / "git"
            fake.write_text('#!/bin/sh\necho missing-command >&2\necho attempt >> "$ATTEMPTS"\nexit 1\n')
            fake.chmod(0o755)
            guard = Path(__file__).resolve().parents[1] / "libexec/guard-image"
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"], TMPDIR=str(root),
                       ATTEMPTS=str(root / "attempts"), GITHUB_ACTIONS="false")
            outcome = subprocess.run([sys.executable, str(guard), "guard", str(root / "operation")],
                                     env=env, timeout=3, capture_output=True)
            self.assertEqual(outcome.returncode, 1)
            self.assertIn(b"missing-command", outcome.stderr)
            self.assertEqual((root / "attempts").read_text().splitlines(), ["attempt"])

    def test_cancel_during_claim_allows_the_holder_to_release_its_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / "git"
            fake.write_text(
                '#!/bin/sh\nset -eu\nmkdir "$KEYS" || exit 1\ntrap \'rmdir "$KEYS"\' EXIT\n'
                'while [ ! -e "$ADMIT" ]; do sleep 0.05; done\n'
                'while [ "$1" != "--" ]; do shift; done; shift; "$@"\n')
            fake.chmod(0o755)
            script = root / "operation"
            script.write_text('touch "$1"\n')
            guard = Path(__file__).resolve().parents[1] / "libexec/guard-image"
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"], TMPDIR=str(root),
                       KEYS=str(root / "keys"), ADMIT=str(root / "admit"), GITHUB_ACTIONS="false")
            command = [sys.executable, str(guard), "guard", str(script), str(root / "ran")]
            with subprocess.Popen(command, env=env) as outer:
                try:
                    deadline = time.monotonic() + 5
                    while not (root / "keys").exists() and time.monotonic() < deadline:
                        time.sleep(0.05)
                    self.assertTrue((root / "keys").exists())
                    outer.terminate()
                    deadline = time.monotonic() + 5
                    while not list(root.glob("devcontainers-image-*/cancelled")) and time.monotonic() < deadline:
                        time.sleep(0.05)
                finally:
                    (root / "admit").touch()
                self.assertEqual(outer.wait(timeout=5), 130)
            self.assertFalse((root / "ran").exists())
            self.assertFalse((root / "keys").exists())
            subprocess.run(command, env=env, check=True, timeout=5)
            self.assertTrue((root / "ran").exists())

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
