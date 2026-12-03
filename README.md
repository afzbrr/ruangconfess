# RUANG CONFESS — Bot Confess Telegram (Bot + Pyrogram Userbot + SQLite)

Bot confess Telegram yang menggabungkan **Bot resmi (`python-telegram-bot`)** dan **Akun Telegram Asli / Userbot (`Pyrogram`)** secara bersamaan dalam satu proses `asyncio` (`main.py`), menggunakan database lokal **SQLite (`confess.db`)** dan filter kata kasar Bahasa Indonesia (`filter.py`).

Tanpa Supabase, tanpa PostgreSQL, tanpa Vercel, tanpa Render — cukup 1 server saja (Koyeb, Railway, atau Replit).

---

## Struktur File

- `main.py` — Menjalankan Bot + Userbot secara bersamaan dengan `asyncio`, mengelola alur `/start`, `/confess`, `/done`, serta meneruskan balasan dua arah melalui SQLite `confess.db`.
- `filter.py` — Daftar kata kasar, jorok, dan penghinaan Bahasa Indonesia beserta pengecekan normalisasi teks.
- `requirements.txt` — Daftar dependensi Python.
- `README.md` — Panduan setup dan deploy ke Koyeb / Railway / Replit.

---

## Persiapan Kredensial Telegram

1. **Buat Bot Token (`BOT_TOKEN`)**
   - Buka [@BotFather](https://t.me/BotFather) di Telegram.
   - Kirim `/newbot`, ikuti instruksi, lalu salin token bot yang diberikan.

2. **Ambil `API_ID` dan `API_HASH` untuk Akun Userbot**
   - Login ke [https://my.telegram.org](https://my.telegram.org) menggunakan nomor akun Telegram yang akan dijadikan pengirim DM confess.
   - Masuk ke menu **API development tools**, buat aplikasi baru, lalu catat `App api_id` (`API_ID`) dan `App api_hash` (`API_HASH`).

3. **Buat `PYROGRAM_SESSION_STRING` (Wajib untuk Koyeb / Railway)**
   Karena Koyeb dan Railway berjalan di container cloud tanpa terminal interaktif untuk mengetik kode OTP saat startup, buat session string terlebih dahulu di komputer lokal atau Replit:
   ```bash
   pip install -r requirements.txt
   python main.py --session
   ```
   Masukkan `API_ID`, `API_HASH`, nomor HP (format `+628...`), dan kode OTP Telegram Anda. Setelah selesai, salin string panjang yang muncul ke environment variable `PYROGRAM_SESSION_STRING`.

---

## Cara Deploy di Koyeb (dari GitHub)

1. **Upload ke GitHub**
   Pastikan minimal 4 file ini ada di repository GitHub Anda:
   `main.py`, `filter.py`, `requirements.txt`, `README.md`.

2. **Buat Service di Koyeb**
   - Login ke [https://app.koyeb.com](https://app.koyeb.com).
   - Klik **Create Service** -> pilih **GitHub** -> pilih repository Anda.
   - Pada bagian **Builder**, pilih **Buildpack** (otomatis mendeteksi Python dari `requirements.txt`).
   - Pada bagian **Run command**, isi:
     ```bash
     python main.py
     ```
   - Tipe service bisa **Web Service** (default, sudah didukung otomatis lewat healthcheck port di `main.py`) atau **Worker**.

3. **Isi Environment Variables di Koyeb**
   Tambahkan variabel berikut di tab **Environment variables**:
   - `BOT_TOKEN` = token dari `@BotFather`
   - `API_ID` = angka `api_id` dari `my.telegram.org`
   - `API_HASH` = string `api_hash` dari `my.telegram.org`
   - `PYROGRAM_SESSION_STRING` = string hasil `python main.py --session`
   - *(Opsional)* `DB_PATH` = `confess.db` (atau arahkan ke path volume persisten jika mengaktifkan Volumes di Koyeb).

4. Klik **Deploy** dan pantau tab **Runtime logs** sampai muncul log:
   `Berhasil berjalan bersamaan! Bot: @... | Userbot: ...`

---

## Cara Deploy di Railway (dari GitHub)

1. **Upload ke GitHub**
   Push `main.py`, `filter.py`, `requirements.txt`, dan `README.md` ke repository GitHub Anda.

2. **Deploy di Railway**
   - Login ke [https://railway.app](https://railway.app).
   - Klik **New Project** -> **Deploy from GitHub repo** -> pilih repository Anda.
   - Masuk ke **Settings** service -> bagian **Deploy** -> isi **Custom Start Command**:
     ```bash
     python main.py
     ```

3. **Isi Variables di Railway**
   Buka tab **Variables** lalu tambahkan:
   - `BOT_TOKEN`
   - `API_ID`
   - `API_HASH`
   - `PYROGRAM_SESSION_STRING`

4. **Agar `confess.db` Tetap Awet Saat Redeploy (Opsional tapi Disarankan)**
   - Di Railway, klik **+ New** / **Add Volume**, mount ke path `/data`.
   - Tambahkan variable:
     ```env
     DB_PATH=/data/confess.db
     ```

---

## Cara Menjalankan di Replit / Lokal

1. Salin `.env.example` menjadi `.env` lalu isi `BOT_TOKEN`, `API_ID`, `API_HASH`, dan `PYROGRAM_SESSION_STRING` (atau biarkan kosong jika ingin login interaktif dengan nomor HP di terminal pertama kali).
2. Install dependensi dan jalankan:
   ```bash
   pip install -r requirements.txt
   python main.py
   ```
