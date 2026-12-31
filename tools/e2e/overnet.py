"""Overnet and Kademlia: their ports."""
from core import *

one_host()
OVERNET, KADEMLIA = 6111, 6222

def ports():
    """the ones of the two networks that are open"""
    result = set()
    for proto in 'tcp', 'udp':
        with open('/proc/net/' + proto) as f:
            for line in f.readlines()[1:]:
                port, state = int(line.split()[1].split(':')[1], 16), line.split()[3]
                if port in (OVERNET, KADEMLIA) and (proto == 'udp' or state == '0A'):
                    result.add('%s %d' % (proto, port))
    return result

def open_ports(what, *expected):
    check('%s: %s' % (what, ', '.join(expected) or 'no port'),
          until(lambda: ports() == set(expected), 5, .1), ports())

overnet = ['tcp %d' % OVERNET, 'udp %d' % OVERNET]
kademlia = ['udp %d' % KADEMLIA]

core = Core('ports', files={'donkey.ini': {
    'Overnet': '{\n port = %d\n}' % OVERNET, 'Kademlia': '{\n port = %d\n}' % KADEMLIA}}).start()
open_ports('both networks are off')
for n in 'first', 'second':
    core.admin('set enable_overnet true')
    open_ports('Overnet on, %s time' % n, *overnet)
    core.admin('set enable_overnet false')
    open_ports('Overnet off, %s time' % n)
core.admin('set enable_kademlia true')
open_ports('Kademlia on', *kademlia)
core.admin('set enable_overnet true')
open_ports('both on', *overnet, *kademlia)
core.stop()
core.start()
open_ports('both on when the core starts', *overnet, *kademlia)
core.admin('set enable_overnet false')
open_ports('Overnet off after a start with it', *kademlia)
core.admin('set enable_overnet true')
core.admin('set enable_donkey false')
open_ports('eDonkey off')
core.stop()
finish()
