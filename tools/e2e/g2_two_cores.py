"""Gnutella2 between two cores, each one with its own simulated hub: what one shares, the other finds
and downloads, and the files are compared. The cores need --enable-gnutella2."""
import os
from g2_pair import *

# the core asks for blocks of 1 MB, and the tigertree has them too: sizes around them
SIZES = {'tiny': 1, 'small': 1000, 'exact': 2 * MB, 'onemore': 2 * MB + 1, 'oneless': 3 * MB - 1, 'big': 20 * MB + 12345}
data = {name: os.urandom(size) for name, size in SIZES.items()}
back = {'return': os.urandom(4 * MB + 321)}
pushed = {'pushed': os.urandom(5 * MB + 77)}
start(dict(data, **pushed), back)

download(two, *data)
download(one, *back)
compare(two, data, 90)
compare(one, back, 60)
check('nobody needed a push', not [p for p in passed if p[0] == 'PUSH'], passed[-5:])

# now nobody can connect to the first one: it tells an address where there is no host
one.admin('set client_ip 10.99.0.7')
download(two, 'pushed')
compare(two, pushed, 90)
check('with a push, that comes to the hub of who shares it', ('PUSH', HUBS[0], 'udp') in passed, passed[-5:])
stop()
