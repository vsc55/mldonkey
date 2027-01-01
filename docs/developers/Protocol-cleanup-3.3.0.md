Clean-up of protocols in 3.3.0
==============================

What was removed on 2026-12-31, how it was checked and how to bring it back. The reasons and the
decisions about each network are in [Plan-3.3.0.md](Plan-3.3.0.md), and the modules that are kept
without building them in [Unbuilt-modules.md](Unbuilt-modules.md).

Summary
-------

| State | Protocols or modules |
| --- | --- |
| On by default | eDonkey, BitTorrent, Direct Connect, FileTP (HTTP, FTP, SSH) |
| Built, and turned off until the user turns them on | Overnet and Kademlia. Gnutella and Gnutella2 too since 2027-01-01, after this clean-up: before they were not built by default |
| Not built by default | FastTrack (since 3.3.0) |
| Kept, not built | Soulseek, eDonkey server |
| Removed | OpenFT, OpenNap, `donkeySupernode`, `commonBitzi` |

From the state before (see "How to bring it back") to the removal of OpenNap: 29 files removed, 4 added and
30 changed, 569 lines added and
14708 removed, with the documentation. No external dependency was removed.

Files removed:

- OpenFT: `src/networks/openFT/` (`openFTClients`, `openFTComplexOptions`, `openFTGlobals`,
  `openFTInteractive`, `openFTMain`, `openFTOptions`, `openFTProtocol`, `openFTServers`,
  `openFTTypes`), `docs/OpenFT.txt` and `docs/OpenFT-nodes.txt`. Also its options, its switch in
  configure and its texts in the translations.
- OpenNap: `src/networks/opennap/` (`napigator`, `opennapClients`, `opennapComplexOptions`,
  `opennapGlobals`, `opennapInteractive`, `opennapMain`, `opennapOptions`, `opennapProtocol`,
  `opennapServers`, `opennapTypes`, `winmx_xor_c.c`), `docs/napster-protocol.txt`,
  `docs/napster-undocumented-messages.txt`, `docs/opennap-readme.txt` and `docs/slavanap.txt`. Also its
  option, its switch in configure and its text in the translations.
- `src/networks/donkey/donkeySupernode.ml`
- `src/daemon/common/commonBitzi.ml`

What stays of OpenNap: its names and icons in the GTK interfaces (`src/gtk`, `src/gtk2`, `icons`), because
they could not be built to check the change (Ubuntu 24.04 doesn't have lablgtk2), and an example in the
text of the option `upload_power` of eDonkey.

Commits
-------

All of them, except the one of OpenNap, are in the merge `5ff21a92fa39ce6bd573a4721d023b6ed5deac8f`. The hashes are valid while the
history is not rewritten: after a rebase or a squash, look for the titles.

| Commit | Title | Files | Added | Removed | Build | Tests | Revert |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `e28c6e19` | Core: keep the downloads and friends of a network that is not built | 6 | 146 | 17 | ok (1) | its own, ok (1) | conflicts in its test, don't revert it alone |
| `f7e29a85` | FastTrack: off by default | 8 | 68 | 45 | ok, 3 configurations | unit, end-to-end 13 of 13 | clean |
| `896c031c` | Document the modules that are kept but not built | 2 | 100 | 1 | only text | only text | conflicts (2) |
| `2d4ad6c1` | Remove OpenFT | 25 | 0 | 4601 | ok, 3 configurations | unit, end-to-end 13 of 13 | clean after the one of OpenNap; alone, conflicts (4) |
| `d4c59f2c` | eDonkey: remove the module of supernodes | 2 | 0 | 200 | ok | unit, end-to-end 12 of 13 (3) | clean |
| `63561d5c` | Remove the queries to Bitzi | 2 | 0 | 260 | ok, 3 configurations | unit, end-to-end 12 of 13 (3) | clean |
| `7f43d871` | Plan of 3.3.0: decisions about the protocols | 6 | 134 | 22 | ok, 3 configurations | unit, end-to-end 13 of 13 | conflicts (2) |
| `ecca3929` | Plan of 3.3.0: results of the final checks | 1 | 6 | 2 | only text | only text | not tried |
| `9c5a1466` | Remove OpenNap | 34 | 3 | 9568 | ok, 3 configurations | unit, end-to-end 13 of 13 | clean |

1. Built on top of an older build, with the test `missing_network`, and with a core that lost Gnutella
   and got it back. All the tests were run on the next commit.
2. Only in documentation: `CLAUDE.md` and `Unbuilt-modules.md` for the first one, `Plan-3.3.0.md` for the
   second one.
3. `magnet` failed while other things were running in the same computer. Repeated alone it passed
   every time. It also fails sometimes with the code before the clean-up.
4. In `CLAUDE.md`, `config/configure.in` and `config/configure`: the lines of OpenNap were next to them. Keep
   only the lines of OpenFT, and run `cd config && autoconf`. Done once to check it: it builds and the unit
   tests pass.

The three configurations are the default one, `--enable-minimum=all`, and the default one with Gnutella,
Gnutella2 and FastTrack.

`f7e29a85`, `2d4ad6c1` and `9c5a1466` build without `e28c6e19`, but need it at run time: without it, the core doesn't
start if `files.ini` has a download of a network that is not built. Don't revert it alone.

How to bring it back
--------------------

The branch `pre-3.3.0-protocol-cleanup` (commit `7a51f65c1efa0cad1e57f814289a6f122e650cd1`) has the sources
before the clean-up. Nothing is committed to it.

To see a file as it was, without changing anything:

```sh
git show pre-3.3.0-protocol-cleanup:src/networks/openFT/openFTMain.ml
```

To bring back one thing:

| What | Command |
| --- | --- |
| OpenFT | `git revert 2d4ad6c1d3e5b979a22ef70138fc26c28e3fc050`, with conflicts (4) |
| OpenFT and OpenNap | `git revert 9c5a1466a70ebfdb1d2531418d51e1d385c97775 2d4ad6c1d3e5b979a22ef70138fc26c28e3fc050`, without conflicts |
| OpenNap | `git revert 9c5a1466a70ebfdb1d2531418d51e1d385c97775` |
| `donkeySupernode` | `git revert d4c59f2ce6a903cd34620210ca2eb9fbb4e74edb` |
| `commonBitzi` | `git revert 63561d5c4e6b23d21a234d15a996d5105b255403` |
| FastTrack on by default | `git revert f7e29a857a42a45157716016b9c1ffc88010464b`; to have it only in one build, `--enable-fasttrack` |
| Everything | the one of OpenNap, `2df29757` (this document), and then `git revert -m 1 5ff21a92fa39ce6bd573a4721d023b6ed5deac8f` |

All of them were tried from the commit that removes OpenNap. The removed files come back identical, the
default configuration builds and its unit tests pass (OpenNap: its revert gives exactly the sources that
were tested before removing it). After "everything" the sources are the same as in that branch. Later changes
in the same files, like the ones of this document, can give conflicts. OpenFT and OpenNap come back as they
were: they don't build.

Before and after
----------------

Before is that branch, after is the commit that removes OpenNap. Ubuntu 24.04, OCaml 4.14.1, gcc 13.3, with `--enable-debug
--enable-upnp-natpmp` except in the minimal configuration.

| | Before | After |
| --- | --- | --- |
| Source files in `src` | 566 | 543 |
| Lines in `src` | 239390 | 230798 |
| Bytes in `src` | 8511034 | 8241401 |
| `mlnet`, default | 19131504 bytes | 18050424 bytes |
| `mlnet`, with Gnutella, Gnutella2 and FastTrack | 20762632 bytes | 20728320 bytes |
| `mlnet`, minimal | 13093920 bytes | 13065400 bytes |
| Warnings: default, with the three networks, minimal | 264, 378, 193 | 254, 378, 193 |
| Shared libraries | 36 | 36 |
| Unit tests that fail | 0 | 0 |
| End-to-end tests | 12 of 12 | 13 of 13 |
| Tests with other programs | 4 of 4 | 4 of 4 |

Most of the difference in the default `mlnet` is FastTrack, that is not in it now. OpenFT and OpenNap were
not built: only their options and switches change the size. The time to build was not measured well enough to compare it, and
the speed of the core was not measured.

The tests with other programs are `amule`, `torrent_clients`, `direct_connect` and `gnutella`.

Not checked
-----------

- A complete download in Gnutella2, any transfer in FastTrack. The real networks were tested later, see 4.2 in
  the plan.
- Downloads by FTP and SSH.
- The GTK interfaces, Windows, macOS and CI.
- `make mlnet.static`: it doesn't link, before and after the clean-up. See the plan.
