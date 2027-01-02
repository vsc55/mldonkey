Gnutella2
=========

How the network works, and what of it MLDonkey does. Written in January 2027, from our code, from the
source of Shareaza (the program that almost everybody uses there) and from tests in the real network. The
original specification was in the wiki g2.doxu.org, that did not answer then. Where this document and a real
Shareaza differ, believe Shareaza.

Gnutella2 (G2) is not a version 2 of Gnutella: it only shares with it the first handshake and the way to
download, by HTTP.

Roles
-----

- **Hub**: keeps some hundreds of leaves and some other hubs connected, and sends the searches where there can be
  results. "Ultrapeer" in our code.
- **Leaf**: connected to a few hubs. It shares, searches and downloads. MLDonkey is always a leaf
  (`max_ultrapeers`, 5 hubs by default). `g2Supernode.ml` is only an experiment.

```mermaid
flowchart LR
    L1[Leaf: our core] --- H1((Hub))
    L2[Leaf] --- H1
    H1 <--> H2((Hub))
    H2 --- L3[Leaf]
    H2 --- L4[Leaf]
    L1 <-.->|the files, by HTTP| L3
```

The files don't go through the hubs: the clients connect to each other.

Entering the network
--------------------

1. The addresses of some hubs come from a web cache (GWC), asked once a day at most
    (`g2Redirector.ml`): `GET <cache>?get=1&hostfile=1&net=gnutella2&client=MLDK&version=<version>`. The answer has
    lines `H|<ip>:<port>|...` for hubs and `U|<url>|...` for other caches. The last hubs are saved in
    `gnutella2.ini`, and the hubs give more (`KHL`, and `X-Try-Hubs` in the handshake).
2. TCP connection to the hub, and a handshake of three parts with headers as in HTTP:

    ```
    leaf: GNUTELLA CONNECT/0.6        Accept: application/x-gnutella2, X-Ultrapeer: False, Listen-IP: <ours>,
                                      Remote-IP: <address of the hub>, User-Agent, Accept-Encoding: deflate
    hub:  GNUTELLA/0.6 200 OK         Content-Type: application/x-gnutella2, X-Ultrapeer: True,
                                      Remote-IP: <our public address>
    leaf: GNUTELLA/0.6 200 OK         Content-Type: application/x-gnutella2, X-Ultrapeer: False
    ```

    A 503 is a full hub (`Maximum connections reached`), a leaf (`Shielded leaf node`), or a hub where this public
    address is already (`Duplicate connection`): two clients behind one router need different hubs. Its
    `X-Try-Hubs` (`X-Try-Ultrapeers` in other clients) are others to try, and we try them in the
    next minute, before the ones that we knew. `Remote-IP` is how we know our public address.
    With `Content-Encoding: deflate`, everything after the handshake is compressed. Keep `deflate_connections` on:
    many ultrapeers of Gnutella refuse who doesn't accept it.

3. Then both sides only send G2 packets.

Packets
-------

A packet is a tree: it has a name, children and data.

| Field | Size | Content |
| --- | --- | --- |
| control byte | 1 | bits 7-6: bytes of the length; bits 5-3: letters of the name, less 1; bit 2: it has children; bit 1: big endian |
| length | 0 to 3 | of the children and the data, little endian |
| name | 1 to 8 | ASCII |
| children | | packets, one after the other, and a byte 0 if there are data after them |
| data | | depends on the name |

The numbers are little endian. An address has 6 bytes: the 4 of the IP in the usual order, and the port in
little endian. An IPv6 one has 18, and MLDonkey ignores the ones of the sources and of a push. We don't read
the packets with the big endian bit, and we have seen none. Unknown children are ignored: this is how the protocol is
extended.

The names are written with their parents: `QH2/H/URN` is a child `URN` of a child `H` of `QH2`. See
`g2_encode_payload` and `g2_decode_payload` in `g2Proto.ml`.

### By UDP

The same packets, one in each message, after a header of 8 bytes:

| Bytes | Content |
| --- | --- |
| 0-2 | `GND` |
| 3 | flags: 1 = compressed with zlib, 2 = the other side has to acknowledge it |
| 4-5 | number of the message, little endian |
| 6 | part, from 1 |
| 7 | how many parts; 0 is an acknowledgement |

MLDonkey sends a message again after 10 seconds, 4 times at most, if nobody acknowledges it. Each part is
acknowledged, with its number, and a message that comes again has to be acknowledged again, but not read again. Once
a hub of the real network sent us the same message 24000 times each second, for some minutes.

The UDP port is the same number as the TCP one (`client_port` of `gnutella2.ini`, 6347 by default).

### With the hub

| Packet | Children | For |
| --- | --- | --- |
| `PI`, `PO` | | ping and its answer, at least each minute |
| `LNI` | `NA` address, `GU` identity (GUID), `V` program (4 letters), `LS` files and KB, `HS` leaves | who each one is. The GUID of this packet is how the hub finds us for a push |
| `KHL` | `NH` and `CH` hubs, `TS` time | other hubs: the neighbours and the cached ones |
| `QHT` | | the words of our files, see below |
| `UPROC`, `UPROD` | `XML` | the profile of the user |
| `QKR`, `QKA` | `QK` the key | the key that a hub asks for to accept a search by UDP. It shows that the address is not false |

`QHT` is a table of 2^20 bits, one for each possible hash of a word. The hub only sends us the searches whose words
are all there, so with a wrong table nobody finds our files, and nothing else fails. First a reset (`0`, the size
of the table in 4 bytes, `1`), then the table in patches (`1`, number of patch, how many, `1` = zlib, bits for each
entry = 1, the data). After the reset the table of the hub is empty, and **a patch changes the bits that are set in
it**: so the bits set are the words that we have. The entry `n` is the bit `n land 7` of the byte `n / 8`, from
the least significant one. We send it after the first `PI` of the hub, and again when there are new files. The
searches by hash have their word too: `urn:sha1:<SHA1>`.

Searching
---------

```mermaid
sequenceDiagram
    participant C as Our core
    participant H as Our hub
    participant O as Other hubs
    participant S as Leaf with the file
    C->>H: Q2, the search
    H->>C: QA: where it has searched
    H->>O: Q2
    Note over H,S: only to the leaves whose QHT has those words
    H->>S: Q2
    S->>H: QH2, its files
    H->>C: QH2
    C->>S: GET, a direct connection
```

`Q2`, with the 16 bytes of the search as data, and these children:

| Child | Content |
| --- | --- |
| `DN` | the words |
| `URN` | or the hash of a file, to find more sources: `sha1`, `bp` (SHA1 and tigertree), `ttr`, `ed2k`, `md5`, then a byte 0 and the hash in binary |
| `MD` | XML, for the kind of file |
| `SZR` | smallest and biggest size |
| `I` | what is wanted in the answers: `URL`, `DN`, `MD`... |
| `UDP` | the address that wants the answers, and the key of the hub |

The hub answers `QA`, with the hubs where it has searched (`D`) and others to ask (`S`).

Two traps, both seen in the real network:

- **Never send `UDP` by TCP if our UDP port can be closed.** With it the other clients answer to that port, and
  there are no results. Without it they come back through the hub.
- A hub drops the searches of a leaf if it sends more than one in 5 seconds, or if the address of `UDP` is not the one
  of the connection.

A client that has the file answers `QH2`: one byte with the hops, and the 16 bytes of the search. Its children:

| Child | Content |
| --- | --- |
| `GU` | the GUID of the client |
| `NA` | its address |
| `NH` | the address of one of its hubs, one child for each: where to ask for a push |
| `FW` | it can't receive connections |
| `V`, `UPRO/NICK` | program and name of the user |
| `H` | a file, one child for each |
| `H/URN` | each hash, as in `Q2`. Shareaza drops the complete answer if it has one that it doesn't know |
| `H/SZ`, `H/DN` | size, and name. `SZ` has to be before: **without it, the first 4 bytes of `DN` are the size** |
| `H/URL` | empty: the file is asked for by its hash |
| `H/CSC`, `H/PART` | other sources that it knows, and bytes that it has if it is not complete |
| `MD` | XML with the data of all the files, in the same order |

We only answer to the searches that come from our hubs by TCP: over UDP the address can be false, and the
answer is bigger than the question.

Downloading
-----------

HTTP/1.1, with several parts for each connection:

```
GET /uri-res/N2R?urn:bitprint:<SHA1>.<tigertree> HTTP/1.1
Range: bytes=0-262143
X-Features: g2/1.0
```

- **`X-Features: g2/1.0` is necessary.** Without it Shareaza takes us for a client of Gnutella: it answers "503 This
  client has disabled connection to the network you are operating", and blocks the address for 30 minutes.
- The normal 503 is "Busy", with `Retry-After`, usually of 30 seconds. We try again then, or up to one minute later.
- `X-Thex-URI` is where the tigertree is, that is used to find a wrong part of the file. Shareaza sends it in
  the DIME format, with a `Content-Range` that has no unit nor size (`0-2975`). It has 256 parts at
  most, bigger than our blocks of 1 MB if the file has more than 256 MB: then we only check the complete file.

Push
----

Many of the clients can't receive connections. They can connect to us, if somebody tells them to:

```mermaid
sequenceDiagram
    participant C as Our core
    participant H as Hub
    participant S as Source, closed port
    C-xS: a connection doesn't arrive
    C->>H: PUSH: our address, and TO with the GUID of the source
    H->>S: the same packet, it knows where that GUID is
    S->>C: TCP connection: "GIV 0:(its GUID)/" and an empty line
    C->>S: GET, in that connection
    S->>C: the file
```

- The packet goes by TCP to our hubs, and by UDP to the hubs of the source (`NH`, 4 at most). The
  source can get it twice and connect twice: the second connection is closed.
- We ask for it if the source says `FW`, or has no address, or a private one; and when its address doesn't answer.
- It needs that **our** port can be reached. If the address that we know of us is a private one, we don't ask. Two
  clients that can't receive connections can't exchange files.
- In the other direction, when a `PUSH` for our GUID comes, we connect to its address, send the `GIV`, and the other one
  asks for the file. Only if it comes from one of our hubs by TCP: over UDP, anyone could make us connect to any
  address.

In the code
-----------

| What | Where |
| --- | --- |
| Packets, UDP, `QHT`, sending a push | `g2Proto.ml` |
| What is done with each packet: searches, hits, push received | `g2Handler.ml` |
| Web caches | `g2Redirector.ml` |
| Names, default caches, port, header of the downloads | `g2Network.ml` |
| Handshake with the hubs | `gnutellaServers.ml`, shared |
| Downloads, uploads, tigertree, `GIV` | `gnutellaClients.ml`, `gnutellaProtocol.ml`, shared |
| Saved hubs and sources | `gnutellaComplexOptions.ml`, shared |

The shared ones are in `src/networks/gnutella`, and the `.mlt` files of `src/networks/gnutella2` include them with the
names changed. A change there is a change of Gnutella too.

It is built by default since 3.3.0, but turned off: the option `enable_gnutella2` turns it on. The ports to open in the router are
TCP and UDP `client_port`. To see the packets: `set verbosity "mc ms mr verb"`.

The tests are in `tools/e2e`: `gnutella2.py` has a simulated hub and simulated sources. `g2_two_cores.py` and
`g2_cut.py` have two cores that download from each other, with simulated hubs (`g2_pair.py`). `g2.py` is a short
implementation of the packets in Python, good to read first.

Two cores behind the same router can be tested with the real hubs (done on 2027-01-01): each one needs its own port
open in the router and `client_ip` with the public address. They tell that address to each other, and most of the
routers don't send a connection from inside to it back inside. Then a rule in the host of one of them has to change
the destination (`iptables -t nat -A OUTPUT -d <public address> -p tcp --dport <port> -j DNAT --to-destination ...`).
If only one of them has it, the transfer needs a *push*.

What we learned in the real network
-----------------------------------

The downloads and uploads of Gnutella2 didn't work before 3.3.0, and most of the causes gave no error. They are here because the
same traps wait for anybody who changes this code, or writes another client.

| What was seen | Why |
| --- | --- |
| No hub at all | the answers of the web caches have `\r` at the end of the lines, and we read none. And all the caches of the old list were gone |
| 11 minutes to connect again after a restart | the saved hubs were tried in any order. Now the ones that we were connected to are saved first, and tried first |
| A full hub, and no other to try | we didn't read `X-Try-Hubs`, only the name that Gnutella uses |
| The searches had no results | we sent `UDP` by TCP with the port closed in the router: the answers were lost |
| A result didn't start to download | only its last hash was kept, and it was the `md5`, that nobody asks for. All have to be kept |
| Shareaza answered 503 to everything, for 30 minutes | the header `X-Features: g2/1.0` was missing |
| The source closed after the first part | we closed it: its `Content-Range` of the tigertree has no unit nor size |
| Nobody found our files | the bits of `QHT` were the opposite ones. And the hubs were not told about the files that came later |
| They found them, but nobody could download them | our answers had the address of the hub in place of ours, and no `SZ` |
| The same message again and again by UDP | only its first part was acknowledged |
| The uploads were cut | each request had 30 seconds in all: with 10 KB/s, no part of more than 300 KB was complete |
| The second download of a source waited 30 seconds, up to 10 minutes | its connection was open, or closed by it, with nothing to ask for. It is closed now when there is nothing more |
| After a restart the downloads had no sources | they were saved, and not read |

So a change here has to be tested in both directions, and with another program: two cores of ours agree
with each other in the same mistakes.

What worked at the end, on 2027-01-01, as a leaf of a hub with Shareaza 2.7:

- Four files of other people's Shareaza, the biggest of 348 MB, with the right SHA-256.
- 28.4 MB uploaded, in 29 parts, to a gtk-gnutella of Internet that found us 4 minutes after we started.
- Between two cores in different hubs, files of 300 KB to 5 MB directly, and 40 MB only with a *push*, in 29 seconds. All of them
  identical.

What to expect: the first attempt to connect is about a minute after the start, and many hubs are full or don't answer.
Some minutes without a hub are normal.

What is missing
---------------

- IPv6.
- To ask the web caches sooner. The saved hubs are tried first, 15 each minute, so if none of them works any more it
  can take half an hour to connect.
- The other sources that Shareaza gives with each part, `Alt-Location` and `X-Alt`: we only read the old name,
  `X-Gnutella-Alternate-Location`.
- Trees of more than 256 parts, or blocks as big as the ones of the tree, for the files of more than 256 MB.
- To be a hub.
- The chat, the folders of a user (`BH`), the previews and the comments.
- `SS` in the hits, the state of the client and its queue: it is read, and not used.

Sources
-------

- Shareaza, its source: `G2Neighbour.cpp`, `G2Packets.h`, `QueryHit.cpp`, `Datagrams.cpp`, `Network.cpp`, `Handshakes.cpp`.
- gtk-gnutella, `src/core/g2`: a leaf too.
- The wiki with the specification, when it answers: `http://g2.doxu.org`.
