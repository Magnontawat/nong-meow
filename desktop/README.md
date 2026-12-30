# น้องเหมียว (แอปบน taskbar)

```bash
cd desktop
npm install
npm start
```

คลิกที่ตัวน้องเพื่อเปิดเมนู ปิดได้จากเมนู "ปิดน้อง" หรือคลิกขวาที่ไอคอนแมวบน system tray

ภาพใน `frames/` สร้างจากไฟล์เรนเดอร์ใน `../assets/nong-meow/` ถ้าเรนเดอร์ใหม่ให้รัน `uv run --with pillow python desktop/frames.py` จากโฟลเดอร์โปรเจกต์

บน Windows ดับเบิลคลิก `start-meow.cmd` เพื่อเปิดได้เลย

การเรนเดอร์ใหม่ต้องมีรูปอ้างอิง `assets/nong-meow/reference.png` ซึ่งไม่ได้เก็บใน git
