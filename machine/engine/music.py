"""music.py — original synthesized beds (no samples, no copyright). make(dur, seed, mood) -> stereo float array 48k"""
import numpy as np, wave, sys
SR=48000
def env(n,a,d): t=np.arange(n)/SR; return np.minimum(1,t/a)*np.exp(-t/d)
def saw(f,n,det=0.0): t=np.arange(n)/SR; return sum(np.sin(2*np.pi*f*(1+det)*k*t)/k for k in range(1,9))
def lp(x,c):
    X=np.fft.rfft(x); f=np.fft.rfftfreq(len(x),1/SR); return np.fft.irfft(X/(1+(f/c)**4)**.5,len(x))
def kick(): n=int(.28*SR); t=np.arange(n)/SR; return np.sin(2*np.pi*(48*t+ 9*(1-np.exp(-t*28))))*np.exp(-t/.09)
def clap(r): n=int(.2*SR); x=r.standard_normal(n); x=x-lp(x,1100); return lp(x,7000)*env(n,.001,.05)*.55
def hat(r,o=False): n=int((.16 if o else .05)*SR); x=r.standard_normal(n); return (x-lp(x,7000))*env(n,.001,.05 if o else .014)*.32
def bell(f,d=1.1): n=int(d*SR); t=np.arange(n)/SR; return (np.sin(2*np.pi*f*t+1.6*np.exp(-t*5)*np.sin(2*np.pi*f*3.5*t))*np.exp(-t*4))
MOOD={"funny":(112,[0,5,3,7],[0,3,7,10,12]),"drive":(124,[0,0,8,10],[0,3,7,12]),"chill":(88,[0,9,5,7],[0,4,7,11,14]),"party":(120,[0,7,9,5],[0,4,7,12,16]),"dark":(96,[0,8,3,10],[0,3,7,12])}
def make(dur,seed=1,mood="drive"):
    r=np.random.default_rng(seed); bpm,prog,ch=MOOD[mood]; bpm*=1+r.uniform(-.05,.05); b=60/bpm; root=110*2**(r.integers(-4,5)/12); N=int((dur+2)*SR); L=np.zeros(N); R=np.zeros(N)
    def add(x,t,g=1,p=0):
        i=int(t*SR)
        if i>=N: return
        x=x[:N-i]; L[i:i+len(x)]+=x*g*(1-max(0,p)); R[i:i+len(x)]+=x*g*(1+min(0,p))
    pat=r.integers(0,len(ch),16); on=r.random(16)<.62; on[0]=True; K,C=kick(),clap(r); swing=.06*b if mood in("funny","chill") else 0
    for bar in range(int(dur/(4*b))+1):
        T=bar*4*b; deg=prog[bar%4]; f=root*2**(deg/12); maj=mood in("chill","party")
        third=ch[1] if not(maj and deg==9) else 3
        n=int(4*b*SR); pad=sum(lp(saw(f*2*2**(s/12),n,d),900)*.10 for s,d in((0,.002),(third,-.002),(7,.001))); e=np.minimum(1,np.minimum(np.arange(n)/SR/.25,(n-np.arange(n))/SR/.25)); add(pad*e,T,.5,.2)
        for k in range(4):
            if mood in("drive","party") or k in(0,2): add(K,T+k*b,.75)
            if k in(1,3) and bar>0: add(C,T+k*b,.4,.1)
        for k in range(8): add(hat(r,k%4==3),T+k*b/2+(swing if k%2 else 0),.5,-.3)
        for k in ([0,1.5,2,3.5] if mood!="party" else [.5,1.5,2.5,3.5]): m=int(.4*b*SR+.12*SR); add(lp(saw(f/1,m),420)*env(m,.004,.22),T+k*b,.42)
        for k in range(16):
            if on[k]: s=ch[pat[(k+bar*3)%16]]; add(bell(f*4*2**(s/12)),T+k*b/4+(swing if k%2 else 0),.17,(-1)**k*.45)
    x=np.stack([L,R],1)[:int(dur*SR)]; x=np.tanh(x*1.1); fd=int(.6*SR); x[-fd:]*=np.linspace(1,0,fd)[:,None]; return x/np.abs(x).max()*.89
def save(x,p):
    w=wave.open(p,'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(x,-1,1)*32767).astype('<i2').tobytes()); w.close()
if __name__=="__main__": save(make(float(sys.argv[2]),int(sys.argv[3]),sys.argv[4]),sys.argv[1])
