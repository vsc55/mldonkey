"""Gnutella2 tries the hubs that it saved in their order: the ones that worked are saved first.
The core needs --enable-gnutella2."""
import threading
from core import *

one_host()
HUBS = ['10.99.1.%d' % i for i in range(1, 61)]
tried = []
def hub(number, listener):
    while True:
        s, _ = listener.accept()
        tried.append(number)
        s.close()
for number, address in enumerate(HUBS):
    ip('addr', 'add', address + '/32', 'dev', 'lo')
    threading.Thread(target=hub, args=(number, socket.create_server((address, 6346))), daemon=True).start()

core = Core('core', IP, client_ip='"%s"' % IP, force_client_ip='true', allowed_ips='["%s";]' % IP,
            enable_gnutella='false', enable_gnutella2='true', enable_donkey='false', enable_bittorrent='false',
            files={'gnutella2.ini': {'hostfiles': '[]', 'redirectors': '[]', 'cache': '{\n ultrapeers = [%s]\n}' %
                                     '; '.join('("%s", 6346)' % a for a in HUBS)}})
core.start()
# it connects each minute, to 15 hubs: several at the same time
check('it tries some of the hubs', until(lambda: len(tried) >= 15, 75), (tried, core.log()[-1000:]))
check('the first ones of the list', sorted(tried[:15]) == list(range(15)), tried)
core.stop()
finish()
