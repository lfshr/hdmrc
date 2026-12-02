"""Build Wix (Harmony editor) EML markup for every page of the HDMRC site.

Reads the static redesign in this repo and writes wix-migration/pages.json.
Placeholders resolved in the browser at import time:
  @@IMG:<name>@@   -> Wix media URI of an uploaded image
  @@PAGE:<slug>@@  -> Wix page id
"""
import json
import os
import re
from html import escape

from bs4 import BeautifulSoup
from PIL import Image as PILImage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Design tokens from assets/css/site.css
INK = "#13221b"
INK_SOFT = "#1c3128"
GREEN = "#1f4d3b"
GREEN_DARK = "#173b2d"
GREEN_TINT = "#e2ebe4"
CREAM = "#f6f2ea"
PAPER = "#fffdf9"
BRASS = "#c49a45"
BRASS_LIGHT = "#e6c16e"
TEXT = "#1c2420"
MUTED = "#58625c"
LINE = "#e4dccd"
ON_DARK = "#f4f0e8"
ON_DARK_MUTED = "#b8c4bc"
FONT = "wfont_d1416e_5fa6b0c0267a481e9bf4cf170baf6fbb,wf_5fa6b0c0267a481e9bf4cf170,cabin,sans-serif"
SHADOW = "0 1px 2px rgba(19,34,27,0.06), 0 12px 32px -14px rgba(19,34,27,0.28)"
SHADOW_LG = "0 2px 4px rgba(19,34,27,0.06), 0 26px 50px -18px rgba(19,34,27,0.42)"
PAD_X = "px-[6%]"

MEMBERSHIP = "membership@helensburghdmrc.org"
ADMIN = "admin@helensburghdmrc.org"
FACEBOOK = "https://www.facebook.com/Helensburghdmrc/"
YOUTUBE = "https://www.youtube.com/@helensburghdistrictmodelra4736"
CALENDAR = ("https://calendar.google.com/calendar/embed?src=c_182c489e962e39a798c9b309edd3296b5b908e7153b4a38c7e6fb95fc1de4d4a"
            "%40group.calendar.google.com&ctz=Europe%2FLondon")
CALENDAR_EMBED = CALENDAR + "&mode=AGENDA&showTitle=0&showPrint=0&showTabs=0&showCalendars=0&showTz=0&wkst=2"


def J(o):
    return json.dumps(o, ensure_ascii=False)


# ---------------------------------------------------------------- links

def page_link(slug):
    return {"type": "PageLink", "pageId": "#@@PAGE:%s@@" % slug}


def ext_link(url):
    return {"type": "ExternalLink", "url": url, "target": "_blank"}


def mail_link(addr):
    return {"type": "EmailLink", "recipient": addr}


def href_to_link(href):
    """Map a link from the static site to a Wix link."""
    if href.startswith("mailto:"):
        return mail_link(href[7:])
    if href.startswith("http"):
        return ext_link(href)
    if href.startswith("#"):
        return None
    name = href.split("#")[0].split("/")[-1].replace(".html", "")
    folder = href.split("#")[0].split("/")[-2] if "/" in href else ""
    if name == "index":
        name = "our-layouts" if folder == "our-layouts" else "home"
    if href.split("#")[0].endswith("assets/img"):
        return None
    if href.endswith(".jpg"):
        return None
    return page_link(name)


class RT:
    """Rich text builder that records links into a Wix linkList."""

    counter = 0

    def __init__(self):
        self.links = []

    def a(self, label, link):
        if link is None:
            return escape(label)
        RT.counter += 1
        lid = "lnk%d" % RT.counter
        self.links.append(dict(id=lid, **link))
        return '<a dataquery="#%s">%s</a>' % (lid, escape(label))

    def from_node(self, node):
        """Convert inline HTML (text, <a>, <em>, <strong>) to Wix rich text."""
        out = []
        for c in node.children:
            if isinstance(c, str):
                out.append(escape(c))
            elif c.name == "a":
                out.append(self.a(c.get_text(), href_to_link(c.get("href", ""))))
            elif c.name in ("em", "i"):
                out.append("<em>%s</em>" % self.from_node(c))
            elif c.name in ("strong", "b"):
                out.append("<strong>%s</strong>" % self.from_node(c))
            elif c.name == "br":
                out.append("<br>")
            else:
                out.append(self.from_node(c))
        return "".join(out)


# ---------------------------------------------------------------- components

def text(html, size=17, color=TEXT, weight=400, lh=1.65, ls=None, cls="min-w-0", links=None, upper=False, align=None):
    css = {"color": color, "fontFamily": FONT, "fontSize": "%spx" % size, "fontWeight": str(weight),
           "lineHeight": str(lh)}
    if ls:
        css["letterSpacing"] = ls
    if upper:
        css["textTransform"] = "uppercase"
    if align:
        css["textAlign"] = align
    data = {"richText": {"text": html, "linkList": links or []}}
    return '<Text classes="%s" cssProperties={{ %s }} data={{ %s }} />' % (cls, J(css)[1:-1], J(data)[1:-1])


def p(html, **kw):
    return text("<p>%s</p>" % html, **kw)


def h(level, html, size, color=TEXT, **kw):
    kw.setdefault("weight", 700)
    kw.setdefault("lh", 1.1)
    return text("<h%d>%s</h%d>" % (level, html, level), size=size, color=color, **kw)


def eyebrow(label, color=GREEN, cls="min-w-0"):
    return p(escape(label), size=13, color=color, weight=700, ls="0.12em", upper=True, lh=1.4, cls=cls)


_dims = {}


def img_dims(name):
    if name not in _dims:
        path = os.path.join(ROOT, "assets/img", name_to_path(name))
        with PILImage.open(path) as im:
            _dims[name] = im.size
    return _dims[name]


def name_to_path(name):
    """'clydemuir-01.jpg' -> 'layouts/clydemuir/01.jpg' (mirrors the upload naming)."""
    for folder in ("about", "gallery", "home"):
        if name.startswith(folder + "-"):
            return folder + "/" + name[len(folder) + 1:]
    if name == "logo.jpg":
        return "logo.jpg"
    m = re.match(r"(.+)-([^-]+\.jpg)$", name)
    return "layouts/%s/%s" % (m.group(1), m.group(2))


def src_to_name(src):
    """'../assets/img/layouts/clydemuir/01.jpg' -> 'clydemuir-01.jpg'."""
    path = src.split("assets/img/")[1]
    return path.replace("layouts/", "").replace("/", "-")


def radius_props(r):
    return {"borderStartStartRadius": r, "borderStartEndRadius": r, "borderEndStartRadius": r, "borderEndEndRadius": r}


def image(name, alt="", cls="w-full h-auto min-w-0", radius="16px", aspect=None):
    w, hh = img_dims(name)
    if aspect:
        cls += " " + aspect
    else:
        cls += " aspect-[%d/%d]" % (w, hh)
    data = {"image": {"width": w, "height": hh, "name": alt or name, "uri": "@@IMG:%s@@" % name}, "displayMode": "fill"}
    if not radius or radius == "0px":
        return '<Image classes="%s" data={{ %s }} />' % (cls, J(data)[1:-1])
    # Images take no corner radius in Wix, so a rounded container clips them.
    width = [c for c in cls.split() if c.startswith("w-")]
    inner = " ".join(c for c in cls.split() if not c.startswith("w-")) + " w-full"
    return box(['<Image classes="%s" data={{ %s }} />' % (inner, J(data)[1:-1])],
               cls="%s h-auto min-w-0 flex flex-col" % (width[0] if width else "w-full"), radius=radius)


def box(children, cls="w-full h-auto min-w-0 flex flex-col", bg=None, radius=None, shadow=None, border=None):
    ccp = {}
    if radius:
        ccp.update(radius_props(radius))
    if shadow:
        ccp["boxShadow"] = shadow
    if border:
        for side in ("Top", "Bottom", "InlineStart", "InlineEnd"):
            ccp["border%sWidth" % side] = "1px"
            ccp["border%sStyle" % side] = "solid"
            ccp["border%sColor" % side] = border
    out = '<Container classes="%s"' % cls
    if ccp:
        out += " cssCustomProperties={{ %s }}" % J(ccp)[1:-1]
    if bg:
        out += ' elements={{ "Background": { "data": {}, "cssProperties": {}, "cssCustomProperties": { "backgroundColor": "%s" } } }}' % bg
    return out + ">" + "".join(children) + "</Container>"


def button(label, link, kind="brass", cls="w-auto"):
    """Pill button: a rounded container holding a linked label."""
    styles = {
        "brass": (BRASS_LIGHT, INK, None),
        "green": (GREEN, ON_DARK, None),
        "ghost": (None, ON_DARK, "rgba(244,240,232,0.45)"),
        "outline": (None, GREEN, GREEN),
    }
    bg, fg, border = styles[kind]
    rt = RT()
    label_html = rt.a(label, link)
    return box([p(label_html, size=15, color=fg, weight=700, lh=1.2, links=rt.links, align="center")],
               cls="%s h-auto min-w-0 flex flex-col items-center px-6 py-3" % cls, bg=bg, radius="999px", border=border)


def link_arrow(label, link, color=GREEN, size=15):
    rt = RT()
    return p(rt.a(label + " →", link), size=size, color=color, weight=700, lh=1.3, links=rt.links)


def section(children, bg=CREAM):
    """The single page section; bands stack inside it."""
    return ('<Section classes="h-auto min-h-0 flex flex-col col-start-1 col-end-2 row-start-1 row-end-2 place-self-stretch"'
            ' elements={{ "Background": { "data": {}, "cssProperties": {}, "cssCustomProperties": { "backgroundColor": "%s" } } }}>' % bg
            + "".join(children) + "</Section>")


def band(children, bg=None, cls="w-full h-auto min-w-0 flex flex-col gap-8", py="py-20"):
    return box(children, cls="%s %s %s" % (cls, PAD_X, py), bg=bg)


# ---------------------------------------------------------------- shared bands

def page_hero(eyebrow_label, title, lead_html, links=None, extra=None, crumbs=None):
    kids = []
    if crumbs:
        kids.append(crumbs)
    if eyebrow_label:
        kids.append(eyebrow(eyebrow_label, color=BRASS_LIGHT))
    kids.append(h(1, escape(title), 60, color=ON_DARK, cls="min-w-0 max-w-[900px]"))
    if lead_html:
        kids.append(p(lead_html, size=20, color=ON_DARK_MUTED, lh=1.55, cls="min-w-0 max-w-[720px]", links=links))
    if extra:
        kids.extend(extra)
    return band(kids, bg=GREEN_DARK, cls="w-full h-auto min-w-0 flex flex-col gap-5", py="pt-24 pb-20")


def join_band():
    rt = RT()
    left = box([
        h(2, "New members are always welcome", 36, color=ON_DARK),
        p("We meet most weeks throughout the year on Mondays and Wednesdays. If you want to come along and see what we get up to, send us an email.",
          size=18, color=ON_DARK_MUTED),
    ], cls="w-full h-auto min-w-0 flex flex-col gap-3 max-w-[640px]")
    right = box([
        button("Email us", mail_link(MEMBERSHIP)),
        p(MEMBERSHIP, size=14, color=ON_DARK_MUTED, align="center"),
    ], cls="w-auto h-auto min-w-0 flex flex-col items-center gap-2")
    return band([box([left, right], cls="w-full h-auto min-w-0 flex flex-row flex-wrap items-center justify-between gap-8")],
                bg=GREEN, py="py-16")


def ticket(cls="w-[280px] h-auto min-w-0 flex flex-col items-center gap-1 px-6 py-5"):
    return box([
        p("NEXT SHOW", size=11, color=MUTED, weight=700, ls="0.16em", align="center", lh=1.3),
        h(3, "Model Rail Scotland", 22, color=INK, align="center"),
        p("SECC, Glasgow", size=16, color=TEXT, align="center", lh=1.3),
        p("26–28 Feb 2027", size=16, color=INK, weight=700, align="center", lh=1.3),
    ], cls=cls, bg="#f3e7c9", radius="10px", shadow=SHADOW_LG, border=BRASS)


def card(name, alt, chip, title, slug, blurb, meta):
    rt = RT()
    return box([
        image(name, alt, radius="0px", aspect="aspect-[4/3]"),
        box([
            eyebrow(chip, color=GREEN),
            h(3, rt.a(title, page_link(slug)), 22, color=INK, links=rt.links),
            p(escape(blurb), size=15, color=MUTED, lh=1.55),
            p(escape("  ·  ".join(meta)), size=13, color=MUTED, lh=1.4),
        ], cls="w-full h-auto min-w-0 flex flex-col gap-2 px-5 pt-4 pb-5"),
    ], cls="w-full h-auto min-w-0 flex flex-col", bg=PAPER, radius="16px", shadow=SHADOW)


def grid(children, cols=3, gap="gap-6"):
    return box(children, cls="w-full h-auto min-w-0 grid grid-cols-%d %s" % (cols, gap))


# ---------------------------------------------------------------- page parsing helpers

def soup(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return BeautifulSoup(f.read(), "html.parser")


def layout_cards():
    s = soup("our-layouts/index.html")
    cards = []
    for li in s.select("ul.cards li.card"):
        img = li.find("img")
        a = li.find("h3").find("a")
        slug = a["href"].split("/")[-1].replace(".html", "")
        meta = [x.get_text(strip=True) for x in li.select(".card-meta span")]
        cards.append(dict(name=src_to_name(img["src"]), alt=img.get("alt", ""), chip=li.select_one(".chip").get_text(strip=True),
                          title=a.get_text(strip=True), slug=slug, blurb=li.select_one(".card-body p").get_text(strip=True), meta=meta))
    return cards


def prose_blocks(container):
    """Turn a .prose div into a list of Text components."""
    out = []
    for el in container.find_all(["p", "ul", "ol", "h2", "h3"], recursive=False):
        rt = RT()
        if el.name == "p":
            out.append(p(rt.from_node(el), links=rt.links))
        elif el.name in ("h2", "h3"):
            out.append(h(2 if el.name == "h2" else 3, rt.from_node(el), 30 if el.name == "h2" else 22, color=INK, links=rt.links))
        else:
            items = "".join("<li><p>%s</p></li>" % rt.from_node(li) for li in el.find_all("li"))
            out.append(text("<%s>%s</%s>" % (el.name, items, el.name), links=rt.links))
    return out


def photo_grid(imgs, cols=4):
    return grid([image(src_to_name(i["src"]), i.get("alt", ""), radius="10px", aspect="aspect-[4/3]") for i in imgs], cols=cols, gap="gap-4")


# ---------------------------------------------------------------- pages

def page_home():
    s = soup("index.html")
    hero_left = box([
        eyebrow("Helensburgh & District Model Railway Club · Since 1989", color=BRASS_LIGHT),
        h(1, "For modellers of all ages, scales and interests", 60, color=ON_DARK),
        p("Helensburgh &amp; District Model Railway Club caters for modellers from Helensburgh and the surrounding area. "
          "We welcome all experience levels, from the seasoned modeller to those just getting started.", size=19, color=ON_DARK_MUTED, lh=1.6),
        box([button("Become a member", page_link("become-a-member")),
             button("Explore our layouts", page_link("our-layouts"), kind="ghost")],
            cls="w-full h-auto min-w-0 flex flex-row flex-wrap gap-3"),
    ], cls="w-full h-auto min-w-0 flex flex-col gap-6")
    hero_right = box([
        image("home-hero.jpg", "A weathered BR blue shunter on Millig Yard", radius="16px", aspect="aspect-[4/3]"),
        box([image("home-canyon.jpg", "A big steam locomotive winding through the canyon on Millig Creek", cls="w-[55%] h-auto min-w-0", radius="12px", aspect="aspect-[16/9]"),
             ticket(cls="w-[42%] h-auto min-w-0 flex flex-col items-center gap-1 px-4 py-4")],
            cls="w-full h-auto min-w-0 flex flex-row items-center justify-between gap-4"),
    ], cls="w-full h-auto min-w-0 flex flex-col gap-4")
    hero = band([box([hero_left, hero_right], cls="w-full h-auto min-w-0 grid grid-cols-2 gap-12 items-center")], bg=INK, py="py-20")

    stats = []
    for dt, dd in (("Club founded", "1989"), ("Layouts on show", "9"), ("Gauges modelled", "N to O"), ("We meet most weeks", "Mon & Wed")):
        stats.append(box([h(3, escape(dd), 36, color=GREEN), p(escape(dt), size=14, color=MUTED, lh=1.3)],
                         cls="w-full h-auto min-w-0 flex flex-col gap-1 px-6 py-5"))
    stats_band = band([box([grid(stats, cols=4, gap="gap-0")], cls="w-full h-auto min-w-0 flex flex-col", bg=PAPER, radius="16px", shadow=SHADOW)], py="py-12")

    cards = {c["slug"]: c for c in layout_cards()}
    featured = [cards["clydemuir-oo-gauge"], cards["millig-creek-n-gauge"], cards["trenches-oo9-narrow-gauge"]]
    layouts = band([
        box([box([eyebrow("Our layouts"), h(2, "From the Clyde to the Western Front and the mountains of the USA", 40, color=INK)],
                 cls="w-full h-auto min-w-0 flex flex-col gap-2 max-w-[760px]"),
             link_arrow("See all 9 layouts", page_link("our-layouts"))],
            cls="w-full h-auto min-w-0 flex flex-row flex-wrap items-end justify-between gap-6"),
        grid([card(**c) for c in featured], cols=3),
    ])

    rt = RT()
    news_side = box([
        box([eyebrow("August 2026"), h(3, "Millig Bay and our history updated", 20, color=INK),
             p("The Millig Bay layout description and our About us page have been brought up to date.", size=15, color=MUTED),
             link_arrow("See Millig Bay", page_link("millig-bay-n-gauge"))],
            cls="w-full h-auto min-w-0 flex flex-col gap-2 p-6", bg=CREAM, radius="16px", border=LINE),
        box([eyebrow("Follow us"), h(3, "Facebook and YouTube", 20, color=INK),
             p("For more club news, follow us on %s and %s." % (rt.a("Facebook", ext_link(FACEBOOK)), rt.a("YouTube", ext_link(YOUTUBE))),
               size=15, color=MUTED, links=rt.links)],
            cls="w-full h-auto min-w-0 flex flex-col gap-2 p-6", bg=CREAM, radius="16px", border=LINE),
    ], cls="w-full h-auto min-w-0 flex flex-col gap-4")
    feature = box([
        image("home-dumbarton-tmd.jpg", "Luca’s Best in Show award held up above his layout, Dumbarton TMD", radius="0px", aspect="aspect-[16/9]"),
        box([eyebrow("8 December 2025"), h(3, "Micro layout impresses against strong competition", 26, color=INK),
             p("A huge congratulations to club member, Luca. His debut layout, Dumbarton TMD, received the ‘Best in Show’ award at the "
               "Paisley Model Railway Show as voted for by fellow exhibitors. A well deserved result for one of our youngest members. Keep up the good work!",
               size=16, color=TEXT)],
            cls="w-full h-auto min-w-0 flex flex-col gap-2 px-6 pt-5 pb-6"),
    ], cls="w-full h-auto min-w-0 flex flex-col", bg=PAPER, radius="16px", shadow=SHADOW)
    news = band([
        box([box([eyebrow("News"), h(2, "Latest from the club", 40, color=INK)], cls="w-auto h-auto min-w-0 flex flex-col gap-2"),
             link_arrow("More on Facebook", ext_link(FACEBOOK))],
            cls="w-full h-auto min-w-0 flex flex-row flex-wrap items-end justify-between gap-6"),
        box([feature, news_side], cls="w-full h-auto min-w-0 grid grid-cols-[2fr_1fr] gap-6 items-start"),
    ], bg=PAPER)

    story = band([box([
        image("about-craigendoran-station.jpg", "The station building from Craigendoran, the club’s 1994 layout", radius="16px", aspect="aspect-[4/3]"),
        box([eyebrow("Our story"), h(2, "Building layouts together for nearly 40 years", 40, color=INK),
             p("The club began in the autumn of 1989, when two members of the Helensburgh Model Boat Builders Club, both Arctic convoy veterans, "
               "put an advert in the Helensburgh Advertiser to start a model railway club in the town. Since then our layouts, from Craigendoran Pier "
               "to Trenches and Clydemuir, have appeared at exhibitions across Scotland and beyond."),
             button("Read our history", page_link("about-us"), kind="green")],
            cls="w-full h-auto min-w-0 flex flex-col gap-4 items-start"),
    ], cls="w-full h-auto min-w-0 grid grid-cols-2 gap-12 items-center")])
    return section([hero, stats_band, layouts, news, story, join_band()])


def page_about():
    s = soup("about-us.html")
    main = s.find("main")
    hero = page_hero("About us", "Our history", escape(main.select_one(".page-hero .lead").get_text(" ", strip=True)))
    prose = main.select_one(".prose")
    chapters, cur = [], None
    for el in prose.find_all(["h2", "p", "ul"], recursive=False):
        if el.name == "h2":
            cur = dict(title=el.get_text(strip=True), blocks=[], imgs=[])
            chapters.append(cur)
        elif el.name == "p":
            rt = RT()
            cur["blocks"].append(p(rt.from_node(el), links=rt.links))
        else:
            cur["imgs"] += el.find_all("img")
    body = []
    for c in chapters:
        content = [box([h(2, escape(c["title"]), 34, color=INK)] + c["blocks"], cls="w-full h-auto min-w-0 flex flex-col gap-4 max-w-[820px]")]
        if c["imgs"]:
            content.append(grid([image(src_to_name(i["src"]), i.get("alt", ""), radius="10px", aspect="aspect-[4/3]") for i in c["imgs"]],
                                cols=3, gap="gap-4"))
        body.append(box(content, cls="w-full h-auto min-w-0 flex flex-col gap-6"))
    items = []
    for a in main.select("ol.route a"):
        items.append(box([h(3, escape(a.find("b").get_text(strip=True)), 28, color=BRASS_LIGHT),
                          p(escape(a.find("span").get_text(strip=True)), size=15, color=ON_DARK_MUTED, lh=1.45)],
                         cls="w-full h-auto min-w-0 flex flex-col gap-1 p-5", bg=INK_SOFT, radius="12px"))
    timeline = band([eyebrow("Timeline", color=BRASS_LIGHT), h(2, "Key moments", 36, color=ON_DARK), grid(items, cols=3, gap="gap-4")], bg=INK)
    return section([hero, band(body, cls="w-full h-auto min-w-0 flex flex-col gap-16"), timeline, join_band()])


def page_layouts_index():
    hero = page_hero("Our layouts", "Nine layouts, from N to O gauge",
                     "Helensburgh and District Model Railway Club and its members have interests and styles of modelling that spread our layouts "
                     "far and wide. From sleepy Scottish villages to bustling inner city commuter stations. From the vast wastelands of the Western "
                     "Front to the wide open plains and mountain ranges of the USA.")
    cards = [card(**c) for c in layout_cards()]
    cards.append(card_sidings())
    return section([hero, band([grid(cards, cols=3)]), join_band()])


SIDINGS = dict(
    slug="the-sidings-o-gauge", title="The Sidings", chip="O gauge",
    lead="What is possible in O gauge in a six foot length: a few sidings in the corner of a larger goods yard.",
    paras=[
        "The concept for this layout was to see what was possible in O gauge in a six foot length. Due to the fact that space is at a premium at home.",
        "The trackplan is intended to be a few sidings in a corner of a larger goods yard where any wagons requiring small repairs can be seen to. "
        "The local trainspotters are out in force to tick off any shunting engines that appear and hopefully the odd mainline loco. The really keen "
        "are also on the lookout for any unusual wagons to show up.",
        "The baseboards and traverser came as a flat pack kit which means that after an afternoons work and letting the glue set you can get on "
        "with the tracklaying and scenery.",
        "The layout is run on DCC and without points the wiring is even more simple.",
        "Locos are all sound fitted and the large variety of wagons are either RTR or kit built.",
        "The buildings are of laser cut wood or plastic and resin castings.",
    ],
    data=[("Gauge", "O gauge"), ("Size", "6 ft"), ("Control", "DCC")],
    shows=[("Model Rail Scotland, SECC, Glasgow", "February 2027")],
)


def card_sidings():
    rt = RT()
    return box([
        box([p("No photos yet", size=15, color=MUTED, align="center")], cls="w-full h-auto min-w-0 flex flex-col items-center justify-center aspect-[4/3]",
            bg="#dcd4c4"),
        box([eyebrow("O gauge"), h(3, rt.a("The Sidings", page_link(SIDINGS["slug"])), 22, color=INK, links=rt.links),
             p("A few sidings in the corner of a larger goods yard, built to see what is possible in O gauge in six feet.", size=15, color=MUTED, lh=1.55),
             p("6 ft  ·  DCC", size=13, color=MUTED, lh=1.4)],
            cls="w-full h-auto min-w-0 flex flex-col gap-2 px-5 pt-4 pb-5"),
    ], cls="w-full h-auto min-w-0 flex flex-col", bg=PAPER, radius="16px", shadow=SHADOW)


def plate(rows, shows):
    kids = [eyebrow("Layout data", color=BRASS_LIGHT)]
    for k, v in rows:
        kids.append(box([box([p(escape(k), size=15, color=ON_DARK_MUTED)], cls="w-[90px] h-auto min-w-0 flex flex-col"), p(escape(v), size=15, color=ON_DARK, weight=700)],
                        cls="w-full h-auto min-w-0 flex flex-row gap-3"))
    if shows:
        kids.append(eyebrow("Exhibited at", color=BRASS_LIGHT))
        for name, when in shows:
            kids.append(box([p(escape(name), size=15, color=ON_DARK, weight=700, lh=1.4), p(escape(when), size=13, color=ON_DARK_MUTED, lh=1.3)],
                            cls="w-full h-auto min-w-0 flex flex-col"))
    return box(kids, cls="w-full h-auto min-w-0 flex flex-col gap-3 p-6", bg=INK, radius="16px", shadow=SHADOW_LG, border=BRASS)


def crumbs(title):
    rt = RT()
    return p("%s  /  %s" % (rt.a("Our layouts", page_link("our-layouts")), escape(title)), size=14, color=ON_DARK_MUTED, links=rt.links)


def pager(prev, nxt):
    kids = []
    for label, link in ((("Previous layout", prev), ("Next layout", nxt))):
        if not link:
            kids.append(box([], cls="w-full h-auto min-w-0 flex flex-col"))
            continue
        rt = RT()
        kids.append(box([p(label, size=13, color=MUTED, upper=True, ls="0.1em", weight=700),
                         h(3, rt.a(link[1], page_link(link[0])), 22, color=GREEN, links=rt.links)],
                        cls="w-full h-auto min-w-0 flex flex-col gap-1 p-5", bg=PAPER, radius="12px", border=LINE))
    return band([grid(kids, cols=2, gap="gap-4")], py="py-12")


def page_layout(path):
    s = soup(path)
    main = s.find("main")
    title = main.find("h1").get_text(strip=True)
    chip = main.select_one(".page-hero .chip").get_text(strip=True)
    lead = main.select_one(".page-hero .lead").get_text(" ", strip=True)
    cover = main.select_one(".cover img")
    hero = page_hero(None, title, escape(lead), crumbs=crumbs(title), extra=None)
    hero = hero.replace(h(1, escape(title), 60, color=ON_DARK, cls="min-w-0 max-w-[900px]"),
                        eyebrow(chip, color=BRASS_LIGHT) + h(1, escape(title), 60, color=ON_DARK, cls="min-w-0 max-w-[900px]"), 1)
    prose = prose_blocks(main.select_one(".prose"))
    rows = [(dt.get_text(strip=True), dd.get_text(strip=True)) for dt, dd in zip(main.select(".plate dt"), main.select(".plate dd"))]
    shows = []
    for li in main.select(".plate ul.shows li"):
        when = li.find("span")
        w = when.get_text(strip=True) if when else ""
        if when:
            when.extract()
        shows.append((li.get_text(" ", strip=True), w))
    body = band([
        image(src_to_name(cover["src"]), cover.get("alt", ""), radius="16px", aspect="aspect-[16/7]"),
        box([box(prose, cls="w-full h-auto min-w-0 flex flex-col gap-4"), plate(rows, shows)],
            cls="w-full h-auto min-w-0 grid grid-cols-[2fr_1fr] gap-12 items-start"),
    ], py="py-14")
    shots = main.select("ul.shots img")
    photos = band([
        box([h(2, "Photos", 40, color=INK), p("%d photos." % len(shots), size=15, color=MUTED)],
            cls="w-full h-auto min-w-0 flex flex-row items-end justify-between gap-6"),
        photo_grid(shots),
    ], bg=PAPER)
    prev = main.select_one(".pager .prev")
    nxt = main.select_one(".pager .next")
    pv = (prev["href"].replace(".html", ""), prev.find("strong").get_text(strip=True)) if prev else None
    nx = (nxt["href"].replace(".html", ""), nxt.find("strong").get_text(strip=True)) if nxt else None
    if path.endswith("canal-sidings-o-gauge.html"):
        nx = (SIDINGS["slug"], SIDINGS["title"])
    return section([hero, body, photos, pager(pv, nx), join_band()])


def page_sidings():
    d = SIDINGS
    hero = page_hero(None, d["title"], escape(d["lead"]), crumbs=crumbs(d["title"]))
    hero = hero.replace(h(1, escape(d["title"]), 60, color=ON_DARK, cls="min-w-0 max-w-[900px]"),
                        eyebrow(d["chip"], color=BRASS_LIGHT) + h(1, escape(d["title"]), 60, color=ON_DARK, cls="min-w-0 max-w-[900px]"), 1)
    body = band([box([box([p(escape(x)) for x in d["paras"]], cls="w-full h-auto min-w-0 flex flex-col gap-4"), plate(d["data"], d["shows"])],
                     cls="w-full h-auto min-w-0 grid grid-cols-[2fr_1fr] gap-12 items-start")], py="py-14")
    return section([hero, body, pager(("canal-sidings-o-gauge", "Canal Sidings"), None), join_band()])


def page_member():
    hero = page_hero("Become a member", "Come and join us",
                     "New members are always encouraged and welcome. If you want to come along and see what we get up to, send us an email. "
                     "We look forward to meeting you!", extra=[button("Email us to arrange a visit", mail_link(MEMBERSHIP))])
    rt = RT()
    info = [
        ("When we meet", p("Most weeks throughout the year, on Mondays and Wednesdays.", size=16)),
        ("Who it’s for", p("Modellers of all ages, scales and interests from Helensburgh and the surrounding area, from the seasoned modeller to those just getting started.", size=16)),
        ("How to join", p("Send us an email and come along to see what we get up to. %s" % rt.a(MEMBERSHIP, mail_link(MEMBERSHIP)), size=16, links=rt.links)),
    ]
    cards = grid([box([h(2, escape(t), 24, color=INK), body], cls="w-full h-auto min-w-0 flex flex-col gap-3 p-6", bg=PAPER, radius="16px", shadow=SHADOW)
                  for t, body in info], cols=3)
    what = band([box([
        image("home-trenches-at-a-show.jpg", "A club member at work behind Trenches at an exhibition", radius="16px", aspect="aspect-[4/3]"),
        box([eyebrow("What we get up to"), h(2, "Building layouts and taking them to shows", 36, color=INK),
             p("The club has always had a relaxed friendly atmosphere, where the members’ different talents, skills and interests are pulled "
               "together to ensure mutual enthusiasm and dedication to all the layouts the club has ever created."),
             button("See our layouts", page_link("our-layouts"), kind="green")],
            cls="w-full h-auto min-w-0 flex flex-col gap-4 items-start"),
    ], cls="w-full h-auto min-w-0 grid grid-cols-2 gap-12 items-center")], bg=PAPER)
    return section([hero, band([cards]), what])


def page_contact():
    hero = page_hero("Contact us", "Get in touch",
                     "Any queries relating to club business should, in the first instance, be sent via email. Alternatively you can message us on Facebook.")
    items = [
        ("Club business", "Any queries relating to club business.", ADMIN, mail_link(ADMIN)),
        ("Membership", "Interested in joining? Come along and see what we get up to.", MEMBERSHIP, mail_link(MEMBERSHIP)),
        ("Facebook", "Send us a message on Facebook.", "facebook.com/Helensburghdmrc", ext_link(FACEBOOK)),
        ("YouTube", "Find the club on YouTube.", "Visit our channel", ext_link(YOUTUBE)),
    ]
    cards = []
    for t, d, label, link in items:
        rt = RT()
        cards.append(box([h(2, t, 24, color=INK), p(escape(d), size=16, color=MUTED), p(rt.a(label, link), size=16, weight=700, color=GREEN, links=rt.links)],
                         cls="w-full h-auto min-w-0 flex flex-col gap-3 p-6", bg=PAPER, radius="16px", shadow=SHADOW))
    return section([hero, band([grid(cards, cols=2)])])


def page_events():
    hero = page_hero("Upcoming events", "Where to find us",
                     "Come and see our layouts at exhibitions around Scotland. The club calendar lists upcoming shows and events.")
    rt = RT()
    cal = box([h(2, "Club calendar", 30, color=INK),
               box([p("Our shows and club events are listed in the club\u2019s Google Calendar, which is kept up to date throughout the year.",
                      size=16, color=TEXT)],
                   cls="w-full h-auto min-w-0 flex flex-col p-6", bg=PAPER, radius="16px", shadow=SHADOW),
               p(rt.a("Open the calendar in Google Calendar", ext_link(CALENDAR)), size=15, color=GREEN, weight=700, links=rt.links)],
              cls="w-full h-auto min-w-0 flex flex-col gap-4")
    rt2 = RT()
    side = box([
        ticket(cls="w-full h-auto min-w-0 flex flex-col items-center gap-1 px-6 py-6"),
        box([h(2, "Club meetings", 22, color=INK),
             p("We meet most weeks throughout the year on Mondays and Wednesdays. Want to come along? %s" % rt2.a("Send us an email first.", page_link("become-a-member")),
               size=16, links=rt2.links)],
            cls="w-full h-auto min-w-0 flex flex-col gap-3 p-6", bg=PAPER, radius="16px", shadow=SHADOW),
    ], cls="w-full h-auto min-w-0 flex flex-col gap-6")
    return section([hero, band([box([cal, side], cls="w-full h-auto min-w-0 grid grid-cols-[2fr_1fr] gap-10 items-start")]), join_band()])


def page_gallery():
    s = soup("gallery.html")
    imgs = s.select("main ul img")[:5]
    hero = page_hero("Gallery", "Trenches in Continental Modeller",
                     "Continental Modeller’s 2018 article about our Trenches layout.")
    pages = grid([image(src_to_name(i["src"]), i.get("alt", ""), radius="10px", cls="w-full h-auto min-w-0") for i in imgs], cols=3, gap="gap-5")
    links = []
    for c in layout_cards() + [dict(title="The Sidings", slug=SIDINGS["slug"])]:
        rt = RT()
        links.append(box([p(rt.a(c["title"] + " →", page_link(c["slug"])), size=16, weight=700, color=GREEN, links=rt.links)],
                         cls="w-full h-auto min-w-0 flex flex-col px-5 py-4", bg=PAPER, radius="12px", border=LINE))
    more = band([eyebrow("More photos"), h(2, "Every layout has its own photo gallery", 34, color=INK), grid(links, cols=3, gap="gap-3")], bg=PAPER)
    return section([hero, band([pages]), more, join_band()])


# ---------------------------------------------------------------- header / footer

def header_children():
    rt = RT()
    brand = box([
        image("logo.jpg", "Helensburgh & District Model Railway Club logo", cls="w-[88px] h-auto min-w-0", radius="0px"),
        box([p(rt.a("Helensburgh & District", page_link("home")), size=17, color=ON_DARK, weight=700, lh=1.1, links=rt.links),
             p("MODEL RAILWAY CLUB", size=11, color=BRASS_LIGHT, weight=700, ls="0.14em", lh=1.2)],
            cls="w-auto h-auto min-w-0 flex flex-col"),
    ], cls="w-auto h-auto min-w-0 flex flex-row items-center gap-3")
    return [brand, "@@MENU@@", button("Become a member", page_link("become-a-member"))]


def linked_p(label, link, size=15, color=ON_DARK):
    rt = RT()
    return p(rt.a(label, link), size=size, color=color, links=rt.links)


def footer_children():
    rt1, rt2, rt3 = RT(), RT(), RT()
    col1 = box([image("logo.jpg", "Club logo", cls="w-[140px] h-auto min-w-0", radius="0px"),
                p("Modellers of all ages, scales and interests from Helensburgh and the surrounding area, building layouts together since 1989.",
                  size=15, color=ON_DARK_MUTED),
                p("%s  ·  %s" % (rt1.a("Facebook", ext_link(FACEBOOK)), rt1.a("YouTube", ext_link(YOUTUBE))), size=15, color=BRASS_LIGHT, weight=700, links=rt1.links)],
               cls="w-full h-auto min-w-0 flex flex-col gap-4")
    col2 = box([eyebrow("Explore", color=BRASS_LIGHT)] +
               [linked_p(l, page_link(s)) for l, s in
                (("About us", "about-us"), ("Our layouts", "our-layouts"), ("Upcoming events", "upcoming-events"), ("Gallery", "gallery"))],
               cls="w-full h-auto min-w-0 flex flex-col gap-2")
    col3 = box([eyebrow("Get in touch", color=BRASS_LIGHT)] +
               [linked_p(l, k) for l, k in
                (("Become a member", page_link("become-a-member")), ("Contact us", page_link("contact-us")), (ADMIN, mail_link(ADMIN)))],
               cls="w-full h-auto min-w-0 flex flex-col gap-2")
    top = box([col1, col2, col3], cls="w-full h-auto min-w-0 grid grid-cols-[2fr_1fr_1fr] gap-12")
    base = p("© 2025–2026 Helensburgh and District Model Railway Club", size=14, color=ON_DARK_MUTED)
    return [box([top, base], cls="w-full h-auto min-w-0 flex flex-col gap-10 %s pt-16 pb-10" % PAD_X)]


# ---------------------------------------------------------------- main

def main():
    pages = [
        dict(slug="home", title="Home", menu="Home", eml=page_home()),
        dict(slug="about-us", title="About us", menu="About us", eml=page_about()),
        dict(slug="our-layouts", title="Our layouts", menu="Our layouts", eml=page_layouts_index()),
    ]
    order = ["millig-bay-n-gauge", "millig-creek-n-gauge", "trenches-oo9-narrow-gauge", "deadend-sidings-oo-gauge", "millig-yard-oo-gauge",
             "asitwas-oo-gauge-3-rail", "clydemuir-oo-gauge", "lockdown-lane-o-gauge", "canal-sidings-o-gauge"]
    for slug in order:
        path = "our-layouts/%s.html" % slug
        title = soup(path).find("h1").get_text(strip=True)
        pages.append(dict(slug=slug, title=title, menu=None, parent="our-layouts", eml=page_layout(path)))
    pages.append(dict(slug=SIDINGS["slug"], title=SIDINGS["title"], menu=None, parent="our-layouts", eml=page_sidings()))
    pages += [
        dict(slug="upcoming-events", title="Upcoming events", menu="Events", eml=page_events()),
        dict(slug="gallery", title="Gallery", menu="Gallery", eml=page_gallery()),
        dict(slug="contact-us", title="Contact us", menu="Contact", eml=page_contact()),
        dict(slug="become-a-member", title="Become a member", menu=None, eml=page_member()),
    ]
    out = dict(pages=pages, header=header_children(), footer=footer_children(),
               calendar_embed=CALENDAR_EMBED,
               colors=dict(ink=INK, onDark=ON_DARK, brassLight=BRASS_LIGHT, green=GREEN))
    dest = os.path.join(ROOT, "wix-migration", "pages.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    for pg in pages:
        print(pg["slug"], len(pg["eml"]))


if __name__ == "__main__":
    main()
