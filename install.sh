set -eu
cd "$(dirname "$0")"
id codexrelay >/dev/null 2>&1 || useradd --system --home /var/lib/codex-relay --shell /usr/sbin/nologin codexrelay
install -d -m700 -o codexrelay -g "$(id -gn codexrelay)" /var/lib/codex-relay
install -d /opt/codex-relay
install -m644 binding.py header.py live.html catalog.json /opt/codex-relay/
python3 -m venv /opt/codex-relay/env
/opt/codex-relay/env/bin/python -m pip install --disable-pip-version-check -q aiohttp==3.14.5