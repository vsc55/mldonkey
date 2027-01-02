# How to publish a version

GitHub Actions makes the release when a tag `vX.Y.Z` is pushed, with `.github/workflows/release.yml`. The other pushes and the pull requests are only built and tested, with `workflow.yml`. Actions uses the files of the commit that has the tag, so that commit needs both.

1. In the commit that will have the tag:
    - the version is right in `config/configure.in`, and in `config/configure` (`cd config && autoconf`)
    - `CHANGES.md` has the date of the version: `3.3.0 - 2027/01/02`, not `unreleased`
2. Push the branch of that commit. Its tests in Actions have to pass, but the tag can be pushed before they end. After a change in `tools/release.sh`, try it too, see [Without GitHub](#without-github).
3. Make the tag and push it:

    ```sh
    git tag v3.3.0
    git push <remote> v3.3.0
    ```

4. Actions does this, and publishes nothing if something fails:
    1. `Tests of this commit`: doesn't repeat the tests of the branch, it waits for them. Only if there are none, or they were cancelled, it does them now.
    2. `Sources`: checks the tag, and makes the sources, the overlay of Gentoo and the notes.
    3. `Package`: builds and tests the program in each system.
    4. `Install`: installs each package in a new system, uses it and removes it. Also with its service, and in Gentoo, where a fault doesn't stop the release.
    5. `Docker image · amd64`: makes the image and tries it, without publishing it.
    6. `Publish the release`: **nobody reviews it before**, so read the part of the version in `CHANGES.md` before pushing the tag.
    7. `Docker image`, with `.github/workflows/docker.yml`: publishes the image in `ghcr.io`, with the version and with `latest`. The first time, make that package public in its settings if it is not.
    8. `Documentation`, with `.github/workflows/docs.yml`: publishes the site of `docs/`, if the tag has no `-`. Until then the site has the one of the previous version; the branches only check that it can be made and that no link is broken.

```mermaid
flowchart TD
    TAG[Tag vX.Y.Z] --> C[Tests of this commit]
    TAG --> S[Sources]
    C --> P[Package]
    S --> P
    P --> I[Install]
    P --> IM[Docker image, tried]
    I --> R[[Publish the release]]
    IM --> R
    R --> DO[[Docker image, published]]
    R --> W[[Documentation, published]]
    C -.->|a test fails| N[Nothing is published]
```

The release has:

| File | What it is |
| --- | --- |
| `mldonkey-X.Y.Z.tar.bz2` | the sources, the same files as the tag |
| `mldonkey-X.Y.Z-debian-13-amd64.deb` | the package `mldonkey-server` for Debian 13 |
| `mldonkey-X.Y.Z-ubuntu-26.04-amd64.deb` | the same for Ubuntu 26.04 |
| `mldonkey-X.Y.Z-gentoo-overlay.tar.bz2` | an overlay with an ebuild, made from the one of 3.2.1 in Gentoo |
| `SHA256SUMS` | the sums of all |

The notes are the part of that version in `CHANGES.md`. Its first line can be `Important: ...`, in one line, and the page shows it as a notice: only for something serious, like a version that is not compatible with the previous one or an urgent security update. The other versions start with the changes. Each change is one line, in its part: Security, Core, Interfaces, one for each network, and Build. The files are not signed.

The packages are built in containers, not in the machines of GitHub: these build programs that need a processor with x86-64-v3, and don't start in the others.

arm64 is written but off, in comments of `release.yml` and `docker.yml`: nobody tried it yet.

## The package for Debian and Ubuntu

- It has `mlnet`, `mld_hash`, `make_torrent` and `get_range`, and the service `mldonkey`, with its files in `packages/deb/`. The package of old versions of Debian had the same name.
- The installation makes the user `mldonkey` and `/var/lib/mldonkey`, and **doesn't start the service**: `admin` has no password yet. It says what to do.
- To remove it, also with `purge`, keeps `/var/lib/mldonkey`: it has the downloads.

## If it fails

Nothing is published in the first three cases.

- The tests of the commit failed: `Tests of this commit` says the address of that run. If it was not a fault of the code, run it again there, and then the failed jobs of the tag.
- The tag is not the one of the version, or `CHANGES.md` has no date: `Sources` says it at the start. Remove the tag, correct it and make the tag again.
- There is already a release with that tag. If it is a draft, the new one takes its place. If it is published, it is not touched: remove it by hand to make it again.
- The image fails after the release: run that failed job again, it uses the files of the release.
- The documentation fails after the release: run that failed job again. Or start `Documentation` by hand in Actions, with the tag in the place of the branch. The first time, the settings of the repository need *Pages > Source: GitHub Actions*, and the tags `v*` and `gendoc` in *Environments > github-pages*.

## Look at the documentation before

The tag `gendoc` publishes the documentation of its commit in <https://vsc55.github.io/mldonkey/preview/>, and the one of the last version stays in its place. Anybody with the address can see it. It is called "MLDonkey (preview)", no page has a link to it and it asks the searchers to ignore it.

```sh
git tag -f gendoc release-3.4.0
git push -f <remote> gendoc
```

The same two lines publish it again after a change. It goes away when the next version is published.

## Without GitHub

`tools/release.sh` does the work, with the last commit, and only needs Docker:

```sh
run() { docker run --rm --cap-add NET_ADMIN --cap-add SYS_ADMIN --security-opt apparmor=unconfined \
  -v "$PWD:/src:ro" -v /tmp/release:/release "$1" sh /src/tools/release.sh "$2" /release; }
run debian:13 build
run debian:13 try
```

With `docker buildx build --load -t mldonkey:try --build-context packages=/tmp/release/files packages/docker`, after the one of Ubuntu, and `packages/docker/try.sh mldonkey:try`, the image. With `packages/gentoo/try.sh`, in a container of `gentoo/stage3` and after `tools/release.sh sources`, the ebuild.
