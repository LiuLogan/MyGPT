#!/bin/bash
# Install an API-only Linux worker behind the existing Lab browser binding.
set -euo pipefail
: "${LAB_SOCKET:?set the verified Linux Codex Unix socket}"
: "${CODEX_HOME:?set the Linux Codex home}"
: "${LINUX_HOME:?set the Linux workspace home}"
: "${LAB_HOST:?set the existing Lab host}"
test -S "$LAB_SOCKET"
test -d "$LINUX_HOME"
test -f "$CODEX_HOME/thread_history_1.sqlite"
test "$(stat -c '%U:%a' "$LAB_SOCKET")" = codexrelay:600
cd "$(dirname "$0")"
dest=/opt/codex-linux-lab
install -d -m755 "$dest"
install -m644 header.py quota.py history.py desktop_turn.py relay_files.py reader.py catalog.json "$dest/"
cmp binding.py /opt/codex-relay/binding.py || diff --strip-trailing-cr -q binding.py /opt/codex-relay/binding.py
install -m644 /opt/codex-relay/binding.py "$dest/"
systemd-run --unit=codex-linux-lab --collect --uid=codexrelay --working-directory="$dest" \
  --setenv="HOME=$LINUX_HOME" --setenv="CODEX_HOME=$CODEX_HOME" --setenv="LAB_SOCKET=$LAB_SOCKET" \
  --property=NoNewPrivileges=yes --property=UMask=0077 \
  /opt/codex-relay/env/bin/python -B -u "$dest/quota.py" "$LAB_HOST" 19469 --linux-api
