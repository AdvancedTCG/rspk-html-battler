"""five_test.py SECONDS AI...: skill with the five set-up decks: each AI against n6w, both with one of the five (or MODE=field: the five against 37 other tournament decks)"""
import sys,os,random,time,math,multiprocessing as mp,json,vs
FIVE=[38,43,49,53,66];REST=[int(k) for k in json.load(open('human42.json')) if int(k) not in FIVE];BASE=os.environ.get('BASE','net:'+vs.F+'/true.net:trust=8')
def main():
    def packed(s):
        return vs.K.packed(vs.brain(s))
    y=vs.K.packed(vs.brain(BASE));xs=[(s,packed(s)) for s in sys.argv[2:]];field=os.environ.get('MODE')=='field'
    for s,x in xs:
        r=random.Random(1);t=time.time();w=[];by={}
        def jobs():
            while time.time()-t<float(sys.argv[1]): yield x,y,r.choice(FIVE),r.choice(REST if field else FIVE),r.getrandbits(32),2
        with mp.Pool(4,vs.init,(vs.F,vs.NETS)) as P:
            for o in P.imap_unordered(vs.job,jobs(),1):
                if field: w.append(sum(o[0][2])/2);by.setdefault(o[0][0],[]).append(w[-1])
                else: v=[a for q in o for a in q[2]];w.append(sum(v)/len(v))
        m=sum(w)/len(w);v=sum((a-m)**2 for a in w)/len(w);print('%-60s %.1f%% +-%.1f of %d'%(s,100*m,196*math.sqrt(v/len(w)),len(w)),{k:round(100*sum(q)/len(q)) for k,q in by.items()},flush=True)
main()
