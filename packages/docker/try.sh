#!/bin/sh
# Tries an image: packages/docker/try.sh <image>
set -eu

image=$1
name=mldonkey-try-$$

fail () {
  echo "try.sh: $*" >&2
  docker logs --tail 20 "$name" >&2 || true
  exit 1
}

finish () {
  docker rm -f -v "$name" > /dev/null 2>&1 || true
}
trap finish EXIT

# from outside of the container, as a user does: $1 is the password
page () {
  curl -s -o /dev/null -w '%{http_code}' --max-time 5 -u "admin:$1" "http://$address/" || true
}

start () {
  docker run -d --name "$name" -p 127.0.0.1::4080 "$@" "$image" > /dev/null
}

answers () {
  address=$(docker port "$name" 4080/tcp | head -n 1)
  for _ in $(seq 60); do
    [ "$(page secret)" = 200 ] && return 0
    sleep 1
  done
  return 1
}

start -e MLDONKEY_ADMIN_PASSWORD=secret
answers || fail "the web interface doesn't answer"
[ "$(page wrong)" = 401 ] || fail "it accepts a wrong password"
docker stop -t 60 "$name" > /dev/null
[ "$(docker inspect -f '{{.State.ExitCode}}' "$name")" = 0 ] || fail "the core didn't end well"
# the second time it has its configuration
docker start "$name" > /dev/null
answers || fail "the web interface doesn't answer after a restart"
finish

# without a password nobody can use it from outside
start
sleep 15
[ "$(docker inspect -f '{{.State.Running}}' "$name")" = true ] || fail "it doesn't start without a password"
address=$(docker port "$name" 4080/tcp | head -n 1)
[ "$(page '')" != 200 ] || fail "without a password, it can be used from outside"
echo "$image: it works"
