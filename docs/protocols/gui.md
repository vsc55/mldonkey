# GUI protocol

The binary protocol between the core and the graphical programs. By default, the core listens in the port 4001 (`gui_port`).

It is defined by `guiProto.ml` (the messages), `guiEncoding.ml` and `guiDecoding.ml` (how they are written and read), in `src/daemon/common/`, and `driverInterface.ml`, in `src/daemon/driver/` (what the core does with them). This page describes the version **46**, and was checked with a small client against a real core.

## Messages

```
| size (4 bytes) | opcode (2 bytes) | fields |
```

The size is the one of the opcode and the fields, without its own 4 bytes. **All the numbers are little endian.** There is nothing between the fields.

The same opcode is a different message in each direction. A program has to ignore the messages that it doesn't know, and the fields that are left at the end of the ones that it knows: new versions add them there.

## Types

| Type | How it is written |
| --- | --- |
| int8, int16, int32, int64 | 1, 2, 4 and 8 bytes. The int32 of the core go from -2^30 to 2^30-1 |
| bool | int8, 0 or 1 |
| string | int16 with the length in bytes, and the text in UTF-8. If the length is 65535, an int32 with the real one comes after it |
| float | a string with two decimals and a point: `12.50` |
| list | int16 with the number of elements, and the elements |
| md4 | 16 bytes |
| ip | 4 bytes in the usual order: 192.0.2.1 is `c0 00 02 01`. In the messages of the core, followed by an int8 with the number of the country |
| address | int8: 0 and an ip, or 1, a string with the name and an int8 with the country. Then a bool: it is in the lists of blocked addresses |
| age | int32, seconds since then |
| tag | string with the name, and int8 with the kind of value: 0 and 1 int32, 2 string, 3 ip, 4 int16, 5 int8, 6 two int32 |

Downloads, clients, servers, networks... have a number (int32), that is theirs while the core runs. A new start can give others.

## Start of a connection

1. The core sends `CoreProtocol` (0): its version, its last opcode and the last one that it understands.
2. The program sends `GuiProtocol` (0) with its own version. From then on both use the lower one.
3. The program sends `Password` (52): the password first, and then the user.
4. If they are right, the core sends its networks, a welcome text, the options, the servers, the downloads... and then the changes as they happen. If not, `BadPassword` (47), and it closes the connection.

```mermaid
sequenceDiagram
    participant P as Program
    participant C as Core
    P->>C: TCP connection to the port 4001
    C->>P: CoreProtocol (0): I speak 46
    P->>C: GuiProtocol (0): I speak 46
    opt
        P->>C: GuiExtensions (47), InterestedInSources (64)
    end
    P->>C: Password (52)
    alt they are right
        C->>P: networks, options, servers, downloads...
        loop while it is connected
            C->>P: what changes
            P->>C: requests
        end
    else they are wrong
        C->>P: BadPassword (47)
        Note over P,C: the core closes the connection
    end
```

An example with the version 46, in hexadecimal. The first line is the core, that says 46, 69 and 85:

```
core:    0e 00 00 00  00 00  2e 00 00 00  45 00 00 00  55 00 00 00
program: 06 00 00 00  00 00  2e 00 00 00
program: 0e 00 00 00  34 00  03 00 61 62 63  05 00 61 64 6d 69 6e       password "abc", user "admin"
```

- There are 30 seconds for the password.
- Before it, the core only takes what is needed to start: the version, the password, `GuiExtensions` and `InterestedInSources`.
- The sources of the downloads are a lot of data. They come unless the program says `InterestedInSources` (64) with 0.
- With `GuiExtensions` (47) and the extension 1, the core doesn't send the changes: the program asks for what it wants.
- The password travels without encryption.

The smallest client, in Python:

```python
import socket, struct

def string(text):
    data = text.encode()
    return struct.pack('<H', len(data)) + data

def send(s, opcode, fields=b''):
    s.sendall(struct.pack('<iH', len(fields) + 2, opcode) + fields)

def receive(f):
    size, = struct.unpack('<i', f.read(4))
    data = f.read(size)
    return struct.unpack('<H', data[:2])[0], data[2:]

s = socket.create_connection(('127.0.0.1', 4001))
f = s.makefile('rb')
print(receive(f))                                   # CoreProtocol
send(s, 0, struct.pack('<i', 46))                   # GuiProtocol
send(s, 52, string('<password>') + string('admin')) # Password
while True:
    opcode, fields = receive(f)
    print(opcode, len(fields))
```

## From the core

The opcodes that are not here are of old versions.

| Opcode | Message | Fields |
| --- | --- | --- |
| 0 | CoreProtocol | version, last opcode from the core, last one from the program (int32) |
| 1 | Options_info | list of name and value (strings) |
| 3 | DefineSearches | list of name (string) and [query](#query) |
| 4 | Result_info | [result](#result) |
| 5 | Search_result | search, result (int32) |
| 6 | Search_waiting | search, answers that are missing (int32) |
| 9 | File_update_availability | download, client (int32), parts that it has (string) |
| 10 | File_add_source | download, client (int32) |
| 12 | Server_user | server, user (int32) |
| 13 | Server_state | server (int32), [state](#states) |
| 15 | Client_info | [client](#client) |
| 16 | Client_state | client (int32), [state](#states) |
| 17 | Client_friend | client (int32), int8: 0 normal, 1 friend, 2 contact |
| 18 | Client_file | client (int32), directory (string), result (int32) |
| 19 | Console | text (string) |
| 20 | Network_info | [network](#network) |
| 21 | User_info | number (int32), md4, name (string), ip, port (int16), list of tags, server (int32) |
| 23 | Room_message | room (int32), [message](#chat) |
| 24, 32 | Room_add_user, Room_remove_user | room, user (int32) |
| 26 | Server_info | [server](#server) |
| 27 | MessageFromClient | client (int32), text (string) |
| 28 | ConnectedServers | list of [servers](#server) |
| 31 | Room_info | number, network (int32), name (string), state (int8: 0 open, 1 closed, 2 paused), users (int32) |
| 34 | Shared_file_upload | number (int32), uploaded (int64), requests (int32) |
| 35 | Shared_file_unshared | number (int32): that file is not [shared](#shared-file) anymore |
| 36, 38 | Add_section_option, Add_plugin_option | [option](#option) of the core, or of a network |
| 46 | File_downloaded | download (int32), downloaded (int64), speed in bytes per second (float), seconds since a source was seen (int32) |
| 47 | BadPassword | seconds until another try is possible, 0 if it is now (int32) |
| 48 | Shared_file_info | [shared file](#shared-file) |
| 49 | Client_stats | uploaded, downloaded, shared (int64), number of shared files; speeds of upload TCP, download TCP, upload UDP, download UDP; downloads, finished ones (int32); list of network and its connected servers (int32) |
| 50 | File_remove_source | download, client (int32) |
| 51 | CleanTables | list of clients that are still valid, list of servers (int32). The others can be forgotten |
| 52 | File_info | [download](#download) |
| 53, 54 | DownloadFiles, DownloadedFiles | list of [downloads](#download) |
| 55, 56 | Uploaders, Pending | list of clients (int32) |
| 57 | Search | a search of the user |
| 58 | Version | version of the core (string) |
| 59 | Stats | network (int32), list of groups: name (string), time (int32), list of program, short name (strings), seen, banned, requests (int32), downloaded, uploaded (int64) |
| 60 | Request_refused | [a request that was not done](#refused-requests) |
| 61 | Accounts | [users and groups](#users-and-groups) |
| 62 | Account_result | the result of a change of them |
| 63 | Restart_pending | [the options that wait for a restart](#options-that-wait-for-a-restart) |
| 64 | System | [the processor, memory and connections](#state-of-the-server) |
| 65 | Disks | [the directories of the core and their disks](#state-of-the-server) |
| 66 | Trackers | [the trackers of a download](#trackers-of-a-download) |
| 69 | Torrent_file | [the `.torrent` of a download or shared file](#torrent-of-a-download) |

## From the program

If nothing else is said, the field is the number (int32) of the download, server or client.

| Opcode | Message | Fields |
| --- | --- | --- |
| 0 | GuiProtocol | version (int32) |
| 1 | ConnectMore | connect to more servers |
| 2 | CleanOldServers | remove the old servers |
| 3 | KillServer | stop the core |
| 8 | Url | a link to download (string) |
| 9 | RemoveServer | |
| 10 | SaveOptions | list of name and value (strings) |
| 11 | RemoveDownload | |
| 13 | SaveFile | download, name (string): the name of the finished file |
| 14, 15 | AddClientFriend, AddUserFriend | client, or user |
| 16, 17 | RemoveFriend, RemoveAllFriends | client; nothing |
| 21, 22 | ConnectServer, DisconnectServer | |
| 23 | SwitchDownload | download, bool: 1 resume, 0 pause |
| 24 | VerifyAllChunks | check again what is downloaded |
| 28 | SetOption | name, value (strings) |
| 29 | Command | a command of the console (string). The answer is a `Console` |
| 30 | Preview | |
| 33 | GetClient_files | |
| 34 | GetFile_locations | |
| 35, 36, 37, 38 | GetServer_info, GetClient_info, GetFile_info, GetUser_info | |
| 39 | SendMessage | room, [message](#chat) |
| 40 | EnableNetwork | network, bool |
| 42 | Search | number that the program chooses (int32), [query](#query), number of results (int32), kind (int8: 0 local, 1 in the networks, 2 subscription), network or 0 for all (int32) |
| 43 | MessageToClient | client, text (string) |
| 44, 45, 46 | GetConnectedServers, GetDownloadFiles, GetDownloadedFiles | nothing |
| 47 | GuiExtensions | list of extension (int32) and on or off (int8) |
| 48 | SetRoomState | room, state (int8) |
| 49 | RefreshUploadStats | nothing |
| 50 | Download | list of names (strings), result (int32), force (bool): also if it was downloaded before |
| 51 | SetFilePriority | download, priority (int32) |
| 52 | Password | password, user (strings) |
| 53 | CloseSearch | search, forget it (bool) |
| 54 | AddServer | network (int32), ip without country, port (int16) |
| 55 | MessageVersions | list of opcode (int16), it is from the program (bool), version (int32): another version for some messages |
| 56 | RenameFile | download, name (string) |
| 57, 58 | GetUploaders, GetPending | nothing |
| 59, 60 | GetSearches, GetSearch | nothing; search |
| 61, 62 | ConnectClient, DisconnectClient | |
| 63 | NetworkMessage | network, text (string) |
| 64 | InterestedInSources | bool |
| 65 | GetVersion | nothing |
| 66 | ServerRename | server, name (string) |
| 67 | ServerSetPreferred | server, bool |
| 68 | GetStats | network |
| 69 to 78 | | [users and groups](#users-and-groups) |
| 79, 80 | GetSystem, GetDisks | nothing. [State of the server](#state-of-the-server) |
| 81 | GetTrackers | download. [Its trackers](#trackers-of-a-download) |
| 85 | GetTorrentFile | 0 for a download or 1 for a shared file (int16), its number. [Its `.torrent`](#torrent-of-a-download) |

## Structures

### Download

number, network (int32); names (list of strings); md4; size, downloaded (int64); sources, active sources (int32); [state](#states-of-a-download); parts (string); list of network (int32) and availability of each part (string); speed (float); list of the age of each part; age of the download; [format](#format); name (string); seconds since a source was seen, priority (int32); comment (string); hashes (list of strings, `urn:...`); files inside: list of name (string), size (int64) and format (string); format (string); comments of other users: list of ip, name (string), rating (int8) and comment (string); owner, group (strings).

In *parts* there is a character for each one: `0` nothing, `1` some of it, `2` complete, `3` complete and checked.

### States of a download

int8: 0 downloading, 1 paused, 2 finished, 3 shared, 4 cancelled, 5 new, 6 stopped by an error, followed by a string with it, 7 waiting for its turn.

### Client

number, network (int32); kind (int8): 0 with ip and port (int16), or 1 with name (string), country (int8), md4, ip and port (int16), for the ones that we can't connect with; [state](#states); int8 as in `Client_friend`; list of tags; name (string); rating (int32); program (string); downloaded, uploaded in this session (int64); file that it is getting (string, or empty); age of the connection; mod of eMule, version (strings); identity verified (int8: 0 no, 1 yes, 2 unknown).

### Server

number, network (int32); [address](#types); port (int16); score (int32); list of tags; users, files (int64); [state](#states); name, description (strings); preferred (bool); version (string); most users, users with Low ID, soft limit, hard limit of files (int64); ping in milliseconds (int32).

### States

Of a client or a server, int8:

| | |
| --- | --- |
| 0 | not connected |
| 1 | connecting |
| 2 | connected, and saying who they are |
| 3 | downloading from it, followed by an int32 |
| 4 | connected |
| 5 | connected, and waiting in its queue, followed by its place (int32) |
| 6, 7, 8 | new, removed, in the black list |
| 9 | not connected, but in its queue, followed by its place (int32) |
| 10 | connected, in another state of its network |

### Network

number (int32); name (string); on (bool); file of its options (string); uploaded, downloaded (int64); connected servers (int32); list of what it has (int16): 0 servers, 1 rooms, 2 several networks, 3 virtual, 4 search, 5 chat, 6 supernodes, 7 upload, -1 others.

### Result

number, network (int32); names (list of strings); hashes (list of strings); size (int64); format, type (strings); list of tags; comment (string); already downloaded (bool); age.

### Shared file

number, network (int32); name (string); size, uploaded (int64); requests (int32); hashes (list of strings); files inside, as in a download; format (string).

Since the version 46:

- The last hash can be `urn:sha256:` and 64 hexadecimal digits in lower case. Without it the core doesn't know it: each file is read once, when there is nothing else to compute, and `share_compute_sha256` turns it off. The torrents don't have it.
- The message is sent again, complete and without asking, when that hash is known.
- `Shared_file_unshared` (35) comes when a file was removed or its contents have changed. The new contents have another number. It can come for a number that the program doesn't know.

### Option

section or network, description, name, type, help, value, default value (strings); advanced (bool); availability (int8): 0 it can be used, any other number means that it can't, 1 because it needs a network that this core was built without; since the version 46, needs a restart (int8): 1 if the core only reads it when it starts.

Only administrators get them. The value of an option is always a string. Change it with `SetOption`: the answer to a value that is not valid, or to a port in use, is a `Request_refused`.

### Query

int8 and its fields:

| | |
| --- | --- |
| 0, 1, 13 | AND, OR, and hidden: a list of queries |
| 2 | the first query and not the second one: two queries |
| 3 | a group with a name (string) and a query |
| 4 to 12 | two strings, the text to show and the value: 4 words, 5 smallest size, 6 biggest size, 7 format, 8 kind of file, 9 artist, 10 title, 11 album, 12 bit rate |

### Format

int8: 0 unknown; 1 type and description (strings); 2 AVI: codec (string), width, height, images per second, bit rate (int32); 3 MP3: title, artist, album, year, comment (strings), number, genre (int32); 4 OGG, a list of streams: see `buf_ogg` in `guiEncoding.ml`.

### Chat

int8: 0 from the server (string), 1 public, 2 private: user (int32) and text (string).

## Refused requests

Since the version 43, `Request_refused` (60) says that a request was not done:

| Field | |
| --- | --- |
| int16 | opcode of the request |
| int16 | 0 other reason, 1 the user has no permission, 2 the option can't be changed while the core runs, 3 value that is not valid. There can be more: show the text |
| int32 | the download, server, network or client, or -1 |
| string | the option, if it was about one |
| string | a text for the user, in English |

The same text comes before in a `Console`, for the old versions. There is none for the commands (29), whose answer is the text itself.

## Options that wait for a restart

Since the version 46, and only for administrators. `Restart_pending` (63) has the options that were changed and that the core only reads when it starts: a list of name, as in the options, value in use and new value (strings).

It is always the complete list. It comes after the login, when all the options were sent and also if it is empty, and each time that it changes, after the `Options_info` (1) with the new value. An option that gets its old value again leaves the list. The command `restart_pending` shows the same.

The opcode 63 of the program is another message.

## State of the server

Since the version 46, and only for administrators: the others get a `Request_refused`. The program asks when it wants.

`System` (64) is the answer to 79. What the core can't know is -1: only Linux has everything.

| Field | |
| --- | --- |
| int32, int32 | seconds since the core started, and since the computer did |
| string | system |
| int32 | processors |
| int64 | milliseconds of a clock that only goes forward |
| int64 | milliseconds of processor that the core has used |
| int64 | milliseconds that all the processors have worked since the computer started |
| int32 (3) | load of 1, 5 and 15 minutes, by 100 |
| int64 | memory of the core, in bytes |
| int64, int64 | memory of the computer: total and available |
| int32, int32 | open connections, and their maximum |

There are no percentages. With two answers, the use of the core is the difference of its milliseconds divided by the one of the clock, and the one of the computer is divided by the processors too. In a container, most of it is from the machine.

`Disks` (65) is the answer to 80: a list of path (string); use (int16): 0 downloads, 1 finished, 2 settings, 3 log; number of its disk (int32), the same one if two directories are in the same disk, and only valid in this message; total and free bytes (int64). A disk that doesn't answer in 10 seconds has -1, and until then there is no message.

## Trackers of a download

Since the version 46. `Trackers` (66) is the answer to 81: number of the download (int32); result (int16): 0 right, 1 it is not a torrent; and a list, that is empty if it has none, where -1 is something that is not known:

| Field | |
| --- | --- |
| string | address |
| int8 | 1 if it is complete, 0 if it only has protocol, host and port |
| int16 | state |
| int16 | why the last request failed |
| string | its text: what the tracker says, or the code of the HTTP error |
| int32 | failures in a row |
| int32 | seconds since the last answer |
| int32 | seconds until the next request, 0 if it can be now |
| int32 (3) | seeds, clients that are not complete, and times completed, in the last good answer |
| int32 | addresses of clients in the last answer |

| State | | Reason | |
| --- | --- | --- | --- |
| 0 | in use | 0 | none |
| 1 | the trackers are off (`use_trackers`) | 1 | its host is not found |
| 2 | https is not supported: only in a core without TLS | 2 | no connection, or no answer |
| 3 | this type is not supported | 3 | HTTP error |
| 4 | it failed, and it will be asked again | 4 | empty answer |
| 5 | it failed too many times (`tracker_retries`) | 5 | the answer is not understood |
| 6 | put aside without an answer: only used if there is no other | 6 | the tracker refuses it |
| 7 | its certificate is not accepted, the text says why. Since 3.4.0. It is asked again later | 7 | another one, in the text |

The address of a private tracker can have the key of the user. Only the owner of the download and the administrators get the complete one and the text of the tracker. Who can't see the download gets a `Request_refused`, the same one as if it didn't exist.

## Torrent of a download

Since the version 46. `GetTorrentFile` (85) asks for the `.torrent`, to save it in the computer of the program: kind (int16), 0 a download and 1 a shared file, and its number (int32). `Torrent_file` (69) is the answer:

| Field | |
| --- | --- |
| int16, int32 | kind and number of the request |
| int16 | result |
| int8 | 1 if the torrent is private: it can have the key of the user |
| string | name of the file, without directory |
| int32 | length of the file |
| bytes | the file, as it is in the disk of the core |

The last four are only there with the result 0:

| Result | |
| --- | --- |
| 0 | here it is |
| 1 | it doesn't exist, or is not of BitTorrent |
| 2 | there is no `.torrent` yet: a magnet link that is still asking for it |
| 3 | the file can't be read |
| 4 | it has more than 8 MB |

Only the owner of the download and the administrators can ask for it, because the file has the complete addresses of the trackers, and only the administrators for a shared file. The others get a `Request_refused`, the same one as if it didn't exist.

The opcodes 67, 68 and 82 to 84 are not used. A program can see in the first message of the core if it knows this one: its last opcode is 85 or more.

## Users and groups

Since the version 44. The program sends `GetAccounts` (69), and the core answers with `Accounts` (61), and again after each change.

`Accounts`: the user can manage them (bool); name of the user (string); list of users: name (string), administrator, built in (bool), groups (list of strings), default group, mail, directory (strings), downloads at a time, downloads (int32); list of groups: name (string), of administrators, built in (bool), members, downloads (int32). Who is not an administrator only gets their own user and groups, with -1 in the last two.

The changes start with a number that the program chooses (int32) and a name (string):

| Opcode | | More fields |
| --- | --- | --- |
| 70 | new user | password, groups (list), default group, mail, directory (strings), downloads at a time (int32) |
| 71 | change a user | the ones of 70, without the password: all of them |
| 72 | password | current one, only checked if it is the same user of the connection, and new one (strings) |
| 73 | rename a user | new name |
| 74 | remove a user | who gets the downloads, or empty |
| 75, 76 | new group, change it | of administrators (bool) |
| 77 | remove a group | |
| 78 | rename a group | new name |

The answer to each one is an `Account_result` (62): the number, the opcode (int16), the result (int16), the name and a text in English. The results are in `account_results` of `guiProto.ml`, 0 is done. There is no `Request_refused` for these.

## Versions

| Version | What changed |
| --- | --- |
| 27 | results with several hashes, and their time. `InterestedInSources` |
| 31 | downloads and shared files with several hashes |
| 32 | information of OGG files. Rename a server, and prefer it |
| 33 | version of the clients |
| 42 | `BadPassword` says how long to wait |
| 43 | `Request_refused` |
| 44 | users and groups |
| 45 | availability of the options |
| 46 | SHA-256 of the shared files, and the ones that are not shared anymore. Options that wait for a restart. State of the server and its disks. Trackers of a download, and its `.torrent` |

They are written in more detail in the comment at the start of `guiProto.ml`.

A change of format needs a new version: a higher `best_gui_version`, its entry in that comment and in this page, and encoders and decoders that still do the old ones. New fields only at the end of a message. The versions up to 45 are used by released programs, and don't change.
