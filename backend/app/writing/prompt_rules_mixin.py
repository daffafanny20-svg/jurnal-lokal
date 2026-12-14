import re
from typing import List, Dict, Any, Optional

ANTI_AI_BURSTINESS_RULES = '''
ATURAN ANTI-DETEKSI AI (HIGH PERPLEXITY & EXTREME BURSTINESS):
- VARIASI RITME EKSTREM (BURSTINESS): Jangan pernah menulis 3 kalimat berturut-turut dengan panjang yang mirip. Campurkan kalimat analisis panjang (30?45 kata dengan anak kalimat) diikuti kalimat penegas pendek (5?9 kata) yang langsung menohok inti persoalan.
- HANCURKAN POLA TIGA SERANGKAI (RULE OF THREE): AI selalu mengelompokkan sifat atau faktor menjadi tiga (misal: "efektif, efisien, dan transparan" atau "aspek yuridis, sosiologis, dan filosofis"). Gunakan 1, 2, atau 4 rincian yang spesifik?jangan 3.
- HAPUS KATA SAMBUNG KLIS? DI AWAL PARAGRAF: Dilarang memulai paragraf dengan "Selain itu,", "Lebih lanjut,", "Di sisi lain,", "Oleh karena itu,", "Dengan demikian,", "Berdasarkan hal tersebut,", atau "Dalam konteks ini,". Langsung mulai paragraf dengan subjek hukum, norma pasal, fenomena empiris, atau argumen utama.
- TINGKATKAN PERPLEXITY DIKSI HUKUM: Hindari kata sifat umum bernuansa terjemahan AI ("krusial", "signifikan", "komprehensif", "holistik", "dinamika", "lanskap", "menyelami", "menggarisbawahi", "memainkan peran penting", "tidak dapat dipungkiri"). Ganti dengan terminologi hukum presisi (misal: "kekosongan norma", "pertanggungjawaban pidana", "kepastian hukum", "ratio legis", "asas legalitas").
- JAGA KEUTUHAN SITASI: Seluruh penanda footnote [^1], [^2], dst. wajib dipertahankan persis pada kalimat yang memuat kutipan/rujukannya tanpa mengubah nomor maupun letaknya.
- NOL KALIMAT TANYA RETORIS & NOL URL DOI DI BADAN TEKS: Dilarang menyisipkan kalimat tanya retoris ('Mungkinkah...?', 'Bukankah...?', 'Apakah...?', 'Mengapa...?') di dalam paragraf pembahasan/analisis (tanda '?' HANYA untuk daftar Rumusan Masalah Bab I), dan dilarang menuliskan URL DOI mentah di badan kalimat.
'''


def _align_tujuan_with_rumusan_masalah(md_text: str) -> str:
    """Pastikan Tujuan Penelitian (1.3 Skripsi maupun C. Makalah) selalu cerminan 1-ke-1 dari Rumusan Masalah asli."""
    if not md_text or "Rumusan Masalah" not in md_text:
        return md_text

    # Cocokkan baik format Skripsi (1.2 Rumusan Masalah) maupun Makalah (B. Rumusan Masalah)
    m_rm = re.search(
        r"((?:#+\s*)?(?:(\d+\.\d+\.?)|([A-Z]\.))\s*Rumusan Masalah\s*\n)(.*?)(?=\n(?:#+\s*)?(?:\d+\.\d+\.?|[A-Z]\.)\s+\S+|\Z)",
        md_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not m_rm:
        return md_text

    is_skripsi_num = bool(m_rm.group(2))
    rm_prefix = f"### {m_rm.group(2).rstrip('.')}" if is_skripsi_num else f"### {m_rm.group(3)}"
    if is_skripsi_num:
        parts = m_rm.group(2).rstrip(".").split(".")
        tujuan_prefix = f"### {parts[0]}.{int(parts[1]) + 1}" if len(parts) == 2 and parts[1].isdigit() else "### 1.3"
    else:
        tujuan_prefix = "### C."

    rm_body = m_rm.group(4).strip()
    rm_items = re.findall(r"(?m)^(\d+)\.\s*(.+)$", rm_body)
    if not rm_items:
        return md_text

    # Variasi kata kerja pembuka agar 100% fokus ke Rumusan Masalah asli namun tidak terdeteksi repetitif oleh ZeroGPT
    def question_to_objective(q_text: str, idx: int) -> str:
        clean = q_text.strip().rstrip("?").strip()
        bagaimana_verbs = [
            "Menganalisis ",
            "Mengkaji secara mendalam ",
            "Menelaah ",
            "Menguraikan ",
        ]
        apa_verbs = [
            "Mengidentifikasi ",
            "Menjelaskan ",
            "Memetakan ",
        ]
        patterns = [
            (r"^bagaimanakah\s+", bagaimana_verbs[idx % len(bagaimana_verbs)]),
            (r"^bagaimana\s+", bagaimana_verbs[idx % len(bagaimana_verbs)]),
            (r"^apa\s+saja\s+", apa_verbs[idx % len(apa_verbs)]),
            (r"^apakah\s+", "Mengetahui dan menguji "),
            (r"^apa\s+", apa_verbs[idx % len(apa_verbs)]),
            (r"^mengapa\s+", "Menelaah faktor penyebab "),
            (r"^sejauh\s+mana\s+", "Mengukur tingkat "),
        ]
        converted = clean
        matched = False
        for pat, repl in patterns:
            if re.match(pat, converted, flags=re.IGNORECASE):
                converted = re.sub(pat, repl, converted, count=1, flags=re.IGNORECASE)
                matched = True
                break
        if not matched:
            converted = (
                bagaimana_verbs[idx % len(bagaimana_verbs)] + converted[0].lower() + converted[1:]
                if len(converted) > 1
                else converted
            )
        return converted.rstrip(".") + "."

    clean_rm_block = f"{rm_prefix} Rumusan Masalah\n" + "\n".join(f"{num}. {q.strip()}" for num, q in rm_items)
    md_text = md_text[:m_rm.start()] + clean_rm_block + "\n" + md_text[m_rm.end():]

    tujuan_lines = [f"{num}. {question_to_objective(q, i)}" for i, (num, q) in enumerate(rm_items)]
    new_tujuan_block = f"{tujuan_prefix} Tujuan Penelitian\n" + "\n".join(tujuan_lines)

    tujuan_pat = r"(?:#+\s*)?(?:\d+\.\d+\.?|[A-Z]\.)\s*Tujuan Penelitian\s*\n.*?(?=\n(?:#+\s*)?(?:\d+\.\d+\.?|[A-Z]\.)\s+\S+|\Z)"
    if re.search(tujuan_pat, md_text, flags=re.IGNORECASE | re.DOTALL):
        md_text = re.sub(
            tujuan_pat,
            new_tujuan_block + "\n",
            md_text,
            count=1,
            flags=re.IGNORECASE | re.DOTALL,
        )
    else:
        m_rm2 = re.search(
            rf"{re.escape(rm_prefix)}\s+Rumusan Masalah\s*\n.*?(?=\n### |\Z)",
            md_text,
            flags=re.DOTALL,
        )
        if m_rm2:
            md_text = md_text[:m_rm2.end()] + "\n\n" + new_tujuan_block + "\n" + md_text[m_rm2.end():]

    return md_text



class PromptRulesMixin:
    @staticmethod
    def _build_doc_type_instruction(
        doc_type: str,
        outline_node_kind: str,
        section_title: str,
        research_type: str,
    ) -> str:
        dtype = (doc_type or "skripsi").lower().strip()
        title_lower = (section_title or "").lower()
        is_intro = outline_node_kind == "introduction" or "bab i " in title_lower or title_lower.strip() == "bab i" or "pendahuluan" in title_lower
        is_bab2 = outline_node_kind in ("literature_review", "discussion") or "bab ii" in title_lower

        bab2_human_synthesis_rules = """
ATURAN PENYUSUNAN BAB II (WAJIB PANJANG, MENDALAM & ALAMI):
1. **WAJIB MINIMAL 3 HINGGA 4 SUB-BAB (`2.1`, `2.2`, `2.3`, `2.4`) SELARAS RUMUSAN MASALAH:**
   - Turunkan minimal 3 sampai 4 sub-bab tematik dari variabel dan pertanyaan pada **Rumusan Masalah Bab I**. Jangan berhenti hanya di 2 sub-bab!
2. **KEDALAMAN TIAP SUB-BAB (WAJIB 4-5 PARAGRAF PANJANG PER SUB-BAB):**
   - Setiap sub-bab (`2.1`, `2.2`, `2.3`, dst.) **WAJIB** terdiri atas **minimal 4 hingga 5 paragraf penuh** (masing-masing paragraf 5-7 kalimat / 120-170 kata), sehingga total panjang Bab II mencapai **2.500 ? 3.500 kata**:
     * **Paragraf 1 (Pengantar Konseptual Mandiri ? TANPA footnote):** Uraikan latar konseptual, urgensi pembahasan, dan relevansinya terhadap Rumusan Masalah dengan kalimat penulis sendiri.
     * **Paragraf 2, 3, dan 4 (Eksplorasi Mendalam & Silang Sumber Acak ? DENGAN footnote & *et al.*):** Kupas tuntas aspek yuridis, teoretis, doktrinal, serta dinamika penerapannya dengan menyilangkan 2-3 sumber berbeda secara acak dalam tiap paragraf. Jangan merangkum satu sumber saja per paragraf.
     * **Paragraf 5 (Analisis Kritis & Kesimpulan Mandiri Penulis ? WAJIB TANPA footnote):** Tutup setiap sub-bab dengan 1 paragraf penuh (4-6 kalimat) berisi sintesis kritis, evaluasi perbandingan, dan penegasan posisi teoretis penulis sendiri. Bagian penutup tiap sub-bab ini **DILARANG KERAS** memakai footnote.
3. **FORMAT PENGULANGAN FOOTNOTE (*et al.* & *Ibid.*):**
   - Pengulangan setelah diselingi sumber lain WAJIB ditulis singkat: `Nama Penulis, *et al.*, hlm. XX.` (tanpa judul dan tanpa DOI).
"""

        # 1. KHUSUS MAKALAH (3 BAB - Subbab A., B., C. per bab; Rincian 1., 2., 3.; Sub-rincian a., b., c.)
        if dtype == "makalah":
            makalah_numbering_rule = """
ATURAN FORMAT PENOMORAN HIERARKI MAKALAH (WAJIB DIPATUHI):
- **Judul Sub-Bab:** WAJIB dimulai dari huruf kapital berurutan (`### A. ...`, `### B. ...`, `### C. ...`, dst.) dan **SELALU DI-RESET KEMBALI DARI `A.`** setiap memulai Bab baru. DILARANG memakai nomor angka seperti `1.1`, `2.1`, atau `3.1` pada judul sub-bab.
- **Penomoran Rincian di Dalam Sub-Bab (Tingkat 1):** Jika ada rincian/poin di dalam sub-bab (misalnya daftar rumusan masalah, tujuan, atau poin analisis), WAJIB gunakan angka biasa (`1.`, `2.`, `3.`, dst.).
- **Penomoran Sub-Rincian (Tingkat 2):** Jika di dalam poin angka (`1.`) terdapat rincian lagi di bawahnya, WAJIB gunakan huruf kecil (`a.`, `b.`, `c.`, dst.).
"""
            if is_intro:
                return f"""
INSTRUKSI KHUSUS MAKALAH ? BAB I PENDAHULUAN (WAJIB HANYA 3 SUB-BAB & MINIMAL 650-850 KATA):
{makalah_numbering_rule}
- Total panjang narasi Bab I Pendahuluan **WAJIB MINIMAL 650 KATA** (tidak boleh kurang dari 600 kata).
- Bab I Pendahuluan pada MAKALAH HANYA BOLEH berisi 3 sub-bab berikut secara berurutan:
  ### A. Latar Belakang (**WAJIB 5 hingga 6 paragraf panjang**, masing-masing 5-7 kalimat / 110-140 kata, yang menguraikan secara mendalam konteks normatif/teoretis, realitas empiris di lapangan, silang pandangan literatur dengan footnote, celah hukum/kajian, hingga urgensi penelitian)
  ### B. Rumusan Masalah (pertanyaan kajian bernomor `1.`, `2.`, dst. yang tajam dan terukur)
  ### C. Tujuan Penelitian (tujuan bernomor `1.`, `2.`, dst. yang menjawab rumusan masalah secara paralel)
- DILARANG KERAS menambahkan sub-bab Kegunaan/Manfaat Penelitian, Penegasan Istilah, maupun Sistematika Penulisan.
- Pastikan ketiga sub-bab (`A.` sampai `C.`) serta blok Catatan Kaki (Footnote) di bagian paling akhir tertulis tuntas.
"""
            if outline_node_kind == "conclusion" or "bab iii" in title_lower or "penutup" in title_lower:
                return f"""
INSTRUKSI KHUSUS MAKALAH ? BAB III PENUTUP (WAJIB MURNI TANPA FOOTNOTE):
{makalah_numbering_rule} ? Bab III Penutup pada MAKALAH dimulai kembali dari huruf `A.` dan berisi 2 sub-bab:
  ### A. Kesimpulan (sintesis jawaban ringkas dan tegas bernomor `1.`, `2.`, dst. atas setiap poin Rumusan Masalah)
  ### B. Saran (rekomendasi praktis dan akademis bernomor `1.`, `2.`, dst. yang relevan dengan hasil pembahasan)
- **ATURAN MUTLAK BAB PENUTUP:**
  1. **MURNI TANPA FOOTNOTE SAMA SEKALI:** DILARANG KERAS mencantumkan tanda sitasi `[^1]`, `[^2]`, nama kutipan baru, maupun blok `### Catatan Kaki (Footnote)` di akhir bab.
  2. **HANYA DARI DATA BAB II PEMBAHASAN:** Seluruh poin kesimpulan WAJIB ditarik murni dari temuan dan analisis di **BAB II PEMBAHASAN**. Jangan menambahkan teori atau fakta baru di luar Bab Pembahasan.
"""
            return f"""
INSTRUKSI KHUSUS MAKALAH ? BAB II PEMBAHASAN (WAJIB MINIMAL 2.600-3.500 KATA):
{makalah_numbering_rule}
1. **STRUKTUR BAB II MAKALAH (DIMULAI LANGSUNG DARI `A.` UNTUK RUMUSAN MASALAH):**
   - Bab II Pembahasan pada **Makalah** dimulai kembali dari huruf `A.` dan **HANYA BOLEH** berisi pembahasan atas setiap poin **Rumusan Masalah** dari Bab I secara berurutan:
     * **### A. [Tulis langsung pokok/kalimat Rumusan Masalah 1 dari Bab I, TANPA awalan '']**
     * **### B. [Tulis langsung pokok/kalimat Rumusan Masalah 2 dari Bab I, TANPA awalan '']**
     * (dan **### C.**, dst. hanya jika Rumusan Masalah pada Bab I berjumlah 3 pertanyaan atau lebih).
   - **DILARANG KERAS** membuat sub-bab pengantar terpisah seperti *"Pengertian Umum"*, *"Pengertian Umum Masalah yang Diangkat"*, *"Tinjauan Umum"*, atau *"Landasan Teori"* di luar pokok Rumusan Masalah.
2. **KEDALAMAN TIAP SUB-BAB (WAJIB 8-9 PARAGRAF PANJANG PER SUB-BAB):**
   - Karena Bab II langsung membedah Rumusan Masalah, setiap sub-bab (`A.`, `B.`, dst.) **WAJIB** terdiri atas **minimal 8 hingga 9 paragraf penuh** (masing-masing 6-8 kalimat / 140-180 kata), sehingga total isi Bab II menembus **2.600 ? 3.500 kata**:
     * **Paragraf 1 (Pengantar Konseptual & Relevansi Mandiri ? TANPA footnote):** Bangun pijakan konseptual serta urgensi pertanyaan rumusan masalah terkait dengan kalimat penulis sendiri.
     * **Paragraf 2 sampai 7 (Eksplorasi Mendalam & Silang Sumber Acak ? DENGAN footnote & *et al.*):** Kupas tuntas aspek yuridis, doktrinal, teoretis, maupun empiris yang menjawab rumusan masalah dengan menyilangkan 2-3 sumber berbeda secara acak dalam tiap paragraf. Jika memuat rincian gunakan format `1.`, `2.`, `3.` dan sub-rincian `a.`, `b.`, `c.`.
     * **Paragraf 8/9 (Analisis Kritis & Kesimpulan Mandiri Penulis ? WAJIB TANPA footnote):** Tutup setiap sub-bab dengan 1 paragraf penuh (5-7 kalimat) berisi sintesis kritis, evaluasi tajam, dan penegasan jawaban penulis sendiri. Bagian penutup ini **TIDAK BOLEH** diberi footnote sama sekali.
3. **FORMAT PENGULANGAN FOOTNOTE (*et al.* & *Ibid.*):**
   - Pengulangan setelah diselingi sumber lain WAJIB ditulis singkat: `Nama Penulis, *et al.*, hlm. XX.` (tanpa judul dan tanpa DOI).
"""

        # 2. KHUSUS JURNAL (TEMPLATE ARTIKEL ILMIAH BAKU — FOOTNOTE TETAP SAMA)
        if dtype == "jurnal":
            jurnal_style_rules = """
ATURAN GAYA BAHASA, STRUKTUR & FOOTNOTE ARTIKEL JURNAL (WAJIB DIPATUHI):
1. **Bahasa Akademik Formal & Objektif:** Gunakan bahasa Indonesia ilmiah yang lugas, kritis, dan objektif; hindari bahasa santai/slang atau klaim tanpa dasar.
2. **Kedalaman Artikel (Target Total 15-25 Halaman):** Uraikan tiap bagian secara mendalam, analitis, dan substantif (jangan menulis terlalu singkat). Setiap paragraf memiliki satu ide utama yang jelas (120-200 kata per paragraf).
3. **Format Heading Baku Template:** JANGAN memberi nomor angka (1., 2., 3.) atau label 'BAB I/II/III' pada judul bagian utama; gunakan heading baku template (`PENDAHULUAN`, `METODE`, `HASIL DAN PEMBAHASAN`, `SIMPULAN`).
4. **Aturan Footnote Tetap Sama:** Pertahankan aturan penulisan footnote akademik/hukum yang berlaku, silangkan sumber secara acak (jangan berurutan 1, 2, 3), gunakan `Nama Penulis, *et al.*, hlm. XX.` untuk pengulangan berselang dan `*Ibid.*, hlm. XX.` untuk pengulangan berurutan.
"""
            if outline_node_kind == "abstract" or "abstrak" in title_lower:
                return f"""
INSTRUKSI KHUSUS JURNAL ? BAGIAN ABSTRAK DAN ABSTRACT (DWIBAHASA):
- Tulis empat sub-bagian berikut secara berurutan dan persis nama heading-nya:
  ### ABSTRAK
  (Tulis **1 paragraf utuh dalam Bahasa Indonesia, MAKSIMAL 200 KATA** yang memuat secara ringkas dan padat: (1) tujuan utama dan batasan penelitian, (2) bahan dan metode yang dipakai, (3) ringkasan hasil/temuan kunci, dan (4) simpulan utama serta implikasinya. **WAJIB MANDIRI & 100% TANPA SITASI / TANPA FOOTNOTE**).
  **Kata Kunci:** (tuliskan **3 hingga 5 kata kunci** dalam Bahasa Indonesia, huruf kecil kecuali nama diri/singkatan, **diurutkan sesuai abjad / alfabet**, dipisahkan koma).

  ### ABSTRACT
  (Terjemahan akademik yang akurat dari ABSTRAK ke dalam **Bahasa Inggris, 1 paragraf utuh, MAKSIMAL 200 KATA**, memuat tujuan & batasan, metode, hasil utama, dan simpulan. **100% TANPA SITASI / TANPA FOOTNOTE**).
  **Keywords:** (tuliskan **3 hingga 5 kata kunci** dalam Bahasa Inggris, **diurutkan sesuai abjad / alfabet**, dipisahkan koma).
- **DILARANG KERAS** menambahkan tanda sitasi `[^1]` maupun blok `### Catatan Kaki (Footnote)` pada bagian ini.
"""
            if is_intro:
                return f"""
INSTRUKSI KHUSUS JURNAL ? PENDAHULUAN:
{jurnal_style_rules} ? Wajib menggunakan TEPAT dua sub-judul (Heading 2) berikut secara berurutan:
  ### Latar Belakang
  - Uraikan secara mendalam (5-7 paragraf analitis): konteks masalah yang diteliti, teori relevan yang melandasi kajian, pembahasan studi-studi sebelumnya, praktik terbaik dan tantangan di lapangan, lalu identifikasi dan paparkan secara tajam **kesenjangan penelitian (*research gap*)** yang menuntut kajian lebih lanjut.
  ### Rumusan Masalah, Pertanyaan Penelitian, atau Hipotesis
  - Paparkan secara tegas poin-poin pertanyaan penelitian / rumusan masalah (mengacu pada Rumusan Masalah proyek) atau hipotesis yang akan dijawab tuntas pada bagian Hasil dan Pembahasan.
"""
            if outline_node_kind == "methodology" or "metode" in title_lower or "metodologi" in title_lower:
                return f"""
INSTRUKSI KHUSUS JURNAL ? METODE:
{jurnal_style_rules} ? Uraikan bagian **METODE** secara jelas, sistematis, dan replikabel (3-5 paragraf utuh), mencakup:
  * Desain penelitian, pendekatan (yuridis-normatif, empiris, kualitatif, kuantitatif, atau campuran), dan metodologi yang digunakan.
  * Metode pengumpulan data / bahan hukum (misalnya studi literatur, wawancara, observasi, survei, studi kasus, atau telaah peraturan/putusan).
  * Detail subjek, objek, partisipan, responden, atau sumber bahan hukum primer dan sekunder yang dikaji.
  * Teknik analisis data yang digunakan untuk menjawab rumusan masalah hingga penarikan simpulan.
"""
            if outline_node_kind == "conclusion" or "simpulan" in title_lower or "kesimpulan" in title_lower or "penutup" in title_lower:
                return f"""
INSTRUKSI KHUSUS JURNAL ? SIMPULAN (MELEBUR KESIMPULAN & SARAN, TANPA FOOTNOTE):
- Tulis bagian **SIMPULAN** dalam 2-3 paragraf padat yang menyatu (**KESIMPULAN DAN SARAN MELEBUR, DILARANG memisahkannya menjadi sub-bab Saran yang berdiri sendiri**):
  * Paragraf awal merangkum temuan utama secara tajam untuk menjawab seluruh rumusan masalah beserta signifikansinya.
  * Paragraf penutup langsung meleburkan implikasi praktis serta rekomendasi konkret bagi praktisi, akademisi, atau pembuat kebijakan berdasarkan temuan dan keterbatasan riset.
- **ATURAN MUTLAK:** DILARANG KERAS mencantumkan tanda sitasi `[^1]` maupun blok `### Catatan Kaki (Footnote)` pada bagian Simpulan.
"""
            return f"""
INSTRUKSI KHUSUS JURNAL ? HASIL DAN PEMBAHASAN:
{jurnal_style_rules}
- **KESELARASAN 1-KE-1 DENGAN RUMUSAN MASALAH (WAJIB):**
  * Hitung jumlah pertanyaan pada bagian **Rumusan Masalah** di Pendahuluan, lalu buat sub-judul tematik `### ...` dengan jumlah dan urutan yang SAMA PERSIS (misalnya jika ada 3 rumusan masalah, buat tepat 3 sub-judul pembahasan tematik yang menjawab masing-masing rumusan secara berurutan).
  * Gunakan frasa pernyataan substantif sebagai sub-judul `### ...`. DILARANG membuat sub-judul penutup bertajuk "Jawaban atas Rumusan Masalah" (karena jawaban sudah terintegrasi langsung di tiap sub-judul dan ringkasannya masuk ke Simpulan) serta DILARANG meniru label instruksi mentah seperti "A. Penyajian Hasil dan Temuan".
  * Akhiri pembahasan dengan 1 sub-judul singkat `### Keterbatasan Penelitian` (1-2 paragraf) yang memuat batasan cakupan kajian dan arah riset lanjutan.
- **KEDALAMAN ANALISIS PASAL, PUTUSAN & DOKTRIN (WAJIB DETAIL):**
  * Setiap sub-judul pembahasan WAJIB terdiri atas minimal 4-5 paragraf analitis yang mendalam (jangan hanya 2-3 paragraf ringkas).
  * Sebutkan nomor pasal dan nama peraturan perundang-undangan secara spesifik (misalnya pasal-pasal relevan dalam KUHPerdata, Kompilasi Hukum Islam/KHI, UU Perkawinan, UUPA, maupun peraturan terkait) serta bedah rasio hukumnya.
  * Apabila di dalam daftar sumber terpilih terdapat kajian putusan pengadilan atau studi kasus (misalnya nomor perkara tertentu), uraikan duduk perkara dan pertimbangan hukum hakimnya secara konkret untuk memperkuat argumentasi, lalu dukung dengan kutipan *footnote* `[^n]` ke sumber tersebut.
- **LARANGAN KERAS HALUSINASI DATA, SITASI FIKTIF & BODYNOTE:**
  * JANGAN PERNAH mengarang angka statistik, jumlah putusan, atau tabel rekapitulasi fiktif jika tidak tercantum di sumber proyek.
  * DILARANG menyebut penulis atau tahun yang tidak ada di daftar sumber proyek, dan DILARANG memakai kutipan *bodynote* `(Nama, Tahun)`. Seluruh rujukan WAJIB memakai penanda *footnote* `[^1]`, `[^2]`, dst. sesuai aturan *footnote* yang berlaku.
"""

        # 3. KHUSUS SKRIPSI (5 BAB - BLUEPRINT MENDALAM & TERSTRUKTUR)
        is_bab3 = outline_node_kind == "methodology" or "bab iii" in title_lower or "metode" in title_lower or "metodologi" in title_lower
        is_bab4 = outline_node_kind in ("results", "analysis", "discussion") or "bab iv" in title_lower or "hasil" in title_lower or "pembahasan" in title_lower
        is_bab5 = outline_node_kind == "conclusion" or "bab v" in title_lower or "penutup" in title_lower
        is_skripsi_bab2 = (outline_node_kind == "literature_review" or ("bab ii" in title_lower and "bab iii" not in title_lower) or "tinjauan pustaka" in title_lower or "kajian pustaka" in title_lower) and not is_bab4 and not is_bab3

        if is_intro:
            return """
INSTRUKSI KHUSUS SKRIPSI ? BAB I PENDAHULUAN (MENDALAM, 1.100-1.500 KATA):
- Anda WAJIB menuliskan SELURUH sub-bab Bab I secara berurutan dan tuntas dari awal hingga akhir:
  ### 1.1 Latar Belakang Masalah
  (WAJIB 6-8 paragraf analitis yang mengalir alami dari fenomena faktual dan ketentuan hukum/teori yang berlaku, problematika konkret di lapangan, celah kajian dibandingkan studi terdahulu, hingga urgensi penelitian. DILARANG menulis label meta seperti "Secara ideal (das sollen)", "Realitas empiris (das sein)", atau "(research gap)" di dalam teks!).
  ### 1.2 Rumusan Masalah
  ### 1.3 Tujuan Penelitian
  ### 1.4 Kegunaan Penelitian (pisahkan 1.4.1 Manfaat Teoretis dan 1.4.2 Manfaat Praktis; tulis langsung manfaat spesifik tanpa frasa klise seperti "memperkaya khazanah keilmuan" atau "masukan konstruktif bagi pemangku kepentingan")
  ### 1.5 Penegasan Istilah (jelaskan istilah kunci secara lugas dalam uraian mengalir; DILARANG mengulang pola kembar "Secara konseptual ... Secara operasional ..." di setiap poin)
  ### 1.6 Sistematika Penulisan (uraikan isi Bab I sampai Bab V secara mengalir dan variatif dalam 1-2 paragraf; DILARANG memakai pola kalimat sejajar yang seragam seperti "Bab I berisi... Bab II menguraikan... Bab III menjabarkan...")
- Pastikan seluruh sub-bab 1.1 sampai 1.6 serta blok Catatan Kaki (Footnote) tertulis tuntas.
"""

        if is_skripsi_bab2:
            return f"""
INSTRUKSI KHUSUS SKRIPSI ? BAB II TINJAUAN PUSTAKA (MENDALAM, 2.600-3.500 KATA):
- Susun Bab II secara langsung untuk membedah setiap butir **Rumusan Masalah** pada Bab I melalui sub-bab berurutan **`2.1`**, **`2.2`**, **`2.3`**, dst.
- **JUDUL SUB-BAB LANGSUNG DARI RUMUSAN MASALAH:** Ubah kalimat tanya pada Rumusan Masalah Bab I menjadi judul sub-bab pernyataan langsung (misal `### 2.1 [Pokok Bahasan Rumusan Masalah 1]`, `### 2.2 [Pokok Bahasan Rumusan Masalah 2]`). **DILARANG KERAS** menambahkan sub-bab pengantar generik seperti *"Pengertian Umum"* atau *"Tinjauan Umum"*.
- **KEDALAMAN ANALISIS SKRIPSI:** Jangan berhenti pada definisi kamus. Bandingkan pandangan antar-tokoh/mazhab/regulasi (cantumkan Pasal & Ayat spesifik), bedah indikator operasional tiap variabel, kritik celah penelitian terdahulu, dan tutup dengan alur kerangka berpikir yang menjembatani ke Bab III/IV.
- **WAJIB TABEL MATRIKS PENELITIAN TERDAHULU (RESEARCH GAP):** Pada sub-bab Penelitian Terdahulu di Bab II, WAJIB sajikan 1 **Tabel Markdown Komparatif** dengan kolom `| No | Penulis & Tahun | Fokus / Judul | Metode | Temuan Utama | Perbedaan & Kebaruan Penelitian Ini |` yang merangkum minimal 5 sumber riil dari daftar referensi terpilih (dilarang mengarang sumber fiktif).
{bab2_human_synthesis_rules}"""

        if is_bab3:
            rt_low = (research_type or "literature").lower()
            extra_rt = ""
            if rt_low == "kuantitatif":
                extra_rt = (
                    "- WAJIB sertakan definisi operasional variabel dalam bentuk Tabel Markdown (Variabel, Indikator, Skala Pengukuran).\n"
                    "- Jabarkan populasi, teknik penentuan sampel, instrumen kuesioner, uji validitas & reliabilitas, uji asumsi klasik, serta kriteria uji hipotesis (p < 0,05, t-hitung, R-Square)."
                )
            elif rt_low == "kualitatif":
                extra_rt = (
                    "- WAJIB jabarkan pendekatan penelitian, kehadiran peneliti, lokasi, kriteria informan (purposive/snowball), teknik wawancara mendalam/observasi/dokumentasi, analisis data (reduksi, penyajian, penarikan kesimpulan), serta uji keabsahan data (triangulasi sumber/teknik).\n"
                    "- Sertakan tabel matriks/kisi-kisi informan bila relevan."
                )
            elif rt_low in ("mixed", "gabungan"):
                extra_rt = (
                    "- WAJIB jabarkan desain Metode Gabungan (Sequential Explanatory / Concurrent Embedded), integrasi data kuantitatif (uji hipotesis) dan kualitatif (wawancara mendalam), serta tabel strategi pencampuran data."
                )
            else:
                extra_rt = (
                    "- WAJIB jabarkan jenis penelitian (Hukum Normatif / Kepustakaan), pendekatan yang digunakan (perundang-undangan/*statute approach*, konseptual/*conceptual approach*, atau kasus), klasifikasi bahan hukum (Primer, Sekunder, Tersier), teknik penelusuran bahan hukum, serta metode analisis normatif-preskriptif/deduktif secara rinci."
                )
            return f"""
INSTRUKSI KHUSUS SKRIPSI ? BAB III METODE PENELITIAN ({research_type.upper()}, 1.200-1.700 KATA):
- Susun Bab III secara sistematis, rinci, dan dapat direplikasi (`### 3.1` hingga `### 3.5/3.6`).
{extra_rt}
- Jangan mengarang angka data lapangan atau kutipan wawancara fiktif jika data penelitian belum diunggah; gunakan penanda [ISI DENGAN DATA/HASIL UJI PENELITIAN ANDA] bila belum tersedia.
"""

        if is_bab4:
            return f"""
INSTRUKSI KHUSUS SKRIPSI ? BAB IV HASIL PENELITIAN DAN PEMBAHASAN (SANGAT MENDALAM, 2.500-3.500 KATA):
- Struktur WAJIB berurutan:
  * **### 4.1 Paparan Data dan Temuan Penelitian:** Sajikan seluruh data unggahan peneliti (tabel statistik deskriptif, hasil uji hipotesis, kutipan verbatim wawancara ber-timestamp, dan/atau gambar lampiran) secara **100% UTUH tanpa mengubah satu angka atau kata pun**. Bila data penelitian belum diunggah, beri penanda `[ISI DENGAN DATA PENELITIAN ANDA]`.
  * **### 4.2, ### 4.3, dst. (Analisis & Pembahasan per Rumusan Masalah):** Buat tepat 1 sub-bab mendalam untuk setiap poin Rumusan Masalah Bab I (masing-masing 5-7 paragraf analitis penuh).
- **SIKLUS ANALISIS 5-LAPIS PADA SETIAP SUB-BAB PEMBAHASAN SKRIPSI:**
  1. **Verifikasi Data/Fakta & Interpretasi Tabel/Grafik:** Rujuk langsung angka statistik (Adjusted R-Square, F-hitung, t-hitung, p-value, Beta, Sumbangan Efektif %, Effect Size, hasil Uji Asumsi Klasik seperti VIF/Shapiro-Wilk/Durbin-Watson) atau kutipan wawancara ber-timestamp. Jelaskan *makna substantif* di balik setiap angka, bukan sekadar membaca ulang isi tabel.
  2. **Bedah Teori & Norma Hukum (Dialog dengan Memori Bab II):** Tafsirkan temuan tersebut menggunakan teori Bab II dan pasal/ayat regulasi atau kaidah yang relevan.
  3. **Dialog Kritis Literatur:** Bandingkan secara spesifik apakah temuan menguatkan, memodifikasi, atau membantah penelitian terdahulu (silangkan 2-3 sumber dengan footnote).
  4. **Analisis Dampak Multidimensi (WAJIB UNTUK SKRIPSI):** Uraikan secara tajam dan terukur (a) **Dampak Teoretis** (implikasi terhadap teori/konstruk di Bab II), (b) **Dampak Praktis/Empiris/Manajerial** (konsekuensi langsung bagi aktor/objek penelitian berdasarkan besar pengaruh/kontribusi variabel), serta (c) **Dampak Kebijakan/Sosial/Regulasi** (risiko atau peluang jangka panjang bila kondisi ini berlanjut).
  5. **Sintesis Mandiri Penulis (TANPA footnote):** Tutup tiap sub-bab dengan 1 paragraf evaluasi kritis dan jawaban tegas atas Rumusan Masalah terkait.
- **ATURAN KERAS INTEGRITAS DATA:** Dilarang keras memodifikasi angka, menghapus tabel Markdown, atau mengubah tautan gambar `/static/project_assets/...` yang berasal dari data penelitian pengguna.
"""

        if is_bab5:
            return """
INSTRUKSI KHUSUS SKRIPSI ? BAB V PENUTUP (WAJIB MURNI TANPA FOOTNOTE & ANTI-HALUSINASI):
- Tulis Bab V Penutup yang terdiri atas 2 sub-bab:
  ### 5.1 Kesimpulan (LANGSUNG mulai dengan daftar bernomor `1.`, `2.`, `3.`, dst. yang berkorespondensi 1-banding-1 dengan setiap poin Rumusan Masalah Bab I; DILARANG menulis paragraf pembuka generik sebelum poin nomor `1.`)
  ### 5.2 Saran (rekomendasi konkret dan aplikatif bernomor `1.`, `2.`, `3.` bagi pemangku kepentingan/praktisi serta peneliti selanjutnya berdasarkan temuan dan keterbatasan penelitian)
- **ATURAN MUTLAK BAB PENUTUP:**
  1. **MURNI TANPA FOOTNOTE SAMA SEKALI:** DILARANG KERAS mencantumkan tanda sitasi `[^1]`, `[^2]`, kutipan sumber baru, maupun blok `### Catatan Kaki (Footnote)` di akhir bab.
  2. **HANYA DARI DATA BAB IV PEMBAHASAN (NOL HALUSINASI LOKASI/TOPIK):** Seluruh isi kesimpulan WAJIB disarikan murni dari judul, variabel, dan data riil di **BAB IV HASIL PENELITIAN DAN PEMBAHASAN**. DILARANG KERAS mengarang nama kota/provinsi/wilayah fiktif (seperti Yogyakarta, Surakarta, Jawa, Sumatera, dsb.) atau topik lain yang tidak pernah ada di Bab I–IV!
"""
        return ""

    @staticmethod
    def _rq_to_subheading_title(rq_text: str) -> str:
        t = re.sub(r"^\d+\.\s*", "", (rq_text or "").strip()).rstrip("?.! ")
        t = re.sub(
            r"^(?:Bagaimanakah|Bagaimana|Apakah|Apa|Mengapakah|Mengapa|Sejauh\s+manakah|Sejauh\s+mana|Faktor\s+apa\s+sajakah\s+yang\s+memengaruhi|Faktor\s+apa\s+saja\s+yang\s+memengaruhi)\s+",
            "",
            t,
            flags=re.IGNORECASE,
        ).strip()
        if t:
            t = t[0].upper() + t[1:]
        return t

    def _replace_generic_rq_headings(self, md_text: str, prev_summary: str = "", custom_rqs: list | None = None) -> str:
        rqs: list[str] = []
        if custom_rqs:
            rqs = [self._rq_to_subheading_title(x) for x in custom_rqs if str(x).strip()]
        if not rqs and prev_summary:
            m_rm = re.search(
                r"(?:Rumusan Masalah|B\.\s*Rumusan Masalah|1\.2\s*Rumusan Masalah)\s*[:\n]+(.*?)(?:\n\s*(?:C\.|Tujuan|1\.3)|$)",
                prev_summary,
                flags=re.IGNORECASE | re.DOTALL,
            )
            if m_rm:
                for line in m_rm.group(1).splitlines():
                    if re.match(r"^\s*\d+\.\s+", line):
                        cleaned = self._rq_to_subheading_title(line)
                        if cleaned:
                            rqs.append(cleaned)

        # 1) Untuk Makalah: ### A. Pembahasan Rumusan Masalah Pertama -> ### A. [Isi RM 1]
        def _repl_alpha(m):
            prefix = m.group(1)
            letter = m.group(2).upper()
            idx = ord(letter) - ord("A")
            if 0 <= idx < len(rqs) and rqs[idx]:
                return f"{prefix}{rqs[idx]}"
            return m.group(0)

        md_text = re.sub(
            r"(?m)^(#{2,4}\s*([A-Z])\.\s*)Pembahasan\s+Rumusan\s+Masalah\s+(?:Pertama|Kedua|Ketiga|Keempat|Kelima|\d+)\s*:?\s*$",
            _repl_alpha,
            md_text,
            flags=re.IGNORECASE,
        )

        # 2) Untuk Skripsi & Jurnal: ### 2.1 Pembahasan Rumusan Masalah Pertama -> ### 2.1 [Isi RM 1]
        def _repl_num(m):
            prefix = m.group(1)
            sub_idx = int(m.group(2)) - 1
            if 0 <= sub_idx < len(rqs) and rqs[sub_idx]:
                return f"{prefix}{rqs[sub_idx]}"
            return m.group(0)

        md_text = re.sub(
            r"(?m)^(#{2,4}\s*\d+\.(\d+)\s+)Pembahasan\s+Rumusan\s+Masalah\s+(?:Pertama|Kedua|Ketiga|Keempat|Kelima|\d+)\s*:?\s*$",
            _repl_num,
            md_text,
            flags=re.IGNORECASE,
        )
        return md_text


    @staticmethod
    def _strip_llm_meta_artifacts(md_text: str, is_conclusion_sec: bool = False) -> str:
        # Hapus bocoran catatan/komentar internal LLM seperti `ponytail: ...` atau -> skipped: ...
        md_text = re.sub(r"`[^`\n]*(?:ponytail|monolithic|skipped|prompt)[^`\n]*`\s*", "", md_text, flags=re.IGNORECASE)
        md_text = re.sub(r"\s*(?:?|->)\s*skipped:[^\n.]+\.?", "", md_text, flags=re.IGNORECASE)
        if is_conclusion_sec:
            # Kunci mutlak: Bab Penutup / Kesimpulan 100% bebas footnote & blok Catatan Kaki
            md_text = re.split(r"(?m)^---\s*$|^#{2,4}\s*Catatan Kaki", md_text)[0].strip()
            md_text = re.sub(r"\[\^\d+\]", "", md_text)
            md_text = re.sub(r"(?m)^\[\^\d+\]:.*$", "", md_text).strip()
        return md_text

