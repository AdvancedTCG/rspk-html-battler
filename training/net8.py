"""Learns who goes on to win.  net.py OUT.net SECONDS POSITIONS... [from=OLD.net]"""
import sys,time,numpy as np,jax,jax.numpy as jnp,optax
import os
WD=float(os.environ.get('WD','.1'));V=1700;W=490;A1,B1=128,32;OLDSHAPES=dict(slot=(4,48,32),a=(288,48),ab=(48,),b=(48,24),bb=(24,),c=(24,))
SHAPES=dict(P=(V,24),T=(V,8),E=(V,8),H=(V,16),U=(V,16),D=(V,16),R=(V,16),S=(V,8),slot=(4,80,32),slotb=(4,32),a=(288,A1),ab=(A1,),b=(A1,B1),bb=(B1,),c=(B1,),skip=(88,),mean=(88,),scale=(88,),bias=(1,))
ORDER=list(SHAPES)
def init(seed=0):
    r=np.random.default_rng(seed);w={}
    for k,s in SHAPES.items():
        if k in'PTEHUDRS': w[k]=r.normal(0,.05,s)
        elif k=='slot': w[k]=r.normal(0,1/np.sqrt(48),s)
        elif k=='a': w[k]=r.normal(0,1/np.sqrt(288),s)
        elif k=='b': w[k]=r.normal(0,1/np.sqrt(48),s)
        elif k=='c': w[k]=r.normal(0,.05,s)
        elif k=='scale': w[k]=np.ones(s)
        else: w[k]=np.zeros(s)
    return {k:jnp.asarray(v,jnp.float32) for k,v in w.items()}
def dense(x): return jnp.concatenate([x[:,404:490],jnp.minimum(x[:,1:2],60),x[:,3:4]],1).astype(jnp.float32)
def bag(t,i): return (t[i]*(i>0)[...,None]).sum(-2)
def slots(w,x):
    s=x[:,8:188].reshape(-1,12,15);c=s[...,6]
    f=jnp.stack([s[...,3]/10.,s[...,4]/10.,s[...,5]/3.,s[...,2]/2.,(c&0xc)>0,(c&3)>0,(c&0x10)>0,s[...,0]>0],-1).astype(jnp.float32)
    ho=jnp.concatenate([bag(w['H'],x[:,188:212]),bag(w['U'],x[:,212:276])/8],-1)[:,None,:]*jnp.array([1.]*6+[0.]*6)[None,:,None]
    v=jnp.concatenate([w['P'][s[...,0]],w['T'][s[...,1]]*(s[...,1]>0)[...,None],bag(w['E'],s[...,7:15]),f,ho],-1)
    role=jnp.array([0]+[1]*5+[2]+[3]*5)
    h=jax.nn.relu(jnp.einsum('bsi,sio->bso',v,w['slot'][role])+w['slotb'][role])*(s[...,0]>0)[...,None]
    return jnp.concatenate([h[:,0],h[:,1:6].sum(1),h[:,6],h[:,7:].sum(1)],1)
def value(w,x,drop=None):
    f=(dense(x)-w['mean'])*w['scale']
    q=jnp.concatenate([slots(w,x),bag(w['H'],x[:,188:212]),bag(w['U'],x[:,212:276])/8,bag(w['D'],x[:,276:340])/4,bag(w['R'],x[:,340:404])/4,w['S'][x[:,2]]*(x[:,2:3]>0),f],1)
    if drop is not None: q=q*jax.random.bernoulli(drop,.85,q.shape)/.85
    h=jax.nn.relu(q@w['a']+w['ab'])
    if drop is not None: h=h*jax.random.bernoulli(jax.random.fold_in(drop,1),.85,h.shape)/.85
    h=jax.nn.relu(h@w['b']+w['bb'])
    return h@w['c']+f@w['skip']+w['bias'][0]
def loss(w,x,y,k):
    return optax.sigmoid_binary_cross_entropy(value(w,x,k),y).mean()
def save(w,f): np.concatenate([np.asarray(w[k],'<f4').ravel() for k in ORDER]).tofile(f)
def load(f):
    a=np.fromfile(f,'<f4');w={};o=0
    for k,s in SHAPES.items(): n=int(np.prod(s));w[k]=jnp.asarray(a[o:o+n].reshape(s));o+=n
    return w
def widen(f):
    a=np.fromfile(f,'<f4');w={k:np.array(v) for k,v in init(1).items()};o=0
    for k,sh in SHAPES.items():
        sh=OLDSHAPES.get(k,sh);n=int(np.prod(sh));q=a[o:o+n].reshape(sh);o+=n
        if k=='slot': w[k][:,48:]=0
        if k=='b': w[k][48:,:24]*=.1
        if k=='c': w[k][24:]*=.1
        w[k][tuple(slice(0,d) for d in sh)]=q
    w['a'][:,48:]*=.5
    return {k:jnp.asarray(v,jnp.float32) for k,v in w.items()}
def main():
    out,sec=sys.argv[1],float(sys.argv[2]);old=[a[5:] for a in sys.argv[3:] if a.startswith('from=')];fs=[a for a in sys.argv[3:] if '=' not in a]
    ms=[np.memmap(f,'<i2','r').reshape(-1,W) if 0 else np.memmap(f,'<i2','r')[:0] if 0 else np.memmap(f,'<i2','r') for f in fs];ms=[m[:len(m)//W*W].reshape(-1,W) for m in ms]
    N=[int(len(m)*.97) for m in ms];TD=[np.fromfile(f+'.td','<f4') if os.environ.get('TD') else None for f in fs];te=np.concatenate([np.array(m[n:n+15000]) for m,n in zip(ms,N)]);te=te[te[:,5]<2]
    w=(widen if os.path.getsize(old[0])==848036 else load)(old[0]) if old else init();
    if not old:
        d=np.asarray(dense(jnp.asarray(ms[0][:100000])));w['mean']=jnp.asarray(d.mean(0));w['scale']=jnp.asarray(1/(d.std(0)+.05))
    FO=float(os.environ.get('FOCUS','0'));G1=[252,38,43,44,270,175,49,108,39,201,66,278,53,164,160,166,135,169,69,174,55,59,205,41];FI=[np.flatnonzero(np.isin(m[:n,6:8],G1).any(1)) for m,n in zip(ms,N)] if FO else [None]*len(N)
    if FO: print('focus',[len(z) for z in FI])
    fixed={'mean':0.,'scale':0.};lr0=float(os.environ.get('LR','1e-3')) if old else 2.5e-3
    prog=[0.]
    def lr(f): return lr0*min(1,8*f+.05)*(0.5*(1+np.cos(np.pi*f))+.01)
    opt=optax.inject_hyperparams(optax.adamw)(1e-3,weight_decay=WD,mask={k:k in'PTEHUDRS' or k in('slot','a','b') for k in w});st=opt.init(w)
    @jax.jit
    def step(w,st,x,y,k):
        l,g=jax.value_and_grad(loss)(w,x,y,k);g={k:g[k]*fixed.get(k,1.) for k in g}
        u,st=opt.update(g,st,w);u={k:u[k]*fixed.get(k,1.) for k in u};return optax.apply_updates(w,u),st,l
    ev=jax.jit(lambda w,x:value(w,x));rng=np.random.default_rng(int(time.time()));t0=time.time();n=0;run=0;p=np.array(N)/sum(N);p=np.array([float(v) for v in os.environ['SHARE'].split(',')]) if os.environ.get('SHARE') else p;p=p/p.sum();B=4096;last=0
    while (f:=(time.time()-t0)/sec)<1:
        i=rng.multinomial(B,p);ix=[np.sort(np.r_[rng.integers(0,q,k-int(k*FO)),z[rng.integers(0,len(z),int(k*FO))]]) if FO else np.sort(rng.integers(0,q,k)) for q,k,z in zip(N,i,FI)];x=np.concatenate([m[j] for m,j in zip(ms,ix)]);x=np.minimum(x,32000)
        y=x[:,5].astype('f4');y=np.where(y==2,.5,y);y=np.concatenate([t[j] for t,j in zip(TD,ix)]) if TD[0] is not None else y;st.hyperparams['learning_rate']=jnp.float32(lr(f))
        w,st,l=step(w,st,x,y,jax.random.key(n));n+=1;run=.98*run+.02*float(l)
        if time.time()-last>sec/8: last=time.time();z=np.concatenate([np.asarray(ev(w,te[k:k+1000])) for k in range(0,len(te)//1000*1000,1000)]);yy=te[:len(z),5];q=1/(1+np.exp(-z));print('%5.0fs step %d train %.4f test %.4f right %.2f%%'%(time.time()-t0,n,run/(1-.98**n),-np.mean(np.log(np.where(yy>0,q,1-q)+1e-9)),100*np.mean((z>0)==(yy>0))),flush=True)
    z=np.concatenate([np.asarray(ev(w,te[k:k+1000])) for k in range(0,len(te)//1000*1000,1000)]);yy=te[:len(z),5];q=1/(1+np.exp(-z));print('end: step %d test %.4f right %.2f%%'%(n,-np.mean(np.log(np.where(yy>0,q,1-q)+1e-9)),100*np.mean((z>0)==(yy>0))))
    save(w,out)
if __name__=='__main__': main()
