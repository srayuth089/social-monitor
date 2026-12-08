# social-monitor

ตามโพสต์เพจ Facebook สาธารณะผ่าน Page Plugin ทางการของ Meta (ไม่ต้องใช้ key) แล้วส่งโพสต์ใหม่เข้า LINE OA

- เพิ่มเพจ: แก้ `pages.json`
- Secrets (GitHub → Settings → Secrets → Actions): `LINE_TOKEN`, `LINE_TO` (userId/groupId คั่นด้วย `,`)
- ทดสอบในเครื่อง: `python monitor.py --dry-run`
- รอบแรก: `python monitor.py --seed` บันทึกโพสต์ปัจจุบันเป็น "เห็นแล้ว" โดยไม่ส่ง
- Actions รันทุกชั่วโมง และ commit `state.json` กลับเข้า repo
