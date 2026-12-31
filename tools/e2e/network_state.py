"""All the GUIs know when a network is turned on or off, whoever does it."""
from core import *

one_host()
core = Core('networks', enable_directconnect='true').start()
number = re.search(r'(\d+)\s*[^\n]*Direct Connect', core.admin('networks'))
number = int(number.group(1)) if number else -1
OPTION = 'enable_directconnect'

def states(messages):
    """of the network, in the messages 20"""
    found = []
    for op, data in messages:
        if op == 20 and struct.unpack('<i', data[:4])[0] == number:
            size = struct.unpack('<H', data[4:6])[0]
            found.append(data[6 + size] == 1)
    return found

first, second, old = guis = [core.gui('admin', 44), core.gui('admin', 44), core.gui('admin', 42)]
for gui in guis:
    gui.read(.2)

def told(what, *wanted):
    """the states that each GUI gets: the core sends the changes once a second"""
    got = [[], [], []]
    def read():
        for gui, list in zip(guis, got):
            list += states(gui.read(.1))
    until(lambda: read() or all(len(g) >= len(w) for g, w in zip(got, wanted)), 10, .1)
    time.sleep(1.5)  # nothing else arrives
    read()
    check(what, got == [list(w) for w in wanted], got)

ON, OFF = [[True]] * 3, [[False]] * 3

core.admin('set %s false' % OPTION)
told('option in the console, off', *OFF)
core.admin('set %s true' % OPTION)
told('option in the console, on', *ON)
core.admin('disable %d' % number)
told('command disable', *OFF)
core.admin('enable %d' % number)
told('command enable', *ON)
first.sock.sendall(gui_message(28, string(OPTION), string('false')))
told('option in a GUI, off', *OFF)
first.sock.sendall(gui_message(28, string(OPTION), string('true')))
told('option in a GUI, on', *ON)
# this one has an answer too
first.sock.sendall(gui_message(40, int32(number), b'\0'))
told('message 40, off', [False] * 2, [False], [False])
first.sock.sendall(gui_message(40, int32(number), b'\1'))
told('message 40, on', [True] * 2, [True], [True])
core.web('admin', '/submit?setoption=q&option=%s&value=false' % OPTION)
told('web interface, off', *OFF)

# refused: nothing changes, and only the GUI that asked gets the real state
port = int(re.search(r'client_port\s*(?:\$n)?\]?\s*=\s*(?:\$b)?(\d+)', core.admin('voo DC-client_port')).group(1))
other = socket.socket()
other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
check('the port of the network is free', until(lambda: not other.bind(('', port)), 1), port)
other.listen(1)
first.sock.sendall(gui_message(40, int32(number), b'\1'))
told('refused: only the GUI that asked gets the real state', [False], [], [])
other.close()
for gui in guis:
    gui.sock.close()
core.stop()
finish()
