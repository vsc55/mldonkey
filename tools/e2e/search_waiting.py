"""How many answers a search waits for: the ones of the connected eDonkey servers"""
import os, re, socket, struct
from core import *

one_host()
SERVER_PORT = 4661
ID_CHANGE, SEARCH, MORE_RESULTS, SEARCH_RESULT, UDP_RESULT = 0x40, 0x16, 0x21, 0x33, 0x99

def result(name):
    return (os.urandom(16) + bytes(6) + struct.pack('<I', 2) + b'\2' + string('\1') + string(name) +
            b'\3' + string('\2') + struct.pack('<I', 1000000))

class Server:
    def __init__(self, listener):
        self.sock = listener.accept()[0]
        self.data = b''
        self.send(ID_CHANGE, socket.inet_aton(IP) + bytes(4))
    def send(self, opcode, data):
        self.sock.sendall(struct.pack('<BIB', 0xe3, len(data) + 1, opcode) + data)
    def answer(self, *names):
        self.send(SEARCH_RESULT, struct.pack('<I', len(names)) + b''.join(map(result, names)))
    def wait(self, opcode):
        """the next message of this kind"""
        self.sock.settimeout(15)
        try:
            while True:
                if len(self.data) >= 5:
                    size = 5 + struct.unpack('<I', self.data[1:5])[0]
                    if len(self.data) >= size:
                        message, self.data = self.data[:size], self.data[size:]
                        if message[5] == opcode:
                            return True
                        continue
                data = self.sock.recv(65536)
                if not data:
                    return False
                self.data += data
        except OSError:
            return False

listener = socket.create_server((IP, SERVER_PORT))
listener.settimeout(30)
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.bind((IP, SERVER_PORT + 4))
core = Core('search', IP, enable_bittorrent='false', allowed_ips='["%s";]' % IP, files={
    'donkey.ini': {'port': '4662', 'update_server_list_server': 'false', 'min_users_on_server': '0'}}).start()

def state(number):
    """(results, what it waits for)"""
    found = re.search(r'(\d+) results \((.*?)\)', core.admin('vr %d' % number))
    return found and (int(found.group(1)), found.group(2))
def becomes(what, number, *expected):
    check(what, until(lambda: state(number) == expected, 10, .2), (state(number), core.log()[-800:]))

core.admin('s nobody')
becomes('without servers it waits for nobody', 1, 0, 'done')

core.admin('n %s %d' % (IP, SERVER_PORT), 'c')
server = Server(listener)
check('the server is connected', until(lambda: 'Connected' in core.admin('vm') or '1 connected' in core.admin('vm'), 20),
      core.admin('vm'))
core.admin('s first')
check('the server gets the search', server.wait(SEARCH))
becomes('it waits for the server', 2, 0, '1 waiting')
# three files in each message, as if they were of other servers
for n in range(3):
    udp.sendto(b'\xe3' + bytes([UDP_RESULT]) + b'\xe3\x99'.join(result('udp%d-%d.bin' % (n, i)) for i in range(3)),
               (IP, 4666))
becomes('the answers by UDP are not the one of the server', 2, 9, '1 waiting')
server.answer(*['first%d.bin' % n for n in range(201)])
check('the server has more', server.wait(MORE_RESULTS))
becomes('and they are waited for', 2, 210, '1 waiting')
server.answer('last.bin')
becomes('the server has ended', 2, 211, 'done')

core.admin('s second')
check('the server gets the second search', server.wait(SEARCH))
becomes('it waits again', 3, 0, '1 waiting')
server.sock.close()
becomes('a server that leaves does not answer', 3, 0, 'done')
number = re.search(r'\[Donkey\s*(\d+)', core.admin('vma'))
check('the number of the server', number, core.admin('vma'))
core.admin('c ' + number.group(1))      # now, without waiting for the next try
server = Server(listener)
core.admin('s third')
check('the server is back and gets the third search', server.wait(SEARCH))
server.answer('third.bin')
becomes('its answer is the one of the third search', 4, 1, 'done')
check('not of the second', state(3) == (0, 'done'), state(3))
core.stop()
finish()
