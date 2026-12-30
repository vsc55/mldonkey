TODO
====

Web interface
-------------

* The actions are GET requests (`submit?q=<command>`, `files?cancel=...`), so their
  token is in the address. With POST it would not be there, nor in the history of
  the browser.

Networks
--------

* NAT-PMP maps only the TCP ports, and renews them every 333 seconds without
  looking at the lifetime given by the router.

* BitTorrent tracker: the `ip` argument of an announcement is accepted, so a peer
  can add the address of another one (addresses of this host are refused). The
  counters of seeders and leechers can differ from the list of peers.

* eDonkey: two clients can say that they have the same MD4. This is a limit of the
  protocol; SecureUserIdent tells which one is the right one, but it is not used
  to choose who keeps the connection.
