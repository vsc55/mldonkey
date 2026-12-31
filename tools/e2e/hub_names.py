"""Direct Connect: a hub whose name can't be resolved when the core starts stays in the list, and the core
connects to it when the name works"""
import subprocess
from core import *

# the /etc/hosts of this test is only seen by it
if not os.environ.get('E2E_MOUNTS'):
    os.environ['E2E_MOUNTS'] = '1'
    os.execvp('unshare', ['unshare', '-m', sys.executable, os.path.abspath(__file__)])
one_host()
HUBS = {'hub.example': 4111, 'other.example': 4112, '10.99.0.1': 4113}
core = Core('hubs', enable_donkey='false', enable_bittorrent='false', enable_directconnect='true', files={
    'servers.ini': {'known_servers': '[%s]' % '; '.join(
        '{ server_network = "Direct Connect" server_name = "name of %s" server_addr = "%s" server_info = "" '
        'server_port = %d server_autoconnect = false }' % (h, h, p) for h, p in HUBS.items())}})
hosts = core.path('hosts')
with open(hosts, 'w') as f:
    f.write('127.0.0.1 localhost\n')
subprocess.run(['mount', '--bind', hosts, '/etc/hosts'], check=True)

def saved():
    with open(core.path('servers.ini')) as f:
        text = f.read()
    return sorted(re.findall(r'server_addr = "?([\w.]+)', text))

for start in 'first', 'second':
    core.start()
    found = core.admin('vma')
    check('%s start: it has all the hubs' % start, all('name of ' + h in found for h in HUBS), found)
    core.admin('save')
    check('and they are saved', saved() == sorted(HUBS), saved())
    if start == 'first':
        core.stop()

with open(hosts, 'a') as f:
    f.write('%s hub.example\n' % OTHER_IP)
ip('addr', 'add', OTHER_IP + '/32', 'dev', 'lo')
hub = socket.create_server((OTHER_IP, HUBS['hub.example']))
hub.settimeout(20)
line = [l for l in core.admin('vma').splitlines() if 'name of hub.example' in l]
number = re.search(r'\[\D*(\d+) *\]', line[0]).group(1) if line else '0'
core.admin('c ' + number)
try:
    hub.accept()
    connected = True
except socket.timeout:
    connected = False
check('it connects when the name works', connected, core.log()[-1000:])
core.admin('save')
check('all of them are still there', saved() == sorted(HUBS), saved())
core.stop()
finish()
