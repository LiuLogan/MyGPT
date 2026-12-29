set -eu
python3 -m venv /opt/mygpt-reader/env
/opt/mygpt-reader/env/bin/python -m pip install --disable-pip-version-check -q aiohttp==3.14.5