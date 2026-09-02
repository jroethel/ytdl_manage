#!/usr/bin/env python3
"""Manage ytdl-sub subscriptions on synnas.local from this laptop."""
import argparse
import datetime
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

HOST = "admin-synnas@synnas.local"
SUBS_PATH = "/volume1/docker/ytdl-sub/config/subscriptions.yaml"
DOCKER_CMD = (
    "/usr/local/bin/docker run --rm "
    "-v /volume1/docker/ytdl-sub/config:/config "
    "-v /volume1/9_Media/aYOUTUBE:/tv_shows "
    "ghcr.io/jmbannon/ytdl-sub:latest ytdl-sub sub"
)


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
    flag = " --dry-run" if args.dry_run else ""
    subprocess.run(["ssh", "-t", HOST, f"sudo {DOCKER_CMD}{flag}"])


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

    p = sub.add_parser("list", help="Show current subscriptions")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("sync", help="Trigger a sync run now (prompts for the NAS sudo password)")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_sync)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
