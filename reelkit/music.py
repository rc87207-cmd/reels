import numpy as np, wave, sys
SR=44100; BPM=118; beat=60/BPM; bar=beat*4
dur=float(sys.argv[2]); hits=[float(x) for x in sys.argv[3].split(",")]
seed=int(sys.argv[4]) if len(sys.argv)>4 else 1
n=int(SR*dur); L=np.zeros(n); R=np.zeros(n)
rng=np.random.default_rng(seed)
def add(sig,start,pan=0.0,g=1.0):
    i=int(start*SR)
    if i>=n or i<0: return
    e=min(n,i+len(sig)); s=sig[:e-i]*g
    L[i:e]+=s*(1-pan)/1.0 if pan>0 else s; R[i:e]+=s*(1+pan) if pan<0 else s
def T(d): return np.arange(int(SR*d))/SR
def lp(x,a):  # one-pole lowpass
    y=np.empty_like(x); acc=0.0
    for i in range(len(x)): acc+=a*(x[i]-acc); y[i]=acc
    return y
def piano(f,d=1.6,v=0.25):
    t=T(d); s=np.zeros_like(t)
    for k,a in enumerate([1,0.45,0.25,0.12,0.06],1): s+=a*np.sin(2*np.pi*f*k*t*(1+0.0004*k))*np.exp(-t*(2.2+k*0.9))
    return s*np.minimum(1,t/0.004)*v
def strings(fs,d,v=0.05):
    t=T(d); s=np.zeros_like(t)
    for f in fs:
        for det in (-0.25,0,0.25):
            ph=2*np.pi*(f+det)*t; s+=((ph/np.pi)%2-1)
    s=lp(s,0.035)
    env=np.minimum(1,t/0.8)*np.minimum(1,(d-t)/0.6)
    return s*env*v/len(fs)
def sub(f=38.9,d=1.8,v=0.8):
    t=T(d); fr=f*(1+1.5*np.exp(-t*12)); return np.sin(2*np.pi*np.cumsum(fr)/SR)*np.exp(-t*1.6)*v
def kick(v=0.6):
    t=T(0.3); fr=48+110*np.exp(-t*30); return np.sin(2*np.pi*np.cumsum(fr)/SR)*np.exp(-t*10)*v
def snare(v=0.22):
    t=T(0.25); nz=rng.standard_normal(len(t)); nz=nz-lp(nz,0.08)
    return (nz*np.exp(-t*16)+0.4*np.sin(2*np.pi*190*t)*np.exp(-t*25))*v
def hat(v=0.05):
    t=T(0.06); nz=np.diff(rng.standard_normal(len(t)+1)); return nz*np.exp(-t*60)*v
def riser(d=1.2,v=0.07):
    t=T(d); nz=rng.standard_normal(len(t)); nz=nz-lp(nz,0.02); return nz*(t/d)**2*v
def boom(v=0.5):
    t=T(2.5); nz=lp(rng.standard_normal(len(t)),0.01)*3
    return (np.sin(2*np.pi*36*t)*0.9+nz*0.3)*np.exp(-t*1.4)*v
# Eb minor: Ebm - Cb - Gb - Db
Eb,Gb,Bb,Cb,Db,F,Ab=311.13,369.99,233.08,246.94,277.18,349.23,207.65
prog=[[Eb/2,Gb/2,Bb/2],[Cb/2,Eb/2,Gb/2],[Gb/2,Bb/2,Db/2],[Db/2,F/2,Ab/2]]
roots=[77.78,61.74,92.5,69.3]
# variety: transpose by seed (-3..+3 semitones) and pick progression order
tr=2**(((seed*5)%7-3)/12); order=[[0,1,2,3],[0,2,3,1],[0,1,3,2],[0,3,1,2]][seed%4]
prog=[[f*tr for f in prog[i]] for i in order]; roots=[roots[i]*tr for i in order]
BPM=[112,118,124,100][seed%4]; beat=60/BPM; bar=beat*4
nbars=int(dur/bar)+2
for b in range(nbars):
    t0=b*bar; ch=prog[b%4]; root=roots[b%4]
    add(strings([c for c in ch]+[root],bar+0.6),t0,g=1.0)
    add(sub(root/2,bar*0.9,0.55),t0)
    arp=[ch[0]*2,ch[1]*2,ch[2]*2,ch[1]*2,ch[0]*4,ch[2]*2,ch[1]*2,ch[2]*2]
    for i,fq in enumerate(arp):
        add(piano(fq,1.4,0.16 if i%2==0 else 0.11),t0+i*beat/2,pan=0.3 if i%2 else -0.3)
    if t0>=bar:  # drums after first bar
        for q in range(4):
            if q in(0,2): add(kick(),t0+q*beat)
            if q in(1,3): add(snare(),t0+q*beat)
            for h in range(2): add(hat(),t0+q*beat+h*beat/2,pan=0.4)
for h in hits:
    if h>0.5: add(riser(),h-1.2); add(boom(),h)
mx=np.stack([L,R],1); mx=np.tanh(mx*0.9)
fi=int(SR*0.5); mx[:fi]*=np.linspace(0,1,fi)[:,None]; fo=int(SR*2); mx[-fo:]*=np.linspace(1,0,fo)[:,None]
mx/=np.abs(mx).max(); mx*=0.9
with wave.open(sys.argv[1],"w") as w:
    w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes((mx*32767).astype(np.int16).tobytes())
