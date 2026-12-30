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

UPnP / NAT-PMP
--------------

* `src/utils/net/upnp_stubs.c`: the worker thread is woken up by unlocking
  `g_delay_mutex` from another thread (undefined behaviour, works with
  glibc), `g_maps`/`g_unmaps` are read without `g_mutex` by the OCaml side,
  and `ml_upnpRemoveAllMaps` sleeps holding the OCaml runtime lock. A
  condition variable (`pthread_cond_timedwait`) and copies taken under the
  mutex would fix them.

Users
-----

* Password storage. Passwords are stored as unsalted MD4 hashes
  (`user2_user_set_password` and `valid_password` in
  `src/daemon/common/commonUserDb.ml`). A salted, slow hash (PBKDF2,
  scrypt...) would need a new format in `users.ini`, with the old hashes
  still accepted and replaced at the next successful login.
