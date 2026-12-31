"""Overnet and Kademlia: their ports, and their options in the interfaces."""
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

SENT = [n + '-' + o for n in ('Overnet', 'Kademlia') for o in ('port', 'search_keyword', 'update_nodes')] + [
    'Overnet-protocol_connect_version', 'Overnet-protocol_connectreply_version']
HIDDEN = [n + '-' + o for n in ('Overnet', 'Kademlia') for o in ('md4', 'store_size', 'republish')]
RESTART = [n for n in SENT if 'port' in n or 'version' in n]

def strings(data, count, pos=0):
    result = []
    for _ in range(count):
        n = struct.unpack('<H', data[pos:pos + 2])[0]
        result.append(data[pos + 2:pos + 2 + n].decode())
        pos += 2 + n
    return result

def values(messages):
    """name and value of the options in the messages 1"""
    result = {}
    for op, d in messages:
        if op == 1:
            s = strings(d, 2 * struct.unpack('<H', d[:2])[0], 2)
            result.update(zip(s[::2], s[1::2]))
    return result

def login(user, version):
    gui = Gui(core, user, version, login=False)
    return gui, gui.send(gui_message(52, string(core.passwords[user]), string(user)), expect=5 if user == 'admin' else None)

def names(options):
    return sorted(n[5:] for n in options if re.match('ED2K-(Overnet|Kademlia)', n))

core = Core('options', files={'donkey.ini': {
    'Overnet': '{\n port = %d\n md4 = "%s"\n}' % (OVERNET, 'A' * 32), 'Kademlia': '{\n port = %d\n}' % KADEMLIA}},
    enable_overnet='true', enable_kademlia='true').start()
core.admin('useradd bob secret')
core.passwords['bob'] = 'secret'
for version in 42, 44:
    gui, messages = login('admin', version)
    shown = {o[2]: o for o in (strings(d, 7) for op, d in messages if op == 38)}
    current = values(messages)
    check('GUI %d: message 38 has the options' % version, names(shown) == sorted(SENT), names(shown))
    check('GUI %d: message 1 has the options' % version, names(current) == sorted(SENT), names(current))
    check('GUI %d: no list of peers' % version, not [n for n in [*shown, *current] if 'cache' in n], shown)
    o = shown.get('ED2K-Overnet-port', ())
    check('GUI %d: network, description, name, type and value' % version,
          (*o[:4], *o[5:6]) == ('Donkey', 'Overnet port', 'ED2K-Overnet-port', 'Int', str(OVERNET)), o)
    o = shown.get('ED2K-Kademlia-update_nodes', ())
    check('GUI %d: the same for Kademlia' % version, (*o[:4], *o[5:7]) ==
          ('Donkey', 'Kademlia update_nodes', 'ED2K-Kademlia-update_nodes', 'Bool', 'true', 'true'), o)
    if version == 42:
        gui.sock.close()
other, messages = login('bob', 44)
check('a user does not get them', messages and not names(values(messages)) and
      not [d for op, d in messages if op == 38], messages)

def changed(what, name, value, messages):
    got = values(messages)
    check('%s: message 1 with the new value' % what, got.get('ED2K-' + name) == value, got)
    check('%s: the console has it' % what, 'ED2K-%s = %s\n' % (name, value) in
          core.admin('voo ED2K-' + name).replace('\r', '').replace('$b', '').replace('$n', ''), core.admin('voo ED2K-' + name))

changed('a GUI sets it', 'Overnet-search_keyword', 'false',
        gui.send(gui_message(28, string('ED2K-Overnet-search_keyword'), string('false')), expect=1))
answer = core.admin('set ED2K-Kademlia-update_nodes false')
check('set: says it', 'option ED2K-Kademlia-update_nodes value changed' in answer, answer)
changed('set', 'Kademlia-update_nodes', 'false', gui.read())
core.web('admin', '/submit?setoption=q&option=ED2K-Overnet-protocol_connect_version&value=1045')
changed('the web interface sets it', 'Overnet-protocol_connect_version', '1045', gui.read())
core.admin('set ED2K-Kademlia-port %d' % (KADEMLIA + 1))
changed('the port of Kademlia', 'Kademlia-port', str(KADEMLIA + 1), gui.read())
check('the others do not change', core.admin('voo ED2K-Overnet-port').count(str(OVERNET)) == 1
      and 'true' in core.admin('voo ED2K-Kademlia-search_keyword'), core.admin('voo ED2K-*'))
core.admin('set ED2K-Overnet-port 70000')
port = values(gui.read()).get('ED2K-Overnet-port', '')
core.admin('set ED2K-Kademlia-port 70000')
kad_port = values(gui.read()).get('ED2K-Kademlia-port', '')
check('a number that is not a port is changed for one', port.isdigit() and 1024 < int(port) < 65536
      and kad_port.isdigit() and 1024 < int(kad_port) < 65536, (port, kad_port))
refused = refusals(gui.send(gui_message(28, string('ED2K-Kademlia-port'), string('abc'))))
check('a text is refused', len(refused) == 1 and refused[0][3] == 'ED2K-Kademlia-port', refused)
for name in HIDDEN:
    answer = core.admin('set ED2K-%s 1' % name)
    check('%s does not exist for the interfaces' % name, 'does not exist' in answer, answer)
refused = refusals(gui.send(gui_message(28, string('ED2K-Overnet-md4'), string('B' * 32))))
check('GUI: neither md4', len(refused) == 1 and 'There is no option' in refused[0][4], refused)

page = core.web('admin', '/submit?q=voo+ED2K-*').split('<tr')
rows = {n: r for r in page for n in SENT + HIDDEN if 'name=option value=ED2K-%s>' % n in r}
check('web: the options', sorted(rows) == sorted(SENT), sorted(rows))
check('web: the ones that need a restart', sorted(n for n in rows if '>restart' in rows[n]) == sorted(RESTART),
      [n for n in rows if '>restart' in rows[n]])

core.admin('set ED2K-Overnet-port %d' % OVERNET, 'set ED2K-Kademlia-port %d' % (KADEMLIA + 1))
open_ports('the ports in use do not change', *overnet, *kademlia)
core.stop()
KADEMLIA += 1
core.start()
open_ports('after the restart', *overnet, 'udp %d' % KADEMLIA)
options = core.admin('voo ED2K-*')
check('the values are saved', re.search('Overnet-search_keyword.*false', options)
      and re.search('Kademlia-update_nodes.*false', options) and re.search('connect_version.*1045', options), options)
with open(core.path('donkey.ini')) as f:
    saved = f.read()
check('md4 does not change, and is saved', 'A' * 32 in saved, saved[-1500:])
core.stop()
OVERNET = 6333
core.start('--ED2K-Overnet-port', '6333')
open_ports('the port in the command line', 'tcp 6333', 'udp 6333', 'udp %d' % KADEMLIA)
core.stop()
finish()
