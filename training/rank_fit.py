import sys,json,numpy as np,rules as R
o=[x for f in sys.argv[1:] for x in (json.load(open(f)) if not f.endswith('.done') else [(a,b,w[0]) for a,b,w in json.load(open(f))['results']['0']])]
o=[x for x in o if x[0]!=x[1]];n=74;e=np.zeros(n);a,b,w=(np.array(z) for z in zip(*o))
for i in range(4000):
    p=1/(1+np.exp(e[b]-e[a]));g=-.5*e*.5;np.add.at(g,a,w-p);np.add.at(g,b,p-w);e+=.02*g
elo=1500+e*400/np.log(10);h=json.load(open('human42.json'))
m=np.bincount(a,minlength=n)+np.bincount(b,minlength=n);s=np.bincount(a,w,n)+np.bincount(b,1-w,n);print(len(o),'duels')
for i in np.argsort(elo)[:int(__import__('os').environ.get('TOP',22))]: print('%3d %-28s %5d  %4.0f%% of %d  people %s'%(i,R.DECKS[i]['name'],elo[i],100*s[i]/m[i],m[i],'%+d ELO, %d matches'%tuple(h[str(i)]) if str(i) in h else '-'))
