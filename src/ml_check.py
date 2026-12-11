"""ml_check.py — ML-проверка категорий: ищет вероятные ошибки категорий в derived.db.

Запуск после сборки (из папки derived):
    python ml_check.py          # обучение + флаги + файл на проверку (~5–10 минут)
    python ml_check.py --cv     # то же + честная проверка модели (5 частей, ещё ~10 минут)

Ничего в базе не меняет. Пишет review\\Вероятные ошибки категорий (ML).xlsx;
ваши отметки из прошлого файла (колонки «Верно?», «Ваше решение», «Комментарий») переносятся в новый.

Учителя (на чём модель учится):
  - товары магазинов с категорией по номеру (cat_src='номер'), кроме «не учителей» (catalog_categories.not_teacher);
  - ml_gold.db (label_kind='категория') — ручная разметка 07.12;
  - ml_gold2.csv — добор 07.12–08.12 (перекос по производителю, ложные пачки), проверен J;
  - ml_gold_review.csv — решения J по листу «Правила» 08.12 (да/верно → категория модели, нет → наша, комментарии → указанная);
  - товары, которые J отметил «верно» на листах «Товары» / «ОЕМ» прошлого файла.
  Категории из текста (фраза, словарь, название) в обучение НЕ берутся — иначе модель выучит ошибки правил.
Модель: логистическая регрессия по словам и кускам слов (3–5 букв) названия + производитель + FEATURES (раздел каталога и др.).
Флаг: модель за другую категорию с уверенностью >= P_TOP, а нашей даёт <= P_OWN.
"""
import os, re, sys, time, sqlite3, warnings
import numpy as np, pandas as pd
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

warnings.filterwarnings('ignore')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from catalog_categories import not_teacher, OEM_SRC

DB = os.path.join(HERE, 'derived.db')
GOLD_DB = os.path.join(HERE, 'ml_gold.db')
GOLD_CSV = [os.path.join(HERE, n) for n in ('ml_gold2.csv', 'ml_gold_review.csv', 'ml_gold3.csv')]   # позже в списке — главнее
OUT = os.path.join(HERE, 'review', 'Вероятные ошибки категорий (ML).xlsx')

# Признаки сверх названия и производителя. 'csec' — раздел каталога по номеру товара (art_info.section),
# 'shop' — магазин, 'sec' — раздел сайта из URL, 'price' — цена (по степеням двойки).
FEATURES = ['csec']
TEXT_SRC = ['фраза', 'шаблон', 'словарь', 'словарь англ', 'название', 'название без чисел']
P_TOP, P_OWN = 0.5, 0.1     # порог флага
MIN_TEACH = 10              # категории с меньшим числом учителей не проверяются
# J 07.12: верх и низ опор амортизатора перепутаны в обеих категориях — для модели это одна категория
MERGE = {'Верхняя опора амортизатора': 'Опора амортизатора (верх/низ)',
         'Нижняя опора амортизатора': 'Опора амортизатора (верх/низ)'}
MARK = 'Верно? (верно / неверно)'
RULE_MARK = 'Ваше решение (нет / минус-слово / верно)'


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


# ---------- данные ----------
def oem_set(con):
    """то же, что cat_by_phrase.oem_products: номер товара есть только в заводских каталогах"""
    am, oem = set(), set()
    for s, k in con.execute("select src, art_key from art_info"):
        (oem if s in OEM_SRC else am).add(k)
    return {(f, p) for f, p, k in con.execute("select fi, pid, key from product_numbers where role='own'") if k in oem and k not in am}


def rule_key(src, ref, title):
    """правило, по которому товар получил категорию; у «название» cat_ref пуст — ключом служит само название"""
    if isinstance(ref, str) and ref:
        return ref
    w = [x for x in re.findall(r'\w+', str(title).lower()) if src == 'название' or not re.search(r'\d', x)]
    return f'{src}: «{" ".join(w)}»'


def url_sec(s):
    """раздел сайта из URL: куски пути без последнего (это название товара) + id разделов вида path=2765_2778"""
    if not isinstance(s, str): return ''
    s = re.sub(r'^https?://[^/]+', '', s); q = re.findall(r'path=([\d_]+)', s)
    parts = [p for p in re.split(r'[/?&=]', s) if p][:-1]
    toks = [t for p in parts for t in re.split(r'[_\-.]', p.lower()) if len(t) > 2 and not t.isdigit()]
    return ' '.join(['sec_' + t for t in toks] + ['cid_' + x for x in (q[0].split('_') if q else [])])


def old_marks():
    """отметки J из прошлого файла: {лист: DataFrame}"""
    if not os.path.exists(OUT):
        return {}
    try:
        return pd.read_excel(OUT, sheet_name=None)
    except Exception as e:
        log('прошлый файл не прочитан:', e)
        return {}


def load(prev):
    con = sqlite3.connect(DB)
    d = pd.read_sql("select fi, pid, shop, title, maker, cat, cat_src, cat_ref from products_parsed where fi<>1000", con)
    a = pd.read_sql("select fi, pid, art_raw from product_arts where kind='shop'", con).drop_duplicates(['fi', 'pid'])
    d = d.merge(a, on=['fi', 'pid'], how='left')
    u = pd.read_sql("select fi, pid, url from product_urls", con).drop_duplicates(['fi', 'pid'])
    d = d.merge(u, on=['fi', 'pid'], how='left')
    d['sec'] = d.url.map(url_sec)
    pr = pd.read_sql("select fi, pid, price from products_parsed where fi<>1000", con)
    d = d.merge(pr, on=['fi', 'pid'], how='left')
    d['pbin'] = np.where(d.price.fillna(0) > 0, 'p' + np.floor(np.log2(d.price.clip(lower=1).fillna(1))).astype(int).astype(str), 'pnone')
    pn = pd.read_sql("select fi, pid, key from product_numbers where role='own'", con)
    a = pd.read_sql("select art_key, section from art_info where section is not null and section<>''", con)
    a['tok'] = a.section.str.lower().str.replace(r'[^\w ]', ' ', regex=True)
    cs = pn.merge(a[['art_key', 'tok']], left_on='key', right_on='art_key').groupby(['fi', 'pid']).tok \
        .agg(lambda x: ' '.join(sorted(set(x)))).rename('csec').reset_index()
    d = d.merge(cs, on=['fi', 'pid'], how='left'); d['csec'] = d.csec.fillna('')
    op = oem_set(con)
    d['oem'] = [(f, p) in op for f, p in zip(d.fi, d.pid)]
    tree = pd.read_sql("select cid, cat as tcat from cat_tree", con)
    con.close()

    g = pd.read_sql("select fi, pid, label_cid, label_kind from ml_gold", sqlite3.connect(GOLD_DB))
    for path in GOLD_CSV:
        if os.path.exists(path):
            g2 = pd.read_csv(path, sep=';', encoding='utf-8-sig')[['fi', 'pid', 'label_cid', 'label_kind']]
            g = pd.concat([g[~g.set_index(['fi', 'pid']).index.isin(g2.set_index(['fi', 'pid']).index)], g2])
            log(f'{os.path.basename(path)}: {len(g2)} строк')
    g = g.merge(tree.rename(columns={'cid': 'label_cid', 'tcat': 'gold_cat'}), on='label_cid', how='left')
    d = d.merge(g[['fi', 'pid', 'gold_cat', 'label_kind']], on=['fi', 'pid'], how='left')

    num = (d.cat_src == 'номер') & ~d.cat_ref.fillna('').map(not_teacher)
    gold = d.label_kind.eq('категория') & d.gold_cat.notna()
    d['y'] = np.where(gold, d.gold_cat, np.where(num, d['cat'], None))
    d['t_src'] = np.where(gold, 'ml_gold', np.where(num, 'номер', ''))

    # отметки J «верно» на листах «Товары» / «ОЕМ» -> учитель с нашей категорией
    n_ok = 0
    for sh in ('Товары', 'ОЕМ'):
        x = prev.get(sh)
        if x is None or MARK not in x:
            continue
        ok = x[x[MARK].astype(str).str.strip().str.lower().eq('верно')]
        key = set(zip(ok['Магазин'], ok['Название']))
        m = [(s, t) in key and not tt for s, t, tt in zip(d['shop'], d.title, d.t_src)]
        d.loc[m, 'y'] = d.loc[m, 'cat']; d.loc[m, 't_src'] = 'отметка J'; n_ok += sum(m)
    d['teacher'] = d.y.notna()
    d['out_scope'] = d.label_kind.eq('вне скоупа')
    d['y'] = d.y.replace(MERGE)
    d['cat_m'] = d['cat'].replace(MERGE)
    # группа для честной проверки: один номер детали — в одной части
    d['grp'] = np.where(d.t_src == 'номер', 'N:' + d.cat_ref.fillna('').str.split(' = ').str[0],
                        'P:' + d.fi.astype(str) + '_' + d.pid.astype(str))
    log(f'товаров {len(d)}; учителей {int(d.teacher.sum())} ({d[d.teacher].t_src.value_counts().to_dict()}); из отметок J {n_ok}')
    return d


# ---------- модель ----------
class Model:
    """TF-IDF слов + кусков слов 3–5 букв + производитель -> логистическая регрессия.
    solver='saga': lbfgs на ~380 категориях требует >8 ГБ памяти."""
    def _parts(self, df):
        return df.title.fillna('').str.lower(), df.maker.fillna('NOMAKER').str.lower()

    def _X(self, df):
        txt, mk = self._parts(df)
        X = [self.vw.transform(txt), self.vc.transform(txt), self.vm.transform(mk)]
        X += [self.extra[f].transform(df[self.COL[f]]) for f in FEATURES]
        return hstack(X).tocsr()
    COL = {'csec': 'csec', 'shop': 'shop', 'sec': 'sec', 'price': 'pbin'}

    def fit(self, df, y):
        txt, mk = self._parts(df)
        self.vw = TfidfVectorizer(token_pattern=r'(?u)\b\w+\b', min_df=2, sublinear_tf=True, max_features=30000).fit(txt)
        self.vc = TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5), min_df=3, sublinear_tf=True, max_features=40000).fit(txt)
        self.vm = TfidfVectorizer(token_pattern=r'.+', lowercase=False).fit(mk)
        mk_vec = {'csec': lambda: TfidfVectorizer(token_pattern=r'(?u)\b\w\w+\b', ngram_range=(1, 2), min_df=2, max_features=20000),
                  'shop': lambda: TfidfVectorizer(token_pattern=r'.+', lowercase=False),
                  'sec': lambda: TfidfVectorizer(token_pattern=r'\S+', min_df=3, max_features=5000),
                  'price': lambda: TfidfVectorizer(token_pattern=r'\S+')}
        self.extra = {f: mk_vec[f]().fit(df[self.COL[f]].where(df[self.COL[f]] != '', 'нет_данных')) for f in FEATURES}
        self.clf = LogisticRegression(C=10, solver='saga', max_iter=15, tol=1e-3, random_state=0).fit(self._X(df), y)
        self.classes_ = self.clf.classes_
        return self

    def proba(self, df):
        return self.clf.predict_proba(self._X(df))


def cross_check(t):
    from sklearn.model_selection import GroupKFold
    pred = np.empty(len(t), dtype=object)
    for k, (tr, te) in enumerate(GroupKFold(5).split(t, groups=t.grp)):
        m = Model().fit(t.iloc[tr], t.y.iloc[tr])
        pred[te] = m.classes_[m.proba(t.iloc[te]).argmax(1)]
        log(f'проверка: часть {k + 1} из 5')
    ok = pred == t.y.values
    log('честная проверка: угадано', f'{ok.mean():.1%}', {s: f'{ok[t.t_src.values == s].mean():.1%}' for s in t.t_src.unique()})
    pc = pd.DataFrame({'y': t.y, 'ok': ok}).groupby('y').ok.agg(['size', 'mean'])
    return f'{ok.mean():.1%}', pc


# ---------- файл ----------
def carry(new, old, keys, cols):
    """перенести отметки J из прошлого листа по ключу"""
    if old is None or not all(k in old for k in keys):
        return new
    o = old[keys + [c for c in cols if c in old]].dropna(subset=[c for c in cols if c in old], how='all').drop_duplicates(keys)
    new = new.drop(columns=[c for c in cols if c in o], errors='ignore').merge(o, on=keys, how='left')
    for c in cols:
        if c not in new: new[c] = ''
    return new


def build(d, m, prev, cv_text):
    t_cnt = d[d.teacher & ~d.out_scope].y.value_counts()
    ok_cats = set(t_cnt[t_cnt >= MIN_TEACH].index)
    c = d[d.cat_src.isin(TEXT_SRC) & ~d.teacher & ~d.out_scope & d['cat'].notna() & (d['cat'] != '')].copy()
    P = m.proba(c); idx = {k: i for i, k in enumerate(m.classes_)}
    o = np.argsort(-P, 1)
    c['ml_cat'] = m.classes_[o[:, 0]]; c['ml_p'] = P[np.arange(len(P)), o[:, 0]]
    c['ml_cat2'] = m.classes_[o[:, 1]]
    c['own_p'] = [P[i, idx[k]] if k in idx else np.nan for i, k in enumerate(c.cat_m)]
    c = c[c.cat_m.isin(ok_cats)]
    c['flag'] = (c.ml_cat != c.cat_m) & (c.ml_p >= P_TOP) & (c.own_p <= P_OWN)
    c['art'] = c.art_raw.fillna('')
    c['rule'] = [rule_key(a, b, t) for a, b, t in zip(c.cat_src, c.cat_ref, c.title)]
    log(f'проверено {len(c)}; флагов: магазины {int((c.flag & ~c.oem).sum())}, ОЕМ {int((c.flag & c.oem).sum())}')

    def items(x):
        x = x[x.flag].copy(); x['batch'] = x.rule.map(x.groupby('rule').size())
        x = x.sort_values(['batch', 'rule', 'ml_p'], ascending=[False, True, False])
        r = pd.DataFrame({'Магазин': x['shop'], 'Название': x.title, 'Пример артикула': x.art, 'Наша категория': x.cat_m,
                          'Откуда категория': x.cat_src, 'Правило': x.rule, 'Флагов у правила': x.batch,
                          'Категория модели': x.ml_cat, 'Уверенность модели': x.ml_p.round(2),
                          'Уверенность в нашей': x.own_p.round(3), 'Вторая догадка модели': x.ml_cat2})
        return r

    rows = []
    for rule, x in c[~c.oem].groupby('rule'):
        f = x[x.flag].sort_values('ml_p', ascending=False)
        if not len(f): continue
        ex = f.title.tolist() + ['', '']
        pri = 'A' if len(f) >= 4 and f.own_p.median() <= 0.01 else 'B'
        rows.append({'Приоритет': pri, 'Правило': rule, 'Откуда': x.cat_src.iloc[0], 'Наша категория': x.cat_m.value_counts().index[0],
                     'Товаров по правилу': len(x), 'Флагов': len(f), 'Доля несогласия': round(len(f) / len(x), 3),
                     'Что предлагает модель': '; '.join(f'{a} ×{b}' for a, b in f.ml_cat.value_counts().head(3).items()),
                     'Пример 1': ex[0], 'Пример артикула': f.art.iloc[0], 'Пример 2': ex[1], 'Пример 3': ex[2]})
    R = pd.DataFrame(rows).sort_values(['Приоритет', 'Флагов', 'Доля несогласия'], ascending=[True, False, False])
    sheets = {
        'Правила': carry(R, prev.get('Правила'), ['Правило'], [RULE_MARK, 'Комментарий']),
        'Товары': carry(items(c[~c.oem]), prev.get('Товары'), ['Магазин', 'Название'], [MARK, 'Комментарий']),
        'ОЕМ': carry(items(c[c.oem]), prev.get('ОЕМ'), ['Магазин', 'Название'], [MARK, 'Комментарий']),
    }
    if 'Добор учителей' in prev:            # лист проверен J 08.12 — переносим как есть
        sheets['Добор учителей'] = prev['Добор учителей']
    howto = [
        f'Вероятные ошибки категорий (ML) — {time.strftime("%d.%m.%Y %H:%M")}. Категории в базе не меняются — это список на проверку.',
        'Модель: логистическая регрессия по словам и кускам слов названия + производитель. Учителя: категория по номеру, ml_gold, ml_gold2, ваши отметки «верно».',
        f'Честная проверка (5 частей, один номер детали — в одной части): {cv_text}.',
        f'Флаг: модель за другую категорию с уверенностью ≥{P_TOP}, а нашей даёт ≤{P_OWN}. Проверены категории с ≥{MIN_TEACH} учителями; «вне скоупа» не проверялось.',
        'Верхняя и нижняя опора амортизатора для модели — одна категория «Опора амортизатора (верх/низ)».',
        f'Флагов: магазины {int((c.flag & ~c.oem).sum())}, ОЕМ {int((c.flag & c.oem).sum())} из {len(c)} проверенных товаров.',
        'Приоритет A — пачка от 4 флагов и модель почти уверена, что наша категория неверна (по проверке J 08.12: ~80% верных флагов); B — остальное (мелкие пачки: ~35–45%).',
        f'Признаки сверх названия и производителя: {", ".join(FEATURES) or "нет"}.',
        '«Правила» — флаги по правилу: одна отметка «нет» или минус-слово снимает пачку. «Товары» — по одному, крупные пачки сверху. «ОЕМ» — то же для ОЕМ (учителей у ОЕМ почти нет — доверять меньше).',
        'Отметки переносятся в следующий запуск; «верно» на листах «Товары»/«ОЕМ» идёт в обучение.',
    ]
    write(sheets, howto)


def write(sheets, howto):
    from openpyxl import load_workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    if os.path.exists(OUT):     # прошлый файл с отметками J не теряем: правила, ушедшие из флагов, иначе пропадут
        import shutil
        bak = OUT.replace('.xlsx', time.strftime(' (до %d.%m %H-%M).xlsx', time.localtime(os.path.getmtime(OUT))))
        if not os.path.exists(bak): shutil.copy2(OUT, bak); log('прошлый файл сохранён:', os.path.basename(bak))
    with pd.ExcelWriter(OUT, engine='openpyxl') as w:
        pd.DataFrame({'Как читать': howto}).to_excel(w, sheet_name='Как читать', index=False)
        for n, s in sheets.items():
            s.to_excel(w, sheet_name=n, index=False)
    wb = load_workbook(OUT)
    W = {'Название': 60, 'Правило': 45, 'Пример 1': 55, 'Пример 2': 40, 'Пример 3': 40, 'Что предлагает модель': 45, 'Как читать': 160}
    for ws in wb.worksheets:
        for cell in ws[1]:
            cell.font = Font(bold=True); cell.alignment = Alignment(wrap_text=True, vertical='top')
            h = str(cell.value); ws.column_dimensions[cell.column_letter].width = W.get(h, 16 if len(h) < 16 else 22)
            if h.startswith('Верно') or h.startswith('Ваше'):
                for r in range(2, ws.max_row + 1):
                    ws.cell(r, cell.column).fill = PatternFill('solid', fgColor='FFF2CC')
        ws.freeze_panes = 'A2'
        if ws.title != 'Как читать': ws.auto_filter.ref = ws.dimensions
    wb.save(OUT)
    log('записан', OUT)


def main():
    import sklearn
    log(f'scikit-learn {sklearn.__version__}, pandas {pd.__version__}')
    prev = old_marks()
    d = load(prev)
    t = d[d.teacher & ~d.out_scope].reset_index(drop=True)
    cv_text = 'не запускалась (python ml_check.py --cv)'
    if '--cv' in sys.argv:
        cv_text, _ = cross_check(t)
    log('обучение на всех учителях…')
    m = Model().fit(t, t.y)
    build(d, m, prev, cv_text)


if __name__ == '__main__':
    main()
