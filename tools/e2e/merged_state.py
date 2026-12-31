"""Two merged downloads, saved in the middle of a check: the second one says that it has data that the
first one has not verified"""
from core import *

one_host()
A, B = 'A' * 32, 'B' * 32
CHUNK, SIZE = 9728000, 20000000

def download(name, md4, primary, chunks):
    return ('{ file_network = Donkey file_size = %d file_state = Downloading file_filename = "%s" '
            'file_md4 = "%s" file_diskname = "temp/%s" file_swarmer = "temp/%s" file_primary = %s '
            'file_chunks = "%s" file_present_chunks = [(0, %d)] }'
            % (SIZE, name, md4, md4, A, primary, chunks, CHUNK))

core = Core('merged', enable_directconnect='true', files={'files.ini': {
    'swarmers': '[{ file_size = %d file_name = "temp/%s" file_chunk_sizes = [%d] }]' % (SIZE, A, CHUNK),
    # 3 is verified, 0 is missing
    'files': '[%s; %s]' % (download('first.bin', A, 'true', '300'), download('second.bin', B, 'false', '330'))}})
os.mkdir(core.path('temp'))
with open(core.path('temp/' + A), 'wb') as f:
    f.truncate(SIZE)

def chunks():
    """of each download: missing, partial, not verified, verified"""
    return {re.search(r'\((\w+\.bin)\)', text).group(1): [int(n) for n in numbers]
            for text in (core.admin('vd %d' % n) for n in (1, 2))
            for numbers in re.findall(r'Chunks: \d+ = (\d+) \+ (\d+) \+ (\d+) \+ (\d+)', text)}

for start in 'first', 'second':
    core.start()
    found = chunks()
    check('%s start: only what is verified' % start,
          found == {'first.bin': [2, 0, 0, 1], 'second.bin': [2, 0, 0, 1]}, found)
    log = core.log()
    check('%s start: %s' % (start, 'says it' if start == 'first' else 'nothing to say'),
          log.count('is not right') == (start == 'first') and 'still' not in log, log[-1500:])
    core.stop()
    with open(core.path('files.ini')) as f:
        saved = re.findall(r'file_chunks = "?(\d+)', f.read())
    check('it is saved', saved == ['300', '300'], saved)
finish()
