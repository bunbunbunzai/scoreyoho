"""キックとダンクの声（Gemini の音声。2人専用の声を文章から作る）。
  python3 voice.py design kick 3        … 声の候補を3つ作って voices/ に試し聞きを置く（voices.json の candidates に番号が入る）
  python3 voice.py use kick voice_xxx   … 使う声を決める
  python3 voice.py speak 材料.json 出力フォルダ … 字幕ごとに読み上げを作り、長さ（dur）入りの材料を出力フォルダに置く
キーは環境変数 GEMINI_API_KEY（GitHub の secrets）。無いときは、Claude の環境の Network secrets が自動で付ける。
画面の字幕は漢字のまま、読み上げの文だけチーム名と難しい言葉をひらがなにする（READ・WORDS）。1試合を1回で読み上げ、間で切り分けてから、
聞き取らせて数字・文の終わり・チーム名を台本と比べ、違えば読み直す（4回まで。それでも違えば失敗にする）。"""
import sys,os,json,re,base64,hashlib,subprocess,urllib.request,urllib.error,wave,time
from concurrent.futures import ThreadPoolExecutor
H=os.path.dirname(os.path.abspath(__file__)); API='https://generativelanguage.googleapis.com/v1beta/'; MODEL='gemini-3.8-flash-tts'
CFG=H+'/voices.json'; CACHE=os.environ.get('VOICE_CACHE',H+'/../.video/voice')
PERSONA={ # サイトのプロフィール（site/characters.py）から
 'kick':dict(name='キック',gender='female',input='女性の声優が演じる、日本のアニメの小さな男の子のマスコットキャラクターの声。高く澄んだ、あどけない声。まじめでとてもていねい、少し心配性で、標準語ではっきり話す。',
   lines=['こんにちは、ぼくはキックです。念のため、もう一回見ておきましょう。','あすの試合は、神戸がやや上回る見込みです。'],style='ていねいに、はきはきと。ささやかない',vary=['','声は細く、やわらかく、ほんわかしている。','声は利発で、まっすぐ明るい優等生のよう。']),
 'dunk':dict(name='ダンク',gender='male',input='日本のアニメの、小さくて丸いマスコットキャラクターの声。明るくはじける、少しハスキーな元気いっぱいの男の子らしい声で、楽天家で目立ちたがり。はずむような勢いで標準語で話す。',
   lines=['オレはダンク！ だいじょうぶ、あしたは晴れ！','ほらね、晴れたじゃん！ 最後の3回の攻撃だよ！'],style='元気で、楽しそう。はずむように',vary=['','声は高めで、いたずらっ子のようにやんちゃ。','声は太めで、お祭りの実況のように力強い。'])}
READ={'A千葉': 'アルティーリちば', 'A東京': 'アルバルクとうきょう', 'C大阪': 'セレッソおおさか', 'FC大阪': 'エフシーおおさか', 'FC東京': 'エフシーとうきょう', 'FE名古屋': 'ファイティングイーグルスなごや', 'G大阪': 'ガンバおおさか', 'いわき': 'いわき', '三河': 'みかわ', '三遠': 'さんえん', '京都': 'きょうと', '今治': 'いまばり', '仙台': 'せんだい', '佐賀': 'さが', '信州': 'しんしゅう', '八戸': 'はちのへ', '八王子': 'はちおうじ', '北九州': 'きたきゅうしゅう', '北海道': 'ほっかいどう', '千葉': 'ちば', '千葉J': 'ちばジェッツ', '名古屋': 'なごや', '名古屋D': 'なごやドルフィンズ', '埼玉': 'さいたま', '大分': 'おおいた', '大宮': 'おおみや', '大阪': 'おおさか', '奈良': 'なら', '宇都宮': 'うつのみや', '宮崎': 'みやざき', '富山': 'とやま', '山口': 'やまぐち', '山形': 'やまがた', '岐阜': 'ぎふ', '岡山': 'おかやま', '岩手': 'いわて', '島根': 'しまね', '川崎': 'かわさき', '川崎F': 'かわさきフロンターレ', '広島': 'ひろしま', '徳島': 'とくしま', '愛媛': 'えひめ', '新潟': 'にいがた', '日本': 'にほん', '札幌': 'さっぽろ', '東京SR': 'サンロッカーズ', '東京U': 'とうきょうユナイテッド', '東京V': 'とうきょうヴェルディ', '東京Z': 'アースフレンズとうきょうゼット', '松本': 'まつもと', '柏': 'かしわ', '栃木C': 'とちぎシティ', '栃木SC': 'とちぎエスシー', '横浜BC': 'よこはまビー・コルセアーズ', '横浜EX': 'よこはまエクセレンス', '横浜FC': 'よこはまエフシー', '横浜FM': 'よこはまエフ・マリノス', '水戸': 'みと', '浦和': 'うらわ', '清水': 'しみず', '湘南': 'しょうなん', '滋賀': 'しが', '熊本': 'くまもと', '琉球': 'りゅうきゅう', '甲府': 'こうふ', '町田': 'まちだ', '相模原': 'さがみはら', '磐田': 'いわた', '神戸': 'こうべ', '福井': 'ふくい', '福岡': 'ふくおか', '福島': 'ふくしま', '秋田': 'あきた', '立川': 'たちかわ', '群馬': 'ぐんま', '茨城': 'いばらき', '藤枝': 'ふじえだ', '讃岐': 'さぬき', '越谷': 'こしがや', '金沢': 'かなざわ', '長崎': 'ながさき', '長野': 'ながの', '青森': 'あおもり', '静岡': 'しずおか', '香川': 'かがわ', '高知': 'こうち', '鳥取': 'とっとり', '鳥栖': 'とす', '鹿児島': 'かごしま', '鹿島': 'かしま'}   # チーム名の読み（画面の字幕は漢字のまま、読み上げの文だけに使う）
WORDS=[('勝ち越し','かちこし'),('上回る','うわまわる'),('引き分け','ひきわけ'),('抽選','ちゅうせん'),('今季','こんき'),('先制','せんせい'),('同点','どうてん'),('点差','てんさ'),('本命','ほんめい'),('対抗','たいこう'),('見込み','みこみ'),('直近','ちょっきん'),('外れ','はずれ'),('追加点','ついかてん'),('終盤','しゅうばん'),('互角','ごかく'),('晴れ','はれ'),('決めた','きめた'),('前回の対戦','ぜんかいのたいせん'),('分け','わけ'),('力の差','ちからのさ'),('違う','ちがう'),('枠','わく'),('印','しるし'),('番手','ばんて'),('苦手','にがて'),('逆転','ぎゃくてん'),('得点','とくてん'),('勝利','しょうり'),('確率','かくりつ'),('攻撃','こうげき'),('この回','このかい'),('の勝ち','のかち'),('延長','えんちょう'),('起きやすい','おきやすい'),('読みやすさ','よみやすさ'),('返す','かえす')]   # 読みまちがえやすい言葉
KEYS=sorted(READ,key=len,reverse=True)
def reading(h,names):
    for n in names:
        if n not in READ and re.search('[\u4e00-\u9fff]',n): print('注意：読みが未登録のチーム',n)
    s=re.sub(r'<br>',' ',h); s=re.sub(r'<[^>]+>','',s); tok={}
    for n in sorted(names,key=len,reverse=True): k=chr(0xE000+len(tok)); tok[k]=READ.get(n,n); s=s.replace(n,k)
    s=re.sub(r'(\d+)/(\d+)',r'\1月\2日',s); s=re.sub(r'(\d+)分(?=\d+敗|です|だよ|、|$)(?<!時)',lambda m:m[1]+('分け' if re.search(r'\d勝$',s[:m.start()]) else '分'),s)
    s=re.sub(r'(\d+)-(\d+)',r'\1対\2',s).replace(' 対 ','対').replace('%','パーセント').replace('◎〇▲とは','どの印とも').replace('◎','本命').replace('〇','対抗').replace('▲','3番手').replace('〜','から').replace('「','').replace('」','')
    s=re.sub(r'(?<!\d)0(?=対)','ゼロ',s); s=re.sub(r'(?<=対)0(?!\d)','ゼロ',s)
    for w,y in WORDS: s=s.replace(w,y)
    for k,v in tok.items(): s=s.replace(k,v)
    return s.strip()
def call(path,body=None):
    for n in range(5):
        r=urllib.request.Request(API+path,data=json.dumps(body).encode() if body else None,headers={'Content-Type':'application/json','x-goog-api-key':os.environ.get('GEMINI_API_KEY') or 'set-by-proxy'})
        try: return json.load(urllib.request.urlopen(r,timeout=120))
        except urllib.error.HTTPError as e:
            t=e.read().decode()[:400]
            if e.code in(429,500,503) and n<4: time.sleep(5*2**n); continue
            raise SystemExit(f'Gemini {e.code}: {t}')
def cfg(): return json.load(open(CFG)) if os.path.exists(CFG) else {}
def save(c): json.dump(c,open(CFG,'w'),ensure_ascii=False,indent=1)
def tts(text,voice,style,MODEL=MODEL):
    os.makedirs(CACHE,exist_ok=True); f=f"{CACHE}/{hashlib.sha1(f'{MODEL}|{voice}|{style}|{text}'.encode()).hexdigest()}.wav"
    if not os.path.exists(f):
        d=call('interactions',{'model':MODEL,'input':[{'type':'user_input','content':[{'type':'text','text':text,'annotations':[{'type':'speech_metadata','style':style}]}]}],'response_format':{'type':'audio'},'generation_config':{'speech_config':[{'voice':voice}]}})
        a=[c['data'] for s in d['steps'] if s['type']=='model_output' for c in s['content'] if c['type']=='audio'][-1]; open(f+'.tmp','wb').write(base64.b64decode(a)); os.replace(f+'.tmp',f)
    return f
def whole(lines,voice,style,out,salt=0):
    """1試合ぶんを1回で読み上げ（利用上限は1日の回数で数えるため）、長い間（ま）で文ごとに切り分ける。切れ目の数が合わなければ止める。"""
    import numpy as np
    f=tts(' <long pause>\n'.join((lambda u:u if u[-1] in '。！？' else u+'。')(re.sub(r'[。！] +|、 +| +','、',t)) for t in lines.values()),voice,style+'。一文ごとに、二秒しっかり黙って間をあける'+'。'*salt,os.environ.get('TTS_MODEL','gemini-3.8-flash-lite-tts'))
    w=wave.open(f); sr=w.getframerate(); x=np.frombuffer(w.readframes(w.getnframes()),np.int16); h=sr//100
    e=np.sqrt(np.mean(x[:len(x)//h*h].reshape(-1,h).astype(float)**2,1)); q=e<max(60,np.percentile(e,95)*.02); gaps=[]; i=0
    while i<len(q):
        j=i
        while j<len(q) and q[j]: j+=1
        if j>i and i>0 and j<len(q): gaps.append((j-i,i,j))
        i=max(j,i+1)
    # 文ごとの長さの見込み（文字数から）に合い、かつ長い間を選ぶ組み合わせを、総当たりでなく順に求める
    n=len(lines)-1; L=[sum(2.2 if c.isdigit() else 1.6 if '\u4e00'<=c<='\u9fff' else .3 if c in '、。！？ ' else 1 for c in t)+1 for t in lines.values()]
    tot=len(e)-sum(a[0] for a in sorted(gaps,reverse=True)[:n]); E_=[l/sum(L)*tot for l in L]; C=[(0,0,0)]+gaps+[(0,len(e),len(e))]; best={0:(0,[])}
    for m in range(n+1):
        nx={}
        for p,(c0,path) in best.items():
            for k in range(p+1,len(C)):
                if (k==len(C)-1)!=(m==n): continue
                d=C[k][1]-C[p][2]; c=c0+abs(np.log(max(d,1)/E_[m]))*3-min(C[k][0],70)/30
                if k not in nx or c<nx[k][0]: nx[k]=(c,path+[k])
        best=nx
    if len(C)-1 not in best: return None
    path=best[len(C)-1][1]; cut=[C[k] for k in path[:-1]]; ps=[0]+path; rat=[(C[y][1]-C[x0][2])/E_[m] for m,(x0,y) in enumerate(zip(ps,ps[1:]))]
    print('切れ目の間',[a[0] for a in cut],'長さの比',[round(float(z),2) for z in rat])
    if min(rat)<.5 or max(rat)>1.9: return None
    b=[0]+[(a[1]+a[2])//2 for a in cut]+[len(e)]; R={}
    for k,(s,t) in zip(lines,zip(b,b[1:])):
        R[k]=f'{out}/raw-{k}.wav'; o=wave.open(R[k],'wb'); o.setnchannels(1); o.setsampwidth(2); o.setframerate(sr); o.writeframes(x[s*h:t*h].tobytes()); o.close()
    return R
def kana(s): return re.sub(r'[、。！!？?・ー\s]','',''.join(chr(ord(c)-96) if 'ァ'<=c<='ヶ' else c for c in s).replace('対','たい'))
def near(w,s):   # 聞き取った文の中に、その読みと8割以上同じ並びがあるか
    import difflib; w,s=kana(w),kana(s); n=len(w)
    return max((difflib.SequenceMatcher(None,w,s[i:i+m]).ratio() for m in (n-1,n,n+1) if m>0 for i in range(max(1,len(s)-m+1))),default=0)>=.8
def heard(lines,raw,names=()):
    """切り分けた音声を Gemini に聞き取らせ、数字の並びと文の終わりが台本と同じか比べる。"""
    parts=[{'text':f'{len(raw)}個の音声を、番号順に、聞こえたとおり一字一句書き起こす。推測で直さない、切れていたら切れたまま。漢字は使わず、ひらがなとカタカナで書く。数字だけは算用数字、スコアは「1たい0」の形。文字列だけの JSON 配列で返す。'}]
    for i,f in enumerate(raw.values()): parts+=[{'text':f'音声{i+1}'},{'inline_data':{'mime_type':'audio/wav','data':base64.b64encode(open(f,'rb').read()).decode()}}]
    r=call('models/gemini-flash-latest:generateContent',{'contents':[{'parts':parts}],'generationConfig':{'responseMimeType':'application/json','temperature':0}})
    got=json.loads(r['candidates'][0]['content']['parts'][0]['text'])
    if len(got)!=len(raw): return ['聞き取りの数']
    num=lambda s:re.findall(r'\d+',re.sub('[一ひ](?=試合|点|つ)','1',s.replace('ゼロ','0').replace('三番','3番').replace('三つ','3つ')))
    end=lambda s:kana(s)[-2:]
    return [(k,lines[k],g) for k,g in zip(raw,got) if num(lines[k])!=num(g) or end(lines[k])!=end(g) or any(n in lines[k] and not near(n,g) for n in names)]
def secs(f): w=wave.open(f); return w.getnframes()/w.getframerate()
def polish(src,dst,limit=None):   # 前後の無音を切り、音量をそろえ、48kHz にする。枠に入らない分だけ速くする（1.3倍まで）
    trim='silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse'
    run=lambda af:subprocess.run(['ffmpeg','-y','-loglevel','error','-i',src,'-af',af,'-ar','48000','-ac','1',dst],check=True)
    run(trim); d=secs(dst); sp=min(1.3,d/limit) if limit and d>limit else 1
    run(f'{trim},atempo={sp:.3f},loudnorm=I=-17:TP=-2:LRA=7'); return secs(dst),sp
def speak(src,out):
    D=json.load(open(src)); who='dunk' if D['sport']=='basket' else 'kick'; v=cfg()[who]['use']; st=PERSONA[who]['style']; os.makedirs(out,exist_ok=True)
    tl=lambda p:json.loads(subprocess.run(['node',H+'/cap.js',p,'telops'],check=True,capture_output=True,text=True).stdout.splitlines()[-1])
    t0=tl(src); lines={x[0]:reading(x[4] if len(x)>4 else x[3],[D['home'],D['away']]) for x in t0['telops']}
    lines['y']='以上、スコア予報でした。ほかの確率は、プロフィールのリンクから見て'+('くださいね。' if who=='kick' else 'ね！')
    slot={x[0]:x[2]-x[1] for x in t0['telops'] if x[0] in (('p0','p1','p2') if who=='kick' else ('p0','q0','q1'))}
    for n in range(4):   # 読みまちがい・切れを聞き取りで確かめ、だめなら読み直す（4回まで）
        raw=whole(lines,v,st,out,n); bad=heard(lines,raw,[READ.get(n,n) for n in (D['home'],D['away'])]) if raw else ['切り分け']
        if not bad: break
        print('読み直し',n+1,bad)
    else: raise SystemExit('読み上げが台本と合わない')
    dur={}
    for k,f in raw.items():
        dur[k],sp=polish(f,f'{out}/{k}.wav',slot.get(k)); print(k,round(dur[k],2),f'x{sp:.2f}' if sp>1 else '',lines[k])
        if k in slot and dur[k]>slot[k]+.3: print('  注意：枠より長い',round(slot[k],2))
    D['dur']=dur; p=out+'/day.json'; json.dump(D,open(p,'w'),ensure_ascii=False); t1=tl(p)
    at={x[0]:x[1] for x in t1['telops']}; at['y']=t1['T']['s6']+.15
    json.dump([dict(t=at[k],file=f'{out}/{k}.wav') for k in dur],open(out+'/voice.json','w')); return p
if __name__=='__main__':
    c=sys.argv[1]
    if c=='design':
        who,n=sys.argv[2],int(sys.argv[3]); P=PERSONA[who]; C=cfg(); os.makedirs(H+'/voices',exist_ok=True)
        for i in range(n):
            d=call('voices',{'store':True,'voice':{'model':MODEL,'type':'prompted','display_name':f"{P['name']}{i+1}",'gender':P['gender'],'language_code':'ja-JP','prompted':{'input':P['input']+P['vary'][i%3]}}}); C.setdefault(who,{}).setdefault('candidates',[]).append(d['id']); save(C)
            for j,t in enumerate(P['lines']): polish(tts(t,d['id'],P['style']),f"{H}/voices/{who}-{len(C[who]['candidates'])}-{j+1}.wav")
            print(who,len(C[who]['candidates']),d['id'])
    elif c=='use': C=cfg(); C.setdefault(sys.argv[2],{})['use']=sys.argv[3]; save(C)
    else: print(speak(sys.argv[2],sys.argv[3]))
