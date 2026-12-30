"""td.py NET LAMBDA FILE...: steadier lessons. Writes FILE.td: for every position a mix of who won and what the network thought of the later positions"""
import sys,numpy as np,jax,net,time
import os;net=__import__('net8') if os.path.getsize(sys.argv[1])!=848036 else net;w=net.load(sys.argv[1]);L=float(sys.argv[2]);ev=jax.jit(lambda x:jax.nn.sigmoid(net.value(w,x)))
for f in sys.argv[3:]:
    t=time.time();m=np.memmap(f,'<i2','r');m=m[:len(m)//490*490].reshape(-1,490);n=len(m);B=16384;v=[]
    for i in range(0,n,B):
        x=np.minimum(np.asarray(m[i:i+B]),32000);k=len(x)
        if k<B: x=np.concatenate([x,np.zeros((B-k,490),'<i2')])
        v.append(np.asarray(ev(x))[:k])
    v=np.concatenate(v);who=np.array(m[:,0]);turn=np.array(m[:,1]);y=np.array(m[:,5]).astype('f4');y[y==2]=.5
    new=np.r_[turn[1:]<=turn[:-1],True]          # the last position of a duel
    v0=np.where(who==0,v,1-v);y0=np.where(who==0,y,1-y);g=np.empty(n,'f4');z=0.
    vl,yl,nl=v0.tolist(),y0.tolist(),new.tolist();out=[0.]*n
    for i in range(n-1,-1,-1):
        z=yl[i] if nl[i] else L*z+(1-L)*vl[i+1]
        out[i]=z
    g=np.array(out,'f4');g=np.where(who==0,g,1-g);g.astype('<f4').tofile(f+'.td')
    print(f,n,'duels',int(new.sum()),'corr with result %.3f'%np.corrcoef(g,y)[0,1],round(time.time()-t),'s',flush=True)
