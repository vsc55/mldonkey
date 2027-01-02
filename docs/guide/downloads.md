# Download and share

## Add a download

With `dllink`, or the box at the top of the web interface:

| Link | Network |
| --- | --- |
| `magnet:?xt=urn:btih:...`, or the address of a `.torrent` by HTTP | BitTorrent |
| `ed2k://` | eDonkey |
| `http://`, `ftp://`, `ssh://` | FileTP |

- A `.torrent` that is in the computer of the core: `startbt <file>`, or copy it to `torrents/incoming/`.
- A file with a link in each line: `dllinks <file>`.
- From a search: `s <words>`, `vr` for the results, and `d <num>`. It searches in all the networks that are on.

The core downloads 50 files at a time (`max_concurrent_downloads`), and the others wait. `priority <priority> <num>` changes the order.

## From the link to the file

```mermaid
stateDiagram-v2
    [*] --> Downloading: dllink, startbt, d
    Downloading --> Waiting: there are too many at a time
    Waiting --> Downloading: its turn
    Downloading --> Paused: pause
    Waiting --> Paused: pause
    Paused --> Downloading: resume
    Downloading --> Stopped: error, for example a full disk
    Stopped --> Downloading: resume
    Downloading --> Finished: all the parts are checked
    Finished --> Shared: moved to incoming
    Shared --> [*]
```

`cancel` ends it at any moment before it is finished, and removes its parts.

## Where it goes

The parts are in `temp/`. When a download is complete and checked, it goes to `incoming/files/`, or to `incoming/directories/` if it is a torrent with several files, and it is shared from there.

- `temp_directory` is the directory of the parts.
- The incoming directories are shared directories with a special strategy, see below. To use another one, share it with that strategy and remove the old one:

    ```
    share 0 /srv/downloads incoming_files
    unshare incoming/files
    ```

- `temp` and the incoming directory can be in different disks. Then the core has to copy the file, and continues with its work meanwhile. If the copy fails, for example with a full disk, the download stays complete in `temp/` and the core says why. `commit` tries again.
- With `auto_commit` off, the finished files wait for the command `commit`.

The core computes the SHA-256 of the finished downloads and of the shared files, when it has no other hashes to compute. The graphical programs with the version 46 of the protocol show it, to compare it with the one that a web site publishes. It is saved in `shared_sha256.ini`, and `share_compute_sha256` turns it off. Torrents don't have it.

## Share

Everything in `shared/` is shared, with its subdirectories. For other directories, as an administrator:

```
share <priority> <directory> [<strategy>]
shares
unshare <directory>
```

| Strategy | What it shares |
| --- | --- |
| `only_directory` | the files of the directory, without its subdirectories. The default |
| `all_files` | also the subdirectories |
| `directories` | each subdirectory as one thing, for BitTorrent |
| `incoming_files` | as `all_files`, and the finished files go here |
| `incoming_directories` | as `directories`, and the finished torrents go here |
| `mp3s`, `avis` | examples of your own ones: `.mp3` up to 10 MB, and `.avi` from 500 MB. They are in `customized_sharing` of `searches.ini` |

`0` is the normal priority. The core looks for new files each 30 minutes (`share_scan_interval`), and `reshare` does it now.

## If it is slow

1. The [speed limits](first-start.md#speed): a new core downloads at 50 kB/s at most.
2. The [ports](first-start.md#ports-of-the-networks): without them many sources can't connect.
3. `vd <num>` shows the sources. If there are none, nobody has it now.
4. In eDonkey, upload: the others serve first who gives them something.
