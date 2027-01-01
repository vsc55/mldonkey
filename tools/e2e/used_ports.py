"""The ports that are in use: when an option changes, a network is turned on, or the core starts.
And the random ports of a new installation."""
import resource
from core import *

one_host()
# of other programs of this host
USED_TCP, USED_UDP, USED_LOCAL = 7001, 7002, 7003
FREE = 7100

def occupy(port, kind=socket.SOCK_STREAM, address=''):
    s = socket.socket(socket.AF_INET, kind)
    if kind == socket.SOCK_STREAM:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # after a core that ended
    s.bind((address, port))
    if kind == socket.SOCK_STREAM:
        s.listen(5)
    return s

others = [occupy(USED_TCP), occupy(USED_UDP, socket.SOCK_DGRAM), occupy(USED_LOCAL, address='127.0.0.1')]

PORTS = {'gui_port': 4001, 'http_port': 4080, 'telnet_port': 4000, 'ED2K-port': 6000, 'ED2K-Overnet-port': 6011,
         'ED2K-Kademlia-port': 6012, 'BT-client_port': 6013, 'BT-tracker_port': 6014, 'BT-dht_port': 6015,
         'DC-client_port': 6016}
UDP = ['ED2K-Kademlia-port', 'BT-dht_port']           # only UDP
BOTH = ['ED2K-Overnet-port', 'DC-client_port']        # TCP and UDP

core = Core('ports', enable_overnet='true', enable_kademlia='true', enable_directconnect='true', files={
    'donkey.ini': {'port': 6000, 'Overnet': '{\n port = 6011\n}', 'Kademlia': '{\n port = 6012\n}'},
    'bittorrent.ini': {'client_port': 6013, 'tracker_port': 6014, 'dht_port': 6015},
    'directconnect.ini': {'client_port': 6016}}).start()

def value(name):
    found = re.search(r'%s\s*(?:\$n)?\]?\s*=\s*(?:\$b)?(\S*?)(?:\$n)?\s' % re.escape(name), core.admin('voo ' + name))
    return found and found.group(1)

def answer(name, port):
    """of the console: the text about the option"""
    text = core.admin('set %s %s' % (name, port))
    found = re.search("(Can't set |option |Option |Error).*", text)
    return found.group(0).strip() if found else text

def refused(name, port, why, now=None):
    text = answer(name, port)
    check('%s %s: %s' % (name, port, why), text == "Can't set %s: %s" % (name, why), text)
    check('%s keeps its value' % name, value(name) == str(now or PORTS[name]), value(name))

def accepted(name, port, what):
    text = answer(name, port)
    check('%s %s: %s' % (name, port, what), text == 'option %s value changed' % name and value(name) == str(port),
          (text, value(name)))

check('the ports of this test', {n: value(n) for n in PORTS} == {n: str(p) for n, p in PORTS.items()},
      {n: value(n) for n in PORTS})
for name in PORTS:
    if name not in UDP:
        refused(name, USED_TCP, 'the TCP port %d is already in use' % USED_TCP)
    if name in UDP + BOTH:
        refused(name, USED_UDP, 'the UDP port %d is already in use' % USED_UDP)
refused('BT-client_port', USED_LOCAL, 'the TCP port %d is already in use' % USED_LOCAL)
refused('ED2K-port', USED_UDP - 4, 'the UDP port %d is already in use' % USED_UDP)
accepted('ED2K-Kademlia-port', USED_TCP, 'it only needs the UDP port')
accepted('BT-client_port', USED_UDP, 'it only needs the TCP port')

refused('http_port', 4001, 'the TCP port 4001 is already used by the option gui_port')
refused('BT-tracker_port', 6016, 'the TCP port 6016 is already used by the option DC-client_port')
refused('BT-dht_port', 6004, 'the UDP port 6004 is already used by the option ED2K-port')
for wrong in '70000', '-1', 'abc', '65536':
    refused('gui_port', wrong, 'the value is not a valid port')
refused('ED2K-port', 65533, 'the value is not a valid port')
accepted('http_proxy_port', USED_TCP, 'a port of another host is not checked')

# the option waits for a restart, and the core still has the old port
accepted('http_port', FREE, 'a free port')
refused('gui_port', FREE, 'the TCP port %d is already used by the option http_port' % FREE)
refused('gui_port', 4080, 'the TCP port 4080 is already in use')
accepted('http_port', 4080, 'back to the one in use now')
accepted('http_port', 0, 'no port')
accepted('http_port', 4080, 'back again')
# this one changes at once
accepted('BT-dht_port', FREE, 'a free port')
others.append(occupy(6015, socket.SOCK_DGRAM))
refused('BT-dht_port', 6015, 'the UDP port 6015 is already in use', FREE)
text = core.admin('port %d' % USED_TCP)
check('the command port', "Can't set ED2K-port: the TCP port %d is already in use" % USED_TCP in text
      and value('ED2K-port') == '6000', text)

for version in 42, 44:
    gui = core.gui('admin', version)
    messages = gui.send(gui_message(28, string('gui_port'), string(str(USED_TCP))))
    text = "Can't set gui_port: the TCP port %d is already in use" % USED_TCP
    if version == 42:
        check('GUI 42: says it', 'Failure: ' + text in console(messages), messages)
    else:
        check('GUI 44: message 60', refusals(messages) == [(28, 3, -1, 'gui_port', text)], refusals(messages))
    check('GUI %d: no new value' % version, not [d for op, d in messages if op == 1], messages)
    # several options in one message: the others are set
    messages = gui.send(gui_message(10, struct.pack('<h', 3), string('telnet_port'), string(str(USED_TCP)),
        string('max_opened_connections'), string(str(150 + version)), string('gui_port'), string('4001')))
    check('GUI %d: the other options are set' % version, value('max_opened_connections') == str(150 + version)
          and value('telnet_port') == '4000', (value('max_opened_connections'), value('telnet_port')))
    gui.sock.close()
page = core.web('admin', '/submit?setoption=q&option=http_port&value=%d' % USED_TCP)
check('web: says it', "Can't set http_port: the TCP port %d is already in use" % USED_TCP in page
      and 'Option value changed' not in page, page)
page = core.web('admin', '/submit?setoption=q&option=http_port&value=%3Cb%3E')
check('web: a value that is not a number', 'the value is not a valid port' in page and '<b>' not in page.lower(), page)

core.admin('set enable_directconnect false')
accepted('BT-tracker_port', 6016, 'the port of a network that is off')
core.admin('set BT-tracker_port 6014')

def listening(port, kind='tcp'):
    with open('/proc/net/' + kind) as f:
        return any(line.split()[1].endswith(':%04X' % port) for line in f.readlines()[1:])

# turn on a network with a port in use
SWITCHES = {'enable_overnet': [('ED2K-Overnet-port', 6011, 'TCP'), ('ED2K-Overnet-port', 6011, 'UDP')],
            'enable_kademlia': [('ED2K-Kademlia-port', USED_TCP, 'UDP')],
            'enable_directconnect': [('DC-client_port', 6016, 'TCP'), ('DC-client_port', 6016, 'UDP')],
            'enable_bittorrent': [('BT-client_port', USED_UDP, 'TCP'), ('BT-tracker_port', 6014, 'TCP'),
                                  ('BT-dht_port', FREE, 'UDP')],
            'enable_donkey': [('ED2K-port', 6000, 'TCP'), ('ED2K-port', 6004, 'UDP'), ('ED2K-Overnet-port', 6011, 'TCP')]}
gui = core.gui('admin', 44)
for switch, ports in SWITCHES.items():
    core.admin('set %s false' % switch)
    for option, port, kind in ports:
        until(lambda: not listening(port, kind.lower()), 5, .1)
        other = occupy(port, socket.SOCK_STREAM if kind == 'TCP' else socket.SOCK_DGRAM)
        why = "Can't set %s: the %s port %d of %s is already in use" % (switch, kind, port, option)
        text = answer(switch, 'true')
        check('%s with %s %s in use: refused' % (switch, option, kind), text == why and value(switch) == 'false',
              (text, value(switch)))
        gui.read()
        messages = gui.send(gui_message(28, string(switch), string('true')))
        check('%s: the GUI too' % switch, refusals(messages) == [(28, 3, -1, switch, why)], refusals(messages))
        check('%s: in the log' % switch, core.log().count(why) == 2, core.log()[-500:])
        # the core had it open before, but it is not of the core anymore
        own = int(value(option))
        accepted(option, 7300, 'another one')
        refused(option, own, 'the %s port %d is already in use' % (kind, port), 7300)
        other.close()
        accepted(option, own, 'the old one, when it is free')
    accepted(switch, 'true', 'with its ports free')
    for option, port, kind in ports:
        check('%s: the %s port %d is open' % (switch, kind, port),
              until(lambda: listening(port, kind.lower()), 5, .1))
# with the commands to turn on a network
number = re.search(r'(\d+)\s*[^\n]*Direct Connect', core.admin('networks'))
number = int(number.group(1)) if number else -1
core.admin('disable %d' % number)
other = occupy(6016)
why = "Can't set enable_directconnect: the TCP port 6016 of DC-client_port is already in use"
text = core.admin('enable %d' % number)
check('the command enable', why in text and 'network enabled' not in text and value('enable_directconnect') == 'false', text)
gui.read()
messages = gui.send(gui_message(40, int32(number), b'\1'))
check('GUI: message 40', refusals(messages) == [(40, 3, number, '', why)] and [d for op, d in messages if op == 20], messages)
other.close()
text = core.admin('enable %d' % number)
check('the command enable, with the port free', 'network enabled' in text and value('enable_directconnect') == 'true', text)
core.admin('set enable_directconnect false', 'set BT-tracker_port 6016')
text = answer('enable_directconnect', 'true')
check('the port of another option', text == "Can't set enable_directconnect: the TCP port 6016 of DC-client_port "
      "is already used by the option BT-tracker_port", text)
gui.sock.close()
core.stop()

print('--- the core starts with a port in use')
def start_fails(what, *texts):
    process = subprocess.run([EXE], env=dict(os.environ, MLDONKEY_DIR=core.dir), cwd=core.dir, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=30)
    with open(core.path('mlnet.log'), errors='replace') as f:
        log = f.read()
    check('%s: it does not start' % what, process.returncode == 69, (process.returncode, process.stdout[-500:]))
    for text in texts:
        check('%s: the log says %s' % (what, text), "Can't start: " + text in log, log[-800:])
    check('%s: a new log line only for it' % what, log.count("Can't start") == len(texts), log[-800:])
    open(core.path('mlnet.log'), 'w').close()

with open(core.path('downloads.ini')) as f:
    options = f.read()
if 'log_file = "mlnet.log"' not in options:
    options = re.sub(r'\n log_file = [^\n]*', '', options) + '\n log_file = "mlnet.log"\n'
    with open(core.path('downloads.ini'), 'w') as f:
        f.write(options)
web = occupy(4080)
start_fails('the port of the web interface', 'the TCP port 4080 of http_port is already in use')
udp = occupy(6004, socket.SOCK_DGRAM)
start_fails('two ports', 'the TCP port 4080 of http_port is already in use',
            'the UDP port 6004 of ED2K-port is already in use')
web.close()
udp.close()
core.start()
check('the ports after a restart', [value(n) for n in ('BT-tracker_port', 'BT-dht_port', 'http_port', 'gui_port')] ==
      ['6016', str(FREE), '4080', '4001'])
core.stop()
for s in others:
    s.close()

print('--- a new installation, with few ports free')
# its random ports are from 2000 to 21999. These stay free: the TCP ports that the core has by default, 4444
# of Direct Connect, that is off, and groups of p and p + 4
DEFAULTS = [4000, 4001, 4080, 6881, 6882]
FREE_BOTH = [4444, 4448]
GOOD = [p + n for p in range(9000, 9050, 10) for n in (0, 4)]
resource.setrlimit(resource.RLIMIT_NOFILE, (50000, max(50000, resource.getrlimit(resource.RLIMIT_NOFILE)[1])))
taken = []
for port in set(range(2000, 22000)) - set(FREE_BOTH + GOOD):
    for kind in ([] if port in DEFAULTS else [socket.SOCK_STREAM]) + [socket.SOCK_DGRAM]:
        taken.append(socket.socket(socket.AF_INET, kind))
        taken[-1].bind(('', port))
core = Core('new', enable_overnet='true', enable_kademlia='true').start()
RANDOM = ['ED2K-port', 'ED2K-Overnet-port', 'ED2K-Kademlia-port', 'BT-dht_port']
chosen = {n: int(value(n)) for n in RANDOM}
check('it starts with other random ports', all(p in GOOD + [4448] for p in chosen.values()), chosen)
udp = [chosen['ED2K-port'] + 4] + [chosen[n] for n in RANDOM[1:]]
check('all of them different', len(set(udp)) == 4 and chosen['ED2K-port'] != chosen['ED2K-Overnet-port'], chosen)
core.stop()
core.start()
check('the same ones after a restart', {n: int(value(n)) for n in RANDOM} == chosen)
core.stop()
taken.append(occupy(chosen['ED2K-port']))
start = subprocess.run([EXE], env=dict(os.environ, MLDONKEY_DIR=core.dir), cwd=core.dir, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=30)
check('a port that was saved is not changed', start.returncode == 69, (start.returncode, start.stdout[-500:]))
finish()
