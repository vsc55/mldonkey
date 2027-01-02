"""Which open sessions end when a password changes or a user is removed"""
import socket
from core import *

one_host()
core = Core('core').start()
core.passwords.update(ann='pw1', bob='pw2')
core.admin('groupadd g false', 'useradd ann pw1 g', 'useradd bob pw2 g')

class Telnet:
    def __init__(self, user=None):
        self.sock = socket.create_connection((core.ip, TELNET), 5)
        self.name = user or 'admin'
        self.read()
        if user:
            self.send('auth %s %s' % (user, core.passwords[user]))

    def read(self):
        """until the next prompt, or the end of the session"""
        self.sock.settimeout(PATIENCE)
        data = b''
        try:
            while b'command-line:' not in data:
                d = self.sock.recv(65536)
                if not d:
                    return data.decode('latin1')
                data += d
        except OSError:
            return data.decode('latin1')
        self.sock.settimeout(.2)  # what comes with it
        return (data + read_all(self.sock)).decode('latin1')

    def send(self, line):
        self.sock.sendall((line + '\n').encode())
        return self.read()

def is_closed(session):
    """without sending anything"""
    session.sock.settimeout(.1)
    try:
        while True:
            if session.sock.recv(1 << 16) == b'':
                return True
    except socket.timeout:
        return False
    except OSError:
        return True

def ended(what, *sessions):
    check(what, until(lambda: all(is_closed(s) for s in sessions), 8))

def works(what, telnet):
    check(what, telnet.name in telnet.send('whoami'))

def gui_works(what, gui):
    r = gui.send(gui_message(29, string('whoami')), expect=19)
    check(what, 'whoami' in console(r), r)

print('-- changed in telnet')
ann1, ann2, bob = Telnet('ann'), Telnet('ann'), Telnet('bob')
gui_ann, gui_bob = core.gui('ann'), core.gui('bob')
works('a telnet session', ann2)
gui_works('a GUI session', gui_ann)
r = ann1.send('passwd pw3')
check('passwd', 'changed' in r, r)
check('the console does not repeat the password', 'pw3' not in r, r)
ended('the other sessions of the user end', ann2, gui_ann)
works('the session that changed it continues', ann1)
works('telnet of another user continues', bob)
gui_works('GUI of another user continues', gui_bob)
r = core.telnet('ann', 'whoami')
check('the old password is refused', 'ann\n' not in r, r)
core.passwords['ann'] = 'pw3'

print('-- changed in a GUI')
gui_ann = core.gui('ann')
r = gui_ann.send(gui_message(29, string('passwd pw4')), expect=19)
check('passwd', 'changed' in console(r), r)
check('the console does not repeat the password', 'pw4' not in console(r)
      and 'Eval command: passwd (hidden)' in console(r), r)
ended('the telnet session ends', ann1)
gui_works('the GUI that changed it continues', gui_ann)
core.passwords['ann'] = 'pw4'

print('-- changed by an admin')
admin, ann1 = Telnet(), Telnet('ann')
r = admin.send('useradd ann pw5 g')
check('useradd', 'changed' in r, r)
ended('the sessions of the user end', ann1, gui_ann)
works('the session of the admin continues', admin)
core.passwords['ann'] = 'pw5'

print('-- removed, and added again')
ann1 = Telnet('ann')
admin.sock.sendall(b'userdel ann\nuseradd ann pw5 g\n')
ended('the session does not continue as the new user', ann1)
# the answers of both, or the next check gets them in place of its own
r = admin.read()
if r.count('command-line:') < 2:
    r += admin.read()
check('the user is added again', 'User ann added' in r, r)

print('-- first password of the admin')
other = Telnet()
works('without a password there is no login', other)
r = admin.send('passwd secret')
check('passwd', 'changed' in r, r)
ended('the session without a login ends', other)
works('the session that changed it continues', admin)
core.passwords['admin'] = 'secret'
r = Telnet().send('whoami')
check('a new session needs a login', 'admin\n' not in r, r)
core.stop()
finish()
