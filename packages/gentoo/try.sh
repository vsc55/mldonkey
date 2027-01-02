#!/bin/sh
# Installs the overlay of a release in a new container of gentoo/stage3, as root:
#   packages/gentoo/try.sh <directory made by tools/release.sh sources>
set -eu

files=$(cd "$1/files" && pwd)
# these ones need permissions that a container doesn't have
export FEATURES="-sandbox -usersandbox -ipc-sandbox -network-sandbox -pid-sandbox getbinpkg"

emerge-webrsync --quiet
mkdir -p /var/db/repos /var/cache/distfiles /etc/portage/repos.conf /etc/portage/package.accept_keywords \
  /etc/portage/package.use /etc/portage/package.mask
tar -xjf "$files"/mldonkey-*-gentoo-overlay.tar.bz2 -C /var/db/repos
overlay=$(echo /var/db/repos/mldonkey-*-gentoo-overlay)
printf '[mldonkey]\nlocation = %s\n' "$overlay" > /etc/portage/repos.conf/mldonkey.conf
# the release doesn't exist yet
cp "$files"/mldonkey-*[0-9].tar.bz2 /var/cache/distfiles/
echo 'net-p2p/mldonkey::mldonkey ~amd64' > /etc/portage/package.accept_keywords/mldonkey
echo 'net-p2p/mldonkey gd upnp gnutella' > /etc/portage/package.use/mldonkey
echo '>=dev-lang/ocaml-5' > /etc/portage/package.mask/ocaml
emerge --quiet-build --autounmask=y --autounmask-continue=y --jobs=4 net-p2p/mldonkey::mldonkey

version=$(basename "$overlay" | cut -d - -f 2)
MLDONKEY_DIR=$(mktemp -d) mlnet -stdout -v | grep -F "MLNet $version:"
emerge --quiet --unmerge net-p2p/mldonkey
if command -v mlnet; then
  echo "mlnet is still there" >&2
  exit 1
fi
