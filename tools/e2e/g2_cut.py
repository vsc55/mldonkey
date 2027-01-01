"""Downloads by Gnutella2 between two cores that are cut in the middle: first the core that downloads
dies, and then the one that shares. What was downloaded is kept and completed. The cores need
--enable-gnutella2."""
import hashlib, http.client, os, re
from g2_pair import *

files = {'first': os.urandom(12 * MB + 5), 'second': os.urandom(12 * MB + 9)}
start(files)

def have():
    """how much of the two files the second core has, in %"""
    text = two.admin('vd')
    done = [arrived(two, *f) and 100 or float((re.findall(r'%s-between\.bin\s+([\d.]+)' % f[0], text) or [0])[0])
            for f in files.items()]
    return sum(done) / 2
def shared():
    """whether the first core gives the files"""
    for content in files.values():
        c = http.client.HTTPConnection(IP, CORE_PORT, timeout=5)
        try:
            c.request('GET', '/uri-res/N2R?' + urn(hashlib.sha1(content).digest()), headers={'Range': 'bytes=0-9'})
            if c.getresponse().read() != content[:10]:
                return False
        except (OSError, http.client.HTTPException):
            return False
        finally:
            c.close()
    return True
def saved():
    """the same, in the list that it saves each 5 seconds (save_progress_delay)"""
    try:
        with open(two.path('files.ini'), errors='replace') as f:
            text = f.read()
    except OSError:
        return 0
    total = 0
    for name, content in files.items():
        # a finished one is not in the list
        entry = [e for e in text.split('file_network') if name + '-between' in e and 'file_downloaded' in e]
        total += (len(content) if arrived(two, name, content) else
                  int(re.search(r'file_downloaded = (\d+)', entry[0]).group(1)) if entry else 0)
    return total * 100 / sum(map(len, files.values()))
def dies(core, least, most):
    """when the second core has saved that part of the files"""
    part = until(lambda: least < saved() and saved(), 60, .2)
    check('they are in the middle', part and part < most and have() < 100, (part, two.admin('vd')))
    core.process.kill()
    core.process.wait()
    return part

one.admin('set max_hard_upload_rate 600')
download(two, *files)
part = dies(two, 15, 50)
two.start()
now = have()
check('the core that downloads dies: what it has is kept', now >= int(part), (part, now, two.admin('vd')))
print('     %d %% saved, %d %% after the restart' % (part, now))
part = dies(one, 55, 95)
# the other would try again in 10 minutes (min_reask_delay), and at once after a restart
two.stop()
one.start()
check('the one that shares dies: it shares them again', until(shared, 60), one.log()[-700:])
two.start()
now = have()
check('what was downloaded is kept', now >= int(part), (part, now, two.admin('vd')))
print('     %d %% saved, %d %% after the restart' % (part, now))
compare(two, files, 90)
stop()
