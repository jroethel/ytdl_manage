#!/usr/bin/env python3
"""Manage ytdl-sub subscriptions on synnas.local from this laptop."""
import argparse
import datetime
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

HOST = "admin-synnas@synnas.local"
SUBS_PATH = "/volume1/docker/ytdl-sub/config/subscriptions.yaml"
# Written by sync, read by refresh.sh on the NAS
RUN_NOW = "/volume1/docker/ytdl-sub/config/run-now"
SYNC_LOG = "/volume1/docker/ytdl-sub/config/sync.log"


def ssh_capture(remote_cmd: str) -> str:
    result = subprocess.run(["ssh", HOST, remote_cmd], capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr)
        sys.exit(1)
    return result.stdout


def fetch_subs() -> dict:
    raw = ssh_capture(f"cat '{SUBS_PATH}'")
    return yaml.safe_load(raw) or {}


def push_subs(data: dict) -> None:
    ts = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    ssh_capture(f"cp '{SUBS_PATH}' '{SUBS_PATH}.bak.{ts}'")

    text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000)
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
        f.write(text)
        tmp_path = f.name
    try:
        with open(tmp_path, "rb") as fh:
            result = subprocess.run(
                ["ssh", HOST, f"cat > '{SUBS_PATH}'"], stdin=fh
            )
        if result.returncode != 0:
            print("Push failed. Remote file untouched beyond the backup made above.", file=sys.stderr)
            sys.exit(1)
    finally:
        Path(tmp_path).unlink()
    print(f"Updated {SUBS_PATH} on the NAS (backup: {SUBS_PATH}.bak.{ts})")


def remind_sync() -> None:
    print("Picked up automatically on the next scheduled run, or sync now with: ytdl_manage.py sync")


def cmd_add_channel(args) -> None:
    subs = fetch_subs()
    section = subs.setdefault("Channel Subscription", {})
    if args.name in section:
        print(f"'{args.name}' already exists under Channel Subscription.", file=sys.stderr)
        sys.exit(1)
    section[args.name] = args.url
    push_subs(subs)
    print(f"Added channel '{args.name}' -> {args.url}")
    remind_sync()


def cmd_add_recent(args) -> None:
    subs = fetch_subs()
    section = subs.setdefault("Recent Channel", {})
    key = f"~{args.name}"
    if key in section:
        print(f"'{args.name}' already exists under Recent Channel.", file=sys.stderr)
        sys.exit(1)
    section[key] = {"url": args.url, "only_recent_max_files": args.max_files}
    push_subs(subs)
    print(f"Added rolling subscription '{args.name}' (keeps last {args.max_files}) -> {args.url}")
    remind_sync()


def cmd_add_season(args) -> None:
    subs = fetch_subs()
    section = subs.setdefault("Playlist Collection", {})
    show_key = f"~{args.show}"
    show = section.setdefault(show_key, {})
    num = f"{args.season_num:02d}"
    name_key, url_key = f"s{num}_name", f"s{num}_url"
    if name_key in show and not args.force:
        print(
            f"Season {args.season_num} already exists for '{args.show}' "
            f"({show[name_key]}). Use --force to overwrite.",
            file=sys.stderr,
        )
        sys.exit(1)
    show[name_key] = args.season_name
    show[url_key] = args.playlist_url
    push_subs(subs)
    print(f"Added season {args.season_num} ('{args.season_name}') to '{args.show}'")
    remind_sync()


def cmd_allow_low_res(args) -> None:
    subs = fetch_subs()
    section = subs.get("Channel Subscription", {})
    old_key = args.name if args.name in section else f"~{args.name}"
    if old_key not in section:
        print(f"'{args.name}' not found under Channel Subscription.", file=sys.stderr)
        sys.exit(1)
    val = section.pop(old_key)
    url = val["url"] if isinstance(val, dict) else val
    # the "~" prefix makes the keys below override variables, which is where this setting lives
    section[f"~{args.name}"] = {"url": url, "enable_resolution_assert": False}
    push_subs(subs)
    print(f"'{args.name}' will now accept low-resolution videos.")
    remind_sync()


def cmd_list(_args) -> None:
    subs = fetch_subs()
    for preset, entries in subs.items():
        print(f"\n[{preset}]")
        for name, val in entries.items():
            display = name.lstrip("~")
            if isinstance(val, str):
                print(f"  {display}: {val}")
            else:
                print(f"  {display}:")
                if "url" in val:
                    extra = f" (keep last {val['only_recent_max_files']})" if "only_recent_max_files" in val else ""
                    print(f"    {val['url']}{extra}")
                for sk in sorted(k for k in val if k.endswith("_name")):
                    num = sk[1:3]
                    print(f"    S{num} {val[sk]} -> {val.get(f's{num}_url', '')}")


def cmd_sync(args) -> None:
    """Ask the NAS to sync now, no password needed.

    refresh.sh on the NAS does the work. DSM Task Scheduler runs it as root once a minute.
    """
    mode = "--dry-run" if args.dry_run else ""
    ssh_capture(f"rm -f '{SYNC_LOG}'; printf '%s' '{mode}' > '{RUN_NOW}'")
    print("Sync requested, waiting for the NAS (it checks once a minute)...", flush=True)
    sys.exit(wait_for_sync())


def wait_for_sync() -> int:
    """Wait for the requested sync to finish, print its log, and return its exit code."""
    waited = 0
    while True:
        time.sleep(30)
        waited += 30
        # refresh.sh removes the request when it starts and writes the log when it ends.
        # It checks for a request every 30 minutes, so allow 35 before calling it missing.
        state = ssh_capture(f"[ -f '{SYNC_LOG}' ] && echo done; [ -f '{RUN_NOW}' ] && echo pending; true").split()
        # shortcut: a request made while a sync is already running reports that earlier run
        if "done" in state:
            break
        if "pending" in state and waited >= 35 * 60:
            message = "No pickup after 35 minutes: the DSM task running refresh.sh is missing or disabled."
            print(message, file=sys.stderr)
            return 1
        if waited >= 10800:
            message = "Still running after 3 hours. The log will be in sync.log on the NAS when it ends."
            print(message, file=sys.stderr)
            return 1
    log = ssh_capture(f"cat '{SYNC_LOG}'")
    print(log, end="")
    return 0 if log.rstrip().endswith("exit=0") else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage ytdl-sub subscriptions on synnas.local")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("add-channel", help="Subscribe to an entire channel (all uploads)")
    p.add_argument("name")
    p.add_argument("url")
    p.set_defaults(func=cmd_add_channel)

    p = sub.add_parser("add-recent", help="Subscribe to only the last N videos of a channel (rolling window)")
    p.add_argument("name")
    p.add_argument("url")
    p.add_argument("max_files", type=int)
    p.set_defaults(func=cmd_add_recent)

    p = sub.add_parser("add-season", help="Add or update a playlist-as-season for a show")
    p.add_argument("show")
    p.add_argument("season_num", type=int)
    p.add_argument("season_name")
    p.add_argument("playlist_url")
    p.add_argument("--force", action="store_true", help="Overwrite an existing season number")
    p.set_defaults(func=cmd_add_season)

    p = sub.add_parser("allow-low-res", help="Stop the low-resolution (throttle) check from aborting a channel")
    p.add_argument("name")
    p.set_defaults(func=cmd_allow_low_res)

    p = sub.add_parser("list", help="Show current subscriptions")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("sync", help="Sync now, no password (needs the DSM task that runs refresh.sh)")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_sync)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
