"""Shared state and helpers: paths, game data loading, languages, HTML building blocks, page shell, icons."""
import base64
import functools
import html
import json
import re
import shutil
import sys
from pathlib import Path
from wiki.social import HEIGHT as SOCIAL_HEIGHT, WIDTH as SOCIAL_WIDTH, render_cover


ROOT = Path(__file__).resolve().parent.parent  # repo root: data/, style.css, site.js, site/
DATA = ROOT / "data"
SITE = ROOT / "site"

# Asset references, visuals and physics carry no gameplay numbers
SKIP_TYPES = ("ResourceUtils", "DisplayModel", "AudioClip", "SMath.Vector", "CollisionGroup",
              "PopEffectModel", "CreateSoundOn", "AnimDamageState", "SpawnDeathAnim", "ShowDamageText",
              "PlayAnimTrigger")
SKIP_KEYS = {"$type", "guidRef", "AssetGUID", "display", "icon", "iconSmall", "name", "_name"}

PAGES = [
    ("index.html", "Главная", "", ""),
    # your side, then the enemy, then the match rules, then account-wide extras
    ("towers.html", "Башни", "Улучшения и кроссапгрейды", "Ваша сторона"),
    ("heroes.html", "Герои", "Уровни и опыт", "Ваша сторона"),
    ("paragon.html", "Парагон", "Сила и степени", "Ваша сторона"),
    ("buffs.html", "Баффы", "Что стакается", "Ваша сторона"),
    ("bloons.html", "Шары", "Свойства, HP и дети", "Противник"),
    ("rounds.html", "Раунды", "Состав, RBE и деньги", "Противник"),
    ("bosses.html", "Боссы", "HP и механики по тирам", "Противник"),
    ("freeplay.html", "Фриплей", "Рост HP и скорости шаров", "Противник"),
    ("modes.html", "Режимы", "Модификаторы сложностей", "Правила матча"),
    ("income.html", "Доход", "Множители дохода по раундам", "Правила матча"),
    ("coop.html", "Деньги в коопе", "Что делится между игроками", "Правила матча"),
    ("xp.html", "Опыт", "За раунд, в коопе, уровни аккаунта", "Правила матча"),
    ("knowledge.html", "Monkey Knowledge", "Цены и эффекты", "Остальное"),
    ("powers.html", "Силы", "Параметры сил", "Остальное"),
    ("achievements.html", "Достижения", "Условия и награды, скрытые тоже", "Остальное"),
    ("maps.html", "Карты", "Вода, сложность, кооператив", "Остальное"),
    ("links.html", "Ссылки", "Вики, моды, сообщество", "Остальное"),
]

CSS = (ROOT / "style.css").read_text(encoding="utf-8")

SEARCH_JS = (ROOT / "site.js").read_text(encoding="utf-8")

# Readable labels for model types whose meaning is clear from the name
TYPE_LABELS = {
    "AttackModel": "Атака",
    "AttackAirUnitModel": "Атака с воздуха",
    "StartingCashModModel": "Стартовые деньги",
    "LockTowerSetModModel": "Запрет категории башен",
    "EndRoundModModel": "Последний раунд",
    "MonkeyMoneyModModel": "Monkey Money за победу",
    "StartingHealthModModel": "Стартовые жизни",
    "StartingRoundModModel": "Стартовый раунд",
    "SellMultiplierModModel": "Доля при продаже",
    "BonusCashPerRoundModModel": "Бонус за раунд",
    "GlobalCostModModel": "Множитель цен",
    "MaxHealthModModel": "Максимум жизней",
    "LockTowerModModel": "Запрет башни",
    "GlobalSpeedModModel": "Скорость шаров",
    "DisableContinueModModel": "Без продолжения",
    "SetHealthForBloonModModel": "HP шара",
    "RoundSetModModel": "Набор раундов",
    "RemoveManaShieldModModel": "Без щита маны",
    "DisableSellTowerModModel": "Без продажи",
    "DisableMonkeyKnowledgeModModel": "Без обезьяньих знаний",
    "BloonHealthModel": "HP шаров",
    "ModifyAllCashModModel": "Весь доход",
    "HealSelfActionModel": "Самолечение",
    "SetSpeedPercentActionModel": "Скорость (доля)",
    "SpawnBloonsActionModel": "Спавн шаров",
    "LychTombstoneSpawnActionModel": "Спавн надгробий",
    "AbsorbTowerBuffsActionModel": "Снятие баффов с башен",
    "DistributeCashModel": "Деньги за урон",
    "WorthReductionModel": "Снижение стоимости",
}

INDEX = []  # [title, section, url, extra search text]
JS_VER = __import__("hashlib").md5(SEARCH_JS.encode()).hexdigest()[:8]  # cache-bust search.js when the script changes


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# game.json from btd6-knowledge-dumper (F6 in game): version, shop order, bloon property bits
GAME = load(DATA / "KnowledgeLayout" / "game.json")
# the numbers come from the Mod Helper export, so its version (VERSION.txt) is the one shown
VERSION = (DATA / "VERSION.txt").read_text(encoding="utf-8").strip()
if not VERSION.startswith(GAME["version"] + " "):
    print(f"warning: game is {GAME['version']}, data export is {VERSION}: export again", file=sys.stderr)

# Languages: Russian is written in the code; other languages translate the finished HTML with a phrase
# dictionary (i18n_<lang>.json) and take game names/descriptions from data/textTable.<lang>.json.
LANGS = {"ru": "textTable.json", "en": "textTable.en.json"}
MAIN_LANG = "en"  # served at the site root; the other language lives in /<lang>/
LANG, OUT, TEXT, PHRASES = "ru", SITE, {}, None


def set_lang(lang):
    global LANG, OUT, PHRASES
    LANG = lang
    OUT = SITE if lang == MAIN_LANG else SITE / lang
    table = DATA / LANGS[lang]
    if not table.exists():
        print(f"warning: {table.name} missing, {lang} uses Russian game text", file=sys.stderr)
        table = DATA / LANGS["ru"]
    TEXT.clear()  # in place: other modules hold this dict
    TEXT.update(load(table))
    PHRASES = None
    if lang != "ru":
        words = load(ROOT / f"i18n_{lang}.json")
        keys = sorted(words, key=len, reverse=True)
        # whole phrases only: no Cyrillic letter right before or after the match
        cyr = "А-Яа-яЁё"
        # a phrase that starts/ends with a letter must not be glued to another letter (so "да" never hits "даёт")
        alts = [("(?<![" + cyr + "])" if re.match(f"[{cyr}]", k) else "") + re.escape(k)
                + ("(?![" + cyr + "])" if re.search(f"[{cyr}]$", k) else "") for k in keys]
        first = "".join(sorted({re.escape(k[0]) for k in keys}))
        # the leading class lets the engine skip non-matching positions (base64 icons) without trying every phrase
        PHRASES = (re.compile(f"(?=[{first}])(?:" + "|".join(f"(?:{a})" for a in alts) + ")"), words)


SVG_BLOCK = re.compile(r"(<svg\b.*?</svg>|data:[^'\")\s]+)", re.S)
SVG_TEXT = re.compile(r"(>)([^<]+)(<)|(aria-label=')([^']*)(')")


def translate(text, html=True):
    """Russian phrases to the current language. html=False translates the whole text (search.js: its SVG markup
    lives in JS strings, so the HTML shortcuts below would skip code)."""
    if PHRASES is None:
        return text
    pattern, words = PHRASES

    def sub(s):
        return pattern.sub(lambda m: words[m.group(0)], s)

    if not html:
        return sub(text)

    # skips data: URIs (inline icons) and, inside an SVG, all but its text nodes (title, text) and aria-label:
    # some phrases start with a digit, comma, space or Latin letter, so running over base64 or path data
    # (M1,2L3.5,4) tries every phrase at almost every character
    parts = SVG_BLOCK.split(text)
    for i, part in enumerate(parts):
        if i % 2 == 0:
            parts[i] = sub(part)
        elif part.startswith("<svg"):
            parts[i] = SVG_TEXT.sub(lambda m: m[1] + sub(m[2]) + m[3] if m[1] else m[4] + sub(m[5]) + m[6], part)
    return "".join(parts)


def t(*keys, fallback=""):
    """First localized string found among keys, from the game's own text table."""
    for key in keys:
        value = TEXT.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().replace("-\n", "-")  # game wraps some names: "Супер-\nобезьяна"
    return fallback


def esc(x):
    return html.escape(str(x))


def short_type(obj):
    full = obj.get("$type", "") if isinstance(obj, dict) else ""
    return full.split(",")[0].split(".")[-1] if full else ""


MOD_LABELS_RU = {  # generic knowledge/mode modifiers; RU pages only, EN falls back to the split type name
    "AbilityCooldownPercentageModModel": "Перезарядка способностей, %", "AbilityCooldownTimeModModel": "Перезарядка способностей",
    "ActivateAttackModModel": "Включает атаку", "AddAbilityToTowerModModel": "Добавляет способность",
    "BloonHealthModModel": "HP шаров", "CashIncreaseModModel": "Больше денег", "CashModModel": "Деньги",
    "CashPerRoundModModel": "Деньги за раунд", "ChimpsModModel": "Правила CHIMPS", "DeflationModel": "Правила Deflation",
    "ImpoppableModel": "Правила Impoppable", "ReverseModel": "Обратный путь",
    "DamageModifierForBloonTypeModModel": "Урон по типу шаров", "DamageModifierForTagModModel": "Урон по тегу",
    "DamageOverTimeModModel": "Урон со временем", "DamageTypeModModel": "Тип урона", "FreeTowerModModel": "Бесплатная башня",
    "FreezeModifierModModel": "Заморозка", "GrantCamoDetectForAbilityModModel": "Видит камуфляж в способности",
    "HeroCostToLevelModModel": "Цена прокачки героя", "HeroXPBonusModModel": "Бонус опыта героя",
    "HeroXpInjectionModModel": "Опыт герою", "IgnoreBlockersModModel": "Сквозь препятствия",
    "IgnoreImmunityForBloonTypeModModel": "Без иммунитета шаров", "IncreaseRangeModModel": "Дальность",
    "KnockbackModModel": "Отбрасывание", "LivesModModel": "Жизни",
    "OnMonkeyKnowledgePurchaseModModel": "При покупке знания", "PowerModModel": "Сила",
    "ProjectilePierceModModel": "Пробивание снарядов", "ProjectileRadiusModModel": "Радиус снарядов",
    "ProjectileRangePercentageModModel": "Дальность снарядов, %", "ProjectileSpeedModModel": "Скорость снарядов",
    "ProjectileTrackTargetModModel": "Самонаведение", "PushBackIncreaseModModel": "Сильнее отбрасывание",
    "RangeModModel": "Дальность", "RetargetIncreaseModModel": "Перенацеливание", "SimTowerDiscountModModel": "Скидка на башни",
    "SlowModifierForTagModModel": "Замедление по тегу", "SlowModifierModModel": "Замедление",
    "StartingShieldModModel": "Стартовый щит", "SupportMaxRangeModModel": "Дальность поддержки",
    "TierFiveCountModModel": "Число башен 5-го тира", "TowerExpireModModel": "Время жизни башни",
    "TowerSellModModel": "Продажа башни", "TowerXpModModel": "Опыт башен", "UpgradeCostModModel": "Цена улучшений",
    "WeaponReloadPercentageModModel": "Перезарядка, %", "WeaponReloadPercentageOnTargetPrioModModel": "Перезарядка по приоритету",
    "WeaponReloadReductionModModel": "Быстрее перезарядка", "EmissionArcCountModModel": "Число снарядов в дуге",
}


def label(type_name):
    if type_name in TYPE_LABELS:
        return TYPE_LABELS[type_name]
    if LANG == "ru" and type_name in MOD_LABELS_RU:
        return MOD_LABELS_RU[type_name]
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", re.sub(r"Model$", "", type_name))


def skipped(value):
    return isinstance(value, dict) and any(s in value.get("$type", "") for s in SKIP_TYPES)


class Raw(str):
    """Ready HTML that fmt() passes through unescaped."""


def fmt(value):
    if isinstance(value, Raw):
        return value
    if value is None:
        return "–"
    if isinstance(value, bool):
        return "да" if value else "нет"
    if isinstance(value, float):
        if value.is_integer():
            return f"{int(value):,}".replace(",", " ")
        s = f"{value:,.6g}"
        return (f"{value:.8f}".rstrip("0") if "e" in s else s).replace(",", " ")  # no 9e-05 in tables
    if isinstance(value, int):
        return f"{value:,}".replace(",", " ")
    return esc(value)


def scalar(value):
    return isinstance(value, (str, int, float, bool))


def flatten(obj, prefix="", out=None):
    """Scalar leaves of a model as {readable.path: value}, skipping visuals and asset refs."""
    out = {} if out is None else out
    if not isinstance(obj, dict) or skipped(obj):
        return out
    counts = {}
    for key, value in obj.items():
        if key in SKIP_KEYS or value is None or skipped(value):
            continue
        if key[:1].isupper() and (key[:1].lower() + key[1:]) in obj:
            continue  # Il2Cpp duplicates (speed / Speed)
        path = f"{prefix}{key}"
        if scalar(value):
            out[path] = value
        elif isinstance(value, list) and value and all(scalar(v) for v in value):
            out[path] = ", ".join(str(v) for v in value)
        elif isinstance(value, list):
            for item in value:
                if not isinstance(item, dict) or skipped(item):
                    continue
                name = short_type(item) or key
                counts[name] = counts.get(name, 0) + 1
                tag = name if counts[name] == 1 else f"{name}#{counts[name]}"
                flatten(item, f"{prefix}{tag}.", out)
        elif isinstance(value, dict):
            flatten(value, f"{path}.", out)
    return out


def kv_table(pairs):
    rows = "".join(f"<tr><td class='k'>{esc(k)}</td><td class='n'>{fmt(v)}</td></tr>" for k, v in pairs)
    return f"<div class='wrap'><table>{rows}</table></div>"


def table(headers, rows, row_attr=""):
    # a column of numbers gets a right-aligned header too
    nums = [bool(rows) and all(len(r) > i and isinstance(r[i], (int, float)) and not isinstance(r[i], bool) for r in rows)
            for i in range(len(headers))]
    head = "".join(f"<th{' class=n' if n else ''}>{esc(h)}</th>" for h, n in zip(headers, nums))
    body = "".join(f"<tr{row_attr}>" + "".join(
        f"<td class='n'>{fmt(c)}</td>" if isinstance(c, (int, float)) and not isinstance(c, bool)
        else f"<td>{c if isinstance(c, str) else fmt(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<div class='wrap'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def stats(items):
    return "<div class='stats'>" + "".join(
        f"<div class='stat'><small>{esc(k)}</small><b>{fmt(v)}</b></div>" for k, v in items) + "</div>"


def game_text(text):
    text = re.sub(r"</?(sup|sub|b|i|u)>|</?color[^>]*>", "", text or "")  # game rich-text tags
    return f"<div class='game'>{esc(text)}</div>" if text else ""


def card(anchor, title, body, en_id="", tagline="", section=""):
    INDEX.append([title, section, f"{current_file}#{anchor}", en_id])
    head = (f"<div class='card-head'><h2>{esc(title)}</h2>"
            f"<a class='hlink' href='#{esc(anchor)}' aria-label='Ссылка на раздел'>#</a>"
            + (f"<span class='tag'>{esc(tagline)}</span>" if tagline else "")
            + (f"<span class='id'>{esc(en_id)}</span>" if en_id and en_id != title else "") + "</div>")
    # tabindex: a link from the contents list moves keyboard focus into the section
    return f"<section class='card' id='{esc(anchor)}' tabindex='-1'>{head}{body}</section>"


current_file = "index.html"

SITE_URL = "https://zlobinanton.ovh/btd6-tech-wiki/"  # where GitHub Pages serves site/; used by canonical links and sitemap.xml
SOCIAL_DIR = "social"
SOCIAL_LOCALES = {"en": "en_US", "ru": "ru_RU"}


def page_url(lang, file):
    """Absolute URL of a page in a language; index.html is the folder itself."""
    return SITE_URL + ("" if lang == MAIN_LANG else f"{lang}/") + ("" if file == "index.html" else file)


def page(file, title, lead, body, toc=(), intro=None, social_icon=None):
    # a sub-page lights its section: tower-X.html -> towers.html, hero-X -> heroes, map-X -> maps, rounds-X -> rounds
    stem, _, entity = file.removesuffix(".html").partition("-")
    section, section_name, summary, _ = next(
        (entry for entry in PAGES if entry[0] in (file, f"{stem}.html", f"{stem}s.html", f"{stem}es.html")),
        (file, "Главная", "", ""),
    )
    side = "".join(f"<a href='{f}'{(' class=on aria-current=' + ('page' if f == file else 'true')) if f == section else ''}>"
                   f"{esc(t(n, fallback=n))}</a>"
                   for f, n, *_ in PAGES)
    other = ("ru/" if LANG == MAIN_LANG else "../") + file
    switch = f"<a class='lang' href='{other}' aria-label='Язык'>{'RU' if LANG == MAIN_LANG else 'EN'}</a>"
    toc_links = "".join(f"<a href='#{esc(a)}'>{esc(n)}</a>" for a, n in toc)
    toc_html = f"<nav class='toc' aria-label='На странице'><h4>На странице</h4>{toc_links}</nav>" if toc else ""
    mobile_toc = (f"<details class='mobile-toc'><summary>На странице</summary>"
                  f"<nav aria-label='На странице'>{toc_links}</nav></details>") if toc else ""
    full_title = 'BTD6 Tech Wiki' if file == 'index.html' else esc(title) + ' · BTD6 Tech Wiki'
    description = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", lead))).strip()
    desc = esc((description or summary)[:200])
    if intro is None:
        intro = f"<h1>{esc(title)}</h1><p class='lead'>{lead}</p>"
    url = page_url(LANG, file)
    social_image = Path(LANG) / Path(file).with_suffix(".png")
    section_icon = SOCIAL_ICONS.get(section, ("towers", "DartMonkey"))
    entity_kind = {"tower": "towers", "hero": "heroes"}.get(stem)
    if social_icon is None and entity_kind and entity:
        social_icon = (entity_kind, entity)
    candidates = [social_icon, section_icon] if social_icon else [section_icon]
    image_sources = []
    for kind, oid in candidates:
        source = icon_path(kind, oid)
        if source.is_file():
            image_sources.extend((source, DATA / SOCIAL_DIR / "art" / kind / source.with_suffix(".png").name))
    cover_title = translate(title, html=False)
    subtitle = translate(section_name, html=False)
    render_cover(image_sources, DATA / SOCIAL_DIR / "lettering.png", cover_title, subtitle,
                 SITE / SOCIAL_DIR / social_image)
    head = (f"<meta charset=\"utf-8\"><meta name=\"color-scheme\" content=\"light dark\"><title>{full_title}</title>"
            f"<meta name=\"description\" content=\"{desc}\"><link rel=\"canonical\" href=\"{url}\">"
            + "".join(f"<link rel=\"alternate\" hreflang=\"{lang}\" href=\"{page_url(lang, file)}\">" for lang in LANGS)
            + f"<link rel=\"alternate\" hreflang=\"x-default\" href=\"{page_url(MAIN_LANG, file)}\">"
            f"<meta property=\"og:type\" content=\"website\"><meta property=\"og:site_name\" content=\"BTD6 Tech Wiki\">"
            f"<meta property=\"og:title\" content=\"{full_title}\"><meta property=\"og:description\" content=\"{desc}\">"
            f"<meta property=\"og:url\" content=\"{url}\">"
            f"<meta property=\"og:locale\" content=\"{SOCIAL_LOCALES[LANG]}\">"
            + "".join(f'<meta property="og:locale:alternate" content="{locale}">'
                      for lang, locale in SOCIAL_LOCALES.items() if lang != LANG)
            + f'<meta property="og:image" content="{SITE_URL}{SOCIAL_DIR}/{social_image.as_posix()}">'
            '<meta property="og:image:type" content="image/png">'
            f'<meta property="og:image:width" content="{SOCIAL_WIDTH}">'
            f'<meta property="og:image:height" content="{SOCIAL_HEIGHT}">'
            f'<meta property="og:image:alt" content="{esc(title)}">'
            '<meta name="twitter:card" content="summary_large_image">'
            f"<link rel=\"icon\" type=\"image/webp\" href=\"{webp_uri(DATA / 'icons' / 'web' / 'towers' / 'DartMonkey.webp')}\">"
            f"<style>{CSS}</style>")
    content = (
        f"<header class='top'><a class='brand' href='index.html'>BTD6 Tech Wiki<span title='{esc(VERSION)}'>"
        f"{esc(VERSION.split(' ')[0])}</span></a>"
        "<div class='search'><input id='q' type='search' placeholder='Поиск: босс, режим, знание, сила…  ( / )' "
        "autocomplete='off' aria-label='Поиск по вики' role='combobox' aria-autocomplete='list' "
        "aria-expanded='false' aria-controls='qr'>"
        "<div class='results' id='qr' role='listbox' aria-label='Поиск по вики' hidden></div>"
        "<div class='results empty' id='q-status' role='status'></div></div>"
        f"{switch}</header>"
        f"<div class='layout'><aside class='side'><h4>Разделы</h4><nav aria-label='Разделы'>{side}</nav>{toc_html}</aside>"
        f"<main class='page-{file.removesuffix('.html')}'>{intro}"
        f"{mobile_toc}{body}<footer class='foot'>Неофициальная фанатская вики. Данные, названия, тексты и изображения "
        "принадлежат <a href='https://ninjakiwi.com' rel='noopener'>Ninja Kiwi</a>. Данные выгружены через "
        "<a href='https://github.com/gurrenm3/BTD-Mod-Helper' rel='noopener'>BTD6 Mod Helper</a> и <a href='https://github.com/Antonzlo/btd6-knowledge-dumper' rel='noopener'>Knowledge Dumper</a>, иконки из спрайтов игры. "
        "<a href='https://github.com/Antonzlo/btd6-tech-wiki' rel='noopener'>Исходный код</a>. Автор: <a href='https://github.com/Antonzlo' rel='noopener'>Antonzlo</a>.</footer>"
        f"</main></div><script src='search.js?v={JS_VER}'></script>"
        # static pages: the browser renders a wiki link ahead once the pointer rests on it (Chromium; others ignore it)
        "<script type='speculationrules'>{\"prerender\":[{\"where\":{\"and\":[{\"href_matches\":\"/*\"},"
        "{\"not\":{\"selector_matches\":\"[rel~=noopener]\"}}]},\"eagerness\":\"moderate\"}]}</script>")
    # the artifact page itself is a fragment (the host adds the skeleton); --pages builds plain files for GitHub Pages
    if file == "index.html" and LANG == MAIN_LANG and "--pages" not in sys.argv:
        doc = head + content
    else:
        doc = (f"<!doctype html><html lang=\"{LANG}\"><head>"
               f"<meta name=\"viewport\" content=\"width=device-width,initial-scale=1,viewport-fit=cover\">"
               f"{head}</head><body>{content}</body></html>")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / file).write_text(translate(doc), encoding="utf-8")


def json_files(folder):
    return sorted((DATA / folder).rglob("*.json"))


def group(gid, title, cards):
    """A titled section whose small cards sit two per row on wide screens."""
    return f"<h2 class='group' id='{esc(gid)}' tabindex='-1'>{esc(title)}</h2><div class='cards'>{''.join(cards)}</div>"


# GitHub Pages gets icons as files (one download, cached across pages); the other build stays self-contained with
# data: URIs, since the single-page artifact made from it cannot load other files.
ICONS_AS_FILES = "--pages" in sys.argv


@functools.cache
def inline_webp(f):
    return "data:image/webp;base64," + base64.b64encode(f.read_bytes()).decode() if f.exists() else ""


@functools.cache
def published_webp(f):
    """Copies f to site/img/<path under data/> once; returns that path relative to site/, or "" when f is missing."""
    if not f.exists():
        return ""
    rel = "img/" + f.relative_to(DATA).as_posix()
    (SITE / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(f, SITE / rel)
    return rel


def webp_uri(f):
    """URL of a webp file for the page being built, or "" when it is missing."""
    if not ICONS_AS_FILES:
        return inline_webp(f)
    rel = published_webp(f)
    return ("" if LANG == MAIN_LANG else "../") + rel if rel else ""


def sort_bar(grid_id, options):
    """Buttons that reorder the tiles of #grid_id by a numeric data-<key>; the first option is the initial order.
    The "order" key also lays the grid out in 3 columns, like the game's hero select screen."""
    return (f"<div class='tagbar sortbar' data-grid='{grid_id}'>"
            + "".join(f"<button type='button' data-sort='{k}'{' class=on' if i == 0 else ''}>{esc(n)}</button>"
                      for i, (k, n) in enumerate(options)) + "</div>")


# ---------- icons (game sprites via tools/game_icons.sh: data/icons/web/<kind>/<id>.webp) ----------

def icon_path(kind, oid):
    # file names keep [A-Za-z0-9_-] of the id, like the dumper mod writes them
    return DATA / "icons" / "web" / kind / (re.sub(r"[^A-Za-z0-9_-]", "_", oid) + ".webp")


def data_uri(kind, oid):
    return webp_uri(icon_path(kind, oid))


def icon(kind, oid, size, cls="ic"):
    """Inline <img> for an icon, or "" when there is none."""
    uri = data_uri(kind, oid)
    return f"<img class='{cls}' src='{uri}' width='{size}' height='{size}' alt='' loading='lazy'>" if uri else ""


PAGE_ICONS = {"paragon.html": ("ui", "paragon"), "bosses.html": ("ui", "boss-Bloonarius"), "modes.html": ("ui", "mode-Clicks"),
              "income.html": ("ui", "coin"), "coop.html": ("ui", "coin"), "xp.html": ("ui", "knowledge"), "buffs.html": ("towers", "MonkeyVillage"), "knowledge.html": ("ui", "knowledge"),
              "powers.html": ("ui", "powers"), "towers.html": ("towers", "DartMonkey"), "rounds.html": ("ui", "startround"),
              "bloons.html": ("bloons", "Red"), "heroes.html": ("heroes", "Quincy"),
              "achievements.html": ("achievements", "117"),  # Achievement of Achievements, a medal
              "links.html": ("achievements", "120"),  # Social Butterfly, for wikis and community
              "maps.html": ("maps", "Tutorial")}  # Monkey Meadow
SOCIAL_ICONS = {**PAGE_ICONS, "freeplay.html": ("bloons", "Zomg")}


def page_icon(file, size):
    spec = PAGE_ICONS.get(file)
    return icon(spec[0], spec[1], size) if spec else ""


def bloon_css(b):
    return re.sub(r"[^A-Za-z0-9]", "", b)


def bloon_icon_style(ids):
    """One CSS class per bloon icon, so a page with hundreds of chips embeds each image once."""
    rules = "".join(f".bi-{bloon_css(b)}{{background-image:url({data_uri('bloons', b)})}}" for b in sorted(ids) if data_uri("bloons", b))
    return f"<style>{rules}</style>"


# ---------- towers (game constants shared by several pages) ----------

# monkey tower categories: the single-bit TowerSet values inside AllMonkeyTowerSets (game.json), bit -> name
TOWER_SETS = {v: k for k, v in GAME["towerSets"].items()
              if v and v & (v - 1) == 0 and v & GAME["towerSets"]["AllMonkeyTowerSets"]}
# shop order: GameModel.towerSet from game.json. Towers missing from data/Towers are skipped by the pages.
SHOP_ORDER = [t["id"] for t in sorted(GAME["towerSet"], key=lambda t: t["index"])]
