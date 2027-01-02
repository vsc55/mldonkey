#!/bin/sh
# Starts the core. In a new directory, first sets what can't be set from outside of the container: the core only
# accepts connections of its own host, and here that is the container.
set -eu

if [ ! -e "$MLDONKEY_DIR/downloads.ini" ]; then
  if [ -n "${MLDONKEY_ADMIN_PASSWORD:-}" ]; then
    mlnet -useradd "admin $MLDONKEY_ADMIN_PASSWORD" > /dev/null 2>&1
    set -- -allowed_ips "${MLDONKEY_ALLOWED_IPS:-127.0.0.1 172.16.0.0/12 192.168.0.0/16 10.0.0.0/8}" "$@"
  else
    echo "MLDONKEY_ADMIN_PASSWORD is not set: admin has no password, and only this container can connect to the core" >&2
  fi
fi
unset MLDONKEY_ADMIN_PASSWORD
exec mlnet -stdout "$@"
