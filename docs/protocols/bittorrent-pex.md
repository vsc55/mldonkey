# BitTorrent: the exchange of peers (PEX)

The clients of a torrent tell each other which other clients they are connected with. So there are more sources
when the tracker gives few, or doesn't answer. It is the extension `ut_pex` of
[BEP 11](https://www.bittorrent.org/beps/bep_0011.html). New in MLDonkey 3.3.0.

An address that another client sends can be false: a malicious client can use it to make us waste connections, or
to disturb somebody else. This document says what is not accepted. The code is in
`src/networks/bittorrent/bTPex.ml`, and `got_peers` in `bTClients.ml`.

## How it works

It needs the extension protocol of [BEP 10](https://www.bittorrent.org/beps/bep_0010.html):

1. In the extended handshake (message 20, number 0), each client says in the dictionary `m` with which number it wants
   the lists: `ut_pex`, 2 in ours. It also says in `p` the port where it accepts connections. A client that connected
   to us is only told to others when we know that port: the one of its connection is not useful.
2. Later, each one sends the list as message 20, with the number that *the other one* chose. A 0 turns it off.

```mermaid
sequenceDiagram
    participant T as Tracker or DHT
    participant C as Our core
    participant A as Client A
    participant B as Client B
    A-->B: already connected
    C->>T: who has this torrent?
    T->>C: A
    C->>A: handshake: ut_pex = 2
    A->>C: handshake: ut_pex = its number
    A->>C: list (number 2): B
    C->>B: connection, without asking the tracker
    C->>A: list (its number): the ones that we have
    Note over C,A: then only the changes, each minute at most
```

The list is a bencoded dictionary:

| Key | Content |
| --- | --- |
| `added` | the new peers, 6 bytes each: the 4 of the IP and the port, both big endian |
| `added.f` | a byte of flags for each peer of `added`. We only send `0x10`: it accepts connections, we connected to it |
| `dropped` | the peers that left, in the same format as `added` |

Only what changed since the last message is sent, so the first one has all of them, up to the limit. From what
arrives we only use `added`: the flags don't matter to us, and a source that left somebody can be good for us.
`added6` and `dropped6`, the ones of IPv6, are not sent and not read.

## What is done with a list that arrives

```mermaid
flowchart TD
    L[A list arrives] --> P{{"Private torrent, or use_pex off?"}}
    P -->|yes| X[Ignore all of it]
    P -->|no| F{{"500 clients already, or less than 45 s since the last one?"}}
    F -->|yes| X
    F -->|no| E[For each one of the first 100]
    E --> R{{"Port or address not accepted?"}}
    R -->|yes| I[Ignore this one]
    R -->|no| K{{"A client with that address already?"}}
    K -->|yes| I
    K -->|no| S[New source: it is tried<br>when there is place]
```

The next parts have the details of each step.

## Options

With `BT-` before the name in the interfaces (`set BT-use_pex false`).

| Option | Default | |
| --- | --- | --- |
| `use_pex` | on | exchange peers. Never in private torrents, also if it is on |
| `pex_low_ports` | off | accept also the ports below 1024 |

## Ports

| Port | |
| --- | --- |
| 0 | never |
| 1 to 1023 | refused, they are usually of other services (22 SSH, 25 mail, 80 and 443 web...). Accepted with `pex_low_ports` |
| 1024 to 65535 | accepted |

## Addresses that are always refused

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

## Addresses of local networks

Only accepted if the client that sends them is in a local network too:

| Range |
| --- |
| 10.0.0.0/8 |
| 172.16.0.0/12 (172.16.0.0 to 172.31.255.255) |
| 192.168.0.0/16 |

The addresses of `ip_blocking` and the blocked countries are refused too, as for any other source.

## Limits

- One message each 45 seconds from each address in each torrent. The others are ignored, also if the client
  connects again. The rule of BEP 11 is a minute, a message can arrive a bit late or early.
- The first 100 peers of each message. IPv6 is ignored.
- One port of each address at a time in the torrent: if there is already a client with that address, it is ignored.
- Nothing is taken when the torrent has 500 clients, so the false ones don't take all the places (2000) of the ones
  of the tracker and the DHT.

## What we send

- At most one message each minute to each client, with 50 new peers and 50 that left.
- It is looked at each 10 seconds, and nothing is sent if there are no changes, or if the connection still has too much
  to send.
- Only clients that are connected, and that accept connections as far as we know.
- None of the addresses that are always refused, and the ones of local networks only to a client of a local network.
  The ports are not filtered.

## What is not filtered

These rules are only for the addresses that arrive by PEX. The sources of the tracker and of the DHT, and the
clients that connect with us, have other ones: this host, multicast and not valid addresses are refused, and the
rest is accepted, with any port.

## What an attacker can do

- **Waste our attempts**, with addresses where there is nobody. The limits are for this: some lists, some places, and
  `max_connections_per_second` for all the connections of the core.
- **Disturb somebody else**, if many clients try to connect to an address that is not of a client. Here it gets
  one connection from us, to one port, and not to the ports of the usual services.
- **Not** give us false data: each part is checked with the hashes of the torrent, whoever sends it.
- **See who downloads the torrent**. It can already do it with the tracker and the DHT, PEX adds nothing to that.

Who doesn't want it can turn off `BT-use_pex`.

## In the real world

Tested with libtorrent 2.0.12 (the library of qBittorrent and Deluge) and Transmission 4.1.1, in both directions, and with
public torrents of Internet on 2027-01-01. What we learned:

- **It needs a first client.** PEX doesn't find anybody alone: the tracker, the DHT or somebody that connects to us
  has to give the first one. The torrents whose tracker didn't answer waited for the DHT.
- In a torrent of LibreOffice, 48 lists gave 17 clients that neither the tracker nor the DHT had given. Two of them were
  connected soon after.
- The lists arrive when they want, not when there is place for a connection. With `max_opened_connections` full,
  the new sources waited for the next answer of the tracker, 15 minutes or more. Now the ones that wait are tried
  each minute.
- A program sends its lists about each minute, so the first one can take that time to arrive.

To see it work, `set verbosity "sm sm"` writes lines like `12 peers from <address>` and
`Send 5 peers to <address>` in the log.

The tests are `pex` (simulated clients, false lists, private torrents) and `pex_clients` (the real programs) in
`tools/e2e`.
