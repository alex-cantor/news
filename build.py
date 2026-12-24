"""Run Glance once and save its pages as a static site.

Usage: python build.py <glance binary> [output dir]
"""
import html
import os
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
MIN_ITEMS = 20  # on the news page; fewer means something broke, so keep the last good deploy

HOME_URL = "https://acantor.me/"  # where the name in the header goes
# Titles to leave out: promotions and podcast entries mixed into news feeds
SKIP_TITLES = re.compile(r"^(live )?webinar\b|^\[virtual event\]|^ISC Stormcast", re.I)
FEED_ITEM = re.compile(
    r'<li class="flex gap-15 items-start[^"]*">.*?</div>\s*</li>'  # detailed-list
    r'|<li>\s*<a class="title .*?</ul>\s*</li>', re.S)            # vertical-list


def filter_item(match):
    item = match.group(0)
    title = re.search(r'<a class="[^"]*color-primary-if-not-visited"[^>]*>(.*?)</a>', item, re.S)
    stamp = re.search(r'data-dynamic-relative-time="(\d+)"', item)
    if title and SKIP_TITLES.search(html.unescape(title.group(1)).strip()):
        return ""
    if re.search(r'color-primary-if-not-visited" href="[^"]*/webinars/', item):
        return ""
    if stamp and int(stamp.group(1)) > time.time() + 3600:  # upcoming events posing as news
        return ""
    return item


UNDATED = {"OT.today"}  # its feed has no dates, so Glance stamps every story "now"
SPREAD = UNDATED | {"Manufacturing.net"}  # would otherwise sit above everything else in the OT tab


def channel(item):
    found = re.search(r'<a class="block text-truncate"[^>]*>(.*?)</a>', item, re.S)
    return html.unescape(found.group(1)).strip() if found else ""


def story_number(item):
    """OT.today links end in a type and number (-a-33756); higher is newer. Articles go first."""
    found = re.search(r'-([a-z])-(\d+)"', item)
    return (found.group(1) == "a", int(found.group(2))) if found else (False, 0)


def link_logo(shell):
    shell, count = re.subn(r'<div class="logo" aria-hidden="true">\s*([^<]+?)\s*</div>',
                           rf'<a class="logo" href="{HOME_URL}">\1</a>', shell)
    if count != 1:
        sys.exit("Header markup changed upstream; update link_logo in build.py")
    return shell


def spread_items(content):
    """In lists holding SPREAD sources, place one of their stories after every two others."""
    runs, last_end = [], None
    for m in FEED_ITEM.finditer(content):
        if last_end is None or content[last_end:m.start()].strip():
            runs.append([])
        runs[-1].append(m)
        last_end = m.end()
    for run in reversed(runs):
        items = [m.group(0) for m in run]
        extra = {name: [i for i in items if channel(i) == name] for name in sorted(SPREAD)}
        if not any(extra.values()):
            continue
        for name in UNDATED:
            extra[name].sort(key=story_number, reverse=True)
        extra = {name: [re.sub(r'<li data-dynamic-relative-time="\d+"></li>', "", i) for i in group]
                 if name in UNDATED else group for name, group in extra.items()}
        # alternate between the spread sources, keeping each one's own order
        longest = max(map(len, extra.values()))
        extras = [g[n] for n in range(longest) for g in extra.values() if n < len(g)]
        mixed = []
        for n, item in enumerate((i for i in items if channel(i) not in SPREAD), 1):
            mixed.append(item)
            if n % 2 == 0 and extras:
                mixed.append(extras.pop(0))
        content = content[:run[0].start()] + "\n".join(mixed + extras) + content[run[-1].end():]
    return content


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    binary = pathlib.Path(sys.argv[1]).resolve()
    out = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "dist").resolve()
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "GLANCE_PORT": str(port),
        "ASSETS_PATH": (ROOT / "assets").as_posix(),
        "BUILD_TIME": str(int(time.time())),
    }

    def get(path, timeout=120):
        with urllib.request.urlopen(base + path, timeout=timeout) as r:
            return r.read()

    def save(path, data):
        target = out / path.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    glance = subprocess.Popen([str(binary), "--config", str(ROOT / "glance.yml")], env=env)
    try:
        for _ in range(60):
            if glance.poll() is not None:
                sys.exit("Glance exited at startup; check glance.yml")
            try:
                get("/api/healthz", 2)
                break
            except OSError:
                time.sleep(0.5)
        else:
            sys.exit("Glance did not start")

        if out.exists():
            shutil.rmtree(out)

        home = get("/").decode()
        slugs = list(dict.fromkeys(re.findall(r'href="/([\w-]+)" class="nav-item', home)))
        if not slugs:
            sys.exit("No pages found")

        queue = []
        for slug in slugs:
            shell = link_logo(get(f"/{slug}").decode())
            save(f"{slug}.html", shell.encode())
            if slug == slugs[0]:
                save("index.html", shell.encode())
            queue += re.findall(r"""(?:href|src)=["'](/(?:static|assets)/[^"']+|/manifest\.json[^"']*)""", shell)

            content = get(f"/api/pages/{slug}/content/").decode()
            content = spread_items(FEED_ITEM.sub(filter_item, content))
            items = content.count("data-dynamic-relative-time")
            print(f"[{slug}] {items} items")
            for note in re.findall(r'notice-icon-\w+" title="([^"]*)"', content):
                print(f"[{slug}] partial: {html.unescape(note)}")
            if slug == slugs[0] and items < MIN_ITEMS:
                sys.exit(f"[{slug}] only {items} items; not publishing")

            if slug == "sources":
                config = (ROOT / "glance.yml").read_text(encoding="utf-8")
                for name in re.findall(r"^ *- url: .*\n *title: (.+)$", config, re.M):
                    if f">{html.escape(name.strip())}</a>" not in content:
                        print(f"::warning::{name.strip()} is missing from the Sources page in glance.yml")

            def soften(match):
                print(f"[{slug}] widget failed: {html.unescape(match.group(1)).strip()}")
                return "<p>Couldn't load this one on the last refresh. It will be tried again on the next.</p>"

            content = re.sub(
                r'<div class="widget-error-header">.*?<p class="break-all">(.*?)</p>',
                soften, content, flags=re.S)
            save(f"api/pages/{slug}/content/index.html", content.encode())

        seen = set()
        while queue:
            path = html.unescape(queue.pop()).split("?")[0].split("#")[0]
            if path in seen:
                continue
            seen.add(path)
            data = get(path)
            refs = []
            if path.endswith(".css"):
                refs = re.findall(r"""url\(["']?([^"')]+)""", data.decode())
            elif path.endswith(".js"):
                text = data.decode()
                refs = re.findall(r"""(?:from|import)\s*\(?\s*["'](\.[^"']+)""", text)
                if path.endswith("/js/page.js"):
                    # GitHub Pages lets browsers reuse files for 10 minutes; always revalidate the news.
                    old = "/content/`)"
                    if text.count(old) != 1:
                        sys.exit("page.js changed upstream; update the cache patch in build.py")
                    data = text.replace(old, "/content/`, { cache: 'no-cache' })").encode()
            queue += [urllib.parse.urljoin(path, r) for r in refs if not re.match(r"data:|https?:|#", r)]
            save(path, data)
        print(f"Saved {len(slugs)} pages and {len(seen)} assets to {out}")
    finally:
        glance.terminate()
        glance.wait()


if __name__ == "__main__":
    main()
