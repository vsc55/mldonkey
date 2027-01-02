Bugs mentioned as #<N> are referencing github issues
at https://github.com/ygrek/mldonkey/issues

Changelog
=========

3.4.0 - unreleased
------------------

What is planned is in "Next version" of docs/developers/Plan-3.3.0.md.

Documentation

* the documentation is new: a guide for the installation, the first start, the interfaces, the networks, the downloads and the users, the GUI protocol with all its messages, and the architecture of the sources. Each network has a page with the format of its messages, in which order they go, and what is missing in ours. With drawings of what is done in each step. It starts in docs/README.md, and it is also a web site, https://vsc55.github.io/mldonkey/, with the one of the last version
* some documents are in another place: docs/Docker.md is now docs/guide/docker.md, docs/BitTorrent-PEX.md is docs/protocols/bittorrent-pex.md, and docs/developers/Gnutella2.md is docs/protocols/gnutella2.md. The old notes and specifications of docs are in docs/pending

New

* the SHA-256 of the shared files and of the finished downloads, to compare them with the one that a web site publishes. Each file is read once, when there are no other hashes to compute, and the hash is saved in `shared_sha256.ini`. The option `share_compute_sha256` turns it off
* the command `restart_pending`, only for admins: the options that were changed and wait for a restart of the core, with the value in use and the new one. The page of the options of the web interface shows them too
* the options say better if they need a restart: `save_options_delay`, `download_sample_rate` and the one of eDonkey `remove_old_servers_delay` don't, and `create_mlsubmit` and the `client_port` of Direct Connect do

HTTPS

* the trackers of BitTorrent, the downloads, the torrents by their address and the lists of `web_infos` can be `https://`, also after a redirection and through a proxy (`CONNECT`). The certificate is always checked, with the authorities of the system: a site with one that is not right gets nothing, and the log, `vd` and the GUIs say why
* the web interface can have a port with encryption, `https_port`. It is off in a new installation. The core creates its own certificate, or uses the one of `https_certificate` and `https_key`
* it needs GnuTLS 3.6.3 or newer. Without it, or with `configure --disable-tls`, everything is as in 3.3.0
* a redirection from https to http doesn't take the password nor the cookies with it

HTTP downloads

* the command `http`, and a download that continues, follow the redirections, up to 10. Until now the download was paused with an error that didn't say why. The address of the user is the one that is saved: if the other one was only for a time, the next part is asked from the first one again
* a file that the server can send compressed, as many texts, arrived cut and was taken as complete: the core asked for the size of the compressed one
* a redirection that can't be followed says the reason: more than 10, to ftp, or to nowhere. And a server that doesn't say the size of the file
* the request says the port of the server, if it is not the usual one

BitTorrent

* `vd` and the web interface say why a tracker does not work, also if it does not answer: until now only what the tracker itself refused was shown
* the trackers of a download are only complete for its owner and the admins: the address of a private tracker can have the key of the user. The other users of its group see the protocol, host and port
* an UDP tracker says its seeds and the other clients, as the HTTP ones
* after `resume` all the trackers are asked again. Until now the ones that had never answered were put aside without asking them
* a tracker with an address that can't be used doesn't stop the requests to the other ones
* a magnet link that did not get its torrent yet asks for it again after a restart of the core. Until now it stayed in the list forever, without doing anything

Direct Connect

* a finished download is compared with its hash (TTH) before it goes to the incoming directory: until now any data with the right size was accepted. If it is another thing, the download starts again without the user who sent it, and the log and the GUIs say it. When several users sent it, it is tried three times, and then it is paused
* the core did not start again if it died in the middle of a download and the saved list had another progress (`Disk file size don't match downloaded info`). It continues from what is in the disk
* a download of a magnet link without the size ended at once as an empty file: the size is the one that the other client says

GUI protocol 46 (docs/protocols/gui.md)

* a shared file has its SHA-256 (message 48), and it is sent again when it is known
* message 35: a file is not shared anymore. Until now a GUI only knew it after connecting again
* each option says if it needs a restart (messages 36 and 38), and message 63 has the list of the ones that wait for it. Only for admins
* messages 79 and 64: the processor, the memory, the load and the connections of the core and of its computer, and messages 80 and 65: its directories with the size of their disks. Only for admins, and complete only in Linux. A disk that does not answer does not stop the core
* messages 81 and 66: the trackers of a download, with their state, the last error, the times and the counters. The state 7 is a certificate that is not accepted
* messages 85 and 69: the `.torrent` of a download, to save it from a GUI, for its owner and the admins. Also the one of a shared file, only for admins

3.3.0 - 2027/01/02
------------------

Important: If you have 3.2.1 or older, update as soon as you can: 3.2.2 fixed security problems, some of them can be used from the network, and it had no packages. Read its changes too, in CHANGES.md. Before updating, keep a copy of users.ini: an older version can't read the new passwords.

Security

* the links and forms of the web interface have a token of the user, and a request without it asks for a confirmation: another site can't do anything with the login of the browser, nor load the scripts that have that token (`i.js`, `di.js`)
* scripts that use the web interface must send the header X-MLDonkey-Request (`curl -H 'X-MLDonkey-Request: 1' ...`), the Referer of 3.2.2 is not enough now. The option `http_check_token` turns this off
* a bookmark of a command of the web interface asks for a confirmation
* the passwords of the users are saved with PBKDF2-SHA256 and a salt instead of MD4, from the next login of each one. Keep a copy of users.ini before updating: if you go back to an older version, those users can't log in without it. Or set their passwords again with `mlnet -useradd "<user> <passwd>"`
* a new password ends the other telnet and GUI sessions of that user, the one that changed it continues
* only admins can change the groups, the default group and the commit directory of a user (`usergroupdel`, `userdgroup`, `usercommit`). Until now users could change their own ones. They can still change their mail and password, and the group of each one of their downloads
* the consoles of telnet and of the GUIs don't repeat the passwords of the commands
* the console of the GUIs: users who are not admins don't get the directory of a full disk, the name of a download of another user that stops after an error, the addresses of other clients, nor the warning that `admin` has no password. `message_log`, and `dcmsglog` with the name of a user, are only for admins: they show the private messages
* `sysinfo` and `diskinfo` only show the paths of the directories to admins
* with `gui` in the option `verbosity`, the log doesn't have the commands and options that the GUIs send, they can be passwords
* the log doesn't have the passwords of the addresses (`http://user:password@host/`), nor the ones and the cookies of the HTTP and FTP requests
* a download that is redirected to another host doesn't tell it the complete first address, only its site
* BitTorrent tracker: a peer can't announce the address of another host. Only the peers of the local network can give an address
* Gnutella: a web cache whose name has an address of this host or of the local network is not asked
* a video or audio file made on purpose could stop the core: it reads the headers of the files that are shared or downloaded, and now there are limits
* `run_as_useruid` with a number that no user of the system has: the core doesn't keep the groups of root. Its group is the one with the same number, or `run_as_groupgid`

Core

* FastTrack is not built by default, the network doesn't exist anymore: build with `--enable-fasttrack` to have it. The next version will not have it. Old configurations continue to work: `enable_fasttrack` is turned off, its other options are not used, and its downloads are not loaded but stay in files.ini and in the temp directory
* Gnutella and Gnutella2 are built by default, and turned off: `enable_gnutella` and `enable_gnutella2` turn them on, also from the interfaces. If one of these options was already on, in a core that was built without the network, the network starts now. To build without them: `--disable-gnutella`, `--disable-gnutella2`
* OpenFT and OpenNap were removed: they could not be built. Their options are not used anymore
* the unused modules `commonBitzi` and `donkeySupernode` were removed
* the switch of a network that is not built, like `enable_gnutella`, is turned off and saved when the core starts, and it can't be turned on: the GUIs, the web interface and the console say why. If you go back to a core with that network, turn it on again
* start with downloads, servers or friends of a network that is not in this core: they are not loaded, and stay in files.ini, servers.ini and friends.ini for a core with that network. Before, the core refused to start, and lost those servers and all the friends
* the core doesn't stop answering while a finished download is copied to an incoming directory that is in another disk or mount: another thread copies it. Two network directories that are mounted one by one are different mounts, also if they are of the same server: with only one mount for the temp and incoming directories there is nothing to copy. During the copy there is a hidden directory `.mlnet-moving-...` in the incoming one
* an error while a finished download is copied to an incoming directory that is in another disk or mount (a full disk, a network disk that fails) doesn't lose it: the download stays in the list, the users know why, and it is tried again. Until now the core said that it was done. With a torrent of several files, the one that failed was lost
* a finished download of FileTP, Gnutella or Gnutella2 gets to the incoming directory also when the core is killed before moving it. It stayed at 100% forever
* save the progress of the downloads every minute (`save_progress_delay`): after a crash or a power cut, the core downloads again only the last one or two minutes. Until now it was saved every 15 minutes
* save the list of downloads some seconds after it changes: a download that is added, finished or cancelled, or that has another name, owner, group or priority. Until now it was saved every 15 minutes (`save_options_delay`), and after a crash or a power cut the new downloads came back without name and owner
* save the options and the lists of servers, friends and shared files some seconds after they change, and the sources of eDonkey every 5 minutes if there are downloads. Until now the options and lists were saved every 15 minutes (`save_options_delay`), and the sources only when the core ended well: a crash or a power cut lost the changes. A file that changes often is saved once a minute at most, and one that doesn't change is not written
* save the users and groups as soon as a command changes them (`useradd`, `passwd`, `groupadd`...), as with GUI protocol 44. Until now they were saved every 15 minutes, and a crash brought back the old password or a removed user
* check the state of the downloads when the core starts. With Direct Connect built, as it is by default, this was not done since 2007. If a download that shares its data with one of another network says that it has something that is not verified, it is checked again
* `verify_chunks`, and the recovery of the files of the temp directory that are not in the list of downloads, count the bytes well: the progress stayed at 100%, or more, with most of the file missing
* `verify_chunks` doesn't count as speed the data that it finds in the disk
* `cancel` also cancels a finished download that is not in the incoming directory yet, and says why when it can't. A file that got there before the confirmation is not deleted
* a file that another network already downloads is refused with the reason, when both give the same name to its temp file: an eDonkey link of a download of Gnutella2, or a result of Gnutella2 of a download of eDonkey. The core gave an internal error, or ended if the size was not the same
* the core starts when a download of Gnutella2 (or of a network that it doesn't have) has a temp file with the kind of name of eDonkey, `urn_ed2k_...`. eDonkey took it for a lost download of its own (`recover_temp_on_startup`, and the command `recover_temp`), and the core ended if the file was not complete
* a port of this host can't be changed while the core runs for one that is in use, by another program or by another option of the core, or that is not a valid port: the option keeps its value, and the GUIs, the web interface and the console get the reason. Until now it was accepted, and the core didn't start the next time. A wrong number was changed for a random port without saying it. A port that the core had before and has closed is not its own: an option can't go back to it if another program uses it now
* a network with a port in use is not turned on while the core runs, and the GUIs, the web interface, the console and the log say which port it is. Until now that ended the core, or left the network half on
* if a port is in use when the core starts, it doesn't start, and the log says which port and which option. It checks all of them before it opens any, also the UDP ones: with one of these in use, it started without a part of the network
* the random ports of a new installation (eDonkey, Overnet, Kademlia, DHT) are not the ones of another option nor in use by another program. The core did not start then, about once in some thousands
* NAT-PMP: open the UDP ports too, as soon as the core starts instead of after some minutes, and renew them in the time that the router says
* UPnP and NAT-PMP: close the ports of the router when the core ends (`clear_upnp_port_at_exit`), it only did it if some network needed more time to stop
* start again after a crash in a container: `mlnet.pid` had the number of the new core
* `run_as_user`: the directories and options made before the change of user belong to that user, the backup of the options works
* the first start of a new installation uses the default options: until it was started again, it had no speed limits and accepted only one incoming eDonkey connection at a time. Neither it needs `allowed_ips` in a `downloads.ini` made by hand
* with a system of 32 bits, the core didn't start if the limit of open files was huge (more than 14 million, as in some containers)
* the lists of a network that is off (servers, hubs, nodes) are not downloaded
* new installations don't download the lists that don't exist anymore (`geoip.dat` of MaxMind, `nodes.gzip` of FastTrack), and have another URL for the hubs of Direct Connect. The others keep their `web_infos`: remove the old URLs with `urlremove`
* https: the core can't use it, and now it says so. A new torrent or magnet link gives a warning when all its trackers are https. The https addresses of `dllink`, `startbt`, `urladd`, `servers` and of the GUIs are refused with the reason, also when an http address redirects to https. Before, they failed without an error, or the request was sent without encryption if the address had a port. With `http_proxy_server` they are sent to the proxy, as before
* `http` with an address of a protocol that the core doesn't know, like `https`, only says it. Before, it also left a download of 0 bytes without sources
* the links that a GUI sends follow the redirections, as `dllink` does, and the redirections 307 and 308 are known
* the totals of what the core uploads and downloads have the data of all the networks: Direct Connect, FileTP, Gnutella and Gnutella2 were not counted, neither in the statistics of countries nor in the list of networks of the GUIs

Interfaces

* GUI protocol 44: a GUI can show and manage users and groups, also rename them, with a result for each request. These changes are saved at once
* GUI protocol 45: the options say if they are available in this core. The switches of networks that were not built (`enable_fasttrack`, `enable_soulseek`...) are not, so a GUI can show why they are off
* the options of Overnet and Kademlia (the port, the use in the extended searches, if they accept new peers, and the protocol versions of Overnet) can be seen and changed in the GUIs, the web interface and the console: `ED2K-Overnet-port`, `ED2K-Kademlia-port`... Until now they were only in `donkey.ini`
* all the GUIs know at once when a network is turned on or off, by its option, a command or another GUI. Until now only the GUI that did it with its menu of networks knew it, and the others when the network had traffic
* when a network refuses to download a result, the console, the web interface and the GUIs get the reason, for example that the file was already downloaded. It was only in the log
* a result that no network can download says "could not start download" instead of "download started"
* a full disk is also told in the GUIs when `smtp_server` is empty, `smtp_port` is 0 or `hdd_send_warning_interval` is 0, and in the log without a mail server: these options only turn off the mails now
* the names of users and groups don't depend on upper and lower case: `Ana` and `ana` are the same one, also to log in. If you already have both, they continue, and need the exact name
* GUIs: with `chown` and `chgrp`, a user that can see the download now sees it at once. Until now, only after another change of the download or a new connection
* the GUIs get the uploads and requests of a shared file each time that they ask. After an even number of them, they had to wait for the next one
* the numbers with decimals that the GUIs get, like the rate of a download, are right when the first decimal is 0: 12.05 was sent as 12.5
* web interface: the links to Bitzi, FileDonkey, eMugle and the file history of Toth were removed, these sites don't exist anymore

BitTorrent

* the exchange of peers (PEX): the clients of a torrent tell each other which ones they know, so there are more sources when the tracker gives few or doesn't answer. Never in private torrents. The option `use_pex` turns it off. The ports below 1024 that other clients send are not used, they are usually of other services: the option `pex_low_ports`, off by default, allows them. The addresses and ports that are refused are in `docs/BitTorrent-PEX.md`
* give the torrent to the clients that have a magnet link (not the private ones), and keep the trackers of the link when the torrent arrives
* other addresses to enter in DHT (`dht_bootstrap_nodes`), the ones by default didn't answer anymore: DHT only started when a peer of a torrent was known. They are replaced in the configurations that have them, the addresses that you added stay
* the magnet links of users who are not admins work. Since 3.2.2, the download disappeared when its torrent arrived. And if the torrent of a link can't start, the user of the link knows why
* a torrent or magnet link that is already finished and shared is refused, and the user knows why. The core said that it had started, and nothing appeared. A torrent from a web site that the core already had was tried again and again
* downloads from and to Transmission 4.0 start: it didn't read our first messages until it received another one, up to 2 minutes later. And with a magnet link, wait some seconds before connecting again to the client that gave the torrent: it refused the second connection, and was not tried again for a long time
* close at once the connections that start with encryption, which the core does not support: the other client tries again without it. About one in 7 waited 30 seconds, and then the client didn't try again for a long time
* when a client closes a new connection at once, try again 5 seconds later. Transmission only takes one new connection at a time from each address, so with two downloads from the same client one of them could wait until the next answer of the tracker
* the sources that had to wait because of `max_opened_connections` are tried each minute while there is room. Until now they waited for the next answer of the tracker or of the DHT, often 15 or 30 minutes
* don't close the connection of a client that receives more slowly than we send, its output buffer overflowed. And no error when a download finishes while the core connects to one of its clients
* with a small `client_buffer_size`, a client that asks for a big torrent of a magnet link doesn't lose the connection
* a torrent with two files that have the same name on the disk finishes, the second one gets a number: `name (1).ext`
* the trackers work with a proxy (`http_proxy_server`) that is in the same host
* BitTorrent tracker: the number of peers that have a torrent, and of the ones that don't, are right. They still counted the peers that had left without saying it, and could be less than 0. The number of finished downloads was always 0. The *scrape* has the format that the other clients read
* the interfaces show the format (libmagic) of the torrents that were already complete when the core started
* GUIs: the program of a BitTorrent client is shown when it connects. Until now, only to the GUIs that connected to the core later

eDonkey, Kademlia and Overnet

* SecureUserIdent works again with eMule. The cores built since the copy of Crypto++ was removed (August 2024) signed the bytes in another order, so they only understood each other
* the keys of the clients that proved their identity are saved in client_keys.ini, when the core stops and every 15 minutes (`save_options_delay`). Until now they were forgotten when the core stopped, and another client could keep the MD4 of somebody else if it connected first. There are up to 10000, and a client that is not seen in 150 days is forgotten
* two clients with the same MD4: the one that proves its identity stays (SecureUserIdent), instead of the first one. So a client that connects again from another address is not refused because of its old connection
* when a shared file changes, its old contents are not shared anymore. They stayed in the list next to the new ones until the core was started again, and other clients could get wrong data. The change is seen in the next look at the shared directories (`share_scan_interval`, or `reshare`)
* don't hash the shared files again each time that the core starts. Their dates were saved without all the decimals, so all the files seemed to have changed. And don't change the date of the files: libmagic did it when it looked for their format
* a new download that doesn't fit in the disk is refused with the reason, when the option `create_file_sparse` is off or nothing more fits
* the search results of more than 4 GB have the right size. With some servers and clients the core lost the high part of it, and the download started with a wrong size
* the number of answers that a search waits for (`vr`, `vs`) is the one of the connected servers, and it is not negative anymore: each file found by other servers was subtracted from it. And when a server leaves without an answer, its next answer is not given to that old search
* Kademlia (`enable_kademlia`, off by default) works only in part: the core speaks the version 1 of the protocol, and most of the network uses the version 2. It finds some results and sources, not all of them. The description of the option says it now
* Kademlia: use the sources of the files of more than 4 GB. The answers have the size in an integer of 64 bits, that the core didn't know, and the complete answer was ignored. The same with the values that are a list of bytes
* the port of Kademlia must be a number of port, as the one of Overnet: another number is changed for a random port. It has the mark of the options that need a restart, and the protocol versions of Overnet too
* Overnet: `enable_overnet` also opens and closes its TCP port while the core runs. It only did it for the UDP one, until the core was started again

Direct Connect

* share only what is in the shared directories now. A file that changed kept its old hash or stayed twice in the list, and removed files and the ones of a directory that is not shared anymore were offered even after a restart. It is seen in the next look at the shared directories (`share_scan_interval`, or `reshare`). The core did not save the dates of the files until now: if one changed before the update, remove it from shared_files_dc.ini, while the core is stopped, to compute its hash again
* the new files found while the core was hashing another one could stay without a hash until it was started again. And the list of files for the other clients is made again when the new ones have their hashes, not only each hour
* when both clients want to download from the other one, the transfer starts: the core closed the connection also when it was decided who goes first
* an upload is not cut after 60 seconds (`client_write_timeout`) if there is no limit of upload speed. The client started again from the beginning, and never got a big file complete
* with a system of 32 bits, downloads of more than 1 GB never ended (since 3.2.2)
* keep the hubs whose name can't be resolved when the core starts, for example without Internet. They were removed from the list
* the links in the list of files of a user with `/`, `\` or `:` in the nick work

Gnutella and Gnutella2

* connect again: they didn't understand the answers of the web caches, and all the caches of the list were gone. The connections are compressed, most Gnutella clients refuse the others. If you already have a gnutella.ini or gnutella2.ini, remove `hostfiles`, `redirectors` and `deflate_connections` from them, while the core is stopped, to have the new values
* downloads and uploads work again. The core refused all the uploads (also in FastTrack), the other clients ignored its searches, and it closed the connection of a source that sends the tigertree in the DIME format, that answers with the complete file, or that has more than one of our downloads. Gnutella2 also lost the hashes of the results
* Gnutella2: downloads from Shareaza, the most used client, work. It refused all of them, and blocked our address for 30 minutes, because the core didn't say that it uses this network
* Gnutella2: the files that we share can be downloaded: our answers to the searches had the address of the hub in place of ours, and no size, so that the other programs took the first letters of the name for it. They say our hubs too
* Gnutella2: the searches of the others find our files. The hubs got a wrong list of the words of our files, that had all of them but ours, and they were not told about the new files. This last is fixed in Gnutella too
* Gnutella2: the searches have results when the UDP port is closed in the router. The other clients sent them to that port instead of by the connection with the hub
* Gnutella2: download from the clients that can not receive connections, that are most of them, and upload to them: the core asks the hubs of the client to tell it to connect to us (a *push*), also when its address does not answer, and connects to the clients that ask it for the same. It needs that our port can be reached. The IPv6 addresses of the sources are not taken for an IPv4 one
* understand the tigertrees that Shareaza sends. The core closed the connection, so each source only gave one part
* send the tigertree of a file in the DIME format to the clients that ask for it so, as gtk-gnutella. They ignored it: if a part of the file was wrong they downloaded all of it again, and now only the wrong block
* an upload is not cut after 30 seconds. A client that asked for a big part, and everybody with a low `max_hard_upload_rate` (10 kB/s by default), never got it complete
* try first the other hubs that a full one names. Gnutella2 did not read them (`X-Try-Hubs`). Without them it could take many minutes to find a hub with a free place
* connect sooner after a restart. The hubs that worked were saved among hundreds of others that nobody had tried, and it could take half an hour to get to them. They are the first ones that are tried now
* when a source is busy, try again when it says, usually 30 seconds later. The core connected again at once, and then waited up to 10 minutes
* keep the sources of the downloads after a restart. They were saved, but the core could not read them again
* Gnutella and Gnutella2 don't keep an open connection to a source that has nothing more for us: the next download from that source waited 30 seconds, and then asked for a push that was not needed. It waited up to 10 minutes if the source had closed the connection
* Gnutella2: each part of a message received by UDP is acknowledged, and a repeated message is read only once. Only the first part was, so the others came again and again
* Gnutella2: the option `supernode_enabled` was sent to the interfaces and saved twice

FileTP

* several HTTP downloads at the same time from one server arrive whole, one after the other. The request of the next one was sent before the end of the current one, that was cut if the server closes the connection after each answer
* a HTTP download that was cut continues also when the server doesn't accept ranges: it never ended. The server sends the file again from the start. Not with the option `chunk_size`
* the downloads by SSH work again, none of them started (since the core uses TCP keepalive), and several at the same time from one host stopped each other. `dllink ssh://host/file` is accepted too; the path starts in the home directory of the user, and the option `remote_shells` gives the command for a host that needs another user, port or key. A file that is not there pauses the download, as with FTP

Build

* packages for Debian 13 and Ubuntu 26.04 (`mldonkey-server`, amd64), an image for Docker (docs/Docker.md) and an overlay for Gentoo, in the page of releases. A tag `vX.Y.Z` makes all of them: docs/developers/Release.md
* `make check` builds and runs the tests, and fails if one of them does; CI runs it
* end-to-end tests with running cores, see tools/e2e/README.md
* use the options of the C compiler and linker against exploits that the system doesn't have by default (stack protector, fortify, relro, PIE); `--disable-hardening` turns them off
* fix `make` after a change in the sources: some files were not built again, "inconsistent assumptions over interface"
* `make mlnet.static` links with libmagic, and without iconv
* `make mldonkeytop` links with UPnP and NAT-PMP

3.2.2 - 2026/12/31
------------------

This release fixes security issues, some of them remotely exploitable: everybody should update.

Changes that may need your attention

* commands that can run programs, read or write files, show secrets or affect all the users are now only for admins
* `useradd <user> <passwd>` without a group doesn't create an admin anymore, use `useradd <user> <passwd> mldonkey` for that; the command line option `-useradd` still does
* the web interface asks for a confirmation when a request that changes something doesn't say which page it comes from: scripts must send a Referer header (`curl -e http://127.0.0.1:4080/ ...`), or set `http_check_origin` to false
* the web interface only answers to IP addresses, localhost and the name of the computer: add any other name to `http_allowed_hosts`
* `shell://` URLs in web_infos and RSS feeds are disabled: set `allow_shell_urls` in downloads.ini, while the core is stopped, to use them
* adding and removing friends, the calendar (`vcal`) and the web_infos (`vwi`) are only for admins
* the parser of IP addresses is strict: numbers up to 255, nothing after the address, masks up to 32 bits. Check `allowed_ips` if you changed it
* the .ini files are only readable by the user that runs the core
* torrents with wrong sizes are refused, and a blocklist that can't be loaded doesn't remove the current one
* every line of the messages of an eDonkey server starts with "| "
* after 5 failed logins of a user from an IP address, its next logins from there are refused for a while, see `login_max_delay`

Security

* eDonkey: fix stack overflow with a long public key of a peer, limit the size of compressed parts
* BitTorrent: keep the names and paths of a torrent inside the download directories
* BitTorrent: check the metadata received for a magnet link against its info hash
* BitTorrent: ignore trackers and peers with an address of this host
* Direct Connect: keep file lists in their directory, fix overflows in the he3 decoder
* Kad/Overnet: limit the size of published items and the number of results in a reply
* Gnutella: check pushes, alternate locations and web cache URLs received from peers
* FileTP: check host names, paths and passwords before giving them to ssh and ftp
* limit the size of HTTP downloads and of decompressed data, fix endless loop with truncated zlib data
* don't send cookies and passwords to another host after an HTTP redirect
* mails: file names and addresses can't add SMTP commands
* web interface: escape the text that comes from the network (XSS), refuse requests made by other sites (CSRF, DNS rebinding, clickjacking)
* check the user's permissions in all the commands and GUI messages about downloads
* fix possible crashes in the hasher thread, asynchronous DNS, select/poll, bzip2, SecureUserIdent, UPnP and FastTrack stubs
* archives (blocklists, GeoIP, server.met): extract only the wanted file, with a limit for its size
* users: don't show the options, searches and downloads of the others, don't write passwords in the log, `run_as_user` leaves the groups of root
* time limits for the connections that don't send anything, before the login too
* BitTorrent, DHT and tracker: check sizes and addresses, limit the peers, the stored torrents and the waiting requests
* eDonkey: a client can't use the identity of several others, limits for nested searches, compressed messages, chat and captchas
* Direct Connect, Gnutella, Gnutella2, FastTrack: don't connect to addresses of this host, limits for the messages and for the incoming connections
* Gnutella2: don't answer queries received over UDP, they can have a false address
* Gnutella: check the tigertree sent by a client

Other changes

* GUI protocol 42: tell how many seconds are left when a login is refused
* GUI protocol 43: tell the GUI which request was refused, and why
* tell the users why a request was refused, with the name of the download
* tell the user why a finished download could not be saved, `commit` says how many were
* a finished download that can not be saved is written to the log once for each reason, not every 10 seconds
* fix lost data in fast downloads (local network, fast lines) by HTTP, eDonkey and the other networks
* eDonkey: download, verify and finish the files whose size is a multiple of 9728000 bytes
* BitTorrent: download again from a client after it chokes us; two MLDonkey could not download from each other
* Direct Connect: fix the hash of shared files whose size is a multiple of 1 MB (remove them from shared_files_dc.ini, while the core is stopped, to compute it again)
* Gnutella: fix downloads from clients behind a firewall, and clients that never connected again
* BitTorrent: try again with other peers when the torrent of a magnet link is wrong
* a disk error in a download doesn't stop the core
* when a GUI saves several options and one is wrong, save the other ones
* fix crash at startup when the limit of open files is huge
* fix crash caused by threads unknown to the OCaml runtime (Luca Carlon)
* fix downloading URLs without a file name (#126, Luca Carlon)
* fix build with GCC 15 (C23)
* fix Gnutella build with newer (safe-string) OCaml (#108)
* use the CryptoPP library of the system instead of the bundled one
* pthreads are now required, drop the i386 assembler version of md4

3.2.1 - 2024/08/19
------------------

* upgrade autoconf build system files
* commit configure to git so that source archive is identical to the tag checkout
* disable automatic invocation of autoconf

3.2.0 - 2024/08/17
------------------

Supported OCaml versions now are from 4.03 up to 4.14, as a consequence local (in-the-tree) build of OCaml is not supported anymore, you must have OCaml installed to build.

NB newgui2 build is finicky, see README.md for details (tl;dr system packaged OCaml and lablgtk2 or --enable-batch with OCaml 4.05)

* fix duplicated Content-Length header (#82)
* Support miniupnpc 2.2.8 (#101, Sergey Fedorov)
* upgrade upnp/natpmp libraries versions for in-the-tree build (--enable-force-upnp-natpmp)
* fix setting network-specific options from command-line (#34)
* fix build with newer (safe-string) OCaml (#98, #99, Luca Carlon)
* some internal code and build system cleanup
* CryptoPP build fixes (#62, #63, #66, Hin-Tak Leung, Jesús Pérez Rey (Chuso))
* dark theme for the web interface (Luca Carlon)

3.1.7-2 - 2020/07/05
--------------------

Patch release to fix build, no code changes (version in binary unchanged)

* fix links to website throughout
* fix build when num library is missing (#47)

3.1.7 - 2020/06/21
------------------

* improvements to build process
* fix build with OCaml up to 4.09.0
* BT: drop isoHunt link

NB When building with OCaml >= 4.06 and Bittorrent network enabled - ocaml num library has to be present

3.1.6 - 2017/01/22
------------------

* BT: better diagnostics of wrong udp tracker reply
* BT/DHT: update public router addresses
* fix buffer overflows in DNS resolution
* update default blocklist url (Closes #4)
* fix build with OCaml 4.02 (closes #6)
+ extend command conditions (pause, resume, priority) (ref #9)
* Fix compilation errors with gcc5 (closes #12) (Christopher Meng)
* BT: relaxed parsing of bencoded numbers
* fix build with libminiupnpc 1.9 (closes #13)
* escape filename based on filesystem, not OS type
* Fix compilation with OCaml 4.03.0 (Bastien Dejean)

See distrib/ChangeLog for older entries
