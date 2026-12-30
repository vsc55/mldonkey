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
else:
    print('     skipped: only for root')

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

finish()
