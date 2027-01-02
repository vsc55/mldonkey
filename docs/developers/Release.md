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

4. Actions does this, and stops if something fails:
   1. `Tests of this commit`: doesn't repeat the tests of the branch, it waits for them. Only if there are none, or they were cancelled, it does them now.
   2. `Package`: builds the program that people download, tests it, and makes the files.
   3. `Try the package`: installs it in a new system and runs it.
   4. `Draft of the release`: only who can write in the repository sees it. Review it in the page of releases and publish it there.

The versions until 3.2.2 have tags like `release-3-2-2`: these don't make a release.

The release has:

| File | What it is |
| --- | --- |
| `mldonkey-X.Y.Z.tar.bz2` | the sources, the same files as the tag |
| `mldonkey-X.Y.Z-ubuntu-26.04-x86_64.tar.bz2` | `mlnet` for Ubuntu 26.04, for any processor of 64 bits. It is built in a container: the machines of GitHub build programs that need a processor with x86-64-v3 |
| `SHA256SUMS` | the sums of both |

The notes are the part of that version in `CHANGES.md`. The files are not signed.

## If it fails

Nothing is published in any of these cases.

- The tests of the commit failed: `Tests of this commit` says the address of that run. If it was not a fault of the code, run it again there, and then the failed jobs of the tag.
- The tag is not the one of the version, or `CHANGES.md` has no date: `Package` says it at the start. Remove the tag, correct it and make the tag again.
- There is already a release with that tag, also if it is a draft: `Draft of the release` doesn't touch it. Remove it by hand to make it again.

## Without GitHub

`tools/release.sh` does all the work, and only needs Docker. It uses the last commit, and with the tag as the last argument it does the same checks:

```sh
docker run --rm --cap-add NET_ADMIN --cap-add SYS_ADMIN --security-opt apparmor=unconfined \
  -v "$PWD:/src:ro" -v /tmp/release:/release ubuntu:26.04 sh /src/tools/release.sh build /release
docker run --rm -v "$PWD:/src:ro" -v /tmp/release:/release:ro ubuntu:26.04 sh /src/tools/release.sh check /release
```
