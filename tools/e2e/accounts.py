"""Users and groups in GUI protocol 44"""
import os, re, socket, struct
from core import *

one_host()
core = Core('core').start()
core.passwords.update(ann='pw1', bob='pw2', boss='pw3', zed='pw4')
core.admin('groupadd g false', 'groupadd h false', 'groupadd bosses true',
           'useradd ann pw1 g', 'useradd bob pw2 g', 'useradd boss pw3 bosses', 'useradd zed pw4')

DONE, OTHER, PERMISSION, USER_EXISTS, NO_USER, USER_NAME, PASSWORD, WRONG, FIXED, HAS_FILES, \
    NO_GROUP, GROUP_EXISTS, GROUP_NAME, IN_USE, GROUP_FIXED, DEFAULT_GROUP, VALUE, TOO_MANY, \
    NOT_SAVED = range(19)
ADD, EDIT, PASSWD, RENAME, DELETE, GROUP_ADD, GROUP_EDIT, GROUP_DELETE, GROUP_RENAME = range(70, 79)

class Reader:
    def __init__(self, data):
        self.data, self.pos = data, 0
    def number(self, format):
        n = struct.calcsize('<' + format)
        self.pos += n
        return struct.unpack('<' + format, self.data[self.pos - n:self.pos])[0]
    def bool(self):
        return bool(self.number('B'))
    def string(self):
        n = self.number('H')
        self.pos += n
        return self.data[self.pos - n:self.pos].decode()
    def list(self, item):
        return [item() for _ in range(self.number('H'))]
    def end(self):
        assert self.pos == len(self.data), (self.pos, len(self.data))

def read_accounts(data):
    """can manage, own name, {user: fields}, {group: fields}"""
    r = Reader(data)
    def user():
        return r.string(), (r.bool(), r.bool(), sorted(r.list(r.string)), r.string(), r.string(),
                            r.string(), r.number('i'), r.number('i'))
    def group():
        return r.string(), (r.bool(), r.bool(), r.number('i'), r.number('i'))
    result = r.bool(), r.string(), dict(r.list(user)), dict(r.list(group))
    r.end()
    return result

def read_result(data):
    r = Reader(data)
    result = r.number('i'), r.number('h'), r.number('h'), r.string(), r.string()
    r.end()
    return result

def fields(groups='', default='', mail='', commit='', max=0):
    names = groups.split()
    return (struct.pack('<h', len(names)) + b''.join(map(string, names)) + string(default)
            + string(mail) + string(commit) + int32(max))

def accounts(messages):
    return [read_accounts(d) for op, d in messages if op == 61]

class Session(Gui):
    count = -5     # the number of a request can be any one
    def read(self, silence=.1):
        return Gui.read(self, silence)
    def list(self):
        self.last = accounts(self.send(gui_message(69), expect=61))[-1]
        return self.last
    def request(self, opcode, name, *values, result=DONE, shown=None):
        Session.count += 1
        r = self.send(gui_message(opcode, int32(Session.count), string(name), *values), expect=62)
        results = [read_result(d) for op, d in r if op == 62]
        kinds = [op for op, d in r if op in (19, 60, 61, 62)]
        # there can be lists before, of the changes of others
        while kinds and kinds[0] == 61:
            kinds.pop(0)
        what = '%d %s: %s' % (opcode, name, results[0][4] if results else '')
        check(what, len(results) == 1 and results[0][:4] == (Session.count, opcode, result, shown or name)
              and results[0][4] and kinds[0] == 62 and set(kinds) <= {61, 62}
              and (result != DONE or kinds[1:2] == [61]), (results, kinds))
        for a in accounts(r):
            self.last = a
        return self.last
    def closed(self):
        self.sock.settimeout(.1)
        try:
            while self.sock.recv(1 << 16):
                pass
            return True
        except socket.timeout:
            return False
        except OSError:
            return True

def gui(user):
    s = Session(core, user, 44)
    s.list()
    return s

def closed(what, *sessions):
    check(what, until(lambda: all(s.closed() for s in sessions), 8))

def new_list(session, condition, seconds=6):
    """a list that this session didn't ask for"""
    lists = []
    until(lambda: lists.extend(accounts(session.read(.2))) or any(map(condition, lists)), seconds, 0)
    return any(map(condition, lists))

def users_ini():
    with open(core.path('users.ini')) as f:
        return f.read()

print('-- lists')
admin, ann, boss = gui('admin'), gui('ann'), gui('boss')
can, own, users, groups = admin.last
check('list of an admin', can and own == 'admin' and sorted(users) == ['admin', 'ann', 'bob', 'boss', 'zed']
      and users['admin'][:2] == (True, True) and users['ann'] == (False, False, ['g'], 'g', '', '', 0, 0)
      and users['boss'][:2] == (True, False)
      and groups == {'mldonkey': (True, True, 1, 0), 'g': (False, False, 2, 0),
                     'h': (False, False, 0, 0), 'bosses': (True, False, 1, 0)}, admin.last)
check('list of another admin', boss.last[0] and boss.last[1] == 'boss' and boss.last[2:] == admin.last[2:])
check('list of a user', ann.last == (False, 'ann', {'ann': (False, False, ['g'], 'g', '', '', 0, 0)},
                                     {'g': (False, False, -1, -1)}), ann.last)
r = core.gui('admin').send(gui_message(69), gui_message(GROUP_ADD, int32(1), string('old'), b'\0'))
check('nothing for protocol 43', not any(op in (61, 62) for op, d in r)
      and 'old' not in core.admin('groups'), r)
r = Gui(core, '', 44, login=False).send(gui_message(69), gui_message(GROUP_ADD, int32(1), string('old'), b'\0'))
check('nothing before the login', [op for op, d in r if op != 0] == [], r)

# a GUI can send it with the login, before it knows if the password is good
def with_login(password):
    s = Gui(core, '', 44, login=False)
    r = s.send(gui_message(52, string(password), string('bob')), gui_message(64, b'\0'),
               gui_message(65), gui_message(69), expect=61 if password == 'pw2' else 47)
    return [op for op, d in r if op != 0]
r = with_login('bad')
check('only message 47 with a bad password', r == [47] and 'index out of bounds' not in core.log(), r)
r = with_login('pw2')
check('one list with a good one', r.count(61) == 1 and 47 not in r, r)

print('-- add')
admin.request(ADD, 'eve', string('pw "x" 5'), fields('g h', 'h', 'e@x', 'dir', 3))
check('new user', admin.last[2].get('eve') == (False, False, ['g', 'h'], 'h', 'e@x', 'dir', 3, 0), admin.last)
check('it is saved', 'eve' in users_ini() and '"pw' not in users_ini())
check('another admin gets the list', new_list(boss, lambda a: 'eve' in a[2]))
core.passwords['eve'] = 'pw "x" 5'
check('login of the new user', gui('eve').last[1] == 'eve')
P = string('pw')
admin.request(ADD, 'eve', P, fields(), result=USER_EXISTS)
check('the other password does not change', gui('eve').last[1] == 'eve')
for name in '', ' a', 'a ', 'a"b', "a'b", 'a\\b', 'a:b', 'a\nb', 'x' * 65:
    admin.request(ADD, name, P, fields(), result=USER_NAME)
admin.request(ADD, 'n1', string(''), fields(), result=PASSWORD)
admin.request(ADD, 'n1', string('a\tb'), fields(), result=PASSWORD)
admin.request(ADD, 'n1', P, fields('nothing'), result=NO_GROUP)
admin.request(ADD, 'n1', P, fields('g', 'h'), result=DEFAULT_GROUP)
admin.request(ADD, 'n1', P, fields(max=-1), result=VALUE)
admin.request(ADD, 'n1', P, fields(mail='a\r\nb'), result=VALUE)
ann.request(ADD, 'n1', P, fields(), result=PERMISSION)
check('nothing was added', 'n1' not in admin.list()[2])

print('-- edit')
admin.request(EDIT, 'eve', fields('g', 'g', 'other@x', '', 0))
check('all the fields', admin.last[2]['eve'] == (False, False, ['g'], 'g', 'other@x', '', 0, 0), admin.last)
admin.request(EDIT, 'nobody', fields(), result=NO_USER)
admin.request(EDIT, 'eve', fields('h', 'h', 'a\nb'), result=VALUE)
check('all or nothing', admin.list()[2]['eve'][2:5] == (['g'], 'g', 'other@x'), admin.last)
admin.request(EDIT, 'ann', fields('g h', '', '', 'sub/../dir'))
ann.request(EDIT, 'ann', fields('h g', '', 'ann@x', 'sub/../dir'))
check('a user changes their own mail', ann.last[2]['ann'][2:6] == (['g', 'h'], '', 'ann@x', 'sub/../dir'), ann.last)
for other in fields('g', '', 'no@x', 'sub/../dir'), fields('g h', 'g', 'no@x', 'sub/../dir'), \
             fields('g h', '', 'no@x', ''), fields('g h', '', 'no@x', 'sub/../dir', 5), \
             fields('g h mldonkey', '', 'no@x', 'sub/../dir'), fields('g h nothing', '', 'no@x', 'sub/../dir'):
    ann.request(EDIT, 'ann', other, result=PERMISSION)
r = core.telnet('ann', 'usergroupdel ann h', 'userdgroup ann g', 'userdgroup ann none', 'usercommit ann dir',
                'usermail ann ann@x')
check('neither with commands', r.count('You are not allowed to') == 4 and 'has new mail' in r, r)
check('and nothing else changed', ann.list()[2]['ann'][2:6] == (['g', 'h'], '', 'ann@x', 'sub/../dir'), ann.last)
admin.request(EDIT, 'ann', fields('g', '', 'ann@x', 'sub/dir'))
ann.list()
check('an admin changes them', ann.last[2]['ann'] == (False, False, ['g'], '', 'ann@x', 'sub/dir', 0, 0), ann.last)
ann.request(EDIT, 'bob', fields('g', 'g'), result=PERMISSION)
ann.request(EDIT, 'nobody', fields('g', 'g'), result=PERMISSION)

print('-- passwords')
ann2 = gui('ann')
ann.request(PASSWD, 'ann', string('bad'), string('new1'), result=WRONG)
ann.request(PASSWD, 'ann', string('pw1'), string(''), result=PASSWORD)
ann.request(PASSWD, 'bob', string('pw2'), string('new1'), result=PERMISSION)
check('nothing ended', not ann2.closed())
ann2 = gui('ann')
ann.request(PASSWD, 'ann', string('pw1'), string('new1'))
closed('the other sessions of the user end', ann2)
check('the session that changed it continues', ann.list()[1] == 'ann')
core.passwords['ann'] = 'new1'
ann2 = gui('ann')
boss.request(PASSWD, 'ann', string('ignored'), string('new2'))
closed('changed by an admin: all of them end', ann, ann2)
core.passwords['ann'] = 'new2'
ann = gui('ann')
boss.request(PASSWD, 'boss', string(''), string('x'), result=WRONG)
admin.request(PASSWD, 'admin', string(''), string('secret pass'))
core.passwords['admin'] = '"secret pass"'
check('the admin continues, with a new password', 'ann' in core.admin('users') and admin.list()[0])
core.passwords['admin'] = 'secret pass'
eve = gui('eve')
for i in range(5):
    eve.request(PASSWD, 'eve', string('bad%d' % i), string('x'), result=WRONG if i < 4 else TOO_MANY)
eve.request(PASSWD, 'eve', string('pw "x" 5'), string('x'), result=TOO_MANY)

print('-- downloads')
core.passwords['admin'] = '"secret pass"'
ids = {}
for i, name in enumerate(('one', 'two')):
    core.telnet('ann', 'dllink ed2k://|file|%s.bin|20000000|%s|/' % (name, ('%x' % (i + 1)) * 32))
    ids[name] = re.search(r'\[.*?(\d+)\s*\].*%s' % name, core.telnet('ann', 'vd')).group(1)
core.admin('chgrp g ' + ids['one'], 'chgrp g ' + ids['two'])
def saved_owner(name):
    with open(core.path('files.ini')) as f:
        for file in re.split(r'\n\s*\{', f.read()):
            if name + '.bin' in file:
                return tuple(re.search(r'file_%s = "?([^"\n]*)"?' % key, file).group(1).strip()
                             for key in ('owner', 'group'))
check('number of downloads', (admin.list()[2]['ann'][7], admin.last[3]['g'][3]) == (2, 2), admin.last)
admin.request(DELETE, 'ann', string(''), result=HAS_FILES)
admin.request(DELETE, 'ann', string('nobody'), result=VALUE)
admin.request(DELETE, 'ann', string('ann'), result=VALUE)

print('-- rename')
ann2 = gui('ann')
admin.request(RENAME, 'ann', string('anna maria'))
closed('the sessions of the user end', ann, ann2)
check('it has the same data', 'ann' not in admin.last[2] and admin.last[2]['anna maria'][2:]
      == (['g'], '', 'ann@x', 'sub/dir', 0, 2), admin.last)
check('saved with the new name', saved_owner('one') == ('anna maria', 'g')
      and 'user_name = ann\n' not in users_ini(), saved_owner('one'))
core.passwords['anna maria'] = 'new2'
anna = gui('anna maria')
check('login with the new name', anna.last[1] == 'anna maria')
admin.request(ADD, 'ann', P, fields())
check('another user with the old name has nothing', admin.last[2]['ann'][7] == 0
      and admin.last[2]['anna maria'][7] == 2)
admin.request(RENAME, 'anna maria', string('bob'), result=USER_EXISTS)
admin.request(RENAME, 'anna maria', string('a:b'), result=USER_NAME)
admin.request(RENAME, 'nobody', string('x'), result=NO_USER)
boss.request(RENAME, 'admin', string('x'), result=FIXED)
anna.request(RENAME, 'anna maria', string('x'), result=PERMISSION)
boss2 = gui('boss')
boss.request(RENAME, 'boss', string('chief'))
closed('own name: the other sessions end', boss2)
check('own name: this one continues', boss.list()[:2] == (True, 'chief'), boss.last)

print('-- groups')
admin.request(GROUP_ADD, 'k', b'\1')
check('new group', admin.last[3].get('k') == (True, False, 0, 0), admin.last)
admin.request(GROUP_ADD, 'k', b'\1', result=GROUP_EXISTS)
admin.request(GROUP_ADD, 'None', b'\0', result=GROUP_NAME)
admin.request(GROUP_ADD, 'a"b', b'\0', result=GROUP_NAME)
admin.request(GROUP_EDIT, 'k', b'\0')
check('it is not of admins', admin.last[3]['k'][0] is False)
admin.request(GROUP_EDIT, 'mldonkey', b'\0', result=GROUP_FIXED)
admin.request(GROUP_EDIT, 'nothing', b'\0', result=NO_GROUP)
admin.request(GROUP_RENAME, 'k', string('g'), result=GROUP_EXISTS)
admin.request(GROUP_RENAME, 'k', string('none'), result=GROUP_NAME)
admin.request(GROUP_RENAME, 'mldonkey', string('x'), result=GROUP_FIXED)
admin.request(GROUP_DELETE, 'k')
check('it is removed', 'k' not in admin.last[3])
admin.request(GROUP_DELETE, 'g', result=IN_USE)
admin.request(GROUP_DELETE, 'mldonkey', result=GROUP_FIXED)
admin.request(GROUP_DELETE, 'nothing', result=NO_GROUP)
anna.request(GROUP_ADD, 'k', b'\1', result=PERMISSION)
anna.request(GROUP_DELETE, 'h', result=PERMISSION)
admin.request(GROUP_RENAME, 'g', string('good people'))
check('members and downloads follow the name', admin.last[2]['bob'][2:4] == (['good people'], 'good people')
      and admin.last[3]['good people'][2:] == (3, 2) and saved_owner('one') == ('anna maria', 'good people'),
      (admin.last, saved_owner('one')))
check('a member gets the new name', new_list(anna, lambda a: 'good people' in a[3]))

print('-- upper and lower case')
admin.request(ADD, 'Éva', P, fields('BOSSES H', 'h'))
check('the groups have their name', admin.last[2]['Éva'][2:4] == (['bosses', 'h'], 'h'), admin.last)
for name in 'éva', 'ÉVA':
    admin.request(ADD, name, P, fields(), result=USER_EXISTS, shown='Éva')
admin.request(ADD, 'ADMIN', P, fields(), result=USER_EXISTS, shown='admin')
admin.request(GROUP_ADD, 'Bosses', b'\0', result=GROUP_EXISTS, shown='bosses')
admin.request(GROUP_ADD, 'MLDonkey', b'\0', result=GROUP_EXISTS, shown='mldonkey')
admin.request(GROUP_RENAME, 'h', string('BOSSES'), result=GROUP_EXISTS)
admin.request(GROUP_RENAME, 'H', string('Hh'), shown='h')
admin.request(GROUP_RENAME, 'hh', string('HH'), shown='Hh')
admin.request(RENAME, 'bob', string('ÉVA'), result=USER_EXISTS)
admin.request(RENAME, 'BOB', string('Bob'), shown='bob')
check('only the upper case changes', 'Bob' in admin.last[2] and 'bob' not in admin.last[2]
      and 'HH' in admin.last[3] and admin.last[2]['Éva'][3] == 'HH', admin.last)
admin.request(RENAME, 'bob', string('bob'), shown='Bob')
core.passwords['BOB'] = 'pw2'
upper = gui('BOB')
check('login in a GUI', upper.last[1] == 'bob', upper.last)
r = core.telnet('BOB', 'whoami')
check('login in telnet', 'bob\n' in r, r)
r = core.web('BOB', '/submit?q=whoami')
check('login in the web interface', ' 200 ' in r and 'bob' in r, r[:300])
upper.request(PASSWD, 'BoB', string('pw2'), string('pw2'), shown='bob')
admin.request(DELETE, 'Admin', string(''), result=FIXED, shown='admin')
r = core.admin('useradd EVE other', 'userdls EVE 7')
check('commands', admin.list()[2]['eve'][6] == 7 and 'EVE' not in admin.last[2], r)
for i in range(5):
    s = Gui(core, '', 44, login=False)
    s.send(gui_message(52, string('bad'), string('aNn' if i % 2 else 'ANN')), expect=47)
r = Gui(core, '', 44, login=False).send(gui_message(52, P, string('ann')), expect=47)
seconds = [struct.unpack('<i', d)[0] for op, d in r if op == 47]
check('failed logins count together', seconds and seconds[0] > 0, r)
admin.request(DELETE, 'éVA', string(''), shown='Éva')

print('-- changes of others')
admin.read()
core.admin('usermail bob bob@x')
check('a change in telnet', new_list(admin, lambda a: a[2]['bob'][4] == 'bob@x'))
admin.request(EDIT, 'chief', fields())
check('an admin is not an admin anymore', new_list(boss, lambda a: a[0] is False and list(a[2]) == ['chief']))
boss.request(GROUP_ADD, 'k', b'\1', result=PERMISSION)
bob = gui('bob')
admin.request(EDIT, 'bob', struct.pack('<h', 2) + string('mldonkey') + string('good people')
              + string('') + string('') + string('') + int32(0))
check('a user is an admin now', new_list(bob, lambda a: a[0] and 'anna maria' in a[2]))
admin.read()
core.telnet('bob', 'pause ' + ids['one'])
check('nothing without changes', not new_list(admin, lambda a: True, 3))

print('-- leave a group, and remove')
anna.request(EDIT, 'anna maria', fields('', '', 'ann@x', 'sub/dir'), result=PERMISSION)
admin.request(EDIT, 'anna maria', fields('', '', 'ann@x', 'sub/dir'))
anna.list()
check('the downloads have the default group', saved_owner('one') == ('anna maria', 'None')
      and anna.last[3] == {}, (saved_owner('one'), anna.last))
admin.request(DELETE, 'admin', string(''), result=FIXED)
bob.request(DELETE, 'admin', string(''), result=FIXED)
bob.request(DELETE, 'bob', string(''), result=FIXED)
anna.request(DELETE, 'bob', string(''), result=PERMISSION)
admin.request(DELETE, 'nobody', string(''), result=NO_USER)
admin.request(DELETE, 'anna maria', string('bob'))
closed('the sessions of the removed user end', anna)
check('the new owner has the downloads', 'anna maria' not in admin.last[2] and admin.last[2]['bob'][7] == 2
      and saved_owner('one')[0] == saved_owner('two')[0] == 'bob', (admin.last, saved_owner('one')))
admin.request(DELETE, 'zed', string(''))
log = core.log()
check('no passwords in the log', not any(p in log for p in ('pw "x" 5', 'new1', 'new2', 'secret pass')))

print('-- after a crash')
before = admin.list()[2:]
core.process.kill()
core.process.wait()
core.start()
core.passwords['admin'] = 'secret pass'
admin = gui('admin')
check('everything was saved', admin.last[2:] == before, (admin.last, before))
os.mkdir(core.path('users.ini.tmp'))
r = admin.send(gui_message(GROUP_ADD, int32(1), string('last'), b'\0'), expect=62)
r = [read_result(d)[2] for op, d in r if op == 62]
check('it says if it could not be saved', r == [NOT_SAVED], r)
os.rmdir(core.path('users.ini.tmp'))
core.passwords['admin'] = '"secret pass"'
core.stop()

print('-- an old configuration with User and user')
# the MD4 is the one of an empty password
user = '{ user_name = %s user_pass = "31D6CFE0D16AE931B73C59D7E0C089C0" user_groups = [%s;] user_default_group = %s }'
old = Core('old', files={'users.ini': {
    'groups': '[{ group_name = mldonkey group_admin = true };{ group_name = G group_admin = true };'
              '{ group_name = g group_admin = false }]',
    'users2': '[%s;%s;%s;]' % (user % ('admin', 'mldonkey', 'mldonkey'), user % ('User', 'G', 'G'),
                               user % ('user', 'g', 'g'))}}).start()
old.passwords.update(User='', user='', USER='')
core = old
admin = gui('admin')
check('both continue', sorted(admin.last[2]) == ['User', 'admin', 'user']
      and sorted(admin.last[3]) == ['G', 'g', 'mldonkey'], admin.last)
upper, lower = gui('User'), gui('user')
check('each one with its login', upper.last[:2] == (True, 'User') and lower.last[:2] == (False, 'user'),
      (upper.last, lower.last))
r = Gui(core, '', 44, login=False).send(gui_message(52, string(''), string('USER')), expect=47)
check('another form is refused', any(op == 47 for op, d in r), r)
lower.request(EDIT, 'user', fields('G', 'G'), result=PERMISSION)
lower.request(EDIT, 'user', fields('g', 'G'), result=PERMISSION)
admin.request(ADD, 'USER', P, fields(), result=USER_EXISTS)
admin.request(PASSWD, 'USER', string(''), string('x'), result=NO_USER)
r = core.admin('useradd USER x')
check('useradd', 'exactly' in r, r)
admin.request(RENAME, 'user', string('other'))
check('only that one', sorted(admin.last[2]) == ['User', 'admin', 'other'], admin.last)
core.stop()
finish()
