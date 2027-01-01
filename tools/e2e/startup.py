"""How the core starts, and what it does with a full disk"""
import glob, os, pwd, subprocess, sys
from core import *

# the file systems of this test are only seen by it
if not os.environ.get('E2E_MOUNTS'):
    os.environ['E2E_MOUNTS'] = '1'
    os.execvp('unshare', ['unshare', '-m', sys.executable, os.path.abspath(__file__)])
one_host()

print('--- run_as_user')
with open('/proc/self/uid_map') as f:
    real_root = os.geteuid() == 0 and int(f.read().split()[2]) > 65534
if real_root:
    core = Core('user', run_as_user='"nobody"')
    # the other user has to get to its directory
    for d in os.path.dirname(os.path.dirname(core.dir)), os.path.dirname(core.dir):
        os.chmod(d, 0o755)
    uid = pwd.getpwnam('nobody').pw_uid
    core.start()
    core.admin('save')
    core.stop()
    log = core.log()
    check('it runs as that user', 'now running as user nobody' in log, log[-600:])
    backups = glob.glob(core.path('old_config/backup-*'))
    check('there is a backup of the options', backups, os.listdir(core.path('old_config')))
    check('without errors', 'skip' not in log and 'xception' not in log, log[-1500:])
    others = [f for top, dirs, files in os.walk(core.dir) for f in
              [os.path.join(top, n) for n in dirs + files] if os.lstat(f).st_uid != uid]
    # made by this test, inside of a directory that the user can write
    check('everything belongs to it', not [f for f in others if
          not f.endswith(('/log.txt', '/incoming/files'))], others)

    print('--- run_as_useruid, with a number that no user has')
    def groups(name, **options):
        # as if root had more groups
        core = Core(name, inside=['setpriv', '--groups', '0,4,27'], run_as_useruid='54321', **options)
        os.chmod(os.path.dirname(core.dir), 0o755)
        core.start()
        # its ports are open before it changes the user: it only answers after that
        core.admin('save')
        with open('/proc/%d/status' % core.process.pid) as f:
            found = dict(l.rstrip().split(':', 1) for l in f)
        core.stop()
        check('%s: it can write its files' % name, 'xception' not in core.log(), core.log()[-1000:])
        return [found[n].split() for n in ('Uid', 'Gid', 'Groups')]
    found = groups('number')
    check('without the groups of root', found == [['54321'] * 4, ['54321'] * 4, ['54321']], found)
    found = groups('number_and_group', run_as_groupgid='100')
    check('with the group of the options', found == [['54321'] * 4, ['100'] * 4, ['100']], found)
else:
    print('     skipped: only for root')

print('--- Gnutella and Gnutella2 in a new installation')
core = Core('networks').start()
networks = dict(re.findall(r'\d+ +(Gnutella|G2) +(\w+)', core.admin('networks')))
if networks:
    check('they are off', set(networks.values()) == {'Disabled'}, networks)
    check('without open ports', not [p for p in (6346, 6347) if socket.socket().connect_ex(('127.0.0.1', p)) == 0])
    core.admin('set enable_gnutella true', 'set enable_gnutella2 true')
    def on():
        return [n for n, state in re.findall(r'\d+ +(Gnutella|G2) +(\w+)', core.admin('networks')) if state == 'Enabled']
    check('the user can turn them on', until(lambda: len(on()) == len(networks), 10), on())
else:
    print('     skipped: this core was built without them')
core.stop()

print('--- mlnet.pid of another start')
# as in a container, where the core always has the same number
core = Core('pid', inside=['sh', '-c', 'echo $$ > mlnet.pid; exec "$@"', 'sh']).start()
check('it starts with its own number in the file',
      until(lambda: 'Core started' in core.log(), 10), core.log()[-600:])
core.stop()
core = Core('running')
with open(core.path('mlnet.pid'), 'w') as f:
    f.write('%d\n' % os.getpid())
p = subprocess.run([EXE, '-stdout'], env=dict(os.environ, MLDONKEY_DIR=core.dir), cwd=core.dir,
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
check('it does not start with the number of another process', p.returncode == 2,
      (p.returncode, p.stdout[-300:]))

print('--- options that are not in downloads.ini')
core = Core('defaults', files={'donkey.ini': {'port': '4662'}})
with open(core.path('downloads.ini'), 'w') as f:
    f.write('verbosity = "connect"\n')
core.start()
answer = core.admin('set verbosity connect')
check('without allowed_ips, this host can connect', 'elcome' in answer, answer)
clients = [socket.create_connection(('127.0.0.1', 4662), 5) for _ in range(5)]
accepted = lambda: core.log().count(' accepted: (')
check('several eDonkey connections', until(lambda: accepted() == 5, 5),
      re.findall('incoming connection.*', core.log()))
for c in clients:
    c.close()
core.stop()

print('--- full disk')
core = Core('full', create_file_sparse='true')
temp = core.path('temp')
os.mkdir(temp)
subprocess.run(['mount', '-t', 'tmpfs', '-o', 'size=2m', 'tmpfs', temp], check=True)
core.start()
def link(name, size, n):
    return 'dllink ed2k://|file|%s|%d|%s|/' % (name, size, '%032X' % n)
def refused(answer):
    return "can't create a file of" in answer and 'No space left' in answer
check('a sparse file bigger than the disk',
      not refused(core.admin(link('sparse.bin', 5000000, 1))) and 'sparse.bin' in core.admin('vd'))
core.admin('set create_file_sparse false')
answer = core.admin(link('big.bin', 5000000, 2))
check('not sparse: refused, with the reason', refused(answer), answer)
check('not sparse: one that fits', not refused(core.admin(link('small.bin', 100000, 3)))
      and 'small.bin' in core.admin('vd'))
core.admin('set create_file_sparse true')
with open(temp + '/fill', 'wb', 0) as f:
    try:
        while f.write(b'x' * 4096):
            pass
    except OSError:
        pass
answer = core.admin(link('more.bin', 5000000, 4))
check('full disk: refused, with the reason', refused(answer), answer)
vd = core.admin('vd')
check('only the other two are there', 'sparse.bin' in vd and 'small.bin' in vd
      and 'big.bin' not in vd and 'more.bin' not in vd, vd)
check('no files of the refused ones', len(os.listdir(temp)) == 3, os.listdir(temp))
os.remove(temp + '/fill')
core.stop()
finish()
