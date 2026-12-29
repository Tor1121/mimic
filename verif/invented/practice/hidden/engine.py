"""Practice-only encoders and decoders. Masks are complete sets of low pins."""
from levels import names, levels
specs = {}

def edges(t, spans):
    for mask, duration in spans:
        yield t, mask
        t += duration
    yield t, 0

def fits(span, mask, lo, hi):
    return span[0] == mask and lo <= span[1] <= hi

def read_header(a, spans, d):
    if not spans or not fits(spans[0], a.lead[d], *a.headers[d]):
        return None
    return a.unit(spans[0][1])

def terminal(a, span, d=0):
    return fits(span, a.seal[d], *a.closing)

def decode(a, spans, d):
    if len(spans) < 5:
        return None
    u = read_header(a, spans, d)
    if u is None or not terminal(a, spans[-1], d):
        return None
    return a.unpack_runs(spans[1:-1], d, u)

class Protocol:
    def __init__(self):
        self.name = names[self.id-1]
        self.level = levels[self.id-1]
        self.hard = self.level == 'hard'

    def route_answer(self, x, spans, inverse=False):
        return spans

    def frame(self, x, d, pick, kind='ok'):
        head = pick(*(self.unknown if kind=='unknown' else self.headers[d]))
        runs = self.runs(self.pack(x,d,kind=='check'), d, self.unit(head), pick, kind)
        if kind == 'timing':
            runs[1] = (runs[1][0], self.illegal)
        if kind == 'short':
            # Keep a partial body, then release from a nonzero mask.
            j = max(2,len(runs)//2)
            while not runs[j-1][0]:
                j -= 1
            return [(self.lead[d], head)] + runs[:j]
        return [(self.lead[d], head)] + runs + [(self.seal[d], pick(*self.closing))]

    def relabel(self, spans):
        if spans and fits(spans[0], self.lead[0], *self.unknown):
            return [(self.lead[0], self.headers[0][0])] + spans[1:]
        return spans

class Lane(Protocol):
    id = 1
    wires = 'A'
    lead = seal = (1,1)
    quiet = 48000
    headers = ((7400,7800),(8800,9200))
    unknown = (10000,10300)
    closing = (5100,5500)
    illegal = 1400
    turn = (11000,28000)

    def initial(self): return None
    def unit(self, duration): return 1
    def window(self, x): return self.turn

    def apply(self, s, x):
        return [(5*b+3*(i+1)) % 256 for i,b in enumerate(x)], None

    def pack(self, x, d, bad=False):
        c = (173+len(x)+7*d-sum(x)) % 256
        return [len(x), *x, c ^ int(bad)]

    def runs(self, coded, d, u, pick, kind):
        result = [(0,pick(2100,2350))]
        for b in coded:
            for shift in (6,4,2,0):
                v = (b >> shift) & 3
                for j in range(v+1):
                    result.append((1,pick(1000,1280)))
                    result.append((0,pick(3200,3600) if j==v else pick(1000,1280)))
        return result

    def unpack_runs(self, runs, d, u):
        if not fits(runs[0],0,2100,2350) or len(runs)%2==0:
            return None
        result = []
        count = bits = byte = 0
        for j in range(1,len(runs),2):
            if not fits(runs[j],1,1000,1280): return None
            count += 1
            if count>4: return None
            space = runs[j+1]
            if fits(space,0,1000,1280): continue
            if not fits(space,0,3200,3600): return None
            byte = 4*byte + count-1
            count = 0
            bits += 2
            if bits==8:
                result.append(byte)
                byte = bits = 0
        if count or bits or not 3<=len(result)<=34: return None
        x = result[1:-1]
        if self.pack(x,d)==result: return x

class Ridge(Protocol):
    id = 2
    wires = 'ABCD'
    lead = (8,1,2)
    seal = (12,5,10)
    quiet = 7200
    headers = ((2880,3207), (2880,3207), (2880,3207))
    unknown = (3800,3950)
    closing = (2060,2220)
    illegal = 620
    turn = (650,2100)
    reverse = (800,2250)
    marker = 15

    def unit(self, duration): return duration//8
    def initial(self): return 19
    def window(self, x):
        return tuple(t+100*(x[0]&3) for t in self.turn)

    def apply(self, s, x):
        out = []
        for i,b in enumerate(x):
            out.append(((b+s)&255) ^ i)
            s = (3*s+b+1) % 251
        return out,s

    def receipt(self, y):
        return [(sum(y)+3*y[-1]+len(y))%256]

    def pack(self, x, d, bad=False):
        c = 11+29*d
        for j,b in enumerate(x):
            c = (5*c+(j+1)*b+13) % 251
        return [*x,c ^ int(bad)]

    def runs(self, coded, d, u, pick, kind):
        if kind=='unknown':
            u = 360
        pattern = [(0,2)]
        for j,b in enumerate(coded):
            word = []
            for i in range(4):
                v = (b>>(2*i)) & 3
                mask = (4 if i%2==0 else 8) | (v ^ (j%4))
                word.append((mask,1))
            if j==1 and kind=='repair':
                # Stop midway through this byte. The retry overwrites its prefix.
                pattern.extend([word[0],(word[1][0],3),(15,4)])
            if j==0 and kind=='restart':
                pattern.append((15,4))
            pattern.extend(word)
            pattern.append((3,2))
        return [(m,pick(u*k,u*k+45)) for m,k in pattern]

    def unpack_runs(self, runs, d, u):
        if not fits(runs[0],0,2*u,2*u+45): return None
        result = []
        partial = []
        # A separator commits one byte. Defer malformed partials until separator
        # so that the requester can erase a damaged prefix in flight.
        for span in runs[1:]:
            if fits(span,15,4*u,4*u+45):
                if d or not 1<=len(partial)<=3: return None
                partial = []
            elif span[0]==3:
                if len(partial)!=4 or not fits(span,3,2*u,2*u+45): return None
                byte=0
                for i,(mask,duration) in enumerate(partial):
                    if (mask & ~3)!=(4 if i%2==0 else 8): return None
                    if not u<=duration<=u+45: return None
                    byte |= ((mask&3) ^ (len(result)%4)) << (i*2)
                result.append(byte)
                partial=[]
            else:
                if span[0] in (0,15) or len(partial)>=4: return None
                partial.append(span)
        if partial or not 2<=len(result)<=33: return None
        if d==2 and len(result)!=2: return None
        x=result[:-1]
        if self.pack(x,d)==result: return x
