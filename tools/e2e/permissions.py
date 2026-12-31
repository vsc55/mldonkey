"""What each user can do with a download, in telnet, the web interface and the GUIs"""
import hashlib, os, re, socket, struct
from core import *

one_host()
core = Core('core', previewer='"/bin/true"', allow_local_network='false').start()
admin, telnet, web = core.admin, core.telnet, core.web
NOT_ALLOWED = 'You are not allowed'

core.passwords.update(owner='pw1', member='pw2', other='pw3', gone='pw4')
admin('groupadd g false', 'groupadd h false', 'useradd owner pw1 g', 'useradd member pw2 g',
      'useradd other pw3 h', 'useradd gone pw4 h')
r = telnet('owner', 'dllink ed2k://|file|file1.bin|20000000|%s|/' % ('0123456789abcdef' * 2), 'vd')
m = re.search(r'\[.*?(\d+)\s*\].*file1', r)
if not check('the owner starts a download', m, r):
    finish()
num = m.group(1)
N = int32(int(num))
details = lambda: admin('vd ' + num)

print('-- telnet')
for user, allowed in ('other', False), ('member', False), ('owner', True):
    r = telnet(user, 'rename %s by_%s' % (num, user))
    check('rename by %s' % user, ('by_' + user in details()) == allowed, r)
links = core.path('links.txt')
with open(links, 'w') as f:
    f.write('ed2k://|file|leak.bin|1000|%s|/\n' % ('a' * 32))
r = telnet('other', 'dllinks ' + links)
check('dllinks by other', 'leak' not in admin('vd'), r)
r = telnet('other', 'options', 'log', 'debug_dir /etc', 'save')
check('options, log, debug_dir, save by other', r.count(NOT_ALLOWED) == 4, r)
r = telnet('other', 'dllink ed2k://|server|192.0.2.9|4661|/', 'n 192.0.2.8')
servers = admin('vma')
check('servers by other', '192.0.2.9' not in servers and '192.0.2.8' not in servers, servers)
admin('n 192.0.2.7')
servers = admin('vma')
server = re.search(r'(\d+)[^\n]*192\.0\.2\.7', servers)
check('servers by admin', server, servers)
r = telnet('other', 'usercommit other ../../etc', 'usercommit other sub/dir')
with open(core.path('users.ini')) as f:
    text = f.read()
    check('usercommit', '../../etc' not in text and 'sub/dir' not in text and r.count('not allowed') == 2, r)
r = admin('options', 'stdout true')
check('the admin can use them', NOT_ALLOWED not in r, r[-300:])
temp = os.path.dirname(core.dir)
for command in 'diskinfo', 'sysinfo':
    r = telnet('other', command)
    check(command + ' by other: no paths', temp not in r and 'temp/downloading' in r and '%' in r, r)
    r = web('other', '/submit?q=' + command)
    check(command + ' by other in the web', temp not in r and 'temp/downloading' in r, r[-300:])
    r = admin(command)
    check(command + ' by admin', core.path('temp') in r or temp in r, r)
for command in 'priority 5', 'pause', 'resume', 'cancel', 'vd', 'verify_chunks':
    r = telnet('other', '%s %s' % (command, num))
    check(command + ' by other says why', 'not allowed' in r and 'done' not in r, r[-200:])
r = telnet('member', 'pause ' + num)
check('a member of the group is told the name', 'change download %s (by_owner)' % num in r, r)
s = socket.create_connection((core.ip, TELNET), 5)
s.sendall(b'auth gone pw4\n')
s.recv(1 << 16)
admin('userdel gone')
s.sendall(b'useradd gone pw4\nq\n')
read_all(s)
r = admin('users')
check('a deleted user can not come back', 'gone' not in r.split('users')[-1], r)

print('-- GUI, version 42')
gui = {user: core.gui(user, 42) for user in ('other', 'owner', 'admin')}
r = gui['other'].send(gui_message(56, N, string('gui_other')), expect=19)
check('RenameFile by other', 'gui_other' not in details() and 'not allowed' in console(r), r)
r = gui['owner'].send(gui_message(56, N, string('gui_owner')))
check('RenameFile by owner', 'gui_owner' in details(), r)
r = gui['other'].send(gui_message(13, N, string('gui_save')), expect=19)
check('SaveFile by other', 'gui_save' not in details() and 'not allowed' in console(r), r)
ONE = int32(1)
OPTION = struct.pack('<h', 1) + string('max_hard_upload_rate')
for name, message in (
        ('SetFilePriority', gui_message(51, N, int32(9))),
        ('VerifyAllChunks', gui_message(24, N)), ('Preview', gui_message(30, N)),
        ('ConnectAll', gui_message(20, N)), ('CleanOldServers', gui_message(2)),
        ('RemoveServer', gui_message(9, int32(int(server.group(1)) if server else 1))),
        ('SwitchDownload', gui_message(23, N, b'\0')), ('RemoveDownload', gui_message(11, N)),
        ('EnableNetwork', gui_message(40, ONE, b'\0')), ('GetFile_info', gui_message(37, N)),
        ('SaveOptions', gui_message(10, OPTION + string('77'))),
        ('DisconnectClient', gui_message(62, ONE)), ('AddClientFriend', gui_message(14, ONE)),
        ('RemoveAllFriends', gui_message(17))):
    r = gui['other'].send(message, expect=19)
    check(name + ' by other', 'not allowed' in console(r) and refusals(r) == [], r)
r = gui['owner'].send(gui_message(37, N), expect=52)
check('GetFile_info by owner', any(op == 52 for op, d in r) and 'not allowed' not in console(r), r)
r = gui['owner'].send(gui_message(23, N, b'\0'))
paused = admin('vd paused')
r += gui['owner'].send(gui_message(23, N, b'\1'))
resumed = admin('vd paused')
check('pause and resume by owner', 'gui_owner' in paused and 'gui_owner' not in resumed,
      (paused, resumed, r))
r = gui['owner'].send(gui_message(51, N, int32(9)), gui_message(24, N))
check('SetFilePriority, VerifyAllChunks by owner', 'not allowed' not in console(r), r)
r = gui['admin'].send(gui_message(10, OPTION + string('78')))
r = admin('voo max_hard_upload_rate')
check('SaveOptions by admin only', '= 78' in r, r)
check('the server is still there', '192.0.2.7' in admin('vma'))
for user, sees in ('other', False), ('owner', True), ('admin', True):
    r = [d for op, d in gui[user].send(gui_message(45)) if b'gui_owner' in d]
    check('GetDownloadFiles of ' + user, bool(r) == sees)

print('-- GUI, version 43: refusals')
other, boss, member = core.gui('other'), core.gui('admin'), core.gui('member')
MISSING = 999999
def refused(gui, message, *expected):
    r = gui.send(message, expect=60)
    kinds = [op for op, d in r if op in (19, 60)]
    check('refusal of %d: %s' % (expected[0], expected[-1]),
          refusals(r) == [expected] and kinds == [19, 60], (refusals(r), kinds, console(r)))
for opcode, fields, verb in (23, b'\0', 'change'), (11, b'', 'change'), (37, b'', 'see'), \
                            (51, int32(9), 'change'), (13, string('x'), 'change'):
    for n in int(num), MISSING:
        refused(other, gui_message(opcode, int32(n), fields), opcode, 1, n, '',
                NOT_ALLOWED + ' to %s download %d' % (verb, n))
refused(other, gui_message(40, ONE, b'\0'), 40, 1, 1, '', NOT_ALLOWED + ' to enable or disable networks')
refused(other, gui_message(9, int32(7)), 9, 1, 7, '', NOT_ALLOWED + ' to remove servers')
refused(other, gui_message(3), 3, 1, -1, '', NOT_ALLOWED + ' to kill MLDonkey')
refused(other, gui_message(17), 17, 1, -1, '', NOT_ALLOWED + ' to remove friends')
refused(other, gui_message(28, string('max_hard_upload_rate'), string('5')),
        28, 1, -1, 'max_hard_upload_rate', NOT_ALLOWED + ' to change options')
refused(boss, gui_message(23, int32(MISSING), b'\0'), 23, 0, MISSING, '',
        'There is no download %d' % MISSING)
refused(boss, gui_message(28, string('allow_shell_urls'), string('true')),
        28, 2, -1, 'allow_shell_urls', 'option allow_shell_urls can only be changed in '
        'downloads.ini, while the core is not running')
refused(member, gui_message(23, N, b'\0'), 23, 1, int(num), '',
        NOT_ALLOWED + ' to change download %s (gui_owner)' % num)
r = refusals(boss.send(gui_message(28, string('max_hard_upload_rate'), string('abc')), expect=60))
check('invalid value', len(r) == 1 and r[0][:4] == (28, 3, -1, 'max_hard_upload_rate'), r)
r = refusals(boss.send(gui_message(10, struct.pack('<h', 2) + string('allow_shell_urls') +
                                   string('true') + string('max_hard_upload_rate') + string('66')), expect=60))
check('the other options are saved', len(r) == 1 and r[0][:4] == (10, 2, -1, 'allow_shell_urls')
      and '= 66' in admin('voo max_hard_upload_rate'), r)
r = other.send(gui_message(29, string('pause ' + num)), expect=19)
check('no message 60 for a command', refusals(r) == [] and 'not allowed' in console(r), r)
r = boss.send(gui_message(51, N, int32(3)))
check('no message 60 when it is done', refusals(r) == [], r)
nobody = Gui(core, '', 43, login=False)
check('no message 60 before the login', refusals(nobody.send(gui_message(3))) == [])

print('-- web')
r = web('other', '/submit?q=rename+%s+web_other' % num)
check('rename by other', 'web_other' not in details(), r[-300:])
r = web('owner', '/submit?q=rename+%s+web_owner' % num)
check('rename by owner', 'web_owner' in details(), r[-300:])
r = web('other', '/submit?q=pause+' + num)
check('pause by other says why', 'not allowed' in r, r[-300:])
r = web('other', '/preview_upload?q=1')
check('preview_upload by other', '200 OK' not in r.split('\r\n')[0] or len(r) < 2000, r[:200])
r = gui['owner'].send(gui_message(11, N))
check('RemoveDownload by owner', 'web_owner' not in admin('vd'), r)

print('-- torrents')
with open(core.path('outside'), 'wb') as f:
    f.write(b'x' * 1000)
r = admin('startbt ' + torrent(core.path('t1.torrent'), '../../outside1'), 'vd')
check('name with ..', '../' not in r.split('loaded file')[-1] and 'outside1' in r, r)
r = admin('startbt ' + torrent(core.path('t2.torrent'), 'dir2', encoding='UTF-7',
                               files=[['+AC4ALgAv-+AC4ALgAv-escaped'], ['b']]), 'vd')
check('files with .. in UTF-7', 'dir2' not in r.split('startbt')[-1] or 'Invalid torrent' in r, r)
t3 = torrent(core.path('t3.torrent'), 'dir3', files=[['a', 'b'], ['c']])
r = admin('startbt ' + t3, 'vd')
check('normal torrent', 'dir3' in r, r)
r = telnet('other', 'startbt ' + t3)
check('torrent of the disk by other', 'loaded' not in r, r)
torrent(core.path('torrents/seeded/evil.torrent'), '../../outside')
r = admin('reshare_torrents', 'seeded_torrents')
check('seeding a file that is not shared', 'outside' not in r, r)
u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
u.bind(('0.0.0.0', 0))
u.settimeout(2)
for i, host in enumerate(('127.0.0.1', '127.0.0.2', '0.0.0.0')):
    admin('startbt ' + torrent(core.path('udp%d.torrent' % i), 'udp%d' % i,
                               'udp://%s:%d/announce' % (host, u.getsockname()[1]),
                               data=b'%d' % i * 1000))
    try:
        r = u.recvfrom(100)
    except socket.timeout:
        r = None
    check('UDP tracker in %s' % host, r is None, r)
core.stop()
finish()
