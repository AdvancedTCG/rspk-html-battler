"""Makes and reads the worker's jobs. jobs.make(name, kind, pairs of vs.py names, seconds, ...); python3 jobs.py show FILE.done"""
import json,sys,math,shutil,os;import vs,duels
def make(name,kind,pairs,seconds,out,runner=vs.F+'/runner',**k):
    os.makedirs(out,exist_ok=True);vs.NETS.clear();ais={}
    for p in pairs:
        for s in p:
            b=vs.brain(s)
            while b[-1]==0:b.pop()
            ais[s]=b
    import hashlib;h=lambda f:hashlib.sha1(open(f,'rb').read()).hexdigest()[:8]
    nets=[]
    for f in vs.NETS: n='net-%s.net'%h(f);shutil.copy(f,out+'/'+n);nets.append(n)
    r='runner-'+h(runner);shutil.copy(runner,out+'/'+r)
    json.dump(dict(kind=kind,pairs=pairs,ais=ais,nets=nets,runner=r,seconds=seconds,**k),open(out+'/'+name+'.job','w'));return [name+'.job',r]+nets
def show(f):
    o=json.load(open(f))
    if 'results' not in o: print({k:v for k,v in o.items()});return
    for k,v in o['results'].items():
        v=[(a,b,w,0) for a,b,w in v];vs.show(' v '.join(o['pairs'][int(k)]),v,o['seconds'])
if __name__=='__main__': [show(f) for f in sys.argv[2:]]
