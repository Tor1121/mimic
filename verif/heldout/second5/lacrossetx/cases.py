import test_lacrossetx as t


def run(check, pairs, listen):
    body = '0AA0301901'
    row = body + format(sum(int(n, 16) for n in body) % 16, 'X')
    check(t.signal(t.bits(row)), t.signal(t.bits(body + '0')),
          [dict(model='LaCrosse-TX5U', id=1, rain_raw=25, rain_in=.262, mic='PARITY')])
