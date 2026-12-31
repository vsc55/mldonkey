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

4.2 is not started. What 4.3 found, in December 2026:

| Network | Alive? | State of MLDonkey | Proposal |
| --- | --- | --- | --- |
| Direct Connect | yes, about 250 public hubs, most of them NMDC | downloads in both directions with EiskaltDC++. No TLS nor ADC: hubs and clients that require them can't be used | keep, on by default |
| Gnutella | yes, gtk-gnutella and others | downloads in both directions with gtk-gnutella, after fixing it (nothing worked before) | keep, off by default as now: users can try it for a version before deciding |
| Gnutella2 | yes, Shareaza | connects and finds files in the real network. No complete download checked | the same as Gnutella |
| FastTrack | no node or list of nodes found | can't be checked | off by default in 3.3.0, remove it in the next version if nobody asks for it |

Code that nothing uses, to remove: `commonBitzi`, `donkeySupernode` and the `*Pandora` of each
network, about 2000 lines. And the networks that are not built (`opennap`, `soulseek`, `openFT`,
`src/networks/server`), about 17000 lines: they stay in the history of git.

Known and not fixed: the core sends its tigertrees without the DIME format, gtk-gnutella
ignores them (it downloads the file without them).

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

To take: the proposals of 4.3.

Not in this plan
----------------

- `opennap`, `soulseek`, `openFT` and `src/networks/server`, which are not built.
- OCaml 5, HTTPS in the web interface.

Added later: version 44 of the GUI protocol, to manage users and groups. Its messages are
described in `src/daemon/common/guiProto.ml`.
