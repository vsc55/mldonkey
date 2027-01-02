# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

# From the one of 3.2.1 in net-p2p/mldonkey of Gentoo. tools/release.sh sets the address of the sources

EAPI="8"

inherit flag-o-matic systemd

DESCRIPTION="Multi-network peer-to-peer daemon, with telnet and web interfaces"
HOMEPAGE="https://github.com/ygrek/mldonkey"
SRC_URI="https://github.com/@REPOSITORY@/releases/download/v${PV}/${P}.tar.bz2"

LICENSE="GPL-2"
SLOT="0"
KEYWORDS="~amd64"

IUSE="+bittorrent gd gnutella magic +tls upnp"

RDEPEND="
	acct-user/p2p
	app-arch/bzip2
	dev-libs/crypto++:=
	virtual/zlib:=
	gd? ( media-libs/gd:2=[truetype] )
	magic? ( sys-apps/file )
	tls? (
		app-misc/ca-certificates
		>=net-libs/gnutls-3.6.3:=
	)
	upnp? (
		net-libs/libnatpmp
		net-libs/miniupnpc:=
	)
"
# OCaml 5 is not supported yet: https://github.com/ygrek/mldonkey/issues/46
DEPEND="${RDEPEND}
	dev-ml/camlp4:=
	<dev-lang/ocaml-5:=[ocamlopt]
	bittorrent? ( dev-ml/num )
"
BDEPEND="
	dev-ml/findlib
	sys-devel/m4
"

src_configure() {
	# https://bugs.gentoo.org/927332
	filter-lto

	econf \
		--sysconfdir=/etc/mldonkey \
		--sharedstatedir=/var/mldonkey \
		--localstatedir=/var/mldonkey \
		--disable-batch \
		--disable-gui \
		$(use_enable bittorrent) \
		$(use_enable gnutella) \
		$(use_enable gnutella gnutella2) \
		$(use_enable gd) \
		$(use_enable magic) \
		$(use_enable tls) \
		$(use_enable upnp upnp-natpmp)
}

src_compile() {
	# the dependencies on generated files are incomplete
	emake -j1
	emake -j1 utils
}

src_install() {
	dobin mlnet mld_hash get_range
	use bittorrent && dobin make_torrent

	systemd_dounit "${FILESDIR}/${PN}.service"
	newconfd "${FILESDIR}/mldonkey.confd" mldonkey
	newinitd "${FILESDIR}/mldonkey.initd" mldonkey
	dodoc CHANGES.md README.md
}
