"""Checks for the sync wait logic. Run with: python3 test_ytdl_manage.py"""
import argparse
import io
import sys
import types
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the repo
sys.path.insert(0, str(Path(__file__).parent))

import ytdl_manage  # noqa: E402


def sync_against(polls, log, dry_run=False):
    """Run cmd_sync with the NAS and the clock replaced.

    polls is what each wait sees, log is what the finished sync left behind.
    Returns the exit code, stdout, stderr, and the request sent to the NAS.
    """
    replies = iter([""] + polls + [log])
    commands = []

    def fake_ssh(cmd):
        commands.append(cmd)
        return next(replies)

    ytdl_manage.ssh_capture = fake_ssh
    ytdl_manage.time = types.SimpleNamespace(sleep=lambda seconds: None)
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            ytdl_manage.cmd_sync(argparse.Namespace(dry_run=dry_run))
        except SystemExit as e:
            return e.code, out.getvalue(), err.getvalue(), commands[0]


code, out, err, request = sync_against(["pending", "", "done"], "start\nexit=0\n")
assert code == 0 and out.endswith("start\nexit=0\n") and err == "", (code, out, err)
assert request == f"rm -f '{ytdl_manage.SYNC_LOG}'; printf '%s' '' > '{ytdl_manage.RUN_NOW}'", request

code, out, err, request = sync_against(["", "done"], "start\nexit=0\n", dry_run=True)
assert code == 0 and "'--dry-run' >" in request, (code, request)

code, out, err, request = sync_against(["", "done"], "start\nboom\nexit=2\n")
assert code == 1 and out.endswith("exit=2\n"), (code, out, err)

code, out, err, request = sync_against(["pending"] * 70, "unused")
assert code == 1 and "No pickup after 35 minutes" in err and "exit=" not in out, (code, out, err)

code, out, err, request = sync_against([""] * 360, "unused")
assert code == 1 and "Still running" in err, (code, out, err)

print("sync wait logic: 5 checks passed")
