# Install

The [releases](https://github.com/vsc55/mldonkey/releases) have packages for `amd64`, and the sources. `SHA256SUMS` has the sums of all the files: `sha256sum -c --ignore-missing SHA256SUMS` checks the ones that you downloaded.

| System | How |
| --- | --- |
| Debian 13, Ubuntu 26.04 | [package](#debian-and-ubuntu) |
| Any system with Docker | [image](docker.md) |
| Gentoo | [overlay](#gentoo) |
| Other Linux | [build it](#build-it) |
| Windows, macOS | not tested now |

## Debian and Ubuntu

```sh
sudo apt install ./mldonkey-X.Y.Z-debian-13-amd64.deb      # or ubuntu-26.04
sudo -u mldonkey MLDONKEY_DIR=/var/lib/mldonkey mlnet -useradd "admin <password>"
sudo systemctl enable --now mldonkey
```

- The installation doesn't start the service: `admin` has no password until the second line.
- The configuration and the downloads are in `/var/lib/mldonkey`. They stay there if you remove the package.
- The messages are in the journal: `journalctl -u mldonkey`.
- The package also has `mld_hash`, `make_torrent` and `get_range`.

To update, install the new package. The service restarts if it was running.

## Gentoo

Each release has an overlay, `mldonkey-X.Y.Z-gentoo-overlay.tar.bz2`. Extract it in `/var/db/repos` and add it to `/etc/portage/repos.conf`.

## Build it

It needs OCaml 4.03 or newer, but not OCaml 5, and also camlp4, ocamlfind, m4 and zlib. `num` is for BitTorrent, Crypto++ for the secure identification of eDonkey, and GnuTLS (3.6.3 or newer) for HTTPS. In Debian or Ubuntu, with [opam](https://opam.ocaml.org/):

```sh
sudo apt install build-essential git m4 pkg-config opam \
  zlib1g-dev libbz2-dev libcrypto++-dev libgd-dev libgnutls28-dev libminiupnpc-dev libnatpmp-dev
opam init --bare
opam switch create mldonkey 4.14.2
eval $(opam env --switch mldonkey --set-switch)
opam install camlp4 num ocamlfind

./configure --enable-upnp-natpmp
make                # don't use -j
make check          # the unit tests
make utils          # mld_hash, make_torrent, get_range...
```

`make install` copies `mlnet` to `/usr/local/bin`, or to the directory of `--prefix`. It also works from any other place.

Some options of `./configure`, `--help` has all of them:

| Option | |
| --- | --- |
| `--enable-upnp-natpmp` | the core can open its ports in the router |
| `--disable-bittorrent`, `--disable-gnutella`... | without that network |
| `--disable-tls` | without HTTPS. It is also the result if GnuTLS is not found, `configure` says it |
| `--enable-debug` | with the information for a debugger |
| `--enable-gui=newgui2` | the old GTK 2 interface. It needs the packages of OCaml 4 and lablgtk2 of the system, not the ones of opam, and the new systems don't have them |

What the core was built with is in the command `sysinfo`.

Next: [the first start](first-start.md).
