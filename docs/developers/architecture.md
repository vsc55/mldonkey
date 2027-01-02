# Architecture

How the sources of `mlnet` are organized, for somebody who wants to change them. How to build them and run the tests is in the [README](../../README.md#build) and in [CLAUDE.md](../../CLAUDE.md).

`mlnet` is written in OCaml, with some parts in C and C++. It is one process with one thread of OCaml, and everything in it is done by events: something arrives from a connection, or a timer ends.

## Layers

Each layer only uses the ones above it. It is also the order in which their modules are linked and started, that is the one of the lists `*_SRCS` of `config/Makefile.in`.

| Layer | Directory | What it has |
| --- | --- | --- |
| Libraries | `src/utils/` | `cdk/` adds functions to the standard library (`String2`, `Unix2`...), `lib/` has hashes, options and access to files (`Unix32`), `net/` has the event loop and the sockets. What depends on the system is in `src/config/` |
| Common | `src/daemon/common/` | what all the networks share: files, clients, servers, searches, users, options (`Common*`), and the GUI protocol (`Gui*`) |
| Networks | `src/networks/<name>/` | one plugin for each network |
| Driver | `src/daemon/driver/` | the start, the command line, and the interfaces: telnet, web and GUI |
| Main | `src/daemon/common/commonMain.ml` | runs the hooks of the start, and enters the event loop |

```mermaid
flowchart TB
    M[commonMain.ml: start] --> D
    D[Driver: telnet, web, GUI, command line] --> C
    subgraph N [Networks]
        direction LR
        N1[bittorrent]
        N2[donkey]
        N3[fileTP]
        N4[...]
    end
    N --> C[Common: files, clients, searches, users, GUI protocol]
    C -.->|tables of functions<br>that each network fills| N
    C --> U[Libraries: event loop, sockets, files, hashes]
```

A network doesn't know the others, and the common layer doesn't know which networks there are.

## The event loop

`BasicSocket.loop` waits with select or poll until there is something to do, and calls the function that was given for it:

```mermaid
flowchart LR
    W[Wait: select or poll] -->|data arrive,<br>or it can write| S[Handler of<br>that connection]
    W -->|time is over| T[Handler of<br>that timer]
    S --> W
    T --> W
    T -.->|long work| TH[Thread of C]
    TH -.->|result, that a<br>timer looks for| T
```

- **Sockets**: `TcpBufferedSocket` and `UdpSocket` call the handler of each connection when data arrive, when it can write, or when it closes.
- **Timers**: `add_timer` for once, `add_infinite_timer` for always, and `add_session_timer` while a network is on.

**Never block in a handler.** While one runs, no network moves and no interface answers. What takes long has to be done in pieces, or out of the loop: the names of hosts (`Ip.async_ip`), the hashes of the files and the copy of a finished download to another disk use threads of C.

Those threads are not known by OCaml: they can't touch its values, nor call `enter_blocking_section` and `leave_blocking_section`. They leave the result in memory of C, and a timer looks for it.

An exception in a handler doesn't stop the core, but what the handler had half done stays so.

## Networks as plugins

There are no classes. Each thing that exists in several networks (network, file, client, server, user, result, room, shared file) is a record with three parts: the common state, the value of the network, and a table of functions that the network fills.

- `CommonNetwork.new_network` makes a network where each operation `op_network_*` says "not implemented". The plugin replaces the ones that it has: `network.op_network_enable <- enable`. `./mlnet -check_impl` lists the ones that are missing.
- `as_file`, `as_client`... change a value of a network into the common type with `Obj.magic`. The compiler can't see if values of two networks are mixed: be careful there.

The plugins use the same names of modules, with their own prefix (`donkey`, `bT`, `dc`, `gnutella`, `g2`, `fileTP`):

| Module | What it has |
| --- | --- |
| `Types`, `Globals` | types, tables, and the value `network` |
| `Options`, `ComplexOptions` | the settings; and how files, servers and sources are saved |
| `Protocol`, `Proto` | messages to bytes, and back |
| `Clients`, `Servers` | the conversation with each of them |
| `Interactive` | what the interfaces ask for, and the commands of the network |
| `Main` | turning the network on and off, its timers and its ports |

Most of `gnutella2/` is made from `gnutella/` with other names (the `.mlt` files): a change in Gnutella can be a change in Gnutella2 too.

## Downloads

Several networks can download the same file at the same time. `CommonSwarming` joins them:

```mermaid
flowchart LR
    S1[Sources of<br>BitTorrent] --> F1[Chunks: the pieces<br>of the torrent]
    S2[Sources of<br>eDonkey] --> F2[Chunks of<br>9,728,000 bytes]
    F1 <--> SW[Swarmer:<br>blocks that are missing]
    F2 <--> SW
    SW --> F[(One file, Unix32)]
    F -->|complete chunk| V{Right hash?}
    V -->|yes| OK[It is given to others]
    V -->|no| SW
```

- Each network sees the file in its own *chunks*, all of the same size: the pieces of a torrent, the 9,728,000 bytes of eDonkey.
- The common part (*swarmer*) cuts it in *blocks*, so that each block is in only one chunk of each network.
- For each source, the swarmer says which range to ask for. What arrives is written to one file (`Unix32`), and each complete chunk is checked with its hash. Only then it is given to others.

The drawing and the rules at the beginning of `commonSwarming.ml` are worth reading before a change there.

`CommonSources` has the queues of the sources of eDonkey: whom to ask, and when to ask again.

## Options

`define_option` (`src/utils/lib/options.ml4`) declares a setting, with its name, its help and its value by default. They are saved in the `.ini` files of the configuration directory.

| In the code | What it does |
| --- | --- |
| `!!option` | its value |
| `option =:= value` | changes it, and calls its hooks |
| `option_hook option f` | `f` is called when it changes |

## Interfaces

- The **commands** are in `driverCommands.ml`, and are the same in telnet, in the web interface and in the console of the GUIs. Each one writes text or HTML, as `o.conn_output` says.
- The **GUI protocol** is in `guiProto.ml`, `guiEncoding.ml` and `guiDecoding.ml`, and it is described in [GUI protocol](../protocols/gui.md). Other programs depend on it: a change needs a new version, and the old ones still have to work.

Who can do each thing is checked in the command or in the message, not in the interface. A new command that changes something has to check the user.

## Files that are generated

Look for a source with another extension before changing a `.ml`:

| Source | Made with |
| --- | --- |
| `.ml.in`, `autoconf.ml.new.in` | `configure` |
| `.mlt` | `tools/ocamlpp.ml4`: includes another file with some names changed |
| `.mlp`, `.ml4`, `.mlc4` | camlp4 |
| `.mlcpp` | the preprocessor of C |
| `.mll`, `.mly` | ocamllex, ocamlyacc |
| `Makefile` | m4, from `config/Makefile.in` |
| `config/configure` | autoconf, from `config/configure.in`. It is in the repository: commit both |

A new module goes in its list of `config/Makefile.in`, after the ones that it uses. Then `make depend`.

## What to check in a change

- **What comes from the network can be false.** Look at the lengths before reading or asking for memory, and at the addresses before connecting. The tests have examples of both.
- **Unit tests**: `tools/tests.ml`, with `make check`.
- **Tests with running cores**: [`tools/e2e`](../../tools/e2e/README.md). They start real cores, with simulated servers and clients or with other programs. A change in a protocol needs one: two cores of ours agree with each other in the same mistakes.
- **The changelog**: [CHANGES.md](../../CHANGES.md), with what the user will notice.

[Modules kept but not built](Unbuilt-modules.md) has the networks that are in the sources and are not built.
