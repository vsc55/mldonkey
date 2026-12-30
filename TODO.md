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
