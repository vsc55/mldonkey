"""Packets of Gnutella2, for the simulated hubs"""
import base64, socket, struct, zlib

def address(a, port):
    return socket.inet_aton(a) + struct.pack('<H', port)

def packet(name, payload=b'', *children):
    body = b''.join(children) + (b'\0' + payload if children and payload else payload)
    return (struct.pack('<BH', 0x80 | (len(name) - 1) << 3 | (4 if children else 0), len(body)) +
            name.encode() + body)

def parse(data):
    """the first packet, as (name, payload, {name of the child: [child]}), and what follows it"""
    length = data[0] >> 6
    start = 1 + length + (data[0] >> 3 & 7) + 1
    if len(data) < start:
        return None, data
    end = start + int.from_bytes(data[1:1 + length], 'little')
    if len(data) < end:
        return None, data
    name, body, children = data[1 + length:start].decode(), data[start:end], {}
    if data[0] & 4:
        while body and body[0]:
            child, body = parse(body)
            children.setdefault(child[0], []).append(child)
        body = body[1:]
    return (name, body, children), data[end:]

def table_words(sent, *names):
    """whether a client has each of these words, with the QHT packets that it sent.
    As Shareaza does it: a patch changes the bits that are set in it"""
    sent = list(sent)
    while sent and sent[-1][0] != 1:
        sent.pop()
    if not sent:
        return None
    if sent[-2] != struct.pack('<BIB', 0, 1 << 20, 1) or sent[-1][:5] != b'\1\1\1\1\1':
        return sent[-2:]
    table = zlib.decompress(sent[-1][5:])
    def bit(name):
        n = 0
        for i, c in enumerate(name.lower().encode()):
            n ^= c << 8 * (i % 4)
        n = (n * 0x4F1BBCDC & 0xffffffff) >> 12
        return table[n >> 3] >> (n & 7) & 1
    return [bit(name) for name in names]

def urn(sha1):
    return 'urn:sha1:' + base64.b32encode(sha1).decode()
