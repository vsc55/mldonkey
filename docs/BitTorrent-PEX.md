BitTorrent: the exchange of peers (PEX)
=======================================

The clients of a torrent tell each other which other clients they are connected with. So there are more sources
when the tracker gives few, or doesn't answer. It is the extension `ut_pex` of
[BEP 11](https://www.bittorrent.org/beps/bep_0011.html). New in MLDonkey 3.3.0.

An address that another client sends can be false: a malicious client can use it to make us waste connections, or
to disturb somebody else. This document says what is not accepted. The code is in
`src/networks/bittorrent/bTPex.ml`, and `got_peers` in `bTClients.ml`.

Options
-------

With `BT-` before the name in the interfaces (`set BT-use_pex false`).

| Option | Default | |
| --- | --- | --- |
| `use_pex` | on | exchange peers. Never in private torrents, also if it is on |
| `pex_low_ports` | off | accept also the ports below 1024 |

Ports
-----

| Port | |
| --- | --- |
| 0 | never |
| 1 to 1023 | refused, they are usually of other services (22 SSH, 25 mail, 80 and 443 web...). Accepted with `pex_low_ports` |
| 1024 to 65535 | accepted |

Addresses that are always refused
---------------------------------

| Range | What it is |
| --- | --- |
| 0.0.0.0/8 | not valid |
| 100.64.0.0/10 (100.64.0.0 to 100.127.255.255) | the internal network of providers (CGNAT) |
| 127.0.0.0/8 | this host |
| 169.254.0.0/16 | automatic addresses without DHCP (link-local) |
| 192.0.0.0/24 | reserved |
| 192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24 | examples of documentation |
| 198.18.0.0/15 (198.18.0.0 to 198.19.255.255) | performance tests |
| 224.0.0.0 to 255.255.255.255 | multicast, reserved and broadcast |

Addresses of local networks
---------------------------

Only accepted if the client that sends them is in a local network too:

| Range |
| --- |
| 10.0.0.0/8 |
| 172.16.0.0/12 (172.16.0.0 to 172.31.255.255) |
| 192.168.0.0/16 |

The addresses of `ip_blocking` and the blocked countries are refused too, as for any other source.

Limits
------

- One message each 45 seconds from each address in each torrent. The others are ignored, also if the client
  connects again. The rule of BEP 11 is a minute, a message can arrive a bit late or early.
- The first 100 peers of each message. IPv6 is ignored.
- One port of each address at a time in the torrent: if there is already a client with that address, it is ignored.
- Nothing is taken when the torrent has 500 clients, so the false ones don't take all the places (2000) of the ones
  of the tracker and the DHT.

What we send
------------

- At most one message each minute to each client, with 50 new peers and 50 that left.
- Only clients that are connected, and that accept connections as far as we know.
- None of the addresses that are always refused, and the ones of local networks only to a client of a local network.
  The ports are not filtered.

What is not filtered
--------------------

These rules are only for the addresses that arrive by PEX. The sources of the tracker and of the DHT, and the
clients that connect with us, have other ones: this host, multicast and not valid addresses are refused, and the
rest is accepted, with any port.
