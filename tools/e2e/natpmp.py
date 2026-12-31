"""The ports that the core opens in a router with NAT-PMP, that only gives them for a few seconds"""
import os, re, socket, struct, subprocess, sys, time
from core import *

LIFETIME = 6

def router():
    """log each request: seconds, opcode (0 address, 1 UDP, 2 TCP), ports and lifetime"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((OTHER_IP, 5351))
    print('ready', flush=True)
    refused = set()
    while True:
        data, address = s.recvfrom(100)
        opcode = data[1]
        head = struct.pack('>BBHI', 0, 128 + opcode, 0, int(time.monotonic()))
        if opcode == 0:
            print('%.1f 0' % time.monotonic(), flush=True)
            s.sendto(head + socket.inet_aton('192.0.2.1'), address)
            continue
        private, public, lifetime = struct.unpack('>4xHHI', data)
        print('%.1f %d %d %d %d' % (time.monotonic(), opcode, private, public, lifetime), flush=True)
        given = public
        # another port, or no answer to the first request
        if private == 4012 and lifetime:
            given = 5555
        if private == 4013 and private not in refused:
            refused.add(private)
            continue
        s.sendto(head + struct.pack('>HHI', private, given, lifetime and LIFETIME), address)

if sys.argv[1:] == ['router']:
    router()

inside, other_host = two_hosts()
ip('route', 'add', 'default', 'via', OTHER_IP)
# the core only needs to know its router: do not wait for the answers of anybody else
for half in '0.0.0.0/1', '128.0.0.0/1':
    ip('route', 'add', 'unreachable', half)
log = os.path.join(os.environ['E2E_DIR'], 'router.txt')
process = subprocess.Popen(inside + [sys.executable, os.path.abspath(__file__), 'router'],
                           stdout=open(log, 'w'))
# a port that finds no router waits for half an hour before trying again
if not until(lambda: os.path.getsize(log), 20, .1):
    sys.exit('the router did not start')
core = Core('core', upnp_port_forwarding='true', clear_upnp_port_at_exit='true',
            files={'donkey.ini': {'port': '4662'},
                   'bittorrent.ini': {'client_port': '6882', 'tracker_port': '6881',
                                      'enable_dht': 'false'}}).start()
core.admin('debug_upnp add 4012 4012 0 x', 'debug_upnp add 4013 4013 0 x')

def requests():
    with open(log) as f:
        lines = [l.split() for l in f.read().splitlines()]
    return [(float(l[0]), *map(int, l[1:])) for l in lines if len(l) == 5]
def times(opcode, port):
    return [r[0] for r in requests() if r[1:3] == (opcode, port) and r[4]]
TCP, UDP = 2, 1
wanted = {(TCP, 4662), (UDP, 4666), (TCP, 6882), (TCP, 6881)}
start = time.monotonic()
until(lambda: all(len(times(*w)) >= 5 for w in wanted), 60)
print('     %d s' % (time.monotonic() - start))
for opcode, port in sorted(wanted):
    t = times(opcode, port)
    pauses = [b - a for a, b in zip(t, t[1:])]
    # the last ones: while it starts, the search of routers with UPnP takes some seconds
    check('port %d %s: open, and renewed in time' % (port, 'TCP' if opcode == TCP else 'UDP'),
          len(t) >= 5 and max(pauses[-2:]) < LIFETIME and min(pauses) > 1.5, t)
check('the same port is asked for', all(r[2] == r[3] for r in requests() if r[4]), requests())
check('another port is given back', (UDP, 4012, 0, 0) in [r[1:] for r in requests()], requests())
check('a lost request is sent again', len(times(UDP, 4013)) >= 2, requests())
maps = core.admin('debug_upnp show')
status = {int(p): s for p, s in re.findall(r'intPort:(\d+).*?natpmpStatus:"([^"]*)"', maps)}
check('the core says it', all(status.get(p) == 'MAPPED' for o, p in wanted)
      and status.get(4012) == 'ERROR', maps)
before = len(requests())
core.stop()
closed = {r[1:3] for r in requests()[before:] if r[4] == 0}
check('they are closed at the end', wanted <= closed, requests()[before:])
process.kill()
other_host.stdin.close()
finish()
