"""How the core starts, and what it does with a full disk"""
import glob, os, pwd, subprocess, sys
from core import *

# the file systems of this test are only seen by it
if not os.environ.get('E2E_MOUNTS'):
    os.environ['E2E_MOUNTS'] = '1'
    os.execvp('unshare', ['unshare', '-m', sys.executable, os.path.abspath(__file__)])
one_host()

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
