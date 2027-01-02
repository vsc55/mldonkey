# MLDonkey in Docker

Each release has an image for `amd64`, from the package for Ubuntu 26.04. In the examples, `OWNER` is the owner of the repository that published it.

```sh
docker run -d --name mldonkey --restart unless-stopped --stop-timeout 120 \
  -e MLDONKEY_ADMIN_PASSWORD=<password> \
  -v mldonkey:/var/lib/mldonkey \
  -p 127.0.0.1:4080:4080 -p 127.0.0.1:4001:4001 \
  ghcr.io/OWNER/mldonkey:latest
```

Then the web interface is in `http://127.0.0.1:4080/`, with the user `admin`.

| Variable | What it does, only the first time |
| --- | --- |
| `MLDONKEY_ADMIN_PASSWORD` | the password of `admin`. Without it, only the container itself can connect to the core |
| `MLDONKEY_ALLOWED_IPS` | the addresses that can connect to the core, separated by spaces. By default, the private ones: `127.0.0.1 172.16.0.0/12 192.168.0.0/16 10.0.0.0/8` |

Once there is a `downloads.ini` they are not used: change the password and the options in the core.

- **Everything is in `/var/lib/mldonkey`**: the configuration, the downloads that are not finished (`temp`) and the finished ones (`incoming`). Without a volume it is lost with the container. With a directory of the host in place of a volume, its owner must be the user of the container, or choose another with `--user <uid>:<gid>`.
- **Ports of the interfaces**: 4000 telnet, 4001 GUIs, 4080 web. They have no encryption: don't publish them to the Internet.
- **Ports of the networks**: a new installation chooses them at random, and without them open the downloads are slower. See them with the command `portinfo`, and publish them with the same number, in TCP and UDP (`-p 12345:12345 -p 12345:12345/udp`). `--network host` is simpler: then nothing is published one by one, and `MLDONKEY_ALLOWED_IPS=127.0.0.1` is enough to use it from the same host.
- **Stop it with time**: the core saves the list of downloads when it stops. Docker only waits 10 seconds if `--stop-timeout` is not used.
