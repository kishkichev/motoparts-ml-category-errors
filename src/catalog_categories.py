# -*- coding: utf-8 -*-
"""Категории строк aftermarket-каталогов — по таблице «Каталоги → категории.xlsx» (решение J 01.12).

Каталог раскладывается по дереву не общими регулярками по названию, а таблицей: на каждый каталог —
ключ (колонка/шаблон названия, раздел + название, начало названия) -> категория дерева. Таблицу
предзаполняет make_cat_table.py, правит J. Строка включённого каталога, которой нет в таблице
(или категория пустая), остаётся БЕЗ категории и уходит в список «не разобрано» (решение J 01.12, вариант «а»).

Каталоги, которых нет в ENABLED, собираются по-старому (тип по названию из parts.py).
shop_33 (shop_33) — магазин, rule_fender — наше правило, не каталог: в таблицу не входят.
"""
import re, os

# пачки (решение J 01.12): 1 — категория из колонки/шаблона + Pro-X; 2 — семейство Vertex Finder; 3 — Polisport, R-Tech, Athena, P-Tech
PACK1 = ["namura", "hgs", "newfren", "galfer", "ferodo", "hiflo", "jt", "ebc", "braking", "yuasa", "denso", "moto_master", "wiseco", "prox"]
PACK2 = ["vertex", "all_balls", "hot_rods", "pivot_works", "cylinder_works", "hot_cams", "arrowhead", "fuel_star"]
PACK3 = ["polisport", "rtech", "athena", "ptech"]
PACK4 = ["acerbis", "wiseco24"]                   # 06.12 (J, пункт 4): прайс Acerbis + каталоги 2021/новинки; Wiseco 2024 (PDF)
PACKS = {1: PACK1, 2: PACK2, 3: PACK3, 4: PACK4}
ENABLED = set(PACK1) | set(PACK2) | set(PACK3) | set(PACK4)   # каталоги, у которых категория берётся ТОЛЬКО из таблицы (пачка 1 — J 01.12, пачка 2 — J 02.12, пачка 3 — J 02.12 вечер)

NOT_CATALOG = {"shop_33", "rule_fender"}
TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "review", "Каталоги → категории.xlsx")


def _norm(n):
    """шаблон названия: нижний регистр, без скобок, всё с цифрами -> #"""
    n = (n or "").lower().replace("ё", "е")
    n = re.sub(r"\([^)]*\)", " ", n)
    n = re.sub(r"[^\s]*\d[^\s]*", "#", n)                # слова с цифрами (номера, объёмы, годы, «d.54») -> #
    n = re.sub(r"(?:#\s*)+", "# ", n)
    n = re.sub(r"\s+", " ", n).strip(" -/,#")
    return n


# семейство Vertex Finder: вид товара — английская фраза в начале названия, до итальянского перевода («/», « - »),
# до марки мотоцикла или до первого слова с цифрой (модель, диаметр, годы). Пример: «Vertex TOP END PISTON KIT HONDA D.91 CR500» -> «top end piston kit»
_VX_PREFIX = re.compile(r"(?i)^\s*(?:vertex|all balls|hot rods|pivot works|cylinder works|hot cams|arrowhead(?:\s+aep)?|fuel star)\s+")
_MAKES = {"honda", "yamaha", "kawasaki", "suzuki", "ktm", "husqvarna", "husaberg", "gas", "gasgas", "beta", "sherco", "tm", "fantic",
          "aprilia", "triumph", "polaris", "can-am", "rieju", "kawasaki/suzuki", "honda/yamaha", "ktm/husqvarna", "betamotor",
          # семейства моделей без цифр («… COLLARS KX», «… ALBERO MOT. CRF») — тоже конец фразы
          "cagiva", "cobra", "rotax", "minarelli", "vor", "husquarna", "moto", "k", "lt", "dr", "dr-z", "yfm", "kfx", "kdx", "rmx", "raptor",
          "kx", "kxf", "klx", "klr", "cr", "crf", "cre", "xr", "rm", "rmz", "rm-z", "drz", "yz", "yzf", "wr", "ttr", "sx", "sxf", "exc", "xc", "te", "tc", "fc", "fe", "mc", "ex"}
def _vx_head(name, art=None, src=None):
    n = _VX_PREFIX.sub("", name or "")
    m = re.match(r"(?i)^\s*(kit\s+)?dischi\b", n)                       # Vertex: «DISCHI FRIZIONE-Friction-CR80», «KIT DISCHI FRIZIONE - Steel …»
    if m:
        kind = next((k for k in ("friction", "steel", "alloy") if re.search(k, n, re.I)), "")
        return ("kit " if m.group(1) else "") + "dischi frizione" + (" " + kind if kind else "")
    if art and str(art).strip("* ").upper() == n.strip("* ").upper(): n = ""      # «Vertex 22359A*» — вместо названия артикул
    n = re.split(r"\s*/\s*|\s+-\s*|\s*-\s+|\s\*", n)[0]               # «KIT/KIT …», «CONROD - BIELLA», «KIT- REVISIONE»
    out = []
    for w in n.split():
        lw = w.lower()
        if re.search(r"\d", lw) or lw.strip(",.") in _MAKES or re.match(r"^d[.(]", lw): break
        parts = re.split(r"[.\-]", lw)                                    # «pist.yamaha», «inner-kawasaki», «monoam.husqvarna»
        if len(parts) > 1 and any(p in _MAKES for p in parts[1:] if p):
            out.append(lw[:len(parts[0])]); break
        out.append(lw)
    h = " ".join(out).strip(" ,.-") or "(без названия)"
    if h.startswith("pist"): h = "pist"                                    # Vertex PIST./PIST.YAMAHA/PIST. CAGIVA — всё поршни
    if src == "hot_cams" and (h.startswith("camshaft") or h == "(без названия)"):  # Hot Cams: впускной/выпускной — по хвосту номера (2266-1IN, 2197-1E, 2216-EXBLD)
        a = str(art or "").upper(); nm = (name or "").lower()
        side = ("in" if re.search(r"-\d*IN", a) else "ex" if re.search(r"-\d*EX|-\d*E\*?$|-\d*E(?:BLD|GS)", a) else
                "in" if re.search(r"\bintake\b|\bint\b", nm) else "ex" if re.search(r"\bexhaust\b|\bexh\b", nm) else "")   # 02.12: 4111-1EXGS; HC000xx — по словам
        if side: h += " | " + side
    return h


# пачка 3 (02.12): Polisport — раздел + вид без цвета; R-Tech — вид ЗАГЛАВНЫМИ до цвета/модели; Athena — раздел + начало до « / »; P-Tech — без марок, цифр и « for …»
_COLORS = {"bk", "wh", "black", "white", "oem", "color", "colour", "red", "blue", "orange", "yellow", "green", "grey", "gray", "n-grey", "wk", "or",
           "rd", "bl", "ye", "gr", "gn", "neon", "fluo", "light", "dark", "silver", "aluminum", "aluminium", "transparent", "smoke", "clear",
           "carbon", "gold", "titanium", "purple", "pink", "beige", "brown", "matt", "matte", "glossy", "chrome", "k", "k-orange", "e-blue",
           "or-ktm", "flo-y", "r-beta", "hq-bl", "hq-ylw", "ylw", "fluo-r", "fluo", "flo", "nardo", "flo-yellow", "quantum", "navy", "hbg", "bl", "wht"}
def _is_color(lw):
    parts = [p for p in re.split(r"[/\-]", lw) if p]
    return lw in _COLORS or (parts and all(p in _COLORS for p in parts))
_P3_MAKES = (_MAKES - {"gas", "k", "tc", "te", "fe", "fc", "mc", "ex"}) | {"talaria", "stark", "varg", "xtrainer", "x-trainer", "surron", "sur-ron", "gasgas", "zero", "rr", "rs", "hva", "husky", "rieju", "hsq", "gg", "hq", "ktm/hsq"}
def _p3_words(n, stop_title=False):
    out = []
    for w in n.split():
        lw = w.lower().strip(",.()")
        if not lw: continue
        if re.search(r"\d", lw) or lw in _P3_MAKES or _is_color(lw): break
        if stop_title and w[:1].isupper() and not w.isupper(): break        # R-Tech: вид — ЗАГЛАВНЫМИ, цвет/модель — «White», «Beta Red»
        out.append(lw)
    return " ".join(out)
def _p3_head(src, name, section):
    n = re.sub(r"(?i)^\s*(?:polisport|r-tech|p-tech|athena)\s+", "", name or "")
    if src == "polisport":
        return "%s | %s" % (re.sub(r"(?i)^polisport\s+", "", section or "").lower(), _p3_words(re.sub(r"\([^)]*\)", " ", n)) or "(без названия)")
    if src == "rtech":
        n = re.split(r"\s/\s|/", n)[0]
        n = re.sub(r"(?i)^\s*(?:(?:gas gas|ktm|yamaha|honda|kawasaki|suzuki|husqvarna|husaberg|triumph|beta|sherco|tm|fantic|talaria|stark|surron|rieju|gasgas)\s+)+", "", n)
        n = re.sub(r"(?i)^protections-protezioni\s+", "", n)
        return _p3_words(n, stop_title=True) or "(без названия)"
    if src == "athena":
        h = re.split(r"\s/\s", n)[0]
        return "%s | %s" % ((section or "").lower(), _p3_words(h) or "(без названия)")
    if src == "ptech":
        n = re.split(r"(?i)\sfor\s", n)[0]
        ws = [w for w in n.split() if not re.search(r"\d", w) and w.lower().strip(",.&/") not in _P3_MAKES and w not in ("&", "/", "-")]
        return " ".join(w.lower().strip(",.") for w in ws) or "(без названия)"


# 06.12 (пункт 4): Acerbis — вид детали из английского названия прайса («PLASTIC KITS», «KIT PLASTIC», «PLASTIK KITS» — одно и то же).
# (шаблон, ключ, категория дерева — предложение для таблицы). Первое совпадение. Нет совпадения — ключ = слова до марки/модели/цифр.
AC_RULES = [
    (r"mount\w*\.? ?kit.*(?:fuel ?tank|fueltank)|(?:fuel ?tank|fueltank).*mount", "fuel tank mounting kit", ""),
    (r"handg\w*.*(?:mount|kit bar|bar kit)|mount\w*.*handg|handguards bar", "handguard mounting kit", "Крепёж защиты рук"),
    (r"(?:replacement|repl\.?|cover|spoiler|plastic|insert).*(?:handg|hanguard|hand linear|profile)|(?:handg|hanguard)\w*.*(?:cover|spoiler|replacement)", "handguard spare parts", "Запчасти защиты рук"),
    (r"handg|hanguard|hand ?guard|paramano", "handguards", "Защита рук"),
    (r"tools? bag|\bbags?\b|backpack|zaino|fanny|hydration|hidrobag|leg bag|bum bag|manubag", "bags", "Сумки и рюкзаки"),     # раньше крыла: «REAR FENDER TOOLS BAG»
    (r"mo?u?nt\w*\.? ?kits?.*disc|disc.*mounting kit", "disc cover mounting kit", "Крепёж защиты тормозного диска"),
    (r"restyl", "restyling kit", "Комплект пластика"),
    (r"full\s?kit|fullkit|full plast|plastic full|full kits? plast|full plastics", "full plastic kit", "Комплект пластика"),
    (r"plast\w*\s+kits?|kits?\s+plas|plastik|plasltics", "plastic kit", "Комплект пластика"),
    (r"rear fender ?\+ ?side pan", "rear fender + side panels", ""),
    (r"rad\w*\.? ?scoops?|shrouds?", "radiator scoops", "Воздухозаборники радиатора"),
    (r"louvers?", "radiator louvers", "Решётки радиатора"),
    (r"rear ?/? ?side cowl", "rear/side cowling", "Заднее крыло"),
    (r"side ?pan|side cowl", "side panels", "Боковые номера"),
    (r"rear fend|parafango posteriore|rear mudguard", "rear fender", "Заднее крыло"),          # «REAR FEND FOR K SX65» — сокращение
    (r"front fend|fender front|parafango anteriore|supermotard front", "front fender", "Переднее крыло"),
    (r"front ?number ?plates?|front numberplate|portanumero|front plate", "front number plate", "Передний номер"),
    (r"bottom headlight", "bottom headlight mask", "Маска фары"),                     # нижняя часть маски — только пластик
    (r"headlight mask.*(?:vsl|led|dhh|light)|(?:vsl|dhh|led).*headlight", "headlight mask with light", "Фара"),     # «HEADLIGHT MASK VSL» — маска со светодиодной фарой
    (r"headlight (?:mask|surround|cover)|head ?light mask|maschera", "headlight mask", "Фара"),   # 07.12 (J): у Acerbis это фара в сборе
    (r"headlight|lumen|vsl|led light", "headlight", "Фара"),
    (r"link guard", "link guard", "Защита прогрессии"),
    (r"skid ?plate|skidplate|engine guard|sottomotore", "skid plate", "Защита картера"),
    (r"frame (?:protector|guard)|x-grip", "frame protector", "Накладки рамы"),
    (r"fork shoe", "fork shoe cover", "Защита копыт вилки"),
    (r"z-mud|fork gaiter", "fork gaiters", "Гофры вилки"),
    (r"up(?:per)? forks? covers?", "upper fork covers", "Защита верхних перьев вилки"),
    (r"fork ?cov|lowerforkcover|fork protector|fork guard", "lower fork covers", "Защита вилки"),
    (r"rear disc", "rear disc cover", "Защита заднего тормозного диска"),
    (r"disc cover|x-brake|disc guard", "front disc cover", "Защита переднего тормозного диска"),
    (r"chain guide", "chain guide", "Ловушка цепи и вставка в ловушку"),
    (r"under chain slider|lower chain slider", "under chain slider", "Малый слайдер цепи"),   # 07.12 (J): нижний маленький слайдер (Kawasaki KX)
    (r"chain slider", "chain slider", "Слайдер цепи"),
    (r"block\s*\+\s*swing", "chain guide block + swingarm slider", "Ловушка цепи и вставка в ловушку"),   # «SUZUKI BLOCK+SWINGARM 2.0» — блок ловушки + слайдер маятника
    (r"swing ?arm", "swingarm protector", "Защита маятника"),
    (r"tank cover|tank pad", "tank cover", "Накладка бака"),
    (r"petcock", "fuel petcock", "Топливный кран"),
    (r"(?:large|small|locking|big) cap|cap gasket|fuel cap|cap for fuel", "fuel cap", "Крышка горловины бака"),
    (r"fuel ?tanks?|fueltank|serbatoio|sahara tank|auxiliary tank|tanks vertical|^tanks?\b", "fuel tank", "Бензобак"),
    (r"air ?box cover|filter ?box cover|airbox", "air box cover", "Крышка воздушного фильтра"),
    (r"air ?vent", "helmet parts", "Запчасти и аксессуары для шлема"),
    (r"air filter", "air filter", "Воздушный фильтр"),
    (r"mud flap", "mud flap", "Щиток амортизатора"),
    (r"shock cov", "shock cover", "Щиток амортизатора"),
    (r"mirror", "mirror", "Зеркала"),
    (r"tail ?light|stop light", "tail light", "Стоп-сигнал"),
    (r"indicator|blinker|turn signal", "turn signals", "Указатели поворота"),
    (r"tie ?downs?|quick strap|tie down", "tie downs", "Крепление и перевозка"),
    (r"bike stand|\bstand\b", "bike stand", "Подставки"),
    (r"track marker", "track marker", "Разметка трассы"),
    (r"decal|sticker|graphic kit", "decals", "Наклейки"),
    (r"seat cover", "seat cover", "Обивка сиденья"),
    (r"\bgrips?\b", "grips", "Ручки руля"),
    (r"visiera|\bvisor\b", "helmet visor", "Визор (стекло шлема)"),
    (r"inner lin|imbottitura|padding|air vent|\bpeak\b|cheek pad|helmet (?:spare|part)", "helmet parts", "Запчасти и аксессуары для шлема"),
    (r"helmet", "helmet", "Шлем"),
    (r"goggle", "goggles", "Очки"),
    (r"jersey|maglia", "jersey", "Футболка"),
    (r"easy pants|tracksuit|bermuda|jeans|paddock|shorts|soft rush", "casual pants", "Штаны и шорты"),
    (r"\bpants\b|trousers|pantaloni", "pants", "Штаны"),
    (r"gloves?|under glove", "gloves", "Перчатки"),
    (r"\bboots?\b", "boots", "Боты"),
    (r"\bshoes?\b", "shoes", "Обувь"),
    (r"socks?", "socks", "Носки"),
    (r"rain (?:jacket|suit|set)|rain dek|x-dry|rain jacket|logo rain", "rain gear", "Дождевик"),
    (r"underwear", "technical underwear", "Термобельё"),
    (r"polo|t-shirt|tshirt|^t logo|\bshirt\b", "t-shirt / polo", "Футболки"),
    (r"hoodie|sweatshirt|fleece|sweater", "hoodie / sweatshirt", "Кофты и свитера"),
    (r"bomber|softshell|artax|elnath|paddock jacket|track jacket|vest softshell", "casual jacket", "Куртки"),
    (r"jacket|\bvest\b", "riding jacket", "Куртка"),
    (r"knee", "knee guards", "Наколенники"),
    (r"elbow", "elbow guards", "Налокотники"),
    (r"armour|body armor|chest|roost deflector|back protector", "body armour", "Защита тела"),
    (r"\bcap\b|beanie|\bhat\b", "cap", "Головные уборы"),
    (r"\bbelt\b|kidney", "belt", "Пояс"),
    (r"funnel|beaker|decanter|siphon|quick fill", "funnel / oil beaker", ""),
]
AC_RULES = [(re.compile(rx, re.I), k, c) for rx, k, c in AC_RULES]
# экипировка, шлемы, сумки: категорию по номеру НЕ ставим — её даёт словарь по русскому названию (разделение «Куртка / Куртки» и т. п.).
# Проверено на копии 06.12: категории экипировки по номеру Acerbis переучивали короткие фразы этапа 3б («куртка» -> Дождевик у 1,7 тыс. курток).
AC_GEAR = {"bags", "helmet visor", "helmet parts", "helmet", "goggles", "jersey", "casual pants", "pants", "gloves", "boots", "shoes", "socks",
           "rain gear", "technical underwear", "t-shirt / polo", "hoodie / sweatshirt", "casual jacket", "riding jacket", "knee guards",
           "elbow guards", "body armour", "cap", "belt"}
# 07.12 (J): «HEADLIGHT MASK» у Acerbis — фара в сборе (Acerbis так называет её в каталоге), категория «Фара».
# Но магазины пишут «Маска фары Acerbis …» — так же, как пластиковые маски Polisport / R-Tech («Маска фары»). Если такие товары
# будут учителями фраз и словаря, фраза «маска фары» станет неоднозначной (на копии 07.12 — 285 масок теряли категорию).
# Поэтому: категория по номеру ставится, но учителями для этапов «название», «фраза», «словарь» они не служат.
AC_BYNAME = set()
# То же у Wiseco PK (J 07.12: комплект с прокладками -> «Верхний ремкомплект»): магазины пишут «Piston Kit … Wiseco», как у Vertex/Athena,
# где piston kit — без прокладок («Поршень»). На копии 07.12 учителя Wiseco PK отключали синоним «piston kit» у 2 055 поршней.
NOT_TEACH = re.compile(r"«Acerbis (?:HEADLIGHT MASK|HEADLIGHT)\b|«Wiseco piston kit»")   # по cat_ref товара: «… = acerbis 0024303.011.016 «Acerbis HEADLIGHT MASK …»»
def not_teacher(ref):
    return bool(ref) and bool(NOT_TEACH.search(ref))

AC_CAT = {k: c for _, k, c in AC_RULES if c and k not in AC_GEAR and k not in AC_BYNAME}   # ключ -> предложение категории (make_cat_table)
_AC_STOP = {"hon", "honda", "yam", "yamaha", "kaw", "kawa", "kawasaki", "suz", "suzu", "suzuki", "ktm", "hsq", "husq", "husqy", "husqvarna", "beta",
            "gas", "gasgas", "tm", "sherco", "fantic", "triumph", "bmw", "for", "compatible", "comp", "passend"}
def ac_fix_names(rows):
    """07.12 (J): вид детали — у основы номера (7 цифр), цвет его не меняет. В прайсе бывают ошибки в одном цвете
    («0017241.131 FRONT FENDERS KX 85/100 2014», а 0017241.030/.090/.130 — REAR FENDERS; на сайте Acerbis — заднее крыло).
    rows: [(код, основа, название)] -> {код: название}; у цвета, чей вид не совпал с большинством основы (≥ 2 против 1), — название большинства."""
    import collections as _c
    by = _c.defaultdict(list)
    for code, base, nm in rows: by[base].append((code, nm, _ac_head(nm)))
    out = {}
    for base, v in by.items():
        cnt = _c.Counter(k for _, _, k in v); top, m = cnt.most_common(1)[0]
        good = next(nm for _, nm, k in v if k == top)
        for code, nm, k in v:
            out[code] = good if (k != top and m >= 2 and m > len(v) - m) else nm
    return out

def _ac_head(name):
    n = re.sub(r"(?i)^\s*acerbis\s+", "", name or "")
    for rx, k, _c in AC_RULES:
        if rx.search(n): return k
    out = []
    for w in n.split():
        lw = w.lower().strip(",.()")
        if re.search(r"\d", lw) or lw in _AC_STOP or lw in _MAKES: break
        out.append(lw)
    return " ".join(out) or "(без названия)"

# 06.12 (пункт 4): Wiseco 2024 — вид детали задан колонкой таблицы каталога (раздел строки)
WI_CAT = {"piston kit": "Верхний ремкомплект (поршень + верхние прокладки)",     # 07.12 (J): PK у Wiseco — с прокладками (а у 2Т и с подшипником)
          "piston_": "", "piston": "Поршень", "rings": "Кольца поршневые", "wrist pin": "Палец поршня", "clips": "Стопор поршневого пальца",
          "top end gasket kit": "Верхний комплект прокладок", "complete gasket kit": "Полный комплект прокладок", "bearing": "Сепаратор поршневого пальца",
          "valve intake": "Клапаны", "valve exhaust": "Клапаны", "cam chain": "Цепь ГРМ", "garage buddy": "Верхний ремкомплект (поршень + верхние прокладки)",
          "top end kit": "Верхний ремкомплект (поршень + верхние прокладки)", "bottom end kit": "Комплект низа двигателя (коленвал/шатун + подшипники + сальники)",
          "crankshaft": "Коленвал", "clutch kit": "Комплект сцепления (фрикционные + стальные + пружины)", "clutch basket": "Корзина сцепления наружная",
          "radiator hose kit": "Шланги (патрубки) радиатора", "clutch pack kit": "Комплект сцепления (фрикционные + стальные + пружины)",
          "clutch spring kit": "Пружины сцепления\\диафрагма сцепления"}

def key(src, name, section, art=None):
    """ключ строки каталога для таблицы. Один и тот же код — и для таблицы, и для сборки."""
    if src == "prox":                                     # Pro-X: раздел каталога + короткое название
        return "%s | %s" % ((section or "").strip().upper(), _norm(name))
    if src == "wiseco":                                   # «Wiseco Engine Bottom End Kit - Kit revisione motore KTM…»: до « - »
        return _norm(re.split(r"\s+-\s*|\s*-\s+", name or "")[0])
    if src == "acerbis":
        return _ac_head(name)
    if src == "wiseco24":                                 # раздел = вид детали по колонке каталога («piston kit», «rings»…)
        return (section or "").strip().lower() or _norm(name)
    if src in PACK2:
        return _vx_head(name, art, src)
    if src in PACK3:
        return _p3_head(src, name, section)
    if src == "moto_master":                              # «Moto-Master 110123 Fixed disc (Brembo caliper)»: без номера и пометок
        return _norm(re.sub(r"(?i)^\s*moto-master\s+\S+", "moto-master", name or ""))
    return _norm(name)                                    # колонка загрузчика: «Newfren clutch plates», «JT front sprocket»…


REMOVE = "убираем"        # значение в таблице: строки этого ключа не попадают в базу вообще (решение J 01.12: BMW floater kit)

# заглушки вместо артикула в ячейках каталогов: «(discontinued)» у Namura, N/A, N/R, прочерки — это не номер (J 01.12)
BAD_ART = re.compile(r"(?i)discontinu|^\W*(?:n\s*/\s*[ar]|n\.?a\.?|none|tba|tbc|-+|—+)\W*$")
def bad_art(art):
    return bool(BAD_ART.search(str(art or "").strip()))


# свойство самой детали (одно на все модели) — по названию: впускной/выпускной клапан, верхний/нижний ролик (J 01.12).
# Перед/зад сюда НЕ входит: это применимость к модели, она хранится в art_fit.smask (artnorm.side_of).
_POS = [("впуск", r"intake|\bint\.|впускн"),                      # «1xIntake» — без границы слова
        ("выпуск", r"exhaust|\bexh\.|выпускн"),
        ("верх", r"\bupper\b|верхн"),
        ("низ", r"\blower|нижн")]
POS_CATS = {"Клапаны", "Пружина клапана", "Маслосъёмные колпачки", "Ролик цепи"}   # где позиция — свойство детали (дерево: «Чем определяется деление»)
def pos_of(name, cat=None):
    if cat not in POS_CATS: return None                                # «HGS exhaust pipe» — не «выпускная» деталь в этом смысле
    s = (name or "").lower()
    got = [p for p, rx in _POS if re.search(rx, s)]
    return got[0] if len(got) == 1 else None


def canon_keys(con):
    """{категория: ключ типа, который ставится товару магазина по номеру}.
    Если у категории ровно один старый тип и он больше ни в какой категории не стоит — он (на нём держатся
    поршни/колодки/звёзды: диаметр, эквивалентность, поколения). Иначе — собственный ключ категории «cat:<имя>»."""
    import collections
    cats = {cid: cat for cid, cat in con.execute("select cid, cat from cat_tree")}
    by_cid = collections.defaultdict(list); n_cid = collections.Counter()
    for cid, pk in con.execute("select cid, part_key from cat_part"):
        if pk.startswith("cat:"): continue
        by_cid[cid].append(pk); n_cid[pk] += 1
    out = {}
    for cid, cat in cats.items():
        old = by_cid.get(cid, [])
        out[cat] = old[0] if len(old) == 1 and n_cid[old[0]] == 1 else "cat:" + cat
    return out


def load_table(path=TABLE):
    """-> {(src, key): категория дерева или REMOVE}; пустая правка = предзаполненное; «—» или пусто = без категории"""
    import openpyxl
    out = {}
    if not os.path.exists(path): return out
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True)["Таблица"]
    rows = list(ws.iter_rows(values_only=True)); h = [str(x or "").strip() for x in rows[0]]
    i_s, i_k, i_c, i_e = h.index("Источник"), h.index("Ключ"), h.index("Категория (предзаполнено)"), h.index("Ваша правка (категория)")
    for r in rows[1:]:
        if not r[i_s]: continue
        v = str(r[i_e] or "").strip() or str(r[i_c] or "").strip()
        if v in ("", "—", "-"): continue
        out[(str(r[i_s]).strip(), str(r[i_k]).strip())] = v
    return out


ART_SHEET = "Отдельные артикулы"
def load_art_table(path=TABLE):
    """02.12 (J): категория на конкретный артикул — важнее ключа (Vertex CCG: одни наружные, другие внутренние).
    -> {(src, артикул как в каталоге): категория или REMOVE}; пустая правка = предзаполненное; пусто/«—» = решает ключ"""
    import openpyxl
    out = {}
    if not os.path.exists(path): return out
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if ART_SHEET not in wb.sheetnames: return out
    rows = list(wb[ART_SHEET].iter_rows(values_only=True)); h = [str(x or "").strip() for x in rows[0]]
    i_s, i_a, i_c, i_e = h.index("Источник"), h.index("Артикул"), h.index("Категория для артикула (предзаполнено)"), h.index("Ваша правка (категория)")
    for r in rows[1:]:
        if not r[i_s] or not r[i_a]: continue
        v = str(r[i_e] or "").strip() or str(r[i_c] or "").strip()
        if v in ("", "—", "-"): continue
        out[(str(r[i_s]).strip(), str(r[i_a]).strip())] = v
    return out


# 02.12 (J): увеличение объёма — признак детали из названия/раздела aftermarket-каталога (для запросов «kx250f 2015 биг бор»).
# BB — только ЗАГЛАВНЫМИ отдельным словом (Vertex «Pro BB», Cylinder Works «BB (+3.00mm)»); stroker — отдельное значение (решение J «а»).
OEM_SRC = {"sm_oem", "mx_oem", "r1_oem", "rz_oem", "shop_19", "gpc", "beta", "sherco", "tm_pdf", "tm_am", "triumph"}
def displ_of(src, name, section):
    if src in OEM_SRC or src in NOT_CATALOG: return None
    t = (name or "") + " | " + (section or "")
    bb = bool(re.search(r"(?i)big\s*-?\s*bore|bigbore", t) or re.search(r"(?<![A-Za-z0-9])BB(?![A-Za-z0-9])", t))
    st = bool(re.search(r"(?i)stroker", t))
    return "big bore + stroker" if bb and st else "big bore" if bb else "stroker" if st else None


# 02.12 (J, пачка 3): «у пластика полезно сразу собирать информацию о цвете» — цвет из конца названия Polisport и R-Tech.
# Пока только хранится (art_info.color); поиск по цвету — отдельный шаг.
COLOR_SRC = {"polisport", "rtech"}
_CBASE = {"bk": "black", "black": "black", "k": "black", "wh": "white", "white": "white", "wht": "white", "red": "red", "rd": "red", "r": "red",
          "blue": "blue", "bl": "blue", "orange": "orange", "or": "orange", "green": "green", "gr": "green", "gn": "green",
          "yellow": "yellow", "y": "yellow", "ylw": "yellow", "ye": "yellow", "grey": "grey", "gray": "grey", "n-grey": "nardo grey",
          "neutral": "neutral", "pink": "pink", "purple": "purple", "aluminum": "aluminum", "aluminium": "aluminum", "clear": "clear",
          "transparent": "clear", "smoke": "smoke", "carbon": "carbon", "silver": "silver", "gold": "gold", "titanium": "titanium",
          "flo": "fluo", "fluo": "fluo", "flo-y": "fluo yellow", "fluo-y": "fluo yellow", "fluo-r": "fluo red", "flo-or": "fluo orange",
          "flo-yellow": "fluo yellow", "oem": "OEM"}
_CCODE = re.compile(r"(?i)^(r|bl|or|gr|y|hq|red|fluo|flo|k|e)-[a-z0-9]+$|^(?:wk|cl|cr)\d{2}$|^wk$|^ork\d+(?:-\w+)?$")
def _cword(tok):
    lw = tok.lower().strip("()")
    if lw in ("color", "colour"): return "OEM"
    if lw in _CBASE: return _CBASE[lw]
    ps = [p for p in re.split(r"[/\-]", lw) if p]
    if ps and all(p in _CBASE for p in ps) and len(ps) > 1: return "/".join(_CBASE[p] for p in ps)
    if _CCODE.match(lw):
        head = ps[0] if ps else lw
        if head == "hq" and len(ps) > 1: head = ps[1]
        base = _CBASE.get(head)
        return "%s (%s)" % (base, tok) if base else tok
    return None
_CNOISE = re.compile(r"(?i)^[\d/<>‘'’().,+-]*$|^(?:six|days|heritage|ktm|yam|hsq|hva|gg|cr|kx|rm|yz|crf)$")
def color_of(src, name):
    if src not in COLOR_SRC or not name: return None
    toks = str(name).split(); got = []; skipped = 0
    while toks and len(got) < 2:
        t = toks.pop(); w = _cword(t)
        if not w and "/" in t:
            ps = [_cword(x) for x in t.split("/") if x]
            if ps and all(ps): w = "/".join(ps)
        if w: got.insert(0, w); continue
        if not got and skipped < 4 and _CNOISE.match(t): skipped += 1; continue
        break
    if not got: return None
    if "OEM" in got: return "OEM"
    return "/".join(dict.fromkeys(got))
