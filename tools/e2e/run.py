#!/usr/bin/env python3
"""Run the end-to-end tests, each one in its own network namespace: see README.md"""
import argparse, os, shutil, subprocess, sys, tempfile, time

here = os.path.dirname(os.path.abspath(__file__))
TESTS = ['startup', 'permissions', 'sessions', 'accounts', 'passwords', 'web',
         'mails_and_peers', 'tracker', 'same_md4', 'magnet', 'slow_peer', 'natpmp', 'transfers', 'missing_network', 'hub_names',
         'merged_state', 'recheck', 'crash', 'killed', 'shared_changes',
         'file_format', 'https', 'https_trackers', 'https_web', 'no_tls', 'redirections', 'http_redirections', 'dc_shares', 'dc_hashes', 'dc_restart', 'overnet', 'used_ports',
         'network_state', 'finished_torrent',
         'console_messages', 'search_waiting', 'recover_temp', 'other_disk', 'two_networks',
         'http_downloads', 'pex', 'new_owner', 'client_program', 'waiting_sources', 'sha256', 'restart_pending',
         'server_state', 'trackers', 'torrent_file']

# with programs that have to be installed, or slow: only if they are named
OTHERS = ['ftp_ssh', 'amule', 'torrent_clients', 'pex_clients', 'direct_connect', 'gnutella', 'gnutella2', 'g2_two_cores', 'g2_cut',
          'saved_hubs']

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('tests', nargs='*', metavar='test', help=', '.join(TESTS + OTHERS))
parser.add_argument('--mlnet', default=os.path.join(here, '..', '..', 'mlnet'))
parser.add_argument('--keep', action='store_true', help='keep the directories of the cores')
args = parser.parse_args()
for t in args.tests:
    if t not in TESTS + OTHERS:
        parser.error('unknown test %s' % t)
if not os.access(args.mlnet, os.X_OK):
    parser.error('%s not found: run make first' % args.mlnet)

# its own mounts too: a test that fails leaves nothing mounted. And its own processes:
# the ones that a test leaves end with it, also if it is killed
namespace = ['unshare', *([] if os.geteuid() == 0 else ['-r']), '-n', '-m', '-p', '--fork', '--kill-child',
             '--mount-proc']
if subprocess.run(namespace + ['true']).returncode != 0:
    sys.exit('No namespaces: run it as root')

top = tempfile.mkdtemp(prefix='mldonkey-e2e-')
os.chmod(top, 0o711)  # gtk-gnutella runs as another user
began = time.time()
running = []
for t in args.tests or TESTS:
    d = os.path.join(top, t)
    os.mkdir(d)
    env = dict(os.environ, MLNET=os.path.realpath(args.mlnet), E2E_DIR=d)
    running.append((t, d, time.monotonic(), subprocess.Popen(
        namespace + [sys.executable, os.path.join(here, t + '.py')], env=env,
        stdout=open(os.path.join(d, 'output.txt'), 'w'), stderr=subprocess.STDOUT)))
bad = []
for t, d, start, p in running:
    try:
        status = p.wait(max(1, 240 - (time.monotonic() - start)))
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        status = 'timeout'
    # the time of its last line: the tests run at the same time
    seconds = os.stat(os.path.join(d, 'output.txt')).st_mtime - began
    print('=== %s: %s, %d s' % (t, 'ok' if status == 0 else 'FAILED (%s)' % status, seconds))
    with open(os.path.join(d, 'output.txt'), errors='replace') as f:
        lines = f.read().splitlines()
    # everything if it failed, only the total if not
    print('\n'.join(lines if status != 0 else
                    ['%d checks' % sum(l.startswith('ok ') for l in lines)] +
                    [l for l in lines if l.startswith('     ')]))
    if status != 0:
        bad.append(t)
if args.keep:
    print('directories: %s' % top)
else:
    shutil.rmtree(top)
sys.exit('failed: ' + ', '.join(bad) if bad else 0)
