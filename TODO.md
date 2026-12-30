TODO
====

Web interface
-------------

* CSRF tokens. The web interface runs every action through GET requests
  (`submit?q=<command>`, `files?cancel=...`, ...). Requests from other sites
  are now refused by checking the `Origin`/`Referer` and `Host` headers
  (`http_request_allowed` in `src/daemon/driver/driverControlers.ml`), but a
  per-session token added to every generated link and form, and checked on
  every state-changing request, would not depend on what headers the browser
  sends. Moving state-changing actions to POST would help too.
  This changes all the generated HTML, and breaks external scripts that call
  `submit?q=` directly, so they would need a way to get the token (or an
  option to disable the check for them).

Users
-----

* Changing the password of a user, or its group, doesn't end the sessions that
  are already open. Removing the user does.

* Password storage. Passwords are stored as unsalted MD4 hashes
  (`user2_user_set_password` and `valid_password` in
  `src/daemon/common/commonUserDb.ml`). A salted, slow hash (PBKDF2,
  scrypt...) would need a new format in `users.ini`, with the old hashes
  still accepted and replaced at the next successful login.

* `sysinfo` and `diskinfo` show the paths of the directories to all the users.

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
