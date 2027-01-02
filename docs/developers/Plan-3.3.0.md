Plan for 3.3.0
==============

3.3.0 takes what the review of 3.2.2 left out (`Audit-3.2.2.md`, `TODO.md`), and some
problems found while testing it. 3.2.2 has fixes for security issues: it is released first,
and nothing in this plan delays it.

It is 3.3.0 and not 3.2.3 because two changes need attention when updating: the format of
the passwords in `users.ini`, and the requests of scripts to the web interface.

State
-----

On 2027-01-02. 3.2.2 and 3.3.0 are released.

| Phase | Content | State |
| --- | --- | --- |
| 1 | Tests that run by themselves | done, 3 of 3 |
| 2 | Security | done, 5 of 5 |
| 3 | Networks and downloads | done, 10 of 10 |
| 4 | Other programs, code not reviewed, protocols | done, 6 of 6. 4.2 found that Kademlia works only in part |
| 5 | Windows | not in 3.3.0: left for a later version, in `TODO.md` |

The clean-up of protocols (4.5) had its own nine steps, all done: analysis, measures before and a branch with the old state,
documentation of the modules that are kept, FastTrack, OpenNap, OpenFT, code without use, final checks,
documents.

What is missing before the release, what was not checked and what is left for later are in "Pending", after
the phases.

Rules
-----

- One branch for each item, merged into `release-3.3.0`.
- No change in the formats of the networks. The GUI protocol is at 45, that says which options are available.
  42, 43 and 44 are used by published versions of Sancho and are closed: a change needs another version.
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
| 4.2 (done) | Real networks | a legal file in eDonkey (high ID and low ID), BitTorrent and Kademlia. Needs ports open in the router | M |
| 4.3 (done) | Direct Connect, Gnutella, Gnutella2, FastTrack | see which ones still have users and servers. Test those, and propose what to do with the others | M |
| 4.4 (done) | Review of the rest | the readers of files of others first: `commonMultimedia`, `commonPictures`, `donkeyImport`; then `giftParser`, `guiEncoding`, `gettext`, `*Pandora`, `*Supernode`, `commonBitzi` | L |
| 4.5 (done) | Clean-up of protocols | what 4.3 proposed, with the decisions of the next section | L |
| 4.6 (done) | Problems found and not fixed | the ones chosen for 3.3.0, below. The others are for later | M |
| 4.7 (done) | BitTorrent: exchange of peers (PEX) | moved from the next version by the user on 2027-01-01. At most one message each minute and 50 peers, none in private torrents, and limits for false addresses. Checked with libtorrent 2.0.12 and Transmission 4.1.1, and with two torrents of Internet (Debian and LibreOffice): complete, with the right SHA256 | M |

4.2, on 2026-12-31, with a new installation and official images of Debian and Ubuntu:

| Network | Ports closed | Ports open |
| --- | --- | --- |
| eDonkey | low ID in 3 servers, a search with 71 results, a complete file with the right SHA256 | high ID in all the servers, incoming connections, parts of files from eMule and aMule |
| BitTorrent | most of a file, from libtorrent, qBittorrent and Transmission. It started after some minutes, the tracker of Debian didn't answer | the rest of the file, with the right SHA256, incoming connections, and DHT |
| Kademlia | after half an hour, 48 nodes. No results of the only two words tried | about 70 nodes, 562 results of searches, and sources only after a fix, see below |

Not seen: uploads to real clients (nobody asked in that time; the tests in containers do them), and
UDP packets of eDonkey clients that start from outside.

**Kademlia.** It works only in part. The core only speaks the version 1 of the protocol, and most of the network
uses the version 2: of 149 nodes of a public `nodes.dat`, 1 answered to the messages of version 1 and 136 to the
ones of version 2. The core finds the nodes that still understand the version 1, and they are enough to
search by words, but not all the words get results. It found no source in half an hour because it could not read
the answers, see below; after the fix, 2 sources in 10 minutes for an image of Ubuntu that had 8 in all. It is
off by default (`enable_kademlia`), and a new installation has no list of nodes for it.

Problems found and fixed, all of them from before 3.3.0:

| Problem | Commit |
| --- | --- |
| The search results of more than 4 GB had the size without its high part, and the download started with it: 2187442176 bytes instead of 6482409472 | 1da68f58 |
| Tags with an integer of 64 bits or with bytes: the core ignored the complete packet. The first ones are in the sources that Kademlia gives for files of more than 4 GB | dde3ea9e, 081297eb |
| `verify_chunks` and the recovery of the temp directory counted the bytes wrong: up to 182% of a file. Only the count, the file was right | d4a75ee8 |

Sancho 0.9.19 was tested at the same time with GUI protocol 44, and it works. In that test the core was killed in
the middle of the downloads: Sancho connected again by itself in 36 seconds, and the torrent finished later with
the right SHA256. But the downloads added since the last save came back without name and owner, and with more than
100%. Both are fixed: the count with d4a75ee8, and since b620cc59 the list is saved at most ten seconds after a download is added or
removed, or changes its name, owner, group or priority, or is paused. The end-to-end test `crash` does the same with two cores: with the
version before, the download comes back at 124 to 150%.

Also seen: with the addresses that `dht_bootstrap_nodes` has by default, the DHT of BitTorrent got no answer
in this network (one doesn't answer, the other is blocked by the DNS). It started with the peers of the torrent.
Since f65c32c1 it has other addresses.

4.6, all of them from before 3.3.0. Done, besides the list of downloads:

| Problem | Commit |
| --- | --- |
| With Direct Connect built, `dcComplexOptions.ml` replaced the function that `CommonSwarming` runs after loading `files.ini`: the swarmers were never checked. A download merged with another one could say that it had chunks that were not verified. The check also stopped the core when it found something: now it fixes it and goes on | 41095ce9 |
| The servers of a network that is not built were lost from `servers.ini` | 26058a0c |
| An address with a protocol that FileTP doesn't know, like `https`, left a download of 0 bytes without sources | 6f14dd54 |
| A hub of Direct Connect was lost if its name could not be resolved when the core started. The lists of servers don't wait for the DNS anymore | c732d2b4 |
| Users and groups changed with commands were only saved every 15 minutes | 4819ac33 |
| The progress of the downloads was only saved every 15 minutes: after a crash, all of that was downloaded again. Now it is one or two minutes (`save_progress_delay`). `files.ini` is written one minute before it is used, so that after a power cut it doesn't say that there is data that the system had not written yet | 425b3beb |
| After `verify_chunks`, the speed of that download was too high for some time | 94e227c0 |
| The links to Bitzi in the web interface, and later the ones to FileDonkey, eMugle and the file history of Toth. FileHeaven and Titanesel still answer (seen on 2026-12-31) | 85dfc9e3, cb06f432 |
| The start of an encrypted BitTorrent connection could wait 30 seconds, because its first byte, that is random, was taken as a length. Transmission then didn't try again for a long time: 7 of 36 runs of the test `torrent_clients` failed for this | 9ea27f23 |
| When a client closed our BitTorrent connection at once, it was forgotten until the next answer of the tracker. Transmission does it with the second connection from the same address, if the first one has not finished its handshake: with two downloads from it, one of them waited | d5473956 |
| A shared file of eDonkey that changed was shared twice, with the old hash and with the new one, until the core was started again | fb0a3897 |
| The torrents that were complete when the core started had no format (libmagic) in the interfaces | 51e5843f |
| All the shared files of eDonkey were hashed again at each start, because their dates were saved without all the decimals. With libmagic, the core also changed the date of the files. The SHA-256 of a later version needs this too | a88c3e72 |
| The `https` addresses failed without an error, or got the request without encryption if they had a port. A torrent with only `https` trackers gave no warning. See HTTPS below | dedd5744 |
| Direct Connect: a shared file that changed kept its old hash, or stayed twice in the list. Removed files, and the ones of a directory that is not shared anymore, were offered even after a restart. The files found while another one was hashed had no hash until the next start | 2b4f8469 |
| The two addresses that `dht_bootstrap_nodes` had by default did not answer, so DHT only started when a peer of a torrent was known. A new installation finds 20 nodes in half a minute now | f65c32c1 |
| `make mlnet.static` did not link with libmagic, because it needs more libraries, nor without iconv | 6cd504bc |
| `make mldonkeytop` did not link with UPnP | 6cd504bc |
| The end-to-end test `magnet` could fail when the computer was very busy, and the tests turned off DHT with an option that does not exist | dd9285a4 |
| FileTP: no download by SSH started, and several from one host stopped each other. By FTP they worked | e806f903 |
| The options and the lists of servers, friends and shared files were only saved every 15 minutes, and the sources of eDonkey only when the core ended well. Now the files that change are saved some seconds later, and the sources every 5 minutes if there are downloads. The statistics and the table of DHT, that change all the time, are still saved every `save_options_delay` | 94b8aac6 |
| A finished download of FileTP or Gnutella stayed at 100% forever if the core was killed before moving it to the incoming directory | ab8af885 |
| gtk-gnutella ignored our tigertrees, because they were not in the DIME format: with a wrong part it downloaded all the file again. Now it only gets the wrong block | 228a9e0c |
| Overnet turned on or off while the core runs opened and closed its UDP port, but not the TCP one | 8c1c4056 |
| The port of Kademlia accepted any number, and neither it nor the protocol versions of Overnet had the mark of restart | ac58aeba |
| No interface had the options of Overnet and Kademlia. Now 8 of them, `ED2K-Overnet-port` and so on; not `md4`, that breaks the table of peers, nor `store_size` and `republish`, that nothing uses. The GUI protocol doesn't change | 845cee54 |
| A port in use could be set in the options, and the core didn't start the next time. Now the option keeps its value, and the interfaces say why | ee38f8ce |
| A network turned on while the core runs, with one of its ports in use, ended the core. Now it is not turned on, and the interfaces and the log say why. When the core starts with a port in use, it still ends, and the log says which option | 73554e03 |
| When a network was turned on or off, the GUIs didn't know it until it had traffic, except the one that did it with a message 40. Now all of them get a message 20 | 4063fd46 |
| The option of a network that is not built stayed on, and the GUIs showed it. Now it is turned off and saved when the core starts, and can't be turned on | cfa3611c |
| The end-to-end test `crash` could fail with all the tests at the same time | 7d2c81b2 |
| A torrent that was already finished and shared "started" when it was sent again, and nothing appeared. Now it is refused, with the reason | de558a61 |
| CI used Ubuntu 24.04. Now it uses 26.04 LTS, with GCC 15 | 3bb7100d |
| Gnutella2: Shareaza refused all our downloads, and blocked the address for 30 minutes | 2ca7027a |
| Gnutella2: the connection was closed when Shareaza sent a tigertree, so each source gave only one part | e65e9397 |
| Gnutella2: the searches had no results if the UDP port was closed in the router | 41d7228d |
| Gnutella2: nobody could download from us: our answers to the searches had the address of the hub, and no size | c55da029 |
| Gnutella2: no *push*, so no transfer with the clients that can't receive connections | 00db0cd9 |
| Gnutella and Gnutella2: the saved sources of the downloads could not be read after a restart | 37fadff6 |
| Gnutella and Gnutella2: a busy source got another connection at once, and then none for up to 10 minutes. Now it is tried again when it says | 690b8f1c |
| Gnutella2: the hubs had a wrong table with the words of our files, so nobody found them. In both networks, the files that finish later are in it too | b4ba83ae |
| Gnutella2: only the first part of a message by UDP was acknowledged, and a repeated message was read again | 8e99ecf6 |
| Gnutella and Gnutella2: after a restart, the hubs that worked were anywhere in a list of 500 | 4335c947 |
| Console: users who are not admins got paths, names of downloads of others, addresses, and that `admin` has no password. `message_log` showed the private messages to everybody | bccca098 |
| The console said a negative number of servers waiting in a search | 5f82d266 |
| BitTorrent: the magnet links of users who are not admins were lost when the torrent arrived | 4e763dfd |
| Web interface: another site could load the scripts that have the token of the user | ff7c0e45 |
| A port that the core had closed counted as its own when an option changed | 0b1e8521 |
| `run_as_useruid` with a number without a user kept the groups of root | 052d1b71 |
| The log of the GUI messages had passwords, with `gui` in `verbosity` | edb6a136 |
| The end-to-end tests left processes after a timeout | 631f5a6d |
| A full disk was only told with the mail options set | 4296fd37 |
| The log had the passwords of the addresses, and of the HTTP and FTP requests | a135bbee |
| After a redirection, another host got the complete first address | 84a5ed50 |
| Gnutella: a web cache could have a local address. BitTorrent: a proxy in the same host stopped the trackers | 253a3b3c |
| BitTorrent: a big torrent of a magnet link closed the connection with a small `client_buffer_size` | 29aa1ab8 |
| BitTorrent: a torrent with two files of the same name on the disk never finished | 45314520 |
| Direct Connect: the links in the list of a user with `/`, `\` or `:` in the nick did not work | 9239dd33 |
| Direct Connect: with 32 bits, a download of more than 1 GB never ended. It came with the limit at the end of the file of 3.2.2 (af66875a). Checked on 2027-01-01 in Debian 12 for i386, with OCaml 4.13 and EiskaltDC++: 3.2.2 got 643 MB from the network and wrote nothing, 3.3.0 got files of 1.2 and 2.2 GB complete. All the tests pass there too | de171e53 |
| With 32 bits and a limit of more than 14 million open files, as in some containers, the core did not start | 3c4fde9c |
| Direct Connect: without a limit of upload speed, an upload was cut after 60 seconds, also with 64 bits | ab80ac18 |
| eDonkey: the keys of SecureUserIdent were forgotten when the core stopped. Now they are in `client_keys.ini`, up to 10000 and for 150 days | a547a53a |
| BitTorrent tracker: the numbers of peers and of finished downloads were wrong, and the other clients could not read the *scrape* | 98d6a1ef, 3ac05780 |
| The end-to-end test `startup` failed once in CI: it looked at the user of the core before the change | f61d60be |
| With the incoming directory in another file system, an error of the copy of a finished download was ignored: the core said that it was done, and a torrent of several files lost the one that failed | 94007868 |
| The core didn't answer to anybody while it copied a finished download to another file system or mount. Seen with two NFS mounts of the same server | d722c207 |
| FileTP: with two HTTP downloads from one server, the request of the next one could cut the current one. And a download that was cut never ended if the server does not accept ranges. With the option `chunk_size` (off by default) such a server is still refused | 7ed7678f |
| A GUI that was connected didn't get a download that its user could see since a `chown` or a `chgrp`, until something else of it changed. A GUI whose user can't see it anymore is still not told: the protocol 45 has no message for that | f48cf797 |
| A GUI that was connected didn't get the program nor the version of the BitTorrent clients. Seen in the real test of PEX | f87dd413 |
| BitTorrent: the sources that came when there were `max_opened_connections` already were not tried until the next answer of the tracker, of the DHT or of a client. In the real test of PEX, 103 of them waited 15 minutes with free connections | e835be91 |
| PEX: a malicious client could send more messages by connecting again, and give many ports of one host, ports of other services and special addresses. What is refused now is in `docs/BitTorrent-PEX.md`. The option `pex_low_ports`, off by default, allows the ports below 1024 | 323ac220 |
| The end-to-end tests `natpmp`, `https`, `network_state` and `sessions` failed from time to time on a busy machine: they did not wait enough for the answers of the core | 67602d40 |
| Gnutella2: the option `G2-supernode_enabled` was defined twice: it was saved and sent to the GUIs two times | 99b81def |
| GUI protocol: a number like 12.05 was sent as 12.5 | c1f27d76 |
| GUI protocol: a GUI did not get the counters of a shared file after an even number of changes | 3f05e99e |
| eDonkey took the temp file of a download of Gnutella2 for its own: an error, or the core did not start | ccd6a130 |
| The same file in two networks had one temp file: the core ended, or the second download never started | c3b11c12 |
| Gnutella and Gnutella2: the saved hubs were tried from the last one, so the ones that worked were the last ones | 7176fc2d |
| The uploaded and downloaded of the session only had eDonkey and BitTorrent | 4dab8c47 |
| Gnutella and Gnutella2: after the last file of a source, the next one from that source waited 30 seconds, or up to 10 minutes if the source had closed the connection | fe727cfe, 8c985705 |
| Gnutella and Gnutella2: an upload was cut after 30 seconds, so with the default `max_hard_upload_rate` nobody got a part of more than 300 kB | 0143895d |
| Gnutella2: the other hubs that a full one names (`X-Try-Hubs`) were not read, and in Gnutella they waited behind all the known ones. Now they are the first ones of the next minute | 26761349 |
| The random ports of a new installation (eDonkey, Overnet, Kademlia, DHT) could be the one of another option: the core did not start. CI found it, with the 4444 of Direct Connect | 569abfb6 |

All the problems of this list are done.

Not ours: aMule 2.3.3 sometimes stops reading a connection with data in its socket, when it has no speed limit
(`MaxDownload`), and its download waits until the connection is closed. The test `amule` gives it a limit since
34ce63da and passes. If it fails, it says how many bytes aMule has not read.

Protocols
---------

Decisions of 2026-12-31. The state of the networks is of December 2026, from public lists of
servers, the pages of other clients and our own tests. "Not found" means that we found
nothing, not that nobody uses it.

| Protocol or module | State of the network | State of the implementation | Build state | Functional state | Decision | Planned version | Priority | Technical justification | Relevant dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| eDonkey | active | maintained | on by default | downloads in both directions with aMule and between two cores; downloads from real eMule and aMule | keep | 3.3.0 | high | main network | Crypto++ for SecureUserIdent |
| Kademlia | active, version 2 | **only version 1**, shares its code with Overnet | built with eDonkey, off by default (`enable_kademlia`) | **finds a part of the network**: nodes, results and some sources (4.2) | keep, version 2 in a later version | none | high | sources without servers | `donkeyOvernet.ml` |
| BitTorrent | active | maintained, only the version 1 | on by default | downloads in both directions with libtorrent and Transmission; downloads in the real network | keep | 3.3.0 | high | main network | `num` |
| Direct Connect | active: about 250 public hubs, 226 of the 259 in dchublist.org are NMDC | NMDC without TLS, no ADC | on by default | downloads in both directions with EiskaltDC++ | keep | 3.3.0 | medium | works with most of the hubs, see its limits below | none |
| FileTP: HTTP, FTP, SSH | does not apply | maintained | on by default | HTTP, FTP (vsftpd) and SSH (OpenSSH) checked | keep | 3.3.0 | medium | used by itself and as mirrors of other downloads | `ssh` program for SSH |
| FileTP: HTTPS | does not apply | **never existed**: the core has no TLS | does not apply | an `https://` address is refused with the reason | nothing to keep; roadmap | none | medium | most of the sites need it today | a TLS library |
| Gnutella | active, smaller than before | downloads in both directions since 3.3.0 | built by default, and turned off (`enable_gnutella`) | checked with gtk-gnutella | keep | 3.3.0 | low | works, but only from this version | shares its sources with Gnutella2 and FastTrack |
| Gnutella2 | active (Shareaza) | downloads from the real network, and uploads, since 3.3.0 | built by default, and turned off (`enable_gnutella2`) | 4 files from Shareaza clients, the biggest of 348 MB, with the right hashes; an upload of 28 MB in 29 parts to a gtk-gnutella client (2027-01-01). Whole files in both directions between two cores (`g2_two_cores`, `g2_cut`), also with real hubs: searches, and a file of 40 MB with a *push* | keep | 3.3.0 | low | evaluate it apart from Gnutella | sources of Gnutella (`.mlt`) |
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
- **Risk.** Kademlia uses the same code. 4.2 showed that it works only in part in today's network, but it is in use: a
  change could break what works.

Proposal: decide it together with the version 2 of Kademlia. If it is written, Overnet can go at the same time,
with the version 1: nothing would need the shared code. If not, remove only what is exclusive of Overnet, in a
later version. Renaming the shared code is a different change. It needs an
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

What was there before is in a branch, and nothing is committed to it:

| Branch | Commit | Date | Purpose |
| --- | --- | --- | --- |
| `pre-3.3.0-protocol-cleanup` | `7a51f65c1efa0cad1e57f814289a6f122e650cd1` | 2026-12-31 | last commit with the sources of all the networks |

Each removal is one commit, so `git revert` brings back only that one. Checked for all of them from
the final state: it builds and the unit tests pass. Only OpenFT gives conflicts, if OpenNap is not
brought back first. The commits, the commands and the
comparison of before and after are in [Protocol-cleanup-3.3.0.md](Protocol-cleanup-3.3.0.md).

Phase 5: Windows
----------------

Not in 3.3.0: on 2026-12-31 it was left for a later version, without a number. It is in `TODO.md` too. The
branch `fix-windows-native` builds with current tools, but its CI job is not finished.

| # | Item | Work | Size |
| --- | --- | --- | --- |
| 5.1 | CI | bring the branch up to date with 3.3.0 and finish the job | M |
| 5.2 | Stubs | the same review as for Unix in `src/config/mingw` | M |
| 5.3 | Tests | `tools/tests.ml` and a download between two cores on Windows | M |

Pending
-------

### Release

| Release | State | CI |
| --- | --- | --- |
| 3.2.2 | released on 2026-12-31: in `master`, with the tag `release-3-2-2` | Ubuntu and Gentoo passed |
| 3.3.0 | released on 2027-01-02: in `master`. Its tag is `v3.3.0`, in `release-3.3.0`, that makes the release in GitHub, see [Release.md](Release.md) | Ubuntu 26.04 and Gentoo passed with 50ccc97a, in the push and in the pull request, with the tests of Gnutella2 too. macOS passed with c7db6d3e, and CI doesn't use it since then, see below |

OCaml 5 and Windows failed in CI, as expected. Since 2027-01-02 they are comments in `workflow.yml`, like macOS, until
somebody works on them (decided by the user).

#### Packages

Asked by the user for 3.3.0 on 2027-01-02, with the releases of StorageWeb as the model. `release.yml` makes the
sources, `.deb` for Debian 13 and Ubuntu 26.04, an image for Docker, all for amd64, and an overlay for Gentoo.
It installs and uses each one in a new system before it publishes the release: see [Release.md](Release.md).

arm64 is for later (decided by the user on 2027-01-02): it is written in the workflows as comments, and not tried.

`packages/` also has files for rpm and Slackware that are old and not checked: to decide if they are updated or removed.

### To decide

Nothing.

Decided on 2026-12-31: the version 2 of Kademlia and Overnet are for a later version. 3.3.0 says that Kademlia
only speaks the version 1, and finds only a part of the network (the text of the option and `CHANGES.md`).

### Not checked

- Uploads to clients of the real networks, except Gnutella2: nobody asked in the tests of 4.2. The tests with other
  programs do them. In Gnutella2, a gtk-gnutella of Internet got 28 MB from us.
- Real use in macOS: can't be tested, there is no Mac. It doesn't stop the release. CI built the core there and
  passed the unit tests until c7db6d3e. Then GitHub had no machine for it, and since 2027-01-01 it is a comment in
  `workflow.yml`, to turn it on again later (decided by the user). The end-to-end tests are only for Linux.

### Next version: 3.4.0

Its branch is `release-3.4.0`.

- Remove FastTrack. Its transfers were not checked in 3.3.0, because no node was found. Decided on 2027-01-01: that waits
  for this version too, and is not needed if it is removed.

Assigned to this version by the user on 2027-01-01, nothing is written yet. First, the small ones:

- BitTorrent: encrypted connections.
- Direct Connect: check a finished download with its TTH. Only its size was checked. Added and done on 2027-01-02, in
  the branch `dc-tth-check`. A wrong one is downloaded again from zero: asking for the tree (`TTHL`), to repeat only
  the wrong part, is for later. The same branch has two old errors that its tests found: the core did not start after
  dying in the middle of a download, and a magnet link without the size gave an empty file.
- Gnutella2: check by parts the files of more than 256 MB. The tigertree of Shareaza has 256 parts at most: in these
  files they are bigger than our blocks, so they are only checked at the end.
- HTTP: the command `http` didn't follow the redirections, and the download stayed paused with an error that didn't
  say why (`bad header`). `dllink` followed them, before it started the download. Added and done on 2027-01-02, in the
  branch `http-redirections`, also for a download that continues.

Then TLS, one library for all of it:

- HTTPS: in the trackers of BitTorrent, in the downloads of FileTP and in `web_infos`, and in the web interface.
  Done on 2027-01-02, in the branch `https-tls`, see below.
- The exceptions of certificates, with HTTPS: see below. They need messages for the GUIs, to agree with Sancho.
- Direct Connect: TLS for NMDC.

And the version 46 of the GUI protocol, moved to this version by the user on 2027-01-02. Its parts and their
format are approved, see below:

- The SHA-256 of the shared files: computed once and saved, and then sent to the GUIs.
- The options that wait for a restart.
- The state of the server: processor, memory, load and disks.
- The trackers of a download.

Also moved to this version by the user on 2027-01-02:

- The documentation: the old notes of `docs/` go to `docs/pending`, and it is written again from them, with a site in
  GitHub Pages. Started in the branch `docs-order`.
- A page of the web interface that says if the core works, for Docker and other programs. Not to be started until the
  user asks for it.

### Later, without a version

In no order, except where it says so, and Soulseek before the eDonkey server:

- Soulseek: port it or write it again.
- eDonkey server: see if it is worth recovering.
- Kademlia version 2, before Soulseek (decided). It is a big change (L): new messages, keys, and packets with
  obfuscation, with tests against aMule. Overnet is evaluated with it, see its proposal: its removal still needs
  an authorisation of its own.
- Direct Connect: see if ADC and ADCS are worth it.
- BitTorrent: see if the version 2 of the torrents is worth it.
- Gnutella2: IPv6, that Shareaza has.
- OCaml 5, then the GTK interface with lablgtk3: see below. The GTK interfaces were not built in 3.3.0, because Ubuntu
  26.04 doesn't have lablgtk2: decided on 2027-01-01 that they wait for lablgtk3. Proposed as the first of this list, because the
  last Ubuntu can't build the core with its own packages. When the interface can be built, remove the names and
  icons of OpenNap from it.
- Windows: what was phase 5.
- What `TODO.md` says: actions of the web interface with POST, and the eDonkey clients without SecureUserIdent.

#### OCaml 5 and lablgtk3

Asked on 2027-01-01. Ubuntu 26.04 has OCaml 5.4, and camlp4, `num` and lablgtk3 for it, but not OCaml 4 nor lablgtk2.
Today the core needs OCaml 4.14 from opam there, and the GTK interface can't be built with the packages. After both
changes the packages of the distribution would be enough.

1. OCaml 5 (L). CI stops at the first error, `Unbound module Genlex` in `tools/ocamlpp.ml4`, so there will be more:
   - `Genlex` (3 files) and `Stream` (7) are not in the standard library anymore: the package `camlp-streams` has them,
     or write them without it.
   - `Pervasives` (28 files), `String.lowercase` (71), `String.uppercase` (5) and `String.capitalize` (2) were removed.
     The numbers are of a search by text: some files can use a module of their own with that name.
   - `str`, `unix` and `threads` are in directories of their own.
   - The C stubs: names without `caml_`, pointers outside of the heap in values, and the threads. Not reviewed yet.
   - Turn on its job in `workflow.yml` first. Done when it passes the unit and end-to-end tests, and is required in CI. 4.14 continues to work.
     The oldest version accepted, 4.03 now, can have to go up: to decide then.
2. GTK interface with lablgtk3 (L). `src/gtk2` has about 25600 lines, 29 files use the widgets, and one uses librsvg.
   GTK 3 removed or changed some of these widgets. Done when it builds with the packages of Ubuntu, connects to a
   core and shows its downloads.
   - `src/gtk` (about 35700 lines, `oldgui` and `newgui1`) is for GTK 1: it is not part of this. To decide apart.

#### HTTPS

3.3.0 only says that it can't use it, checked by the end-to-end test `https`:

- The trackers with `https` are disabled. A torrent that only has trackers of these depends on DHT, and a private
  torrent doesn't use DHT: adding it gives a warning, in the answer, in the log and in the console of the GUIs of
  the users that can see it.
- An `https` address is refused with the reason, also after a redirection, and nothing is sent to it. Only a proxy
  (`http_proxy_server`) gets them, and it can use TLS by itself. The download of an `http` address (command
  `http`) that redirects to `https` stays paused, and only the log says why.

Since 3.4.0 it has TLS, with GnuTLS: OpenSSL 3 has a licence that is not compatible with version 2 of the GPL. It is
one module, `src/utils/net/tls.ml`, inside of `TcpBufferedSocket`, so the rest of the core doesn't see it, and Direct
Connect can use the same. `configure --disable-tls` leaves the core as in 3.3.0, and the test `no_tls` checks that.
The trackers, the downloads, the torrents by their address, `web_infos` and the web interface (`https_port`) use it.

Certificates that are not trusted: internal services use self-signed ones. Now they are always rejected, with the
reason. The other rules were decided by the user on 2027-01-01, and they come after this, in their own branch:

- They are rejected by default.
- A list of allowed sites, by host and port, each one with the SHA-256 of its certificate. The core only accepts
  that certificate, and it asks again if the certificate changes. It has no "any certificate" for a site.
- An option accepts all the certificates of all the sites, for laboratories and tests. It is off by default, and
  its text says that the connections are not safe with it. As any other option, only an administrator can change
  it, with the messages that already exist. While it is on, the log says it when the core starts.
- The error says the reason: unknown authority or self-signed, expired, or for another name.
- The core has no window to ask in: it needs a message for the GUIs, to show the certificate and to answer, and a
  command that does the same. The message is a new version of the GUI protocol, to agree with Sancho and to
  approve before it is written.

Sancho and the core would manage these exceptions in the same way: an exception can be only in Sancho, only in the
core, or shared by both. The format that Sancho uses, and that the core would take:

- The site is the host in lower case, a colon and the port, always with the port: `nas.local:443`. An IPv6
  address goes in brackets.
- What is accepted is the SHA-256 of the certificate of the site (DER), in hexadecimal in upper case, with a colon
  between the bytes. Sancho also has `*` for any certificate: the core refuses it, so such an exception can only
  be in Sancho.
- The option that accepts all the certificates of all the sites is separate, in Sancho and in the core.

To agree with the protocol:

- The exceptions of the core are for all its users, so only an administrator should see and change them.
- The core can receive another certificate than Sancho for the same site. A shared exception carries the SHA-256,
  and if the certificate that the core receives is another one, the core rejects it and asks again.
- Messages to list, add and remove exceptions, and one that tells the GUI about a rejected certificate, with its
  data. The draft sent to Sancho is below. Its numbers are only fixed when it is written.

| Message | From | Fields |
| --- | --- | --- |
| 82 | GUI | none: asks for the list |
| 83 | GUI | site, SHA-256 (strings): adds it, or changes the one of that site |
| 84 | GUI | site (string): removes it |
| 67 | core | the complete list (int16 with the number of elements): site and SHA-256 of each one. The answer to 82, and to all the admins after each change |
| 68 | core | a rejected certificate: site, SHA-256, its name, who signs it (strings), valid from and until (two int64, Unix time), reasons added (int32), text of the library (string), what for (int16), number of the download or -1 (int32) |

- The reasons of 68: 1 unknown authority, 2 self-signed, 4 expired, 8 not valid yet, 16 for another name, 32 not the
  one that is saved, 64 another one. What for: 0 tracker, 1 download, 2 web list, 3 another one.
- 68 is sent once for each site and certificate. The core keeps the last 50, and sends them when an admin connects.
- A user who is not an admin gets a 60 with reason 1. A site or SHA-256 that is not right, `*`, or a site that is not
  in the list: a 60 with reason 3 and the text.

#### SHA-256 of the shared files

To compare a file with the SHA-256 that its web site publishes. The networks don't use it to search or to
download. Nothing is written yet. Size M.

When it is computed (decided on 2026-12-31):

- Shared files: the first time, for each one that has no SHA-256 saved. It is done again only when the size or
  the date of the file change.
- Downloads: one more step at the end, after the file is moved to the incoming directory, for all the networks
  (`file_try_commit` in `commonInteractive.ml`). The file is finished and shared without waiting for it. If the
  core stops before the end, the file is a shared file without SHA-256 at the next start, and it is done then.

How (proposal):

- The code of SHA-256 is already in `passwordHash_c.c`: move it to a file of its own, and add it to the hashing
  thread (`commonHasher_c.c`).
- That thread has only one queue, also used to verify the downloads. So the file is read in parts, keeping the
  state between them, and the verifications go first: a file of some GB must not delay them. The first start
  with many shared files reads all of them once.
- A new shared file of eDonkey is read anyway for its ed2k hash: both could be done in the same read. A
  download is not read again for ed2k, so its SHA-256 needs a complete read.
- It is saved with the name, size and date of the file in one place for all the networks. Today there is none:
  eDonkey has `shared_files_new.ini`, and BitTorrent nothing.
- An option to turn it off, for slow computers or disks: `share_compute_sha256`, on by default. When it is off,
  the ones already saved are still sent.
- Torrents with several files: one SHA-256 for each file, that the message of a shared file can't carry.
  First only the shares that are one file.
- Interfaces: version 46 of the GUI protocol, see below.
- Tests: known values, a file that changes, the core stopped in the middle, a download that is verified at the
  same time, and the value after a restart without reading the file again.

#### Version 46 of the GUI protocol

For 3.4.0. Until 2027-01-01 it was called 45: that number is now for the availability of the options, in 3.3.0.
It had four parts. The first two were approved on 2026-12-31 and the others on 2027-01-01. All of them
are agreed with Sancho. Started on 2027-01-02, when the user asked for it. The four parts are done, and
since that day in `release-3.4.0`. Tested with the real Sancho on 2027-01-02, without any change of format. The same
day the user added the part 5, because 3.4.0 is not published yet: it is done, and not tested with the real Sancho
yet. The formats below are the ones of the code:

| Part | What changes in the protocol |
| --- | --- |
| 1. SHA-256 of the shared files | one more uid in 48; 48 and 35 sent by the core by itself |
| 2. Pending restart | one more field in 36 and 38, after the one of 45; new message 63 |
| 3. State of the server | new messages 64 and 65, and 79 and 80 from the GUI |
| 4. Trackers of a download | new messages 66, and 81 from the GUI |
| 5. The `.torrent` of a download | new messages 69, and 85 from the GUI |

The versions up to 45 don't change: a GUI that speaks one of them gets the same as today.

##### Part 1: SHA-256 of the shared files

Older interfaces can fail with a type of uid that they don't know, so they don't get it.

- Message 48 (a shared file): the same fields. If the SHA-256 is known, the list of uids has one more at the end,
  `urn:sha256:` and 64 hexadecimal digits in lower case. If it is not known, nothing is added: a 48 without it
  means that there is none.
- When a SHA-256 is ready, the core sends the complete 48 of that file by itself, to the users that can see the
  uploads. Until now a 48 is only sent after the login and as an answer to 49. The event for it
  (`Shared_info_event`) exists, but nothing uses it.
- Message 35 (`Shared_file_unshared`, the number of the shared file): sent when a file is not shared anymore,
  because it changed or was removed. It is in the protocol, but no core sends it. The new contents of a file that
  changed come with another number. The core sees the change in the next look at the directories.
- BitTorrent: no SHA-256 in this version. Its `urn:sha1:` is the info hash of the torrent, not the SHA-1 of a file.
- The uids of the downloads and of the results of searches don't change.

##### Part 2: pending restart

Asked by the user on 2026-12-31. Some options are only used when the core starts: ports, addresses, `run_as_user`,
some intervals. They have a mark in the code (`option_restart`), but only the web interface shows it.

- Messages 36 and 38 (an option): one more field at the end, after the availability of 45, int8, 1 if the option needs a restart and 0 if not.
- Message 63, new, from the core to the GUI: the options that wait for a restart. A list (int16 with the number of
  elements), and for each one three strings: the name as in 36 and 38, the value in use, and the new value.
  From the GUI to the core there is already another 63: say it in `guiProto.ml`.
- It is always the whole list. Empty means that nothing waits.
- It is sent after the login, after all the 36 and 38 and even if it is empty, and each time that the list changes.
  If an option changes, its message 1 goes before.
- Only for admins. They already get the values of all the options in 1, 36 and 38, so no value is hidden in 63.
- The core notes the value of these options when it starts, and compares: an option that gets its old value again
  leaves the list. It works for a change made from any interface, and for a GUI that connects later.
- A command `restart_pending` gives the same list to admins, for telnet, the web interface and the programs that
  don't use the GUI protocol. The web interface shows a warning if the list is not empty.
- Known limit: turning a network off and on can already use its new port, but the option stays in the list until the
  restart.
- The marks were checked. `save_options_delay`, `download_sample_rate` and `remove_old_servers_delay` had it and didn't
  need it. `create_mlsubmit` and the port of Direct Connect needed it and didn't have it.
- With older cores Sancho uses its own list. It knows that the core was started again by its uptime in the message 59
  (`BasicSocket.start_time`): tell its developers before changing it.

##### Part 3: state of the server

For a page of the GUIs, only for admins. Today a part of it is only in the text of `sysinfo`, `diskinfo` and
`bw_stats`, and the rest doesn't exist. Integers are int32 if nothing else is said, and -1 is a value that the core
can't know.

- Message 79 from the GUI, without fields. The answer is a 64, only for that GUI:
  1. seconds since the core started
  2. seconds since the computer started
  3. system (string), "" if it is not known
  4. number of processors
  5. milliseconds of a clock that only goes forward (int64)
  6. milliseconds of CPU that the core has used since it started (int64)
  7. milliseconds of CPU that all the processors have used since the computer started (int64)
  8. load of 1, 5 and 15 minutes, by 100 (three int32)
  9. bytes of memory of the core (int64)
  10. bytes of memory of the computer: total and available (two int64)
  11. open connections, and their maximum (two int32)
- The core gives totals and no percentages: the GUI subtracts two answers. So two admins with the page open don't
  change what the other one sees, and the core keeps nothing.
- Message 80 from the GUI, without fields. The answer is a 65: a list (int16 with the number of elements), and for each
  directory its path (string), its use (int16: 0 downloads, 1 finished, 2 settings, 3 log), the number of its disk
  (int32), and the total and free bytes (two int64). Two directories with the same number are on the same disk; the
  number is only valid in that message.
- The disks are asked in a C thread, as the hashes: a network disk that doesn't answer would stop the core. After 10
  seconds without an answer its sizes are -1. Another 80 in the meantime gets the same answer. Without that thread, 80
  and 65 are not added.
- A user who is not an admin gets a 60: opcode 79 or 80, reason 1, number -1, and no option.
- New fields can only be added at the end of 64. The elements of 65 don't change.
- Linux: everything comes from `/proc`. In a container, the CPU, the memory and the load are normally the ones of the
  machine. Windows and macOS: 2, 4, 7, 9 and 10 need new C code, and are -1 until it is written. Windows has no load.
  None of this is tested.
- Sancho asks with 79 about every 10 seconds while the page is open, and with 80 when it opens, with a button, and at
  most every 5 minutes.

##### Part 4: trackers of a download

For the details of a torrent, only when a GUI asks. Today only the command `vd` and the web interface show them.

- Message 81 from the GUI: the number of the download (int32). For the users that can see it.
- Message 66, the answer, only for that GUI:
  1. number of the download (int32)
  2. result (int16): 0 right, 1 it is not a torrent, with an empty list
  3. a list (int16 with the number of elements). For each tracker:
     - address (string), and if it is complete (int8: 1 complete, 0 cut)
     - state (int16), see below
     - reason of the error (int16), and its text (string, "" if there is none)
     - failures in a row (int32)
     - seconds since the last answer, and until the next planned request, 0 if it is due (two int32)
     - seeds, clients that are not complete, times completed, and addresses in the last answer (four int32)
- A number that the core doesn't know is -1. Times are in seconds, not dates: the clocks can be different.

| State | | Reason | |
| --- | --- | --- | --- |
| 0 | in use | 0 | none |
| 1 | trackers are off in the core (`use_trackers`) | 1 | the host is not found |
| 2 | https is not supported | 2 | no connection, or it was cut |
| 3 | type not supported | 3 | HTTP error: its code is the text |
| 4 | it failed, and will be tried again | 4 | empty answer |
| 5 | it failed too many times (`tracker_retries`) | 5 | the answer is not understood |
| 6 | put aside without a good answer; used again if there is no other | 6 | the tracker says it, in the text |
| 7 | certificate rejected, since 3.4.0 | 7 | another one, in the text |

- The address of a private tracker can have the personal key of the user. It is only complete for the owner of the
  download and the admins. The other users of its group get the protocol, host and port, and no text of the tracker,
  that could repeat the key. `vd` and the web interface do the same: today they show the complete address to
  everybody that can see the download.
- A user who can't see the download gets a 60: opcode 81, reason 1 and its number. It is the same if the download
  doesn't exist, except for an admin: reason 0. So there is always an answer.
- Before, without a change of format, the core has to know it:
  - A HTTP or UDP tracker that doesn't answer (DNS, connection, HTTP error) is not noted: it stays as in use.
  - The seeds and other clients that an UDP tracker says are read and not kept.
  - 0 and "it did not say it" are the same now.
- It doesn't depend on TLS nor on the other parts.

##### Part 5: the `.torrent` of a download

Approved by the user on 2027-01-02. Sancho saves it in the computer of the user.

- GUI to core, 85: kind (int16), 0 a download and 1 a shared file, and its number (int32).
- Core to GUI, 69: the kind and number of the request, the result (int16), and only with the result 0: private (int8),
  name of the file (string), its length (int32) and its bytes.
- Results: 0 right, 1 it doesn't exist or is not of BitTorrent, 2 there is no `.torrent` yet, 3 it can't be read, 4 it
  has more than 8 MB.
- A download: only its owner and the admins. The file has the complete addresses of the trackers, and the group doesn't
  get them in the part 4 either. A shared file: only the admins. The others get a 60 with reason 1.
- The core of this version says 69 and 85 in its first message. The cores of the tests before this part say 66 and 81.

##### Tests of the version 46

- Each message is written and read again (`tools/tests.ml`), and a GUI with version 45 gets the same bytes as today.
- End to end: the list of 63 after a change from a GUI, the web interface and the console, after going back, after
  connecting again, and empty after the restart. A user who is not an admin gets nothing.
- End to end: 64 and 65 against what `/proc` and `df` say, the refusal for a user who is not an admin, and a disk that
  does not answer while the core continues with its work.
- End to end: 66 with simulated trackers, HTTP and UDP: one that answers, one that refuses, one that is not there and
  an https one. What the owner, an admin, the group and another user get, also with `vd`. A download that is not a
  torrent, and one that doesn't exist.
- End to end: 69 compared with the original file, and each one of its results and rights (`torrent_file`).
- With Sancho, before it is closed.

Order
-----

Phases 1 to 4 are done, and phase 5 is for a later version. 3.2.2 and 3.3.0 are released.

Decisions
---------

Taken on 2026-12-30:

1. Passwords: going back to 3.2.x means setting them again. Keeping the MD4 would keep most
   of the problem.
2. CSRF: the token is checked by default.
3. Windows goes to 3.3.1 if it is the last thing missing. Changed the next day, see below.

Taken on 2026-12-31:

1. The table of "Protocols": FastTrack off by default, OpenNap and OpenFT removed, the others are kept.
2. 3.2.2 stays as it is: the fixes found while working in 3.3.0 are not taken to it.
3. Windows is not in 3.3.0, and has no version yet.

Taken on 2027-01-01:

1. Gnutella and Gnutella2 are built by default, but a new installation has them turned off. Each user turns them on
   if they want them.
2. The trackers of a download are the part 4 of the version 46 of the GUI protocol.
3. The complete address of a tracker is only for the owner of the download and the admins.
4. The core only accepts certificates by their SHA-256, and has an option to accept all of them, for laboratories,
   that is off by default.
5. The exceptions of certificates wait for TLS in the core.

Not in this plan
----------------

What is in "Later, without a version".

Added after the first version of the plan: version 44 of the GUI protocol, to manage users and groups. Its
messages are described in `src/daemon/common/guiProto.ml`.

Version 45, asked on 2027-01-01 and agreed with Sancho: messages 36 and 38 say if an option is available. The switches of
networks that were not built are sent as before, and now a GUI knows why they are off. Before, the plan was not to send
them. The format is in `guiProto.ml`, and `missing_network` tests it. Done in eba0c79d.
