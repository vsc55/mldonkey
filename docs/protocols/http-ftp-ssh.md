# HTTP, FTP and SSH

The downloads from an address are another network for the core, *FileTP* (`src/networks/fileTP`). It has no searches, servers nor uploads: each web server is a client with the complete file.

```mermaid
flowchart TD
    U[dllink http://...] --> S{{"Ask for the size"}}
    S -->|HTTP: HEAD| F
    S -->|FTP: SIZE| F
    S -->|SSH: get_range size| F
    F["New download"] --> R["Ask for a part that is missing"]
    R --> W["Write it"]
    W --> Q{{"Complete?"}}
    Q -->|no| R
    Q -->|yes| E[To the incoming directory]
```

If the size can't be known, the download doesn't start, or it is paused with the reason.

- All the downloads from the same server share one connection, one after the other.
- With `FTP-chunk_size` 0, the default, the file is asked for from where it is until its end. With another value it is cut in parts, and several connections can be used.
- A file can have several addresses: `mirrors` has groups of addresses that are the same place.
- **The result is not checked**: these protocols have no hashes. If you know the one of the file, compare it.

## HTTP

```
GET /file.iso HTTP/1.1
Host: example.org
User-Agent: MLDonkey/3.4.0
Referer: http://example.org/
Range: bytes=1048576-702545919
Connection: Keep-Alive
Authorization: Basic ...          if the address has user and password
```

| Answer | |
| --- | --- |
| `206` with `Content-Range` | that part is written |
| `200` with the complete file | the server can't continue a file: it comes again from the start, and what we had is dropped |
| `301`, `302`, `303`, `307`, `308` with `Location` | the download continues in that address, that can be in another server |
| `401`, `403`, `404`, `410` in the address of a redirection that had given data | it was only for a time: the first address is asked again |
| others | the download is paused, with the code |

- The next part is only asked for when the last one has arrived: some servers close the connection after each answer, and then the end of the file would be lost.
- The part has to be inside of the file and have the length that the headers say, or the connection is closed.

### Redirections

The first request is a `HEAD`, for the size, without accepting compression: the size would be another one. A server that doesn't say it can't be used. It follows the redirections too. Then:

- 10 in a row at most, without data between them.
- Only to `http` and `https`. `Location` can be a part of the address.
- The password of the address goes on only in the same server and port, or from `http` to `https` with the usual ports. Another server gets the site in the `Referer`, not the page.
- `files.ini` has the address that the user gave. After a restart, or with `resume`, the download starts from it.

### HTTPS

The same messages, inside of TLS 1.2 or 1.3 (GnuTLS, in `tls.ml`). The name of the site goes in the SNI, but never an address.

- The certificate has to be signed by an authority of the system, and be for that name or address, and for today. If not, the connection ends in the handshake, before the request.
- Some servers close the connection without the end of TLS. If the answer had `Content-Length` and it is all there, it is good; if not, it was cut, and it is an error.
- Through a proxy, first `CONNECT host:port`, with the password of the proxy, and then TLS with the site.
- A redirection can go from HTTP to HTTPS, and back. From HTTPS to HTTP it loses the password and the cookies, as with another host.
- The limits of speed count the encrypted bytes.

## FTP

Always in passive mode, and always in binary. What we send after each answer:

```mermaid
sequenceDiagram
    participant C as Our core
    participant S as FTP server
    S->>C: 220
    C->>S: USER anonymous
    S->>C: 331
    C->>S: PASS
    S->>C: 230
    C->>S: SYST, PWD, TYPE I, CWD (directory)
    S->>C: 250
    C->>S: PASV
    S->>C: 227 (a1,a2,a3,a4,p1,p2)
    C->>S: second connection, to the port p1 x 256 + p2
    C->>S: REST (where to continue)
    S->>C: 350
    C->>S: RETR (file)
    S->>C: the file, in the second connection
```

- The second connection goes to the server we are talking with, **not** to the address of `227`: with another one, a server could make us connect to any place.
- `530` with "too many users", or something similar, is tried again later. With another reason the download is paused, as with `550`, "that file doesn't exist".
- There is no FTP with encryption.

## SSH

The core starts the program `ssh`, and in the other computer there has to be [`get_range`](../../tools/get_range.ml), one of the programs of `make utils`. The user who runs the core needs a key without a password, and to have entered that server once.

```
get_range size './file.iso' 2>&1 ; exit          [SIZE 702545920]
get_range range 0 1048576 12 './file.iso'        [SEGMENT 12 0 10240 13656]
                                                 (10240 bytes, in base 64)
                                                 [/SEGMENT]
```

- The path begins in the directory of the user: `ssh://server/file.iso` is `~/file.iso`.
- `range` sends the data in base 64, a third more. `rangex` sends them as they are: `set FTP-range_arg rangex`.
- `remote_shells` says which command to use for a server, for example with another user or another port.
- The names are between quotes for the remote shell, and a server can't begin with `-`: an address can't be an option or a command.

## In the code

| What | Where |
| --- | --- |
| What is common: clients, parts, trying again | `fileTPClients.ml` |
| Each one of the three | `fileTPHTTP.ml`, `fileTPFTP.ml`, `fileTPSSH.ml` |
| New downloads from an address | `fileTPInteractive.ml` |
| Headers and redirections, for all the core | `src/utils/net/http_client.ml` |

Another protocol is a record with five functions, as the one at the end of each of those files, and a line in `fileTPMain.ml`.

Tests: `http_downloads`, `https`, `https_trackers`, `no_tls`, `redirections`, `http_redirections`, `transfers` and `ftp_ssh`, in `tools/e2e`.
