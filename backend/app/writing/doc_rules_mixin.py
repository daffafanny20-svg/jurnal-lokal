import re


class DocRulesMixin:
    @staticmethod
    def _normalize_makalah_subheadings(content_md: str) -> str:
        """Memastikan seluruh heading sub-bab pada Makalah dimulai dari huruf kapital A., B., C., dst."""
        if not content_md:
            return content_md
        letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        sub_idx = 0
        out_lines = []
        for line in content_md.splitlines():
            # Tangkap heading subbab seperti '### 1.1 Judul', '### 2.1 Judul', '### 3.1 Judul', atau '### A. Judul'
            m_sub = re.match(r"^(#{2,3})\s+(?:\d+\.\d+|[A-Z])\.?\s+(.+)$", line.strip())
            if m_sub:
                hashes, title_txt = m_sub.group(1), m_sub.group(2).strip()
                # Jangan ubah judul utama BAB I / BAB II / BAB III
                if not re.match(r"^BAB\s+(I|II|III|1|2|3)\b", title_txt, flags=re.IGNORECASE):
                    letter = letters[sub_idx] if sub_idx < len(letters) else str(sub_idx + 1)
                    sub_idx += 1
                    out_lines.append(f"### {letter}. {title_txt}")
                    continue
            out_lines.append(line)
        return "\n".join(out_lines)

    def _get_doc_type_profile(self, doc_type: str) -> dict:
        """Aturan khusus struktur, gaya kutipan, dan batasan format untuk Skripsi, Jurnal, dan Makalah."""
        dt = (doc_type or "skripsi").strip().lower()
        if dt == "jurnal":
            return {
                "label": "ARTIKEL JURNAL ILMIAH",
                "structure_rule": "Gunakan format baku artikel jurnal: ABSTRAK & ABSTRACT (dwibahasa, maks 200 kata), PENDAHULUAN (Latar Belakang; Rumusan Masalah, Pertanyaan Penelitian, atau Hipotesis), METODE, HASIL DAN PEMBAHASAN, dan SIMPULAN (kesimpulan dan saran melebur). DILARANG memakai label 'BAB I/II/III' maupun penomoran angka pada judul bagian utama.",
                "citation_rule": "Wajib mempertahankan aturan footnote hukum/akademik lengkap yang ada (pertahankan seluruh penanda footnote [^n] dan rincian sumbernya).",
                "subheading_style": "Gunakan Heading 1 huruf kapital tanpa nomor (PENDAHULUAN, METODE, HASIL DAN PEMBAHASAN, SIMPULAN) dan Heading 2 Title Case (Latar Belakang; Rumusan Masalah, Pertanyaan Penelitian, atau Hipotesis).",
            }
        if dt == "makalah":
            return {
                "label": "MAKALAH AKADEMIK",
                "structure_rule": "Gunakan struktur 3 bagian: BAB I PENDAHULUAN (A. Latar Belakang, B. Rumusan Masalah, C. Tujuan Penulisan), BAB II PEMBAHASAN (sub-judul A., B., C. sesuai poin rumusan masalah), dan BAB III PENUTUP (A. Kesimpulan, B. Saran).",
                "citation_rule": "Gunakan footnote lengkap dengan nomor halaman spesifik (hlm. X) dan Daftar Pustaka yang selaras.",
                "subheading_style": "Gunakan huruf kapital berurutan (A., B., C.) untuk sub-bab di dalam masing-masing BAB.",
            }
        return {
            "label": "SKRIPSI (TUGAS AKHIR SARJANA)",
            "structure_rule": "Gunakan struktur skripsi lengkap (BAB I Pendahuluan hingga BAB V Penutup) dengan sub-bab hierarkis (A., 1., a.) yang sistematis dan mendalam.",
            "citation_rule": "Wajib menggunakan footnote hukum/akademik lengkap (Nama Penulis, Judul Buku/Jurnal dicetak miring, Penerbit, Tahun, hlm. X) dengan halaman spesifik dari sumber.",
            "subheading_style": "Pertahankan hierarki sub-bab skripsi (A., B., 1., 2., a., b.) secara konsisten.",
        }

    def _normalize_structure_by_doc_type(self, body_md: str, doc_type: str) -> str:
        """Menjaga konsistensi struktur heading pasca-humanize sesuai jenis dokumen (Skripsi, Jurnal, Makalah)."""
        import re as _re
        dt = (doc_type or "skripsi").strip().lower()
        text = body_md.strip()
        if dt == "makalah" and hasattr(self, "_normalize_makalah_subheadings"):
            text = self._normalize_makalah_subheadings(text)
        elif dt == "jurnal":
            text = _re.sub(r"(?im)^(?:#{1,3}\s*)?BAB\s+[IVX]+\s*[:\-]?\s*", "## ", text)
        return text

    def _is_structured_list_section(self, title_or_chunk: str) -> bool:
        """Deteksi apakah blok adalah Rumusan Masalah, Tujuan Penelitian, atau Manfaat Penelitian."""
        low = (title_or_chunk or "").lower()
        return any(k in low for k in (
            "rumusan masalah",
            "tujuan penelitian",
            "tujuan penulisan",
            "manfaat penelitian",
            "manfaat penulisan",
            "identifikasi masalah",
            "batasan masalah",
        ))

    def _humanize_numbered_list_block(self, block_text: str) -> str:
        """Menghaluskan diksi daftar bernomor (1., 2., 3.) tanpa merusak nomor urut, baris baru, maupun tanda tanya."""
        lines = block_text.splitlines()
        out_lines = []
        for ln in lines:
            s = ln.strip()
            if not s:
                out_lines.append("")
                continue
            s = self._clean_ai_tics_and_noise(s)
            out_lines.append(s)
        return "\n".join(out_lines)

