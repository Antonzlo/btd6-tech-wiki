"""Links page and the home page."""
from itertools import groupby
from wiki import core
from wiki.core import INDEX, PAGES, Raw, card, esc, icon, page, page_icon, t, table


LINK_SECTIONS = [  # (anchor, section_title, [(title, url, what_it_is), ...])
    ("tools", "Калькуляторы и инструменты", [
        ("BTD6 Open Data", "https://btd6data.com", "Инструменты и лидерборды по API: боссы, гонки, тайминги ферм, профили по OAK."),
        ("BTD6 Portal", "https://btd6portal.com", "Калькуляторы степени парагона, калькулятор фарма и испытания сообщества."),
        ("BTD6 Paragon Calculator", "https://kaister300.github.io/BTD6ParagonCalculator/", "Калькулятор степени парагона."),
        ("BTD6 Hero XP Calculator", "https://svrng.github.io/BTD6-Hero-XP-Calculator/", "Калькулятор опыта героев."),
    ]),
    ("wikis", "Вики и базы знаний", [
        ("Blooncyclopedia", "https://www.bloonswiki.com", "Большая вики по всем играм Bloons: тексты, история изменений, стратегии."),
        ("Bloons Wiki (Fandom)", "https://bloons.fandom.com/wiki/Bloons_Wiki", "Старейшая вики сообщества: подробные статьи по механикам, башням, обновлениям и лору."),
        ("The BTD6 Index", "https://btd6index.win", "База соревновательных рекордов сообщества: 2TC (2 башни CHIMPS), 2MPC (2 млн урона одной башней), Least Cash."),
        ("BTD6 Maplist", "https://btd6maplist.sarto.dev/", "Рейтинг сложнейших пользовательских карт, пройденных на CHIMPS, по аналогии с Demon List."),
    ]),
    ("mods", "Моддинг и разработка", [
        ("BTD6 Mod Helper", "https://github.com/gurrenm3/BTD-Mod-Helper", "Библиотека для модов, через неё выгружены данные этого сайта."),
        ("BTD6 Mod Manager", "https://github.com/TDToolbox/BTD6-Mod-Manager", "Удобный менеджер модов для BTD6: установка и управление модами и MelonLoader в один клик."),
        ("BTD6 API Explorer", "https://btd6apiexplorer.github.io/", "Веб-интерфейс для просмотра данных официального Ninja Kiwi Open Data API."),
        ("BTD6 Tech Wiki", "https://github.com/Antonzlo/btd6-tech-wiki", "Исходный код этого сайта."),
    ]),
    ("community", "Сообщество и разработчики", [
        ("Ninja Kiwi", "https://ninjakiwi.com", "Разработчики игры: новости и патчноуты."),
        ("Ninja Kiwi Discord", "https://discord.gg/ninjakiwi", "Официальный Discord-сервер разработчиков: анонсы, общение и поиск напарников для Co-op."),
        ("r/btd6", "https://www.reddit.com/r/btd6/", "Сообщество игры на Reddit."),
        ("Cyber Quincy", "https://github.com/hemisemidemipresent/cyberquincy", "Discord-бот сообщества для поиска точных характеристик башен (Popology), кривых опыта героев и дохода."),
    ]),
]


def build_links():
    cards = []
    toc = []
    for anchor, title, links in LINK_SECTIONS:
        rows = []
        for n, u, d in links:
            rows.append((Raw(f"<a href='{u}' rel='noopener'><b>{esc(n)}</b></a>"), d))
            INDEX.append([n, title, f"{core.current_file}#{anchor}", d])
        cards.append(card(anchor, title, table(["Сайт", "Что там"], rows), section="Ссылки"))
        toc.append((anchor, title))
    page("links.html", "Ссылки", "", "".join(cards), toc=toc)


def build_index():
    featured = ("towers.html", "rounds.html", "bosses.html")
    sections = {entry[0]: entry for entry in PAGES[1:]}

    def tile(entry):
        file, name, summary, _ = entry
        return (f"<a class='tile page-tile' href='{file}'>{page_icon(file, 56)}"
                f"<span><b>{esc(t(name, fallback=name))}</b><small>{esc(summary)}</small></span></a>")

    tiles = []
    for title, items in groupby(PAGES[1:], key=lambda p: p[3]):
        tiles.append(f"<section class='home-section'><h2 class='group'>{esc(title)}</h2>"
                     f"<div class='grid home-grid'>"
                     f"{''.join(tile(entry) for entry in items if entry[0] not in featured)}</div></section>")

    lead = ("Точные числа Bloons TD 6 из файлов игры: урон и цены башен, уровни героев, HP боссов, "
            "режимы, доход, баффы.")
    intro = (
        "<header class='field-cover'><div class='field-copy'><h1>BTD6 Tech Wiki</h1>"
        f"<p class='lead'>{esc(lead)}</p><a class='field-search' href='#q'>Поиск по вики <kbd>/</kbd></a></div>"
        "<div class='field-art' aria-hidden='true'>"
        f"{icon('towers', 'DartMonkey', 240)}{icon('bloons', 'Red', 76)}{icon('ui', 'boss-Bloonarius', 120)}</div></header>"
        f"<div class='grid home-featured'>{''.join(tile(sections[file]) for file in featured)}</div>"
    )
    page("index.html", "BTD6 Tech Wiki", lead, "".join(tiles), intro=intro)
