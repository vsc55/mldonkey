"""Direct Connect: a finished download is compared with its hash, with simulated clients that send another thing"""
import time
from dc_hub import *

one_host()
core = DcCore('core')
make, download, arrived, queue = core.make, core.download, core.arrived, core.queue
MB = 1000000
core.connect()
good, bad, half, rest = Seller('good'), Seller('bad'), Seller('half'), Seller('rest', first=1)
until(lambda: 'rest' in core.admin('dcusers all'), 10)

data, _, root = make('right.bin', 40 * MB)
good.have(root, 'right.bin', data)
start = time.monotonic()
download(good, root, 'right.bin', len(data))
check('a file of several parts, with the right hash', arrived('right.bin', data), (queue(), core.log()[-600:]))
print('     %d s' % (time.monotonic() - start))

data, wrong, root = make('one.bin', 3 * MB)
bad.have(root, 'one.bin', wrong)
download(bad, root, 'one.bin', len(data))
warning = 'what bad sent is not this file'
check('another file with that hash: it is refused, and the log says who sent it',
      until(lambda: warning in core.log(), 30), core.log()[-600:])
check('  and it is not in the incoming directory', not os.path.exists(core.path('incoming/files/one.bin')))
check('  and it is still a download', 'one.bin' in queue(), queue())
time.sleep(8)  # [bad] answers to the searches too
bad.here('mldonkey')
good.have(root, 'one.bin', data)
check('  and another user sends the right one', arrived('one.bin', data, seller=good), (queue(), good.asked, core.log()[-600:]))
check('  and who sent the wrong one is not asked again', bad.asked == [('one.bin', 0)], bad.asked)

data, wrong, root = make('two.bin', 3 * MB)
half.have(root, 'two.bin', wrong, MB)
rest.have(root, 'two.bin', data)
download(half, root, 'two.bin', len(data))
def paused():
    for s in half, rest:
        s.here('mldonkey')
    return 'it is paused' in core.log()
check('two users send a part each one, and it is wrong: after three times it is paused', until(paused, 60, 1),
      (half.asked, rest.asked, core.log()[-600:]))
check('  and the state says so', until(lambda: re.search(r'two\.bin.*Paused|Paused.*two\.bin', queue()), 5), queue())
check('  after two warnings more', core.log().count('two.bin: what came is not this file') == 3,
      core.log()[-900:])
half.have(root, 'two.bin', data, MB)
core.admin('resume all')
def completed():
    for s in half, rest:
        s.here('mldonkey')
    return arrived('two.bin', data, 0)
check('  and after resuming it, with the right data, it arrives', until(completed, 60, 1), (queue(), half.asked, rest.asked))

data, _, root = make('unknown.bin', 2 * MB)
good.have(root, 'unknown.bin', data)
core.admin('dllink magnet:?xt=urn:tree:tiger:%s&dn=unknown.bin' % root)
check('a magnet link without the size', arrived('unknown.bin', data, seller=good), (queue(), good.asked, core.log()[-600:]))

core.stop()
finish()
