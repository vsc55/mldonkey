"""https: the trackers, and what goes through a proxy"""
from tls_sites import *

good, bad = Server(443, 'good'), bad_sites()
core = Core('core', files={'bittorrent.ini': ONLY_TRACKERS})
core.start()
downloads = lambda: core.admin('vd')

print('--- trackers')
closes, cut = Server(8470, 'good', rude='yes'), Server(8471, 'good', rude='no length')
ALL = [good.url('t/announce'), closes.url('announce'), cut.url('announce')] + [b.url('announce') for b in bad.values()]
core.admin('startbt ' + new_torrent('trackers.bin', *ALL))
number = int(re.search(r'\[.*?(\d+)\s*\].*trackers.bin', downloads()).group(1))
gui = core.gui('admin', 46)
def trackers():
    data = [d for op, d in gui.send(gui_message(81, int32(number)), expect=66) if op == 66][0]
    f = Fields(data)
    f.number('i'), f.number('h')
    def tracker():
        values = f.text(), f.number('b'), f.number('h'), f.number('h'), f.text()
        return values, [f.number('i') for _ in range(7)]
    return {t[0]: (*t[2:], *numbers) for t, numbers in f.list(tracker)}
def all_done():
    t = trackers()
    return all(v[3] > 0 or v[4] >= 0 for v in t.values()) and t
answers = until(all_done, 30) or trackers()
got = lambda url: answers[url][:3]
check('a good one is in use, with its numbers', got(ALL[0]) == (0, 0, '') and answers[ALL[0]][6:8] == (4, 3), answers)
check('one that closes without the end of TLS, with everything', got(ALL[1]) == (0, 0, ''), answers)
check('but not if something can be missing', got(ALL[2])[:2] == (4, 2), answers)
for name, site in bad.items():
    check('%s: state 7, and why' % name, got(site.url('announce')) == (7, 7, WHY[name]), answers)
    check('%s: it will be asked again' % name, answers[site.url('announce')][5] >= 0, answers)
    check('%s: it has seen nothing' % name, not site.asked, site.asked)
core.admin('groupadd family false', 'useradd owner x family', 'useradd friend x family')
core.admin('chown owner %d' % number, 'chgrp family %d' % number)
core.passwords['friend'] = 'x'
gui = core.gui('friend', 46)
shown = trackers()
check('the group sees the reasons, without the complete addresses', WHY['self'] in str(shown) and '/announce' not in str(shown), shown)
text = core.admin('vd %d' % number)
check('vd says it', 'its %s: %s' % (REJECTED, WHY['self']) in text, text)
answer = core.admin('startbt ' + new_torrent('only.bin', good.url('announce')))
check('only https trackers: no warning', 'loaded file' in answer and 'WARNING' not in answer, answer)
answer = core.admin('startbt ' + new_torrent('wss.bin', 'wss://tracker.example'))
check('nor is another type used', 'only http, https and udp are supported' in answer, answer)

core.stop()

print('--- a proxy')
class Proxy(http.server.BaseHTTPRequestHandler):
    asked, logins, code = [], [], 200
    def do_CONNECT(self):
        self.asked.append(self.path)
        self.logins.append(self.headers.get('Proxy-Authorization'))
        self.send_response(self.code)
        self.end_headers()
        self.close_connection = True
        if self.code != 200:
            return
        host, port = self.path.split(':')
        with socket.create_connection((host, int(port))) as s:
            def copy(a, b):
                try:
                    while d := a.recv(65536):
                        b.sendall(d)
                    b.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
            t = threading.Thread(target=copy, args=(self.connection, s))
            t.start()
            copy(s, self.connection)
            t.join()
    def do_GET(self):
        self.asked.append(self.command + ' ' + self.path)
        self.send_error(404)
    do_HEAD = do_GET
    def log_message(self, *args):
        pass
threading.Thread(target=http.server.ThreadingHTTPServer((IP, 8098), Proxy).serve_forever, daemon=True).start()
second = Core('second', files={'bittorrent.ini': ONLY_TRACKERS}, http_proxy_server='"%s"' % IP, http_proxy_port='8098',
              http_proxy_login='me', http_proxy_password='pass')
second.start()
good.asked.clear()
new_torrent('by_dllink', good.url('by_dllink/announce'))
second.admin('startbt ' + good.url('by_dllink.torrent'), 'startbt ' + bad['self'].url('by_gui.torrent'))
check('the torrent arrives', until(lambda: 'by_dllink ' in second.admin('vd'), 15), (Proxy.asked, second.log()[-900:]))
check('and its tracker is asked', until(lambda: '/by_dllink/announce' in good.paths(), 20), good.paths())
check('the proxy only sees where to', {a for a in Proxy.asked if NAME in a} == {NAME + ':443', '%s:%d' % (NAME, bad['self'].server_port)}, Proxy.asked)
check('it gets its password', set(Proxy.logins) == {'Basic ' + base64.b64encode(b'me:pass').decode()}, Proxy.logins)
check('and the site does not', not [h for p, h in good.asked if 'Proxy-Authorization' in h], good.asked)
check('the certificate is checked too', until(lambda: REJECTED + ': ' + WHY['self'] in second.log(), 10)
      and not bad['self'].asked, second.log()[-900:])
second.admin('set http_proxy_tcp true', 'http ' + good.url('all.bin'), 'http ' + bad['self'].url('all_bad.bin'))
check('all the connections by the proxy: a download', until(lambda: arrived(second, 'all.bin'), 40),
      (Proxy.asked, second.log()[-900:]))
check('and not from a wrong site', until(lambda: re.search(r'Pausing file .*all_bad.bin \(' + OF_SERVER + WHY['self'],
      second.log()), 15) and not bad['self'].asked, second.log()[-900:])
good.asked.clear()
Proxy.code = 403
second.admin('startbt ' + good.url('by_startbt.torrent'), 'http ' + good.url('no.bin'))
check('a proxy that refuses', until(lambda: 'the proxy refuses the connection with %s: 403' % NAME in second.log(), 15)
      and not good.asked, (good.asked, second.log()[-900:]))
second.stop()
finish()
