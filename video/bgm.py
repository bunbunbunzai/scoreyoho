"""試合ごとに変わるBGM。曲調（MOODS）・調・テンポ・和音の進み・弾き方・音色・リズムを、試合の番号から決める。
曲調は材料の "bgm" に名前か "名前:番号" を書けば手で選べる（番号を変えると同じ曲調の別の曲）。音はすべてここで合成し、素材は使わない。"""
import numpy as np
SR=48000
MOODS={ # 1拍の秒・音階（長調/短調）・音色の候補・リズムの候補
 'hare':    dict(name='晴れ（明るく軽い）',   beat=(.50,.56),minor=0,tone=('marimba','pluck'),drum=('shaker','clap')),
 'ohayo':   dict(name='朝（さわやか）',       beat=(.56,.64),minor=0,tone=('box','epiano'),drum=('shaker','none')),
 'kumori':  dict(name='くもり（落ち着き）',   beat=(.64,.74),minor=1,tone=('epiano','box'),drum=('none','soft')),
 'kessen':  dict(name='決戦（緊張感）',       beat=(.44,.50),minor=1,tone=('pluck','bass'),drum=('kick','soft')),
 'odori':   dict(name='ダンス（はずむ）',     beat=(.46,.52),minor=0,tone=('pluck','epiano'),drum=('kick','clap')),
 'sanpo':   dict(name='散歩（のんびり）',     beat=(.60,.68),minor=0,tone=('marimba','box'),drum=('soft','shaker'))}
MAJ=[[0,5,3,4],[0,3,4,0],[0,4,5,3],[3,4,2,5],[0,2,3,4],[5,3,0,4]]; MIN=[[0,5,2,6],[0,3,6,2],[0,6,5,6],[0,5,3,4]]
ARP=[[0,2,4,2,7,4,2,4],[0,4,2,4,7,4,9,4],[0,-9,4,7,-9,4,2,-9],[7,4,2,0,2,4,7,9],[0,2,-9,4,-9,7,4,2],[4,-9,7,4,9,-9,7,2]]
def pick(seed,bgm=None,conf='B',gap=20,sport='soccer'):
    if bgm:
        m,_,n=str(bgm).partition(':')
        if m not in MOODS: raise SystemExit(f'bgm は {", ".join(MOODS)} のどれか: {bgm}')
        return m,(int(n) if n else seed)
    pool=['kumori','sanpo'] if conf=='C' and gap>=15 else ['kessen','odori'] if gap<15 else ['hare','odori','ohayo'] if conf=='A' else ['ohayo','sanpo','hare']
    return pool[seed%len(pool)],seed
def make(dur,seed,mood):
    M=MOODS[mood]; r=np.random.default_rng(seed); out=np.zeros(int(SR*(dur+2)),np.float32)
    beat=r.uniform(*M['beat']); key=int(r.integers(-5,6)); prog=(MIN if M['minor'] else MAJ)[r.integers(4 if M['minor'] else 6)]; a1,a2=(ARP[i] for i in r.permutation(len(ARP))[:2])
    tone=M['tone'][r.integers(2)]; drum=M['drum'][r.integers(2)]; scale=[0,2,3,5,7,8,10] if M['minor'] else [0,2,4,5,7,9,11]; base=60+key; mel=r.integers(0,5,16)
    f=lambda d,o=0: 440*2**((base+12*(d//7+o)+scale[d%7]-69)/12)
    def put(x,t,g):
        i=int(t*SR); n=min(len(x),len(out)-i)
        if n>0: out[i:i+n]+=x[:n].astype(np.float32)*g
    def note(fr,d,kind):
        t=np.arange(int(SR*d))/SR; s=lambda k,a,dec: a*np.sin(2*np.pi*fr*k*t)*np.exp(-t/dec); at=np.minimum(1,t/.004)
        x={'marimba':lambda:s(1,1,.18)+s(3.9,.3,.06),'box':lambda:s(1,.8,.5)+s(2,.25,.3)+s(5.4,.12,.1),'pluck':lambda:sum(s(k,1/k,.22/k**.6) for k in range(1,7)),'epiano':lambda:np.sin(2*np.pi*fr*t+1.1*np.exp(-t/.25)*np.sin(2*np.pi*fr*t))*np.exp(-t/.55),'bass':lambda:s(1,1,.3)+s(2,.5,.15)+s(3,.25,.1)}[kind]()
        return x*at*np.minimum(1,(d-t)/.03)
    N=lambda n,lo: (lambda x: x-np.convolve(x,np.ones(lo)/lo,'same'))(r.standard_normal(n))
    bar=beat*4; nb=int(dur/bar)+1
    for b in range(nb):
        ch=prog[b%4]; t0=b*bar; arp=a1 if (b//4)%2==0 else a2; dens=8 if b%8<6 else 4
        for i in range(8):
            d=arp[i]
            if d>-9 and (dens==8 or i%2==0): put(note(f(ch+d,0),.9,tone),t0+i*beat/2,.30*(1 if i%4==0 else .75))
        for c in (0,2,4): 
            t=np.arange(int(SR*bar))/SR; put(np.sin(2*np.pi*f(ch+c,-1)*t)*np.minimum(1,t/.25)*np.minimum(1,(bar-t)/.3),t0,.05)
        for i in ((0,2.5) if drum in('kick','clap') else (0,)): put(note(f(ch,-2),beat*1.6,'bass'),t0+i*beat,.38)
        if (b//4)%2==1:
            for i in range(4):
                if (mel[(b%4)*4+i]+i)%3: put(note(f(ch+2*int(mel[(b%4)*4+i]),1),.8,'box' if tone!='box' else 'marimba'),t0+i*beat,.14)
        for i in range(8):
            t=t0+i*beat/2
            if drum in('shaker','clap','kick'): x=N(2400,8); put(x*np.exp(-np.arange(2400)/500),t,.035 if i%2 else .02)
            if drum in('kick','clap','soft') and i in((0,4) if drum!='kick' else (0,2,4,6)): u=np.arange(7000)/SR; put(np.sin(2*np.pi*(50*u+6*(1-np.exp(-u/.03))*.35))*np.exp(-u/.07),t,.42 if drum!='soft' else .25)
            if drum=='clap' and i in(2,6): x=N(5000,20); put(x*np.exp(-np.arange(5000)/900),t,.07)
    return out[:int(SR*dur)]/max(1e-6,np.sqrt(np.mean(out**2)))*.1,dict(mood=M['name'],bpm=round(60/beat),key=key,tone=tone,drum=drum)
if __name__=='__main__':
    import sys,wave
    for m in MOODS:
        x,i=make(10,int(sys.argv[1]) if len(sys.argv)>1 else 7,m); x=np.tanh(x*2)*.8; w=wave.open(f'bgm-{m}.wav','wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x*32767).astype(np.int16).tobytes()); print(m,i)
