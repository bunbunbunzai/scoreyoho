"""動画の題名と説明文。python3 meta.py 材料.json → JSON（title, description, tags）。どの上げ方でも使う。"""
import json,sys
def meta(D):
    h,a=D['home'],D['away']; w=D['wdl']; s=D['sport']=='soccer'; lg='Jリーグ' if s and D['league'].startswith('J') else D['league'] if s else 'Bリーグ'
    p=[round(x) for x in w]
    if s: p=[p[0],p[2],p[1]]   # サッカーの材料は ホーム・引き分け・アウェイ の順
    t=f"{h} 対 {a} {D['dateS']} スコア予報｜勝つ確率 {h}{p[0]}%・{a}{p[1]}%"
    L=[f"{D['dateL']}{D['tipoff']} {D['league']} {h} 対 {a} の予報です。",
       f"勝つ確率：{h} {p[0]}%"+(f"・引き分け {p[2]}%" if s else '')+f"・{a} {p[1]}%",'',
       '予報士：'+('キック' if s else 'ダンク')+'（声はGeminiで作った合成音声です）',
       'くわしい確率は、チャンネルのプロフィールのリンク「スコア予報」へ。','',
       '動画を作った時点の予報です。サイトの予報は、試合の前に変わることがあります。','予報は確率の見込みで、当たるとは限りません。試合の映像は、予報の確率から1回抽選したシミュレーションで、実際の結果ではありません。くじは19歳から。','',
       f"#{lg} #スコア予報"]
    assert len(t)<=100
    return dict(title=t,description='\n'.join(L),tags=[lg,'スコア予報',h,a])
if __name__=='__main__': print(json.dumps(meta(json.load(open(sys.argv[1]))),ensure_ascii=False,indent=1))
