# Protocols

What MLDonkey speaks, and where each thing is in the sources.

| Protocol | What it does | In the sources | Documentation |
| --- | --- | --- | --- |
| BitTorrent | version 1, with DHT, magnet links, exchange of peers, UDP trackers and a tracker of its own | `bittorrent/` | [BEP 3](https://www.bittorrent.org/beps/bep_0003.html), [5](https://www.bittorrent.org/beps/bep_0005.html), [9](https://www.bittorrent.org/beps/bep_0009.html), [10](https://www.bittorrent.org/beps/bep_0010.html), [15](https://www.bittorrent.org/beps/bep_0015.html), and our page of [PEX](bittorrent-pex.md) |
| eDonkey | servers by TCP and UDP, and the extensions of eMule: sources exchange, SecureUserIdent, compressed parts | `donkey/` | pending |
| Kademlia, Overnet | searches and sources without servers | `donkey/donkeyOvernet.ml` | pending |
| Direct Connect | NMDC, with searches by tigertree (TTH), `$ADCGET` and XML file lists | `direct_connect/` | pending |
| Gnutella | version 0.6, as a leaf, with tigertree and *push* | `gnutella/` | pending |
| Gnutella2 | as a leaf, with tigertree and *push* | `gnutella2/` | [Gnutella2](gnutella2.md) |
| HTTP, FTP, SSH | downloads from an address, in parts | `fileTP/` | pending |
| GUI protocol | the one of the graphical interfaces | `src/daemon/common/gui*.ml` | [GUI protocol](gui.md) |

The directories are in `src/networks/`. Soulseek and a server of eDonkey are in the sources but are not built, see [Modules kept but not built](../developers/Unbuilt-modules.md).

"Pending" pages are not written yet. The old notes about those protocols, from other projects and from the first years of MLDonkey, are in [`docs/pending`](../pending/README.md), and the new pages are made from them and from the sources.

## Common rules

- What comes from the network can be false. Sizes, numbers and levels have a limit before memory is used, and addresses of this computer are not accepted as sources.
- Each part of a file is checked with the hashes of its network before it is given to others.
- A network doesn't stop the core: everything is in one thread, see [Architecture](../developers/architecture.md#the-event-loop).
