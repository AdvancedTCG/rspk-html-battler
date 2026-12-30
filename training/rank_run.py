"""rank.py SECONDS AI SEED OUT: duels between random Limitless decks, both sides the same AI"""
import sys,json,random,time,multiprocessing as mp,vs
def main():
    X=vs.K.packed(vs.brain(sys.argv[2]));L=json.load(open('lim.json'));r=random.Random(int(sys.argv[3]));t=time.time()
    def jobs():
        while time.time()-t<float(sys.argv[1]): yield X,X,r.choice(L),r.choice(L),r.getrandbits(32),1
    with mp.Pool(4,vs.init,(vs.F,vs.NETS)) as P: o=[(q[0],q[1],q[2][0]) for w in P.imap_unordered(vs.job,jobs(),1) for q in w]
    json.dump(o,open(sys.argv[4],'w'));print(len(o))
main()
