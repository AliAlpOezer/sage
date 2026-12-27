#!/bin/sh
# Runs on the server as root, started by deploy/deploy.sh once the checkout is in /opt/sage/app.new.
set -eu
umask 022
cd /opt/sage
export HOME=/root UV_CACHE_DIR=/opt/sage/uv-cache UV_PROJECT_ENVIRONMENT=/opt/sage/venv UV_PYTHON_DOWNLOADS=never

[ -x uv/bin/uv ] || { python3 -m venv uv && uv/bin/pip install --quiet uv; }

chmod -R a+rX app.new
rm -rf app.old
[ ! -d app ] || mv app app.old
mv app.new app
(cd app && ../uv/bin/uv sync --frozen --no-dev --quiet --python /usr/bin/python3)

install -m 644 app/deploy/sage.service /etc/systemd/system/sage.service
systemctl daemon-reload
systemctl enable --quiet sage
systemctl restart sage
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    if curl -fs -m 2 http://127.0.0.1:8000/health; then
        echo " sage is up"
        exit 0
    fi
    sleep 1
done
journalctl -u sage -n 20 --no-pager
exit 1
