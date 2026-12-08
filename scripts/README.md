# ytdl-sub management scripts

Command-line toolkit for managing YouTube subscriptions archived to Plex via
`ytdl-sub`, running on the Synology NAS (`synnas.local`).
Everything here runs from this laptop over SSH.
Nothing needs to be installed on the NAS beyond what's already deployed.

## Prerequisites

- SSH key loaded: `ssh-add ~/.ssh/id_ed25519` (once per laptop login session).
- This laptop's key authorized on the NAS, once per laptop or key: `ssh-copy-id -i ~/.ssh/id_ed25519.pub admin-synnas@synnas.local` (asks for the NAS password once).
- PyYAML installed for `python3`: `uv pip install --python "$(pyenv which python3)" pyyaml` (already done on this machine).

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

Season `0` is the place for extras.

By default episodes are numbered by their position in the playlist.
If the playlist is not in watch order, number them by upload date instead by adding this line to the show in `subscriptions.yaml`:

```
tv_show_collection_episode_ordering: upload-year-month-day
```

### `sync`

Syncs now, with no password.
The command leaves a request file on the NAS, and `refresh.sh` there picks it up within 30 minutes.
It prints the run's log when the run ends.
It needs the DSM task described in "How `sync` runs" below.

```
python3 ytdl_manage.py sync             # real run
python3 ytdl_manage.py sync --dry-run   # preview only, no downloads or writes
```

Without that task, a refresh needs the NAS password:

```
ssh -t admin-synnas@synnas.local 'sudo /volume1/docker/ytdl-sub/run.sh'
```

## Video format (1080p)

"1080p" here means H.264 video and AAC audio at the best height up to 1080p, in an mp4 container.
The prebuilt `Max 1080p` preset only caps the height, so on its own ytdl-sub picks AV1 or VP9, and an AV1 file did not play.
The H.264 rule is the `format` line under `ytdl_options` in `config.yaml` on the NAS, one per preset.
A video that has no H.264 above 720p downloads at the best H.264 it has.

The rule only applies to new downloads.
To convert videos that are already downloaded:

1. Note their video IDs in the show's `.ytdl-sub-<show>-download-archive.json`.
2. Delete their files and remove those IDs from that archive.
3. Run `sync`.

## What happens after you add something

Every `add-*` command edits `subscriptions.yaml` on the NAS directly and prints a confirmation.
You do not need to run `sync` afterward.
Once the DSM task in "How `sync` runs" exists, the NAS syncs once a day at 02:00 and picks up any new or changed subscription then.
Run `sync` yourself only if you want it to happen now instead of waiting.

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

## How `sync` runs

`admin-synnas` has no passwordless `sudo` on this NAS by design, because Docker access is root-equivalent.
A DSM Task Scheduler job does the work instead.
It runs `refresh.sh` as `root` every 30 minutes, and that script syncs when a request file exists, and once a day at the 02:00 check.
Each run overwrites `sync.log` in the config folder on the NAS, which is where a failed run shows up.
Times are the NAS clock, which is set to Eastern time.

One-time setup in DSM: Control Panel, Task Scheduler, Create, Scheduled Task, User-defined script.

- General: any name, User `root`, Enabled.
- Schedule: Daily, First run time `00:00`, Frequency `Every 30 minutes`, Last run time `23:30`.
- Task Settings, Run command: `/volume1/docker/ytdl-sub/refresh.sh`

The script is kept in this repo as `docker/refresh.sh`, and `sh docker/test_refresh.sh` checks its logic.
If `sync` reports no pickup after 35 minutes, that task is missing or disabled.

## File locations reference

| What                        | Where                                                      |
| --------------------------- | ---------------------------------------------------------- |
| This toolkit                | `~/create/ytdl_manage/scripts/`                            |
| Config (presets)            | NAS: `/volume1/docker/ytdl-sub/config/config.yaml`         |
| Subscriptions (what/where)  | NAS: `/volume1/docker/ytdl-sub/config/subscriptions.yaml`  |
| Sync request and log        | NAS: `/volume1/docker/ytdl-sub/config/run-now`, `sync.log` |
| Media library               | NAS: `/volume1/9_Media/aYOUTUBE/`                          |
| Docker run command          | NAS: `/volume1/docker/ytdl-sub/run.sh`                     |
| Scheduled sync script       | NAS: `/volume1/docker/ytdl-sub/refresh.sh`                 |
| Its repo mirror             | `~/create/ytdl_manage/docker/refresh.sh`                   |
| Full session learning guide | `~/create/ytdl_manage/learning_guide.html`                 |

### `allow-low-res`

Stops ytdl-sub from aborting a channel when it meets a low-resolution video (under its throttle check).
Use it for channels with old uploads that only exist in low resolution, such as music playlists.

```
python3 ytdl_manage.py allow-low-res "Musical Treats"
```
