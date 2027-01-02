#!/bin/sh
# Makes the files of a release of GitHub: see docs/developers/Release.md
#
# In a new container of Ubuntu, as root and with the repository in /src:
#   sh /src/tools/release.sh build <directory> [<tag>]
#       installs what is needed, builds mlnet, runs the tests, and makes the files in <directory>
#   sh /src/tools/release.sh check <directory>
#       installs only what the notes say, and runs the program that people download
#
# With <tag>, it must be the one of the version in config/configure.in, and CHANGES.md must have the date of that
# version.
set -eu

# The program is not built in the machines of GitHub: their compiler and libraries need a processor with
# x86-64-v3, and the program doesn't start in the others.
SYSTEM=ubuntu-26.04
# what the program needs there, for the notes: "check" fails if it is not right
PACKAGES="libcrypto++8t64 libgd3 libminiupnpc21 libnatpmp1t64 libpng16-16t64"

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

# sets version and title, the line of CHANGES.md
read_version () {
  version=$(number MAJOR_VERSION).$(number MINOR_VERSION).$(number SUB_VERSION)
  case $version in
    .*|*..*|*.) fail "no version in config/configure.in" ;;
  esac
  title=$(grep "^$version - " "$root/CHANGES.md" | head -n 1)
  [ -n "$title" ] || fail "CHANGES.md has nothing about $version"
  if [ -n "$1" ]; then
    [ "$1" = "v$version" ] || fail "the tag is $1, but the version is $version"
    echo "$title" | grep -q "^$version - [0-9][0-9][0-9][0-9]/[0-9][0-9]/[0-9][0-9]\$" ||
      fail "CHANGES.md must have the date of the release: $title"
  fi
}

# <mlnet>: -v alone writes it in the log
is_version () {
  MLDONKEY_DIR=$(mktemp -d) "$1" -stdout -v | grep -F "MLNet $version:" || fail "$1 doesn't say that it is $version"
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

* \`$name.tar.bz2\`: the sources
* \`$binary.tar.bz2\`: \`mlnet\` for Ubuntu 26.04 (x86_64), with the networks that are built by default and without GTK interface. It needs \`sudo apt install $PACKAGES\`. For other systems, build the sources
* \`SHA256SUMS\`: to check them, \`sha256sum -c --ignore-missing SHA256SUMS\`

END
  # the titles of the parts as titles, and the numbers of the issues with their project
  changes | sed -e 's/^\([A-Z][^.]*[^.:]\)$/### \1/' -e 's/\(^\|[ (,]\)#\([0-9][0-9]*\)/\1ygrek\/mldonkey#\2/g'
}

# <mlnet> <directory>
files () {
  name=mldonkey-$version
  binary=$name-$SYSTEM-x86_64
  mkdir -p "$2"
  [ ! -e "$2/files" ] || fail "$2/files exists"
  mkdir "$2/files" "$2/$binary"

  # the same files as the tag: configure is in git
  git -C "$root" archive --format=tar --prefix="$name/" HEAD | bzip2 -9 > "$2/files/$name.tar.bz2"

  strip -o "$2/$binary/mlnet" "$1"
  cp "$root/README.md" "$root/CHANGES.md" "$root/Copying.txt" "$2/$binary/"
  tar -C "$2" --owner=0 --group=0 -cf - "$binary" | bzip2 -9 > "$2/files/$binary.tar.bz2"
  rm -r "${2:?}/$binary"

  (cd "$2/files" && sha256sum -- *.tar.bz2 > SHA256SUMS)
  notes > "$2/notes.md"
}

build () {
  # first, to know it at once
  read_version "$2"
  out=$1

  export DEBIAN_FRONTEND=noninteractive
  apt-get update -q
  install build-essential ca-certificates curl bubblewrap git unzip bzip2 m4 pkg-config opam python3 iproute2 \
    libbz2-dev libcrypto++-dev libgd-dev libminiupnpc-dev libnatpmp-dev zlib1g-dev

  # the repository can belong to another user, and it is not touched
  git config --global --add safe.directory "$root"
  git config --global --add safe.directory "$root/.git"
  # the sources that people download. Without .git: with it the program says that it is $version.git
  mkdir /build
  git -C "$root" archive HEAD | tar -xf - -C /build
  cd /build

  export OPAMYES=1 OPAMROOTISOK=1 OPAMCOLOR=never
  opam init --bare --disable-sandboxing --no-setup
  # the same one as in the workflow
  opam switch create release --formula '"ocaml-base-compiler" {>= "4.14" & < "4.15"}'
  opam install camlp4 num ocamlfind
  opam exec -- ./configure --enable-debug --enable-upnp-natpmp
  # one after the other: -j doesn't work
  opam exec -- make
  opam exec -- make utils

  is_version ./mlnet
  if readelf -n mlnet | grep 'x86-64-v[2-9]'; then
    fail "this program doesn't start in all the processors"
  fi

  opam exec -- make check
  python3 tools/e2e/run.py
  # apart: with all the others at the same time they would be too slow
  python3 tools/e2e/run.py gnutella2 g2_two_cores g2_cut saved_hubs

  files mlnet "$out"
}

check () {
  read_version ''
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -q
  # shellcheck disable=SC2086
  install bzip2 $PACKAGES
  (cd "$1/files" && sha256sum -c SHA256SUMS)
  mkdir /try
  tar -xjf "$1/files/mldonkey-$version-$SYSTEM-x86_64.tar.bz2" -C /try
  is_version "/try/mldonkey-$version-$SYSTEM-x86_64/mlnet"
}

case "${1:-} $#" in
  "build 2"|"build 3") build "$2" "${3:-}" ;;
  "check 2") check "$2" ;;
  *) fail "usage: $0 build <directory> [<tag>] | check <directory>" ;;
esac
