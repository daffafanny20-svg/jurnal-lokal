# JurnalKu Lokal

Sistem penyusunan **Artikel Jurnal Ilmiah dari 0** yang berjalan **100% lokal** di komputer Anda, tanpa login, tanpa database cloud, dan memakai **API Key & Model pilihan Anda sendiri (BYOK)**.

## Fitur Utama
1. **Penulisan Jurnal dari 0 (Format IMRaD)** — Pembuatan proyek jurnal baru, perumusan masalah otomatis/kustom, penyusunan kerangka (outline), penulisan bab per bab, audit AI Judge, humanizer, dan ekspor ke Microsoft Word (`.docx`).
2. **Pencarian Sumber di Dalam Alur Jurnal** — Mencari referensi ilmiah (Crossref, OpenAlex, DOAJ, CORE, dan sumber relevan lainnya) langsung di tahap referensi proyek jurnal.
3. **Pembacaan Template Jurnal `.docx` Otomatis** — Unggah contoh template `.docx` jurnal tujuan; sistem otomatis mengekstrak ukuran kertas, margin, font, spasi, serta menganalisis struktur & gaya sitasi memakai API Anda.
4. **Pengaturan API Pribadi (BYOK)** — Klik tombol **Pengaturan API** di pojok kanan atas untuk memilih preset (OpenAI, OpenRouter, Gemini, Groq, DeepSeek, 9Router Lokal, Ollama Lokal, LM Studio, atau Custom), mengisi Base URL, API Key, dan Model, lalu uji dengan **Tes Koneksi API**.
5. **Integrasi Zotero Web (Footnote & Bibliography Editable)** — Klik tombol **Zotero** di header atas untuk menghubungkan akun Zotero Web Anda (1-klik buat API Key atau OAuth). Referensi disinkronkan ke Zotero Web dan file `.docx` hasil ekspor otomatis berisi field Zotero asli (`ADDIN ZOTERO_ITEM` & `ADDIN ZOTERO_BIBL`). Untuk mengedit sitasi di Microsoft Word lewat tombol *Add/Edit Citation*, pastikan **Zotero Desktop** terpasang dan login ke akun Zotero yang sama.

## Cara Clone & Jalankan

### Windows (1-Klik)
1. Clone atau unduh repositori ini, lalu masuk ke foldernya.
2. Klik ganda **`Jalankan_Jurnal_Lokal.bat`**.
   - Pada pemakaian pertama, script otomatis membuat `.venv` dan menginstal dependensi dari `requirements.txt` (via `setup_windows.bat`).
   - Setelah siap, server `uvicorn` berjalan di `http://127.0.0.1:8081` dan browser akan terbuka otomatis.
3. Di browser, klik **Pengaturan API**, masukkan API Key + Model Anda, klik **Tes Koneksi API**, lalu **Simpan Pengaturan**.

> Catatan: Anda juga bisa menjalankan **`setup_windows.bat`** secara manual terlebih dahulu jika ingin menyiapkan `.venv` sebelum menjalankan aplikasi.

### Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.app.main:app --host 127.0.0.1 --port 8081
```
Lalu buka `http://127.0.0.1:8081` di browser.

## Keamanan & Privasi
- Saat Anda menyimpan di menu **Pengaturan API**, API Key dan pilihan model (**Write**, **Humanize**, **Judge**) otomatis ditulis ke file `.env` lokal dan langsung aktif tanpa restart server.
- File sensitif (`.env`, `local_api_settings.json`, `*.db`, `exports/`, `backend/data/`) sudah otomatis diabaikan oleh `.gitignore` sehingga API Key dan database lokal Anda tidak ikut ter-commit ke repositori.
