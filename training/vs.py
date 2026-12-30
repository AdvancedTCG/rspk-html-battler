"""vs.py A B SECONDS [procs] [mode same|mixed]: A and B are brain files or net:FILE[:key=value...]. Share of duels that A wins, sides and decks swapped"""
import sys,os,json,time,math,struct,random;ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));sys.path[:0]=[ROOT,ROOT+'/engine'];os.environ.setdefault('DECKS','all.txt')
import multiprocessing as mp,chains as K,rules as R,duels
F=os.environ.get('ENGINE',ROOT+'/engine/rspk');NETS=[]
def brain(s):
    if s=='stock': return list(duels.whole(duels.STOCK))
    if s=='champ': return list(duels.whole(json.load(open(F+'/start.json'))))
    if s.endswith('.json'): return list(duels.whole(json.load(open(s))))
    b=list(duels.whole(json.load(open(F+'/start.json'))));p=s.split(':')
    if p[0]=='net':
        if p[1] not in NETS: NETS.append(p[1])
        b[duels.USE_JUDGE]=-1-NETS.index(p[1]);p=p[2:]
    else: p=p[1:]
    for q in p:
        k,v=q.split('=');b[(duels.THINK+['width','depth','budget','guesses','finalists','playouts','trust','chance','chain'].index(k)) if not k.isdigit() else int(k)]=int(v)
    return b
def init(f,n): duels.NETS[:]=n;K.init(f)
def job(j):
    x,y,a,b,s,n=j;w=[]
    for q in((a,b),(b,a)) if a!=b else((a,b),):
        z=[]
        for g in range(n):
            side=g&1;h=struct.pack("<I4B",(s+g*0x9E3779B1)&0xFFFFFFFF,1,1,0,0)
            r=K.RUN.play(h+(y+x+K.CARDS[q[1]]+K.CARDS[q[0]] if side else x+y+K.CARDS[q[0]]+K.CARDS[q[1]]),False)
            z.append(.5 if r is None or r[0] not in(0,1) else float(r[0]==side))
        w.append((q[0],q[1],z,r is None))
    return w
def bo(w,n):
    a=b=0
    for x in w[:n]:
        a+=x;b+=1-x
        if a>n/2 or b>n/2: break
    return .5 if a==b else float(a>b)
def run(A,B,sec,procs=4,mode='same',n=2,seed=None):
    X,Y=brain(A),brain(B);X,Y=K.packed(X),K.packed(Y);r=random.Random(seed);D=range(len(R.DECKS));t=time.time()
    def jobs():
        while time.time()-t<sec:
            a=r.choice(D);yield X,Y,a,a if mode=='same' else r.choice(D),r.getrandbits(32),n
    with mp.Pool(procs,init,(F,NETS)) as P: return [q for w in P.imap_unordered(job,jobs(),1) for q in w]
def show(name,out,t):
    f=lambda v:'%.1f+-%.1f'%(100*sum(v)/len(v),196*math.sqrt(sum((x-sum(v)/len(v))**2 for x in v))/len(v))
    d=[x for q in out for x in q[2]];s=name+': %d duels %s'%(len(d),f(d))
    if len(out[0][2])>=5: s+=' bo3 %s bo5 %s'%(f([bo(q[2],3) for q in out]),f([bo(q[2],5) for q in out]))
    print(s,'(%.0f duels/s, %d crashed)'%(len(d)/t,sum(q[3] for q in out)),flush=True)
if __name__=='__main__':
    A,B,sec=sys.argv[1:4];p=int(sys.argv[4]) if len(sys.argv)>4 else 4;m=sys.argv[5] if len(sys.argv)>5 else 'same';n=int(sys.argv[6]) if len(sys.argv)>6 else 2
    show(A+' v '+B+' '+m,run(A,B,float(sec),p,m,n),float(sec))
