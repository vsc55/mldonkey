Modules kept but not built
==========================

These directories stay in the sources on purpose. They are not dead code: don't remove them
in a cleanup, and don't include them in general refactorings. They are not built, no option of
configure enables them, and nobody maintains them.

Checked in December 2026 by trying to build them with OCaml 4.14.

| Directory | What it is | Lines | The network | Builds? |
| --- | --- | --- | --- | --- |
| `src/networks/soulseek` | client of Soulseek | 2797 | active, with clients in development | no |
| `src/networks/server` | server of eDonkey | 5618 | active | no |
| `src/networks/opennap` | client of OpenNap (Napster) | 5389 | see Plan-3.3.0.md | no |

Soulseek
--------

**State.** Incomplete and abandoned. `SOULSEEK=no` is fixed in `config/configure.in`. With
`yes`, 4 of its 9 modules build; `slskProtocol.ml` and `slskComplexOptions.ml` don't. The first
error is the change of `string` to `bytes` of OCaml. The errors of the modules that depend on
them are not known.

**Dependencies.** Only the common layer (`Common*`, `CommonSwarming`) and the network library.
No other network uses it. Outside of its directory there are: the lists of `config/Makefile.in`,
`enable_soulseek` and the kind `slsk_boot` of `web_infos` in `commonOptions.ml`, and the icons
and names of the GTK interfaces.

**Known limits.**

- Login: it sends user, password and the version 156. The current protocol also wants the MD5 of
  user and password, and a minor version.
- The answer to join a room is not read.
- It can't answer a search, nor send its list of files or the content of a directory
  (`not implemented` in `slskProtocol.ml`): it can't share.
- The distributed search is not there.
- The list of servers comes from `http://www.slsknet.org/slskinfo2`. Not checked if it exists.

**To recover it.** First decide if it is better to port it or to write it again: what can be
reused is the structure of the plugin and part of the encoding of messages. References:

- [Nicotine+](https://github.com/nicotine-plus/nicotine-plus) (GPL 3 or later) has a description
  of the protocol in `doc/SLSKPROTOCOL.md`.
- [slskd](https://github.com/slskd/slskd) (AGPL 3).

MLDonkey is GPL 2 or later. Code of these projects would change the license of the whole
program: use them to learn the protocol, and check the license before copying anything.

eDonkey server
--------------

**What it is.** A server like the ones in the list `server.met`: clients connect to it, it
indexes their files, and answers their searches and requests of sources. It is historic and
experimental. It is a different thing from:

- the core `mlnet`, that doesn't include it;
- the eDonkey client, in `src/networks/donkey`, that also has the connections to servers;
- the web interface, telnet and the protocol of the GUIs, in `src/daemon/driver`.

**Structure.**

| Module | Work |
| --- | --- |
| `serverMain` | the network `Donkey:server`: start, commands |
| `serverClients` | TCP connections of the clients |
| `serverUdp` | requests by UDP |
| `serverIndexer` | search by words |
| `serverLocate` | sources of each file |
| `serverSubscriptions` | searches that stay open |
| `serverServer`, `serverMessages` | groups of servers that work together, with a protocol of their own |
| `serverTypes`, `serverGlobals`, `serverOptions`, `serverLog` | data, options and log of requests |

**State.** `config/Makefile.in` doesn't have it. When it was last built is not known.
With the compiler called by hand only `serverTypes.ml` and the two `.mli` build. The others fail
because of old uses of the options (`define_option` with a file instead of a section, and
`enable_server`, that doesn't exist anymore), of `string` instead of `bytes`, and of a function that is in another module now (`get_md4`), or
because they depend on one that fails.

**Dependencies.** The common layer, and of eDonkey `donkeyMftp`, `donkeyProtoCom`,
`donkeyProtoServer`, `donkeyTypes` and `donkeyComplexOptions`: a change in these doesn't warn
that the server uses them. Nothing uses the server.

**Known limits.** By default 200 clients and 1000 files. It was never reviewed for security: a
server reads messages of anybody.

**To recover it.** Port it to the current options and `bytes`; decide if it is a program of its
own (better, `mlnet` doesn't need it) or a network; limits and a security review like the one of
the other networks (`Audit-3.2.2.md`); tests with the core and with aMule.

OpenNap
-------

**State.** Doesn't build: the errors are in `napigator.mll`, `opennapProtocol.ml` and others, also
`string` and `bytes`. No other network uses it. Its removal is waiting for a decision, see
`Plan-3.3.0.md`.
