"""The temp and incoming directories are in different file systems: a finished download is copied.
The core answers meanwhile, also if that disk is slow. If the copy fails nothing is lost, and it
can be tried again"""
import base64, http.server, threading
from core import *

MB = 1 << 20
one_host()
single = os.urandom(3 * MB)
files = {'a.txt': b'a' * 1000, 'sub/big.bin': os.urandom(3 * MB), 'sub/z.txt': b'z' * 2000}

class Web(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length', str(len(single)))
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(single)
    do_HEAD = do_GET
    def log_message(self, *args):
        pass
threading.Thread(target=http.server.ThreadingHTTPServer((IP, 8000), Web).serve_forever, daemon=True).start()

# a slow disk: a megabyte in some seconds, if there is a file "slow"
directory = os.environ['E2E_DIR']
with open(directory + '/slow.c', 'w') as f:
    f.write(r'''
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
ssize_t write(int fd, const void *buf, size_t len) {
  static ssize_t (*real)(int, const void *, size_t);
  char link[40], name[4096];
  ssize_t n;
  if (!real) real = dlsym(RTLD_NEXT, "write");
  if (len >= 4096 && !access(getenv("SLOW"), F_OK)) {
    sprintf(link, "/proc/self/fd/%d", fd);
    n = readlink(link, name, sizeof(name) - 1);
    if (n > 0) {
      name[n] = 0;
      if (strstr(name, "/incoming/")) usleep(len * 3);
    }
  }
  return real(fd, buf, len);
}
''')
subprocess.run(['cc', '-shared', '-fPIC', '-o', directory + '/slow.so', directory + '/slow.c', '-ldl'], check=True)
slow = directory + '/slow'

# the signal of a file that is too big would end the core: only the error
core = Core('core', inside=['env', '--ignore-signal=XFSZ', 'LD_PRELOAD=%s/slow.so' % directory, 'SLOW=' + slow],
            auto_commit='false',
            files={'bittorrent.ini': {'dht_port': '0', 'use_trackers': 'false'}})
incoming = core.path('incoming')
subprocess.run(['mount', '-t', 'tmpfs', 'tmpfs', incoming], check=True)
os.makedirs(incoming + '/files')
core.start()

def limit(size):
    """of the files that the core writes: a full disk, that it can't see before"""
    subprocess.run(['prlimit', '--pid', str(core.process.pid), '--fsize=%s:' % size], check=True)

def tree(directory):
    """{name: data} of its files, and None for the directories"""
    result = {}
    for top, dirs, names in os.walk(directory):
        for name in dirs:
            result[os.path.relpath(os.path.join(top, name), directory)] = None
        for name in names:
            with open(os.path.join(top, name), 'rb') as f:
                result[os.path.relpath(os.path.join(top, name), directory)] = f.read()
    return result

def finished():
    return 'Downloaded 1 files' in core.admin('vd')

def left(there):
    return [n for n in tree(incoming) if os.path.basename(there) in n or '.mlnet' in n]

def moved(what, temp, there, wanted):
    """first with an error, and then without it"""
    print('--- ' + what)
    check('the download ends', until(finished, 30), core.admin('vd'))
    before = tree(temp) if os.path.isdir(temp) else open(temp, 'rb').read()
    limit(MB)
    gui = core.gui('admin')
    answer = core.admin('commit')
    check('the command says that it goes on', '1 downloads are being copied' in answer, answer)
    told = []
    def error():
        told.append(console(gui.read(.2)))
        return 'could not commit' in ''.join(told) and 'File too large' in ''.join(told)
    check('the error is told', until(error, 10), told)
    gui.sock.close()
    check('the download is still there', finished(), core.admin('vd'))
    check('and all its data', os.path.exists(temp)
          and (tree(temp) if os.path.isdir(temp) else open(temp, 'rb').read()) == before, os.listdir(core.path('temp')))
    check('nothing is left in incoming', not left(there), left(there))
    limit('unlimited')
    answer = core.admin('commit')
    def arrived():
        return os.path.exists(there) and not finished()
    check('the next time it arrives', until(arrived, 30), (answer[-300:], list(tree(incoming))))
    got = tree(there) if os.path.isdir(there) else open(there, 'rb').read()
    check('with its data', got == wanted)
    check('the temp file is removed', not os.path.exists(temp), os.listdir(core.path('temp')))
    check('and the copy too', not [n for n in tree(incoming) if '.mlnet' in n], list(tree(incoming)))

core.admin('http http://%s:8000/single.bin' % IP)
def temp_file():
    return [n for n in os.listdir(core.path('temp')) if os.path.getsize(core.path('temp/' + n)) == len(single)]
check('the temp file is complete', until(temp_file, 30), os.listdir(core.path('temp')))
moved('a file', core.path('temp/' + temp_file()[0]), incoming + '/files/single.bin', single)

data, PIECE = b''.join(files.values()), 262144
info = {'name': 'several', 'piece length': PIECE,
        'pieces': b''.join(hashlib.sha1(data[i:i + PIECE]).digest() for i in range(0, len(data), PIECE)),
        'files': [{'length': len(d), 'path': n.split('/')} for n, d in files.items()]}
with open(core.path('several.torrent'), 'wb') as f:
    f.write(bencode({'announce': 'http://%s:9/announce' % IP, 'info': info}))
temp = core.path('temp/BT-' + base64.b32encode(hashlib.sha1(bencode(info)).digest()).decode())
for name, d in files.items():
    os.makedirs(os.path.dirname(os.path.join(temp, name)), exist_ok=True)
    with open(os.path.join(temp, name), 'wb') as f:
        f.write(d)
core.admin('startbt ' + core.path('several.torrent'))
number = re.search(r'\[\w+ *(\d+) *\][^\n]*several', core.admin('vd'))
core.admin('verify_chunks %s' % number.group(1))
check('the torrent is complete', until(lambda: '100.0' in core.admin('vd'), 20), core.admin('vd'))
core.stop()  # a torrent that is complete without a peer is seen when it starts
core.start()
moved('a torrent with several files', temp, incoming + '/directories/several',
      dict(files, sub=None))

print('--- a slow disk')
def http_file(name):
    core.admin('http http://%s:8000/%s' % (IP, name))
def done(n):
    return lambda: 'Downloaded %d files' % n in core.admin('vd')
def copies():
    return [n for n in tree(incoming) if n.startswith('files/.mlnet') and n.count('/') == 2]
open(slow, 'w').close()
for n, name in enumerate(('first.bin', 'second.bin')):
    http_file(name)
    check('download %d ends' % (n + 1), until(done(n + 1), 30), core.admin('vd'))
longest, answers = 0, 0
start = time.monotonic()
answer = core.admin('commit')
check('both are on their way', '2 downloads are being copied' in answer, answer)
there = [incoming + '/files/%s.bin' % n for n in ('first', 'second')]
def both():
    global longest, answers
    before = time.monotonic()
    core.admin('vd')
    core.web('admin', '/submit?q=vd')
    longest, answers = max(longest, time.monotonic() - before), answers + 1
    return all(map(os.path.exists, there))
check('they arrive', until(both, 60, .1), list(tree(incoming)))
seconds = time.monotonic() - start
print('     %.1f s, %d answers, the slowest one in %.2f s' % (seconds, answers, longest))
check('the disk was slow', seconds > 12, seconds)
check('and the core answered', longest < 3 and answers > 5, (longest, answers))
check('with their data', all(open(n, 'rb').read() == single for n in there))

print('--- cancelled while it is copied')
http_file('cancelled.bin')
check('the download ends', until(done(1), 30), core.admin('vd'))
core.admin('commit')
check('the copy starts', until(copies, 10, .1), list(tree(incoming)))
number = re.search(r'\[\w+ *(\d+) *\][^\n]*cancelled', core.admin('vd'))
number = number.group(1) if number else '5'
core.admin('cancel ' + number, 'confirm yes')
check('it is not in the list', until(done(0), 10), core.admin('vd'))
check('nothing is left', until(lambda: not left('cancelled.bin'), 10) and not os.listdir(core.path('temp')),
      (left('cancelled.bin'), os.listdir(core.path('temp'))))

print('--- the core ends, or is killed, while it is copied')
http_file('again.bin')
check('the download ends', until(done(1), 30), core.admin('vd'))
core.admin('commit')
check('the copy starts', until(copies, 10, .1), list(tree(incoming)))
core.stop()
check('nothing is left', not left('again.bin'), left('again.bin'))
core.start()
core.admin('commit')
check('the copy starts again', until(copies, 10, .1), list(tree(incoming)))
core.process.kill()
core.process.wait()
os.remove(slow)
core.start()
core.admin('commit')
check('the third time it arrives', until(lambda: os.path.exists(incoming + '/files/again.bin'), 15), list(tree(incoming)))
check('with its data', open(incoming + '/files/again.bin', 'rb').read() == single)
check('and nothing else', not [n for n in tree(incoming) if '.mlnet' in n] and not os.listdir(core.path('temp')),
      (list(tree(incoming)), os.listdir(core.path('temp'))))
core.stop()
finish()
