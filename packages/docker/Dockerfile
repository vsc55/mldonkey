# The image of a release: it installs the package for Ubuntu, see docs/guide/docker.md. The build context
# "packages" is a directory with mldonkey-X.Y.Z-ubuntu-26.04-<architecture>.deb
FROM ubuntu:26.04
ARG TARGETARCH
RUN --mount=type=bind,from=packages,target=/packages \
  apt-get update -q && \
  apt-get install -y -q --no-install-recommends ca-certificates /packages/mldonkey-*-ubuntu-26.04-"$TARGETARCH".deb && \
  rm -rf /var/lib/apt/lists/* /var/log/apt /var/log/dpkg.log
COPY --chmod=755 entrypoint.sh /usr/local/bin/mldonkey-entrypoint
ENV MLDONKEY_DIR=/var/lib/mldonkey
USER mldonkey
WORKDIR /var/lib/mldonkey
VOLUME /var/lib/mldonkey
# telnet, GUIs and web. The ports of the networks are random in a new installation
EXPOSE 4000 4001 4080
STOPSIGNAL SIGTERM
ENTRYPOINT ["mldonkey-entrypoint"]
