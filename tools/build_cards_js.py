"""data/cards_full.json（gw_parse.py の出力）から、卓で読む cards.js を作る
使い方: python3 tools/build_cards_js.py data/cards_full.json cards.js"""
import json, re, sys, unicodedata

# G が出す国力（対戦卓の G 置き場の集計用）。文面の「(自動A):…紫国力1を発生する」を読む
# gp = [色, 数, 条件]。条件 '' いつも / 'R' リロール状態の場合 / 'myTurn' 自軍ターンの間 / 'myDeploy' 自軍配備フェイズの間
# 読めない物（効果で色が決まる等）は gp を付けない → 卓では「？」
def gen_power(text):
    for x in text:
        if not x.startswith('(自動A)'): continue
        x2 = re.search(r'([白青緑黒赤茶紫])国力Xを発生する.*コインの個数\+1', x)  # タメG：コインなしで1。コインの分は数えない
        if x2: return [x2.group(1), 1, '']
        t = re.search(r'自軍ターン中、([白青緑黒赤茶紫])国力(\d)、敵軍ターン中', x)  # 流転する世界の陣営G（ネオ・ジオン など）
        if t: return [t.group(1), int(t.group(2)), 'myTurn']
        m = re.search(r'([白青緑黒赤茶紫])\s*国力(\d)を発生する', x)
        if not m: continue
        cond = 'R' if 'リロール状態の場合' in x else 'myDeploy' if '配備フェイズ' in x else 'myTurn' if '自軍ターンの間' in x else ''
        return [m.group(1), int(m.group(2)), cond]
    return None
# ヴァリアブルの逆側の文面（2026-12-16）。本物はカードの下に逆さに刷ってあり、ヴァリアブルで G として出すと
# その文面だけが効く。Wiki のカードのページでは、表の文面の後の「Generation」の行の次（ユニットは戦闘力の行の次）に書いてある。
# cards_full.json には入っていないので、生ページ（data/raw/wiki_pages.json）から拾う → vx。国力が読めれば vgp（gp と同じ形）
def norm(s):
    s = unicodedata.normalize('NFKC', s)
    return re.sub(r'[ \t]+', ' ', s).strip()
CARD_HEAD = re.compile(r'^(UNIT|CH[A-Z]{4,8}|CAHARACTER|CO[A-Z]{4,6}|OP[A-Z]{5,8}|GENERATION|ACE|G)\s*(\([A-Z・]+\))?$', re.I)
def variable_back(raw, no, unit):
    ls = [norm(l) for l in raw.split('\n')]
    ls = [l for l in ls if l and l not in ('@@PRE@@', '@@/PRE@@', '[部分編集]')]
    for i, l in enumerate(ls):
        if not re.match(re.escape(no) + r'(\s|$)', l): continue
        for j in range(i + 1, min(i + 30, len(ls))):
            if re.match(r'^[A-Z]{1,3}-', ls[j]) and CARD_HEAD.match(ls[j - 1]): break   # 次のカード
            hit = re.fullmatch(r'generation', ls[j], re.I) or (unit and re.search(r'\[[^\]]*\]\[[^\]]*\]\[[^\]]*\]$', ls[j]))
            if not hit: continue
            out = []
            for k in range(j + 1, len(ls)):
                if not re.match(r'^[（(]', ls[k]): break
                out.append(ls[k].replace('：', ':'))
            if out: return out
    return None
src, dst = sys.argv[1], sys.argv[2]
d = json.load(open(src, encoding='utf-8'))
RAW = {str(p['id']): p.get('raw', '') for p in json.load(open('data/raw/wiki_pages.json', encoding='utf-8'))}
TY = {'UNIT': 'U', 'CHARACTER': 'CH', 'COMMAND': 'C', 'OPERATION': 'O', 'GENERATION': 'G', 'ACE': 'A'}
groups, order = {}, []
for p in d:  # 名前・コスト・テキスト・戦闘力が同じ収録違いは1枚にまとめる
    key = (p['name'], p['type'], p['color'], tuple(p['cost']), tuple(p['text']), tuple(p.get('stats') or []), json.dumps(p.get('alt'), ensure_ascii=False))
    if key not in groups:
        groups[key] = {'p': p, 'nos': [], 'sets': []}
        order.append(key)
    g = groups[key]
    g['nos'].append(p['no'])
    g['sets'] += [s for s in p['sets'] if s and s not in g['sets']]
# 前の cards.js の id は変えない（保存済みデッキが別カードを指さないように）。
# 新しく読めるようになった収録（例：ガンダムエクシア U-00-1）が前からある SP-70 の前に来ても、前の id を使う
old_ids = {}
try:
    t = open(dst, encoding='utf-8').read()
    for oc in json.loads(t[t.index('['):t.rindex(']') + 1]):
        for no in oc['no']:
            old_ids.setdefault((no, oc['n']), []).append(oc['id'])
except FileNotFoundError:
    pass
def fix_x_cost(c):
    # 「2-5-X R」「1-X-1 U」「2-X-Y C」のように国力に X・Y がある物は、gw_parse が数字までしか読まず
    # 残りがレア度に入っている。レア度の頭から読み直して空いている所を埋める（k に 'X' などの文字が入る）
    k = c['k']
    m = re.match(r'^([0-9XY]+(?:-[0-9XY]+)*)(?:\s+(.*))?$', c['r'] or '')
    if not m or not re.search(r'[XY]', m[1]):
        return
    toks = ['X' if t == 'XX' else int(t) if t.isdigit() else t for t in m[1].split('-')]
    holes = [i for i, v in enumerate(k) if v is None]
    if holes == [2] and len(toks) == 2 and not c.get('d'):  # 「紫 1-1-X-0」＝紫1＋任意1（ダブルオー紫「2-2-4-1」と同じ形）
        c['k'], c['d'], c['r'] = [k[0]] + toks, ['任意', k[1]], m[2] or ''
        return
    if len(toks) != len(holes) or holes != list(range(3 - len(holes), 3)):
        return
    for i, v in zip(holes, toks):
        k[i] = v
    c['r'] = m[2] or ''


out, seen = [], set()
for k in order:
    g = groups[k]; p = g['p']
    keep = [i for no in g['nos'] for i in old_ids.get((no, p['name']), []) if i not in seen]
    cid = keep[0] if keep else f"{p['no']}|{p['name']}"; n = 2
    while cid in seen:
        cid = f"{p['no']}|{p['name']}#{n}"; n += 1
    seen.add(cid)
    c = {'id': cid, 'n': p['name'], 't': TY.get(p['type'], p['type']), 'c': p['color'],
         'k': [None if x in (None, '*') else int(x) if str(x).isdigit() else x for x in p['cost']],
         'r': p['rarity'], 'x': p['text'], 'no': g['nos'], 's': g['sets']}
    fix_x_cost(c)
    for src_k, dst_k in (('dual', 'd'), ('model', 'm'), ('stats', 'st'), ('tags', 'tg'), ('traits', 'tr'), ('alt', 'alt')):
        if p.get(src_k): c[dst_k] = p[src_k]
    if c['t'] == 'G' and gen_power(p['text']): c['gp'] = gen_power(p['text'])
    if any(re.search(r'^(【[^】]*】\s*)?(\S+\s+)*ヴァリアブル\((\d+|X)\)', x) for x in p['text']):
        pg = re.search(r'pages/(\d+)\.html', p.get('page') or '')
        vx = pg and variable_back(RAW.get(pg.group(1), ''), p['no'], c['t'] == 'U')
        if vx:
            c['vx'] = vx
            if gen_power(vx): c['vgp'] = gen_power(vx)
    out.append(c)
open(dst, 'w', encoding='utf-8').write('window.GW_CARDS=' + json.dumps(out, ensure_ascii=False, separators=(',', ':')) + ';\n')
print(len(d), '->', len(out))
