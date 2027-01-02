# eDonkey

How the network of eDonkey and eMule works, and what of it MLDonkey does. Written from our code (`src/networks/donkey`). The protocol was never published: what is known comes from looking at the network, and from the source of eMule.

- **Servers** know who has each file. They don't have the files.
- **Clients** share and download. Each one is connected to one server by TCP, and asks the others by UDP.
- [Kademlia](kademlia.md) does the work of the servers without them.

```mermaid
flowchart LR
    C([Our core]) <-->|TCP: login, searches, sources| S1[(Our server)]
    C <-->|UDP: searches, sources| S2[(Other servers)]
    C <-->|TCP: the files| A[Client with High ID]
    C <-.->|UDP: my place in your queue?| A
    B[Client with Low ID] -->|TCP, after a callback| C
    S1 -.->|callback| B
```

## Identities

| | |
| --- | --- |
| Hash of the client | 16 bytes, always the same for a client. Its bytes 5 and 14 (from 0) are `0E` and `6F` in eMule, and in MLDonkey too |
| High ID | the public IP of the client, as a number. Others can connect to it |
| Low ID | a number below 2^24 that the server gives when it couldn't connect to the port of the client. Others can only reach it through that server |

In the numbers of this protocol an address is its 4 bytes in the usual order, so a High ID can't end in `.0`. Look at yours with the command `id`.

Two clients with a Low ID can't exchange files. This is why the [port](../guide/first-start.md) has to be open.

## The hash of a file

The file is cut in chunks of 9,728,000 bytes, and the chunks in zones of 180 KB (184,320 bytes).

- File of less than one chunk: its MD4.
- Bigger: the MD4 of each chunk, one after the other, and the MD4 of all of that.
- If the size is an exact multiple of 9,728,000, one more hash is added at the end, the one of an empty chunk (`31D6CFE0D16AE931B73C59D7E0C089C0`).

A link has the name, the size and the hash: `ed2k://|file|<name>|<size>|<hash>|/`.

A chunk is the smallest part that can be checked, so it is not given to others before it is complete.

## The messages

By TCP:

| Bytes | Content |
| --- | --- |
| 1 | `E3` eDonkey, `C5` extension of eMule, `D4` the same as `C5` and compressed with zlib after the opcode |
| 4 | length of what follows |
| 1 | opcode |
| | fields |

By UDP there is no length: the first byte, the opcode and the fields. The numbers are little endian, and a string is 2 bytes of length and its text.

Many messages end with **tags**: how many (4 bytes), and for each one its type, its name and its value.

| Type | Value |
| --- | --- |
| 2 | string |
| 3 | number of 4 bytes |
| 4 | number with decimals, 4 bytes |
| 8 | number of 2 bytes |
| 9 | number of 1 byte |

The name is a string too, usually of one byte: `01` name, `02` size, `03` type, `11` version, `15` sources, `FB` version of eMule.

## With the server

```mermaid
sequenceDiagram
    participant C as Our core
    participant S as Server
    C->>S: 1 login: our hash, port, name, version
    S-->>C: TCP connection to our port, to try it
    S->>C: 64 our ID, and what the server can do
    S->>C: 56 messages, 52 users and files
    C->>S: 21 files that we share
    C->>S: 20 more servers?
    S->>C: 50 list of servers
    C->>S: 25 who has this file?
    S->>C: 66 sources: ID and port of each one
    C->>S: 22 search
    S->>C: 51 results
```

| Opcode | From | Content |
| --- | --- | --- |
| 1 | us | login |
| 20 | us | ask for the list of servers |
| 21 | us | files that we share: how many, and hash, ID, port and tags of each one |
| 22 | us | search |
| 25 | us | sources of a file: hash and size. If it has more than 4 GB, a 0 and the size in 8 bytes |
| 28 | us | tell the client with this Low ID to connect to us |
| 33 | us | more results of the last search |
| 5 | server | our version is too old |
| 50 | server | servers: address and port |
| 51 | server | results: hash, ID, port and tags of each file |
| 52 | server | users and files that it has |
| 53 | server | a client wants us to connect to it: address and port |
| 54 | server | the client of a 28 can't be found |
| 56 | server | text |
| 64 | server | our ID, and its flags |
| 65 | server | name and description |
| 66 | server | sources: hash, how many, and ID and port of each one |

The flags of 64: 1 zlib, 8 short tags, `10` unicode, `80` numbers in the tags of the searches, `100` files of more than 4 GB, `200` and `400` obfuscation. We don't use obfuscation.

A source with a Low ID is only useful if it is in the same server as us.

### Searches

The content of 22 is a tree, written from its root:

| Bytes | Node |
| --- | --- |
| `00 00` | AND, and then its two parts |
| `00 01` | OR |
| `00 02` | NOT: the first one and not the second |
| `01` | a word |
| `02` | a string, and the name of its tag: `02 "Audio" 03` |
| `03` | a number of 4 bytes, 1 (at least) or 2 (at most), and the name of its tag |

So `linux` with at least 1 MB is `00 00`, `01 "linux"`, `03 1048576 01 02`. A server with the flag 1 can answer in packets `D4`.

### By UDP

The port is the one of TCP and 4 more, for the servers and for us.

| Opcode | Content |
| --- | --- |
| 150, 151 | is it alive? A number that it has to send back, and its users, files and limits |
| 152, 146 | search, as 22 |
| 153 | results |
| 154, 155 | sources of several files, and the answer |
| 160, 161 | servers that it knows |
| 162, 163 | name and description |

This is how all the servers of the list are asked, and not only ours. A server takes for an attack who asks too much: we ask for 3 files each minute at most to each one.

## Between clients

```mermaid
sequenceDiagram
    participant C as Our core
    participant S as Source
    C->>S: 1 hello: who I am
    S->>C: 76 hello
    C->>S: C5 01, C5 02 what each one can do
    C->>S: 88 do you have this file? These are my chunks
    S->>C: 89 yes, it is called...
    C->>S: 79 which chunks?
    S->>C: 80 these
    C->>S: 81 their hashes?
    S->>C: 82 hashes
    C->>S: 84 I want to download
    S->>C: C5 60 you are the number 250 in my queue
    Note over C,S: the connection is closed.<br/>Each 10 minutes or more,<br/>by UDP: 144 and 145
    S->>C: 85 it is your turn
    loop while it has a slot for us
        C->>S: 71 up to three zones
        S->>C: 70, or C5 40 compressed: the data
    end
    C->>S: 86 I don't need more
```

| Opcode | Content |
| --- | --- |
| 1, 76 | hello and its answer: hash, ID, port, tags, and the server of the client |
| 88, 89, 72 | ask for a file, its name, and "I don't have it" |
| 79, 80 | its complete chunks: how many, and one bit for each, from the least significant one. 0 chunks is "all of them" |
| 81, 82 | hashes of the chunks. Together they have to give the hash of the file, or they are not used |
| 84, 92 | ask for a place in the queue, and the place |
| 85, 87 | here is a slot; there are no more slots |
| 71 | three starts and three ends, 0 and 0 if it is not used |
| 70 | hash, start, end and the bytes |
| 86, 73 | I don't want the slot; I have finished |
| 78 | chat |
| 74, 75 | list of the shared files, for friends |

The ones of eMule, in packets `C5`:

| Opcode | Content |
| --- | --- |
| `01`, `02` | version and extensions of each one |
| `40` | part compressed with zlib |
| `60` | place in the queue |
| `61` | comment and rating of the file |
| `81`, `82` | ask for sources, and the sources that it knows |
| `85`, `86`, `87` | public key, signature, and the number to sign |
| `92`, `93` | several questions in one packet |
| `A1`, `A2`, `A3` | the same as `40`, 71 and 70, with positions of 8 bytes, for files of more than 4 GB |
| `A5` | captcha, before a chat |

By UDP between clients: 144 asks if we are still in the queue, 145 is the place, and 147 is "the queue is full".

### Who is first in the queue

In eMule a client waits less if it has given us more: its credits. Each one keeps the ones of the others, by their hash. To avoid that somebody copies a hash there is **SecureUserIdent**: each client has an RSA key of 384 bits (`client_private_key` in `donkey.ini`), sends its public key (`85`), and signs (`86`) the key and the number that the other one sends (`87`). A hash that had a key before and now can't sign is a false one.

Our core signs and checks, if it is built with Crypto++ and `enable_sui` is on. It doesn't keep credits nor a long queue: when a slot is free, it goes to any of the clients that wait for one, by chance. There are reserved slots for friends, for small files and for the files marked as *release*. The reasons of the first authors are in [`mldonkey-design.tex`](../pending/mldonkey-design.tex).

### What we tell that we can do

Compressed parts, sources exchange, SecureUserIdent, files of more than 4 GB, comments and captcha. We don't say that we have unicode names in the messages, AICH, obfuscation, or several questions in one packet, although we understand this one.

## What is missing

- **Obfuscation** of the connections. A client that only accepts them can't talk with us.
- **AICH**, the tree of hashes of 180 KB that finds which zone is wrong. Without it a bad chunk is downloaded again, and we can't say who sent it.
- IPv6, that nobody has in this network.

## In the code

| What | Where |
| --- | --- |
| Messages with the servers | `donkeyProtoServer.ml`, `donkeyServers.ml` |
| Messages between clients | `donkeyProtoClient.ml`, `donkeyClient.ml` |
| By UDP | `donkeyProtoUdp.ml`, `donkeyUdp.ml` |
| Tags, and the first bytes | `donkeyMftp.ml` |
| Files, links and hashes | `donkeyGlobals.ml`, `donkeyInteractive.ml`, `donkeyShare.ml` |
| SecureUserIdent | `src/utils/lib/CryptoPP_stubs.c` |
| Queues of sources | `src/daemon/common/commonSources.ml` |

To see the messages: `set verbosity "mc ms mr verb"`. Tests: `amule.py` (a real aMule), `same_md4.py`, `missing_network.py` and others in `tools/e2e`.
