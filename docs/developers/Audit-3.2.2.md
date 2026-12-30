Security and robustness review for 3.2.2
========================================

Review of the existing code, after the fixes of the first security advisory. Each row is
one commit; its message has more details. The lines are the ones of that commit
(`git show <commit>`), and can move later.

No format of a protocol changes, the GUI protocol included, and there are no new
dependencies.

Common code
-----------

| Commit | Files and lines | Cause | Consequence | Fix |
| --- | --- | --- | --- | --- |
| 4b6bdc7c | `ip.ml` 157, `stubs_c.c` 463-488, `commonGlobals.ml` 856 | the parser ignored what follows the address, and took numbers up to 999 | the core talked to a wrong address, also of this host; a mask over 32 bits in `allowed_ips` let everybody in | strict parser |
| 85cfd2ae | `commonHasher_c.c` 101-284, `stubs_c.c` 515-856 | negative lengths; results read without their mutex | reads after the end of a buffer, wrong hashes on ARM | check the lengths, take the mutex |
| 35597d97 | `CryptoPP.cc` 61-216 | only the exceptions of CryptoPP were caught, lengths not checked | a key of a client could stop the core or write after a buffer | catch all, check the lengths |
| ebbd804a | `zlibstubs.c`, `bzip2stubs.c`, `gdstubs.c`, `magiclib_stub.c`, `charsetstubs.c` | memory not freed after an error, results not checked | some 40 KB lost for each wrong stream, crash with a full disk | finalizers, check the results |
| e361a444 | `upnp_stubs.c` 165 and next | list shared by two threads without a common lock | use of freed memory, the core waited for the router | one mutex and a condition, the thread uses a copy |
| 0a60b775 | `misc.ml` 56-119, `misc2.mlcpp`, `zip.ml` 277-345, `zlib.ml` 124, `geoip.ml` 234-381, `ip_set.ml` 402 | all the entries of an archive were extracted with their names | a downloaded zip could replace the configuration | extract one entry, to a temporary name, with a limit |
| 43bef29a | `commonBlocking.ml` 51-122 | the list was removed before the new one was read | no blocklist after a failed download | keep the current one |
| 92b303af | `unix2.ml` 99-243, `commonMain.ml` 31 | `exit` when a directory can't be used | a full disk or a long name in a torrent stopped the core | exception when the core already runs |
| 8bc32f60 | `tcpBufferedSocket.ml`, `udpSocket.ml` 54-91, `mailer.ml` 79-279 | errors before the end of the connection | sockets lost, tables without a limit | close them, limits |
| 5002df3e | `tcpBufferedSocket.ml` 616 | a read could get more data than the buffer has room for | data lost in fast connections: HTTP and large eDonkey files never finished; with 8bc32f60 the connection was closed | read only what fits |
| 8d2f07f1 | `http_client.ml`, `http_server.ml` 826-962, `fileTPFTP.ml`, `fileTPHTTP.ml`, `fileTPClients.ml` 350 | timeouts ignored, characters of a URL not checked | sockets kept for ever, headers added to a request | time limits, encode or refuse |
| 7d00ba84 | `options.ml4` 831, `driverMain.ml` 259, `commonOptions.ml` 1858 | files created with the default permissions | the other users of the machine could read passwords | private from the start |
| 8e4914ca | `xmlParser.ml` 20-112 | recursion and quadratic time | a document of the network could stop the core | at most a number of levels, linear time |

Interfaces and users
--------------------

| Commit | Files and lines | Cause | Consequence | Fix |
| --- | --- | --- | --- | --- |
| 29084370 | `driverInteractive.ml` 1195-1657, `driverCommands.ml` 512 and next, `dcInteractive.ml` 148-294, `bTInteractive.ml` 616, 1151, `fileTPInteractive.ml` 171 | texts of others written raw in the pages | scripts in the web interface | escape them |
| b5cbddf1 | `driverInterface.ml`, `driverControlers.ml`, `driverCommands.ml`, `driverMain.ml` 615-638, `guiDecoding.ml` | checks missing in some messages, no limits before the login | options, searches and files of other users; passwords in the log; groups of root with `run_as_user` | the same checks everywhere, limits, `initgroups` |
| c40867db | `commonInteractive.ml` 214-330, `driverCommands.ml` 3269, `driverInterface.ml` 238-1443 | the error of a commit was only in the log | the user believed that the file was saved | tell why, in the console and in the answer |
| 4ba5ecb2 | `commonInteractive.ml` 89-345, `commonComplexOptions.ml` 983-1042, `unix2.ml` 99-245 | with `auto_commit`, an impossible commit was logged every 10 seconds; some errors had the random name of a temporary file | the log grew without end; the message of the GUIs was repeated with a read-only file system | log only a new reason, errors without that name |

Networks
--------

| Commit | Files and lines | Cause | Consequence | Fix |
| --- | --- | --- | --- | --- |
| 6a94a51d | `bTTorrent.ml` 76-339 | sizes of a torrent not checked | a small torrent used all the memory | check them before their use |
| c6fd137c | `bT_DHT.ml`, `kademlia.ml` 189-428 | messages not checked, no limits, short tokens | memory; packets to this host | checks, limits, SHA1 tokens |
| 65e33a49 | `bTTracker.ml` 122-494 | addresses compared with `!=` | one more entry for each announcement | compare the values, limits |
| 651b0cc6 | `bTClients.ml`, `bTGlobals.ml` 157, 307 | sizes and requests of the peers not limited | memory; magnet links waiting for ever | limits, try with other peers |
| 21767df6 | `bTClients.ml` 1310, `bTProtocol.ml` 446-520 | Choke removed the pieces of a client, Unchoke did not add them | nothing more was downloaded from that client, and nothing at all from another MLDonkey | add them again |
| 340ffd6b | `donkeyGlobals.ml` 296, 451, `donkeyComplexOptions.ml` 300, `donkeyClient.ml` 1568 | one more hash than blocks in files of an exact number of blocks | assert: these files were never finished | ignore the hash of the empty block |
| cda42e17 | `donkeyClient.ml` 947, 1486, 2020, 2690 | the MD4 of the only block was not asked for; the list of parts of the other clients has an empty one more | the same files were not downloaded, or stayed at 100% | ask for it, ignore the empty part |
| 533ced97 | `donkeyProtoClient.ml`, `donkeyProtoServer.ml` 223-1131, `donkeyProtoKademlia.ml` 370-492, `donkeyOvernet.ml` 961-1171, `donkeyMftp.ml` 181 | recursion on the length of a message, sizes when uncompressed | a message could use all the stack or memory | iterate, limits |
| 94b656e1 | `donkeyServers.ml` 261-378, `donkeyUdp.ml` 222 | only the first line of a server message was marked | a server could write lines that looked like ours | mark every line, 64 KB |
| 992284d9 | `donkeyClient.ml`, `donkeyGlobals.ml` 783, `donkeyReliability.ml` 220 | several identities for one client | the others could not connect | one MD4 for each client, limits |
| 83888510 | `dcClients.ml` 623-1439, `dcServers.ml` 172-445, `dcGlobals.ml` 462, `dcShared.ml` 138 | addresses and ranges not checked | connections to this host, slots never free | checks, limits |
| 8aa92133 | `fst_crypt_ml.c` 84-228 | no bounds in the stubs, use after free | crash or damaged memory | `Invalid_argument` |
| aff31855 | `commonUploads.ml` 337, `gnutellaClients.ml` 152-227, `dcGlobals.ml` 90 | hashes of a client used without a check, one block too many | good blocks refused; wrong root in Direct Connect for files of an exact number of MB | compare the root, one function for the number of blocks |
| 4cbf992c | `g2Proto.ml` 775-1131, `g2Handler.ml` 53-291, `gnutellaProtocol.ml` 119-135 | nesting and size not limited, replies to any UDP address | memory; large replies sent to a third host | limits, queries only over TCP |
| 56dfc685 | `gnutellaClients.ml` 337-1120, `gnutellaServers.ml` 583, `fasttrackServers.ml` 196, `fasttrackHandler.ml` 127, 158 | states of a connection not handled, push looked for with a wrong port | clients lost for ever, a new object for each push, pushes never worked | release them, look for the client that was asked |

`gnutellaClients.ml` is also the source of the Gnutella2 and FastTrack modules.

Checks
------

- Builds on Ubuntu 24.04. OCaml 4.14.1: all the networks, default options with gd and
  libmagic, `-std=gnu2x`, the tools and the bytecode version. OCaml 4.03.0: all the
  networks, and the tests.
- `tools/tests.ml` has tests for the parsers, limits and permissions. Some fixes were
  removed on purpose to see that the tests fail without them.
- Two end-to-end tests with a running core: users and permissions in telnet, web and GUI,
  trackers and mails.
- Downloads between two cores in different containers, comparing the MD5 of the files:
  eDonkey (1000 bytes, one block, two blocks, and two blocks and a part), BitTorrent with
  the tracker of MLDonkey, and HTTP. Before the fixes only the file of 1000 bytes arrived.
- A magnet link with two simulated clients, one of them with false data.
- UPnP with a false router on the same machine, with the address and thread sanitizers.
- `run_as_user`: user and groups of the process in `/proc`. Memory after 60000 zlib
  streams, two thirds of them wrong.

The changes in Direct Connect, Gnutella, Gnutella2 and FastTrack have tests only for their
functions, and the ones in Kademlia, Overnet and the DHT too. In the real networks,
only the connection to three eDonkey servers was tried, with a low ID: no download. Nothing
was tried with other clients.

Not done
--------

- MLDonkey asks for the torrent of a magnet link, but doesn't send it to others.
- See `TODO.md`: CSRF tokens, password hashes, open sessions after a change of password,
  NAT-PMP, the `ip` argument of the tracker, eDonkey clients with the same MD4.
- Windows: the stubs of `src/config/mingw` and its CI job.
- Options of the compiler to harden the programs.
- `os_ftruncate` ignores the result of a write; the emulation of sparse files is not used.
- With `run_as_user`, the directories created before the change of user belong to root, and
  the backup of the options fails.
- Files not reviewed in detail: `commonMultimedia`, `commonPictures`, `commonBitzi`,
  `giftParser`, `guiEncoding`, `terminal`, `gettext`, `donkeyImport`, `*Pandora`,
  `*Supernode`. Not built: `opennap`, `soulseek`, `openFT`, `src/networks/server`.
