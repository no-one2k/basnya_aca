#!/usr/bin/env python3
"""Сбор крылатых фраз не из книг и фильмов → phrases.jsonl.

  phrases_fetch.py build   --raw DIR   скачать источники, вырезать отобранные фразы, убрать дубли
  phrases_fetch.py signals --raw DIR   замерить сигналы известности (долго, около 1,5 с на запрос)
  phrases_fetch.py level   --raw DIR   поставить уровень
  phrases_fetch.py control --raw DIR   показать сигналы на контрольных наборах (phrases_control.json)
  phrases_fetch.py check   --raw DIR   проверить, что текст и атрибуция дословно есть в источнике

Отбор и происхождение — phrases_picks.tsv (решал агент, читая словарные статьи). Тексты берутся
только из скачанных страниц. Всё скачанное кэшируется в DIR.
"""
import argparse, difflib, hashlib, html, json, os, re, sys, time
import urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'phrases.jsonl')
PICKS = os.path.join(HERE, 'phrases_picks.tsv')
UA = {'User-Agent': 'phrase-collector/1.0 (python-urllib)'}
SEROV = 'https://azbyka.ru/fiction/enciklopedicheskij-slovar-krylatyx-slov-i-vyrazhenij-serov/%d'
WEB = {
    'yagla': 'https://yagla.ru/blog/marketing/99-samyh-izvestnyh-sloganov-v-rossii',
    'izhkp': 'https://www.izh.kp.ru/daily/277833.5/5328010',
    'adpass': 'https://adpass.ru/reklama-90-v-rossii',
    'd90': 'http://d90.mirtesen.ru/blog/43639932292/8-fraz-iz-peredach-90-h-kotoryie-myi-do-sih-por-ispolzuem',
    'ozerov': 'https://news.ru/sport/takoj-hokkej-nam-ne-nuzhen-luchshie-citaty-kommentatora-nikolaya-ozerova',
    'life_comm': 'https://life.ru/p/1894378',
    'bombardir': 'https://bombardir.ru/articles/453327-glavnye-memy-rossiyskogo-futbola',
    'mutko': 'https://ria.ru/20161019/1111032346.html',
    'boris': 'https://geoglob.ru/history/boris-ty-prav',
    'komm_eltsin': 'https://www.kommersant.ru/doc/761764',
    'komm_polit': 'https://www.kommersant.ru/doc/2281372',
    'dmoscow': 'https://dailymoscow.ru/polit/vyskazyvaniya-rossiyskih-politikov-kotorye-stali-krylatymi-frazami',
    'vmcher': 'https://vm.ru/society/1044470-zdes-vam-ne-tut-top-20-samyh-yarkih-citat-viktora-chernomyrdina',
    'lifehack': 'https://lifehacker.ru/frazy-kotorye-nikto-ne-govoril',
    'rglozung': 'https://www.rg.ru/2013/09/20/lozungi-site.html',
}
# происхождения вне основного сбора: пограничные, решение за пользователем
BORDER = {'Библия', 'античный автор', 'пьеса', 'басня', 'песня из кино', 'нехудожественная книга'}
# одна фраза на разных языках или в сильно разных вариантах; остаётся первая из пары
SAME = [
    ('Жребий брошен', 'Alea iacta est'), ('Пришел, увидел, победил', 'Veni, vidi, vici'),
    ('Горе побежденным!', 'Vae victis'), ('Истина в вине', 'In vino veritas'),
    ('О времена! О нравы!', 'O tempora, o mores!'), ('О святая простота!', 'O sancta simplicitas'),
    ('Торопись медленно', 'Festina lente'), ('Ганнибал у ворот', 'Hannibal ante portas'),
    ('Если хочешь мира, готовься к войне', 'Si vis pacem, para bellum'),
    ('Так проходит мирская слава', 'Sic transit gloria mundi'),
    ('Пусть ненавидят – лишь бы боялись', 'Oderint, dum metuant'),
    ('Всё мое ношу с собой', 'Omnia mea mecum porto'), ('Рука руку моет', 'Manus manum lavat'),
    ('Какой артист погибает!', 'Qualis artifex pereo'), ('Третьего не дано', 'Tertium non datur'),
    ('Что позволено Юпитеру, то не позволено быку', 'Quod licet Iovi, non licet bovi'),
    ('Глас народа – глас Бога', 'Vox populi vox Dei'), ('Разделяй и властвуй', 'Divide et impera'),
    ('Пусть погибнет мир, но свершится правосудие', 'Fiat iustitia, et pereat mundus'),
    ('Ищите женщину', 'Cherchez la femme'), ('Раздавите гадину!', 'Écrasez l’infâme'),
    ('Я мыслю, – значит, существую', 'Cogito ergo sum'), ('Последний довод королей', 'Ultima ratio'),
    ('Через тернии к звездам', 'Per aspera ad astra'), ('Жизнь коротка, искусство вечно', 'Ars longa, vita brevis'),
    ('Или Цезарь, или ничто', 'Aut Caesar, aut nihil'), ('Идущие на смерть приветствуют тебя!', 'Ave, Caesar, morituri te salutant'),
    ('Дети, кухня, церковь', 'Kinder, Küche, Kirche'), ('Каждому свое', 'Каждому своё'),
    ('Положение обязывает', 'Noblesse oblige'), ('No pasaran!', 'Но пасаран'),
    ('А все-таки она вертится!', 'И всё-таки она вертится!'),
    ('Вам нужны великие потрясения, нам нужна Великая Россия', 'Им нужны великие потрясения — нам нужна Великая Россия!'),
    ('У нас секса нет', 'В СССР секса нет'), ('Собственность – это воровство', 'Собственность есть кража'),
    ('Есть три разновидности лжи: ложь, гнусная ложь и статистика', 'Ложь, наглая ложь и статистика'),
    ('Есть три разновидности лжи: ложь, гнусная ложь и статистика', 'Есть ложь, есть наглая ложь, и есть статистика.'),
    ('Хотели как лучше, а вышло как всегда', 'Хотели как лучше, а получилось как всегда'),
    ('Религия – опиум народа', 'Опиум народа'), ('Верую, потому что нелепо', 'Верую, ибо абсурдно'),
    ('А в остальном, прекрасная маркиза, / Всё хорошо, всё хорошо', 'Всё хорошо, прекрасная маркиза'),
    ('Каждая кухарка должна научиться управлять государством', 'Любая кухарка может управлять государством'),
    ('Эврика!', 'Эврика'), ('Политические проститутки', 'Политическая проститутка'),
    ('Райком закрыт, все ушли на фронт', 'Все ушли на фронт'), 
    ('Велика Россия, а отступать некуда, – позади Москва', 'Велика Россия, а отступать некуда — позади Москва!'),
    ('Юпитер, ты сердишься', 'Юпитер, ты сердишься, значит, ты не прав'),
    ('Если драка неизбежна, нужно бить первым.', 'Если драка неизбежна, бить надо первым'),
    ('Отродясь такого не бывало, и опять то же самое', 'Никогда такого не было, и вот опять'),
    ('Земля наша велика и обильна, а порядка в ней нет: приходите княжить и владеть нами', 'Земля наша велика и обильна, а порядка в ней нет'),
    ('Когда пришли за коммунистами, я промолчал (не протестовал), потому что не был коммунистом. Когда пришли за евреями, я промолчал, потому что не был евреем. Когда пришли за католиками, я промолчал, потому что был протестантом. А когда пришли за мной, к этому времени не осталось никого, кто мог бы вступиться за меня (протестовать)', 'Когда они пришли…'),
    ('Только первый шаг труден', 'Труден только первый шаг'),
    ('Всё возвращается на круги своя', 'На круги своя'),
    ('Перековать мечи на орала', 'Перекуют мечи свои на орала'),
    ('Каждому человеку свойственно ошибаться, но только дураки повторяют свои ошибки', 'Человеку свойственно ошибаться'),
    ('Весь мир насилья мы разрушим', 'Весь мир насилья мы разрушим до основанья, а затем...'),
    ('Я не халявщик. Я партнер!', 'Мы не халявщики. Мы – партнеры'),
    ('Мочить в сортире', 'Террористов будем мочить в сортире'),
]
# похожи по буквам, но это разные фразы
APART = {'государство это мы'}
DISPUTED = re.compile(r'приписыва|якобы|по преданию|по легенде|легенд|ошибочно|авторство|предположительно|'
                      r'не говорил|как указывают некоторые|не принадлежит|считается, что|как считается|нет свидетельств', re.I)
# имя: слова с заглавной, между ними допустимы частицы; переводы и толкования, тоже набранные курсивом, не проходят
NAME = re.compile(r"[А-ЯЁ][\w.’'-]*(?: (?:де|фон|да|ла|дю|ди|и|[А-ЯЁIVX(][\w.’')-]*))*(?=$|:| \{| \(|, )")
BYYEAR = re.compile(r"(?<![\w«.])(?:(?:США|СССР|КПСС|РФ|России|Франции|Великобритании|Англии|Германии|Пруссии|Австрии|Италии|Испании) )*"
                    r"([А-ЯЁ][\w.’'-]*(?: (?:де|фон|да|ла|дю|ди|[А-ЯЁIVX][\w.’'-]*))*) ?[({](?=псевдоним|р\. |ок\. |\d|I\d|[IVX]+ в)")
PLACE = re.compile(r'СССР|КПСС|США|Древне|Республик|Союза|Верховн|Советск|Пленум|Росси|Сандрикур|Дальн|Гомер|Шлёцер|Чемберлен')
AUTHOR = {'Абстрактной истины нет, истина всегда конкретна': 'В. И. Ленина',
          'А все-таки она вертится!': 'Галилео Галилею', 'Государство – это я!': 'Людовику XIV',
          'Коня! Коня ! Полцарства за коня!': 'Уильяма Шекспира'}
for t in (
        'Есть только миг между прошлым и будущим',
        'Кругом измена, и трусость, и обман',
        'Мальбрук в поход собрался',
        'Молчи, грусть, молчи!',
        'Не будите спящую собаку',
        'Поклониться тому, что сжигал, сжечь то, чему поклонялся',
        'Промедление смерти подобно',
        'Страсти-мордасти',
        'Цель оправдывает средства',
        'Чем хуже, тем лучше',
        'Разделяй и властвуй',
        'И примкнувший к ним Шепилов',
        'Железный занавес',
        'Пусть всегда будет солнце'):
    AUTHOR[t] = ''    # первое имя в статье — не автор
NOT_NAME = {'Акция', 'Библии', 'Библия', 'Повторенье', 'Точность', 'Пир', 'Бизнес', 'Люди', 'Врачу', 'Пословица', 'Поговорка',
            'Н', 'А', 'Август', 'Буржуа-дворянин', 'Кяервилль', 'Вампука', 'Верный', 'Из Библии', 'Ашукин Н'}
SWEAR = re.compile(r'хуй|хуя|хуё|пизд|\bеб|ёба|бляд|говн|\bсук[аиу]\b|сукин|обосра|дерьм|жоп|б…', re.I)
POLIT = re.compile(r'президент|премьер|министр|партии|политик|ленин|сталин|путин|ельцин|хрущ|горбач|троцк|рейхстаг|'
                   r'канцлер|революц|лозунг|депутат|император|корол|съезд|коммунист|нацист|фашист|кпсс|вкп', re.I)
CULT = re.compile(r'учён|учен|философ|писател|поэт|режисс|художник|физик|математик|врач|историк|критик|актер|актёр|'
                  r'композитор|экономист|богослов|лётчик|летчик|космонавт', re.I)


def get(url, raw, pause=1.0):
    os.makedirs(raw, exist_ok=True)
    f = os.path.join(raw, hashlib.md5(url.encode()).hexdigest())
    if not os.path.exists(f):
        for i in range(6):
            try:
                b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
                break
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 404) or i == 5:
                    raise
                time.sleep(int(e.headers.get('Retry-After') or 0) or 10 * (i + 1))
            except OSError:
                if i == 5:
                    raise
                time.sleep(5 * (i + 1))
        open(f, 'wb').write(b)
        time.sleep(pause)
    b = open(f, 'rb').read()
    t = b.decode('utf8', 'replace')
    return b.decode('cp1251', 'replace') if t.count('\ufffd') > 200 else t


def wiki(raw, **p):
    p.update(format='json', formatversion=2)    # чаще 13 запросов в минуту Википедия отвечает 429
    return json.loads(get('https://ru.wikipedia.org/w/api.php?' + urllib.parse.urlencode(p), raw, 4.6))


def clean(x):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', x))).strip()


def lines(t):
    t = re.sub(r'<(script|style|noscript|svg)\b.*?</\1>', '', t, flags=re.S | re.I)
    t = re.sub(r'</?(p|div|li|h\d|br|tr|td|blockquote|section|article)\b[^>]*>', '\n', t)
    return [y for y in (clean(x) for x in t.split('\n')) if y]


def norm(s):
    s = re.sub(r'\([^)]*\)', ' ', s.lower().replace('ё', 'е'))
    return ' '.join(re.sub(r'[^0-9a-zà-ÿа-я]+', ' ', s).split())


def cut(s, n=420):
    """Начало текста до n знаков, по границе предложения."""
    if len(s) <= n:
        return s
    m = [x.end() for x in re.finditer(r'[.!?»](?=\s)', s[:n])]
    return s[:m[-1]] if m and m[-1] > 60 else s[:n].rsplit(' ', 1)[0]


# --- источники: каждый отдаёт {текст фразы: {text, occasion, original, author, url}}

def src_serov(raw):
    out = {}
    for i in range(2, 31):
        for p in re.split(r'<span style="font-size: 16px;"><strong>', get(SEROV % i, raw))[1:]:
            h, _, b = p.partition('</strong>')
            ps = [x for x in re.findall(r'<p[^>]*>(.*?)</p>', b.split('* * *')[0], re.S) if clean(x)]
            text, full = clean(h), ' '.join(clean(x) for x in ps)
            orig, m = '', re.match(r'(?:С|Перевод с|Со) [\w-]+: ([^А-Яа-яЁё\[]{4,200})', full)
            if m:
                orig = m.group(1).strip(' .[')
            em = [clean(x).strip(' .,(') for x in re.findall(r'<em>(.*?)</em>', ' '.join(ps), re.S)]
            em = [m.group(0) for m in map(NAME.match, em) if m and m.group(0) not in NOT_NAME]
            # автор — первое имя курсивом; если курсива нет, первое имя с годами жизни; явные промахи — AUTHOR
            em += [m.group(1) for m in BYYEAR.finditer(full) if ' ' in m.group(1) and not PLACE.search(m.group(1))]
            em.insert(0, AUTHOR[text]) if text in AUTHOR else None
            out.setdefault(text, dict(text=text, occasion=cut(full), original=orig,
                                      author=em[0] if em else '', url=SEROV % i, full=full))
    return out


def src_dslov(raw):
    out, index = {}, get('https://dslov.ru/kf/', raw)
    for u in sorted(set(re.findall(r'href="(https://dslov.ru/kf/[^"]+\.htm)"', index))):
        t = re.sub(r'<script.*?</script>', '', get(u.replace(' ', '%20'), raw), flags=re.S)
        for m in re.finditer(r'<h5>(.*?)</h5>(.*?)(?=<h[1-6]|<div|$)', t, re.S):
            text = clean(m.group(1))
            full = ' '.join(filter(None, (clean(p) for p in re.findall(r'<p[^>]*>(.*?)</p>', m.group(2), re.S))))
            if text and text not in out:
                a = re.search(r'pers/pe\d+\.htm">(.*?)</a>', m.group(2))
                la = re.search(r'\(([^)А-Яа-я]{4,})\)\s*$', text)
                out[text] = dict(text=re.sub(r'\s*\([^)А-Яа-я]{4,}\)\s*$', '', text), occasion=cut(full),
                                 original=la.group(1) if la else '', author=clean(a.group(1)) if a else '',
                                 url=u, full=full)
    return out


def src_wp(raw, titles):
    out = {}
    for i in range(0, len(titles), 20):
        ch = titles[i:i + 20]
        q = wiki(raw, action='query', titles='|'.join(ch), redirects=1, prop='extracts|info', exintro=1,
                 explaintext=1, exlimit=20, inprop='url')['query']
        red = {x['from']: x['to'] for x in q.get('normalized', []) + q.get('redirects', [])}
        pages = {p['title']: p for p in q['pages']}
        for t in ch:
            p = pages.get(red.get(red.get(t, t), red.get(t, t)), {})
            full = re.sub(r'\s+', ' ', p.get('extract', '')).strip()
            if full:
                out[t] = dict(text=re.sub(r' \((фраза|лозунг)\)$', '', t), occasion=cut(full), original='',
                              author='', url=p['fullurl'], full=full, wp=p['title'])
    return out


def src_page(raw, key):
    """Обычная страница: атрибуция — абзац с фразой; у списков Википедии — ещё и её первое предложение."""
    if key.startswith('wp:'):
        p = wiki(raw, action='query', titles=key[3:], redirects=1, prop='extracts|info', explaintext=1,
                 inprop='url')['query']['pages'][0]
        ls = [x for x in (re.sub(r'\s+', ' ', y).strip() for y in p['extract'].split('\n')) if x]
        return p['fullurl'], ls
    return WEB[key], lines(get(WEB[key], raw))


def from_page(raw, key, text, origin):
    url, ls = src_page(raw, key)
    hit = [i for i, l in enumerate(ls) if text in l]
    if not hit:
        return None
    # нужен абзац с фразой и контекстом, а не заголовок
    i = next((i for i in hit if len(ls[i]) > len(text) + 25), hit[0])
    occ = ls[i]
    if len(occ) < len(text) + 25:
        occ = ls[0] if key.startswith('wp:') else ' '.join(ls[max(0, i - 1):i + 2])
    if len(occ) > 420:
        a = occ.find(text)
        occ = cut(occ[max(0, occ.rfind('. ', 0, a) + 1):].strip())
    au = {'wp:Путинизмы': 'Владимир Путин', 'wp:Черномырдинки': 'Виктор Черномырдин',
          'wp:Ленинские фразы': 'В. И. Ленин'}.get(key, '')
    return dict(text=text, occasion=occ, original='', author=au, url=url, full=occ)


def src_yagla(raw):
    out, on = [], False
    for l in lines(get(WEB['yagla'], raw)):
        if l == 'Слоганы из советской рекламы':
            on = True
        if l.startswith('Самые смешные'):
            break
        m = re.match(r'«(.+?)»(.*)$', l) if on else None
        if m and len(l) < 200:
            out.append(dict(text=re.sub(r' \(Главрыба\)$', '', m.group(1)), occasion=l, original='', author='',
                            url=WEB['yagla'], full=l))
    return out


def topic(o, origin):
    if o['author'] in ('Владимир Путин', 'Виктор Черномырдин', 'В. И. Ленин') or o['list'].startswith('komm'):
        return 'политика и история'
    if origin in ('реклама', 'спорт', 'анекдот', 'эстрада и ТВ', 'басня', 'пьеса', 'Библия'):
        return {'анекдот': 'юмор', 'эстрада и ТВ': 'эстрада и ТВ', 'басня': 'литература', 'пьеса': 'литература',
                'Библия': 'религия'}.get(origin, origin)
    if origin in ('песня', 'песня из кино'):
        return 'песня'
    if origin == 'античный автор':
        return 'античность'
    a = [(m.start(), n) for n, r in (('политика и история', POLIT), ('наука и культура', CULT))
         for m in [r.search(o['full'])] if m]
    return min(a)[1] if a else 'политика и история' if origin == 'лозунг или девиз' else 'прочее'


def build(raw):
    picks = [l.rstrip('\n').split('\t') for l in open(PICKS, encoding='utf8')][1:]
    S, D = src_serov(raw), src_dslov(raw)
    W = src_wp(raw, [t for s, _, t in picks if s == 'wp'])
    recs, miss = [], []
    for s, origin, t in picks:
        o = {'serov': S, 'dslov': D, 'wp': W}[s].get(t) if s in ('serov', 'dslov', 'wp') else from_page(raw, s, t, origin)
        if o:
            recs.append(dict(o, list=s.split(':')[0] if ':' in s else s, origin=origin))
        else:
            miss.append((s, t))
    recs += [dict(o, list='yagla', origin='реклама') for o in src_yagla(raw)]
    print('отобрано', len(picks), 'найдено в источниках', len(recs), 'не найдено', miss)

    # дубли внутри сбора: точное совпадение, пары SAME, похожесть
    same = {norm(b): norm(a) for a, b in SAME if norm(a) != norm(b)}
    groups, keys = [], []
    for r in recs:
        k = same.get(norm(r['text']), norm(r['text']))
        hit = None
        for i, kk in enumerate(keys):
            if any(k == x or (not {k, x} & APART and min(len(k), len(x)) > 11 and abs(len(k) - len(x)) < 9
                   and difflib.SequenceMatcher(None, k, x).quick_ratio() > .87
                   and difflib.SequenceMatcher(None, k, x).ratio() > .87) for x in kk):
                hit = i
                break
        if hit is None:
            groups.append([r]); keys.append({k, norm(r['text'])})
        else:
            groups[hit].append(r); keys[hit] |= {k, norm(r['text'])}
    # независимые списки, в которых фраза есть, считаем по полным источникам, а не по отбору
    full = {'serov': {norm(t) for t in S}, 'dslov': {norm(t) for t in D}}
    corpus = {}
    for f in ('quotes.jsonl', 'kino_ogon_quotes.jsonl'):
        for l in open(os.path.join(HERE, f), encoding='utf8'):
            q = json.loads(l)
            corpus.setdefault(norm(q['text']), q)
    out, dup = [], []
    for g, kk in zip(groups, keys):
        r = g[0]
        ls = {x['list'] for x in g} | {n for n, s in full.items() if kk & s}
        hit = next((corpus[k] for k in kk if k in corpus and len(k) > 5), None)
        if hit and r['origin'] in BORDER:
            dup.append((r['text'], hit['work'])); continue
        alltext = ' '.join(x['full'] for x in g)
        flags = []
        if re.search(r'президент|партия|партии|выбор|Путин|Ельцин|лозунг|Украин|Лукашенко', alltext) and \
                re.search(r'(19[89]\d|20[012]\d)', alltext) and r['origin'] not in BORDER | {'реклама', 'спорт'}:
            flags.append('современная политика')
        if re.search(r'нацист|фашистск|третьего рейха|\bСС\b|гитлер', alltext, re.I):
            flags.append('нацизм')
        if re.search(r'экстремист', alltext, re.I):
            flags.append('признано экстремистским')
        if re.search(r'\bжид', r['text'], re.I):
            flags.append('оскорбительное')
        if SWEAR.search(r['text']):
            flags.append('мат и грубое')
        if 'мем' in re.findall(r'мем', alltext) and re.search(r'интернет-мем', alltext):
            flags.append('стала интернет-мемом')
        texts = []
        for x in g[1:]:
            if x['text'] != r['text'] and x['text'] not in texts:
                texts.append(x['text'])
        wp = next((x['wp'] for x in g if x.get('wp')), '')
        first = cut(r['occasion'], 160)
        out.append(dict(
            text=r['text'], work=first, section=topic(r, r['origin']), author='Библия' if r['origin'] == 'Библия' else next((x['author'] for x in g if x['author']), ''),
            url=r['url'], source=r['list'], kind='phrase', backlinks=None,
            variants=texts, original=next((x['original'] for x in g if x['original']), ''), occasion=r['occasion'],
            origin=r['origin'], scope='граница' if r['origin'] in BORDER else 'основной',
            disputed=bool(DISPUTED.search(alltext)), flags=flags, lists=sorted(ls), in_corpus=hit['work'] if hit else '',
            other_urls=sorted({x['url'] for x in g[1:]} - {r['url']}), wp_title=wp, fame={}, level=''))
    save(out)
    print('после склейки', len(groups), 'есть в корпусе и убраны', len(dup), 'итог', len(out))
    for d in dup:
        print('  в корпусе:', d)


def load():
    return [json.loads(l) for l in open(OUT, encoding='utf8')]


def save(rs):
    with open(OUT + '.tmp', 'w', encoding='utf8') as f:
        for r in rs:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    os.replace(OUT + '.tmp', OUT)


# --- сигналы известности

def query(p):
    p = re.sub(r'\([^)]*\)', ' ', p).split(' / ')[0] if len(p.split(' / ')[0].split()) > 3 else re.sub(r'\([^)]*\)|/', ' ', p)
    return ' '.join(re.sub(r'[^\w\s’\'-]|(?<!\w)-|-(?!\w)', ' ', p).split()[:7])


def wp_hits(p, raw):
    """Сколько статей ruwiki содержат фразу дословно."""
    return wiki(raw, action='query', list='search', srsearch='"%s"' % query(p), srlimit=1,
                srinfo='totalhits')['query']['searchinfo']['totalhits']


def news(p, raw):
    """Google Новости, RSS: сколько публикаций (не больше 100) и в скольких заголовках фраза стоит дословно."""
    u = 'https://news.google.com/rss/search?' + urllib.parse.urlencode(
        dict(q='"%s"' % query(p), hl='ru', gl='RU', ceid='RU:ru'))
    t = [i.findtext('title') for i in ET.fromstring(get(u, raw, 1.5)).iter('item')]
    return len(t), sum(norm(query(p)) in norm(x) for x in t)


def views(title, raw):
    """Просмотры статьи о фразе за 2025-12…2026-11, в среднем за месяц."""
    u = 'https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/ru.wikipedia/all-access/user/%s/monthly/2025120100/2026113000'
    try:
        r = json.loads(get(u % urllib.parse.quote(title.replace(' ', '_'), safe=''), raw))
    except urllib.error.HTTPError:
        return 0
    return round(sum(x['views'] for x in r['items']) / 12)


def fame(r, raw):
    h = n = t = 0
    for p in [r['text']] + r['variants'][:2]:
        h = max(h, wp_hits(p, raw)); a, b = news(p, raw); n = max(n, a); t = max(t, b)
    return dict(news=n, headlines=t, wp_hits=h, lists=len(r['lists']),
                wp_views=views(r['wp_title'], raw) if r['wp_title'] else None)


def grade(r):
    """Уровень. Пороги выбраны по первому контрольному набору и проверены на втором (phrases_control.json).
    Для редких фраз Google Новости дают 8–10 публикаций без самой фразы, поэтому счёт до 10 сам по себе ничего не значит."""
    f = r['fame']
    short = len(query(r['text']).split()) <= 2 and f['lists'] < 2 and not r['wp_title']    # счёт ловит обычную речь
    if (f['news'] >= 20 or (f['news'] > 10 and f['wp_hits'] >= 9)) and not short:
        return 'широко известная'
    if f['news'] > 10 or f['wp_hits'] >= 9 or (f['news'] >= 8 and f['headlines'] >= 2):
        return 'известная'
    return 'малоизвестная'


def level(raw):
    rs = load()
    for r in rs:
        r['level'] = grade(r)
    save(rs)


def control(raw):
    """Замер на контрольных наборах: известные и малоизвестные фразы, выбранные до замера."""
    rs = {r['text']: r for r in load()}
    for name, c in json.load(open(os.path.join(HERE, 'phrases_control.json'), encoding='utf8')).items():
        for g in ('known', 'obscure'):
            print('##', name, g)
            for t in c[g]:
                r = rs.get(t) or dict(text=t, variants=[], lists=[], wp_title='', fame={})
                r['fame'] = r['fame'] or fame(r, raw)
                print('  ', grade(r), t[:50], r['fame'])


def signals(raw):
    rs = load()
    for i, r in enumerate(rs):
        r['fame'] = fame(r, raw)
        if i % 50 == 0:
            print(i, len(rs), r['text'][:40], r['fame'], flush=True)
    save(rs)


def check(raw):
    """Текст и атрибуция каждой записи дословно есть на странице её url."""
    rs, bad = load(), []
    ws = lambda x: re.sub(r'\s+', ' ', x)
    pages = {}
    titles = [l.rstrip('\n').split('\t')[2] for l in open(PICKS, encoding='utf8') if l.startswith('wp\t')]
    for t, o in src_wp(raw, titles).items():    # имя статьи или перенаправления, на которое ответила Википедия
        pages[o['url']] = ' '.join([pages.get(o['url'], ''), t, o['full']])
    for r in rs:
        u = r['url']
        if u not in pages:
            if 'wikipedia.org' in u:
                pages[u] = ws(wiki(raw, action='query', titles=urllib.parse.unquote(u.rsplit('/', 1)[1]), redirects=1,
                                   prop='extracts', explaintext=1)['query']['pages'][0]['extract'])
            else:
                pages[u] = ws(' '.join(lines(re.sub(r'</?(em|strong|b|i|a|span)\b[^>]*>', '', get(u.replace(' ', '%20'), raw)))))
        for k in ('text', 'occasion', 'original', 'author'):
            if r[k] and ws(r[k]) not in pages[u]:
                bad.append((r['source'], k, r['text'][:50], r[k][:70]))
    print('записей', len(rs), 'страниц', len(pages), 'расхождений', len(bad))
    for b in bad:
        print('  ', b)


if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('cmd', choices=['build', 'signals', 'level', 'control', 'check'])
    a.add_argument('--raw', required=True)
    a = a.parse_args()
    globals()[a.cmd](a.raw)
