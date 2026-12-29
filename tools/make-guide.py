"""Makes guide.html, help.html and images/guide/ from the guide inside the app, so the text is only written once.

Run it in this folder, with the path to the folder of the app's project:
    python3 tools/make-guide.py "/path/to/calibre-view"

It reads GuideText.swift and the Guide pictures there and changes nothing in the app's project.
Don't edit guide.html or help.html by hand: change the guide in the app and run this again.
It stops with a message if a link or a picture in the guide leads nowhere. Needs Pillow.
"""
import html, re, sys, unicodedata
from pathlib import Path
from PIL import Image

app = Path(sys.argv[1]) / "Calibre View"
site = Path(__file__).resolve().parent.parent
HELP = "When something goes wrong"

source = (app / "GuideText.swift").read_text()
text = re.search(r'static let all = #"""\n(.*?)\n"""#', source, re.S).group(1)

# Groups of pages, each with its pages: [(group, [(title, lines)])]
groups = []
for line in text.split("\n"):
    if line.startswith("## "):
        groups[-1][1].append((line[3:].strip(), []))
    elif line.startswith("# "):
        groups.append((line[2:].strip(), []))
    elif groups and groups[-1][1]:
        groups[-1][1][-1][1].append(line)
    elif line.strip():
        sys.exit(f"Text outside a page: {line}")


def slug(title):
    plain = unicodedata.normalize("NFKD", title).replace("’", "").lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


places, settings_pages = {}, {}
for group, pages in groups:
    file = "help.html" if group == HELP else "guide.html"
    for title, _ in pages:
        if title in places:
            sys.exit(f"Two pages are called {title}")
        places[title] = places[f"{group}/{title}"] = (file, slug(title))
        if group.startswith("Settings"):
            settings_pages[title] = places[title]
ids = [v for k, v in places.items() if "/" not in k]
if len(set(ids)) != len(ids):
    sys.exit("Two pages get the same address")


def inline(raw, file):
    codes = []

    def keep(m):
        codes.append(f"<code>{html.escape(m[1])}</code>")
        return f"\0{len(codes) - 1}\0"

    def link(m):
        words, target = m[1], html.unescape(m[2])
        if target.startswith("Settings:"):
            # Only works in the app. Here it goes to the part about that page of Settings, if there is one.
            place = settings_pages.get(target[len("Settings:"):])
            if not place:
                return words
        else:
            place = places.get(target)
            if not place:
                sys.exit(f"This link leads nowhere: {target}")
        there, anchor = place
        return f'<a href="{"" if there == file else there}#{anchor}">{words}</a>'

    s = html.escape(re.sub(r"`([^`]+)`", keep, raw), quote=False)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return re.sub(r"\0(\d+)\0", lambda m: codes[int(m[1])], s)


used = []


def picture(alt, name):
    folder = app / "Assets.xcassets" / f"{name}.imageset"
    found = [f for f in folder.glob("*") if f.suffix in (".png", ".jpg")]
    if not found:
        sys.exit(f"This picture is missing: {name}")
    image = Image.open(found[0]).convert("RGB")
    size = (720, round(image.height * 720 / image.width))
    out = site / "images" / "guide" / f"{name}.webp"
    out.parent.mkdir(parents=True, exist_ok=True)
    image.resize(size, Image.LANCZOS).save(out, quality=86, method=6)
    used.append(out.name)
    return (f'<img src="images/guide/{out.name}" width="{size[0]}" height="{size[1]}" '
            f'loading="lazy" alt="{html.escape(alt)}">')


def body(lines, file):
    out, i = [], 0
    while i < len(lines):
        line = lines[i].strip()
        shot = re.fullmatch(r"!\[(.*)\]\((\w+)\)", line)
        if not line:
            i += 1
        elif shot:
            out.append(picture(shot[1], shot[2]))
            i += 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            head = "".join(f"<th>{inline(c, file)}</th>" for c in rows[0])
            rest = "\n".join("<tr>" + "".join(f"<td>{inline(c, file)}</td>" for c in r) + "</tr>" for r in rows[2:])
            out.append(f"<table>\n<thead><tr>{head}</tr></thead>\n<tbody>\n{rest}\n</tbody>\n</table>")
        elif re.match(r"- |\d+\. ", line):
            tag, mark = ("ul", r"- ") if line.startswith("- ") else ("ol", r"\d+\. ")
            items = []
            while i < len(lines) and re.match(mark, lines[i].strip()):
                items.append(f"<li>{inline(re.sub('^' + mark, '', lines[i].strip()), file)}</li>")
                i += 1
            out.append(f"<{tag}>\n" + "\n".join(items) + f"\n</{tag}>")
        else:
            out.append(f"<p>{inline(line, file)}</p>")
            i += 1
    return "\n".join(out)


def make(file, title, description, intro, wanted):
    # The top and bottom are the same as on the other pages.
    faq = (site / "faq.html").read_text()
    top = faq[:faq.index('  <div class="inner title">')]
    foot = faq[faq.index("<footer>"):]
    top = re.sub(r"<title>.*?</title>", f"<title>Calibre View: {title}</title>", top)
    top = re.sub(r'(<meta name="description" content=").*?"', lambda m: m[1] + html.escape(description) + '"', top)
    top = top.replace(' aria-current="page"', "")
    top = top.replace('<a href="guide.html">', '<a href="guide.html" aria-current="page">')

    topics, parts = [], []
    for group, pages in wanted:
        links = "".join(f'<li><a href="#{places[t][1]}">{html.escape(t, quote=False)}</a></li>' for t, _ in pages)
        many = len(wanted) > 1
        topics.append((f"<h2>{group}</h2>" if many else "") + f"<ul>{links}</ul>")
        if many:
            parts.append(f"<h2>{group}</h2>")
        level = "h3" if many else "h2"
        for t, lines in pages:
            anchor, name = places[t][1], html.escape(t, quote=False)
            parts.append(f'<section id="{anchor}">\n<{level}>{name} <a class="mark" href="#{anchor}" '
                         f'aria-label="Link to {html.escape(t)}">#</a></{level}>\n{body(lines, file)}\n</section>')
    (site / file).write_text(f"""{top}  <div class="inner title">
    <h1>{title}</h1>
    <p>{intro}</p>
  </div>
</header>

<!-- Made by tools/make-guide.py from the guide in the app. Don't edit it here. -->
<div class="inner guide">
<details class="topics" open>
<summary>Topics</summary>
<nav aria-label="Topics">
{chr(10).join(topics)}
</nav>
</details>
<main>
{chr(10).join(parts)}
</main>
</div>
<script>
  // On a phone, the list of topics starts closed, and closes when you pick one.
  const topics = document.querySelector('.topics'), small = matchMedia('(max-width: 860px)');
  const fit = () => {{ topics.open = !small.matches; }};
  fit();
  small.addEventListener('change', fit);
  topics.addEventListener('click', e => {{ if (e.target.closest('a')) fit(); }});
</script>

{foot}""")


make("guide.html", "Guide", "How to use Calibre View on iPhone and iPad: add your Calibre library, search, sort, send books to a Kindle, and more.",
     'For version 2.0. The same guide is in the app, in Settings &gt; Help. Tap the # next to a topic for a link you can share. '
     'Something not working? See <a href="help.html">When something goes wrong</a>.',
     [g for g in groups if g[0] != HELP])
make("help.html", HELP, "What to do when a Calibre library won’t open or sync, or when covers, downloads, searches or widgets don’t work in Calibre View.",
     'For version 2.0. Everything else is in the <a href="guide.html">guide</a>.',
     [g for g in groups if g[0] == HELP])
for old in (site / "images" / "guide").glob("*.webp"):
    if old.name not in used:
        old.unlink()
print(f"{sum(len(p) for _, p in groups)} topics, {len(used)} pictures")
