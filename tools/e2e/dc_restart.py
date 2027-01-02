"""Direct Connect: downloads that have all their data, but whose hash was not checked when the core stopped, and a
core that dies in the middle of a download"""
import time
from dc_hub import *

one_host()
core = DcCore('core')
make, download, arrived, queue = core.make, core.download, core.arrived, core.queue
MB = 1000000
core.connect()
# [half] closes the connection after 1 MB, and nobody finds the files
half, good = Seller('half'), Seller('good')
until(lambda: 'good' in core.admin('dcusers all'), 10)
files = {}
def part(name):
    files[name] = data, wrong, root = make(name, 3 * MB)
    half.have(root, name, data, MB, False)
    download(half, root, name, len(data))
    check('a part of ' + name, until(lambda: (name, 0) in half.asked and os.path.getsize(temp(name)) == MB, 20),
          (half.asked, queue()))
def temp(name):
    return core.path('temp/DC_' + files[name][2])
def source(name):
    good.have(files[name][2], name, files[name][0])

NAMES = 'right.bin', 'wrong.bin', 'paused.bin', 'moved.bin'
for name in NAMES:
    part(name)
time.sleep(1)
core.stop()
half.files.clear()
with open(core.path('files.ini')) as f:
    ini = f.read()
for name in NAMES:
    with open(temp(name), 'wb') as f:
        f.write(files[name][1 if name == 'wrong.bin' else 0])
ini, changed = re.subn(r'file_downloaded = %d' % MB, 'file_downloaded = %d' % (3 * MB), ini)
check('the list has their progress', changed == 4, ini[-1500:])
ini = re.sub(r'file_state = Downloading(\s+file_filename = "paused.bin")', r'file_state = Paused\1', ini)
# it was finished, and its data is not there: the core died after moving it
ini = re.sub(r'file_state = Downloading(\s+file_filename = "moved.bin")', r'file_state = Downloaded\1', ini)
os.remove(temp('moved.bin'))
with open(core.path('files.ini'), 'w') as f:
    f.write(ini)
core.connect()
check('the right one is checked and arrives', arrived('right.bin', files['right.bin'][0]), (queue(), core.log()[-600:]))
check('the wrong one starts again', until(lambda: 'wrong.bin: what came is not this file' in core.log(), 20)
      and not os.path.exists(core.path('incoming/files/wrong.bin')), core.log()[-600:])
source('wrong.bin')
check('  and it arrives', arrived('wrong.bin', files['wrong.bin'][0], seller=good), (queue(), good.asked, core.log()[-600:]))
check('the paused one is not touched', 'paused.bin' in queue()
      and not os.path.exists(core.path('incoming/files/paused.bin')), queue())
core.admin('resume all')
check('  and it arrives when it is resumed', arrived('paused.bin', files['paused.bin'][0]), (queue(), core.log()[-600:]))
check('a finished one without its data is not loaded, and the list keeps it', 'moved.bin' not in queue()
      and not os.path.exists(core.path('incoming/files/moved.bin')) and core.admin('save')
      and 'moved.bin' in open(core.path('files.ini')).read(), (queue(), core.log()[:3000]))
check('the paused one arrived without asking for it', {name for name, _ in good.asked} == {'wrong.bin'}, good.asked)

part('killed.bin')
core.admin('save')
core.process.kill()
core.process.wait()
# the last time that the list was saved, it had less
with open(core.path('files.ini')) as f:
    ini, changed = re.subn(r'file_downloaded = %d' % MB, 'file_downloaded = 400000', f.read())
check('the list has an older progress', changed == 1, ini[-1500:])
with open(core.path('files.ini'), 'w') as f:
    f.write(ini)
core.connect()
check('after the core dies, the download is still there', 'killed.bin' in queue(), (queue(), core.log()[:3000]))
source('killed.bin')
check('  and it continues and arrives', arrived('killed.bin', files['killed.bin'][0], seller=good),
      (queue(), good.asked, core.log()[-600:]))
check('  from where it was', good.asked[-1][1] >= MB - 128, good.asked)
core.stop()
finish()
