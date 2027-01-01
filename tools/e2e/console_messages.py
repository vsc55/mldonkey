"""The messages of the console: each user only gets the ones about what they can see"""
import hashlib, os, re, subprocess, time
from core import *

inside, other_host = two_hosts()
SIZE = 9000000
def core(name, ip, inside=(), **options):
    return Core(name, ip, inside, client_ip='"%s"' % ip, force_client_ip='true', allowed_ips='["%s";]' % IP,
                files={'donkey.ini': {'port': '4662', 'update_server_list_server': 'false'}}, **options)
seller = core('from', IP)
# its temporary directory is a small disk. The core says that it is full when it starts, and again to
# the GUIs that connect later
# these two options only turn off the mails
buyer = core('to', OTHER_IP, inside, hdd_temp_minfree='100000000', enable_bittorrent='false',
             smtp_server='""', hdd_send_warning_interval='0')
temp = buyer.path('temp')
os.makedirs(temp, exist_ok=True)
subprocess.run(['mount', '-t', 'tmpfs', '-o', 'size=4m', 'tmpfs', temp], check=True)
with open(seller.path('incoming/files/secret.bin'), 'wb') as f:
    f.write(os.urandom(SIZE))
seller.start()
buyer.start()
buyer.passwords.update(owner='pw1', other='pw2')
buyer.admin('groupadd g false', 'groupadd h false', 'useradd owner pw1 g', 'useradd other pw2 h')
def connect():
    guis = {user: buyer.gui(user) for user in ('admin', 'owner', 'other')}
    return guis, {user: console(gui.first) for user, gui in guis.items()}
guis, texts = connect()
def read(text, *users):
    """if these users have got it"""
    for user, gui in guis.items():
        texts[user] += console(gui.read(.1))
    return all(text in texts[user] for user in users)

check('the disk is full, for everybody', until(lambda: read('queues all downloads', *guis), 10), texts)
check('the admin sees the directory', re.search(r'\nWARNING: \S*temp is full, MLDonkey queues', texts['admin']), texts)
check('it is in the log', re.search(r'WARNING: Directory \S*temp is full, MLDonkey queues', buyer.log()), buyer.log()[-800:])
for user in 'owner', 'other':
    check('%s does not' % user, '\nWARNING: the disk is full, MLDonkey queues' in texts[user] and
          'temp' not in texts[user], texts[user])

check('only the admin is told that admin has no password', ['empty password' in texts[user] for user in guis] ==
      [True, False, False] and 'empty password' not in buyer.telnet('other', 'q'), texts)

# the core does not look at the disk any more: an error when it writes
buyer.admin('set hdd_temp_minfree 50', 'set hdd_coredir_minfree 20')
buyer.stop()
buyer.start()
guis, texts = connect()
out = subprocess.run([MLD_HASH, '-hash', 'ed2k', seller.path('incoming/files/secret.bin')],
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
until(lambda: 'New shared file' in seller.log(), 30)
buyer.telnet('owner', 'dllink ed2k://|file|secret.bin|%d|%s|/|sources,%s:4662|/' % (
    SIZE, re.findall('[0-9A-Fa-f]{32}', out)[-1], IP))
ok = until(lambda: read('File secret.bin paused, exception', 'admin', 'owner'), 60)
check('the download stops, and its owner and the admin know it', ok, (texts, buyer.admin('vd'), buyer.log()[-1500:]))
read('', 'other')
check('the other user does not', 'secret' not in texts['other'] and 'Disk full' not in texts['other'], texts['other'])

NOT_ALLOWED = 'You are not allowed'
check('message_log is only for the admins', NOT_ALLOWED in buyer.telnet('other', 'message_log') and
      'logged messages' in buyer.admin('message_log'), buyer.telnet('other', 'message_log'))
check('and the private messages of Direct Connect', NOT_ALLOWED in buyer.telnet('other', 'dcmsglog 20 somebody') and
      NOT_ALLOWED not in buyer.admin('dcmsglog 20 somebody'), buyer.telnet('other', 'dcmsglog 20 somebody'))
buyer.stop()
seller.stop()
finish()
