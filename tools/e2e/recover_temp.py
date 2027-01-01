"""eDonkey recovers the files of the temp directory that are not of a download, and only those:
a download of another network can have a temp file with the same kind of name."""
from core import *

one_host()
SIZE = 4000000
LOST, OLD_NAME, FULL, PART, OTHER = '1' * 32, '2' * 32, '3' * 32, '4' * 32, '5' * 32

def swarmer(md4):
    return ('{ file_size = %d file_name = "temp/urn_ed2k_%s" file_disk_allocation_bitmap = "1111" '
            'file_chunk_sizes = [1048576] }' % (SIZE, md4))

def download(network, name, md4):
    return ('{ file_network = %s file_size = %d file_state = Paused file_filename = "%s" file_name = "%s" '
            'file_temp = "urn_ed2k_%s" file_uids = ["urn:ed2k:%s"] file_primary = true '
            'file_swarmer = "temp/urn_ed2k_%s" file_chunks = "1000" }'
            % (network, SIZE, name, name, md4, md4, md4))

core = Core('core', enable_gnutella2='true', files={'files.ini': {
    'swarmers': '[%s]' % '; '.join(map(swarmer, (FULL, PART, OTHER))),
    'files': '[%s]' % '; '.join((download('G2', 'full.bin', FULL), download('G2', 'part.bin', PART),
                                 download('OldNetwork', 'other.bin', OTHER)))}})
sizes = {LOST: 300000, 'urn_ed2k_' + OLD_NAME: 400000, 'urn_ed2k_' + FULL: SIZE,
         # the size in the disk is the one of what has arrived
         'urn_ed2k_' + PART: 1500000, 'urn_ed2k_' + OTHER: 1500000}
os.mkdir(core.path('temp'))
for name, size in sizes.items():
    with open(core.path('temp/' + name), 'wb') as f:
        f.write(b'x' * size)

def look(when):
    downloads = core.admin('vd')
    for md4 in LOST, OLD_NAME:
        check('%s: the lost file %s... is recovered' % (when, md4[:4]),
              len(re.findall(r'\[D *\d+\][^\n]*' + md4, downloads)) == 1, downloads)
    check('%s: and no other' % when, len(re.findall(r'\[D *\d+\]', downloads)) == 2, downloads)
    if gnutella2:
        for name in 'full.bin', 'part.bin':
            check('%s: %s is only of Gnutella2' % (when, name),
                  len(re.findall(r'\[G2? *\d+\][^\n]*' + re.escape(name), downloads)) == 1, downloads)
    log = core.log()
    check('%s: without errors' % when, 'in recover_temp' not in log and 'does not match' not in log
          and 'PROBLEM' not in log, log[-1500:])

core.start()
gnutella2 = 'no support for the network G2' not in core.log()
print('     Gnutella2 is %s in this core' % ('built' if gnutella2 else 'not'))
for when in 'first start', 'second start':
    if when == 'second start':
        core.start()
    look(when)
    core.admin('recover_temp')
    look(when + ', recover_temp')
    core.stop()
    with open(core.path('files.ini')) as f:
        saved = f.read()
    for name in 'full.bin', 'part.bin', 'other.bin':
        check('%s: %s is saved once' % (when, name), saved.count('file_filename = "%s"' % name) == 1, saved)
    check('%s: the data stays' % when,
          all(os.path.getsize(core.path('temp/urn_ed2k_' + md4)) >= sizes['urn_ed2k_' + md4]
              for md4 in (FULL, PART, OTHER)), os.listdir(core.path('temp')))
finish()
