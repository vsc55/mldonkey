# How to publish a version

GitHub Actions makes the release when a tag `vX.Y.Z` is pushed. The other pushes and the pull requests are only built and tested. It uses the workflow of the commit that has the tag, so that commit needs the jobs `package` and `release` of `.github/workflows/workflow.yml`.

1. In the commit that will have the tag:
   - the version is right in `config/configure.in`, and in `config/configure` (`cd config && autoconf`)
   - `CHANGES.md` has the date of the version: `3.3.0 - 2027/01/02`, not `unreleased`
2. Push the branch of that commit. Its tests in Actions have to pass, but the tag can be pushed before they end. After a change in `tools/release.sh`, try it too, see [Without GitHub](#without-github).
3. Make the tag and push it:

   ```sh
   git tag v3.3.0
   git push <remote> v3.3.0
   ```

4. Actions doesn't repeat the tests of the commit: it waits for them, in the job `tested`. At the same time, the job `package` builds the program that people download, and tests it too. If both pass, it makes the release as a **draft**: only who can write in the repository sees it. Review it in the page of releases and publish it there.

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

- The tests of the commit fail or are cancelled: the job `tested` fails with the address of that run. If it was not a fault of the code, run it again there, and then the failed jobs of the tag.
- The commit is not in any branch of GitHub, so nobody tested it: push the branch, and run the failed jobs of the tag again.
- The tag is not the one of the version, or `CHANGES.md` has no date: the job `package` says it at the start. Remove the tag, correct it and make the tag again.
- There is already a release with that tag, also if it is a draft: the job `release` doesn't touch it. Remove it by hand to make it again.

## Without GitHub

`tools/release.sh` does all the work, and only needs Docker. It uses the last commit, and with the tag as the last argument it does the same checks:

```sh
docker run --rm --cap-add NET_ADMIN --cap-add SYS_ADMIN --security-opt apparmor=unconfined \
  -v "$PWD:/src:ro" -v /tmp/release:/release ubuntu:26.04 sh /src/tools/release.sh build /release
docker run --rm -v "$PWD:/src:ro" -v /tmp/release:/release:ro ubuntu:26.04 sh /src/tools/release.sh check /release
```
