"""https: what has a certificate that is not right gets nothing. Downloads, torrents and lists, also after a
redirection"""
from tls_sites import *

good = Server(443, 'good')
plain = Server(8080, to='https://' + NAME)
back = Server(8444, 'good', to='http://%s:8080' % NAME)
bad = bad_sites()
core = Core('core', files={'donkey.ini': {'update_server_list_server': 'false'}, 'bittorrent.ini': ONLY_TRACKERS}, cookies='[("%s", [("a", "secret")])]' % NAME)
core.start()
downloads = lambda: core.admin('vd')

print('--- downloads')
core.admin('http ' + good.url('one.bin'), 'http ' + good.url('two.bin', IP), 'dllink https://%s/three.bin' % NAME,
           'dllink ' + plain.url('to/four.bin'), 'dllink ' + back.url('to/five.bin'),
           'http ' + plain.url('to/seven.bin'), 'http ' + back.url('to/eight.bin'))
for name in 'one', 'two', 'three', 'four', 'five', 'seven', 'eight':
    check('%s.bin arrives' % name, until(lambda: arrived(core, name + '.bin'), 40), (downloads(), core.log()[-900:]))
check('with the name of the site', NAME in good.names, good.names)
check('but an address is never sent as a name', IP not in good.names and None in good.names, good.names)
hosts = {h['Host'] for p, h in good.asked}
check('Host, without the usual port', hosts == {NAME, IP}, hosts)
for name, site in bad.items():
    core.admin('http ' + site.url(name + '.bin'))
    check('%s: refused, paused, and the log says why' % name, until(lambda: re.search(
        r'Pausing file .*%s.bin \(%s%s' % (name, OF_SERVER, WHY[name]), core.log()), 20), core.log()[-900:])
    check('%s: nothing was asked' % name, not site.asked, site.asked)
old = Server(8460, 'good', old=True)
core.admin('http ' + old.url('old.bin'))
check('TLS 1.1 is refused', until(lambda: re.search(r'Pausing file .*old.bin', core.log()), 20) and not old.asked,
      (old.asked, core.log()[-900:]))
core.admin('http https://%s:8080/clear.bin' % NAME)
check('a server without TLS too', until(lambda: re.search(r'Pausing file .*clear.bin \(.*TLS', core.log()), 20)
      and '/clear.bin' not in plain.paths(), core.log()[-900:])

print('--- torrents and lists')
new_torrent('by_dllink', good.url('by_dllink/announce'))
new_torrent('by_startbt', good.url('by_startbt/announce'))
new_torrent('by_gui', 'HTTPS://%s/by_gui/announce' % NAME)
core.admin('dllink ' + good.url('by_dllink.torrent'), 'startbt ' + good.url('by_startbt.torrent'))
gui = core.gui('admin')
gui.send(gui_message(8, string(good.url('by_gui.torrent'))))
for name in 'by_dllink', 'by_startbt', 'by_gui':
    check('%s: the torrent arrives' % name, until(lambda: name in downloads(), 15), (downloads(), core.log()[-900:]))
    check('and its tracker is asked', until(lambda: '/%s/announce' % name in good.paths(), 20), good.paths())
core.admin('startbt ' + bad['self'].url('by_startbt.torrent'), 'dllink ' + bad['self'].url('x.torrent'))
texts = [console(gui.send(gui_message(8, string(bad['expired'].url('by_gui.torrent')))))]
def said(text):
    texts.append(console(gui.read(.3)))
    return text in ''.join(texts)
check('GUI: why a link is refused', until(lambda: said('%s: %s%s' % (
    bad['expired'].url('by_gui.torrent'), OF_SERVER, WHY['expired'])), 15, .1), texts)
check('GUI: why a torrent is refused', until(lambda: said('(by_startbt.torrent): The certificate of the server'), 15, .1), texts)
check('and no download stays', until(lambda: 'by_startbt.torrent' not in downloads(), 10), downloads())
core.admin('urladd server.met ' + good.url('server.met'), 'urladd server.met ' + bad['name'].url('server.met'))
check('a list', until(lambda: good.paths().count('/server.met') >= 2, 20), good.paths())
check('not of another site', until(lambda: '%s: the %s: %s' % (bad['name'].url('server.met'), REJECTED, WHY['name'])
                                   in core.log(), 20) and not bad['name'].asked, core.log()[-900:])

print('--- what was sent in a redirection')
plain.asked.clear(), good.asked.clear()
core.admin('dllink ' + back.url('to/six.bin').replace('//', '//me:pass@'))
check('from https to http: it arrives', until(lambda: '/six.bin' in plain.paths(), 15), plain.paths())
sent = [h for p, h in plain.asked if p == '/six.bin' and 'Range' not in h]
check('without the cookies, the password nor the page', sent and not any(
    k in h for h in sent for k in ('Cookie', 'Authorization')) and 'pass' not in str(sent), sent)

print('--- limits')
core.admin('set max_hard_download_rate 300')
began = time.monotonic()
core.admin('http ' + good.url('slow.bin'))
check('limited: it arrives', until(lambda: arrived(core, 'slow.bin'), 60), downloads())
seconds = time.monotonic() - began
check('limited: in its time', 6 < seconds < 30, seconds)
core.admin('set max_hard_download_rate 0')
core.stop()
finish()
