# Kademlia and Overnet

Two networks without servers for the files of [eDonkey](edonkey.md). The clients keep, among all of them, who has each file and which files have each word. Both come from the same idea, that the [DHT of BitTorrent](bittorrent.md#dht) uses too.

| | Overnet | Kademlia |
| --- | --- | --- |
| Made by | the authors of eDonkey, in 2002 | eMule, in 2004 |
| Now | closed in 2006 | alive, in its version 2 |
| Option | `enable_overnet`, off | `enable_kademlia`, off |
| MLDonkey speaks | its only version | **only version 1**. The clients of today answer a part of it, so it finds a part of the network |

They only tell where the sources are. The files are downloaded with the messages between clients of eDonkey.

## The idea

- Each client has an identity of 128 bits, by chance. Files have their hash, and words the MD4 of their text: all of them are in the same space.
- The **distance** between two of them is their XOR, read as a number.
- What is known about a file is kept by the clients whose identity is nearest to its hash. Nobody decides it: everybody finds the same ones.
- Each client knows many others near to itself, and a few far from it. Each step of a search gets at least one bit nearer, so a network of a million clients needs about 20.

```mermaid
sequenceDiagram
    participant C as Our core
    participant A as Known client
    participant B as Nearer client
    participant N as The nearest one
    C->>A: who is near to this hash?
    A->>C: B and others
    C->>B: who is near to this hash?
    B->>C: N and others
    C->>N: who has this file?
    N->>C: sources: address and port
    C->>N: publish: I have it too
```

To find a file by its name, first the MD4 of one of its words is searched, and the nearest clients have the files with that word and their tags. Then the hash of the chosen file is searched, for its sources.

## Our table

128 lists, one for each number of first bits that are the same as ours. The lists are checked each minute, and a client that doesn't answer is removed.

| Each | |
| --- | --- |
| second | the next step of the open searches, and a ping. Three unknown clients if we have less than 40 |
| minute | clean the lists |
| 15 minutes | a search to fill the lists |
| 30 minutes | publish our files again: the others forget them after some time |

The first clients come from a file of the web (a `web_infos` of kind `kad`, that is a `nodes.dat`), and from the clients of eDonkey that say their port.

## Messages of Kademlia

By UDP. The first byte is `E4`, or `E5` if the rest after the opcode is compressed with zlib.

| Opcode | Content |
| --- | --- |
| `00`, `08` | give me clients; 20 of them |
| `10`, `18` | hello, and its answer: our own identity and ports |
| `20` | who is near? How many are wanted, the target, and the identity of who receives it |
| `28` | the answer: the target and the clients |
| `30`, `38` | search of a target: 1 sources, 0 words. The answer has the results with their tags |
| `40`, `48` | publish, and its answer |

A client is 25 bytes: identity (16), IP (4), UDP port (2), TCP port (2) and type (1). Two things are easy to get wrong:

- The identities are four numbers of 4 bytes in little endian, so the bytes of each group are in the opposite order as in eDonkey.
- The IP is in the opposite order too.

A source that is published has always the address where the packet comes from, and not the one that it says: nobody can publish another one as a source.

## Messages of Overnet

The first byte is `E3`, as in eDonkey. The notes [`overnet.txt`](../pending/overnet.txt) have some real packets.

| Opcode | Content |
| --- | --- |
| 10, 11 | give me clients, and the clients |
| 12, 13 | here I am, and its answer |
| 14, 15 | who is near to this target? The clients |
| 16, 17, 18 | give me what you have of this target, a result, and "nothing" |
| 19, 20 | publish, and its answer |
| 24, 25, 26 | can you connect to my TCP port? |
| 27, 28, 29 | what is my IP? |
| 33 | that client doesn't answer |

A client is its identity, IP, UDP port and a last byte with how many times it has not answered.

## What is missing

- **Version 2 of Kademlia**, the one of eMule since 2008: other opcodes, keys against false addresses, and the check of who is behind a router. It is the thing to do if this network has to be useful again.
- Nothing in Overnet: nobody else has it now.

## In the code

Both are in `donkeyOvernet.ml`, a functor with two instances: `donkeyProtoOvernet.ml` and `donkeyProtoKademlia.ml` have the messages of each one. Their commands begin with `ov_` and `kad_`: `kad_stats`, `kad_buckets`, `kad_boot <ip> <port>`, `kad_web [<url>]`, `kad_link <link>`. Test: `overnet.py` in `tools/e2e`.
