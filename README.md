# JurnalKu Lokal

Aplikasi desktop & web lokal untuk penyusunan **Artikel Jurnal Ilmiah dari 0** yang berjalan **100% lokal** di komputer Anda, tanpa login, tanpa database cloud, dan memakai **API Key & Model pilihan Anda sendiri (BYOK)**.

## Fitur Utama
1. **Penulisan Jurnal dari 0 (Format IMRaD)** — Pembuatan proyek jurnal baru, perumusan masalah otomatis/kustom, penyusunan kerangka (outline), penulisan bab per bab, audit AI Judge, humanizer, dan ekspor ke Microsoft Word (`.docx`).
2. **Pencarian Sumber di Dalam Alur Jurnal** — Mencari referensi ilmiah (Crossref, OpenAlex, DOAJ, CORE, dan sumber relevan lainnya) langsung di tahap referensi proyek jurnal.
3. **Pembacaan Template Jurnal `.docx` Otomatis** — Unggah contoh template `.docx` jurnal tujuan; sistem otomatis mengekstrak ukuran kertas, margin, font, spasi, serta menganalisis struktur & gaya sitasi memakai API Anda.
4. **Pengaturan API Pribadi (BYOK)** — Klik tombol **Pengaturan API** di pojok kanan atas untuk memilih preset (OpenAI, OpenRouter, Gemini, Groq, DeepSeek, 9Router Lokal, Ollama Lokal, LM Studio, atau Custom), mengisi Base URL, API Key, serta pengkhususan model (**Write**, **Humanize**, **Judge**, dan **Search**), lalu uji dengan **Tes Koneksi API**.
5. **Integrasi Zotero Web (Footnote & Bibliography Editable)** — Klik tombol **Zotero** di header atas untuk menghubungkan akun Zotero Web Anda (1-klik buat API Key atau OAuth). Referensi disinkronkan ke Zotero Web dan file `.docx` hasil ekspor otomatis berisi field Zotero asli (`ADDIN ZOTERO_ITEM` & `ADDIN ZOTERO_BIBL`). Untuk mengedit sitasi di Microsoft Word lewat tombol *Add/Edit Citation*, pastikan **Zotero Desktop** terpasang dan login ke akun Zotero yang sama.

---

## Cara Instalasi Langsung (Windows Installer — Tanpa Instal Python)

Cara termudah untuk pengguna Windows tanpa perlu menginstal Python atau membuka terminal:

1. Unduh file **`Setup_JurnalKuLokal_v1.0.exe`** dari halaman **Releases** di repositori GitHub ini.
2. Klik ganda **`Setup_JurnalKuLokal_v1.0.exe`**.
   - Jika muncul peringatan Windows SmartScreen (*"Windows protected your PC"*), klik **More info** → **Run anyway**.
3. Ikuti proses instalasi (**Next → Install**). Tidak memerlukan hak Administrator (terpasang otomatis di `%LOCALAPPDATA%\JurnalKuLokal` lengkap dengan shortcut Desktop & Start Menu).
4. Klik ikon **JurnalKu Lokal** di Desktop — aplikasi langsung terbuka sebagai **jendela desktop native** (tanpa terminal hitam dan tanpa membuka tab browser).
5. Di dalam aplikasi, klik **Pengaturan API** untuk memasukkan API Key + Model pilihan Anda (dan klik **Zotero** jika ingin mengaktifkan sinkronisasi Zotero Web).

---

## Cara Clone & Jalankan dari Source (Developer)

### Windows (1-Klik)
1. Clone atau unduh repositori ini, lalu masuk ke foldernya.
2. Klik ganda **`Jalankan_Jurnal_Lokal.bat`** (otomatis membuat `.venv`, menginstal `requirements.txt`, menjalankan `uvicorn` di `http://127.0.0.1:8081`, dan membuka browser).

### Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.app.main:app --host 127.0.0.1 --port 8081
```
Lalu buka `http://127.0.0.1:8081` di browser.

### Cara Build Ulang Installer `.exe` (Opsional)
1. Pastikan **Inno Setup 6/7** sudah terinstal (untuk membuat installer 1-file).
2. Klik ganda **`build_exe.bat`** untuk membangun ulang `dist\JurnalKuLokal\JurnalKuLokal.exe` (via PyInstaller) dan meng-compile `output_installer\Setup_JurnalKuLokal_v1.0.exe`.

---

## Keamanan & Privasi
- Saat Anda menyimpan di menu **Pengaturan API** atau **Zotero**, konfigurasi otomatis ditulis ke file `.env` lokal dan langsung aktif tanpa restart server.
- File sensitif dan hasil build (`.env`, `local_api_settings.json`, `*.db`, `exports/`, `backend/data/`, `build/`, `dist/`, `output_installer/`) sudah otomatis diabaikan oleh `.gitignore` sehingga tidak ikut ter-commit ke repositori.
