"""Gnutella2 tries the hubs that it saved in their order: the ones that worked are saved first. And then
the hubs that a full one names, before the other saved ones.
The core needs --enable-gnutella2."""
import threading
import time
from core import *

one_host()
HUBS = ['10.99.1.%d' % i for i in range(1, 31)]
NAMED = ['10.99.2.%d' % i for i in (1, 2, 3)]
tried = []
def hub(number, listener):
    while True:
        s, _ = listener.accept()
        tried.append(number)
        if number == 3:
            s.recv(65536)
            s.sendall(b'GNUTELLA/0.6 503 Maximum connections reached\r\nUser-Agent: test\r\n'
                      b'Accept: application/x-gnutella2\r\nContent-Type: application/x-gnutella2\r\n'
                      b'X-Ultrapeer: True\r\nX-Ultrapeer-Needed: False\r\nX-Try-Hubs: %s\r\n\r\n'
                      % ','.join('%s:6346 2027-01-01T14:18Z' % a for a in NAMED + [HUBS[28]]).encode())
        s.close()
for number, address in enumerate(HUBS + NAMED):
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
named = {len(HUBS) + i for i in range(len(NAMED))} | {28}
until(lambda: len(tried) >= 30, 75)
check('one minute later, the hubs that a full one names', named <= set(tried[15:30]), tried)
# 28 was also waiting in its place
until(lambda: len(tried) >= 33, 75)
time.sleep(3)
check('then the others, and each hub once', sorted(tried) == list(range(33)), tried)
core.stop()
finish()
