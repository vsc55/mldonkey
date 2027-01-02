<p align="center"><img src="docs/images/banner.png" alt="MLDonkey: BitTorrent, eDonkey, Direct Connect, Gnutella, HTTP, FTP" width="100%"></p>

<p align="center">
  <a href="https://github.com/vsc55/mldonkey/actions/workflows/workflow.yml"><img src="https://img.shields.io/github/actions/workflow/status/vsc55/mldonkey/workflow.yml?style=flat-square&label=build&color=2ea043" alt="Build"></a>
  <a href="https://github.com/vsc55/mldonkey/releases/latest"><img src="https://img.shields.io/github/v/release/vsc55/mldonkey?style=flat-square&label=version&color=2ea043" alt="Version"></a>
  <a href="docs/guide/docker.md"><img src="https://img.shields.io/badge/docker-ghcr.io-2ea043?style=flat-square" alt="Docker"></a>
  <a href="Copying.txt"><img src="https://img.shields.io/badge/license-GPL--2.0-57606a?style=flat-square" alt="License"></a>
</p>

<p align="center">A fork of <a href="https://github.com/ygrek/mldonkey">ygrek/mldonkey</a> with security fixes, repaired networks and new features.</p>

<p align="center">
  <a href="#install">Install</a> · <a href="#first-start">First start</a> · <a href="#interfaces">Interfaces</a> · <a href="#build">Build</a> · <a href="#documentation">Documentation</a> · <a href="CHANGES.md">Changes</a>
</p>

---

MLDonkey downloads from several peer-to-peer networks at the same time. Its core, `mlnet`, runs in the background, on a server or on your computer. You control it from a browser, a terminal or a graphical program, and several users can share it, each one with their own downloads.

## What this fork adds

The last version of the original project is 3.2.1. Since then:

- **Security**: fixes of problems that can be used from the network, and better protected passwords and web interface
- **Networks**: Gnutella and Gnutella2 work again, BitTorrent exchanges peers (PEX), and many fixes in the others
- **Downloads**: the progress and the lists are saved often, so a crash or a power cut loses very little
- **Packages**: for Debian, Ubuntu, Docker and Gentoo, made and tested automatically

[CHANGES.md](CHANGES.md) has all of it, from 3.2.2.

## Networks

| Network | State |
| --- | --- |
| BitTorrent | with DHT, magnet links, exchange of peers (PEX) and its own tracker. Without encrypted connections |
| eDonkey | Overnet and Kademlia are off; Kademlia works only in part |
| Direct Connect | works |
| HTTP, FTP and SSH | downloads from an address, also by HTTPS |
| Gnutella and Gnutella2 | off in a new installation: `enable_gnutella` and `enable_gnutella2` turn them on |
| FastTrack | obsolete, only built with `--enable-fasttrack` |

## Install

The [releases](https://github.com/vsc55/mldonkey/releases) have packages for `amd64`, and the sources.

**Debian 13 and Ubuntu 26.04**

```sh
sudo apt install ./mldonkey-X.Y.Z-debian-13-amd64.deb      # or ubuntu-26.04
sudo -u mldonkey MLDONKEY_DIR=/var/lib/mldonkey mlnet -useradd "admin <password>"
sudo systemctl enable --now mldonkey
```

The configuration and the downloads are in `/var/lib/mldonkey`.

**Docker**

```sh
docker run -d --name mldonkey --restart unless-stopped --stop-timeout 120 \
  -e MLDONKEY_ADMIN_PASSWORD=<password> \
  -v mldonkey:/var/lib/mldonkey \
  -p 127.0.0.1:4080:4080 -p 127.0.0.1:4001:4001 \
  ghcr.io/vsc55/mldonkey:latest
```

The ports of the networks and the other options are in [docs/guide/docker.md](docs/guide/docker.md).

**Gentoo**

Each release has an overlay, `mldonkey-X.Y.Z-gentoo-overlay.tar.bz2`. Extract it in `/var/db/repos` and add it to `/etc/portage/repos.conf`.

**Other systems**

[Build it](#build). Windows and macOS are not tested now.

## First start

This is for a core that you built or started by hand; the packages have their own steps above.

```sh
./mlnet -useradd "admin <password>"     # admin has no password until you set it
./mlnet
```

Then open <http://127.0.0.1:4080/>.

- The configuration is in `~/.mldonkey`. The variable `MLDONKEY_DIR` chooses another directory, with an absolute path.
- Only the same computer can connect to the core. To allow others, add their addresses to `allowed_ips`.
- To download faster, open the ports of the networks in your router. The command `portinfo` shows them.

## Interfaces

| Interface | Port | |
| --- | --- | --- |
| Web | 4080 | any browser |
| Telnet | 4000 | `?` shows the commands |
| GUI protocol | 4001 | for graphical programs, like [Sancho](https://github.com/vsc55/sancho-p2p) |

**They have no encryption: don't open these ports to the Internet.** From outside, use a VPN or an SSH tunnel. The web interface can also have a port with HTTPS, `https_port`, that is off in a new installation.

## Build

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

`./configure --help` has the other options. `make install` copies `mlnet` to `/usr/local/bin`, or to the directory of `--prefix`; it also works from any other place.

The GTK 2 interface (`--enable-gui=newgui2`) is not built by default. It needs the packages of OCaml 4 and lablgtk2 of the system, not the ones of opam, and the new systems, like Ubuntu 26.04, don't have them. The change to GTK 3 is for a later version.

## Documentation

- [CHANGES.md](CHANGES.md): what is new in each version
- [docs/](docs/README.md): how to install it and use it, its networks, and the protocols. Start here
- [docs/guide/docker.md](docs/guide/docker.md): the Docker image
- [docs/guide/users.md](docs/guide/users.md): users and groups

For developers:

- [docs/developers/architecture.md](docs/developers/architecture.md): how the sources are organized
- [CLAUDE.md](CLAUDE.md): how to build and test them, with the details
- [tools/e2e/README.md](tools/e2e/README.md): the tests with running cores
- [docs/developers/Release.md](docs/developers/Release.md): how a version is published
- [TODO.md](TODO.md): what is left to do

The old web site, with its wiki and forum, closed in August 2023. [Issue #90](https://github.com/ygrek/mldonkey/issues/90) has the details and the copies of its data.

## Help and bugs

- Questions: [discussions](https://github.com/ygrek/mldonkey/discussions)
- Bugs: [issues](https://github.com/ygrek/mldonkey/issues), with the version (`mlnet -stdout -v`), the system, and what the log says

## License

[GNU General Public License, version 2](Copying.txt). The authors are in [distrib/Authors.txt](distrib/Authors.txt).
