import hashlib
import json
import os
import re
import uuid
from typing import Dict, Any, List, Optional, Tuple
from xml.sax.saxutils import escape
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import parse_xml
from docx.shared import Cm, Pt


class JournalTemplateMixin:
    @staticmethod
    def _enforce_journal_title_limit(raw_title: str, max_words: int = 15) -> str:
        words = (raw_title or "JUDUL ARTIKEL ILMIAH").strip().split()
        if len(words) > max_words:
            words = words[:max_words]
        return " ".join(words)

    @staticmethod
    def _journal_title_case(title: str) -> str:
        """Huruf kapital setiap awal kata (maksimal 16 kata) sesuai template artikel jurnal."""
        minor = {"dan", "atau", "di", "ke", "dari", "pada", "dalam", "untuk", "dengan", "tentang", "yang", "sebagai", "terhadap", "serta", "oleh", "atas", "bagi"}
        words = [w for w in str(title or "").strip().split() if w][:16]
        out = []
        for idx, w in enumerate(words):
            if w.isupper() and len(w) <= 5:
                out.append(w)
            elif idx > 0 and w.lower() in minor:
                out.append(w.lower())
            else:
                out.append(w[0].upper() + w[1:].lower() if len(w) > 1 else w.upper())
        return " ".join(out) if out else "Judul Artikel Ilmiah"

    @staticmethod
    def _strip_journal_heading_prefix(raw_title: str) -> str:
        t = re.sub(r"^\s*(?:BAB\s+[IVX]+\s*[:\-.]?\s*|\d+(?:\.\d+)*\.?\s+)", "", str(raw_title or "").strip(), flags=re.I)
        return t.strip() or str(raw_title or "").strip()

    @staticmethod
    def _classify_journal_bib_group(src: dict) -> tuple[int, int, str]:
        """Kelompok Daftar Pustaka sesuai template:
        1. Buku dan Jurnal (urut alfabet penulis)
        2. Produk Hukum (urut hierarki tertinggi)
        3. Sumber Internet
        4. Sumber Arsip"""
        stype = str(src.get("type") or "").lower().strip()
        title = str(src.get("title") or "").strip()
        t_low = title.lower()
        venue_low = str(src.get("venue") or src.get("publisher") or "").lower()
        url_low = str(src.get("url") or "").lower()

        # 2. Produk Hukum (urut berdasarkan kedudukan tertinggi)
        is_law = (
            stype in ("legislation", "regulation", "statute", "law", "legal_case", "peraturan")
            or bool(re.search(r"\b(undang-undang|uu\s+no|uud\s+1945|perppu|peraturan pemerintah|pp\s+no|peraturan presiden|perpres|peraturan menteri|permen|peraturan daerah|perda|putusan\s+(?:mk|ma|pn|pa|kppu)|kompilasi hukum islam|kitab undang-undang)\b", t_low))
            or "peraturan.bpk.go.id" in url_low
        )
        if is_law:
            rank = 50
            if "uud" in t_low or "undang-undang dasar" in t_low:
                rank = 1
            elif "tap mpr" in t_low or "ketetapan mpr" in t_low:
                rank = 2
            elif re.search(r"\b(undang-undang|uu\s+no|perppu|kuhp|kuhperdata)\b", t_low):
                rank = 3
            elif re.search(r"\b(peraturan pemerintah|pp\s+no)\b", t_low):
                rank = 4
            elif re.search(r"\b(peraturan presiden|perpres|inpres|kompilasi hukum islam)\b", t_low):
                rank = 5
            elif re.search(r"\b(peraturan menteri|permen|keputusan menteri|kepmen|peraturan\s+(?:ojk|bi|kppu|mahkamah))\b", t_low):
                rank = 6
            elif re.search(r"\b(peraturan daerah|perda)\b", t_low):
                rank = 7
            elif "putusan" in t_low:
                rank = 8
            return (2, rank, t_low)

        # 4. Sumber Arsip
        if stype in ("archive", "archival", "manuscript") or any(k in t_low or k in venue_low for k in ("arsip", "anri", "dokumen arsip", "inventaris arsip")):
            return (4, 0, t_low)

        # 3. Sumber Internet (webpage/berita non-jurnal/non-buku)
        is_web = (
            stype in ("webpage", "website", "blog", "post", "news", "online")
            or (bool(url_low) and not src.get("doi") and not src.get("authors") and stype not in ("book", "journal-article", "article", "thesis", "monograph"))
        )
        if is_web:
            return (3, 0, t_low)

        # 1. Buku dan Jurnal (urut alfabet penulis)
        authors = src.get("authors") or []
        first_key = ""
        if authors:
            a0 = authors[0]
            if isinstance(a0, dict):
                first_key = (a0.get("family") or a0.get("given") or "").lower().strip()
            else:
                first_key = str(a0).lower().strip()
        return (1, 0, first_key or t_low)

    def _apply_journal_template_formatting(self):
        """Terapkan font Times New Roman, ukuran, spasi, dan margin sesuai template jurnal tanpa merusak footnoteReference & field Zotero."""
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        def _is_special_xml_run(run) -> bool:
            r_el = run._r
            if r_el.find(qn("w:footnoteReference")) is not None:
                return True
            if r_el.find(qn("w:fldChar")) is not None or r_el.find(qn("w:instrText")) is not None:
                return True
            return False

        def _restore_native_footnote_ref(run):
            """Pastikan nomor kutipan footnote memakai style native Word/Zotero (FootnoteReference + superscript)."""
            r_el = run._r
            if r_el.find(qn("w:footnoteReference")) is None:
                return
            rPr = r_el.find(qn("w:rPr"))
            if rPr is None:
                rPr = OxmlElement("w:rPr")
                r_el.insert(0, rPr)
            # Hapus ukuran paksa 12pt agar mengikuti ukuran superskrip native Word/Zotero
            for tag in ("w:sz", "w:szCs"):
                el = rPr.find(qn(tag))
                if el is not None:
                    rPr.remove(el)
            # Pasang rStyle FootnoteReference jika belum ada
            if rPr.find(qn("w:rStyle")) is None:
                rs = OxmlElement("w:rStyle")
                rs.set(qn("w:val"), "FootnoteReference")
                rPr.insert(0, rs)
            # Pastikan vertAlign superscript aktif
            va = rPr.find(qn("w:vertAlign"))
            if va is None:
                va = OxmlElement("w:vertAlign")
                rPr.append(va)
            va.set(qn("w:val"), "superscript")

        def _safe_style_para_runs(para, size_pt=12, bold=None, italic=None):
            for r in para.runs:
                if _is_special_xml_run(r):
                    _restore_native_footnote_ref(r)
                    continue
                if getattr(r.font, "superscript", False):
                    continue
                b_val = bool(r.bold) if bold is None else bold
                i_val = bool(r.italic) if italic is None else italic
                self._set_run_font(r, size_pt=size_pt, bold=b_val, italic=i_val)

        for section in self.doc.sections:
            section.page_width = Cm(21.0)
            section.page_height = Cm(29.7)
            section.top_margin = Cm(2.0)
            section.bottom_margin = Cm(2.0)
            section.left_margin = Cm(2.54)
            section.right_margin = Cm(1.5)

        mode = "header"  # header | abstrak_id | abstract_en | body | bib
        h1_titles = {
            "PENDAHULUAN",
            "METODE",
            "HASIL DAN PEMBAHASAN",
            "SIMPULAN",
            "UCAPAN TERIMA KASIH",
            "DAFTAR PUSTAKA",
        }

        for idx, p in enumerate(self.doc.paragraphs):
            txt = (p.text or "").strip()
            if not txt:
                continue
            up = txt.upper()

            if idx == 0:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.first_line_indent = Cm(0)
                _safe_style_para_runs(p, size_pt=14, bold=True)
                continue

            if up == "ABSTRAK":
                mode = "abstrak_id"
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.space_before = Pt(10)
                p.paragraph_format.space_after = Pt(4)
                p.paragraph_format.first_line_indent = Cm(0)
                _safe_style_para_runs(p, size_pt=12, bold=True, italic=False)
                continue

            if up == "ABSTRACT":
                mode = "abstract_en"
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.space_before = Pt(10)
                p.paragraph_format.space_after = Pt(4)
                p.paragraph_format.first_line_indent = Cm(0)
                _safe_style_para_runs(p, size_pt=12, bold=True, italic=True)
                continue

            if up in h1_titles:
                mode = "bib" if up == "DAFTAR PUSTAKA" else "body"
                try:
                    p.style = self.doc.styles["Heading 1"]
                except Exception:
                    pass
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                p.paragraph_format.line_spacing = 1.5
                p.paragraph_format.space_before = Pt(12)
                p.paragraph_format.space_after = Pt(4)
                p.paragraph_format.first_line_indent = Cm(0)
                _safe_style_para_runs(p, size_pt=12, bold=True, italic=False)
                continue

            if mode == "header":
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.first_line_indent = Cm(0)
                continue

            if mode == "abstrak_id":
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.first_line_indent = Cm(0)
                is_kw = txt.lower().startswith("kata kunci")
                p.paragraph_format.space_before = Pt(4 if is_kw else 0)
                p.paragraph_format.space_after = Pt(6 if is_kw else 4)
                _safe_style_para_runs(p, size_pt=12)
                continue

            if mode == "abstract_en":
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.first_line_indent = Cm(0)
                is_kw = txt.lower().startswith("keyword")
                p.paragraph_format.space_before = Pt(4 if is_kw else 0)
                p.paragraph_format.space_after = Pt(8 if is_kw else 4)
                _safe_style_para_runs(p, size_pt=12, italic=True)
                continue

            if mode == "bib":
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.line_spacing = 1.15
                _safe_style_para_runs(p, size_pt=12)
                continue

            # Mode body (PENDAHULUAN, METODE, HASIL DAN PEMBAHASAN, SIMPULAN)
            style_name = (p.style.name if p.style else "").lower()
            is_heading2 = (
                "heading" in style_name
                or (len(txt) <= 90 and not txt.endswith(".") and all(bool(r.bold) for r in p.runs if r.text.strip()) and any(r.text.strip() for r in p.runs))
            )
            if is_heading2:
                try:
                    p.style = self.doc.styles["Heading 2"]
                except Exception:
                    pass
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                p.paragraph_format.line_spacing = 1.5
                p.paragraph_format.space_before = Pt(8)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.first_line_indent = Cm(0)
                _safe_style_para_runs(p, size_pt=12, bold=True)
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.line_spacing = 1.5
                p.paragraph_format.space_after = Pt(4)
                _safe_style_para_runs(p, size_pt=12)

    @staticmethod
    def _clean_journal_bib_entry(entry: str) -> str:
        """Rapikan entri Daftar Pustaka jurnal: hapus duplikasi nama tunggal, spasi ganda, dan kapitalisasi kata hubung."""
        txt = re.sub(r"\s{2,}", " ", str(entry or "").strip())
        # Maftukhin, Maftukhin. -> Maftukhin.
        txt = re.sub(r"^([A-Za-z?-?'\-]+),\s+\1\.", r"\1.", txt)
        # Turunkan kapitalisasi kata hubung umum di dalam tanda kutip judul / nama jurnal
        minor_words = ("Dan", "Atau", "Of", "In", "On", "For", "To", "The", "And", "Dalam", "Terhadap", "Berdasarkan", "Untuk", "Dengan", "Pada", "Di", "Ke", "Dari", "Yang", "Sebagai", "Serta", "Bagi", "Atas", "Oleh")
        pattern = re.compile(r'(?<=[a-zA-Z0-9,\)])\s+(' + "|".join(minor_words) + r')(?=\s+[A-Za-z])')
        txt = pattern.sub(lambda m: " " + m.group(1).lower(), txt)
        return txt

    @staticmethod
    def _sanitize_journal_markdown(md_text: str, is_abstract: bool = False) -> str:
        """Bersihkan sisa Markdown '**', label alternatif template, ejaan baku, spasi ganda, dan urutkan Kata Kunci/Keywords."""
        if not md_text:
            return ""
        out_lines = []
        for raw_ln in str(md_text).splitlines():
            ln = raw_ln
            low = ln.lower()

            if is_abstract:
                if (
                    "blok yang dikirim cuma metadata" in low
                    or "kirim teks paragraf aslinya" in low
                    or ("paragraf ke-" in low and "tidak ada" in low)
                ):
                    continue
                # Rapikan tanda baca umum pada ABSTRACT
                ln = re.sub(r"[ \t]{2,}", " ", ln)
                # Urutkan Kata Kunci / Keywords secara alfabetis
                m_kw = re.match(r"^\s*(?:\*{0,2})(Kata\s+Kunci|Keywords?)(?:\*{0,2})\s*:\s*(.+)$", ln, flags=re.I)
                if m_kw:
                    lbl = "Kata Kunci" if m_kw.group(1).lower().startswith("kata") else "Keywords"
                    raw_val = m_kw.group(2).replace("*", "").strip().rstrip(".")
                    if "," in raw_val or ";" in raw_val:
                        raw_items = re.split(r"[;,]", raw_val)
                        items = sorted({it.strip() for it in raw_items if it.strip()}, key=lambda s: s.lower())
                        ln = f"**{lbl}:** " + ", ".join(items)
                    else:
                        ln = f"**{lbl}:** " + raw_val
                    out_lines.append(ln)
                    continue

            # Bersihkan label alternatif template pada subjudul Rumusan Masalah
            ln = re.sub(
                r"^(\s*(?:#{1,4}\s+)?)\*{0,2}Rumusan Masalah,\s*Pertanyaan Penelitian,\s*atau Hipotesis\*{0,2}\s*$",
                r"\1Rumusan Masalah",
                ln,
                flags=re.I,
            )

            # Kapitalisasi istilah hukum baku
            ln = re.sub(r"\bkompilasi hukum islam\b", "Kompilasi Hukum Islam", ln, flags=re.I)

            # Bersihkan subjudul 'Metode Penelitian' yang menempel di awal paragraf isi (mis. 'Metode Penelitian Pendekatan...')
            ln = re.sub(r"^\s*(?:\*{0,2})Metode\s+Penelitian(?:\*{0,2})\s+(?=[A-Z])", "", ln)

            # Bersihkan tanda ** yang tidak berpasangan atau menempel di akhir judul/subjudul
            if "|" not in ln:
                if re.match(r"^\s*(?:#{1,6}\s+|[A-E]\.\s+|\d+\.\s+)", ln):
                    ln = re.sub(r"\*{2,}", "", ln).strip()
                else:
                    if ln.count("**") % 2 == 1:
                        ln = re.sub(r"^\s*\*\*|\*\*\s*$", "", ln)
                # Rapikan spasi ganda dan spasi sebelum tanda baca (kecuali penanda footnote)
                ln = re.sub(r"[ \t]{2,}", " ", ln)
                ln = re.sub(r"(?<!\])\s+([.,;:])", r"\1", ln)

            out_lines.append(ln)
        return "\n".join(out_lines).strip()

    def _render_journal_markdown_with_tables(self, md_text: str):
        """Render konten jurnal sambil mengonversi tabel Markdown ('| ... |') menjadi Tabel Word asli."""
        if not md_text:
            return
        lines = md_text.splitlines()
        buf_text = []
        i = 0

        def _flush_text():
            if buf_text:
                chunk = "\n".join(buf_text).strip()
                if chunk:
                    self._render_markdown_content(chunk)
                buf_text.clear()

        def _is_pipe_row(s: str) -> bool:
            st = s.strip()
            return "|" in st and len([c for c in st.strip("|").split("|") if c.strip()]) >= 2

        def _is_sep_row(s: str) -> bool:
            st = s.strip().strip("|").replace(" ", "")
            return bool(st) and all(ch in "-:|" for ch in st)

        while i < len(lines):
            if _is_pipe_row(lines[i]):
                # Kumpulkan seluruh baris tabel berurutan (termasuk bila ada baris kosong tunggal antar baris tabel)
                tbl_rows = []
                j = i
                while j < len(lines):
                    cur = lines[j].strip()
                    if not cur:
                        if j + 1 < len(lines) and _is_pipe_row(lines[j + 1]):
                            j += 1
                            continue
                        break
                    if _is_pipe_row(cur):
                        if not _is_sep_row(cur):
                            cells = [re.sub(r"\*{1,2}", "", c).strip() for c in cur.strip("|").split("|")]
                            tbl_rows.append(cells)
                        j += 1
                    else:
                        break

                if len(tbl_rows) >= 2:
                    _flush_text()
                    max_cols = max(len(r) for r in tbl_rows)
                    tbl = self.doc.add_table(rows=len(tbl_rows), cols=max_cols)
                    try:
                        tbl.style = "Table Grid"
                    except Exception:
                        pass
                    for r_idx, r_vals in enumerate(tbl_rows):
                        for c_idx in range(max_cols):
                            val = self._clean_latex_inline(r_vals[c_idx]) if c_idx < len(r_vals) else ""
                            if r_idx == 0 and "_" in val:
                                val = re.sub(r"\s+", " ", val.replace("_", " ")).strip()
                            cell = tbl.cell(r_idx, c_idx)
                            p_c = cell.paragraphs[0]
                            p_c.alignment = WD_ALIGN_PARAGRAPH.LEFT
                            p_c.paragraph_format.line_spacing = 1.0
                            p_c.paragraph_format.space_before = Pt(2)
                            p_c.paragraph_format.space_after = Pt(2)
                            p_c.paragraph_format.first_line_indent = Cm(0)
                            self._set_run_font(p_c.add_run(val), size_pt=11, bold=(r_idx == 0))
                    # Tambah jarak kecil setelah tabel
                    sp_p = self.doc.add_paragraph()
                    sp_p.paragraph_format.space_before = Pt(0)
                    sp_p.paragraph_format.space_after = Pt(4)
                    sp_p.paragraph_format.line_spacing = 1.0
                    i = j
                    continue

            buf_text.append(lines[i])
            i += 1

        _flush_text()

    def _build_journal_document(self, output_path: str):
        """Merender Artikel Jurnal Ilmiah sesuai template baku (A4, margin 2/2/2.54/1.5 cm, TNR 14pt Judul, ABSTRAK & ABSTRACT dwibahasa, TNR 12pt spasi 1.5, footnote tetap sama)."""
        for section in self.doc.sections:
            section.page_width = Cm(21.0)
            section.page_height = Cm(29.7)
            section.top_margin = Cm(2.0)
            section.bottom_margin = Cm(2.0)
            section.left_margin = Cm(2.54)
            section.right_margin = Cm(1.5)
            self._apply_bottom_center_page_number(section, start_at=1)

        # 1. Judul Artikel (Maksimal 16 Kata, Huruf Kapital Setiap Awal Kata, TNR 14pt, Bold, 1 Spasi)
        clean_title = self._journal_title_case(self.project.get("title") or "Judul Artikel Ilmiah")
        p_title = self.doc.add_paragraph()
        p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_title.paragraph_format.space_after = Pt(6)
        p_title.paragraph_format.line_spacing = 1.0
        self._set_run_font(p_title.add_run(clean_title), size_pt=14, bold=True)

        # 2. Identitas Multi-Penulis Jurnal (Nama Tanpa Gelar^1; Afiliasi^1; Email^1)
        j_authors = (
            self.project.get("journal_authors")
            or (self.project.get("project_settings") or {}).get("journal_authors")
            or []
        )
        j_authors = [a for a in j_authors if isinstance(a, dict) and str(a.get("name") or "").strip()]

        if j_authors:
            use_sup = len(j_authors) > 1

            # Baris 1: Nama Penulis Tanpa Gelar^1; Nama Penulis Tanpa Gelar^2; ...
            p_auth = self.doc.add_paragraph()
            p_auth.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_auth.paragraph_format.space_after = Pt(2)
            p_auth.paragraph_format.line_spacing = 1.0
            for idx_a, a in enumerate(j_authors, 1):
                if idx_a > 1:
                    self._set_run_font(p_auth.add_run("; "), size_pt=12, bold=True)
                self._set_run_font(p_auth.add_run(str(a.get("name") or "").strip()), size_pt=12, bold=True)
                if use_sup:
                    r_sup = p_auth.add_run(str(idx_a))
                    self._set_run_font(r_sup, size_pt=12, bold=True)
                    r_sup.font.superscript = True

            # Baris 2: Afiliasi/Institusi Penulis^1 dengan Nama Kota/Negara; ...
            aff_entries = [(i, str(a.get("affiliation") or "").strip()) for i, a in enumerate(j_authors, 1) if str(a.get("affiliation") or "").strip()]
            email_entries = [(i, str(a.get("email") or "").strip()) for i, a in enumerate(j_authors, 1) if str(a.get("email") or "").strip()]

            if aff_entries:
                p_aff = self.doc.add_paragraph()
                p_aff.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_aff.paragraph_format.space_after = Pt(2 if email_entries else 10)
                p_aff.paragraph_format.line_spacing = 1.0
                for pos, (idx_a, aff_txt) in enumerate(aff_entries):
                    if pos > 0:
                        self._set_run_font(p_aff.add_run("; "), size_pt=11, italic=False)
                    if use_sup:
                        r_sup = p_aff.add_run(str(idx_a))
                        self._set_run_font(r_sup, size_pt=11, italic=False)
                        r_sup.font.superscript = True
                    self._set_run_font(p_aff.add_run(aff_txt), size_pt=11, italic=False)

            # Baris 3: Email Penulis^1; Email Penulis^2; ...
            if email_entries:
                p_em = self.doc.add_paragraph()
                p_em.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_em.paragraph_format.space_after = Pt(10)
                p_em.paragraph_format.line_spacing = 1.0
                for pos, (idx_a, em_txt) in enumerate(email_entries):
                    if pos > 0:
                        self._set_run_font(p_em.add_run("; "), size_pt=11, italic=True)
                    self._set_run_font(p_em.add_run(em_txt), size_pt=11, italic=True)
                    if use_sup:
                        r_sup = p_em.add_run(str(idx_a))
                        self._set_run_font(r_sup, size_pt=11, italic=True)
                        r_sup.font.superscript = True
        else:
            author = (self.project.get("author_name") or "").strip()
            affil_parts = [
                self.project.get("study_program"),
                self.project.get("faculty"),
                self.project.get("university"),
            ]
            affil = ", ".join([str(x).strip() for x in affil_parts if x and str(x).strip()])
            email = (self.project.get("author_email") or self.project.get("email") or "").strip()

            if author:
                p_auth = self.doc.add_paragraph()
                p_auth.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_auth.paragraph_format.space_after = Pt(2)
                p_auth.paragraph_format.line_spacing = 1.0
                self._set_run_font(p_auth.add_run(author), size_pt=12, bold=True)
            if affil:
                if "indonesia" not in affil.lower():
                    affil = f"{affil}, Indonesia"
                p_aff = self.doc.add_paragraph()
                p_aff.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_aff.paragraph_format.space_after = Pt(2 if email else 10)
                p_aff.paragraph_format.line_spacing = 1.0
                self._set_run_font(p_aff.add_run(affil), size_pt=11, italic=False)
            if email:
                p_em = self.doc.add_paragraph()
                p_em.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_em.paragraph_format.space_after = Pt(10)
                p_em.paragraph_format.line_spacing = 1.0
                self._set_run_font(p_em.add_run(email), size_pt=11, italic=True)

        # 3. Bagian Artikel: ABSTRAK & ABSTRACT, PENDAHULUAN, METODE, HASIL DAN PEMBAHASAN, SIMPULAN
        for sec in self.sections:
            raw_title = (sec.get("title") or "").strip()
            sec_title = self._strip_journal_heading_prefix(raw_title)
            sec_content = sec.get("content", "")
            is_abstract = "abstrak" in sec_title.lower() or "abstract" in sec_title.lower()

            if not is_abstract:
                h_p = self.doc.add_paragraph()
                try:
                    h_p.style = self.doc.styles["Heading 1"]
                except Exception:
                    pass
                h_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                h_p.paragraph_format.space_before = Pt(12)
                h_p.paragraph_format.space_after = Pt(4)
                h_p.paragraph_format.line_spacing = 1.5
                self._set_run_font(h_p.add_run(sec_title.upper()), size_pt=12, bold=True)

            sec_content = self._sanitize_journal_markdown(sec_content, is_abstract=is_abstract)
            self._render_journal_markdown_with_tables(sec_content)

        # 4. DAFTAR PUSTAKA + ZOTERO BIBLIOGRAPHY FIELD (Urut sesuai template jurnal, tetap bisa di-Edit Bibliography di Zotero Word)
        if self.sources:
            h_bib = self.doc.add_paragraph()
            try:
                h_bib.style = self.doc.styles["Heading 1"]
            except Exception:
                pass
            h_bib.alignment = WD_ALIGN_PARAGRAPH.LEFT
            h_bib.paragraph_format.space_before = Pt(14)
            h_bib.paragraph_format.space_after = Pt(6)
            h_bib.paragraph_format.line_spacing = 1.5
            self._set_run_font(h_bib.add_run("DAFTAR PUSTAKA"), size_pt=12, bold=True)

            from docx.oxml import OxmlElement
            from docx.oxml.ns import qn
            from backend.app.citations.turabian import TurabianFormatter

            def _append_z_fld(para, ftype: str, instr_text: str = ""):
                if ftype:
                    r_fc = para.add_run()
                    self._set_run_font(r_fc, size_pt=12)
                    fc = OxmlElement("w:fldChar")
                    fc.set(qn("w:fldCharType"), ftype)
                    r_fc._r.append(fc)
                if instr_text:
                    r_in = para.add_run()
                    self._set_run_font(r_in, size_pt=12)
                    it = OxmlElement("w:instrText")
                    it.set(qn("xml:space"), "preserve")
                    it.text = instr_text
                    r_in._r.append(it)

            sorted_sources = sorted(self.sources, key=self._classify_journal_bib_group)
            for idx_b, s_item in enumerate(sorted_sources):
                p = self.doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.line_spacing = 1.15
                p.paragraph_format.left_indent = Cm(1.0)
                p.paragraph_format.first_line_indent = Cm(-1.0)
                p.paragraph_format.space_after = Pt(4)
                if idx_b == 0:
                    _append_z_fld(p, "begin")
                    bibl_instr = (
                        " ADDIN Mendeley Bibliography CSL_BIBLIOGRAPHY "
                        if self._is_mendeley_citation_mode()
                        else ' ADDIN ZOTERO_BIBL {"uncited":[],"omitted":[],"custom":[]} CSL_BIBLIOGRAPHY '
                    )
                    _append_z_fld(p, "", bibl_instr)
                    _append_z_fld(p, "separate")
                bib_entry = self._clean_journal_bib_entry(TurabianFormatter.generate_bibliography_entry(s_item))
                self._add_formatted_runs(p, bib_entry, fn_map={}, size_pt=12, allow_doi=True)
                if idx_b == len(sorted_sources) - 1:
                    _append_z_fld(p, "end")

        # Pertahankan mekanisme footnote & Zotero/Mendeley sesuai jalur aktif proyek
        self._attach_footnotes_part()
        self._inject_citation_doc_prefs()

        out_dir = os.path.dirname(output_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)

        self._apply_academic_ruler_and_headings()
        # Kunci ulang margin, font, spasi, dan format ABSTRAK/ABSTRACT sesuai template jurnal
        self._apply_journal_template_formatting()
        self.doc.save(output_path)
        return output_path
