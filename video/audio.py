import json, sys, wave, numpy as np
O=sys.argv[1]
SR=48000
ev=json.load(open(O+'/ev.json')); T=ev['T']; D=T['end']
out=np.zeros(int(SR*D),dtype=np.float32)
rng=np.random.default_rng(3)
def add(sig,t,g=1.0):
    i=int(t*SR); n=min(len(sig),len(out)-i)
    if i>=0 and n>0: out[i:i+n]+=sig[:n]*g
def env(n,a=0.004,r=0.2):
    t=np.arange(n)/SR; return np.minimum(1,t/a)*np.exp(-t/r)
def tone(f,d,r=0.15,h=(1,0.3,0.1)):
    n=int(SR*d); t=np.arange(n)/SR
    s=sum(a*np.sin(2*np.pi*f*(k+1)*t) for k,a in enumerate(h))
    return (s*env(n,r=r)).astype(np.float32)
def mar(f,d=0.7): return tone(f,d,r=0.16,h=(1,0,0,0.35,0,0,0,0,0,0.08))   # マリンバ風
def whoosh(d=0.35):
    n=int(SR*d); x=rng.standard_normal(n).astype(np.float32)
    k=np.exp(-np.arange(200)/30.0); x=np.convolve(x,k/k.sum(),'same')
    return x*np.sin(np.pi*np.arange(n)/n)**2*3
def click(): return tone(1800,0.03,r=0.008,h=(1,))*0.6
def buzzer(d=0.9):
    n=int(SR*d); t=np.arange(n)/SR
    s=np.sign(np.sin(2*np.pi*220*t))*0.5+np.sign(np.sin(2*np.pi*277*t))*0.3
    e=np.minimum(1,t/0.01)*np.minimum(1,(d-t)/0.08)
    return np.convolve(s*e,np.ones(24)/24,'same').astype(np.float32)
N={'C4':261.6,'D4':293.7,'E4':329.6,'G4':392.0,'A4':440.0,'C5':523.3,'D5':587.3,'E5':659.3,'G5':784.0,'A5':880.0,'C6':1046.5}
import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import bgm
mood,num=bgm.pick(ev['seed'],ev.get('bgm'),ev['conf'],ev['gap'],ev['sport']); music,about=bgm.make(D,num,mood); print('BGM',mood,about)
K=2**(about['key']/12); N={k:v*K for k,v in N.items()}          # 効果音も曲の調に合わせる
for s in ('s2','s3','s4','s5','s6'): add(whoosh(),T[s]-0.12,0.18); add(mar(N['G5'],0.5),T[s]+0.12,0.16)
for r in range(2):
    for i in range(5): add(tone(700+i*40,0.05,r=0.03,h=(1,)),T['s2']+0.75+r*0.9+i*0.1,0.10)
add(mar(N['E5']),T['c']-.3,0.18)
for i in range(13): add(tone(520+i*45,0.05,r=0.03,h=(1,)),T['c']+i*0.08,0.10)
add(mar(N['C6'],0.8),T['c']+1.1,0.22)
for i in range(3): add(mar(N[('E5','G5','A5')[i]],0.6),T['s3']+0.5+i*1.0,0.18)
add(mar(N['C6'],0.8),T['e'],0.2)
for i in range(6): add(tone(400+i*60,0.06,r=0.03,h=(1,)),T['s4']+0.5+i*0.12,0.09)
for i,n in enumerate(('E5','G5','C6')): add(mar(N[n],0.8),T['s4']+1.6+i*0.4,0.24)
add(mar(N['G5'],0.9),T['g']-.1,0.2)
def whistle(d):
    n=int(SR*d); t=np.arange(n)/SR; f=2750+90*np.sign(np.sin(2*np.pi*28*t)); s=np.sin(2*np.pi*np.cumsum(f)/SR)
    return (s*np.minimum(1,t/0.01)*np.minimum(1,(d-t)/0.05)).astype(np.float32)
def crowd(d,g):
    n=int(SR*d); x=rng.standard_normal(n).astype(np.float32); x=np.convolve(x,np.ones(40)/40,'same')-np.convolve(x,np.ones(400)/400,'same')
    t=np.arange(n)/SR; return (x*np.minimum(1,t/0.12)*np.exp(-np.maximum(0,t-0.6)/0.7)*g).astype(np.float32)
for e in ev['ev']:
    k,t=e['k'],e['t']
    if k=='start': add(whistle(0.35),t,0.1)
    if k=='kick': add(tone(120,0.1,r=0.03,h=(1,0.5,0.2)),t,0.34)
    if k=='goal': add(crowd(2.2,2.2),t,0.5); [add(mar(N[n],0.9),t+0.05+i*0.09,0.24) for i,n in enumerate(('C5','E5','G5','C6'))]
    if k in('saved','block','post','wide'): add(tone(620 if k=='post' else 150,0.2,r=0.06,h=(1,0.5)),t,0.28); add(crowd(1.1,1.0),t,0.35)
    if k=='slow': add(tone(2300,0.25,r=0.4,h=(1,0.4)),t,0.1)
    if k=='score': add(whoosh(0.22),t,0.3); add(mar(N['C6'] if e['team']=='home' else N['G5'],0.7),t+0.05,0.26); add(crowd(1.4,1.4),t,0.35)
    if k=='rim': add(tone(310,0.25,r=0.06,h=(1,0.6,0.4)),t,0.24)
    if k=='buzzer': add(buzzer(),t,0.2)
    if k=='end': add(whistle(0.25),t,0.1); add(whistle(0.25),t+0.35,0.1); add(whistle(0.7),t+0.7,0.1)
for t in ev['drib']: add(tone(95,0.09,r=0.03,h=(1,0.4)),t,0.2)
# 5 しめのジングル
for i,n in enumerate(['C5','E5','G5','C6']): add(mar(N[n],1.2),T['s6']+0.7+i*0.14,0.26)
add(tone(N['C4']/2,1.6,r=0.7,h=(1,0.2)),T['s6']+0.7,0.16)
# 声（あれば）。話しているあいだはBGMを下げる
voice=np.zeros_like(out); duck=np.ones_like(out)
vp=json.load(open(sys.argv[2])) if len(sys.argv)>2 else []
for v in vp:
    w=wave.open(v['file']); x=np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(np.float32)/32768; assert w.getframerate()==SR and w.getnchannels()==1
    i=int(v['t']*SR); n=min(len(x),len(out)-i); voice[i:i+n]+=x[:n]; duck[max(0,i-4800):i+n+4800]=.42
duck=np.convolve(duck,np.ones(4800)/4800,'same')
t=np.arange(len(out))/SR
fade=np.minimum(1,(D-t)/1.2)*np.minimum(1,t/.05)
out=(music[:len(out)]*(.95 if not vp else 1.0)+out*(1 if not vp else .6))*duck*fade+voice*1.0
out=np.tanh(out*1.5)*0.85
w=wave.open(O+'/a.wav','wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((out*32767).astype(np.int16).tobytes()); w.close(); print('peak',float(abs(out).max()))
