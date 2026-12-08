# social-monitor

ติดตามโพสต์เพจ Facebook สาธารณะผ่าน [Page Plugin](https://developers.facebook.com/docs/plugins/page-plugin) ทางการของ Meta (ไม่ใช้ API key)
เก็บโพสต์และรูปทุกโพสต์ไว้ใน `posts/<page>/<date>_<id>/` แล้วแจ้งเตือนโพสต์ใหม่ใน LINE

- รัน 3 รอบ/วัน: 08:30, 13:00, 18:00 (เวลาไทย) ผ่าน GitHub Actions (GitHub อาจเริ่มช้ากว่ากำหนด 5–30 นาที)
- LINE: ส่ง **1 ข้อความต่อรอบ** (Flex carousel สูงสุด 12 โพสต์) รอบไหนไม่มีโพสต์ใหม่จะไม่ส่ง
- เพิ่มเพจ: แก้ `pages.json`
- Secrets: `LINE_TOKEN`, `LINE_TO`
