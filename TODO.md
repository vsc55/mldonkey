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
