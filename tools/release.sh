#!/bin/sh
# Makes and tries the files of a release of GitHub: see docs/developers/Release.md
#
# All of them get the same directory, and use the last commit of the repository:
#
#   tools/release.sh sources <directory> [<tag>]
#       the sources, the overlay for Gentoo, and the notes. With <tag>, it must be the one of the version in
#       config/configure.in, and CHANGES.md must have the date of that version
#   tools/release.sh build <directory>
#       in a new container of Debian or Ubuntu, as root: installs what is needed, builds mlnet, runs the tests, and
#       makes the package for that system and its processor
#   tools/release.sh try <directory>
#       in another new one, as root: installs the package, uses it, and removes it
#   tools/release.sh sums <directory>
#       the last one: SHA256SUMS
set -eu

# who publishes it, for the ebuild of Gentoo
REPOSITORY=${GITHUB_REPOSITORY:-ygrek/mldonkey}

root=$(cd "$(dirname "$0")/.." && pwd)

fail () {
  echo "release.sh: $*" >&2
  exit 1
}

install () {
  apt-get install -y -q --no-install-recommends "$@"
}

number () {
  sed -n "s/^$1=\([0-9][0-9]*\).*/\1/p" "$root/config/configure.in"
}

# sets version and name
read_version () {
  version=$(number MAJOR_VERSION).$(number MINOR_VERSION).$(number SUB_VERSION)
  case $version in
    .*|*..*|*.) fail "no version in config/configure.in" ;;
  esac
  name=mldonkey-$version
}

# sets system, arch and package, the name of the file without .deb
read_system () {
  # shellcheck source=/dev/null
  system=$(. /etc/os-release && echo "$ID-$VERSION_ID")
  arch=$(dpkg --print-architecture)
  package=$name-$system-$arch
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -q
}

# <mlnet>: -v alone writes it in the log
is_version () {
  MLDONKEY_DIR=$(mktemp -d) "$1" -stdout -v | grep -F "MLNet $version:" || fail "$1 doesn't say that it is $version"
}

# the repository can belong to another user
own_repository () {
  git config --global --add safe.directory "$root"
  git config --global --add safe.directory "$root/.git"
}

# the changes of the version: until the title of the next one, that is the line before a -----
changes () {
  awk -v title="$title" '
    /^-----/ { if (inside) exit; if (last == title) { inside = 1; next } }
    inside && shown { print last }
    { if (inside && (shown || $0 != "")) shown = 1; last = $0 }
    END { if (inside && last !~ /^[0-9.-]+ - /) print last }' "$root/CHANGES.md"
}

notes () {
  cat <<END
### Files

| File | For |
| --- | --- |
| \`$name-debian-13-amd64.deb\` | Debian 13 |
| \`$name-ubuntu-26.04-amd64.deb\` | Ubuntu 26.04 |
| \`$name.tar.bz2\` | the sources, for any other system |
| \`$name-gentoo-overlay.tar.bz2\` | an overlay for Gentoo |
| \`SHA256SUMS\` | to check them: \`sha256sum -c --ignore-missing SHA256SUMS\` |

Install a package with \`sudo apt install ./<file>.deb\`: it says how to start the service. The programs have the networks that are built by default, without GTK interface. There is also an image for Docker, \`ghcr.io/$REPOSITORY:$version\`.

END
  # the titles of the parts as titles, and the numbers of the issues with their project
  changes | sed -e 's/^\([A-Z][^.]*[^.:]\)$/### \1/' -e 's/\(^\|[ (,]\)#\([0-9][0-9]*\)/\1ygrek\/mldonkey#\2/g'
}

# an overlay with only this version. The Manifest has the sums of the sources of this release
overlay () {
  tar="$1/files/$name.tar.bz2"
  overlay=$1/$name-gentoo-overlay
  ebuilds=$overlay/net-p2p/mldonkey
  mkdir -p "$ebuilds" "$overlay/metadata" "$overlay/profiles"
  echo mldonkey > "$overlay/profiles/repo_name"
  printf 'masters = gentoo\nthin-manifests = true\nsign-manifests = false\n' > "$overlay/metadata/layout.conf"
  cp -r "$root/packages/gentoo/files" "$root/packages/gentoo/metadata.xml" "$ebuilds/"
  sed "s,@REPOSITORY@,$REPOSITORY," "$root/packages/gentoo/mldonkey.ebuild" > "$ebuilds/$name.ebuild"
  echo "DIST $name.tar.bz2 $(wc -c < "$tar") BLAKE2B $(b2sum < "$tar" | cut -d ' ' -f 1)" \
    "SHA512 $(sha512sum < "$tar" | cut -d ' ' -f 1)" > "$ebuilds/Manifest"
  tar -C "$1" --owner=0 --group=0 -cf - "$name-gentoo-overlay" | bzip2 -9 > "$1/files/$name-gentoo-overlay.tar.bz2"
  rm -r "$overlay"
}

# <directory> [<tag>]
sources () {
  title=$(grep "^$version - " "$root/CHANGES.md" | head -n 1)
  [ -n "$title" ] || fail "CHANGES.md has nothing about $version"
  if [ -n "$2" ]; then
    [ "$2" = "v$version" ] || fail "the tag is $2, but the version is $version"
    echo "$title" | grep -q "^$version - [0-9][0-9][0-9][0-9]/[0-9][0-9]/[0-9][0-9]\$" ||
      fail "CHANGES.md must have the date of the release: $title"
  fi
  mkdir -p "$1/files"
  # the same files as the tag: configure is in git
  git -C "$root" archive --format=tar --prefix="$name/" HEAD | bzip2 -9 > "$1/files/$name.tar.bz2"
  overlay "$1"
  notes > "$1/notes.md"
}

# <directory>: from the directory where it was built
deb () {
  deb=$(mktemp -d)
  # it is the / of the package
  chmod 755 "$deb"
  files=$root/packages/deb
  doc=$deb/usr/share/doc/mldonkey-server
  mkdir -p "$deb/DEBIAN" "$deb/usr/bin" "$deb/usr/lib/systemd/system" "$doc"
  for program in mlnet mld_hash make_torrent get_range; do
    strip -o "$deb/usr/bin/$program" $program
  done
  chmod 755 "$deb"/usr/bin/*
  cp "$files/mldonkey.service" "$deb/usr/lib/systemd/system/"
  cp README.md "$doc/"
  gzip -9n < CHANGES.md > "$doc/changelog.gz"
  {
    echo "MLDonkey, https://github.com/ygrek/mldonkey: GPL version 2, in /usr/share/common-licenses/GPL-2 of Debian."
    echo
    cat Copying.txt
  } > "$doc/copyright"
  for script in postinst prerm postrm; do
    command install -m 755 "$files/$script" "$deb/DEBIAN/$script"
  done

  # the libraries that it uses, with their versions. dpkg-shlibdeps wants a debian/control
  mkdir "$deb/debian"
  echo "Source: mldonkey" > "$deb/debian/control"
  depends=$(cd "$deb" && dpkg-shlibdeps -O usr/bin/* | sed -n 's/^shlibs:Depends=//p')
  rm -r "$deb/debian"
  [ -n "$depends" ] || fail "no libraries for the package"

  cat > "$deb/DEBIAN/control" <<END
Package: mldonkey-server
Version: $version-1~$(echo "$system" | tr -d -)
Architecture: $arch
Maintainer: MLDonkey <https://github.com/$REPOSITORY/issues>
Installed-Size: $(du -sk "$deb/usr" | cut -f 1)
Depends: $depends, adduser
Section: net
Priority: optional
Homepage: https://github.com/ygrek/mldonkey
Description: multi-network peer-to-peer daemon
 mlnet runs in the background and downloads from eDonkey, Kademlia,
 BitTorrent, Direct Connect, Gnutella, Gnutella2, HTTP and FTP. It is
 controlled by telnet, a web interface, or graphical programs that connect to
 it.
END
  (cd "$deb" && find usr -type f -exec md5sum {} +) > "$deb/DEBIAN/md5sums"
  chmod 644 "$deb/DEBIAN/control" "$deb/DEBIAN/md5sums" "$doc"/* "$deb/usr/lib/systemd/system/mldonkey.service"
  mkdir -p "$1/files"
  dpkg-deb --root-owner-group --build "$deb" "$1/files/$package.deb"
  dpkg-deb --info "$1/files/$package.deb"
}

build () {
  read_system
  out=$1
  install build-essential ca-certificates curl bubblewrap dpkg-dev git unzip bzip2 m4 pkg-config opam python3 iproute2 \
    libbz2-dev libcrypto++-dev libgd-dev libminiupnpc-dev libnatpmp-dev zlib1g-dev

  own_repository
  # the sources that people download. Without .git: with it the program says that it is $version.git
  mkdir /build
  git -C "$root" archive HEAD | tar -xf - -C /build
  cd /build

  export OPAMYES=1 OPAMROOTISOK=1 OPAMCOLOR=never
  opam init --bare --disable-sandboxing --no-setup
  # the same one as in workflow.yml
  opam switch create release --formula '"ocaml-base-compiler" {>= "4.14" & < "4.15"}'
  opam install camlp4 num ocamlfind
  opam exec -- ./configure --enable-debug --enable-upnp-natpmp
  # one after the other: -j doesn't work
  opam exec -- make
  opam exec -- make utils

  is_version ./mlnet
  # the machines of GitHub build programs that don't start in all the processors, the containers don't
  if readelf -n mlnet | grep 'x86-64-v[2-9]'; then
    fail "this program doesn't start in all the processors"
  fi

  opam exec -- make check
  python3 tools/e2e/run.py
  # apart: with all the others at the same time they would be too slow
  python3 tools/e2e/run.py gnutella2 g2_two_cores g2_cut saved_hubs

  deb "$out"
}

# waits until the web interface answers, a minute at most
answers () {
  for _ in $(seq 60); do
    if curl -s -u "admin:$1" http://127.0.0.1:4080/ | grep -qi mldonkey; then
      return 0
    fi
    sleep 1
  done
  fail "the web interface doesn't answer"
}

# <directory>: with systemd or without it
try () {
  read_system
  install curl ca-certificates procps
  install "$(cd "$1/files" && pwd)/$package.deb"
  is_version mlnet
  as_user () {
    setpriv --reuid mldonkey --regid mldonkey --clear-groups env MLDONKEY_DIR=/var/lib/mldonkey HOME=/var/lib/mldonkey "$@"
  }
  as_user mlnet -useradd "admin secret" > /dev/null 2>&1

  if [ -d /run/systemd/system ]; then
    if systemctl is-active -q mldonkey; then
      fail "the installation starts the service"
    fi
    systemctl enable --now mldonkey
    answers secret
    systemctl status --no-pager mldonkey
    systemctl restart mldonkey
    answers secret
    systemctl stop mldonkey
    [ "$(systemctl show -p Result --value mldonkey)" = success ] || fail "the service didn't end well"
  else
    (cd /var/lib/mldonkey && as_user mlnet -stdout > /tmp/mlnet.log 2>&1) &
    answers secret
    pkill -TERM -x mlnet
    wait $! || fail "mlnet didn't end well: $(tail -n 5 /tmp/mlnet.log)"
  fi
  [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:4080/)" = 000 ] || fail "it is still running"
  [ -s /var/lib/mldonkey/downloads.ini ] || fail "it didn't save its configuration"

  # the files of the user stay, and nothing else
  installed=$(dpkg -L mldonkey-server)
  apt-get purge -y -q mldonkey-server
  for file in $installed; do
    if [ -f "$file" ]; then
      fail "$file is still there"
    fi
  done
  [ -s /var/lib/mldonkey/downloads.ini ] || fail "the configuration of the user was removed"
  echo "$package.deb: installed, used and removed"
}

sums () {
  (cd "$1/files" && rm -f SHA256SUMS && sha256sum -- * > /tmp/SHA256SUMS && mv /tmp/SHA256SUMS . && cat SHA256SUMS)
}

read_version
case "${1:-} $#" in
  "sources 2"|"sources 3") own_repository; sources "$2" "${3:-}" ;;
  "build 2") build "$2" ;;
  "try 2") try "$2" ;;
  "sums 2") sums "$2" ;;
  *) fail "usage: $0 sources <directory> [<tag>] | build <directory> | try <directory> | sums <directory>" ;;
esac
