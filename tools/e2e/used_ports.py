"""An option that is a port of this host doesn't get one that is in use."""
from core import *

one_host()
# of other programs of this host
USED_TCP, USED_UDP, USED_LOCAL = 7001, 7002, 7003
FREE = 7100

def occupy(port, kind=socket.SOCK_STREAM, address=''):
    s = socket.socket(socket.AF_INET, kind)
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
core.admin('set enable_overnet false')
others.append(occupy(6011))
core.admin('set enable_overnet true')
check('Overnet turned on with its TCP port in use: the core continues', core.process.poll() is None
      and until(lambda: 'Could not assign TCP port 6011' in core.log(), 5), core.log()[-800:])
others.pop().close()
core.stop()
core.start()
check('the ports after a restart', [value(n) for n in ('BT-tracker_port', 'BT-dht_port', 'http_port', 'gui_port')] ==
      ['6016', str(FREE), '4080', '4001'])
core.stop()
finish()
