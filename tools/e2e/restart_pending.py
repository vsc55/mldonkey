"""The options that are only read when the core starts: which ones they are, and the ones that wait for a restart"""
from core import *

one_host()
core = Core('core', create_mlsubmit='false')
core.start()
PORT = 'BT-client_port'
core.passwords['user'] = 'user'
core.admin('useradd user user')

def options(gui):
    """{(opcode, name of the option): (the message, what is after the fields of 45)}"""
    result = {}
    for op, d in gui.first:
        if op in (36, 38):
            f = Fields(d)
            texts = [f.text() for _ in range(7)]
            f.pos += 2  # expert option, availability
            result[op, texts[2]] = d, f.rest()
    return result

def lists(messages):
    result = []
    for op, d in messages:
        if op == 63:
            f = Fields(d)
            result.append(f.list(lambda: (f.text(), f.text(), f.text())))
            check('nothing more after the list', f.rest() == b'', d)
    return result

def told(what, expected):
    """all the lists that the GUI gets, until there is nothing more"""
    messages = []
    until(lambda: messages.extend(gui.read()) or lists(messages), 10, .1)
    check(what, lists(messages) == expected, lists(messages))
    return messages

gui, old, user = core.gui('admin', 46), core.gui('admin', 45), core.gui('user', 46)
new, before = options(gui), options(old)
check('GUI 46: the same options as 45, with one more byte', before and new.keys() == before.keys()
      and all(new[o][0][:-1] == before[o][0] and new[o][1] in (b'\0', b'\1') for o in new)
      and not any(end for _, end in before.values()))
marked = {name for (_, name), (_, end) in new.items() if end == b'\1'}
missing = {'http_port', 'telnet_port', 'gui_port', 'http_bind_addr', 'client_bind_addr', 'run_as_user', PORT,
            'DC-client_port', 'create_mlsubmit'} - marked
check('the ports and addresses are only read when it starts', not missing, missing)
check('the ones that are used at once are not', not marked & {
    'save_options_delay', 'download_sample_rate', 'ED2K-remove_old_servers_delay', 'BT-dht_port',
    'max_hard_upload_rate', 'enable_bittorrent', 'client_name'}, marked)
opcodes = [op for op, _ in gui.first]
check('after the login: an empty list, after all the options', lists(gui.first) == [[]]
      and opcodes.index(63) > max(i for i, op in enumerate(opcodes) if op in (36, 38)))
check('GUI 45 and who is not an admin: nothing', not lists(old.first) + lists(user.first))
check('console: nothing waits', 'No option waits for a restart' in core.admin('restart_pending'))
check('web: no warning', 'restartTable' not in core.web('admin', '/submit?q=voo+changed'))

port, interval = (PORT, '6882', '16882'), ('share_scan_interval', '30', '45')
gui.sock.sendall(gui_message(28, string(PORT), string('16882')))
messages = told('a change from a GUI', [[port]])
opcodes = [op for op, _ in messages]
check('its new value comes before', 1 in opcodes and opcodes.index(1) < opcodes.index(63), opcodes)
core.web('admin', '/submit?setoption=q&option=share_scan_interval&value=45')
told('a change from the web', [[interval, port]])
core.admin('set create_mlsubmit true', 'set max_hard_upload_rate 7')
mlsubmit = ('create_mlsubmit', 'false', 'true')
both = sorted([interval, mlsubmit, port])
messages = []
until(lambda: messages.extend(gui.read()) or lists(messages), 10, .1)
check('a change from the console, and one that does not wait', [sorted(l) for l in lists(messages)] == [both],
      lists(messages))

out = core.admin('restart_pending')
check('console: shows them', all('%s = %s (in use: %s)' % (name, value, used) in out for name, used, value in both), out)
for page in 'restart_pending', 'voo', 'voo+2':
    out = core.web('admin', '/submit?q=' + page)
    check('web: %s shows them' % page, all(
        re.search('>%s</td><td class="sr">%s</td><td class="sr">%s</td>' % o, out) for o in both), out[-2500:])
check('another user: the command is not for them', 'not allowed' in core.telnet('user', 'restart_pending'))

late = core.gui('admin', 46)
check('a GUI that connects later', [sorted(l) for l in lists(late.first)] == [both], lists(late.first))
late.sock.close()

core.admin('set create_mlsubmit false', 'set share_scan_interval 30')
told('the old values again', [[port]])
check('GUI 45 and who is not an admin: still nothing', not lists(old.read()) + lists(user.read()))
for g in gui, old, user:
    g.sock.close()
core.stop()
core.start()
gui = core.gui('admin', 46)
check('after the restart the list is empty', lists(gui.first) == [[]], lists(gui.first))
check('and the new port is used', '16882' in core.admin('portinfo'))
gui.sock.close()
core.stop()
finish()
