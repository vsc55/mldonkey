# Networks

In a new installation:

| Network | Name in the commands | On | Good for |
| --- | --- | --- | --- |
| BitTorrent | `BitTorrent` | yes | torrents and magnet links |
| eDonkey | `Donkey` | yes | `ed2k://` links and searches |
| HTTP, FTP and SSH | `FileTP` | yes | downloads from an address |
| Direct Connect | `Direct Connect` | no | hubs, with chat and searches |
| Gnutella | `Gnutella` | no | searches |
| Gnutella2 | `G2` | no | searches, almost everybody there uses Shareaza |

FastTrack is obsolete, and only exists if the core is built with `--enable-fasttrack`.

## Turn them on and off

With `networks` you see them with their number, and `enable <num>` or `disable <num>` changes one. It is the same as its option: `set enable_gnutella2 true`. If its port is in use by another program, the network stays off and the core says why.

## What is missing in each one

| Network | Limits |
| --- | --- |
| BitTorrent | no encrypted connections, no torrents of version 2 |
| eDonkey | Kademlia (`enable_kademlia`, off) speaks only its version 1, and finds a part of the network. Overnet (`enable_overnet`, off) closed in 2006 |
| HTTP, FTP and SSH | SSH uses the program `ssh`, and `get_range` in the server |
| Direct Connect | only NMDC hubs (`dchub://`), without ADC nor encryption. A finished download is not checked with its hash |
| Gnutella2 | files of more than 256 MB are only checked at the end; no IPv6 |

## HTTPS

Trackers, downloads and the lists of `web_infos` can be `https://`. The certificate of the site is always checked, and what has one that is not right gets nothing from us: no password, no key of a tracker, no address. The reason is in the log, and:

- a tracker: `vd <num>` says it, and it is asked again later
- a download: it stays paused. `resume` tries again
- a torrent by its address: the download is removed, with a message in the console

The authorities that are trusted are the ones of the system (in Debian and Ubuntu, the package `ca-certificates`). To add the one of an internal service, install it in the system, or start the core with `SSL_CERT_FILE`, a file in format PEM with **all** the ones that it has to trust.

With `http_proxy_server`, the proxy only sees the name of the site. It has to accept `CONNECT`.

A core that was built without TLS refuses these addresses, also after a redirection, and says it. `version` shows `tls` or `no-tls`.

## Ports

| Network | Option | Default | |
| --- | --- | --- | --- |
| BitTorrent | `BT-client_port` | 6882 | TCP |
| BitTorrent | `BT-dht_port` | random | UDP, for the DHT |
| BitTorrent | `BT-tracker_port` | 6881 | TCP, only for its own tracker |
| eDonkey | `ED2K-port` | random | TCP, and UDP with 4 more |
| Direct Connect | `DC-client_port` | 4444 | TCP and UDP |
| Gnutella | `GNUT-client_port` | 6346 | TCP and UDP |
| Gnutella2 | `G2-client_port` | 6347 | TCP and UDP |

- The random ones are chosen once, when the core starts the first time, and then they don't change.
- `portinfo` shows only the ones of the networks that are on.
- A port in use by another program, or by another option, is refused with the reason.
- A change of port needs a restart of the core. Until then, `restart_pending` shows it.

To see if the ones of eDonkey are open, look at the command `id`: with a *High ID* the servers can connect to you.

## Servers and other lists

`vwi` shows the lists that the core downloads from the web: servers of eDonkey, hubs of Direct Connect and blocked addresses. `urladd <kind> <url> <hours>` adds one, and `urlremove <url>` removes it.

The lists of blocked addresses are for all the networks. `block_test <ip>` says if an address is in them.

More about how each one works, in [Protocols](../protocols/README.md).
