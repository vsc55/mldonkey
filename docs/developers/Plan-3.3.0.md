Plan for 3.3.0
==============

3.3.0 takes what the review of 3.2.2 left out (`Audit-3.2.2.md`, `TODO.md`), and some
problems found while testing it. 3.2.2 has fixes for security issues: it is released first,
and nothing in this plan delays it.

It is 3.3.0 and not 3.2.3 because two changes need attention when updating: the format of
the passwords in `users.ini`, and the requests of scripts to the web interface.

Rules
-----

- One branch for each item, merged into `release-3.3.0`.
- No change in the formats of the networks. The GUI protocol stays at 43: 42 and 43 are used
  by published versions of Sancho, and no item here needs a new message.
- OCaml 4.03 to 4.14 (CI builds with the last 4.14), C up to C23, no new dependencies.
- Each item has its tests, a line in `CHANGES.md`, and leaves `TODO.md`.

Size: S is a change in one or two files, M in several files of one part, L in many parts or
with a new format.

Phase 1: tests that run by themselves
-------------------------------------

First, because the other phases rely on it. Done on 2026-12-30.

| # | Item | Now | Work | Done when | Size |
| --- | --- | --- | --- | --- | --- |
| 1.1 | Tests in CI | `tools/tests.ml` always ends with status 0, and CI doesn't run it | end with an error if a test fails; add `make check` to the jobs of `workflow.yml` | a broken test makes CI fail | S |
| 1.2 | End-to-end tests in the repository | the tests with running cores (users, permissions, downloads between two cores) were done for 3.2.2 with scripts that are not in the repository | write them again in `tools/`, for local addresses only, with one command to run them | they pass in CI in a few minutes, without access to other networks | M |
| 1.3 | Build again after a change | after changing `unix2.ml`, `make` stopped with "inconsistent assumptions over interface Unix2" | find the missing dependencies in `.depend` or in the rules of `Makefile.in` | `make` works after touching any module, without `make clean` | M |

Phase 2: security
-----------------

Done on 2026-12-30.

| # | Item | Now | Work | Done when | Size |
| --- | --- | --- | --- | --- | --- |
| 2.1 (done) | Open sessions | after a change of password, the open sessions of that user continue; only removing the user ends them. A change of group already counts for the next command | close the other telnet and GUI sessions of the user, as `check_gui_user` does for a removed one | the test sees the old session closed, and the one that made the change still open | S |
| 2.2 (done) | Paths in `sysinfo` and `diskinfo` | all the users see the directories of the core | show them only to admins | a user without rights sees sizes, not paths | S |
| 2.3 (done) | Compiler options | `configure` adds no hardening option | detect and add `-fstack-protector-strong`, `-D_FORTIFY_SOURCE=2`, `-Wl,-z,relro,-z,now` and `-fPIE -pie`, with a switch to turn them off; keep the options given by the packager | `checksec` or `readelf` shows them in `mlnet`; all the CI jobs still build | M |
| 2.4 (done) | Passwords | MD4 without salt; a copy is also written to the old option `users` for older versions | see below | see below | L |
| 2.5 (done) | CSRF tokens | the web interface changes things with GET requests, and only `Origin`, `Referer` and `Host` protect them; about 100 links in 11 files contain `submit?q=` | see below | see below | L |

### 2.4 Passwords

- New hash with salt: PBKDF2 with HMAC-SHA-256, in C and without new dependencies. The
  number of iterations is saved with each hash, so that it can grow later.
- New field `user_hash` in `users.ini`. An old hash is still accepted, and replaced at the next good
  login. The MD4 is then replaced with zeros, also in the old option `users`: without it,
  older versions would take the password as empty.
- The core has one thread, and HTTP sends the password with each request: a slow hash would
  stop everything for a moment each time. Keep in memory the result of the last good login
  of each user, and drop it when the password changes.
- Going back to 3.2.x: the users who changed to the new hash have to set their password
  again. `CHANGES.md` has to say it.
- Done when: a `users.ini` of 3.2.2 works without doing anything, a second login has the
  new format, a page with many images is not slower, and the limit of failed logins still
  works in telnet, web and GUI.

### 2.5 CSRF tokens

- A random token for each user, valid until the core stops or the password changes. One
  function (`Http_token`) adds it to the links and forms of the finished pages: the html
  themes and the pages saved by the users have links too, that can't be moved to a function.
- Check the token in the requests that change something. The check of `Origin` stays.
- Scripts: accept a request without a token if it has the header `X-MLDonkey-Request`. A page
  of another site can't send it without a permission that the core doesn't give.
- An option turns the check off, as `http_check_origin` does now.
- Moving the actions to POST is left for later: it changes much more of the pages.
- Done when: every link of the pages works, a copied link without its token asks for a confirmation, and
  the example with `curl` in `CHANGES.md` works.

Phase 3: networks and downloads
-------------------------------

Done on 2026-12-30.

| # | Item | Now | Work | Done when | Size |
| --- | --- | --- | --- | --- | --- |
| 3.1 (done) | Torrent of a magnet link | the core asks others for it, but ignores their requests (`bTClients.ml`, message `Extended`) | answer `ut_metadata` with the torrent on disk, with a limit for each client; not for private torrents | a second core downloads a magnet link from the first one | M |
| 3.2 (done) | NAT-PMP | only the TCP ports, renewed every 333 seconds whatever the router says | map UDP too, and renew at half of the time given by the router | test with a simulated router, as for UPnP | M |
| 3.3 (done) | Address given to the tracker | the argument `ip` lets a client add the address of another one | accept it only when the announcement comes from a private address | tests of the function | S |
| 3.4 (done) | `run_as_user` | the directories created before the change of user belong to root, and the backup of the options fails | give them to the user before the change | start as root in a container: the backup exists and belongs to the user | S |
| 3.5 (done) | `cancel` of a finished download | it does nothing and shows an empty list | cancel it, or say why not | test of the command | S |
| 3.6 (done) | Default lists | `geoip.dat` (MaxMind) and `nodes.gzip` (FastTrack) can't be downloaded anymore | remove or replace them; don't touch the lists of existing installations | a first start has no failed downloads | S |
| 3.7 (done) | List of a network that is off | the hub list ends with "exec closed : unexpected exn Not_found" when Direct Connect is off | don't download it | clean log in a first start | S |
| 3.8 (done) | Two eDonkey clients with the same MD4 | the first one keeps the connection | keep the one that proves its identity with SecureUserIdent | tests with two simulated clients | M |
| 3.9 (done) | `os_ftruncate` | the result of a write is ignored | check it, and report the error | test with a small full file system | S |
| 3.10 (done) | `mlnet.pid` after a crash | in a container the core is always process 1, the number in the old file: it thinks that another core is running, and never starts again | ignore the file if it has the number of the core itself | start with a file that has its own number | S |

Found while testing this phase, and fixed:

- SecureUserIdent didn't work with eMule since the copy of Crypto++ was removed: the bytes were
  signed in another order. The first test with an independent client showed it.
- The first start of a new installation didn't use the default options: no speed limits, and
  one incoming eDonkey connection at a time.
- The ports of the router were not closed when the core ended.

Phase 4: other programs and code not reviewed
---------------------------------------------

| # | Item | Work | Size |
| --- | --- | --- | --- |
| 4.1 (done) | Other clients | downloads in both directions with aMule and with a BitTorrent client, in containers without access to other networks | M |
| 4.2 | Real networks | a legal file in eDonkey (high ID and low ID), BitTorrent and Kademlia. Needs ports open in the router | M |
| 4.3 (done) | Direct Connect, Gnutella, Gnutella2, FastTrack | see which ones still have users and servers. Test those, and propose what to do with the others | M |
| 4.4 (done) | Review of the rest | the readers of files of others first: `commonMultimedia`, `commonPictures`, `donkeyImport`; then `giftParser`, `guiEncoding`, `gettext`, `*Pandora`, `*Supernode`, `commonBitzi` | L |
| 4.5 (done) | Clean-up of protocols | what 4.3 proposed, with the decisions of the next section | L |

4.2 is not started.

Known and not fixed: the core sends its tigertrees without the DIME format, gtk-gnutella
ignores them (it downloads the file without them).

Protocols
---------

Decisions of 2026-12-31. The state of the networks is of December 2026, from public lists of
servers, the pages of other clients and our own tests. "Not found" means that we found
nothing, not that nobody uses it.

| Protocol or module | State of the network | State of the implementation | Build state | Functional state | Decision | Planned version | Priority | Technical justification | Relevant dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| eDonkey | active | maintained | on by default | downloads in both directions with aMule and between two cores | keep | 3.3.0 | high | main network | Crypto++ for SecureUserIdent |
| Kademlia | active | maintained, shares its code with Overnet | on by default, with eDonkey | starts and stops; not checked with real peers (4.2) | keep | 3.3.0 | high | sources without servers | `donkeyOvernet.ml` |
| BitTorrent | active | maintained, only the version 1 | on by default | downloads in both directions with libtorrent and Transmission | keep | 3.3.0 | high | main network | `num` |
| Direct Connect | active: about 250 public hubs, 226 of the 259 in dchublist.org are NMDC | NMDC without TLS, no ADC | on by default | downloads in both directions with EiskaltDC++ | keep | 3.3.0 | medium | works with most of the hubs, see its limits below | none |
| FileTP: HTTP, FTP, SSH | does not apply | maintained | on by default | HTTP checked; FTP and SSH not checked | keep | 3.3.0 | medium | used by itself and as mirrors of other downloads | `ssh` program for SSH |
| FileTP: HTTPS | does not apply | **never existed**: the core has no TLS | does not apply | an `https://` address gives an error, and leaves a download without sources | nothing to keep; roadmap | none | medium | most of the sites need it today | a TLS library |
| Gnutella | active, smaller than before | downloads in both directions since 3.3.0 | off by default, `--enable-gnutella` | checked with gtk-gnutella | keep, off | 3.3.0 | low | works, but only from this version | shares its sources with Gnutella2 and FastTrack |
| Gnutella2 | active (Shareaza) | connects and searches in the real network | off by default, `--enable-gnutella2` | no complete download checked | keep, off | 3.3.0 | low | evaluate it apart from Gnutella | sources of Gnutella (`.mlt`) |
| FastTrack | defunct, no node found | obsolete | **off by default since 3.3.0**, `--enable-fasttrack` | only its unit tests can be run | off now, remove later | removed in the next version | low | nothing to connect to | sources of Gnutella (`.mlt`) |
| OpenNap | **not clear**: no public server found, but there are servers and clients with releases of this month | abandoned | not built, didn't build | none | **removed** | 3.3.0 | none | the code was of no use: to talk with those programs it had to be written again, see below | none |
| OpenFT | not found; last release of its plugin in 2005 | abandoned | never could be built from a clean tree | none | **removed** | 3.3.0 | none | no network and no possible build | none |
| Soulseek | active, clients in development | incomplete | not built, doesn't build | none | keep, recover | none yet | medium, before the eDonkey server | an active network, see [Unbuilt-modules.md](Unbuilt-modules.md) | common layer |
| Overnet | closed in 2006 | works, without peers | built with eDonkey, off by default (`enable_overnet`) | starts and stops, finds nobody | evaluate; its removal is **not authorised** | none | low | see below | shares `donkeyOvernet.ml` with Kademlia |
| eDonkey server | active | abandoned | not built, doesn't build | none | keep | none | low | see [Unbuilt-modules.md](Unbuilt-modules.md) | modules of eDonkey |

### Direct Connect: limits

- Only NMDC. ADC and ADCS hubs can't be used.
- No TLS, neither with hubs nor with other clients. EiskaltDC++ requires it by default: its
  user has to allow connections without it.

### OpenNap: removed with doubts about the network

The first condition to remove it was that the network is dead, and that is not clear. What was found:

- For the removal: no public server, list of servers or number of users. The documentation of
  aMule says "inactive, largely defunct".
- Against it: NAPTIFY, a server and a client compatible with OpenNap, had releases on 2026-12-30
  and 2026-12-31, and says that it works with older programs. `brown1d/opennap` accepted a change for
  the clients of Napster 2.0 in November 2026, and there is a library for Rust.

These are facts about programs. How many people use them is not known.

With this in view, the decision of 2026-12-31 was to remove it: the code (5069 lines) didn't build, no
other network used it, and for users nothing changes. If somebody asks for OpenNap, it is new work.

### Overnet: analysis and proposal

- **Build.** It is always built with eDonkey. `enable_overnet` is off by default, and an update
  of old configurations turned it off too.
- **Activity.** The network closed in 2006. `download.overnet.org` answers with a parked page. The
  core starts with it, opens a port, and finds no peers.
- **Only of Overnet.** `donkeyProtoOvernet.ml` and `.mli` (569 lines), and about 60 lines in other
  modules: `overnet_port` and the rest of its section in `donkey.ini`, the tags of `overnet_connect`,
  `Brand_overnet`, three counters of activity, the kind `ocl` of `web_infos`, the commands `ov*`.
- **Shared with Kademlia.** `donkeyOvernet.ml` (2188 lines) is the algorithm of both, with a
  parameter for the protocol. Its messages have names of Overnet. `donkeyOvernetImport.ml` reads
  `contact.dat`.
- **Impact.** For users, none known: it finds nobody. The options would go to the list of options not
  used of `donkey.ini`. `Brand_overnet` and the counters can be in messages of the GUI protocol or in
  the statistics: check them first.
- **Benefit.** Small: about 600 lines, and an option that only confuses.
- **Risk.** Kademlia uses the same code, and has no test with real peers.

Proposal: remove only what is exclusive of Overnet, in a later version, after 4.2 or with a test of
Kademlia between several cores. Renaming the shared code is a different change. It needs an
authorisation of its own.

### Clean-up done

Before it, the core did not start if `files.ini` had a download of a network that is not built, and
lost the friends of all the networks. That was fixed first: they are not loaded, and stay
in the files.

| Removed | Files of code | Lines | Why it was sure |
| --- | --- | --- | --- |
| OpenFT | 9, and 2 of documentation | 3119 of code | it needed a module that doesn't exist |
| OpenNap | 12, and 4 of documentation | 5069 of code | it didn't build and nothing used it, see above |
| `donkeySupernode` | 1 | 199 | no module, tool or test used it |
| `commonBitzi` | 1 | 259 | no module used it, and the site answers 403 to its queries |

The first count of code without use was about 2000 lines. The rest are the `*Pandora` modules, and
stay: `donkeyPandora` is in `mldonkeytop`, a console for developers, to read captures of
the network (`tools/pandora`). The others belong to Gnutella, Gnutella2 and FastTrack, outside of this
clean-up.

What was there before is in a tag. It is local, it has not been published:

| Tag | Commit | Date | Purpose |
| --- | --- | --- | --- |
| `pre-3.3.0-protocol-cleanup` | `7a51f65c1efa0cad1e57f814289a6f122e650cd1` | 2026-12-31 | last commit with the sources of all the networks |

Each removal is one commit, so `git revert` brings back only that one. Checked for all of them from
the final state: it builds and the unit tests pass. Only OpenFT gives conflicts, if OpenNap is not
brought back first. The commits, the commands and the
comparison of before and after are in [Protocol-cleanup-3.3.0.md](Protocol-cleanup-3.3.0.md).

Found on the way, and not fixed:

- With Direct Connect built, `dcComplexOptions.ml` replaces the function that `CommonSwarming` runs
  after loading `files.ini`, and the check of the swarmers is never done.
- The links to Bitzi in the web interface go to a site that doesn't work.
- The servers of a network that is not built are lost from `servers.ini`, with a message in the log.
- `mldonkeytop` doesn't link with UPnP.
- `make mlnet.static` doesn't link on Linux with glibc: `charsetstubs.c` defines `setlocale` again, and
  with libmagic `-llzma` is missing. It was the same before the clean-up.
- An address with a protocol that FileTP doesn't know leaves a download without sources.
- The end-to-end test `magnet` can fail when the computer is very busy.

Later
-----

Without a version, in no order except Soulseek before the eDonkey server:

- Soulseek: port it or write it again.
- Direct Connect: TLS for NMDC.
- Direct Connect: see if ADC and ADCS are worth it.
- HTTPS in the downloads of FileTP and in `web_infos`. The same TLS library would be for both.
- Gnutella: use it for a version, then decide if it is on by default.
- Gnutella2: check a complete download with Shareaza, then the same.
- Overnet: the proposal above.
- eDonkey server: see if it is worth recovering.

With a version: FastTrack is removed in the next one.

Phase 5: Windows
----------------

The branch `fix-windows-native` builds with current tools, but its CI job is not finished.

| # | Item | Work | Size |
| --- | --- | --- | --- |
| 5.1 | CI | bring the branch up to date with 3.3.0 and finish the job | M |
| 5.2 | Stubs | the same review as for Unix in `src/config/mingw` | M |
| 5.3 | Tests | `tools/tests.ml` and a download between two cores on Windows | M |

It depends on nothing in phases 2 to 4. If it takes too long, it can go to 3.3.1.

Order
-----

1. Release 3.2.2.
2. Phase 1.
3. The small items: 2.1, 2.2, 3.3 to 3.7, 3.9. They are independent.
4. 2.4 and 2.5, one after the other: both change the login of the web interface.
5. 2.3, 3.1, 3.2, 3.8.
6. Phase 4, with the rest already in. What it finds goes before the release.
7. Phase 5, at any time after phase 1.

Decisions
---------

Taken on 2026-12-30:

1. Passwords: going back to 3.2.x means setting them again. Keeping the MD4 would keep most
   of the problem.
2. CSRF: the token is checked by default.
3. Windows goes to 3.3.1 if it is the last thing missing.

Taken on 2026-12-31: the table of "Protocols".

To take: the proposal of Overnet.

Not in this plan
----------------

- To make `soulseek` and `src/networks/server` build.
- OCaml 5, HTTPS in the web interface.

Added later: version 44 of the GUI protocol, to manage users and groups. Its messages are
described in `src/daemon/common/guiProto.ml`.
