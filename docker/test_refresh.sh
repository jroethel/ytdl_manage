#!/bin/sh
# Checks for refresh.sh. Run with: sh test_refresh.sh
set -u
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/base" "$T/bin"

# A copy of the real script, pointed at stand-ins for the NAS paths
sed -e "s|/volume1/docker/ytdl-sub/config|$T/base|" \
	-e "s|/usr/local/bin/docker|$T/bin/docker|" \
	-e "s|/volume1/docker/ytdl-sub/run.sh|$T/bin/run.sh|" \
	"$(dirname "$0")/refresh.sh" > "$T/refresh.sh"
printf '#!/bin/sh\necho "ran with: $@"\n' > "$T/bin/run.sh"
printf '#!/bin/sh\necho "$HOUR"\n' > "$T/bin/date"
printf '#!/bin/sh\necho "${RUNNING:-}"\n' > "$T/bin/docker"
chmod +x "$T/bin/run.sh" "$T/bin/date" "$T/bin/docker"

result() {
	# $1 hour, $2 request content or "-", $3 "-" (never synced), "old" or "recent", $4 running container or "-"
	rm -rf "$T/base"
	mkdir "$T/base"
	[ "$2" = "-" ] || printf '%s' "$2" > "$T/base/run-now"
	[ "$3" = "-" ] || touch "$T/base/.last-sync"
	[ "$3" = "old" ] && touch -t 202001010000 "$T/base/.last-sync"
	HOUR=$1 RUNNING=${4%-} PATH="$T/bin:$PATH" sh "$T/refresh.sh"
	if [ -f "$T/base/sync.log" ]; then ran="[$(sed -n 's/^ran with: //p' "$T/base/sync.log")]"; else ran=none; fi
	printf '%s|%s|%s' "$ran" \
		"$([ -f "$T/base/run-now" ] && echo yes || echo no)" \
		"$([ -f "$T/base/.last-sync" ] && echo yes || echo no)"
}

expect() {
	if [ "$2" = "$3" ]; then echo "ok   $1"
	else echo "FAIL $1: expected [$2], got [$3]"; FAILED=1; fi
}

expect "outside 02:00, synced recently, no request: nothing"		"none|no|yes"	"$(result 17 - recent -)"
expect "outside 02:00, never synced, no request: nothing"		"none|no|no"	"$(result 17 - - -)"
expect "02:00 check, last sync a day old: daily run"			"[]|no|yes"	"$(result 02 - old -)"
expect "02:30 check, synced at 02:00: nothing"				"none|no|yes"	"$(result 02 - recent -)"
expect "empty request: real run, request consumed"			"[]|no|yes"	"$(result 17 "" - -)"
expect "dry-run request: preview, does not count as a sync"		"[--dry-run]|no|no"	"$(result 17 --dry-run - -)"
expect "request with anything else in it: real run"			"[]|no|yes"	"$(result 17 bogus - -)"
expect "sync already running: request left for the next check"		"none|yes|no"	"$(result 17 --dry-run - abc123)"

[ "${FAILED:-0}" = 0 ] && echo "refresh.sh: 8 checks passed"
