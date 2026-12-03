"""
main.py
Bot Telegram RUANG CONFESS (python-telegram-bot + Pyrogram Userbot + SQLite lokal).

Bot dan Userbot dijalankan BERSAMAAN dalam satu proses Python menggunakan asyncio,
cocok untuk dideploy di Koyeb, Railway, maupun Replit tanpa database eksternal.

Cara membuat Session String Pyrogram (disarankan untuk Koyeb/Railway):
    python main.py --session

Cara menjalankan Bot + Userbot:
    python main.py
"""

import asyncio
import logging
import os
import re
import signal
import sqlite3
import sys
from contextlib import closing
from typing import Optional

from dotenv import load_dotenv
from pyrogram import Client, filters as pyro_filters
from pyrogram.errors import (
    FloodWait,
    PeerFlood,
    RPCError,
    UserIsBlocked,
    UserPrivacyRestricted,
    UsernameInvalid,
    UsernameNotOccupied,
)
from pyrogram.types import Message as PyroMessage
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters as ptb_filters,
)

from filter import cek_pesan_kasar, get_pesan_peringatan

# Muat environment variables dari file .env jika tersedia (untuk dijalankan lokal)
load_dotenv()

# Konfigurasi logging agar mudah dipantau di terminal / dashboard Koyeb / Railway
logging.basicConfig(
    format="%(asctime)s - [%(levelname)s] - %(name)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("ruang_confess")
# Kurangi log noise dari library HTTP internal
logging.getLogger("httpx").setLevel(logging.WARNING)

# === KONSTANTA STATE PERCAKAPAN /confess ===
TANYA_NAMA, TANYA_USERNAME, TANYA_PESAN, KONFIRMASI = range(4)

# === KONSTANTA PESAN SESUAI ALUR BOT ===
PESAN_START = (
    "halo selamat datang di RUANG CONFESS, bot ini untuk mengirimkan confess "
    "untuk seseorang yang kamu kagumi, dilarang keras menggunakan kata kata kasar "
    "dan dilarang keras mengirimkan hal hal yang menyakiti hati penerima\n\n"
    "klik /confess untuk mengirimkan confess"
)

PESAN_TANYA_NAMA = "siapa nama pengirim? bisa anonim atau inisial ya"
PESAN_TANYA_USERNAME = "apa username penerima?"
PESAN_TANYA_ISI = "silahkan isi pesan confess nya ya"

# Path file database SQLite lokal
DB_PATH = os.getenv("DB_PATH", "confess.db")

# Lock asyncio untuk menjaga operasi tulis SQLite tetap aman saat akses bersamaan
db_lock = asyncio.Lock()


# ==============================================================================
# BAGIAN 1: PENGELOLAAN DATABASE SQLITE LOKAL (confess.db)
# ==============================================================================

def inisialisasi_db() -> None:
    """Membuat tabel SQLite jika belum ada."""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS confess (
                confess_id INTEGER PRIMARY KEY AUTOINCREMENT,
                pengirim_chat_id INTEGER NOT NULL,
                pengirim_nama TEXT NOT NULL,
                penerima_username TEXT NOT NULL,
                penerima_chat_id INTEGER,
                isi_confess TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        # Tabel tambahan untuk melacak ID pesan Bot & Userbot agar fitur reply tetap akurat
        # meskipun pengirim/penerima punya lebih dari satu percakapan confess.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS message_mapping (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                confess_id INTEGER NOT NULL,
                side TEXT NOT NULL,
                chat_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (confess_id) REFERENCES confess (confess_id)
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_confess_pengirim ON confess (pengirim_chat_id, updated_at DESC)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_confess_penerima ON confess (penerima_chat_id, updated_at DESC)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_mapping_lookup ON message_mapping (side, chat_id, message_id)"
        )
        conn.commit()
    logger.info("Database SQLite siap digunakan: %s", DB_PATH)


async def simpan_confess_baru(
    pengirim_chat_id: int,
    pengirim_nama: str,
    penerima_username: str,
    penerima_chat_id: Optional[int],
    isi_confess: str,
) -> int:
    """Menyimpan data confess baru ke SQLite dan mengembalikan confess_id."""
    async with db_lock:
        def _op() -> int:
            with closing(sqlite3.connect(DB_PATH)) as conn:
                cur = conn.cursor()
                cur.execute(
                    """
                    INSERT INTO confess (
                        pengirim_chat_id, pengirim_nama, penerima_username,
                        penerima_chat_id, isi_confess
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        pengirim_chat_id,
                        pengirim_nama,
                        penerima_username.lower(),
                        penerima_chat_id,
                        isi_confess,
                    ),
                )
                confess_id = cur.lastrowid
                conn.commit()
                return int(confess_id)

        return await asyncio.to_thread(_op)


async def simpan_mapping_pesan(
    confess_id: int,
    side: str,
    chat_id: int,
    message_id: int,
) -> None:
    """Menyimpan relasi message_id <-> confess_id serta memperbarui waktu aktivitas."""
    async with db_lock:
        def _op() -> None:
            with closing(sqlite3.connect(DB_PATH)) as conn:
                conn.execute(
                    """
                    INSERT INTO message_mapping (confess_id, side, chat_id, message_id)
                    VALUES (?, ?, ?, ?)
                    """,
                    (confess_id, side, chat_id, message_id),
                )
                conn.execute(
                    "UPDATE confess SET updated_at = CURRENT_TIMESTAMP WHERE confess_id = ?",
                    (confess_id,),
                )
                conn.commit()

        await asyncio.to_thread(_op)


async def cari_confess_untuk_penerima(
    penerima_chat_id: int,
    penerima_username: Optional[str],
    reply_to_msg_id: Optional[int] = None,
) -> Optional[dict]:
    """
    Mencari data confess berdasarkan penerima yang membalas DM ke Userbot.
    Prioritas:
    1. Jika penerima melakukan Reply pada pesan tertentu, cocokkan lewat message_mapping.
    2. Jika tidak Reply, ambil confess terbaru untuk penerima_chat_id tersebut.
    3. Fallback berdasarkan username penerima jika penerima_chat_id belum tersimpan.
    """
    async with db_lock:
        def _op() -> Optional[dict]:
            with closing(sqlite3.connect(DB_PATH)) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()

                if reply_to_msg_id:
                    cur.execute(
                        """
                        SELECT c.*
                        FROM message_mapping m
                        JOIN confess c ON c.confess_id = m.confess_id
                        WHERE m.side = 'userbot' AND m.chat_id = ? AND m.message_id = ?
                        LIMIT 1
                        """,
                        (penerima_chat_id, reply_to_msg_id),
                    )
                    row = cur.fetchone()
                    if row:
                        return dict(row)

                cur.execute(
                    """
                    SELECT * FROM confess
                    WHERE penerima_chat_id = ?
                    ORDER BY updated_at DESC, confess_id DESC
                    LIMIT 1
                    """,
                    (penerima_chat_id,),
                )
                row = cur.fetchone()
                if row:
                    return dict(row)

                if penerima_username:
                    uname = penerima_username.lstrip("@").lower()
                    cur.execute(
                        """
                        SELECT * FROM confess
                        WHERE LOWER(penerima_username) = ?
                        ORDER BY updated_at DESC, confess_id DESC
                        LIMIT 1
                        """,
                        (uname,),
                    )
                    row = cur.fetchone()
                    if row:
                        # Lengkapi penerima_chat_id agar lookup berikutnya lebih cepat
                        conn.execute(
                            "UPDATE confess SET penerima_chat_id = ? WHERE confess_id = ?",
                            (penerima_chat_id, row["confess_id"]),
                        )
                        conn.commit()
                        hasil = dict(row)
                        hasil["penerima_chat_id"] = penerima_chat_id
                        return hasil

                return None

        return await asyncio.to_thread(_op)


async def cari_confess_untuk_pengirim(
    pengirim_chat_id: int,
    reply_to_msg_id: Optional[int] = None,
) -> Optional[dict]:
    """
    Mencari data confess berdasarkan pengirim yang membalas lewat Bot.
    Mendukung Reply ke pesan spesifik atau langsung ketik balasan untuk confess terbaru.
    """
    async with db_lock:
        def _op() -> Optional[dict]:
            with closing(sqlite3.connect(DB_PATH)) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()

                if reply_to_msg_id:
                    cur.execute(
                        """
                        SELECT c.*
                        FROM message_mapping m
                        JOIN confess c ON c.confess_id = m.confess_id
                        WHERE m.side = 'bot' AND m.chat_id = ? AND m.message_id = ?
                        LIMIT 1
                        """,
                        (pengirim_chat_id, reply_to_msg_id),
                    )
                    row = cur.fetchone()
                    if row:
                        return dict(row)

                cur.execute(
                    """
                    SELECT * FROM confess
                    WHERE pengirim_chat_id = ?
                    ORDER BY updated_at DESC, confess_id DESC
                    LIMIT 1
                    """,
                    (pengirim_chat_id,),
                )
                row = cur.fetchone()
                return dict(row) if row else None

        return await asyncio.to_thread(_op)


# ==============================================================================
# BAGIAN 2: UTILITAS VALIDASI USERNAME
# ==============================================================================

def bersihkan_username(teks: str) -> Optional[str]:
    """
    Membersihkan input username (menghapus '@', URL t.me/, dan spasi) lalu
    memvalidasi format username Telegram (5-32 karakter huruf/angka/underscore).
    """
    kandidat = teks.strip()
    kandidat = re.sub(r"^https?://(www\.)?(t\.me|telegram\.me)/", "", kandidat, flags=re.IGNORECASE)
    kandidat = kandidat.lstrip("@").strip()

    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,31}", kandidat):
        return kandidat
    return None


# ==============================================================================
# BAGIAN 3: HANDLER BOT TELEGRAM (python-telegram-bot)
# ==============================================================================

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handler perintah /start."""
    if not update.message:
        return ConversationHandler.END
    context.user_data.clear()
    await update.message.reply_text(PESAN_START)
    return ConversationHandler.END


async def cmd_confess(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Memulai alur /confess step-by-step dari langkah pertama."""
    if not update.message:
        return ConversationHandler.END
    context.user_data.clear()
    await update.message.reply_text(PESAN_TANYA_NAMA)
    return TANYA_NAMA


async def terima_nama(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Menerima nama pengirim, cek filter kata kasar, lalu lanjut tanya username."""
    if not update.message or not update.message.text:
        return TANYA_NAMA

    nama = update.message.text.strip()
    if cek_pesan_kasar(nama):
        await update.message.reply_text(get_pesan_peringatan())
        return TANYA_NAMA

    context.user_data["nama_pengirim"] = nama
    await update.message.reply_text(PESAN_TANYA_USERNAME)
    return TANYA_USERNAME


async def terima_username(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Menerima username penerima, cek filter kata kasar & validasi format."""
    if not update.message or not update.message.text:
        return TANYA_USERNAME

    teks_username = update.message.text.strip()
    if cek_pesan_kasar(teks_username):
        await update.message.reply_text(get_pesan_peringatan())
        return TANYA_USERNAME

    username_bersih = bersihkan_username(teks_username)
    if not username_bersih:
        await update.message.reply_text(
            "username penerima tidak valid ya. masukkan username Telegram yang benar (contoh: @username)"
        )
        return TANYA_USERNAME

    context.user_data["username_penerima"] = username_bersih
    await update.message.reply_text(PESAN_TANYA_ISI)
    return TANYA_PESAN


async def terima_pesan(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Menerima isi pesan confess, cek filter kata kasar, lalu tampilkan konfirmasi."""
    if not update.message or not update.message.text:
        return TANYA_PESAN

    isi_pesan = update.message.text.strip()
    if cek_pesan_kasar(isi_pesan):
        await update.message.reply_text(get_pesan_peringatan())
        return TANYA_PESAN

    context.user_data["isi_confess"] = isi_pesan

    nama = context.user_data.get("nama_pengirim", "Anonim")
    username = context.user_data.get("username_penerima", "")

    teks_konfirmasi = (
        f"pengirim: {nama}\n"
        f"penerima: @{username}\n"
        f"isi pesan confess: {isi_pesan}\n\n"
        "apakah sudah benar? kalo sudah silahkan klik /done"
    )
    await update.message.reply_text(teks_konfirmasi)
    return KONFIRMASI


async def cmd_done(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Saat user klik /done:
    1. Perintahkan Userbot Pyrogram mengirim DM ke penerima.
    2. Simpan mapping ke SQLite (confess.db).
    3. Beri konfirmasi ke pengirim melalui Bot.
    """
    if not update.message or not update.effective_chat:
        return ConversationHandler.END

    nama = context.user_data.get("nama_pengirim")
    username = context.user_data.get("username_penerima")
    isi = context.user_data.get("isi_confess")

    if not nama or not username or not isi:
        await update.message.reply_text("data confess tidak lengkap, silahkan mulai ulang dengan /confess")
        context.user_data.clear()
        return ConversationHandler.END

    # Ambil instance userbot Pyrogram yang disimpan di bot_data
    userbot: Optional[Client] = context.application.bot_data.get("userbot")
    if userbot is None or not userbot.is_connected:
        await update.message.reply_text(
            "maaf, akun userbot sedang tidak terhubung. coba beberapa saat lagi ya."
        )
        return KONFIRMASI

    pesan_dm = (
        "halo, ada pesan confess buat kamu ni\n\n"
        f"pengirim: {nama}\n"
        f"isi pesan confess: {isi}\n\n"
        "jika ingin membalas silahkan langsung ketik pesan balasan, "
        "nanti akan otomatis terkirim ke pengirim confess"
    )

    try:
        # Kirim DM langsung lewat Userbot Pyrogram ke @username penerima
        sent_msg = await userbot.send_message(chat_id=username, text=pesan_dm)
        penerima_chat_id = sent_msg.chat.id if sent_msg and sent_msg.chat else None

        # Simpan ke SQLite agar balasan dua arah bisa berjalan otomatis
        confess_id = await simpan_confess_baru(
            pengirim_chat_id=update.effective_chat.id,
            pengirim_nama=nama,
            penerima_username=username,
            penerima_chat_id=penerima_chat_id,
            isi_confess=isi,
        )

        if sent_msg and penerima_chat_id:
            await simpan_mapping_pesan(
                confess_id=confess_id,
                side="userbot",
                chat_id=penerima_chat_id,
                message_id=sent_msg.id,
            )

        await update.message.reply_text(
            f"confess kamu berhasil dikirim ke @{username}! "
            "kalau penerima membalas, pesan balasannya akan otomatis masuk ke sini ya."
        )
        context.user_data.clear()
        return ConversationHandler.END

    except (UsernameNotOccupied, UsernameInvalid):
        await update.message.reply_text(
            f"username @{username} tidak ditemukan di Telegram. "
            "pastikan username benar lalu klik /confess untuk mengulang."
        )
        context.user_data.clear()
        return ConversationHandler.END

    except UserPrivacyRestricted:
        await update.message.reply_text(
            f"maaf, @{username} membatasi privasi sehingga tidak bisa dikirimi pesan DM."
        )
        context.user_data.clear()
        return ConversationHandler.END

    except UserIsBlocked:
        await update.message.reply_text(
            f"maaf, pengiriman gagal karena penerima (@{username}) memblokir akun pengirim."
        )
        context.user_data.clear()
        return ConversationHandler.END

    except PeerFlood:
        await update.message.reply_text(
            "maaf, sistem sedang terkena batas pengiriman sementara dari Telegram. coba lagi nanti ya."
        )
        return KONFIRMASI

    except FloodWait as e:
        await update.message.reply_text(
            f"terlalu banyak permintaan, silahkan klik /done lagi dalam {e.value} detik."
        )
        return KONFIRMASI

    except RPCError as e:
        logger.error("Gagal mengirim DM via Userbot ke @%s: %s", username, e)
        await update.message.reply_text(
            "terjadi kendala saat mengirim pesan ke penerima. silahkan coba lagi nanti dengan /confess."
        )
        context.user_data.clear()
        return ConversationHandler.END


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Membatalkan proses pembuatan confess yang sedang berjalan."""
    context.user_data.clear()
    if update.message:
        await update.message.reply_text("pengiriman confess dibatalkan. klik /confess kalau mau mulai lagi.")
    return ConversationHandler.END


async def pengingat_konfirmasi(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Mengingatkan user agar menekan /done pada tahap konfirmasi."""
    if update.message:
        await update.message.reply_text(
            "kalau datanya sudah benar silahkan klik /done ya, atau klik /confess untuk ulang dari awal."
        )
    return KONFIRMASI


async def pesan_non_teks_confess(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Menolak input selain teks selama proses /confess."""
    if update.message:
        await update.message.reply_text("tolong kirim dalam bentuk pesan teks ya.")


async def handle_balasan_pengirim(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Menangani pesan teks biasa dari pengirim di Bot (di luar /confess)
    untuk diteruskan ke penerima melalui Userbot Pyrogram.
    """
    if not update.message or not update.message.text or not update.effective_chat:
        return

    pengirim_chat_id = update.effective_chat.id
    teks_balasan = update.message.text.strip()

    reply_to_id = (
        update.message.reply_to_message.message_id
        if update.message.reply_to_message
        else None
    )

    data_confess = await cari_confess_untuk_pengirim(
        pengirim_chat_id=pengirim_chat_id,
        reply_to_msg_id=reply_to_id,
    )

    if not data_confess:
        await update.message.reply_text(
            "kamu belum memiliki riwayat confess aktif. klik /confess untuk mengirim confess."
        )
        return

    # Cek filter kata kasar pada balasan pengirim
    if cek_pesan_kasar(teks_balasan):
        await update.message.reply_text(get_pesan_peringatan())
        return

    userbot: Optional[Client] = context.application.bot_data.get("userbot")
    if userbot is None or not userbot.is_connected:
        await update.message.reply_text("maaf, userbot sedang offline. coba lagi sebentar ya.")
        return

    target_chat = data_confess["penerima_chat_id"] or data_confess["penerima_username"]
    pesan_ke_penerima = f"Pengirim membalas: {teks_balasan}"

    try:
        sent_msg = await userbot.send_message(chat_id=target_chat, text=pesan_ke_penerima)
        if sent_msg and sent_msg.chat:
            await simpan_mapping_pesan(
                confess_id=data_confess["confess_id"],
                side="userbot",
                chat_id=sent_msg.chat.id,
                message_id=sent_msg.id,
            )
        await update.message.reply_text("balasan kamu sudah diteruskan ke penerima.")
    except RPCError as e:
        logger.error("Gagal meneruskan balasan pengirim ke %s: %s", target_chat, e)
        await update.message.reply_text(
            "maaf, balasan gagal dikirim ke penerima saat ini."
        )


# ==============================================================================
# BAGIAN 4: HANDLER USERBOT PYROGRAM (MENERIMA BALASAN DARI PENERIMA)
# ==============================================================================

def daftarkan_handler_userbot(userbot: Client, bot_app: Application) -> None:
    """
    Mendaftarkan handler pesan masuk DM pada akun Userbot Pyrogram.
    Balasan dari penerima diteruskan ke pengirim melalui Bot Telegram.
    """

    @userbot.on_message(pyro_filters.private & ~pyro_filters.me)
    async def on_userbot_dm(client: Client, message: PyroMessage) -> None:
        # Abaikan pesan dari bot resmi Telegram atau akun layanan sistem
        if message.from_user and (message.from_user.is_bot or message.chat.id == 777000):
            return

        penerima_chat_id = message.chat.id
        penerima_username = message.from_user.username if message.from_user else None
        reply_to_id = message.reply_to_message_id

        # Cari apakah pengirim DM ini memang penerima confess di database
        data_confess = await cari_confess_untuk_penerima(
            penerima_chat_id=penerima_chat_id,
            penerima_username=penerima_username,
            reply_to_msg_id=reply_to_id,
        )

        # Jika bukan penerima confess (misal chat pribadi biasa di akun Telegram asli), abaikan
        if not data_confess:
            return

        # Ambil isi teks pesan (atau caption jika mengirim media dengan teks)
        teks_balasan = (message.text or message.caption or "").strip()
        if not teks_balasan:
            await message.reply_text("maaf, saat ini balasan confess hanya mendukung pesan teks ya.")
            return

        # Cek filter kata kasar / jorok / menyakiti hati
        if cek_pesan_kasar(teks_balasan):
            await message.reply_text(get_pesan_peringatan())
            return

        # Teruskan ke pengirim lewat Bot resmi
        pengirim_chat_id = data_confess["pengirim_chat_id"]
        pesan_untuk_pengirim = f"Penerima membalas confess kamu: {teks_balasan}"

        try:
            bot_msg = await bot_app.bot.send_message(
                chat_id=pengirim_chat_id,
                text=pesan_untuk_pengirim,
            )
            await simpan_mapping_pesan(
                confess_id=data_confess["confess_id"],
                side="bot",
                chat_id=pengirim_chat_id,
                message_id=bot_msg.message_id,
            )
            logger.info(
                "Balasan penerima (confess_id=%s) diteruskan ke pengirim %s",
                data_confess["confess_id"],
                pengirim_chat_id,
            )
        except Exception as e:
            logger.error(
                "Gagal meneruskan balasan penerima ke pengirim %s via Bot: %s",
                pengirim_chat_id,
                e,
            )


# ==============================================================================
# BAGIAN 5: SERVER HEALTHCHECK RINGAN (OPSIONAL UNTUK KOYEB / RAILWAY WEB SERVICE)
# ==============================================================================

async def mulai_healthcheck_server() -> Optional[asyncio.AbstractServer]:
    """
    Jika platform cloud (Koyeb/Railway/Replit) menyuntikkan env var PORT,
    jalankan server TCP/HTTP mini agar platform tidak menganggap aplikasi mati.
    """
    port_str = os.getenv("PORT")
    if not port_str:
        return None

    try:
        port = int(port_str)
    except ValueError:
        return None

    async def handle_http(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await reader.read(1024)
            body = b"RUANG CONFESS aktif"
            response = (
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Type: text/plain; charset=utf-8\r\n"
                + f"Content-Length: {len(body)}\r\n".encode("ascii")
                + b"Connection: close\r\n\r\n"
                + body
            )
            writer.write(response)
            await writer.drain()
        except Exception:
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(handle_http, host="0.0.0.0", port=port)
    logger.info("Server healthcheck HTTP aktif di port %s", port)
    return server


# ==============================================================================
# BAGIAN 6: GENERATOR SESSION STRING & ENTRYPOINT UTAMA ASYNCIO
# ==============================================================================

async def buat_session_string() -> None:
    """Mode helper interaktif untuk membuat PYROGRAM_SESSION_STRING."""
    api_id_str = os.getenv("API_ID") or input("Masukkan API_ID: ").strip()
    api_hash = os.getenv("API_HASH") or input("Masukkan API_HASH: ").strip()

    async with Client(
        name="temp_session_generator",
        api_id=int(api_id_str),
        api_hash=api_hash,
        in_memory=True,
    ) as app:
        session_str = await app.export_session_string()
        print("\n=== BERHASIL! SALIN SESSION STRING DI BAWAH INI ===")
        print(session_str)
        print("===================================================")
        print("Simpan nilai di atas ke environment variable PYROGRAM_SESSION_STRING.")


async def jalankan_aplikasi() -> None:
    """Menjalankan Bot (python-telegram-bot) dan Userbot (Pyrogram) bersamaan."""
    bot_token = os.getenv("BOT_TOKEN")
    api_id_str = os.getenv("API_ID")
    api_hash = os.getenv("API_HASH")
    session_string = os.getenv("PYROGRAM_SESSION_STRING", "").strip()
    session_name = os.getenv("PYROGRAM_SESSION_NAME", "ruang_confess_userbot").strip()

    if not bot_token or not api_id_str or not api_hash:
        raise RuntimeError(
            "Environment variable BOT_TOKEN, API_ID, dan API_HASH wajib diisi!"
        )

    api_id = int(api_id_str)

    # 1. Siapkan database SQLite lokal
    inisialisasi_db()

    # 2. Bangun aplikasi Bot (python-telegram-bot)
    bot_app = Application.builder().token(bot_token).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("confess", cmd_confess)],
        states={
            TANYA_NAMA: [
                MessageHandler(ptb_filters.TEXT & ~ptb_filters.COMMAND, terima_nama),
                MessageHandler(~ptb_filters.COMMAND, pesan_non_teks_confess),
            ],
            TANYA_USERNAME: [
                MessageHandler(ptb_filters.TEXT & ~ptb_filters.COMMAND, terima_username),
                MessageHandler(~ptb_filters.COMMAND, pesan_non_teks_confess),
            ],
            TANYA_PESAN: [
                MessageHandler(ptb_filters.TEXT & ~ptb_filters.COMMAND, terima_pesan),
                MessageHandler(~ptb_filters.COMMAND, pesan_non_teks_confess),
            ],
            KONFIRMASI: [
                CommandHandler("done", cmd_done),
                MessageHandler(ptb_filters.TEXT & ~ptb_filters.COMMAND, pengingat_konfirmasi),
            ],
        },
        fallbacks=[
            CommandHandler("start", cmd_start),
            CommandHandler("confess", cmd_confess),
            CommandHandler("cancel", cmd_cancel),
        ],
        allow_reentry=True,
    )

    bot_app.add_handler(CommandHandler("start", cmd_start))
    bot_app.add_handler(conv_handler)
    # Handler balasan pengirim harus ditaruh SETELAH ConversationHandler
    bot_app.add_handler(
        MessageHandler(ptb_filters.TEXT & ~ptb_filters.COMMAND, handle_balasan_pengirim)
    )

    # 3. Bangun Userbot (Pyrogram) di dalam event loop asyncio yang sudah aktif
    if session_string:
        logger.info("Menggunakan PYROGRAM_SESSION_STRING untuk login Userbot.")
        userbot = Client(
            name=session_name,
            api_id=api_id,
            api_hash=api_hash,
            session_string=session_string,
            in_memory=True,
        )
    else:
        logger.info("Menggunakan file session lokal '%s.session' untuk Userbot.", session_name)
        userbot = Client(
            name=session_name,
            api_id=api_id,
            api_hash=api_hash,
        )

    # Simpan referensi userbot agar bisa diakses oleh handler Bot
    bot_app.bot_data["userbot"] = userbot
    daftarkan_handler_userbot(userbot, bot_app)

    # 4. Jalankan Bot, Userbot, dan healthcheck server secara bersamaan
    health_server = await mulai_healthcheck_server()

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            # Windows tidak selalu mendukung add_signal_handler
            pass

    logger.info("Menyalakan Bot RUANG CONFESS dan Userbot Pyrogram...")
    await bot_app.initialize()
    await bot_app.start()
    if bot_app.updater is None:
        raise RuntimeError("Updater python-telegram-bot gagal diinisialisasi.")
    await bot_app.updater.start_polling(drop_pending_updates=True)

    await userbot.start()
    me_userbot = await userbot.get_me()
    me_bot = await bot_app.bot.get_me()
    logger.info(
        "Berhasil berjalan bersamaan! Bot: @%s | Userbot: %s (@%s)",
        me_bot.username,
        me_userbot.first_name,
        me_userbot.username or "-",
    )

    try:
        await stop_event.wait()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        logger.info("Menghentikan Bot dan Userbot dengan aman...")
        if health_server:
            health_server.close()
            await health_server.wait_closed()
        if userbot.is_connected:
            await userbot.stop()
        if bot_app.updater and bot_app.updater.running:
            await bot_app.updater.stop()
        await bot_app.stop()
        await bot_app.shutdown()
        logger.info("RUANG CONFESS berhenti.")


if __name__ == "__main__":
    if "--session" in sys.argv:
        asyncio.run(buat_session_string())
    else:
        try:
            asyncio.run(jalankan_aplikasi())
        except KeyboardInterrupt:
            pass
