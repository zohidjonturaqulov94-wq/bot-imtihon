# 🤖 Foydali Menyu Telegram Bot

Ko'p funksiyali Telegram bot. Foydalanuvchilar hisobi (Supabase + lokal SQLite) saqlanib qolgan.

## Menyu va imkoniyatlar

- **🖼️ Orqa Fon Olish (`/bg`)** – rasm orqa fonini tozalab shaffof PNG ko'rinishda qaytarish.
- **📱 SIM karta kombinatsiyalar (`/sim`)** – Uzmobile, Beeline, Ucell, Mobiuz, Humans va umumiy GSM USSD kodlari
- **🔄 Kod Konverter (`/convert`)** – JavaScript, Python, C++, Java, PHP va C# kodlarini oflayn o'girish.
- **📖 Kod Tushuntirish (`/explain`)** – kodni o'zbek tilida sodda qilib satrma-satr tushuntirib berish.
- **📥 Video Yuklash (`/download`)** – YouTube, Instagram, TikTok, Facebook, X va boshqa saytlardan video/audio yuklab olish (50 MB gacha).
- **🧠 Testlar (`/test`)** – Python, JavaScript, HTML/CSS, C++, Java va SQL bo'yicha 10 talik random, takrorlanmaydigan testlar.
- **ℹ️ Bot Haqida (`/about`)** – foydalanuvchilar statistikasi, `/users` va foydalanuvchilar ro'yxati (`users` jadvali saqlanib qolgan).

## Ishga tushirish

1. Kerakli kutubxonalarni o'rnating:

```bash
pip install -r requirements.txt
```

2. Supabase ishlatilsa, [supabase_setup.sql](file:///c:/Users/user/Desktop/foyda%20menu%20bot/supabase_setup.sql) faylini Supabase SQL Editor da ishga tushiring (`users` jadvali uchun).
3. Botni ishga tushiring:

```bash
python main.py
```
