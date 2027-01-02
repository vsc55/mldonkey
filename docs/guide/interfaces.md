# Interfaces

| Interface | Port | Option of the port |
| --- | --- | --- |
| Web | 4080 | `http_port` |
| Telnet | 4000 | `telnet_port` |
| Graphical programs | 4001 | `gui_port` |

With 0 that interface is off. A change of port needs a restart of the core.

All of them ask for user and password, and only accept the addresses of `allowed_ips`, see [Who can connect](first-start.md#who-can-connect). After 5 wrong passwords of a user from one address, that user can't enter from there for 30 seconds, and twice as long after each new failure, up to 10 minutes (`login_max_delay`).

## Browser

<http://127.0.0.1:4080/>. The box at the top is for commands, the same as in telnet.

## Telnet

```
$ telnet 127.0.0.1 4000
> auth admin <password>
```

`?` shows the main commands, `longhelp` all of them, `longhelp <text>` the ones with that text, and `help <command>` one.

| Command | |
| --- | --- |
| `vd`, `vd <num>` | the downloads, or one of them with its sources |
| `dllink <link>` | download a link |
| `pause <num>`, `resume <num>`, `cancel <num>` | `cancel` asks for `confirm yes` |
| `s <words>`, `vr`, `d <num>` | search, see the results, download one |
| `networks`, `enable <num>`, `disable <num>` | the networks |
| `vm`, `c`, `x <num>` | servers: the connected ones, connect to more, disconnect |
| `voo <option>`, `set <option> <value>` | see and change an option. `*` is any text: `voo *port*` |
| `voo changed` | the options that don't have their default value |
| `restart_pending` | the options that were changed and wait for a restart of the core |
| `bw_stats`, `stats` | speed and totals |
| `portinfo`, `diskinfo`, `sysinfo` | ports, disks, and everything about the core |
| `save`, `kill`, `q` | save the configuration, stop the core, leave telnet |

Some commands are only for administrators, see [Users and groups](users.md).

## Graphical programs

They use the port 4001. [Sancho](https://github.com/vsc55/sancho-p2p) is the one that is being developed with this fork. If you write another one, its protocol is in [GUI protocol](../protocols/gui.md).

## Scripts

Any command by HTTP. It needs the header `X-MLDonkey-Request`: without it the core answers with a page that asks for a confirmation, because another web site could have sent the request.

```sh
curl -u "admin:<password>" -H 'X-MLDonkey-Request: 1' \
  -G --data-urlencode 'q=dllink <link>' http://127.0.0.1:4080/submit
```

### When a download ends

`file_completed_cmd` is the path of a program that the core runs then. It gets, among others, these variables:

| Variable | |
| --- | --- |
| `FILENAME`, `INCOMING` | name of the finished file, and its directory |
| `FILESIZE`, `DURATION` | size, and time that it took |
| `NETWORK` | the network |
| `FILE_OWNER`, `FILE_GROUP`, `USER_MAIL` | whose it is |

`file_started_cmd` is the same for the start of a download. The help of the two options, in the web interface, has all the variables.

## HTTPS

`set https_port 4443`, and restart the core: the web interface is then also in `https://<address>:4443/`. `http_port` stays open, for the programs that use it; `set http_port 0` leaves only the one with HTTPS. `allowed_ips` and `http_bind_addr` are for both.

The core creates its own certificate, `https.pem` in its directory, for `localhost`, `127.0.0.1` and the name of the computer. The browser doesn't know who signs it, and asks the first time. To use another one:

| Option | |
| --- | --- |
| `https_certificate` | file with the certificate, followed by the ones of its authorities, in format PEM |
| `https_key` | file with its key, without password. Empty: it is in the same file |

The user of the core must be able to read them. They are read again when they change, without a restart. If the new ones are not right, the core says it in the log and continues with the last ones.

The telnet and GUI ports have no encryption.

## Behind a proxy

With a web server in front of the core, `http_root_url` is the path where it is, and `http_allowed_hosts` the name that the browser shows. The core refuses names that it doesn't know, to protect against DNS rebinding; the addresses, `localhost` and the name of the computer always work.
