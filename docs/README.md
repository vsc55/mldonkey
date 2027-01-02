# MLDonkey

MLDonkey downloads from several peer-to-peer networks at the same time. Its core, `mlnet`, runs in the background, on a server or on your computer. You control it from a browser, a terminal or a graphical program, and several users can share it.

```mermaid
flowchart LR
    B[Browser] -->|4080| C
    T[Telnet] -->|4000| C
    G[Sancho and other<br>graphical programs] -->|4001| C
    C([mlnet, the core])
    C <--> N1[BitTorrent]
    C <--> N2[eDonkey]
    C <--> N3[HTTP, FTP, SSH]
    C <--> N4[Direct Connect,<br>Gnutella, Gnutella2]
    C --> D[(Finished files)]
```

You can close the browser or the program: the downloads continue in the core.

## Start here

1. [Install it](guide/install.md), or use the [Docker image](guide/docker.md).
2. [Start it the first time](guide/first-start.md): the password, who can connect, and the speed limits.
3. [Download and share](guide/downloads.md).

## Use it

- [Interfaces](guide/interfaces.md): the browser, telnet, graphical programs and scripts
- [Networks](guide/networks.md): which ones there are, how to turn them on, and their ports
- [Users and groups](guide/users.md): several people with one core
- [Changes](../CHANGES.md): what is new in each version

## How it works inside

- [Protocols](protocols/README.md): the ones of the networks, and the one of the graphical interfaces
- [Architecture](developers/architecture.md): how the sources are organized
- [How a version is published](developers/Release.md)
