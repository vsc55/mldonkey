"""FileTP: downloads by FTP from vsftpd, and by SSH from OpenSSH with get_range:
whole, continued after the core dies, and of files that are not there"""
import re, shutil, subprocess, sys
from core import *

for program in 'vsftpd', 'sshd', 'ssh', 'ssh-keygen':
    if not shutil.which(program):
        sys.exit('%s is needed (packages vsftpd, openssh-server and openssh-client)' % program)
GET_RANGE = os.path.join(os.path.dirname(EXE), 'get_range')
if not os.access(GET_RANGE, os.X_OK):
    sys.exit('%s not found: run make utils first' % GET_RANGE)
if os.geteuid() != 0:
    sys.exit('run it as root: the servers need it')
one_host()

core = Core('core', enable_donkey='false', enable_bittorrent='false', verbosity='"net ft"')
top = os.path.dirname(core.dir)
for d in (top, os.environ.get('E2E_DIR') or top):
    os.chmod(d, 0o755)
share = os.path.join(top, 'share')
SIZES = {'top.bin': 5000, 'pub/small.bin': 100, 'pub/some dir/it\'s a file.bin': 70000,
         'pub/big.bin': 40000000}
data = {}
for proto in 'ftp', 'ssh':
    os.makedirs('%s/%s/pub/some dir' % (share, proto), 0o755)
    for name, size in SIZES.items():
        # the name of the file has the protocol: both arrive in the same directory
        name = os.path.join(proto, os.path.dirname(name), proto + '-' + os.path.basename(name))
        data[name] = os.urandom(size)
        with open(os.path.join(share, name), 'wb') as f:
            f.write(data[name])
empty = os.path.join(top, 'empty')
os.mkdir(empty)

with open(top + '/vsftpd.conf', 'w') as f:
    f.write('''listen=YES
background=NO
anonymous_enable=YES
no_anon_password=NO
anon_root=%s
secure_chroot_dir=%s
xferlog_enable=YES
log_ftp_protocol=YES
vsftpd_log_file=%s/vsftpd.log
xferlog_std_format=NO
seccomp_sandbox=NO
''' % (share, empty, top))
ftpd = subprocess.Popen(['vsftpd', top + '/vsftpd.conf'])

for name in 'host', 'user':
    subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', '%s/%s_key' % (top, name)], check=True)
with open(top + '/sshd_config', 'w') as f:
    f.write('''Port 2222
ListenAddress 127.0.0.1
HostKey %s/host_key
PidFile %s/sshd.pid
AuthorizedKeysFile %s/user_key.pub
StrictModes no
PermitRootLogin yes
PasswordAuthentication no
UsePAM no
''' % (top, top, top))
os.makedirs('/run/sshd', exist_ok=True)
sshd = subprocess.Popen([shutil.which('sshd'), '-D', '-e', '-f', top + '/sshd_config'],
                        stderr=open(top + '/sshd.log', 'w'))
shell = ['ssh', '-p', '2222', '-i', top + '/user_key', '-o', 'StrictHostKeyChecking=no',
         '-o', 'UserKnownHostsFile=' + top + '/known_hosts', '-o', 'LogLevel=ERROR', 'root@127.0.0.1']
with open(core.path('fileTP.ini'), 'w') as f:
    f.write('get_range = "%s"\nremote_shells = [("sshtest", [%s])]\n' %
            (GET_RANGE, ';'.join('"%s"' % s for s in shell)))
core.start()

URLS = {'ftp': 'ftp://127.0.0.1/', 'ssh': 'ssh://sshtest/..' + share + '/'}
small = [n for n in data if 'big' not in n]
big = [n for n in data if 'big' in n]

def arrived(name):
    try:
        with open(core.path('incoming/files/' + os.path.basename(name)), 'rb') as f:
            return f.read() == data[name]
    except OSError:
        return False

def download(url):
    out = core.admin('dllink ' + url.replace(' ', '%20'))
    if 'started' not in out:
        check('dllink ' + url, False, out[-200:])

def server_log(name):
    with open('%s/%s.log' % (top, name)) as f:
        return f.read()

def percent(name):
    m = re.search(re.escape(os.path.basename(name)) + r'\s+([\d.]+)', core.admin('vd'))
    return float(m.group(1)) if m else 0

for name in small:
    download(URLS[name[:3]] + name)
# vsftpd takes the user ftp as another name of anonymous, and no other one
with open(share + '/user.bin', 'wb') as f:
    f.write(b'user' * 1000)
data['user.bin'] = b'user' * 1000
download('ftp://ftp:secret@127.0.0.1/user.bin')
download('ftp://someone:secret@127.0.0.1/refused.bin')
download(URLS['ftp'] + 'missing-ftp.bin')
download(URLS['ssh'] + 'missing-ssh.bin')
until(lambda: all(map(arrived, small)) and arrived('user.bin'), 60)
for name in small + ['user.bin']:
    check(name, arrived(name), core.admin('vd')[-600:])
check('the user of the URL is sent', '"USER ftp"' in server_log('vsftpd'))
until(lambda: core.log().count('Pausing file') == 3, 30)
for name in 'refused.bin', 'missing-ftp.bin', 'missing-ssh.bin':
    check(name + ' is paused', re.search('Pausing file.*' + name, core.log()), core.log()[-600:])

totals = core.totals()
check('the total has what was received', totals.get('FileTP') == totals.get(None) ==
      (0, sum(len(data[n]) for n in small + ['user.bin'])), totals)

# the big ones: the core dies in the middle, and continues with them
for name in big:
    core.admin('set max_hard_download_rate 4000')
    download(URLS[name[:3]] + name)
    until(lambda: percent(name) > 20, 30)
    core.admin('save')
    before = percent(name)
    core.process.kill()
    core.process.wait()
    core.start()
    core.admin('set max_hard_download_rate 0')
    after = percent(name)
    check('%s: the core starts with what it had' % name, 20 <= after < 100, (before, after))
    until(lambda: arrived(name), 30)
    check(name, arrived(name), core.admin('vd')[-600:])
rest = [int(n) for n in re.findall(r'"REST (\d+)"', server_log('vsftpd'))]
check('FTP asks only for the rest', max(rest) > 0.2 * len(data[big[0]]), rest)
core.stop()
for server in ftpd, sshd:
    server.terminate()
finish()
