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


class AcademicLayoutMixin:
    @staticmethod
    def _clear_section_header_footer(section):
        section.different_first_page_header_footer = False
        for hdr in (section.header, section.first_page_header):
            hdr.is_linked_to_previous = False
            for p in hdr.paragraphs:
                p.text = ""
        for ftr in (section.footer, section.first_page_footer):
            ftr.is_linked_to_previous = False
            for p in ftr.paragraphs:
                p.text = ""

    @staticmethod
    def _apply_bottom_center_page_number(section, start_at: int = 1):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Pt

        section.different_first_page_header_footer = False
        section.header.is_linked_to_previous = False
        section.footer.is_linked_to_previous = False

        # Set format angka Arab (decimal) dan mulai dari halaman 1 pada Bab I
        sectPr = section._sectPr
        for old_pg in sectPr.findall(qn("w:pgNumType")):
            sectPr.remove(old_pg)
        pgNumType = OxmlElement("w:pgNumType")
        pgNumType.set(qn("w:fmt"), "decimal")
        if start_at is not None:
            pgNumType.set(qn("w:start"), str(start_at))
        sectPr.append(pgNumType)

        footer = section.footer
        p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
        p.text = ""
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

        run = p.add_run()
        run.font.name = "Times New Roman"
        run.font.size = Pt(12)

        fldChar1 = OxmlElement("w:fldChar")
        fldChar1.set(qn("w:fldCharType"), "begin")
        instrText = OxmlElement("w:instrText")
        instrText.set(qn("xml:space"), "preserve")
        instrText.text = " PAGE "
        fldChar2 = OxmlElement("w:fldChar")
        fldChar2.set(qn("w:fldCharType"), "separate")
        fldChar3 = OxmlElement("w:fldChar")
        fldChar3.set(qn("w:fldCharType"), "end")

        r = run._r
        r.append(fldChar1)
        r.append(instrText)
        r.append(fldChar2)
        r.append(fldChar3)

    def _set_run_font(
        self,
        run,
        size_pt: int = 12,
        bold: bool = False,
        italic: bool = False,
        superscript: bool = False,
    ):
        run.font.name = "Times New Roman"
        run.font.size = Pt(size_pt)
        run.bold = bold
        run.italic = italic
        run.font.superscript = superscript

    def _build_cover_page(self):
        dtype = (self.project.get("doc_type") or "skripsi").lower().strip()
        doc_label = "MAKALAH" if dtype == "makalah" else "SKRIPSI"

        # 1. Jenis Dokumen (SKRIPSI / MAKALAH)
        p_type = self.doc.add_paragraph()
        p_type.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_type.paragraph_format.space_after = Pt(14)
        self._set_run_font(p_type.add_run(doc_label), size_pt=14, bold=True)

        # 2. Judul Karya Ilmiah
        p_title = self.doc.add_paragraph()
        p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_title.paragraph_format.line_spacing = 1.5
        p_title.paragraph_format.space_after = Pt(18)
        self._set_run_font(p_title.add_run((self.project.get("title") or "JUDUL PENELITIAN").upper()), size_pt=14, bold=True)

        # 3. Keterangan Tujuan Penyusunan (khusus Makalah / Skripsi)
        course_name = (self.project.get("course_name") or "").strip()
        if dtype == "makalah" or course_name:
            sub_desc = (
                f"Disusun untuk Memenuhi Tugas Mata Kuliah {course_name}"
                if course_name
                else "Disusun untuk Memenuhi Tugas Terstruktur Mata Kuliah"
            )
            p_sub = self.doc.add_paragraph()
            p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_sub.paragraph_format.line_spacing = 1.3
            p_sub.paragraph_format.space_after = Pt(18)
            self._set_run_font(p_sub.add_run(sub_desc), size_pt=12)

        # 4. Logo Institusi (Proporsional sesuai ukuran pedoman sampul)
        logo_file = (self.project.get("cover_logo") or "uin_satu_default.png").strip()
        logo_path = os.path.join("backend", "data", "cover_logos", os.path.basename(logo_file))
        if not os.path.exists(logo_path):
            fallback_logo = os.path.join("backend", "data", "cover_logos", "uin_satu_default.png")
            logo_path = fallback_logo if os.path.exists(fallback_logo) else ""

        if logo_path and os.path.exists(logo_path):
            try:
                target_cm = float(self.project.get("cover_logo_size_cm") or 7.01)
                target_cm = max(2.0, min(10.0, target_cm))
                from PIL import Image
                with Image.open(logo_path) as im:
                    w_px, h_px = im.size
                if w_px >= h_px and w_px > 0:
                    width_cm = target_cm
                    height_cm = target_cm * (h_px / w_px)
                elif h_px > 0:
                    height_cm = target_cm
                    width_cm = target_cm * (w_px / h_px)
                else:
                    width_cm = height_cm = target_cm

                p_logo = self.doc.add_paragraph()
                p_logo.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_logo.paragraph_format.space_before = Pt(8)
                p_logo.paragraph_format.space_after = Pt(18)
                run_logo = p_logo.add_run()
                run_logo.add_picture(logo_path, width=Cm(width_cm), height=Cm(height_cm))
            except Exception as e:
                print("Gagal menyisipkan logo sampul:", e)

        # 5. Identitas Penulis (Nama & NIM)
        author = (self.project.get("author_name") or "").strip()
        nim = (self.project.get("student_id") or "").strip()
        if author or nim:
            p_by = self.doc.add_paragraph()
            p_by.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_by.paragraph_format.space_before = Pt(8)
            p_by.paragraph_format.space_after = Pt(4)
            self._set_run_font(p_by.add_run("Disusun Oleh:"), size_pt=12)

            if author:
                p_author = self.doc.add_paragraph()
                p_author.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_author.paragraph_format.space_after = Pt(2)
                self._set_run_font(p_author.add_run(author), size_pt=12, bold=True)

            if nim:
                p_nim = self.doc.add_paragraph()
                p_nim.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_nim.paragraph_format.space_after = Pt(16)
                self._set_run_font(p_nim.add_run(f"NIM. {nim}"), size_pt=12)

        # 6. Dosen Pengampu (Makalah) / Dosen Pembimbing (Skripsi)
        adv1 = (self.project.get("advisor_1") or "").strip()
        adv2 = (self.project.get("advisor_2") or "").strip()
        if adv1 or adv2:
            p_adv_lbl = self.doc.add_paragraph()
            p_adv_lbl.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_adv_lbl.paragraph_format.space_before = Pt(6)
            p_adv_lbl.paragraph_format.space_after = Pt(4)
            lbl_text = "Dosen Pengampu:" if dtype == "makalah" else "Dosen Pembimbing:"
            self._set_run_font(p_adv_lbl.add_run(lbl_text), size_pt=12)

            if adv1:
                p_adv1 = self.doc.add_paragraph()
                p_adv1.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_adv1.paragraph_format.space_after = Pt(2)
                self._set_run_font(p_adv1.add_run(adv1), size_pt=12, bold=True)
            if adv2:
                p_adv2 = self.doc.add_paragraph()
                p_adv2.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_adv2.paragraph_format.space_after = Pt(12)
                self._set_run_font(p_adv2.add_run(adv2), size_pt=12, bold=True)

        # 7. Identitas Program Studi, Fakultas, Universitas, Kota, Tahun
        inst_lines = [
            self.project.get("study_program") or "PROGRAM STUDI HUKUM EKONOMI SYARIAH",
            self.project.get("faculty") or "FAKULTAS SYARIAH DAN ILMU HUKUM",
            self.project.get("university") or "UNIVERSITAS ISLAM NEGERI SAYYID ALI RAHMATULLAH TULUNGAGUNG",
            self.project.get("city") or "TULUNGAGUNG",
            self.project.get("month_year") or "2026",
        ]
        inst_lines = [str(line).strip().upper() for line in inst_lines if line and str(line).strip()]
        if inst_lines:
            p_inst = self.doc.add_paragraph()
            p_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_inst.paragraph_format.space_before = Pt(24)
            p_inst.paragraph_format.line_spacing = 1.35
            self._set_run_font(p_inst.add_run("\n".join(inst_lines)), size_pt=12, bold=True)

        self._clear_section_header_footer(self.doc.sections[0])
        body_section = self.doc.add_section(WD_SECTION.NEW_PAGE)
        body_section.top_margin = self.doc.sections[0].top_margin
        body_section.bottom_margin = self.doc.sections[0].bottom_margin
        body_section.left_margin = self.doc.sections[0].left_margin
        body_section.right_margin = self.doc.sections[0].right_margin
        self._apply_bottom_center_page_number(body_section, start_at=1)

    def _format_bibliography_entry(self, src: Dict[str, Any]) -> str:
        authors = src.get("authors") or []
        author_names = []
        for a in authors:
            if isinstance(a, dict):
                fam = (a.get("family") or "").strip()
                giv = (a.get("given") or "").strip()
                if fam and giv:
                    author_names.append(f"{fam}, {giv}")
                elif fam or giv:
                    author_names.append(fam or giv)
            elif isinstance(a, str) and a.strip():
                author_names.append(a.strip())

        author_str = ", ".join(author_names) if author_names else "Anonim"
        year = src.get("year") or "t.t."
        title = (src.get("title") or "Tanpa Judul").rstrip(".")
        stype = (src.get("type") or "").lower()
        if stype in ("statute", "legislation", "regulation"):
            title = (src.get("title") or "Peraturan Perundang-undangan").rstrip(".")
            venue = (src.get("venue") or "").strip()
            parts = [f"Republik Indonesia.", f"{title}."]
            if venue:
                parts.append(f"{venue}.")
            if src.get("url"):
                parts.append(src["url"])
            return " ".join(parts)

        city = (src.get("city") or "").strip()
        publisher = (src.get("publisher") or "").strip()
        if stype in ("book", "monograph", "edited-book", "reference-book") or (not src.get("venue") and publisher):
            venue = f"{city}: {publisher}" if (city and publisher and ":" not in publisher) else (publisher or city)
        else:
            venue = src.get("venue") or publisher or ""
        vol = src.get("volume")
        issue = src.get("issue")

        pub_detail = venue
        if vol:
            pub_detail += f", Vol. {vol}"
        if issue:
            pub_detail += f" No. {issue}"

        parts = [f"{author_str}. ({year}).", f"{title}."]
        if pub_detail:
            parts.append(f"{pub_detail}.")
        if src.get("url"):
            parts.append(src["url"])
        return " ".join(parts)

    def _apply_academic_ruler_and_headings(self):
        """Terapkan margin 3/3/4/3 cm, Heading 1/2/3 untuk TOC otomatis, dan posisi ruler akademik."""
        from docx.shared import Cm, Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        for sec in self.doc.sections:
            sec.top_margin = Cm(3.0)
            sec.bottom_margin = Cm(3.0)
            sec.left_margin = Cm(4.0)
            sec.right_margin = Cm(3.0)

        normal_st = self.doc.styles["Normal"]
        normal_st.font.name = "Times New Roman"
        normal_st.font.size = Pt(12)
        normal_st.font.color.rgb = RGBColor(0, 0, 0)
        normal_st.paragraph_format.line_spacing = 1.5

        h1_st = self.doc.styles["Heading 1"]
        h1_st.font.name = "Times New Roman"
        h1_st.font.size = Pt(14)
        h1_st.font.bold = True
        h1_st.font.color.rgb = RGBColor(0, 0, 0)
        h1_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        h1_st.paragraph_format.left_indent = Cm(0.0)
        h1_st.paragraph_format.first_line_indent = Cm(0.0)
        h1_st.paragraph_format.space_before = Pt(0)
        h1_st.paragraph_format.space_after = Pt(12)
        h1_st.paragraph_format.keep_with_next = True

        h2_st = self.doc.styles["Heading 2"]
        h2_st.font.name = "Times New Roman"
        h2_st.font.size = Pt(12)
        h2_st.font.bold = True
        h2_st.font.color.rgb = RGBColor(0, 0, 0)
        h2_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        h2_st.paragraph_format.left_indent = Cm(0.0)
        h2_st.paragraph_format.first_line_indent = Cm(0.0)
        h2_st.paragraph_format.space_before = Pt(10)
        h2_st.paragraph_format.space_after = Pt(4)
        h2_st.paragraph_format.keep_with_next = True

        h3_st = self.doc.styles["Heading 3"]
        h3_st.font.name = "Times New Roman"
        h3_st.font.size = Pt(12)
        h3_st.font.bold = True
        h3_st.font.color.rgb = RGBColor(0, 0, 0)
        h3_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        h3_st.paragraph_format.left_indent = Cm(1.0)
        h3_st.paragraph_format.first_line_indent = Cm(0.0)
        h3_st.paragraph_format.space_before = Pt(6)
        h3_st.paragraph_format.space_after = Pt(2)
        h3_st.paragraph_format.keep_with_next = True

        def _style_runs(p, size_pt=12, bold=None):
            for r in p.runs:
                if r.text:
                    r.text = re.sub(r"\s*\[\^[a-zA-Z0-9_-]+\]", "", r.text)
                    r.text = re.sub(r"\bKppu\b", "KPPU", r.text)
                r.font.name = "Times New Roman"
                r.font.size = Pt(size_pt)
                r.font.color.rgb = RGBColor(0, 0, 0)
                if bold is not None:
                    r.font.bold = bold

        def _set_ruler(p, left_cm=0.0, first_cm=0.0, align=None, sb=0, sa=0, ls=1.5):
            pf = p.paragraph_format
            pf.left_indent = Cm(left_cm)
            pf.first_line_indent = Cm(first_cm)
            pf.right_indent = Cm(0.0)
            pf.space_before = Pt(sb)
            pf.space_after = Pt(sa)
            pf.line_spacing = ls
            if align is not None:
                p.alignment = align

        in_body = False
        in_bib = False
        level = "subbab"

        for p in self.doc.paragraphs:
            txt = p.text.strip()
            if not txt:
                continue

            m_bab = re.match(r"^(BAB\s+[IVXLC]+)\s+([^.!?]{2,65})$", txt, flags=re.IGNORECASE) if len(txt.split()) <= 8 else None
            if m_bab:
                in_body = True
                in_bib = False
                level = "subbab"
                p.style = self.doc.styles["Heading 1"]
                for r in list(p.runs):
                    r._r.getparent().remove(r._r)
                r1 = p.add_run(m_bab.group(1).upper())
                r1.add_break()
                p.add_run(m_bab.group(2).upper())
                _style_runs(p, size_pt=14, bold=True)
                _set_ruler(p, 0.0, 0.0, WD_ALIGN_PARAGRAPH.CENTER, 0, 12, 1.15)
                continue

            if txt.upper() == "DAFTAR PUSTAKA":
                in_body = True
                in_bib = True
                level = "bib"
                p.style = self.doc.styles["Heading 1"]
                _style_runs(p, size_pt=14, bold=True)
                _set_ruler(p, 0.0, 0.0, WD_ALIGN_PARAGRAPH.CENTER, 0, 12, 1.15)
                continue

            if txt.upper() == "LAMPIRAN-LAMPIRAN":
                in_body = True
                in_bib = False
                level = "appendix"
                p.style = self.doc.styles["Heading 1"]
                _style_runs(p, size_pt=14, bold=True)
                _set_ruler(p, 0.0, 0.0, WD_ALIGN_PARAGRAPH.CENTER, 0, 12, 1.15)
                continue

            if not in_body:
                continue

            if in_bib:
                p.style = self.doc.styles["Normal"]
                _style_runs(p, size_pt=12, bold=False)
                _set_ruler(p, 1.25, -1.25, WD_ALIGN_PARAGRAPH.JUSTIFY, 0, 6, 1.15)
                continue

            if level == "appendix" and re.match(r"^Lampiran\s+\d+\s*[:\.\-]", txt, flags=re.IGNORECASE):
                p.style = self.doc.styles["Heading 2"]
                _style_runs(p, size_pt=12, bold=True)
                _set_ruler(p, 0.0, 0.0, WD_ALIGN_PARAGRAPH.LEFT, 10, 4, 1.5)
                continue

            # Jangan timpa format gambar tertanam atau keterangan gambar
            if p._element.xpath(".//w:drawing") or txt.startswith("Keterangan:") or txt.startswith("Berkas:"):
                continue

            # Sub-sub-bab angka Skripsi (misal: 1.4.1 Manfaat Teoretis)
            if re.match(r"^\d+\.\d+\.\d+\.?\s+\S+", txt) and len(txt) <= 100:
                level = "subsubbab"
                p.style = self.doc.styles["Heading 3"]
                _style_runs(p, size_pt=12, bold=True)
                _set_ruler(p, 0.0, 0.0, WD_ALIGN_PARAGRAPH.LEFT, 8, 3, 1.5)
                continue

            # Sub-bab huruf Makalah (A. ...) atau angka Skripsi (1.1 ...) termasuk judul sub-bab panjang dari Rumusan Masalah
            _is_letter_sub = bool(re.match(r"^[A-E]\.\s+\S+", txt)) and len(txt) <= 240 and not txt.endswith((".", "!"))
            _is_num_sub = bool(re.match(r"^\d+\.\d+\.?\s+\S+", txt)) and len(txt) <= 240 and not txt.endswith((".", "?", "!"))
            if _is_letter_sub or _is_num_sub:
                # Jika judul sub-bab masih berbentuk kalimat tanya ('A. Bagaimana ...?'), otomatis ubah ke kalimat pernyataan baku
                m_qsub = re.match(r"^([A-E]\.|\d+\.\d+\.?)\s+(.+)$", txt)
                if m_qsub and (txt.endswith("?") or re.match(r"^(?:Bagaimanakah|Bagaimana|Apakah|Apa|Mengapakah|Mengapa|Sejauh\s+mana)\s+", m_qsub.group(2), flags=re.IGNORECASE)):
                    from backend.app.writing.prompt_rules_mixin import PromptRulesMixin
                    clean_sub = PromptRulesMixin._rq_to_subheading_title(m_qsub.group(2))
                    if clean_sub:
                        for r in list(p.runs):
                            r._r.getparent().remove(r._r)
                        p.add_run(f"{m_qsub.group(1)} {clean_sub}")
                level = "subbab"
                p.style = self.doc.styles["Heading 2"]
                _style_runs(p, size_pt=12, bold=True)
                _set_ruler(p, 0.0, 0.0, WD_ALIGN_PARAGRAPH.LEFT, 10, 4, 1.5)
                continue

            is_num = bool(re.match(r"^\d+\.\s+\S+", txt))
            if is_num and len(txt) <= 75 and not txt.endswith((".", "?", "!")):
                level = "subsubbab"
                p.style = self.doc.styles["Heading 3"]
                _style_runs(p, size_pt=12, bold=True)
                _set_ruler(p, 0.5, 0.0, WD_ALIGN_PARAGRAPH.LEFT, 6, 2, 1.5)
                continue

            p.style = self.doc.styles["Normal"]
            _style_runs(p, size_pt=12, bold=False)
            if is_num:
                _set_ruler(p, 0.75, -0.50, WD_ALIGN_PARAGRAPH.JUSTIFY, 0, 3, 1.5)
            elif re.match(r"^[a-z]\.\s+\S+", txt):
                _set_ruler(p, 1.25, -0.50, WD_ALIGN_PARAGRAPH.JUSTIFY, 0, 3, 1.5)
            else:
                _set_ruler(p, 0.0, 1.25, WD_ALIGN_PARAGRAPH.JUSTIFY, 0, 4, 1.5)

    def _build_bibliography(self):
        if not self.sources:
            return

        self.doc.add_page_break()
        h_p = self.doc.add_paragraph()
        h_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        h_p.paragraph_format.space_after = Pt(14)
        self._set_run_font(h_p.add_run("DAFTAR PUSTAKA"), size_pt=14, bold=True)

        sorted_sources = sorted(
            self.sources,
            key=lambda s: str((s.get("authors") or [{}])[0]).lower() if s.get("authors") else (s.get("title") or "").lower(),
        )

        from backend.app.citations.turabian import TurabianFormatter
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        def _append_fld_char(para, ftype: str, instr: str = ""):
            r = para.add_run()
            if instr:
                it = OxmlElement("w:instrText")
                it.set(qn("xml:space"), "preserve")
                it.text = instr
                r._r.append(it)
            else:
                fc = OxmlElement("w:fldChar")
                fc.set(qn("w:fldCharType"), ftype)
                r._r.append(fc)

        for idx_b, src in enumerate(sorted_sources):
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.line_spacing = 1.5
            p.paragraph_format.left_indent = Cm(1.25)
            p.paragraph_format.first_line_indent = Cm(-1.25)
            p.paragraph_format.space_after = Pt(6)
            if idx_b == 0:
                _append_fld_char(p, "begin")
                bibl_instr = (
                    " ADDIN Mendeley Bibliography CSL_BIBLIOGRAPHY "
                    if self._is_mendeley_citation_mode()
                    else ' ADDIN ZOTERO_BIBL {"uncited":[],"omitted":[],"custom":[]} CSL_BIBLIOGRAPHY '
                )
                _append_fld_char(p, "", bibl_instr)
                _append_fld_char(p, "separate")
            bib_text = TurabianFormatter.generate_bibliography_entry(src)
            self._add_formatted_runs(p, bib_text, fn_map={}, size_pt=12, allow_doi=True)
            if idx_b == len(sorted_sources) - 1:
                _append_fld_char(p, "end")

    def _build_skripsi_appendices(self):
        """Membangun bagian akhir standar Skripsi: LAMPIRAN-LAMPIRAN (Output Data, Transkrip, Bagan, Berkas Administrasi, & Daftar Riwayat Hidup)."""
        self.doc.add_page_break()
        h_p = self.doc.add_paragraph()
        h_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        h_p.paragraph_format.space_after = Pt(14)
        self._set_run_font(h_p.add_run("LAMPIRAN-LAMPIRAN"), size_pt=14, bold=True)

        from backend.app.services.stats.appendix_map import compute_skripsi_appendix_map

        ri_items = self.project.get("research_inputs") or []
        if not isinstance(ri_items, list):
            ri_items = []

        mapped_entries = compute_skripsi_appendix_map(ri_items)
        lamp_num = 1

        def _add_lampiran_heading(title_text: str, page_break: bool = False, fixed_num: int | None = None):
            nonlocal lamp_num
            use_num = fixed_num if fixed_num is not None else lamp_num
            lamp_num = max(lamp_num, use_num) + 1
            if page_break:
                self.doc.add_page_break()
            hp = self.doc.add_paragraph()
            hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            hp.paragraph_format.space_before = Pt(10)
            hp.paragraph_format.space_after = Pt(6)
            self._set_run_font(hp.add_run(f"Lampiran {use_num}: {title_text}"), size_pt=12, bold=True)

        # 1..3. Render seluruh Lampiran Data, Transkrip & Bagan/Gambar sesuai peta nomor resmi yang sama dengan Bab II-IV
        for entry in mapped_entries:
            _add_lampiran_heading(entry["title"], page_break=(entry["number"] > 1), fixed_num=entry["number"])
            for it in entry["items"]:
                md = (it.get("markdown") or "").strip()
                if md:
                    self._render_markdown_content(md)

        # 4. Lampiran Berkas Administrasi Penelitian (Placeholder rapi siap tempel scan resmi)
        _add_lampiran_heading("Berkas Administrasi Penelitian (Surat Izin, Surat Selesai Penelitian, dan Kartu Bimbingan)", page_break=(lamp_num > 1))
        p_adm = self.doc.add_paragraph()
        p_adm.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p_adm.paragraph_format.space_after = Pt(6)
        self._set_run_font(
            p_adm.add_run(
                "Halaman ini disediakan untuk melampirkan pindaian (scan) dokumen resmi administrasi skripsi: "
                "(1) Surat Permohonan & Izin Penelitian, (2) Surat Keterangan Selesai Penelitian dari Lokasi/Instansi, "
                "(3) Kartu Kendali / Berita Acara Bimbingan Skripsi, serta (4) Surat Pernyataan Keaslian Tulisan."
            ),
            size_pt=11,
            italic=True,
        )

        # 5. Lampiran Terakhir: Daftar Riwayat Hidup (Curriculum Vitae) Penulis
        _add_lampiran_heading("Daftar Riwayat Hidup Penulis", page_break=True)
        cv_rows = [
            ("Nama Lengkap", self.project.get("author_name") or "[Nama Lengkap Penulis]"),
            ("NIM / Nomor Induk", self.project.get("student_id") or "[NIM Mahasiswa]"),
            ("Program Studi", self.project.get("study_program") or "[Program Studi]"),
            ("Fakultas", self.project.get("faculty") or "[Fakultas]"),
            ("Perguruan Tinggi", self.project.get("university") or "[Nama Perguruan Tinggi]"),
            ("Kota / Domisili", self.project.get("city") or "[Kota]"),
            ("Judul Skripsi", self.project.get("title") or "[Judul Skripsi]"),
            ("Pembimbing I", self.project.get("advisor_1") or "[Nama Dosen Pembimbing I]"),
            ("Pembimbing II", self.project.get("advisor_2") or "-"),
        ]
        cv_tbl = self.doc.add_table(rows=len(cv_rows), cols=2)
        try:
            cv_tbl.style = "Table Grid"
        except Exception:
            pass
        for r_idx, (k_lbl, v_val) in enumerate(cv_rows):
            c0 = cv_tbl.cell(r_idx, 0)
            c1 = cv_tbl.cell(r_idx, 1)
            c0.width = Cm(4.8)
            c1.width = Cm(9.2)
            p0 = c0.paragraphs[0]
            p0.paragraph_format.space_before = Pt(3)
            p0.paragraph_format.space_after = Pt(3)
            p0.paragraph_format.line_spacing = 1.15
            self._set_run_font(p0.add_run(k_lbl), size_pt=11, bold=True)
            p1 = c1.paragraphs[0]
            p1.paragraph_format.space_before = Pt(3)
            p1.paragraph_format.space_after = Pt(3)
            p1.paragraph_format.line_spacing = 1.15
            self._set_run_font(p1.add_run(str(v_val)), size_pt=11, bold=False)
