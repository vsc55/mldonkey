TODO
====

Web interface
-------------

* The actions are GET requests (`submit?q=<command>`, `files?cancel=...`), so their
  token is in the address. With POST it would not be there, nor in the history of
  the browser.

Networks
--------

* BitTorrent tracker: the counters of seeders and leechers can differ from the list
  of peers.

* eDonkey: the keys of SecureUserIdent are remembered only until the core stops. A
  client without it can lose its connection if another one, with its MD4, proves an
  identity.

OCaml 5 and GTK 3
-----------------

For a later version. The details are in `docs/developers/Plan-3.3.0.md`.

* Build with OCaml 5. The last Ubuntu has only that one, so there the core needs
  OCaml 4.14 from opam.

* GTK interface: change from lablgtk2 to lablgtk3, after OCaml 5. The last Ubuntu
  doesn't have lablgtk2.

Windows
-------

For a later version. The branch `fix-windows-native` builds with current tools.

* CI: bring the branch up to date and finish the job, that fails for now.

* Review the stubs of `src/config/mingw`, as it was done with the ones of Unix.

* Tests: `tools/tests.ml` and a download between two cores on Windows.
