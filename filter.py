"""
filter.py
Modul penyaring kata kasar, jorok, dan kalimat yang menghina/menyakiti hati
dalam Bahasa Indonesia untuk bot RUANG CONFESS.
"""

import re
import unicodedata

# Pesan balasan wajib jika terdeteksi kata kasar / jorok / menyakiti hati
PESAN_FILTER = "maaf pesan tidak boleh berisi kata kasar, jorok atau yang menyakiti hati"

# Daftar kata kasar, umpatan, jorok, dan penghinaan umum dalam Bahasa Indonesia
# (serta beberapa variasi ejaan slang/singkatan yang sering dipakai untuk menghina)
KATA_TERLARANG: set[str] = {
    # Umpatan & kata kasar umum
    "anjing", "anjir", "anjay", "anjrit", "anj", "ajg", "anjg",
    "babi", "babik", "bangsat", "bgst", "bgsd", "bangke", "bangkek",
    "bajingan", "bjingan", "brengsek", "berengsek", "kampret", "keparat",
    "sialan", "sial", "bedebah", "jahanam", "laknat", "biadab", "kurang ajar",
    "setan", "iblis", "dajjal", "kafir", "haram jadah", "haramjadah",
    "asu", "asw", "cok", "jancok", "jancuk", "jangkrik", "dancok", "diancok",
    "cuk", "ck", "matamu", "ndasmu", "pala bapak kau", "bapak kau", "mak kau",

    # Kata merendahkan kecerdasan / fisik / penghinaan pribadi
    "bodoh", "bego", "goblok", "gblk", "goblog", "tolol", "tll", "bloon",
    "oon", "dungu", "idiot", "gila", "sinting", "sarap", "stres", "stress",
    "cacat", "autis", "banci", "bencong", "wadam", "homo", "lesbi",
    "jelek", "burik", "burek", "buluk", "dekil", "bau", "gendut", "buntal",
    "cebol", "kerempeng", "miskin", "melarat", "gembel", "sampah", "pecundang",
    "pengecut", "cupu", "norak", "kampungan", "alay", "bocil", "jamet",
    "munafik", "penipu", "pengkhianat", "pelakor", "pebinor", "jablay",
    "murahan", "gampangan", "sok cantik", "sok ganteng", "sok suci",

    # Kata jorok / seksual vulgar / alat kelamin
    "kontol", "kntl", "kntol", "memek", "mmk", "jembut", "jmbt",
    "peju", "coli", "colmek", "ngocok", "ngewe", "ngentot", "ngentod",
    "entot", "kentot", "ewe", "bokep", "porno", "mesum", "cabul",
    "sange", "sangean", "horny", "tetek", "toket", "tt", "pantat", "bokong",
    "peler", "pler", "titit", "tytyd", "itil", "klitoris", "vagina", "penis",
    "kondom", "pelacur", "lonte", "lonthe", "psk", "lacur", "sundal",
    "bispak", "gigolo", "open bo", "openbo", "mucikari", "perkosa", "pemerkosa",
    "berak", "tai", "taik", "tahi", "taek", "kencing", "pesing", "muntah",

    # Singkatan kasar bahasa Indonesia & Inggris yang sering dipakai di chat
    "kys", "stfu", "fuck", "fucking", "fucker", "fck", "fuk",
    "shit", "bullshit", "bitch", "btch", "asshole", "dick", "cock",
    "pussy", "slut", "whore", "bastard", "cunt", "motherfucker", "mofo",
    "wtf", "kntl", "mmk", "bgst", "anjg", "gblk", "tolol", "puki", "pukimak",
    "kimak", "pantek", "panteq", "patek", "pepek", "ppk", "tempik",
    "turuk", "kirek", "kirik", "asu", "bajingan", "nggateli", "gateli",
    "mbokne", "raimu", "cangkem", "bacot", "bacod", "bcot", "nyocot",
    "cocot", "lambe", "cibai", "cbai", "kanina", "lanjiao", "sohai",
}

# Frasa yang menyakiti hati / mengancam / merundung (bullying)
FRASA_MENYAKITI: tuple[str, ...] = (
    "mati aja",
    "bunuh diri",
    "mending mati",
    "gak guna",
    "ga guna",
    "tidak berguna",
    "nyusahin",
    "beban hidup",
    "beban keluarga",
    "gak pantes",
    "ga pantes",
    "tidak pantas hidup",
    "muka kayak",
    "muka lo",
    "muka lu",
    "jijik banget",
    "jijik sama",
    "benci banget sama lo",
    "benci banget sama lu",
    "najis banget",
    "najis lu",
    "najis lo",
    "keluar dari hidup",
    "kenapa sih lo lahir",
    "kenapa lu lahir",
    "anak haram",
    "dasar sampah",
    "orang gak tau diri",
    "orang ga tau diri",
    "tidak tahu diri",
    "muka pas pasan",
    "bau badan",
    "bau ketek",
    "mati lu",
    "mati lo",
    "anjing lu",
    "anjing lo",
    "babi lu",
    "babi lo",
    "goblok lu",
    "goblok lo",
    "tolol lu",
    "tolol lo",
    "bego lu",
    "bego lo",
)

# Peta substitusi angka/simbol (leet speak) yang sering dipakai untuk mengakali filter
LEET_MAP = str.maketrans({
    "0": "o",
    "1": "i",
    "3": "e",
    "4": "a",
    "5": "s",
    "6": "g",
    "7": "t",
    "8": "b",
    "9": "g",
    "@": "a",
    "$": "s",
    "!": "i",
})


def _normalisasi_dasar(teks: str) -> str:
    """Mengubah teks menjadi huruf kecil tanpa aksen dan merapikan spasi."""
    teks = unicodedata.normalize("NFKD", teks)
    teks = "".join(ch for ch in teks if not unicodedata.combining(ch))
    teks = teks.lower()
    # Ganti tanda baca dengan spasi agar kata tetap terpisah
    teks_bersih = re.sub(r"[^a-z0-9\s]", " ", teks)
    return re.sub(r"\s+", " ", teks_bersih).strip()


def _normalisasi_leet(teks: str) -> str:
    """Mengubah variasi angka/simbol leet menjadi huruf normal."""
    teks = unicodedata.normalize("NFKD", teks)
    teks = "".join(ch for ch in teks if not unicodedata.combining(ch))
    teks = teks.lower().translate(LEET_MAP)
    teks_bersih = re.sub(r"[^a-z\s]", " ", teks)
    return re.sub(r"\s+", " ", teks_bersih).strip()


def _gabung_huruf_terpisah(teks: str) -> str:
    """
    Menangani upaya mengakali filter dengan menyisipkan titik/spasi/simbol
    di setiap huruf, misalnya: 'a.n.j.i.n.g' atau 'k o n t o l'.
    """
    teks_leet = _normalisasi_leet(teks)
    # Gabungkan urutan huruf tunggal yang dipisah spasi (minimal 3 huruf tunggal berturut-turut)
    pola_terpisah = re.compile(r"(?:\b[a-z]\b\s+){2,}\b[a-z]\b")
    return pola_terpisah.sub(lambda m: m.group(0).replace(" ", ""), teks_leet)


def _susutkan_huruf_ganda(kata: str) -> str:
    """Menyusutkan huruf berulang seperti 'anjiiinggg' -> 'anjing'."""
    return re.sub(r"(.)\1{2,}", r"\1", kata)


def cek_pesan_kasar(teks: str) -> bool:
    """
    Memeriksa apakah teks mengandung kata kasar, jorok, atau yang menyakiti hati.

    Mengembalikan:
        True  -> jika teks terdeteksi melanggar aturan (kasar/jorok/menyakiti hati).
        False -> jika teks aman/bersih.
    """
    if not teks or not teks.strip():
        return False

    kandidat_teks = [
        _normalisasi_dasar(teks),
        _normalisasi_leet(teks),
        _gabung_huruf_terpisah(teks),
    ]

    for versi in kandidat_teks:
        if not versi:
            continue

        # 1. Cek frasa yang menyakiti hati / merundung
        for frasa in FRASA_MENYAKITI:
            if re.search(rf"\b{re.escape(frasa)}\b", versi):
                return True

        # 2. Cek kata per kata (beserta bentuk pengulangan huruf seperti 'gobloook')
        daftar_kata = versi.split()
        for kata in daftar_kata:
            if kata in KATA_TERLARANG:
                return True
            kata_susut = _susutkan_huruf_ganda(kata)
            if kata_susut in KATA_TERLARANG:
                return True
            # Tangani variasi 2 huruf berulang yang umum, misal 'anjiing' -> 'anjing'
            kata_tunggal = re.sub(r"(.)\1+", r"\1", kata)
            if kata_tunggal in KATA_TERLARANG and len(kata_tunggal) >= 3:
                return True

        # 3. Cek kata terlarang yang terdiri dari dua kata (misal 'open bo', 'kurang ajar')
        for entri in KATA_TERLARANG:
            if " " in entri and re.search(rf"\b{re.escape(entri)}\b", versi):
                return True

    return False


def get_pesan_peringatan() -> str:
    """Mengembalikan pesan peringatan standar sesuai aturan bot RUANG CONFESS."""
    return PESAN_FILTER
