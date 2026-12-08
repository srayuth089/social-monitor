"""Watch public Facebook pages via Meta's Page Plugin, archive posts + images in git,
and announce new posts to LINE as ONE Flex carousel per run (saves OA quota).

  python monitor.py collect [--seed]   fetch, archive new posts, write pending.json
  python monitor.py notify             push pending.json to LINE (1 message), then clear it
Env (notify): LINE_TOKEN, LINE_TO (comma-separated user/group IDs), GITHUB_REPOSITORY
"""
import datetime as dt, hashlib, json, os, re, sys, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
PAGES = json.loads((ROOT / "pages.json").read_text())
STATE, PENDING, POSTS = ROOT / "state.json", ROOT / "pending.json", ROOT / "posts"
PLUGIN = ("https://www.facebook.com/plugins/page.php?href={}&tabs=timeline&width=500"
          "&height=4000&small_header=true&hide_cover=true&locale=en_US")
EXTRACT_JS = (ROOT / "extract.js").read_text()
TZ = dt.timezone(dt.timedelta(hours=7))
MAX_CARDS = 12  # LINE carousel limit


def slug(url):
    return re.sub(r"[^a-zA-Z0-9_-]", "", url.rstrip("/").rsplit("/", 1)[-1]) or "page"


def parse(name, raw):
    lines = [l.strip() for l in raw.split("\n") if l.strip()]
    if lines and lines[0] == name:
        lines = lines[1:]
    when = lines.pop(0) if lines else ""
    while lines and lines[-1].isdigit():  # reaction / comment / share counters
        lines.pop()
    lines = [l for l in lines if l != "See more on Facebook"]
    return when, "\n".join(lines)


def fetch(browser, url):
    pg = browser.new_page(locale="en-US")
    pg.goto(PLUGIN.format(urllib.parse.quote(url, safe="")), wait_until="networkidle", timeout=60000)
    pg.wait_for_timeout(3000)
    r = pg.evaluate(EXTRACT_JS)
    pg.close()
    out = []
    for p in r["posts"]:
        when, text = parse(r["name"], p["text"])
        if text:
            out.append({"id": hashlib.sha1(text[:300].encode()).hexdigest()[:16],
                        "when": when, "text": text, "imgs": p["imgs"]})
    return r["name"], out


def summary(line):
    f = os.environ.get("GITHUB_STEP_SUMMARY")
    if f:
        with open(f, "a") as fh:
            fh.write(line + "\n")


def download(src, dest):
    req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
    dest.write_bytes(urllib.request.urlopen(req, timeout=30).read())


def collect(seed):
    from playwright.sync_api import sync_playwright
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    pending = json.loads(PENDING.read_text()) if PENDING.exists() else []
    now = dt.datetime.now(TZ)
    failed = False
    summary("| page | posts seen | new | new images |\n|---|---|---|---|")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for url in PAGES:
            seen = state.setdefault(url, [])
            try:
                name, posts = fetch(browser, url)
            except Exception as e:
                print(f"[{url}] fetch failed: {e}"); summary(f"| {url} | ❌ {e} | | |"); failed = True; continue
            new = [x for x in posts if x["id"] not in seen]
            print(f"[{name}] {len(posts)} posts, {len(new)} new")
            summary(f"| {name} | {len(posts)} | {len(new)} | {sum(len(x['imgs']) for x in new)} |")
            for post in reversed(new):  # oldest first
                d = POSTS / slug(url) / f"{now:%Y-%m-%d}_{post['id']}"
                d.mkdir(parents=True, exist_ok=True)
                files = []
                for i, src in enumerate(post["imgs"], 1):
                    f = d / f"img{i}.jpg"
                    try:
                        download(src, f); files.append(f.name)
                    except Exception as e:
                        print(f"  image {i} failed: {e}")
                meta = {"page": name, "page_url": url, "id": post["id"], "when_label": post["when"],
                        "first_seen": now.isoformat(timespec="seconds"), "images": files}
                (d / "post.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
                (d / "post.md").write_text(
                    f"# {name}\n\n- first seen: {meta['first_seen']}\n- label: {post['when']}\n- source: {url}\n\n"
                    + post["text"] + "\n\n" + "".join(f"![]({f})\n" for f in files))
                seen.append(post["id"])
                if not seed:
                    pending.append({**meta, "text": post["text"], "dir": d.relative_to(ROOT).as_posix()})
            state[url] = seen[-500:]
        browser.close()
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n")
    if pending:
        PENDING.write_text(json.dumps(pending, ensure_ascii=False, indent=1) + "\n")
    return failed


def card(p, repo):
    raw = f"https://raw.githubusercontent.com/{repo}/main/{p['dir']}"
    web = f"https://github.com/{repo}/blob/main/{p['dir']}/post.md"
    text = p["text"] if len(p["text"]) <= 280 else p["text"][:280] + "…"
    extra = f" · +{len(p['images']) - 1} รูป" if len(p["images"]) > 1 else ""
    b = {"type": "bubble", "size": "mega",
         "body": {"type": "box", "layout": "vertical", "spacing": "sm", "contents": [
             {"type": "text", "text": p["page"], "weight": "bold", "size": "sm", "wrap": True},
             {"type": "text", "text": f"{p['when_label']}{extra}", "size": "xs", "color": "#888888"},
             {"type": "text", "text": text, "size": "sm", "wrap": True}]},
         "footer": {"type": "box", "layout": "horizontal", "spacing": "sm", "contents": [
             {"type": "button", "style": "link", "height": "sm",
              "action": {"type": "uri", "label": "เปิดเพจ", "uri": p["page_url"]}},
             {"type": "button", "style": "link", "height": "sm",
              "action": {"type": "uri", "label": "ดูเต็ม", "uri": web}}]}}
    if p["images"]:
        b["hero"] = {"type": "image", "url": f"{raw}/{p['images'][0]}", "size": "full",
                     "aspectRatio": "20:13", "aspectMode": "cover", "action": {"type": "uri", "uri": web}}
    return b


def notify():
    if not PENDING.exists():
        print("nothing pending"); summary("LINE: nothing new, no message sent"); return False
    pending = json.loads(PENDING.read_text())
    repo = os.environ["GITHUB_REPOSITORY"]
    token = os.environ["LINE_TOKEN"]
    targets = [t.strip() for t in os.environ["LINE_TO"].split(",") if t.strip()]
    batch = pending[-MAX_CARDS:]
    msg = {"type": "flex", "altText": f"โพสต์ใหม่ {len(batch)} โพสต์: {batch[-1]['page']}"[:400],
           "contents": {"type": "carousel", "contents": [card(p, repo) for p in batch]}}
    for t in targets:
        req = urllib.request.Request("https://api.line.me/v2/bot/message/push",
            data=json.dumps({"to": t, "messages": [msg]}).encode(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=20).read()
    print(f"sent {len(batch)} post(s) as 1 message to {len(targets)} target(s)")
    summary(f"LINE: sent **{len(batch)}** post(s) as 1 Flex message to {len(targets)} target(s)")
    PENDING.unlink()
    return False


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "collect":
        sys.exit(1 if collect("--seed" in sys.argv) else 0)
    elif cmd == "notify":
        sys.exit(1 if notify() else 0)
    sys.exit(__doc__)
