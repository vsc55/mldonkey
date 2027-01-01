"""A directory of a core with a network that this one doesn't have: it starts, and keeps its data."""
from core import *

one_host()
A, B, C = 'A' * 32, '1' * 32, '2' * 32

def swarmer(name, *chunks):
    return ('{ file_size = 4000000 file_name = "temp/%s" file_disk_allocation_bitmap = "0101" '
            'file_chunk_sizes = [%s] }' % (name, ';'.join(chunks)))

def download(network, name, swarmer, primary='true', **fields):
    return ('{ file_network = %s file_size = 4000000 file_state = Downloading file_filename = "%s" '
            'file_age = 798708754 file_primary = %s file_swarmer = "temp/%s" %s }'
            % (network, name, primary, swarmer, ' '.join('%s = "%s"' % f for f in fields.items())))

def friend(network, name):
    return ('{ client_network = %s client_name = %s client_addr = ("198.51.100.1", 4662) '
            'client_md4 = "%s" }' % (network, name, C))

def server(network, ip, **fields):
    return ('{ server_network = %s server_addr = ("%s", 4661) server_name = "name-%s" %s }'
            % (network, ip, ip, ' '.join('%s = "%s"' % f for f in fields.items())))

core = Core('old', enable_fasttrack='true', enable_openft='true', enable_opennap='true', enable_soulseek='true', files={
    'files.ini': {
        'swarmers': '[%s; %s; %s]' % (swarmer(A, '1048576', '9728000'), swarmer('B' * 32, '1048576'),
                                      swarmer(B, '9728000')),
        'done_files': '[%s]' % download('OldNetwork', 'finished.bin', 'D' * 32),
        'files': '[%s; %s; %s; %s]' % (
            download('OldNetwork', 'merged-old.bin', A, file_chunks='0123', file_other='text'),
            download('OldNetwork', 'old.bin', 'B' * 32, file_chunks='3210'),
            download('Donkey', 'normal.bin', B, file_md4=B),
            # shares the data of the first one
            download('Donkey', 'merged.bin', A, 'false', file_md4=C))},
    'servers.ini': {'known_servers': '[%s; %s; %s]' % (
        server('OldNetwork', '198.51.100.11', server_other='text'), server('OldNetwork', '198.51.100.12'),
        server('Donkey', '198.51.100.13'))},
    'friends.ini': {'friends': '[%s; %s]' % (friend('OldNetwork', 'oldfriend'), friend('Donkey', 'goodfriend'))}})

def saved():
    files, friends = ''.join(open(core.path('files.ini'))), ''.join(open(core.path('friends.ini')))
    swarmers = files.split('done_files')[0]
    for text in ('"finished.bin"', '"merged-old.bin"', '"old.bin"', '"normal.bin"', '"merged.bin"',
                 '0123', '3210', 'file_other = text'):
        check('%s is saved once' % text, len(re.findall(r'%s\b' % text if text[0] != '"'
              else '_filename = ' + text, files)) == 1 or text in ('0123', '3210') and text in files, files)
    for name in A, 'B' * 32, B:
        check('swarmer %s... is saved once' % name[:4], swarmers.count('temp/' + name) == 1, swarmers)
    check('swarmers with their bitmaps', swarmers.count('0101') >= 2, swarmers)
    servers = ''.join(open(core.path('servers.ini')))
    check('servers are saved once', [servers.count('"198.51.100.1%d"' % n) for n in (1, 2, 3)] == [1, 1, 1]
          and servers.count('server_network = OldNetwork') == 2 and 'server_other = text' in servers, servers)
    check('friends are saved', 'oldfriend' in friends and 'goodfriend' in friends, friends)

for start in 'first', 'second':
    core.start()
    downloads = core.admin('vd')
    check('%s start: the downloads of its networks' % start,
          'normal.bin' in downloads and 'old.bin' not in downloads and 'merged' not in downloads, downloads)
    check('%s start: the friends of its networks' % start, 'goodfriend' in core.admin('friends'), core.admin('friends'))
    servers = core.admin('vma')
    check('%s start: the servers of its networks' % start,
          '198.51.100.13' in servers and '198.51.100.11' not in servers, servers)
    log = core.log()
    check('%s start: says it once for the servers' % start,
          log.count('network OldNetwork: its 2 servers are not loaded') == 1, log[-1500:])
    check('%s start: says it' % start, log.count('no support for the network OldNetwork') == 5
          and 'merged.bin is merged with a download that is not loaded' in log, log[-1500:])
    # no core has Soulseek, see docs/developers/Unbuilt-modules.md
    off = 'enable_soulseek is turned off: this core was built without this network'
    options = core.admin('voo enable_soulseek')
    check('%s start: its switch is off' % start, re.search(r'enable_soulseek\W.*false', options), options)
    check('%s start: the log says it only the first time' % start, log.count(off) == (start == 'first'), log[-1500:])
    if start == 'second':
        text = "Can't set enable_soulseek: this core was built without this network"
        check('console: it is not turned on', text in core.admin('set enable_soulseek true'))
        page = core.web('admin', '/submit?setoption=q&option=enable_soulseek&value=true')
        check('web: it is not turned on', text in page, page)
        for version in 42, 45:
            gui = core.gui('admin', version)
            messages = gui.send(gui_message(28, string('enable_soulseek'), string('true')))
            check('GUI %d: it is not turned on' % version, 'Failure: ' + text in console(messages)
                  and refusals(messages) == ([(28, 3, -1, 'enable_soulseek', text)] if version == 45 else []), messages)
            gui.sock.close()
        # version 45: one more byte in the messages of the options
        def options(version):
            """{(opcode, name of the option): (all the message, what is after the fields of 44)}"""
            gui, result = core.gui('admin', version), {}
            for op, d in gui.first:
                if op in (36, 38):
                    texts, pos = [], 0
                    for _ in range(7):
                        n = struct.unpack('<H', d[pos:pos + 2])[0]
                        texts.append(d[pos + 2:pos + 2 + n].decode('latin1'))
                        pos += 2 + n
                    result[op, texts[2]] = d, d[pos + 1:]
            gui.sock.close()
            return result
        old, new = options(44), options(45)
        check('GUI 44: the options are as before', old and not any(end for _, end in old.values()),
              [o for o, (_, end) in old.items() if end])
        check('GUI 45: the same options, with one more byte', old.keys() == new.keys()
              and all(new[o][0][:-1] == old[o][0] and len(new[o][1]) == 1 for o in old),
              [o for o in new if o not in old or new[o][0][:-1] != old[o][0]])
        missing = {name for (_, name), (_, end) in new.items() if end != b'\0'}
        check('GUI 45: says which ones are of networks that are not here',
              'enable_soulseek' in missing and missing <= {'enable_soulseek', 'enable_fasttrack'}
              and all(new[36, name][1] == b'\1' for name in missing), missing)
        check('GUI 45: some options of each kind', {op for op, _ in new} == {36, 38} and len(new) > 200, len(new))
        check('it can be set to false', 'value changed' in core.admin('set enable_soulseek false'))
        check('a network that is built is turned on', 'value changed' in core.admin('set enable_directconnect true'))
    core.stop()
    saved()
    with open(core.path('downloads.ini')) as f:
        check('%s start: the switch is saved' % start, re.search(r'^ *enable_soulseek = false', f.read(), re.M))
finish()
