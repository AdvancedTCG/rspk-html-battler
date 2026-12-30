"""lim_jobs.py NET SECONDS RANKFILES(,) NAME...: worker jobs with lessons from all Limitless decks, the weak ones more often"""
import sys,json,jobs,numpy as np
net,sec,rf=sys.argv[1:4];L=json.load(open('lim.json'));T=jobs.vs.ROOT+'/runs/worker'
o=[x for f in rf.split(',') for x in json.load(open(f)) if x[0]!=x[1]];s={d:[1,2] for d in L}
for a,b,w in o: s[a][0]+=w;s[a][1]+=1;s[b][0]+=1-w;s[b][1]+=1
order=sorted(L,key=lambda d:s[d][0]/s[d][1]);D=order[:12]*5+order[12:28]*3+order[28:];print(len(D),'share of the 12 weakest %.2f'%(60/len(D)))
X='net:%s:trust=8:289=200:290=1'%net
for n in sys.argv[4:]: print(jobs.make(n,'data',[[X,X]],int(sec),T,jobs.vs.F+'/runner',wild=6,decks=D,about='lessons with all Limitless decks ('+n+')'))
