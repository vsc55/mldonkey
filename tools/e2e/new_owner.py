"""A download whose owner or group changes: who sees it now gets it in the GUI that is already connected"""
from core import *

one_host()
core = Core('core').start()
core.passwords.update(ann='pw1', bob='pw2', eve='pw3')
core.admin('groupadd g false', 'groupadd h false', 'groupadd k false',
           'useradd ann pw1 g', 'useradd bob pw2 h', 'useradd eve pw3 h', 'usergroupadd ann k', 'usergroupadd eve k')
core.admin('dllink ed2k://|file|owned.bin|20000000|%s|/' % ('0123456789abcdef' * 2))
number = re.search(r'\[.*?(\d+)\s*\].*owned', core.admin('vd'))
if not check('the download of admin', number, core.admin('vd')):
    sys.exit(finish())
number = number.group(1)
users = 'admin', 'ann', 'bob', 'eve'
guis = {u: core.gui(u, 45) for u in users}

def files(messages):
    """the descriptions of the download (message 52)"""
    return [d for op, d in messages if op == 52 and d[:4] == int32(int(number))]
def step(what, command, expected):
    for g in guis.values():
        g.read(.2)
    answer = core.admin(*command)
    time.sleep(1)
    got = {u for u, g in guis.items() if files(g.read())}
    check(what, got == expected, (got, answer))

check('at first only admin sees it', [u for u in users if files(guis[u].first)] == ['admin'])
step('a new owner', ['chown ann ' + number], {'admin', 'ann'})
step('another one: also who is in its group', ['chown bob ' + number], {'admin', 'bob', 'eve'})
step('no group', ['chgrp none ' + number], {'admin', 'bob'})
step('a group again', ['chgrp h ' + number], {'admin', 'bob', 'eve'})
step('a change that is refused', ['chgrp g ' + number], set())
new = core.gui('ann', 45)
check('the owner of before does not see it', not files(new.first))
core.stop()
finish()
