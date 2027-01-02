# Gnutella

How the network works, and what of it MLDonkey does. Written from our code (`src/networks/gnutella`) and from the old notes, [`gnutella.txt`](../pending/gnutella.txt) and the [specification of 0.4](../pending/gnutella_protocol_0.4.pdf). [Gnutella2](gnutella2.md) is another network, although much of the code is the same.

- **Ultrapeer**: has many clients connected, and sends the searches to the other ultrapeers.
- **Leaf**: connected to a few ultrapeers. MLDonkey is always a leaf, with 5 of them (`max_ultrapeers`).

There is no server. A search goes from one ultrapeer to the next ones, and each message has a number with how many steps it can still do.

```mermaid
flowchart LR
    C([Our core]) -->|query| U1((Ultrapeer))
    U1 -->|query| U2((Ultrapeer))
    U1 -->|query| U3((Ultrapeer))
    U2 -->|query| L[Leaf with the file]
    L -.->|hit| U2 -.->|hit| U1 -.->|hit| C
    C <==>|the file, by HTTP| L
```

A hit comes back by the same way: each one remembers from whom the query with that identity came.

## Entering the network

1. The first addresses come from the web caches of `hostfiles`: `GET <cache>?hostfile=1&client=MLDK&version=<version>`, and the answer has an address in each line. They are asked twice a day at most. The ultrapeers of the last time are saved.
2. TCP connection and a handshake of three parts, as in HTTP:

    ```
    leaf:      GNUTELLA CONNECT/0.6     User-Agent, X-Ultrapeer: False, X-Ultrapeer-Needed: True,
                                        X-Query-Routing: 0.1, Vendor-Message: 0.1, X-Max-TTL: 4,
                                        Listen-IP, Remote-IP, Accept-Encoding: deflate
    ultrapeer: GNUTELLA/0.6 200 OK      X-Ultrapeer: True, Content-Encoding: deflate, ...
    leaf:      GNUTELLA/0.6 200 OK      X-Ultrapeer: False, Content-Encoding: deflate
    ```

    A 503 is a full ultrapeer. Its `X-Try-Ultrapeers` has others, and we try them first.

3. Then messages, in both directions.

## The messages

A header of 23 bytes, and the content. The numbers are little endian.

| Bytes | Content |
| --- | --- |
| 0-15 | identity of the message (GUID). An answer has the one of its question |
| 16 | kind |
| 17 | TTL: how many more steps it can do |
| 18 | hops: how many it has done |
| 19-22 | length of the content |

| Kind | | Content |
| --- | --- | --- |
| `00` | ping | nothing |
| `01` | pong | port (2), IP (4), files (4), KB (4), and extensions (GGEP) |
| `02` | bye | code (2) and text: why it closes |
| `30` | table of words | see [below](#the-table-of-words) |
| `31` | of a maker | 4 letters, number and version: `BEAR`/4 hops flow, `BEAR`/7 and `GTKG`/7 connect back |
| `40` | push | GUID of the client (16), number of the file (4), our IP (4) and port (2) |
| `80` | query | flags (2), words, a 0, extensions, a 0 |
| `81` | hit | see below |

As a leaf we never pass the messages of others.

### Query

The first two bytes were the smallest speed of who answers. Now they are flags, and the bit `80` of the first byte says so: the clients of today drop the queries without it.

The extensions are texts with the byte `1C` between them: `urn:` is "I want the hashes in the answers". To find more sources of a file, the words are `\` and the extension is its hash: `urn:sha1:<hash>`. We ask each hour for each download.

### Hit

| Bytes | Content |
| --- | --- |
| 0 | how many files |
| 1-2, 3-6 | port and IP of the client |
| 7-10 | its speed |
| | each file: number (4), size (4), name, a 0, extensions, a 0 |
| | 4 letters of the program, `MLDK` in ours, and the length of its open data |
| | flags: it can't receive connections, it is busy, it has already given something |
| last 16 | GUID of the client, for a push |

The flags are two bytes: one says which bits are known, and the other one their values. In the first bit (the push) they are in the opposite order as in the others: this is how the first program did it, and it stayed so.

The extensions of each file have its hashes: `urn:sha1:`, or `urn:bitprint:` with the SHA1 and the root of the tigertree. Without one of these we can't be sure of what the file is.

### The table of words

An ultrapeer only sends us the queries whose words are all in our table. It is an array of 2^10 entries, one for each hash of a word:

1. Reset: `00`, the size (4 bytes), and the value of "infinity", 7.
2. Patch: `01`, number of part, how many, `01` if it is compressed with zlib, 4 bits for each entry, and the differences. An entry with a word goes from 7 to 1.

The hash: the bytes of the word in lower case, XOR in groups of 4 as a number, multiplied by `4F1BBCDC`, and the top 10 bits of the lowest 32. The names of the files, of their directories and their hashes are in the table.

## Downloading

HTTP/1.1, and a client can be asked for several parts in the same connection:

```
GET /uri-res/N2R?urn:sha1:<hash> HTTP/1.1       by its hash
GET /get/2975/file.ogg HTTP/1.1                 by the number of its hit
Range: bytes=0-262143
```

- The answer is `206`, or `503` when it is busy: we wait what its `Retry-After` says.
- `X-Gnutella-Content-URN` has the hash of the file, and `X-Gnutella-Alternate-Location` other sources.
- `X-Thex-URI` says where the **tigertree** is: with it each part is checked, and a wrong one is downloaded again. Without the tree, the complete file is checked with its SHA1. We ask for it with a range, and who asks us with `Accept: application/dime` gets it in the format DIME.

### Push

A client that can't receive connections has to connect to us:

```mermaid
sequenceDiagram
    participant C as Our core
    participant U as Ultrapeers
    participant S as Source, closed port
    C->>U: push: its GUID, our address
    U->>S: the same, back by the way of its hit
    S->>C: TCP connection: GIV (number):(GUID)/(name)
    C->>S: GET
    S->>C: the file
```

It needs that our port is open: 6346, TCP and UDP (`GNUT-client_port`). In the other direction, a push for our GUID makes us connect to its address, if it is a public one.

## What is missing

- To be an ultrapeer, and searches by UDP (GUESS, `GTKG`/7).
- Connections between two clients behind routers.
- IPv6 and TLS.
- The DHT of LimeWire, that has gone with it.

The network is small now. The web caches have few addresses, and the first connection can take some minutes.

## In the code

| What | Where |
| --- | --- |
| Messages | `gnutellaProto.ml` |
| Table of words, headers, files that are asked for | `gnutellaProtocol.ml` |
| Handshake, connecting to the ultrapeers | `gnutellaServers.ml` |
| What is done with each message | `gnutellaHandler.ml` |
| Downloads, uploads, push | `gnutellaClients.ml` |
| Web caches | `gnutellaRedirector.ml` |

`gnutellaServers.ml`, `gnutellaClients.ml`, `gnutellaProtocol.ml` and others are also the ones of Gnutella2, see [Gnutella2](gnutella2.md#in-the-code): a change has to be tried in both.

It is off in a new installation: `set enable_gnutella true`. Test: `gnutella`, with gtk-gnutella and a simulated web cache, in `tools/e2e`.
