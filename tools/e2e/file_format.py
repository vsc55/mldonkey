"""The format of the shared files, found by libmagic, in eDonkey and BitTorrent, also after a restart"""
import base64
from core import *

one_host()
core = Core('core', files={
    'donkey.ini': {'update_server_list_server': 'false'},
    'bittorrent.ini': {'enable_dht': 'false', 'use_trackers': 'false'}})
with open(core.path('incoming/files/picture.bin'), 'wb') as f:
    f.write(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk'
                             '+A8AAQUBAScY42YAAAAASUVORK5CYII=') + os.urandom(300000))
core.start()
if 'magic(active)' not in core.admin('sysinfo'):
    print('     without libmagic or its database: nothing to check')
    core.stop()
    finish()

def formats():
    """of the picture, in each network; without the one that is not hashed yet"""
    return sorted((uids[0].split(':')[1], format.split(',')[0])
                  for network, name, uids, format in core.shares() if uids)

expected = [('ed2k', 'PNG image data'), ('sha1', 'PNG image data')]
core.admin('compute_torrent incoming/files/picture.bin')
until(lambda: formats() == expected, 20)
check('a new shared file and its torrent', formats() == expected, core.shares())
core.stop()
core.start()
until(lambda: formats() == expected, 20)
check('and after a restart', formats() == expected, core.shares())
core.stop()
finish()
