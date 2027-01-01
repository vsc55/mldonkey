"""A download that is added again in another network, when both give the same name to its temp
file: it is refused with the reason, and the first one continues"""
from core import *

one_host()
SIZE, PART = 4000000, 1500000
G2, OTHER, OWN = '4' * 32, '5' * 32, '6' * 32

def swarmer(md4):
    return ('{ file_size = %d file_name = "temp/urn_ed2k_%s" file_disk_allocation_bitmap = "1111" '
            'file_chunk_sizes = [1048576] }' % (SIZE, md4))

def download(network, name, md4):
    return ('{ file_network = %s file_size = %d file_state = Paused file_filename = "%s" file_name = "%s" '
            'file_temp = "urn_ed2k_%s" file_uids = ["urn:ed2k:%s"] file_primary = true '
            'file_swarmer = "temp/urn_ed2k_%s" file_chunks = "1000" }'
            % (network, SIZE, name, name, md4, md4, md4))

def link(md4, size):
    return 'ed2k://|file|again.bin|%d|%s|/' % (size, md4)

core = Core('core', enable_gnutella2='true', files={'files.ini': {
    'swarmers': '[%s; %s]' % (swarmer(G2), swarmer(OTHER)),
    'files': '[%s; %s]' % (download('G2', 'g2.bin', G2), download('OldNetwork', 'other.bin', OTHER))}})
os.mkdir(core.path('temp'))
for md4 in G2, OTHER:
    with open(core.path('temp/urn_ed2k_' + md4), 'wb') as f:
        f.write(md4[0].encode() * PART)
core.start()
gnutella2 = 'no support for the network G2' not in core.log()
print('     Gnutella2 is %s in this core' % ('built' if gnutella2 else 'not'))
IN_G2 = 'This file is already in the download queue, in the network G2'
NO_NETWORK = "This file is a download of a network that this core doesn't have"

def untouched(what, md4):
    with open(core.path('temp/urn_ed2k_' + md4), 'rb') as f:
        data = f.read()
    check('%s: the data stays' % what, data[:PART] == md4[0].encode() * PART, len(data))
    downloads = core.admin('vd')
    check('%s: no new download' % what, 'again.bin' not in downloads and '[D' not in downloads, downloads)

guis = [(version, core.gui('admin', version)) for version in (42, 44)]
for name, md4, text in [('G2', G2, IN_G2 if gnutella2 else NO_NETWORK), ('OldNetwork', OTHER, NO_NETWORK)]:
    for size in SIZE, SIZE + 1000:
        what = '%s, %d bytes' % (name, size)
        answer = core.admin('dllink ' + link(md4, size))
        check('%s: the console says why' % what, text in answer, answer)
        if md4 == G2 and size != SIZE:  # slow: after an error, the console doesn't read the next command
            answer = core.admin('dd %d %s' % (size, md4))
            check('%s: also dd' % what, text in answer, answer)
        for version, gui in guis:
            messages = gui.send(gui_message(8, string(link(md4, size))))
            check('%s: GUI %d' % (what, version), text in console(messages)
                  and (version == 42 or refusals(messages) == [(8, 0, -1, '', text)]), messages)
        untouched(what, md4)

# the other way, and after the end of the first one
core.admin('dllink ' + link(OWN, SIZE))
downloads = core.admin('vd')
check('a download of eDonkey', 'again.bin' in downloads, downloads)
if gnutella2:
    number = re.search(r'\[G2? *(\d+)\][^\n]*g2\.bin', core.admin('vd'))
    if check('the download of G2', number, core.admin('vd')):
        core.telnet('admin', 'cancel ' + number.group(1), 'confirm yes')
        check('it is cancelled', until(lambda: 'g2.bin' not in core.admin('vd'), 5), core.admin('vd'))
        answer = core.admin('dllink ' + link(G2, SIZE + 1000))
        downloads = core.admin('vd')
        check('now eDonkey can download it', 'Added link' in answer and downloads.count('again.bin') == 2,
              downloads)
core.stop()
finish()
