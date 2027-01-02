# Protocols

What MLDonkey speaks, and where each thing is in the sources.

| Protocol | What it does | In the sources | Documentation |
| --- | --- | --- | --- |
| BitTorrent | version 1, with DHT, magnet links, exchange of peers, UDP trackers and a tracker of its own | `bittorrent/` | [BitTorrent](bittorrent.md), and its [exchange of peers](bittorrent-pex.md) |
| eDonkey | servers by TCP and UDP, and the extensions of eMule: sources exchange, SecureUserIdent, compressed parts | `donkey/` | [eDonkey](edonkey.md) |
| Kademlia, Overnet | searches and sources without servers | `donkey/donkeyOvernet.ml` | [Kademlia and Overnet](kademlia.md) |
| Direct Connect | NMDC, with searches by tigertree (TTH), `$ADCGET` and XML file lists | `direct_connect/` | [Direct Connect](direct-connect.md) |
| Gnutella | version 0.6, as a leaf, with tigertree and *push* | `gnutella/` | [Gnutella](gnutella.md) |
| Gnutella2 | as a leaf, with tigertree and *push* | `gnutella2/` | [Gnutella2](gnutella2.md) |
| HTTP, FTP, SSH | downloads from an address, in parts | `fileTP/` | [HTTP, FTP and SSH](http-ftp-ssh.md) |
| GUI protocol | the one of the graphical interfaces | `src/daemon/common/gui*.ml` | [GUI protocol](gui.md) |

The directories are in `src/networks/`. Soulseek and a server of eDonkey are in the sources but are not built, see [Modules kept but not built](../developers/Unbuilt-modules.md).

Each page has the format of the messages, who sends them and in which order, what is missing in ours, and where to find it in the code. They are written from the sources and from the [old notes](../pending/README.md), and they say how MLDonkey behaves, that is not always what the specification says.

## Compared

| | Finds sources with | The files go by | What is checked |
| --- | --- | --- | --- |
| BitTorrent | trackers, DHT, other clients | TCP, 16 KB each time | each piece, SHA1 |
| eDonkey | servers, other clients | TCP, 180 KB | each chunk of 9.28 MB, MD4 |
| Direct Connect | searches in the hubs, by TTH | TCP, until the end | **nothing** |
| Gnutella, Gnutella2 | searches, other clients | HTTP, in parts | each part with the tigertree, or the file with its SHA1 |
| HTTP, FTP, SSH | the address, and `mirrors` | the same protocol | **nothing**, they have no hashes |

## Common rules

- What comes from the network can be false. Sizes, numbers and levels have a limit before memory is used, and addresses of this computer are not accepted as sources.
- Where the network has hashes of the parts, a part is checked before it is given to others.
- A network doesn't stop the core: everything is in one thread, see [Architecture](../developers/architecture.md#the-event-loop).
