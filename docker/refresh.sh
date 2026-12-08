#!/bin/sh
# Run from a DSM Task Scheduler job as root, every 30 minutes.
# Syncs when ytdl_manage.py sync asks for it (the run-now file), and once a day at the 02:00 check.
BASE=/volume1/docker/ytdl-sub/config

ARGS=""
if [ -f "$BASE/run-now" ]; then
	ARGS=$(cat "$BASE/run-now")
	case "$ARGS" in ""|--dry-run) ;; *) ARGS="" ;; esac
else
	# The daily run is the first check after 02:00
	[ "$(date +%H)" = "02" ] && [ -z "$(find "$BASE/.last-sync" -mmin -59 2>/dev/null)" ] || exit 0
fi
# A sync is already running: leave the request for the next check
[ -n "$(/usr/local/bin/docker ps -q -f ancestor=ghcr.io/jmbannon/ytdl-sub:latest)" ] && exit 0

rm -f "$BASE/run-now"
[ -z "$ARGS" ] && touch "$BASE/.last-sync"
{
	echo "start $(date)"
	/volume1/docker/ytdl-sub/run.sh $ARGS
	echo "exit=$?"
} > "$BASE/sync.log.tmp" 2>&1
mv "$BASE/sync.log.tmp" "$BASE/sync.log"
