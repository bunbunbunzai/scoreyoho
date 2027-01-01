"""予報データ → 動画1本ぶんの材料。使い方: python3 video/material.py 20261219 出力先 [あす|きょう] [試合番号…]"""
import json,glob,sys,re,zlib,os,datetime
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0]=[R+'/site',R+'/scraper']
import sform,soccer,form,bands,sitekit,teams
def side(no): return soccer.OUTCOMES[no-1]['side']
def basket(p,g,day,bg,opts,mk):
    h,a=p['home'],p['away']; pr=p['probs']; F={'home':form.team_form(bg,h,day),'away':form.team_form(bg,a,day)}; fm={}
    for k,x in F.items(): fm[k]={'rec':f"{x['w']}勝{x['l']}敗",'sub':f"{'ホーム' if k=='home' else 'アウェイ'} {x[k+'_w']}勝{x[k+'_l']}敗",'l5':['勝' if y['margin']>0 else '負' for y in reversed(x['last10'][:5])]}
    hh=form.h2h(bg,h,a,day)
    if hh:
        x=hh[0]; hs,as_=x['home_score'],x['away_score']; cap=f"前回の対戦は{int(x['date'][4:6])}/{int(x['date'][6:])}、<br>{h if (teams.norm(x['home'])==teams.norm(h))==(hs>as_) else a}が<em>{max(hs,as_)}-{min(hs,as_)}</em>で勝ってるよ"
    else: cap=f"{h}は直近5試合で<em>{fm['home']['l5'].count('勝')}勝</em>、<br>{a}は<em>{fm['away']['l5'].count('勝')}勝</em>だよ"
    w=sitekit.win_pct(p,opts); hon=opts[p['marks']['◎']-1]
    return dict(sport='basket',mu=p['mu'],sigma=p['sigma'],total=form.expected_total(F['home'],F['away'],form.league_total(bg,day)),wdl=list(w),form=fm,capH2h=cap,
      capForm=f"{h}は今季<em>{fm['home']['rec']}</em>、<br>{a}は<em>{fm['away']['rec']}</em>だよ",rows0=f"{h if hon['side']=='home' else a}の{hon['lo']}"+(f"〜{hon['hi']}点差" if hon['hi'] else '点差以上'),
      bands=[dict(no=o['no'],side=o['side'],lo=o['lo'],hi=o['hi'],p=pr[o['no']-1]) for o in opts])
def main(day,out,when='あす',*only):
    os.makedirs(out,exist_ok=True); hist=json.load(open(R+'/data/soccer/hist.json')); G=json.load(open(f'{R}/data/winner/games/{day}.json')); G=G.get('games',G); made=[]; B=[x for f in glob.glob(R+'/data/bleague/*/*.json') for x in json.load(open(f)).values()]; OPT=json.load(open(R+'/data/winner/basket_options.json'))
    dt=datetime.date(int(day[:4]),int(day[4:6]),int(day[6:])); wd='月火水木金土日'[dt.weekday()]
    for f in sorted(glob.glob(f'{R}/predictions/{day}/*.json')):
        p=json.load(open(f))
        if only and p['gid'] not in only: continue
        g=G[p['gid']]; h,a=p['home'],p['away']; pr=p['probs']; mk={n:m for m,n in p['marks'].items()}
        pts=[s for s in re.split('。',p['summary']) if s and '見込み' not in s]; n0=max(0,3-len(pts))
        pts+=[q for q in reversed(p['points']) if '補正' not in q][:n0]
        base=dict(gid=p['gid'],home=h,away=a,league=p['league'],section=g.get('section',''),venue=g.get('venue',''),tipoff=g['tipoff'],when=when,dateL=f'{dt.month}月{dt.day}日（{wd}）',dateS=f'{dt.month}/{dt.day}({wd})',conf=p['confidence'],marks=p['marks'],sum3=sum(pr[n-1] for n in p['marks'].values()),top=pr[p['marks']['◎']-1],pts=pts[:3],seed=zlib.crc32(f"{day}-{p['gid']}".encode()))
        if p.get('sport')!='soccer':
            bg=[y for y in B if y.get('league')==p['league']]; json.dump({**base,**basket(p,g,day,bg,OPT,mk)},open(f'{out}/{p["gid"]}.json','w'),ensure_ascii=False); made.append(p['gid']); continue
        F={'home':sform.team_form(hist,h,day),'away':sform.team_form(hist,a,day)}; fmS={}
        for k,x in F.items():
            s='home' if k=='home' else 'away'
            fmS[k]={'rec':f"{x['w']}勝{x['d']}分{x['l']}敗",'sub':f"{'ホーム' if k=='home' else 'アウェイ'} {x[s+'_w']}勝{x[s+'_d']}分{x[s+'_l']}敗",'l5':['勝' if y['gf']>y['ga'] else '分' if y['gf']==y['ga'] else '負' for y in reversed(x['last5'])]}
        hh=sform.h2h(hist,h,a,day)
        if hh:
            x=hh[0]; d=f"{int(x['date'][4:6])}/{int(x['date'][6:])}"; hs,as_=x['home_score'],x['away_score']
            cap=(f"前回の対戦は{d}、<br>"+(f"<em>{hs}-{as_}</em>の引き分けでした" if hs==as_ else f"{x['home'] if hs>as_ else x['away']}が<em>{max(hs,as_)}-{min(hs,as_)}</em>で勝っています"))
        else: cap=f"{h}は直近5試合で<em>{fmS['home']['l5'].count('勝')}勝</em>、<br>{a}は<em>{fmS['away']['l5'].count('勝')}勝</em>です"
        order=sorted(range(1,19),key=lambda n:(-pr[n-1],'◎〇▲'.find(mk[n]) if n in mk else 9))[:6]
        d=dict(base,sport='soccer',lh=p['lh'],la=p['la'],
          wdl=[sum(pr[:7]),sum(pr[14:]),sum(pr[7:14])],form=fmS,capH2h=cap,capForm=f"{h}は今季<em>{fmS['home']['rec']}</em>、<br>{a}は<em>{fmS['away']['rec']}</em>です",
          rows=[dict(m=mk.get(n,''),l=soccer.label(n,h,a),p=pr[n-1],s=side(n)) for n in order],rows0=soccer.label(p['marks']['◎'],h,a),  )
        json.dump(d,open(f'{out}/{p["gid"]}.json','w'),ensure_ascii=False); made.append(p['gid'])
    return made
if __name__=='__main__': print(*main(*sys.argv[1:]))
