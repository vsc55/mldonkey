# Direct Connect

How the network works, and what of it MLDonkey does. There are two protocols, and we only speak the old one, **NMDC**, with the extensions of DC++ that everybody uses. The other one, ADC, is for `adc://` hubs, and MLDonkey can't enter in them. Written from our code (`src/networks/direct_connect`) and from the old notes [`dc1.txt`](../pending/dc1.txt) and [`dc.txt`](../pending/dc.txt).

- **Hub**: a server where the users chat and search. It doesn't have files, nor knows who has them.
- **Client**: each user, with a name (*nick*) that nobody else has in that hub.
- **Active** client: others can connect to its port. **Passive**: not (`DC-firewalled`).

```mermaid
flowchart LR
    A([Our core]) <-->|TCP: chat, searches| H[(Hub)]
    B[Active client] <--> H
    P[Passive client] <--> H
    B -.->|UDP: results| A
    A <-->|TCP: files and lists| B
    P -->|TCP: it has to connect itself| A
```

Two passive clients can't exchange files.

## The messages

Text, that ends with `|`. A command begins with `$`, and a message of the chat is `<nick> text|`. There are no lengths: a `|` or a `$` in a text has to be written as `&#124;` and `&#36;`.

The text has the character set of each hub: `default_encoding`, CP1252 if nothing else is said.

## Entering a hub

```mermaid
sequenceDiagram
    participant C as Our core
    participant H as Hub
    H->>C: $Lock (text) Pk=(program)
    C->>H: $Supports NoGetINFO NoHello TTHSearch HubTopic
    C->>H: $Key (answer to the text)
    C->>H: $ValidateNick (our nick)
    opt the nick has a password
        H->>C: $GetPass
        C->>H: $MyPass (password)
    end
    H->>C: $Hello (our nick)
    C->>H: $Version, $GetNickList
    C->>H: $MyINFO (who we are)
    H->>C: $NickList, $OpList, $MyINFO of each user
    H->>C: $HubName, chat...
```

- `$Supports` is only sent if the text of `$Lock` begins with `EXTENDEDPROTOCOL`.
- `$ValidateDenide` is "that nick is taken", and `$BadPass` a wrong password. Passwords go **without encryption**: don't use one of other places. They are in `hubs_passwords`.
- `$HubIsFull` and `$ForceMove` (go to another hub) end the connection.

The **key** is made with the text of `$Lock`, before ` Pk=`. It is not security, it only was to keep other programs out:

1. The first byte: XOR of itself, the last one, the one before the last, and 5.
2. Each one of the others: XOR of itself and the one before it.
3. In each result, the two halves of the byte change places.
4. The results 0, 5, 36, 96, 124 and 126 are written as `/%DCN000%/`, `/%DCN005%/`...

`$MyINFO` says who each one is, and the clients show it in the list of users:

```
$MyINFO $ALL nick text<MLDC V:3.4.0,M:A,H:1/0/0,S:2>$ $DSL^A$mail$1234567$|
```

`M` is active or passive, `H` in how many hubs (as a guest, registered, operator), `S` the upload slots. After the kind of connection there is a byte with the state (1 is normal, here `^A`), and at the end the bytes that it shares. Many hubs don't accept who shares little.

| Command of the hub | |
| --- | --- |
| `$Hello`, `$Quit` | a user comes, a user goes |
| `$OpList` | the operators |
| `$To: <nick> From: <nick> $<nick> text` | private message |
| `$Search`, `$SR` | a search, and a result |
| `$ConnectToMe`, `$RevConnectToMe` | see [below](#connecting-to-a-client) |
| `$UserIP` | our public address |
| `$HubTopic`, `$HubName` | text and name of the hub |

## Searching

An active client gives its address, and the results come by UDP to the same number of port (4444). A passive one gives its nick, and they come through the hub.

```
$Search 203.0.113.5:4444 T?F?1048576?1?ubuntu$iso|
$Search Hub:nick F?F?0?9?TTH:LWPNACQDBZRYXW3VHJVCJ64QBZNGHOHHHZWCLNQ|
```

What is between the `?`:

1. Is there a limit of size? `T` or `F`.
2. Is it the biggest size (`T`), or the smallest one (`F`)?
3. The size.
4. Kind: 1 any, 2 audio, 3 compressed, 4 documents, 5 programs, 6 pictures, 7 video, 8 directories, 9 by hash.
5. The words, with `$` in place of the spaces, or `TTH:` and the hash.

The hash is the **TTH**: the root of the tree of Tiger hashes of the file, in base 32. It is the only way to know that two files are the same one: the names are free. We only answer to the kinds 1 and 9, with 10 results at most, 5 if the other one is passive.

A result, where `␅` is the byte 5:

```
$SR nick directory\file.iso␅702545920 2/3␅TTH:LWPNAC... (hub address:port)|
```

`2/3` are its free slots and all of them. For a passive client, the hub needs another `␅` and the nick at the end.

## Connecting to a client

```mermaid
sequenceDiagram
    participant A as Our core
    participant H as Hub
    participant B as Client
    alt we are active
        A->>H: $ConnectToMe (its nick) (our address)
        H->>B: the same
        B->>A: TCP connection
    else we are passive
        A->>H: $RevConnectToMe (our nick) (its nick)
        H->>B: the same
        B->>H: $ConnectToMe (our nick) (its address)
        H->>A: the same
        A->>B: TCP connection
    end
```

And in that connection, both of them at the same time:

```mermaid
sequenceDiagram
    participant A as Our core
    participant B as Client
    Note over A,B: who has connected speaks first
    B->>A: $MyNick, $Lock EXTENDEDPROTOCOL...
    A->>B: $MyNick, $Lock, $Supports
    A->>B: $Direction Download 9708, $Key
    B->>A: $Supports, $Direction Upload 666, $Key
    A->>B: $ADCGET file TTH/(hash) 0 -1
    B->>A: $ADCSND file TTH/(hash) 0 702545920
    B->>A: the bytes of the file
    A->>B: the next $ADCGET, if there is another one
```

`$Direction` says who wants to download, with a number by chance. If both of them want to, the biggest number goes first. We send the number 0 when we are going to upload, to lose always.

`$MaxedOut` is "I have no free slots", and `$Error` and `$Failed` any other problem.

### Asking for a file

It depends on what the other one says in `$Supports`:

| It has | We ask with | It answers |
| --- | --- | --- |
| `ADCGet` and `TTHF` | `$ADCGET file TTH/<hash> <start> <bytes>` | `$ADCSND` and the data. -1 bytes is "until the end" |
| `XmlBZList` | `$UGetBlock <start> <bytes> <name>`, in UTF-8 | the same as `$Get` |
| nothing | `$Get <name>$<start, from 1>` | `$FileLength <size>`. We send `$Send`, and then the data come |

We say `MiniSlots`, `XmlBZList`, `ADCGet` and `TTHF`. There is no compression (`ZLIG`), nor the tree of hashes (`TTHL`).

When a download continues, we ask for the last 128 bytes again and compare them. If they are not the same, it is another file.

### When all the data came

A file with the right size can be another one. So its TTH is computed, in parts of 16 MB, and compared with the one that was asked for. Until then it is still a download, and it is not in the incoming directory.

```mermaid
flowchart TD
    A[All the data came] --> B{Is its TTH known?}
    B -->|no| F[Finished]
    B -->|yes| C[Compute it] --> D{Is it the same?}
    D -->|yes| F
    D -->|no| E{Who sent it?}
    E -->|only one user| G[From zero, without that user]
    E -->|several| H[From zero, with all of them]
    H -->|the third time| P[Paused]
```

- The log says it, and the GUIs get a warning.
- Everything is downloaded again, as we don't ask for the tree (`TTHL`), that would say which part is wrong.
- After a pause, the users that sent another thing can send it again.
- It is also checked after a restart, if the core stopped before the end of this.
- A download without TTH is not checked. They come from old clients, that don't say it in their results.

### The list of files

Everybody can ask for what a user shares. It is a file as any other, with a fixed name: `files.xml.bz2`, or the old `MyList.DcLst`, compressed with Huffman (`che3.ml`).

```xml
<FileListing Version="1" CID="..." Base="/" Generator="MLDC-3.4.0">
  <Directory Name="incoming">
    <File Name="file.iso" Size="702545920" TTH="LWPNAC..."/>
  </Directory>
</FileListing>
```

Ours is made again when the shared files change, and it has the ones that already have their TTH.

## What is missing

- The tree of hashes (`TTHL`): a download with a wrong part starts again from zero, and it is only known at the end.
- A file is downloaded from one client at a time. The others are only used if that one fails.
- ADC hubs (`adc://`).
- Encryption: `nmdcs://`, and the connections between clients with TLS, that are usual in the clients of today. Planned.

## In the code

| What | Where |
| --- | --- |
| Commands | `dcProtocol.ml` |
| The key | `dcKey.ml` |
| With the hub | `dcServers.ml` |
| With the clients | `dcClients.ml` |
| Shared files, TTH and lists | `dcShared.ml` |
| Commands of the console: `dcn`, `dcusers`, `dcinfo`... | `dcInteractive.ml` |

Tests: `dc_shares`, `dc_hashes`, `dc_restart`, `hub_names`, and `direct_connect`, with EiskaltDC++ and a simulated hub, in `tools/e2e`.
