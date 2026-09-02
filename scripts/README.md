# ytdl-sub management scripts

Command-line toolkit for managing YouTube subscriptions archived to Plex via
`ytdl-sub`, running on the Synology NAS (`synnas.local`).
Everything here runs from this laptop over SSH.
Nothing needs to be installed on the NAS beyond what's already deployed.

## Prerequisites

- SSH key loaded: `ssh-add ~/.ssh/id_ed25519` (once per laptop login session).
- PyYAML installed locally: `pip3 install --user pyyaml` (already done on this machine).

## The three subscription types

| Preset               | Use for                                   | Season/episode naming              |
| -------------------- | ------------------------------------------| ------------------------------------|
| `Channel Subscription`| A whole channel, all uploads              | By upload date (auto)              |
| `Recent Channel`      | A channel, keeping only the last N videos | By upload date (auto), oldest auto-deleted when a new one arrives |
| `Playlist Collection` | One show made of specific playlists, each playlist becomes a named season | You choose the season name and number |

## Commands

All commands live in `ytdl_manage.py`.
Run with `python3 ytdl_manage.py <command> ...` from this directory.

### `list`

Shows every current subscription, read-only, no changes made.

```
python3 ytdl_manage.py list
```

### `add-channel`

Subscribe to an entire channel (every upload, forever).

```
python3 ytdl_manage.py add-channel "Some Channel" "https://www.youtube.com/@SomeChannel"
```

### `add-recent`

Subscribe to only the last N videos of a channel.
When a new video appears, the oldest one already in the library is deleted
automatically to keep the count at N - a rolling queue, no manual pruning
ever needed.

```
python3 ytdl_manage.py add-recent "Some Channel" "https://www.youtube.com/@SomeChannel" 10
```

Keeps the 10 most recent uploads at all times.

### `add-season`

Add (or update) one playlist-as-season entry under a show.
Run it once per season.
If the show doesn't exist yet, it's created automatically on the first call.

```
python3 ytdl_manage.py add-season "Ants Canada" 9 "New Arc Name" "https://www.youtube.com/playlist?list=XXXXXXXX"
```

Re-running with a season number that already exists is refused unless you
pass `--force` (protects against accidentally overwriting a season by typo).

### `sync`

Triggers an actual sync run on the NAS right now, instead of waiting for the
scheduled job.
Prompts for the NAS sudo password every time (there is no passwordless
remote trigger set up - see "Why sync needs a password" below).

```
python3 ytdl_manage.py sync             # real run
python3 ytdl_manage.py sync --dry-run   # preview only, no downloads or writes
```

## What happens after you add something

Every `add-*` command edits `subscriptions.yaml` on the NAS directly and
prints a confirmation.
You do not need to run `sync` afterward - the existing scheduled DSM Task
Scheduler job (see the main learning guide, section 8) picks up any new or
changed subscription automatically on its next run.
Run `sync` yourself only if you want it to happen immediately instead of
waiting for the schedule.

## Safety

Every write backs up the previous `subscriptions.yaml` on the NAS first, as
`subscriptions.yaml.bak.<timestamp>`, before writing the new version.
If something looks wrong after an edit, restore the most recent backup:

```
ssh admin-synnas@synnas.local 'cp /volume1/docker/ytdl-sub/config/subscriptions.yaml.bak.<timestamp> /volume1/docker/ytdl-sub/config/subscriptions.yaml'
```

`add-channel` and `add-recent` refuse to overwrite an existing subscription
of the same name.
`add-season` refuses to overwrite an existing season number unless you pass
`--force`.

## Why `sync` needs a password

`admin-synnas` has no passwordless `sudo` on this NAS by design - Docker
access is root-equivalent, and there's no `visudo` on this DSM version to
safely add a scoped exception.
The scheduled job avoids this entirely by running as `root` directly through
DSM's own Task Scheduler, not through `sudo`.
`ytdl_manage.py sync` is a convenience for immediate, interactive use only;
it is not meant to run unattended.

## File locations reference

| What                        | Where                                                |
| ---------------------------- | ----------------------------------------------------|
| This toolkit                 | `~/create/ytdl_manage/scripts/`                     |
| Config (presets)             | NAS: `/volume1/docker/ytdl-sub/config/config.yaml`  |
| Subscriptions (what/where)   | NAS: `/volume1/docker/ytdl-sub/config/subscriptions.yaml` |
| Media library                | NAS: `/volume1/9_Media/aYOUTUBE/`                   |
| Scheduled run script         | NAS: `/volume1/docker/ytdl-sub/run.sh`              |
| Full session learning guide  | `~/create/ytdl_manage/learning_guide.html`          |
