"""The processor, memory, load, connections and disks that an admin can see, and a disk that does not answer"""
import subprocess
from core import *

one_host()
# a disk that takes 13 seconds to answer: the log directory
here = os.environ.get('E2E_DIR') or tempfile.mkdtemp()
with open(here + '/slow.c', 'w') as f:
    f.write('''#define _GNU_SOURCE
#include <dlfcn.h>
#include <string.h>
#include <unistd.h>
#define SLOW(name) int name(const char *path, void *buf) { \\
  int (*next)(const char *, void *) = dlsym(RTLD_NEXT, #name); \\
  if (strstr(path, "slow-disk")) sleep(13); \\
  return next(path, buf); }
SLOW(statvfs)
SLOW(statvfs64)
''')
subprocess.run(['cc', '-w', '-shared', '-fPIC', '-o', here + '/slow.so', here + '/slow.c', '-ldl'], check=True)

core = Core('core', log_file='"slow-disk/mlnet.log"')
os.mkdir(core.path('slow-disk'))
os.environ['LD_PRELOAD'] = here + '/slow.so'
core.start()
del os.environ['LD_PRELOAD']
core.passwords['user'] = 'user'
core.admin('useradd user user')

NAMES = ('uptime host_uptime system processors clock cpu host_cpu load1 load5 load15 memory total available '
         'connections max_connections').split()
def state(gui):
    f = Fields(only(gui.send(gui_message(79), expect=64), 64))
    values = [f.number('i'), f.number('i'), f.text(), f.number('i')]
    values += [f.number('q') for _ in range(3)] + [f.number('i') for _ in range(3)]
    values += [f.number('q') for _ in range(3)] + [f.number('i') for _ in range(2)]
    check('nothing more in 64', f.rest() == b'', f.rest())
    return dict(zip(NAMES, values))

def only(messages, opcode):
    found = [d for op, d in messages if op == opcode]
    check('one message %d' % opcode, len(found) == 1, found)
    return found[0] if found else b''

def disks(data):
    f = Fields(data)
    result = f.list(lambda: (f.text(), f.number('h'), f.number('i'), f.number('q'), f.number('q')))
    check('nothing more in 65', f.rest() == b'', f.rest())
    return result

def meminfo(name):
    return int(re.search(name + r':\s+(\d+) kB', open('/proc/meminfo').read()).group(1)) * 1024

def near(a, b, difference):
    return abs(a - b) <= difference

gui = core.gui('admin', 46)
def loads():
    return [float(n) * 100 for n in open('/proc/loadavg').read().split()[:3]]
before = loads()
first = state(gui)
started = time.monotonic()
load = loads()
uptime = float(open('/proc/uptime').read().split()[0])
status = open('/proc/%d/status' % core.process.pid).read()
memory = int(re.search(r'VmRSS:\s+(\d+)', status).group(1)) * 1024
check('the time of the core and of the computer', 0 <= first['uptime'] < 60 and near(first['host_uptime'], uptime, 3), first)
check('the system and its processors', first['system'].startswith('Linux') and
      first['processors'] == len(re.findall(r'^cpu\d', open('/proc/stat').read(), re.M)), first)
# it can change between the three
check('the load', all(min(b, l) - 2 <= first[n] <= max(b, l) + 2 for n, b, l in zip(('load1', 'load5', 'load15'), before, load)),
      (first, before, load))
check('the memory of the core', near(first['memory'], memory, 20 << 20), (first['memory'], memory))
check('the memory of the computer', first['total'] == meminfo('MemTotal')
      and near(first['available'], meminfo('MemAvailable'), 500 << 20), first)
check('the connections', 1 <= first['connections'] < first['max_connections'], first)

# the core works: the command gives a lot of text
for _ in range(20):
    core.admin('longhelp', 'voo')
second = state(gui)
passed = (time.monotonic() - started) * 1000
check('the clock goes on', near(second['clock'] - first['clock'], passed, 1500), (first, second, passed))
check('the processor', 0 < second['cpu'] - first['cpu'] <= second['clock'] - first['clock'] + 20
      and second['cpu'] - first['cpu'] <= second['host_cpu'] - first['host_cpu'] + 100, (first, second))

# the disks: one of them does not answer
asked = time.monotonic()
gui.sock.sendall(gui_message(80))
other = core.gui('admin', 46)
time.sleep(2)
other.sock.sendall(gui_message(80))
before = time.monotonic()
state(gui)
check('the core works while it waits for the disk', time.monotonic() - before < 3)
answers = []
until(lambda: answers.extend(gui.read()) or 65 in [op for op, _ in answers], 20, .1)
took = time.monotonic() - asked
list1 = disks(only(answers, 65))
list2 = disks(only(other.read(), 65))
check('it waits 10 seconds', 9 < took < 12.9, took)
check('another GUI that asks meanwhile gets the same', list1 == list2, (list1, list2))
directories = [(d, use) for d, use, *_ in list1]
check('the directories', directories == [(core.path('temp'), 0), (core.path('incoming/files'), 1),
      (core.path('incoming/directories'), 1), (core.dir, 2), (core.path('slow-disk'), 3)], directories)
disk = os.statvfs(core.dir)
check('the sizes, and the number of the disk', all(total == disk.f_blocks * disk.f_frsize and
      near(free, disk.f_bavail * disk.f_frsize, 1 << 30) and number == list1[0][2]
      for _, _, number, total, free in list1[:4]), list1)
check('the one that does not answer', list1[4][3:] == (-1, -1) and list1[4][2] != list1[0][2], list1)

time.sleep(max(0, 14 - (time.monotonic() - asked)))
before = time.monotonic()
list3 = disks(only(gui.send(gui_message(80), expect=65), 65))
check('later: it is asked again', time.monotonic() - before > 9 and list3[4][3:] == (-1, -1), list3)
core.admin('set log_file ""')
before = time.monotonic()
list4 = disks(only(gui.send(gui_message(80), expect=65), 65))
check('without that disk the answer is fast', time.monotonic() - before < 3 and len(list4) == 4, list4)

user = core.gui('user', 46)
for opcode in 79, 80:
    messages = user.send(gui_message(opcode))
    check('another user: %d is refused' % opcode, [r[:4] for r in refusals(messages)] == [(opcode, 1, -1, '')]
          and not {64, 65} & {op for op, _ in messages}, messages)
old = core.gui('admin', 45)
messages = old.send(gui_message(79), gui_message(80))
check('GUI 45: nothing', not {60, 64, 65} & {op for op, _ in messages}, messages)
for g in gui, other, user, old:
    g.sock.close()
core.stop()
finish()
