End-to-end tests
================

They start `mlnet` with new directories and use it through telnet, the web interface and the
GUI protocol, with simulated servers and clients, and with a second `mlnet`.

```sh
make && make utils
sudo python3 tools/e2e/run.py          # all of them, at the same time
sudo python3 tools/e2e/run.py transfers       # one of them
make e2e                               # the same as the first, without sudo
```

- Linux only, with `unshare`, `nsenter` and `ip` (packages util-linux and iproute2).
- Each test runs in its own network namespace, without access to any other network, and with
  its own processes: the ones that it leaves end with it, also after the time limit. This
  needs root, or a system that lets normal users create user namespaces.
- `--keep` keeps the directories, with the log of each core (`log.txt`).

| Test | What it checks |
| --- | --- |
| `startup` | `run_as_user`, a `mlnet.pid` of another start, and downloads that do not fit in the disk; `run_as_useruid` with a number that no user has |
| `permissions` | what an admin, the owner of a download, a member of its group and other users can do in the three interfaces; the refusals of GUI protocol 43; names of torrents and trackers with addresses of this host |
| `sessions` | which open sessions end when a password changes or a user is removed |
| `accounts` | users and groups in GUI protocol 44: who can change what, the results, the lists sent again, and what is on disk after a crash |
| `passwords` | the hash of the passwords in `users.ini`, with a file of 3.2.2, and the limit of failed logins, and that the messages of the GUIs in the log don't have them |
| `web` | the token of the links and forms in all the pages, requests of other sites and of scripts |
| `mails_and_peers` | `useradd`, mails when a download ends, peers given by a tracker, names with SMTP commands |
| `tracker` | the tracker of the core: how many peers have a torrent complete, how many don't, and how many finished it, in its answers and in the *scrape* |
| `same_md4` | two eDonkey clients with the same MD4: which one stays, with SecureUserIdent, also after a restart of the core |
| `magnet` | the torrent of a magnet link, with a false client and a good one, and how the core gives it to others. The link is of a user who is not an admin, and their GUI can save the torrent. A restart before the torrent arrives |
| `slow_peer` | The start of a BitTorrent connection: with encryption it is closed at once, and a handshake can come in parts. A client that closes our connection at once is tried again. Uploads to clients that read slowly, and to a fast one at the same time |
| `missing_network` | a configuration with downloads, servers and friends of a network that is not in this core: it starts, and they stay in the files. The switch of a network that is not built is turned off, and can't be turned on. A GUI with protocol 45 knows which ones are |
| `merged_state` | two merged downloads with a saved state that is not right: the core starts, and forgets what is not verified |
| `hub_names` | hubs of Direct Connect whose name can't be resolved when the core starts |
| `natpmp` | the ports that a router with NAT-PMP opens, renews and closes |
| `transfers` | downloads from one core to another: eDonkey, BitTorrent (also with a magnet link) and HTTP, comparing the files |
| `recheck` | `verify_chunks` with the data of some blocks in the disk: which blocks and how many bytes the core has after it |
| `crash` | a core killed in the middle of an eDonkey download: what it has of it when it starts again, with and without its `files.ini`, and the users made just before |
| `killed` | the options, servers, shared directories and hashes that a core has after it is killed some seconds after they change; a finished download that was not in the incoming directory yet; and that a core where nothing changes does not write its files |
| `shared_changes` | eDonkey shares only what is in the shared files now: files that change, also while the core is stopped, copies, and removed ones. The others are not hashed again, and keep their dates |
| `file_format` | the format of the shared files, that libmagic finds, also after a restart. Without libmagic it checks nothing |
| `https` | downloads, torrents by their address and lists by https, with redirections from and to http, and a limited download. Sites with a wrong certificate (unknown authority, self-signed, of another name, expired, not valid yet), with TLS 1.1 or without TLS get nothing, and the user knows why. Needs `openssl`, as the next two |
| `https_trackers` | the same for the trackers, and what the GUIs, `vd` and the group see of them. Also a tracker that closes without the end of TLS, and everything through a proxy |
| `https_web` | the web interface by https: the certificate that the core creates, and another one that changes, with clients that read slowly, send noise or nothing |
| `no_tls` | a core built with `--disable-tls`: https addresses get no connection and a clear error, also after a redirection; a proxy gets them. The warning when all the trackers of a torrent or magnet link are https. With TLS it checks nothing |
| `redirections` | the `Referer` of a redirected request, and a proxy of this computer with trackers of this computer and of others |
| `http_redirections` | downloads whose address redirects to another one: in the same server, in another, by parts of an address, a loop, to ftp and to nowhere. Who gets the password and the referer. An address that is only for one request, also after a restart. The server compresses for who accepts it, and the files have to be complete |
| `overnet` | the ports of Overnet and Kademlia, when they are turned on and off while the core runs. Their options in the GUIs, the web interface, the console and the command line |
| `used_ports` | ports that are in use, by another program or by another option of the core: an option doesn't get one, a network with one is not turned on, and the core doesn't start. The error in the GUIs, the web interface, the console and the log. Also a port that the core had before. The random ports of a new installation are free ones |
| `network_state` | a network that is turned on or off, by its option, a command or a GUI: all the GUIs get its new state |
| `finished_torrent` | a torrent that is already finished and shared is sent again, by a GUI, the console, a magnet link or a web site: nothing starts, and the user knows why |
| `console_messages` | the messages of the console: a user who is not an admin doesn't get paths, names of downloads of others, private messages, nor that `admin` has no password |
| `search_waiting` | the answers that a search waits for, with a simulated eDonkey server: more results, answers by UDP, and a server that leaves |
| `recover_temp` | eDonkey recovers the files of the temp directory that are not of a download, and not the ones of a download of another network |
| `other_disk` | the temp and incoming directories are in different file systems: a finished download whose copy fails stays complete, also a torrent with several files, and the next time it arrives. With a slow disk the core answers during the copy; a download cancelled, and a core that ends or is killed, in the middle of it. Needs a C compiler |
| `two_networks` | a download that is added again in another network, with the same name of temp file: it is refused with the reason, and the first one continues |
| `http_downloads` | two downloads at the same time from the same web server, that closes the connection after each answer or not, with and without ranges, also in chunks. A connection that is cut in the middle of a file |
| `pex` | BitTorrent: the exchange of peers, with simulated clients: the ones that the core gets and sends, the addresses that it refuses, one message each minute from each address, private torrents, and the options `use_pex` and `pex_low_ports` |
| `waiting_sources` | BitTorrent: the sources that had to wait because of `max_opened_connections` are tried when there is room, without another answer of the tracker |
| `new_owner` | a download whose owner or group changes: the GUIs of the users that can see it now get it at once, and the others nothing |
| `client_program` | a BitTorrent client that connects when the GUI is already there: the GUI gets its program and its version, once |
| `sha256` | the SHA-256 of the shared files and of a finished download: with a file that is read in parts, one that changes, another one that is removed, after a restart without reading them again, and turned off. What GUIs of version 46 get without asking, and the ones of version 45 don't |
| `restart_pending` | the options that are only read when the core starts: which ones they are, and the list of the ones that wait for a restart after a change from a GUI, the web and the console, with their old value again, and after the restart. What another version of the GUI and another user get |
| `server_state` | the processor, memory, load, connections and disks that an admin can see, against what `/proc` says, and a disk that doesn't answer (with a library that stops `statvfs`: it needs a C compiler). What another version of the GUI and another user get |
| `trackers` | thirteen trackers of a torrent, HTTP and UDP: the ones that answer, refuse, fail, say nothing or can't be used. What `vd`, the web and the GUIs say of each one, now, a minute later and after `resume`, and what the owner, an admin, the group and another user get |
| `torrent_file` | a GUI asks for the `.torrent` of a download or of a shared file: the same bytes, with one that is private, one of 3 MB, one that is too big, several at once, a magnet link, a file that is not there and a download of another network. What the owner, an admin, the group, another user and another version of the GUI get |
| `dc_shares` | Direct Connect shares only what is in the shared directories now: files that change, also while the core is stopped, removed ones, a directory that is not shared anymore, and new files while it hashes others. The list of files for the other clients |
| `dc_hashes` | Direct Connect compares a finished download with its hash, with a simulated hub and clients: the right file, another one from one user, who is not asked again, and a wrong part when two users send it, until it is paused. A magnet link without the size |
| `dc_restart` | Direct Connect: after a restart, the downloads that have all their data and were not checked yet, right, wrong and paused, and one that was moved already. A core that dies in the middle of a download, with an older list |

These ones use other programs or take some minutes, so they only run if they are named. CI runs the ones of
Gnutella2:

| Test | What it checks | Packages (Debian, Ubuntu) |
| --- | --- | --- |
| `amule` | downloads in both directions with aMule, with a simulated eDonkey server | `amule-daemon` `amule-utils` |
| `torrent_clients` | torrents and magnet links in both directions with libtorrent (qBittorrent, Deluge) and Transmission | `python3-libtorrent` `transmission-daemon` `transmission-cli` |
| `pex_clients` | the exchange of peers of BitTorrent with libtorrent and Transmission: each one finds the clients that the tracker does not give | `python3-libtorrent` `transmission-daemon` `transmission-cli` |
| `direct_connect` | downloads in both directions with EiskaltDC++, with a simulated hub | `eiskaltdcpp-daemon` |
| `ftp_ssh` | FileTP by FTP and by SSH: whole files, continued after the core dies, a user in the address, and files that are not there. It needs root | `vsftpd`, `openssh-server`, `openssh-client`, and `make utils` for `get_range` |
| `gnutella` | finds the network with a simulated web cache, searches, and downloads in both directions with gtk-gnutella, which also has to find a damaged block with our tigertree and download only that one again. | gtk-gnutella, not packaged: build it with `--topless` and give its path in `GTK_GNUTELLA`. With GCC 15, 1.3.2 only builds as C17: a script that runs `gcc -std=gnu17 "$@"`, given with `--cc=` |
| `gnutella2` | with a simulated hub: searches, and downloads in both directions with clients that can not receive connections (*push*). | none |
| `g2_two_cores` | Gnutella2 between two cores, each one with its own simulated hub: what one shares, the other finds and downloads, files of several sizes in both directions, also with a *push*. | none |
| `g2_cut` | the same two cores, and each one dies in the middle of the downloads: what was downloaded is kept and completed. | none |
| `saved_hubs` | Gnutella2 tries its saved hubs in their order, the ones that worked first, and then the ones that a full hub names. | none |
