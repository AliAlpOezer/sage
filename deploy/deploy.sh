#!/bin/sh
# Install or update sage on a server: sh deploy/deploy.sh <ssh host>
#
# Sends this checkout, so what runs there is what was tested here. Settings come from .env;
# only the ones the API needs are sent, over ssh, into a file only root can read.
set -eu
host=${1:?usage: sh deploy/deploy.sh <ssh host>}
cd "$(dirname "$0")/.."

uv run python deploy/server_env.py |
    ssh "$host" 'umask 077 && mkdir -p /etc/sage && cat > /etc/sage/sage.env.new && mv /etc/sage/sage.env.new /etc/sage/sage.env'

COPYFILE_DISABLE=1 tar --no-xattrs --exclude=__pycache__ -czf - pyproject.toml uv.lock README.md src deploy |
    ssh "$host" 'rm -rf /opt/sage/app.new && mkdir -p /opt/sage/app.new && tar -xzf - -C /opt/sage/app.new'

# Run by systemd there: a dropped connection must not stop an install halfway.
ssh "$host" 'systemd-run --quiet --collect --wait --unit=sage-install \
    --property=StandardOutput=truncate:/var/log/sage-install.log --property=StandardError=inherit \
    sh /opt/sage/app.new/deploy/install.sh; status=$?; tail -n 5 /var/log/sage-install.log | cut -c1-200; exit $status' < /dev/null
