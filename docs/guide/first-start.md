# First start

The packages and the Docker image have their own steps in [Install](install.md) and [Docker](docker.md). This is for a core that you built or start by hand.

```sh
./mlnet -useradd "admin <password>"
./mlnet
```

Then open <http://127.0.0.1:4080/>, with the user `admin` and that password.

**Set the password before starting it.** `admin` has none in a new installation, and anybody who can connect is then an administrator.

## Where the files are

In `~/.mldonkey`, or in the directory of the variable `MLDONKEY_DIR`, with an absolute path:

| | |
| --- | --- |
| `downloads.ini` | the options of the core |
| `users.ini` | users and groups |
| `bittorrent.ini`, `donkey.ini`... | the options of each network |
| `files.ini` | the downloads |
| `servers.ini`, `file_sources.ini` | servers, and sources of the downloads |
| `temp/` | the downloads that are not finished |
| `incoming/files/`, `incoming/directories/` | the finished ones: single files, and torrents with several |
| `shared/` | put here what you want to share |
| `torrents/` | the `.torrent` files |
| `old_config/` | copies of the configuration |
| `mlnet.log` | the messages, if it doesn't start with `-stdout` |

**Don't edit the `.ini` files while the core runs**: it writes them again and your change is lost. Use the web interface, or the command `set`.

## Who can connect

In a new installation, only the same computer. `allowed_ips` has the addresses that can use the interfaces, with ranges and networks:

```
set allowed_ips "127.0.0.1 192.168.1.0/24"
```

The interfaces have no encryption: **don't open the ports 4000, 4001 and 4080 to the Internet**. From outside, use a VPN or an SSH tunnel.

## Speed

A new core is slow on purpose: it uploads at 10 kB/s at most, and downloads at 50. Set what your connection can give, in kB/s (0 is without a limit):

```
set max_hard_upload_rate 500
set max_hard_download_rate 0
```

With an upload limit under 10, the download is limited too: to 4 times the upload, or 3 times if it is under 4.

## Ports of the networks

Without open ports everything works, but with less sources and slower. The command `portinfo` shows the ones in use. Open them in the router to this computer, TCP and UDP.

```mermaid
flowchart LR
    subgraph Internet
        A[Source with an open port]
        B[Source with its port closed]
    end
    A <-->|always| C([Your core])
    B -->|only if your port is open| C
```

Two computers with their ports closed can't connect to each other. Many sources have it closed, so with yours open you reach them too.

If it was built with UPnP and NAT-PMP (the packages are), `set upnp_port_forwarding true` and a restart make the core ask the router for it.

`portinfo` and the options of each port are in [Networks](networks.md#ports).

## Stop it

With the command `kill`, or the service of your system. The core saves the downloads when it stops, so give it time: some seconds, or up to two minutes with slow disks. If it is killed, or the power goes, it continues from what was saved: the progress is saved each minute.
