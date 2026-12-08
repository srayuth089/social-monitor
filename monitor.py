"""Watch public Facebook pages via the official Page Plugin and push new posts to LINE.

Env: LINE_TOKEN (channel access token), LINE_TO (userId / groupId, comma-separated).
Usage: python monitor.py [--dry-run] [--seed]
"""
import hashlib, json, os, re, sys, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent
PAGES = json.loads((ROOT / "pages.json").read_text())
STATE = ROOT / "state.json"
PLUGIN = "https://www.facebook.com/plugins/page.php?href={}&tabs=timeline&width=500&height=4000&small_header=true&hide_cover=true&locale=en_US"
DATE_RE = re.compile(r"^(\d+[smhd]|Yesterday|Just now|[A-Z][a-z]{2} \d{1,2}(, \d{4})?)$")


def fetch_posts(browser, page_url):
    pg = browser.new_page(locale="en-US")
    pg.goto(PLUGIN.format(urllib.parse.quote(page_url, safe="")), wait_until="networkidle", timeout=60000)
    pg.wait_for_timeout(3000)
    lines = [l.strip() for l in pg.inner_text("body").split("\n") if l.strip()]
    pg.close()
    if not lines:
        raise RuntimeError("empty plugin body")
    name = lines[0]
    posts, i = [], 0
    while i < len(lines) - 1:
        if lines[i] == name and DATE_RE.match(lines[i + 1]):
            j = i + 2
            body = []
            while j < len(lines) and not (lines[j] == name and j + 1 < len(lines) and DATE_RE.match(lines[j + 1])) and lines[j] != "See more on Facebook":
                body.append(lines[j]); j += 1
            while body and body[-1].isdigit():  # drop reaction/comment/share counters
                body.pop()
            text = "\n".join(body)
            if text:
                posts.append({"when": lines[i + 1], "text": text,
                              "id": hashlib.sha1(text[:300].encode()).hexdigest()[:16]})
            i = j
        else:
            i += 1
    return name, posts


def line_push(token, to, text):
    req = urllib.request.Request("https://api.line.me/v2/bot/message/push",
        data=json.dumps({"to": to, "messages": [{"type": "text", "text": text[:4900]}]}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20).read()


def main():
    dry, seed = "--dry-run" in sys.argv, "--seed" in sys.argv
    token = os.environ.get("LINE_TOKEN", "")
    targets = [t.strip() for t in os.environ.get("LINE_TO", "").split(",") if t.strip()]
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    failed = False
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for url in PAGES:
            seen = state.setdefault(url, [])
            try:
                name, posts = fetch_posts(browser, url)
            except Exception as e:
                print(f"[{url}] fetch failed: {e}"); failed = True; continue
            new = [x for x in posts if x["id"] not in seen]
            print(f"[{name}] {len(posts)} posts, {len(new)} new")
            for post in reversed(new):  # oldest first
                msg = f"📢 {name}\n🕒 {post['when']}\n\n{post['text']}\n\n{url}"
                if dry or seed:
                    print("---\n" + msg)
                else:
                    for t in targets:
                        line_push(token, t, msg)
                seen.append(post["id"])
            state[url] = seen[-200:]
        browser.close()
    if not dry:
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
