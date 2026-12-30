"""pr_jobs.py NET ROUND: practice for the weak decks: a head start (gBrain[291]), against theme decks, and mirrors"""
import sys,json,jobs,re
net,rd=sys.argv[1:3];T=jobs.vs.ROOT+'/runs/worker';N=jobs.vs.F+'/runner'
names=re.findall(r'^\[(\d+)\] (.*)$',open(jobs.vs.ROOT+'/engine/all.txt').read(),re.M);TH=[int(i) for i,n in names if n.endswith('(themes)')];L=json.load(open('lim.json'))
SIX=[27,17,12,28,23,49];MORE=[56,36,26,38,43,24];W=SIX*2+MORE;TOP=[10,13,15,16,39,40,41,42,45,47,54,55,61,65]
X='net:%s:trust=8:289=200:290=1'%net;H=X+':291=3'
S=lambda k,sec,p,d,a: print(jobs.make('zz%s%s'%(rd,k),'data',p,sec,T,N,wild=6,decks=d,about=a))
S('a',1100,[[H,X],[H,H]],W+TOP,'practice with a head start, for the weak decks')
S('b',600,[[X,X],[H,X]],W+TH[:len(W)],'practice against theme decks')
for i,d in enumerate(SIX): S('c%d'%i,90,[[X,X],[H,H]],[d],'mirror matches of a weak deck')
