"""The hash of the passwords in users.ini, with a file of 3.2.2, and the limit of failed logins"""
import base64, hashlib, http.server, re, threading, time
from core import *

one_host()
MD4_ABC = 'A448017AAF21D8525FC10AE87AA6729D'
MD4_EMPTY = '31D6CFE0D16AE931B73C59D7E0C089C0'
USER = '''{
    user_name = %s
    user_pass = "%s"
    user_groups = [%s;]
    user_default_group = %s
    user_mail = ""
    user_commit_dir = ""
    user_max_concurrent_downloads = 0
}'''
core = Core('core', files={'users.ini': {
    'groups': '[{ group_name = mldonkey group_admin = true }; { group_name = g group_admin = false };]',
    'users2': '[%s;%s;%s;]' % (USER % ('admin', MD4_EMPTY, 'mldonkey', 'mldonkey'),
                            USER % ('ann', MD4_ABC, 'g', 'g'), USER % ('bob', MD4_ABC, 'g', 'g')),
    'users': '[(admin, "%s");(ann, "%s");(bob, "%s");]' % (MD4_EMPTY, MD4_ABC, MD4_ABC)}}).start()
core.passwords.update(ann='abc', bob='abc')

def works(user, password=None):
    if password is not None:
        core.passwords[user] = password
    return '\n%s\n' % user in core.telnet(user, 'whoami')

def saved(user):
    """user_pass, user_hash, and the MD4 for old versions"""
    core.admin('save')
    with open(core.path('users.ini')) as f:
        text = f.read()
    entry = re.search(r'user_name = "?%s"?\s.*?\}' % user, text, re.S).group(0)
    old = re.search(r'"?%s"?,\s*"?(\w+)' % user, text)
    return re.search(r'user_pass = "?(\w+)', entry).group(1), \
        re.search(r'user_hash = "?([^"\s]*)', entry).group(1), old and old.group(1)

ZEROS = '0' * 32
print('-- users.ini of 3.2.2')
check('before the login', saved('ann') == (MD4_ABC, '', MD4_ABC), saved('ann'))
check('wrong password', not works('ann', 'abd'))
check('a wrong password changes nothing', saved('ann') == (MD4_ABC, '', MD4_ABC), saved('ann'))
check('login', works('ann', 'abc'))
md4, value, old = saved('ann')
check('no MD4 after the login', (md4, old) == (ZEROS, ZEROS), (md4, old))
scheme, iterations, salt, digest = (value.split('$') + [''] * 4)[:4]
check('PBKDF2 of the password', scheme == 'pbkdf2-sha256' and int(iterations) >= 100000 and
      hashlib.pbkdf2_hmac('sha256', b'abc', bytes.fromhex(salt), int(iterations)).hex() == digest, value)
check('login again', works('ann'))
check('the empty password stays', saved('admin')[:2] == (MD4_EMPTY, ''), saved('admin'))
check('who did not log in keeps the MD4', saved('bob')[0] == MD4_ABC, saved('bob'))

print('-- the messages of the GUIs in the log')
core.admin('set verbosity gui')
gui = core.gui('admin', 44)
gui.send(gui_message(29, string('useradd carl secret-29 g')))
gui.send(gui_message(28, string('http_proxy_password'), string('secret-28')))
gui.send(gui_message(10, struct.pack('<h', 1), string('http_proxy_password'), string('secret-10')))
gui.send(gui_message(29, struct.pack('<h', 99) + b'secret-wrong'))     # it can't be read
gui.sock.close()
check('the log has the messages', until(lambda: all('Opcode %d (password)' % n in core.log() for n in (10, 28, 29)), 5),
      core.log()[-1500:])
found = sorted(set(re.findall(r'secret-\w+', core.log())))
check('without the passwords', found == [], found)
core.admin('set verbosity ""', 'set http_proxy_password ""', 'userdel carl')

print('-- the addresses with a password in the log')
class Site(http.server.BaseHTTPRequestHandler):
    """a file of 1000 bytes, that needs a login"""
    logins = []
    def do_GET(self):
        self.logins.append(self.headers.get('Authorization'))
        self.send_response(200)
        self.send_header('Content-Length', '1000')
        self.send_header('Set-Cookie', 'k=secret-cookie')
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(b'x' * 1000)
    do_HEAD = do_GET
    def log_message(self, *args):
        pass
threading.Thread(target=http.server.HTTPServer((IP, 8099), Site).serve_forever, daemon=True).start()
ftp_got = []
def ftp(listener):
    while True:
        s, _ = listener.accept()
        s.sendall(b'220 ready\r\n')
        for line in s.makefile('rb'):
            ftp_got.append(line.strip().decode())
            s.sendall(b'331 password\r\n' if line.startswith(b'USER') else
                      b'230 in\r\n' if line.startswith(b'PASS') else b'550 no\r\n')
threading.Thread(target=ftp, args=(socket.create_server((IP, 2121)),), daemon=True).start()
core.admin('set enable_fileTP true', 'set verbosity "verb mc ms mr unk unexp gui"')
site = '://ann:secret-url@%s:' % IP
for command in ('http http%s8099/a.bin', 'dllink http%s8099/b.torrent', 'startbt http%s8099/c.torrent',
                'urladd rss http%s8099/d.xml', 'http ftp%s2121/e.bin', 'mirror 999 http%s8099/f.bin'):
    core.admin(command % site)
login = 'Basic ' + base64.b64encode(b'ann:secret-url').decode()
check('the web site gets the login', until(lambda: Site.logins.count(login) >= 5, 10), Site.logins)
check('the FTP server too', until(lambda: 'PASS secret-url' in ftp_got, 10), ftp_got)
time.sleep(1)
log = core.log()
check('the log has the addresses', log.count('://ann:***@%s:' % IP) > 5 and 'PASS (hidden)' in log
      and 'Authorization: (hidden)' in log, log[-1500:])
found = sorted({line for line in log.splitlines() if 'secret-' in line.replace('s e c r e t - ', 'secret-') or login[6:] in line})
check('without the passwords', found == [], found)
core.admin('set verbosity ""', 'urlremove http%s8099/d.xml' % site)

print('-- new passwords')
long = 'x' * 100
core.telnet('ann', 'passwd ' + long)
check('a long password', works('ann', long))
value = saved('ann')[1].split('$')
check('PBKDF2 of a long password', hashlib.pbkdf2_hmac('sha256', long.encode(),
      bytes.fromhex(value[2]), int(value[1])).hex() == value[3], value)
check('the old one is refused', not works('ann', 'abc'))
core.passwords['ann'] = long
core.admin('useradd eve pw g')
core.passwords['eve'] = 'pw'
check('a new user has no MD4', saved('eve')[0] == ZEROS and saved('eve')[1], saved('eve'))
check('and can log in', works('eve'))

print('-- web')
began = time.monotonic()
answers = [core.web('ann', '/') for _ in range(40)]
spent = time.monotonic() - began
check('40 requests', all('200 OK' in a.split('\r\n')[0] for a in answers), answers[0][:200])
check('they are not slow', spent < 3, '%.1f s' % spent)
print('     %.0f ms each' % (spent / 40 * 1000))
gui = core.gui('ann')
r = gui.send(gui_message(29, string('whoami')), expect=19)
check('GUI', 'ann' in console(r), r)

print('-- after a restart')
core.admin('kill')
core.process.wait(20)
core.start()
check('login', works('ann') and works('eve'))
check('the MD4 of 3.2.2 too', works('bob'))

print('-- failed logins')
core.passwords['eve'] = 'bad'
check('web', '401' in core.web('eve', '/').split('\r\n')[0])
Gui(core, 'eve', 43)
for _ in range(3):
    works('eve')
r = core.telnet('eve')
check('after 5, telnet', 'Too many failed logins' in r, r)
core.passwords['eve'] = 'pw'
r = core.web('eve', '/')
check('web with the right one', '429' in r.split('\r\n')[0], r[:200])
r = Gui(core, 'eve', 43, login=False).send(gui_message(52, string('pw'), string('eve')), expect=47)
check('GUI with the right one', any(op == 47 and d[:4] > int32(0) for op, d in r), r)
check('other users can', works('ann'))
core.stop()
finish()
