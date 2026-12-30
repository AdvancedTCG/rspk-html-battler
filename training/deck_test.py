"""MINE='[deck numbers]' deck_test.py SECONDS AI...: each AI with the decks that have those numbers against BASE with the other tournament decks"""
import sys,os,random,time,math,multiprocessing as mp,json,vs,rules as R
H=eval(__import__("os").environ["MINE"]);O=[10,13,15,16,39,40,41,42,45,47,54,55,61,65]
def main():
    y=vs.K.packed(vs.brain(os.environ.get('BASE','net:'+vs.F+'/true.net:trust=8')));xs=[(s,vs.K.packed(vs.brain(s))) for s in sys.argv[2:]];print(len(H),'decks')
    for s,x in xs:
        r=random.Random(1);t=time.time();w=[]
        def jobs():
            while time.time()-t<float(sys.argv[1]): yield y,x,r.choice(O),r.choice(H),r.getrandbits(32),1
        with mp.Pool(4,vs.init,(vs.F,vs.NETS)) as P:
            for o in P.imap_unordered(one,jobs(),1): w.append(o)
        m=sum(w)/len(w);print('%-50s %.1f%% +-%.1f of %d'%(s,100*m,196*math.sqrt(m*(1-m)/len(w)),len(w)),flush=True)
def one(j):
    import struct
    y,x,a,b,s,n=j;K=vs.K;side=s&1;h=struct.pack("<I4B",s,1,1,0,0)
    r=K.RUN.play(h+(y+x+K.CARDS[a]+K.CARDS[b] if side else x+y+K.CARDS[b]+K.CARDS[a]),False)
    return .5 if r is None or r[0] not in(0,1) else float(r[0]==side)
main()
