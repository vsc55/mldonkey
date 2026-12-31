"""Direct Connect: shared files that change, are removed, or whose directory is not shared anymore"""
import bz2, re, subprocess
from core import *

one_host()
core = Core('core', enable_bittorrent='false', enable_directconnect='true',
            files={'donkey.ini': {'update_server_list_server': 'false'}})
other = core.path('other')
os.mkdir(other)

def write(name, size, date, like=None):
    """returns its hash"""
    path = name if name.startswith('/') else core.path('incoming/files/' + name)
    with open(path, 'wb') as f:
        f.write(like or os.urandom(size))
    # the date has to change even if the test is fast, and it has a part of a second
    os.utime(path, ns=((1700000000827455660 + date * 10**11),) * 2)
    out = subprocess.run([MLD_HASH, '-hash', 'bp', path], stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT).stdout.decode()
    return re.findall(r'bitprint:\w+\.([A-Z2-7]{39})', out)[-1]

def shares():
    """name, size and hash of each one"""
    return sorted((name.split('/')[-1], int(size), root) for name, size, root in
                  re.findall(r'^\[ *\d+\] +(\S+) (\d+) *([A-Z2-7]{39})?\s*$', core.admin('dcshared'), re.M))

def known_hashes():
    """the ones that can be searched or asked for"""
    return int(re.search(r'(\d+) files', core.admin('dcinfo')).group(1))

def saved():
    core.admin('save')
    with open(core.path('shared_files_dc.ini')) as f:
        return len(re.findall(r'root *=', f.read()))

def look_again(what, new, expected, reshare=True):
    """[new]: how many files it has to hash since it started"""
    expected = sorted(expected)
    hashed = lambda: core.log().count('[dcSh] New shared file')
    def ready():
        if reshare:
            core.admin('reshare')  # it does nothing if it is still looking
        return hashed() >= new and shares() == expected
    until(ready, 40, 1)
    time.sleep(1)  # and it stays so
    now = hashed(), shares()
    check(what, now == (new, expected), (now, new, expected))
    counts = known_hashes(), saved()
    check('  and nothing else can be asked for, or is saved', counts == (len(expected),) * 2, counts)

x = ('x.bin', 3000, write(other + '/x.bin', 3000, 0))
a = ('a.bin', 5000, write('a.bin', 5000, 0))
b = ('b.bin', 6000, write('b.bin', 6000, 0))
data = os.urandom(7000)
c, d = [(name, 7000, write(name, 7000, 0, data)) for name in ('c.bin', 'd.bin')]
core.start()
core.admin('share 0 %s all_files' % other)
look_again('all the files, two of them equal', 5, [a, b, c, d, x])

a = ('a.bin', 5000, write('a.bin', 5000, 1))
b = ('b.bin', 9000, write('b.bin', 9000, 1))
os.remove(core.path('incoming/files/d.bin'))
look_again('other data (with the same size and with another one), and one of the equal files removed',
           7, [a, b, c, x])
core.admin('unshare ' + other)
look_again('a directory that is not shared anymore', 7, [a, b, c])

# the core creates the list of files one minute after its start
path = core.path('direct_connect/files.xml.bz2')
until(lambda: os.path.exists(path) and os.path.getsize(path), 75)
time.sleep(1)
with open(path, 'rb') as f:
    listed = bz2.decompress(f.read()).decode()
listed = sorted((name, int(size), root) for name, size, root in
                re.findall(r'<File Name="(.*?)" Size="(\d+)" TTH="(.*?)"', listed))
check('the list of files for the other clients', listed == [a, b, c], listed)
core.stop()

# with the hashes saved by the other start
a = ('a.bin', 5000, write('a.bin', 5000, 2))
core.start()
look_again('only the file that changed while the core was stopped is hashed', 1, [a, b, c], False)
core.stop()

# the versions before 3.3.0 did not save the dates
with open(core.path('shared_files_dc.ini')) as f:
    old, dates = re.subn(r'mtime *= *[^\s;}]+', '', f.read())
check('the dates are saved', dates == 3, dates)
with open(core.path('shared_files_dc.ini'), 'w') as f:
    f.write(old)
core.start()
look_again('the file of an older version: nothing is hashed again', 0, [a, b, c], False)
core.stop()
finish()
