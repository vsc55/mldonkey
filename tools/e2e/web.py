"""The token of the links and forms in all the pages, requests of other sites and of scripts"""
import html, os, re, shutil, sys
from core import *

one_host()
here = os.path.dirname(os.path.abspath(__file__))
core = Core('core', allow_local_network='false')
themes = core.path('html_themes')
shutil.copytree(os.path.join(here, '..', '..', 'distrib', 'html_themes'), themes)
core.start()
core.passwords.update(ann='pw')
core.admin('groupadd g false', 'useradd ann pw g', 'n 192.0.2.7',
           'dllink ed2k://|file|file1.bin|20000000|%s|/' % ('0123456789abcdef' * 2),
           'startbt ' + torrent(core.path('t.torrent'), 'dir', files=[['a', 'b'], ['c']]))
US = 'http://%s:%d/' % (core.ip, WEB)
BROWSER = 'Referer: ' + US
def page(path, user='admin', *headers):
    return core.web(user, path, *(headers or (BROWSER,)))
def status(answer):
    return answer.split(' ')[1] if ' ' in answer else answer
def token(user='admin'):
    m = re.search(r'[?&]token=([0-9a-f]+)', page('/i.js', user) + page('/commands.html', user))
    return m.group(1) if m else ''

OURS = r'(?:submit|files|results|filter|wap\.wml)'
def bad_links(text):
    """the links to our pages and forms without a token"""
    body = text.split('\r\n\r\n', 1)[-1]
    links = [body[m.start():m.start() + 60] for m in re.finditer(r'''["'=]/?%s\?''' % OURS, body)
             if not re.match(r'token=[0-9a-f]{32}&', body[m.end():])]
    return links + [f for f in re.findall(r'''(?i)<form[^>]*>.{0,90}''', body)
                    if re.search(r'''(?i)action=\\?["']?/?%s["' >]''' % OURS, f)
                    and not re.search(r'><input type=hidden name=token value=[0-9a-f]{32}>', f)]

print('-- requests')
T = token()
check('there is a token', len(T) == 32, T)
check('one for each user', token('ann') not in ('', T))
SET = '/submit?%sq=set+max_hard_upload_rate+%d'
def value():
    return re.search(r'max_hard_upload_rate\D*?(\d+)', core.admin('voo max_hard_upload_rate')).group(1)
for i, (what, path, headers, done) in enumerate((
        ('a link of our pages', 'token=%s&' % T, [BROWSER], True),
        ('without Referer', 'token=%s&' % T, ['Accept: *'], True),
        ('without the token', '', [BROWSER], False),
        ('with nothing', '', ['Accept: *'], False),
        ('with a wrong token', 'token=%s&' % ('0' * 32), [BROWSER], False),
        ('with the token of another user', 'token=%s&' % token('ann'), [BROWSER], False),
        ('a script', '', ['X-MLDonkey-Request: 1'], True),
        ('another site', '', ['Referer: http://evil.example/'], False),
        ('another site with the token', 'token=%s&' % T, ['Origin: http://evil.example'], False),
        ('another site with the header', '', ['Origin: http://evil.example', 'X-MLDonkey-Request: 1'], False))):
    r = page(SET % (path, 50 + i), 'admin', *headers)
    check(what, (value() == str(50 + i)) == done and (status(r) == '200') == done, (value(), r[:300]))
r = page(SET % ('', 77))
link = re.search(r'href="(\?[^"]*)"', r)
check('the page of the confirmation has a link', link, r)
if link:
    r = page('/submit' + html.unescape(link.group(1)))
    check('that does it', value() == '77', r[:300])
r = core.web('admin', '/')
check('no token for other sites', 'Referrer-Policy: same-origin' in r, r[:400])
for script in '/i.js', '/di.js':
    r = core.web('admin', script)
    check('another site can not load %s' % script, status(r) == '200' and
          'Cross-Origin-Resource-Policy: same-origin' in r.split('\r\n\r\n')[0], r[:400])
check('the page without arguments', status(page('/files')) == '200')

print('-- the links of the pages')
COMMANDS = '''vd;vd 1;vd 2;vm;vma;vo;voo;voo 1;voo 8;options;users;shares;friends;help;longhelp;upstats;
uploaders;downloaders;vs;vr;xs;view_custom_queries;vwi;vcal;stats;client_stats;bw_stats;sysinfo;
version;message;message_log;commit;scan_temp;html_theme;dchubs;dcusers;ovstats;kad_stats;
debug_dir;print_torrent 2;torrents;block_list;c'''.replace('\n', '').split(';')
FILES = ['/', '/commands.html', '/noframe.html', '/oneframe.html', '/multidllink.html',
         '/complex_search.html', '/files', '/i.js', '/di.js', '/wap.wml']
def all_pages(name):
    T = token()
    paths = FILES + ['/submit?token=%s&q=%s' % (T, c.replace(' ', '+')) for c in COMMANDS]
    paths += ['/submit?token=%s&custom=%s' % (T, q) for q in ('Complex+Search', 'Album+Search')]
    answers = [(p, page(p)) for p in paths]
    failed = [(p, status(a)) for p, a in answers if status(a) != '200']
    check(name + ': all the pages', not failed, failed)
    bad = [(p, bad_links(a)[:3]) for p, a in answers if bad_links(a)]
    check(name + ': all the links and forms have the token', not bad, bad)
    links = {html.unescape(l) for p, a in answers
             for l in re.findall(r'(?i)href="?/?(%s\?[^"\s>]*)' % OURS, a)}
    print('     %d pages, %d links' % (len(answers), len(links)))
    # that change nothing that matters here
    links = sorted(l for l in links if re.search(r'q=(v|help|upstats|files|version|xs)', l))[:40]
    failed = [(l, status(page('/' + l))) for l in links]
    failed = [f for f in failed if f[1] != '200']
    check(name + ': %d links work' % len(links), links and not failed, failed)

all_pages('html_mods')
core.admin('set html_mods false')
all_pages('old')
for theme in sorted(os.listdir(themes)):
    core.admin('set html_mods %s' % ('false' if theme == 'old' else 'true'), 'set html_mods_theme ' + theme)
    all_pages('theme ' + theme)

print('-- options')
core.admin('set http_check_token false')
check('no tokens', token() == '')
bad = bad_links(page('/commands.html')) + bad_links(page('/i.js'))
check('this test sees the links and forms without it', len(bad) > 1
      and any('<form' in b.lower() for b in bad), bad)
r = page(SET % ('', 88))
check('the Referer is enough', value() == '88', r[:300])
r = page(SET % ('', 89), 'admin', 'Accept: *')
check('without it, not', value() == '88', r[:300])
link = re.search(r'href="(\?[^"]*)"', r)
r = page('/submit' + html.unescape(link.group(1))) if link else r
check('the confirmation does it', value() == '89', r[:300])
core.admin('set http_check_token true')
old = token('ann')
core.telnet('ann', 'passwd pw2')
core.passwords['ann'] = 'pw2'
check('another token after a new password', token('ann') not in ('', old))
core.stop()
finish()
