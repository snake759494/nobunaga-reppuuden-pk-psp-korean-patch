"""x264로 만든 영상을 원본 PMF 영상과 같은 H.264 문법으로 바꾼다.

원본의 AUD·SPS·PPS·SEI(HRD·타이밍 정보)를 프레임마다 그대로 쓰고,
슬라이스 헤더는 원본 헤더에서 slice_qp_delta만 새 값으로 바꿔 다시 쓴다.
CABAC 데이터는 바이트 정렬되어 있어 그대로 옮긴다(화질·디코드 결과 불변).
x264 조건: ref=1 weightp=0 bframes=0 slices=1 deblock=0,0, 크로마 QP 오프셋 0, IDR 위치가 원본과 같을 것."""
import re

def nals(f):
    p = [m.start() for m in re.finditer(b'\0\0\1', f)]
    out = []
    for a, b in zip(p, p[1:] + [len(f)]):
        out.append(f[a + 3:b].rstrip(b'\0') if b < len(f) else f[a + 3:].rstrip(b'\0'))
    return out

def unesc(b): return re.sub(b'\0\0\3(?=[\0-\3]|$)', b'\0\0', b, flags=re.S)
def esc(b):
    o = bytearray(); z = 0
    for c in b:
        if z >= 2 and c <= 3: o.append(3); z = 0
        o.append(c); z = z + 1 if c == 0 else 0
    if z: o.append(3)
    return bytes(o)

class R:
    def __init__(s, b): s.b = b; s.p = 0
    def u(s, n):
        v = 0
        for _ in range(n): v = v << 1 | (s.b[s.p >> 3] >> (7 - (s.p & 7)) & 1); s.p += 1
        return v
    def ue(s):
        n = 0
        while not s.u(1): n += 1
        return (1 << n) - 1 + s.u(n)
    def se(s):
        v = s.ue(); return (v + 1) // 2 if v & 1 else -(v // 2)

class Wr:
    def __init__(s): s.s = ''
    def u(s, n, v): s.s += format(v, '0%db' % n)
    def ue(s, v): b = bin(v + 1)[2:]; s.s += '0' * (len(b) - 1) + b
    def se(s, v): s.ue(2 * v - 1 if v > 0 else -2 * v)
    def align1(s):
        while len(s.s) % 8: s.s += '1'
        return int(s.s, 2).to_bytes(len(s.s) // 8, 'big')

def sps(n):
    r = R(unesc(n[1:])); r.u(24); r.ue(); fn = r.ue() + 4; poc = r.ue(); assert poc == 2, poc
    return {'fn': fn, 'refs': r.ue()}

def pps(n):
    r = R(unesc(n[1:])); r.ue(); r.ue(); d = {'cabac': r.u(1)}; r.u(1); assert r.ue() == 0
    d['l0'] = r.ue(); r.ue(); d['wp'] = r.u(1); r.u(2); d['qp'] = 26 + r.se(); r.se()
    d['cqp'] = r.se(); d['dbc'] = r.u(1); r.u(1); r.u(1); return d

def slice_hdr(n, S, P):
    """헤더 해석 → (필드, CABAC 데이터)"""
    t = n[0] & 31; ref = n[0] >> 5 & 3; b = unesc(n[1:]); r = R(b); d = {'nal': n[0]}
    d['first'] = r.ue(); d['type'] = r.ue(); r.ue(); d['fn'] = r.u(S['fn'])
    if t == 5: d['idr'] = r.ue()
    isP = d['type'] % 5 == 0
    assert isP or d['type'] % 5 == 2
    if isP:
        l0 = r.ue() if r.u(1) else P['l0']
        assert l0 == 0, '참조 2장 이상'
        assert r.u(1) == 0, '참조 목록 변경'
        assert not P['wp'], '가중 예측'
    if ref:
        if t == 5: d['mark'] = r.u(2)
        else: assert r.u(1) == 0, 'MMCO'
    if isP: d['cabac_init'] = r.ue()
    d['qp'] = P['qp'] + r.se()
    if P['dbc']:
        d['dbidc'] = r.ue()
        if d['dbidc'] != 1: assert (r.se(), r.se()) == (0, 0), '디블록 오프셋'
    while r.p & 7: assert r.u(1)
    return d, b[r.p >> 3:]

def convert(orig_frames, new_frames):
    assert len(orig_frames) == len(new_frames)
    out = []; S = P = NS = NP = None
    for k, (o, w) in enumerate(zip(orig_frames, new_frames)):
        head = osl = nsl = None
        on = nals(o)
        for n in on:
            t = n[0] & 31
            if t == 7: S = sps(n)
            elif t == 8: P = pps(n)
            elif t in (1, 5): assert osl is None; osl = n
        for n in nals(w):
            t = n[0] & 31
            if t == 7: NS = sps(n)
            elif t == 8: NP = pps(n)
            elif t in (1, 5): assert nsl is None; nsl = n
        assert NP['cqp'] == P['cqp'] and not P['dbc'] and P['cabac'] and NP['cabac'], (P, NP)
        od, _ = slice_hdr(osl, S, P); nd, data = slice_hdr(nsl, NS, NP)
        assert od['type'] % 5 == nd['type'] % 5, ('슬라이스 종류', k)
        h = Wr(); h.ue(0); h.ue(od['type']); h.ue(0); h.u(S['fn'], od['fn'])
        if od['nal'] & 31 == 5: h.ue(od['idr'])
        isP = od['type'] % 5 == 0
        if isP: h.u(1, 0); h.u(1, 0)
        if od['nal'] >> 5 & 3:
            if od['nal'] & 31 == 5: h.u(2, od['mark'])
            else: h.u(1, 0)
        if isP: h.ue(nd['cabac_init'])
        h.se(nd['qp'] - P['qp'])
        # 슬라이스 앞까지(AUD·SPS·PPS·SEI·시작 코드)는 원본 바이트 그대로
        j = o.rfind(b'\0\0\1' + osl[:8])
        out.append(o[:j + 3] + osl[:1] + esc(h.align1() + data))
    return out

if __name__ == '__main__':
    import sys
    from pmf import frames
    a = frames(open(sys.argv[1], 'rb').read()); b = frames(open(sys.argv[2], 'rb').read())
    open(sys.argv[3], 'wb').write(b''.join(convert(a, b)))
