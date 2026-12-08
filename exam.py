"""Watch https://exitexam.buu.ac.th/ exam slots; archive snapshots; LINE alert (1 message) when open slots change.

  python exam.py check     fetch, save exam/state.json + exam/history.csv, write exam/pending.txt if changed
  python exam.py notify    push exam/pending.txt to LINE, then delete it
"""
import datetime as dt, html, json, os, re, sys, urllib.request
from pathlib import Path

URL = "https://exitexam.buu.ac.th/"
D = Path(__file__).parent / "exam"
STATE, HIST, PENDING = D / "state.json", D / "history.csv", D / "pending.txt"
TZ = dt.timezone(dt.timedelta(hours=7))


def summary(line):
    f = os.environ.get("GITHUB_STEP_SUMMARY")
    if f:
        open(f, "a").write(line + "\n")


def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    t = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
    slots = []
    for grp in re.split(r'<div class="date-group">', t)[1:]:
        m = re.search(r'class="date-month">([^<]+)<', grp)
        date = m.group(1).strip() if m else "?"
        for card in re.split(r'<div class="slot-card ', grp)[1:]:
            st = re.match(r'status-(\w+)', card)
            tm = re.search(r'(\d\d:\d\d - \d\d:\d\d)', card)
            se = re.search(r'Seats:\s*(\d+)\s*/\s*(\d+)', card)
            ln = re.search(r'href="(https://exitexam\.buu\.ac\.th/confirm/[^"]+)"', card)
            if st and tm and se:
                slots.append({"date": date, "time": tm.group(1), "status": st.group(1),
                              "booked": int(se.group(1)), "total": int(se.group(2)),
                              "link": html.unescape(ln.group(1)) if ln else ""})
    if not slots:
        raise RuntimeError("no slots parsed (page layout changed?)")
    return slots


def key(s):
    return f"{s['date']} {s['time']}"


def check():
    D.mkdir(exist_ok=True)
    now = dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    slots = fetch()
    old = {key(s): s for s in json.loads(STATE.read_text())} if STATE.exists() else {}
    STATE.write_text(json.dumps(slots, ensure_ascii=False, indent=1) + "\n")
    new_hist = not HIST.exists()
    with HIST.open("a") as f:
        if new_hist:
            f.write("checked_at,date,time,status,booked,total\n")
        for s in slots:
            p = old.get(key(s))
            if not p or (p["status"], p["booked"], p["total"]) != (s["status"], s["booked"], s["total"]):
                f.write(f"{now},{s['date']},{s['time']},{s['status']},{s['booked']},{s['total']}\n")

    open_now = [s for s in slots if s["status"] == "open"]
    opened = [s for s in open_now if old.get(key(s), {}).get("status") != "open"]
    closed = [s for k, p in old.items() if p["status"] == "open"
              for s in slots if key(s) == k and s["status"] != "open"]
    summary(f"exam: {len(slots)} slots · open {len(open_now)} · newly opened {len(opened)} · newly closed/full {len(closed)}")
    print(f"{len(slots)} slots, open {len(open_now)}, opened {len(opened)}, closed {len(closed)}")
    daily = "--daily" in sys.argv
    if not (opened or closed or daily):
        return
    head = "รอบสอบเปลี่ยน" if (opened or closed) else "สรุปประจำวัน"
    lines = [f"📝 BUU Exit Exam — {head}", f"🕒 เช็กเมื่อ {now}", ""]
    if not (opened or closed or open_now):
        lines.append("ยังไม่มีรอบที่เปิดให้ลงทะเบียน")
    if opened:
        lines.append("🟢 เปิดใหม่:")
        lines += [f"• {s['date']} {s['time']} ว่าง {s['total'] - s['booked']}/{s['total']}" for s in opened]
    if closed:
        lines.append("🔴 เต็ม/ปิดแล้ว:")
        lines += [f"• {s['date']} {s['time']} ({s['status']})" for s in closed]
    if open_now and len(open_now) != len(opened):
        lines += ["", "ที่เปิดอยู่ตอนนี้:"]
        lines += [f"• {s['date']} {s['time']} ว่าง {s['total'] - s['booked']}" for s in open_now]
    lines += ["", URL]
    PENDING.write_text("\n".join(lines))


def notify():
    if not PENDING.exists():
        print("nothing pending"); summary("LINE: no change, no message"); return
    text = PENDING.read_text()[:4900]
    for t in [x.strip() for x in os.environ["LINE_TO"].split(",") if x.strip()]:
        req = urllib.request.Request("https://api.line.me/v2/bot/message/push",
            data=json.dumps({"to": t, "messages": [{"type": "text", "text": text}]}).encode(),
            headers={"Authorization": f"Bearer {os.environ['LINE_TOKEN']}", "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=20).read()
    PENDING.unlink()
    print("sent"); summary("LINE: sent 1 message")


if __name__ == "__main__":
    {"check": check, "notify": notify}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
