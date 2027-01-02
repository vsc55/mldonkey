# BitTorrent

What MLDonkey speaks of BitTorrent, version 1, and how. The protocol has its own documents, the BEPs: this page says which of them we have, with the numbers and the limits of our code (`src/networks/bittorrent`).

| BEP | | |
| --- | --- | --- |
| [3](https://www.bittorrent.org/beps/bep_0003.html) | the protocol, torrents and trackers by HTTP and HTTPS | yes |
| [5](https://www.bittorrent.org/beps/bep_0005.html) | DHT | yes |
| [7](https://www.bittorrent.org/beps/bep_0007.html), [32](https://www.bittorrent.org/beps/bep_0032.html) | IPv6 | no |
| [9](https://www.bittorrent.org/beps/bep_0009.html) | magnet links | yes |
| [10](https://www.bittorrent.org/beps/bep_0010.html) | extension messages | yes |
| [11](https://www.bittorrent.org/beps/bep_0011.html) | exchange of peers | yes, [its own page](bittorrent-pex.md) |
| [12](https://www.bittorrent.org/beps/bep_0012.html) | several trackers | all of them are asked, not one of each group |
| [15](https://www.bittorrent.org/beps/bep_0015.html) | trackers by UDP | yes |
| [23](https://www.bittorrent.org/beps/bep_0023.html) | short lists of peers | yes |
| [27](https://www.bittorrent.org/beps/bep_0027.html) | private torrents | yes: no DHT, no exchange of peers, no torrent given to who has the magnet link |
| [6](https://www.bittorrent.org/beps/bep_0006.html), [19](https://www.bittorrent.org/beps/bep_0019.html), [29](https://www.bittorrent.org/beps/bep_0029.html), [52](https://www.bittorrent.org/beps/bep_0052.html) | fast extension, web seeds, uTP, version 2 | no |
| | encrypted connections (MSE) | no: planned |

## Where the sources come from

```mermaid
flowchart LR
    M[Magnet link] -->|hash of the torrent| H(("Hash, 20 bytes"))
    T[".torrent"] -->|SHA1 of its part info| H
    H --> TR[(Trackers, HTTP, HTTPS and UDP)]
    H --> D[(DHT)]
    TR --> P[Addresses of clients]
    D --> P
    X[Other clients, PEX] --> P
    I[They connect to us] --> P
    P --> C([Connections])
```

## The torrent

It is written in *bencode*, that has four kinds of values:

| Kind | Example | |
| --- | --- | --- |
| string | `4:spam` | length and bytes |
| number | `i-3e` | |
| list | `l4:spami5ee` | |
| dictionary | `d3:cow3:mooe` | keys in order |

| Key | Content |
| --- | --- |
| `announce`, `announce-list` | the trackers |
| `info` | the dictionary whose SHA1 is the identity of the torrent, the *info hash* |
| `info/name` | name of the file, or of the directory |
| `info/piece length` | size of the pieces, usually a power of 2 |
| `info/pieces` | the SHA1 of each piece, one after the other |
| `info/length`, or `info/files` | size of the file, or the `length` and `path` of each one |
| `info/private` | 1: only the trackers can give sources |

For the hashes, a torrent with several files is only one: all of them, one after the other. A piece can have the end of a file and the start of the next one.

## Trackers

By HTTP, a `GET` of its address with these arguments, and a dictionary as the answer:

| Argument | |
| --- | --- |
| `info_hash`, `peer_id` | 20 bytes each one |
| `port` | `client_port`, 6882 |
| `uploaded`, `downloaded`, `left` | bytes. The first two, since the torrent was started |
| `event` | `started`, `completed`, `stopped`, or nothing |
| `numwant` | 0 when we don't need more |
| `compact=1`, `no_peer_id=1` | short answers: 6 bytes for each peer, 4 of the IP and 2 of the port in big endian |
| `key` | a number that is always the same, for when our IP changes (`send_key`) |
| `ip` | only with `force_client_ip` |

By UDP, the same with numbers in big endian: first a *connect* (`41727101980`, 0, our number) that gives a code, and then the *announce* with that code.

- Each one says when it wants to be asked again (`interval`). With less than `ask_tracker_threshold` sources (20) we ask before, but not before its `min interval` nor 300 seconds.
- A tracker that refuses the request `tracker_retries` times (10) is turned off. One that doesn't answer is asked again each minute, and if it has never answered it is put aside while there is another one. `resume` starts again with all of them.
- `vd` says the state of each one. Its complete address is only for the owner of the download and the administrators: it can have the key of the user.
- By HTTPS the certificate is always checked, see [HTTPS](http-ftp-ssh.md#https). A tracker with one that is not right gets nothing, not even the key of the user that is in its address. It is asked again with the time of any other error.
- An address of a tracker that is this computer, also after a redirection, is not asked: a torrent can't be used to reach our own services.

The core is a tracker too, in `BT-tracker_port` (6881): it is the one of the torrents that it makes, unless `default_tracker` has another one. It answers `announce` and `scrape`, for 100 torrents and 2000 peers in each one at most.

## Between clients

By TCP. First both of them send this, 68 bytes:

| Bytes | Content |
| --- | --- |
| 1, 19 | `13`, and the text `BitTorrent protocol` |
| 8 | what each one can do. Ours: `10` in the byte 5 (extensions), `01` in the byte 7 (DHT) |
| 20 | info hash. If nobody has that torrent here, the connection is closed |
| 20 | identity of the client: ours is `-ML`, the version, `-`, and bytes by chance |

And then messages: length (4 bytes, big endian), number, and content. Length 0 is "I am still here", and we send one each two minutes.

| Number | Content |
| --- | --- |
| 0, 1 | *choke*, *unchoke*: I don't give you anything, I give you |
| 2, 3 | *interested*, *not interested* |
| 4 | *have*: number of a piece that I have now |
| 5 | *bitfield*: one bit for each piece, from the most significant one. Only as the first message |
| 6 | *request*: piece, start and length |
| 7 | *piece*: piece, start and the bytes |
| 8 | *cancel* a request |
| 9 | port of the DHT |
| 20 | extensions: a number and a dictionary |

```mermaid
sequenceDiagram
    participant C as Our core
    participant P as Client
    C->>P: handshake
    P->>C: handshake
    C->>P: 20, extensions that I have
    C->>P: 5, pieces that I have
    C->>P: 9, port of my DHT
    P->>C: 5, its pieces
    C->>P: 2, interested
    P->>C: 1, unchoke
    loop five requests at a time
        C->>P: 6, 16 KB of a piece
        P->>C: 7, the bytes
    end
    Note over C: piece complete: SHA1
    C->>P: 4, I have it, to all the clients
```

- We ask for 16 KB each time, and have 5 requests waiting in each connection. From others we accept up to 64 KB, and 500 waiting.
- Which piece is asked for is a decision of the [swarmer](../developers/architecture.md#downloads).
- A message of more than 20,000 bytes closes the connection.

### Who gets the upload

Each 10 seconds the clients that can download from us are chosen, up to `max_bt_uploaders` (3), and `max_uploaders_per_torrent` (3) for each torrent:

1. Only the connected and interested ones.
2. First the ones that give us more speed. In a finished torrent, the ones that take it from us faster.
3. The last place is for another one that has waited, by turns. Without it, a new client would have nothing to give, and nobody would give it anything.

## Magnet links

The link only has the info hash (`xt=urn:btih:`) and maybe some trackers (`tr`). The part `info` of the torrent is asked to the other clients, with the extension `ut_metadata`:

```mermaid
sequenceDiagram
    participant C as Our core
    participant P as Client with the torrent
    C->>P: 20/0: ut_metadata = 1
    P->>C: 20/0: ut_metadata = its number, metadata_size = 31235
    C->>P: 20: msg_type 0, piece 0
    P->>C: 20: msg_type 1, piece 0, 16384 bytes
    C->>P: 20: msg_type 0, piece 1
    P->>C: 20: msg_type 1, piece 1, 14851 bytes
    Note over C: is its SHA1 the info hash? Then the download starts
```

Each part has 16 KB, and the size can't be more than 16 MB. If the SHA1 is wrong, all of it is dropped and that connection is closed. We also answer when others ask, twice for each connection at most, and never in a private torrent.

## DHT

Trackers are not needed: the clients keep among all of them who has each torrent. The idea is the one of [Kademlia](kademlia.md#the-idea), with the SHA1 of the torrents and 160 bits. It is another network, with its own messages: bencoded dictionaries by UDP, in `BT-dht_port` (by chance; 0 turns it off).

| Key | Content |
| --- | --- |
| `t` | number of the question, that comes back in the answer |
| `y` | `q` question, `r` answer, `e` error |
| `q`, `a` | name of the question, and its arguments |
| `r` | the answer |
| `v` | program: `ML`, `=` or `+`, and the version |

| Question | Arguments | Answer |
| --- | --- | --- |
| `ping` | `id` | `id` |
| `find_node` | `target` | `nodes`: the 8 nearest ones, 26 bytes each one |
| `get_peers` | `info_hash` | `values`, the clients that it knows; the nearest `nodes`; and a `token` |
| `announce_peer` | `info_hash`, `port`, `token` | `id` |

- A search asks 3 nodes at a time, 200 at most, until the 8 nearest ones have answered. Then these ones are asked for clients, and told that we have the torrent too.
- This is repeated each 14 minutes for each torrent, if it is not private.
- The `token` shows that who announces is really in that address. Ours changes each 10 minutes.
- We keep what others announce for 30 minutes: 5000 torrents, and 500 clients of each one.
- The table is saved, so the next start is fast. The first time, `dht_bootstrap_nodes` has three known nodes.

`tools/bt_dht_node.ml` is a node alone, without the rest of the core: `make bt_dht_node`.

## In the code

| What | Where |
| --- | --- |
| Messages | `bTProtocol.ml` |
| Conversation with the clients, magnet links, asking the trackers | `bTClients.ml` |
| Trackers by UDP | `bTUdpTracker.mlp` |
| Our tracker | `bTTracker.ml` |
| Torrents and bencode | `bTTorrent.ml`, `bencode.ml` |
| DHT: table, and messages | `kademlia.ml`, `bT_DHT.ml` |
| Who gets the upload | `bTChooser.ml` |
| Exchange of peers | `bTPex.ml` |

Tests: `transfers`, `magnet`, `tracker`, `trackers`, `https_trackers`, `slow_peer`, `pex`, and with other programs `torrent_clients` and `pex_clients`, in `tools/e2e`. The DHT has its own ones in `tools/tests.ml`.
