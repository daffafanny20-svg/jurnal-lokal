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
from .footnotes_mixin import WML_NS


class MarkdownMixin:
    @staticmethod
    def _clean_latex_inline(text: str) -> str:
        """Bersihkan sintaks LaTeX inline ($X_1$, $R^2$, $\\eta_p^2 = 0,7289$, $[0,905, 0,948]$, $\\text{...}$) agar tampil rapi di Word."""
        if "$" not in text:
            return text

        def _fmt_math(m):
            inner = m.group(1)
            inner = re.sub(r"\\text\{([^}]*)\}", r"\1", inner)
            inner = inner.replace(r"\%", "%").replace(r"\_", "_")
            inner = re.sub(r"\\eta_p\^2|\\eta\^2", "ηp²", inner)
            inner = re.sub(r"\\alpha\b", "α", inner)
            inner = re.sub(r"\\beta\b", "β", inner)
            inner = re.sub(r"\\pm\b", "±", inner)
            inner = re.sub(r"\\times\b", "×", inner)
            inner = re.sub(r"\\leq\b", "≤", inner)
            inner = re.sub(r"\\geq\b", "≥", inner)
            inner = re.sub(r"\^2\b", "²", inner)
            inner = re.sub(r"([A-Za-z])_\{?(\d+)\}?", r"\1\2", inner)
            inner = re.sub(r"\\[a-zA-Z]+", "", inner)
            inner = inner.replace("{", "").replace("}", "")
            return re.sub(r"\s+", " ", inner).strip()

        return re.sub(r"\$([^$\n]{1,600})\$", _fmt_math, text)

    def _add_formatted_runs(
        self,
        paragraph,
        text: str,
        fn_map: Optional[Dict[str, str]] = None,
        size_pt: int = 12,
        base_bold: bool = False,
        allow_doi: bool = False,
    ):
        """Merender teks berformat serta menyisipkan native Word footnote pada penanda [^1]."""
        fn_map = fn_map or {}
        text = self._clean_latex_inline(text)
        # Hapus sisa path URL aset internal & URL DOI mentah jika LLM menyebutkannya di tengah kalimat narasi (bukan Daftar Pustaka)
        text = re.sub(r"\s*\(?/static/project_assets/[^\s)\]]+\)?", "", text)
        if not allow_doi and not text.strip().startswith("http"):
            text = re.sub(r",?\s*\(?https?://(?:dx\.)?doi\.org/[^\s,;)\]]+\)?", "", text, flags=re.IGNORECASE)
        if (str((getattr(self, "project", None) or {}).get("doc_type") or "").lower().strip()) == "jurnal":
            text = re.sub(r"\(\s*lihat\s+Lampiran\s+\d+\s*\)", "(lihat Tabel 1)", text, flags=re.IGNORECASE)
            text = re.sub(r"\(\s*selengkapnya\s+pada\s+Lampiran\s+\d+\s*\)", "(selengkapnya pada Tabel 1)", text, flags=re.IGNORECASE)
            text = re.sub(r"\bLampiran\s+\d+\b", "Tabel 1", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(No|UU|PP|Pasal),\s*karena\s+", r"\1. ", text)
        text = re.sub(r"^([A-Z]),\s*karena\s+([a-z])", lambda m: f"{m.group(1)}. {m.group(2).upper()}", text)
        # Normalisasi sisa teks rusak 'pilihan itu3, hlm. 41.' atau 'pilihan itu, hlm. 41.' -> native footnote
        def _recover_broken_inline_cite(m):
            src_num = m.group(1) or "1"
            pg_num = m.group(2)
            # Cocokkan otomatis sumber Undang-Undang jika kalimat menyebut Undang-Undang / UU No.
            span_start = max(0, m.start() - 180)
            ctx_before = text[span_start:m.start()]
            if not m.group(1) and self.sources:
                if re.search(r"(Undang-Undang|UU\s+No)", ctx_before, re.I):
                    for idx_s, s_obj in enumerate(self.sources, start=1):
                        if "undang-undang" in (s_obj.get("title") or "").lower():
                            src_num = str(idx_s)
                            break
                elif re.search(r"BASYARNAS", ctx_before, re.I):
                    for idx_s, s_obj in enumerate(self.sources, start=1):
                        if "basyarnas" in (s_obj.get("title") or "").lower():
                            src_num = str(idx_s)
                            break
                elif re.search(r"pengadilan\s+negeri|eksekusi", ctx_before, re.I):
                    for idx_s, s_obj in enumerate(self.sources, start=1):
                        if "kewenangan" in (s_obj.get("title") or "").lower() or "pasal 3" in (s_obj.get("title") or "").lower():
                            src_num = str(idx_s)
                            break
            return f"[^{src_num}|{pg_num}]"

        # Gabungkan pola '[^1] (hlm. 41)' atau '[^1] [hlm. 41]' menjadi '[^1|41]' agar (hlm. 41) tidak tertinggal di body
        text = re.sub(r"\[\^(\d+)\]\s*[\(\[]\s*(?:hlm|hal)\.?\s*([0-9\-]+)\s*[\)\]]", r"[^\1|\2]", text, flags=re.IGNORECASE)
        # Tangkap juga sisa '(hlm. 41)' yang berdiri sendiri setelah kalimat sebelum titik
        text = re.sub(r"\s*[\(\[]\s*(?:hlm|hal)\.?\s*([0-9\-]+)\s*[\)\]](?=[\.,;:\s]|$)", "", text, flags=re.IGNORECASE)
        text = re.sub(r"(?<=[a-zA-Z\),])(\d+)?\s*,\s*(?:hlm|hal)\.?\s*([0-9\-]+)(?=[\.,;:\s]|$)", _recover_broken_inline_cite, text, flags=re.IGNORECASE)
        text = re.sub(r"\[\^?(\d+)\s*,\s*(?:hlm|hal)\.?\s*([0-9\-]+)\]", r"[^\1|\2]", text, flags=re.IGNORECASE)
        # Rapikan spasi ganda sebelum tanda baca akibat penghapusan penanda halaman
        text = re.sub(r"\s+([.,;:])", r"\1", text)
        tokens = re.split(r"(\[\^\d+(?:\|[0-9\-]+)?\]|\*\*.*?\*\*|\*[^\*]+?\*)", text)
        for idx, token in enumerate(tokens):
            if not token:
                continue
            m_fn_tok = re.fullmatch(r"\[\^(\d+)(?:\|([0-9\-]+))?\]", token)
            if m_fn_tok:
                local_num = m_fn_tok.group(1)
                inline_pg = m_fn_tok.group(2) or ""
                raw_mapped = (fn_map.get(local_num) or "").strip()
                is_uu_mapped = bool(re.search(r"\b(Undang-Undang|UU\s+No|Peraturan\s+Pemerintah|Peraturan\s+Presiden|Peraturan\s+Menteri|Peraturan\s+Komisi|Peraturan\s+KPPU)\b", raw_mapped, flags=re.IGNORECASE))
                missing_hlm = bool(raw_mapped and not is_uu_mapped and not re.search(r"\b(?:hlm|hal)\.?\s*\d+", raw_mapped, flags=re.IGNORECASE))
                m_old_pg = re.search(r"(?:hlm|hal)\.?\s*([0-9\-]+)", raw_mapped, flags=re.IGNORECASE)
                eff_pg = inline_pg or (m_old_pg.group(1) if m_old_pg else "")
                prev_chunk = "".join(t for t in tokens[:idx] if not t.startswith("[^"))
                last_sentence = re.split(r"(?<=[.!?])\s+", prev_chunk.strip())[-1] if prev_chunk.strip() else text
                if self.sources or inline_pg or not raw_mapped or missing_hlm or re.match(r"^Sumber\s+referensi\s+ke-?\d+", raw_mapped, flags=re.IGNORECASE):
                    fn_text = self._resolve_source_footnote(int(local_num), eff_pg, context_text=last_sentence)
                else:
                    fn_text = raw_mapped
                fn_id = self._register_native_footnote(fn_text)
                run = paragraph.add_run()
                self._set_run_font(run, size_pt=size_pt, bold=base_bold, superscript=True)
                ref_el = parse_xml(f'<w:footnoteReference xmlns:w="{WML_NS}" w:id="{fn_id}"/>')
                run._r.append(ref_el)
            elif token.startswith("**") and token.endswith("**") and len(token) > 4:
                run = paragraph.add_run(token[2:-2])
                self._set_run_font(run, size_pt=size_pt, bold=True)
            elif token.startswith("*") and token.endswith("*") and len(token) > 2:
                run = paragraph.add_run(token[1:-1])
                self._set_run_font(run, size_pt=size_pt, bold=base_bold, italic=True)
            else:
                run = paragraph.add_run(token)
                self._set_run_font(run, size_pt=size_pt, bold=base_bold)

    def _resolve_asset_image_path(self, img_url: str) -> str:
        """Petakan URL /static/project_assets/... ke path file lokal yang valid."""
        clean = (img_url or "").strip().split("?")[0]
        if not clean:
            return ""
        if os.path.isabs(clean) and os.path.exists(clean):
            return clean
        rel = clean.lstrip("/").replace("/", os.sep)
        cwd = os.getcwd()
        candidates = [
            os.path.join(cwd, rel),
            os.path.join(cwd, "backend", rel),
            os.path.join(cwd, "frontend", rel),
        ]
        if rel.startswith("static" + os.sep):
            sub = rel[len("static" + os.sep):]
            backend_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
            candidates.extend([
                os.path.join(cwd, "backend", "data", sub),
                os.path.join(backend_root, "data", sub),
                os.path.join(cwd, "backend", "static", sub),
                os.path.join(cwd, "frontend", "static", sub),
                os.path.join(cwd, "static", sub),
            ])
        for cand in candidates:
            if os.path.exists(cand):
                return cand
        return ""

    def _add_markdown_table(self, table_lines: list[str], fn_map: Dict[str, str]):
        """Konversi blok tabel Markdown menjadi tabel Word asli bergaya akademik."""
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        def _parse_row(row_line: str) -> list[str]:
            stripped = row_line.strip()
            if stripped.startswith("|"):
                stripped = stripped[1:]
            if stripped.endswith("|"):
                stripped = stripped[:-1]
            return [c.strip() for c in stripped.split("|")]

        parsed_rows = [_parse_row(ln) for ln in table_lines if ln.strip()]
        if len(parsed_rows) < 2:
            return

        # Deteksi baris separator (| :--- | :---: |) untuk alignment
        alignments: list = []
        data_rows: list[list[str]] = []
        sep_pattern = re.compile(r"^:?-{2,}:?$")

        for idx, cells in enumerate(parsed_rows):
            if idx == 1 and all(sep_pattern.match(c.replace(" ", "")) or not c for c in cells):
                for c in cells:
                    cs = c.replace(" ", "")
                    if cs.startswith(":") and cs.endswith(":"):
                        alignments.append(WD_ALIGN_PARAGRAPH.CENTER)
                    elif cs.endswith(":"):
                        alignments.append(WD_ALIGN_PARAGRAPH.RIGHT)
                    else:
                        alignments.append(WD_ALIGN_PARAGRAPH.LEFT)
                continue
            data_rows.append(cells)

        if not data_rows:
            return

        n_cols = max(len(r) for r in data_rows)
        table = self.doc.add_table(rows=len(data_rows), cols=n_cols)
        try:
            table.style = "Table Grid"
        except Exception:
            pass

        for r_idx, row_cells in enumerate(data_rows):
            is_header = (r_idx == 0)
            for c_idx in range(n_cols):
                cell_text = row_cells[c_idx] if c_idx < len(row_cells) else ""
                cell = table.cell(r_idx, c_idx)
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.15
                p.paragraph_format.first_line_indent = Cm(0)
                if c_idx < len(alignments):
                    p.alignment = alignments[c_idx]
                else:
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.CENTER

                self._add_formatted_runs(p, cell_text, fn_map=fn_map, size_pt=10, base_bold=is_header)

                if is_header:
                    tcPr = cell._tc.get_or_add_tcPr()
                    shd = OxmlElement("w:shd")
                    shd.set(qn("w:fill"), "F1F5F9")
                    tcPr.append(shd)

        # Beri sedikit jarak setelah tabel
        sp = self.doc.add_paragraph()
        sp.paragraph_format.space_before = Pt(0)
        sp.paragraph_format.space_after = Pt(6)
        sp.paragraph_format.line_spacing = 1.0

    def _render_markdown_content(self, content: str):
        if content and "Rumusan Masalah" in content and "Latar Belakang" in content:
            content = re.sub(r"(?m)^(#+\s*)?[A-Z]\.\s*Latar Belakang\b", "### A. Latar Belakang", content)
            content = re.sub(r"(?m)^(#+\s*)?[A-Z]\.\s*Rumusan Masalah\b", "### B. Rumusan Masalah", content)
            content = re.sub(r"(?m)^(#+\s*)?[A-Z]\.\s*Tujuan Penelitian\b", "### C. Tujuan Penelitian", content)
        body_md, fn_map = self._extract_chapter_footnotes(content)
        body_md = re.sub(r"\s*,\s*(?:hlm\.?|hal\.?|p\.?|pp\.?)\s*\d+(?:\s*[-?]\s*\d+)?(?=\s*(?:\[\^\d+\])?[.,;:!?])", "", body_md, flags=re.IGNORECASE)

        # Hapus duplikasi judul BAB di baris pembuka saja (tidak menyentuh tengah kalimat seperti 1.6 Sistematika)
        raw_lines = body_md.splitlines()
        cleaned_start = []
        started_body = False
        _dup_bab_pat = re.compile(
            r"^(?:#+\s*|\*\*)?(?:BAB\s+[IVX0-9]+(?:\s*[:\-]?\s*.*)?|PENDAHULUAN|TINJAUAN\s+PUSTAKA|METODE\s+PENELITIAN|METODOLOGI\s+PENELITIAN|HASIL\s+PENELITIAN(?:\s+DAN\s+PEMBAHASAN)?|PEMBAHASAN|PENUTUP)(?:\*\*)?\s*$",
            re.IGNORECASE,
        )
        for rl in raw_lines:
            st = rl.strip()
            if not started_body:
                if not st or _dup_bab_pat.match(st):
                    continue
                started_body = True
            cleaned_start.append(rl)
        lines = cleaned_start
        i = 0
        n_lines = len(lines)
        img_pat = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)$")

        while i < n_lines:
            line = lines[i].strip()
            i += 1
            if not line or line == "---" or re.match(r"^(?:-{2,}\s*)?#+\s*Catatan Kaki", line, re.IGNORECASE):
                continue

            # 1. Blok Tabel Markdown (baris berurutan diawali & diakhiri '|')
            if line.startswith("|") and line.endswith("|"):
                tbl_lines = [line]
                while i < n_lines:
                    nxt = lines[i].strip()
                    if nxt.startswith("|") and nxt.endswith("|"):
                        tbl_lines.append(nxt)
                        i += 1
                    else:
                        break
                self._add_markdown_table(tbl_lines, fn_map=fn_map)
                continue

            # 2. Gambar Lampiran Markdown (![alt](url))
            m_img = img_pat.match(line)
            if m_img:
                alt_txt, img_url = m_img.group(1).strip(), m_img.group(2).strip()
                local_img = self._resolve_asset_image_path(img_url)
                if local_img:
                    p_img = self.doc.add_paragraph()
                    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p_img.paragraph_format.space_before = Pt(6)
                    p_img.paragraph_format.space_after = Pt(4)
                    p_img.paragraph_format.first_line_indent = Cm(0)
                    try:
                        p_img.add_run().add_picture(local_img, width=Cm(13.0))
                    except Exception:
                        self._add_formatted_runs(p_img, f"[Gambar: {alt_txt or img_url}]", fn_map=fn_map, size_pt=11)
                else:
                    p_miss = self.doc.add_paragraph()
                    p_miss.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p_miss.paragraph_format.first_line_indent = Cm(0)
                    self._add_formatted_runs(p_miss, f"[Lampiran Gambar: {alt_txt or img_url}]", fn_map=fn_map, size_pt=11)
                continue

            # 3. Keterangan Gambar / Metadata Berkas (*Keterangan:* atau *Berkas:*)
            if line.startswith("*Keterangan:*") or line.startswith("*Berkas:*"):
                p_cap = self.doc.add_paragraph()
                p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER if line.startswith("*Keterangan:*") else WD_ALIGN_PARAGRAPH.LEFT
                p_cap.paragraph_format.first_line_indent = Cm(0)
                p_cap.paragraph_format.space_after = Pt(6)
                p_cap.paragraph_format.line_spacing = 1.15
                self._add_formatted_runs(p_cap, line, fn_map=fn_map, size_pt=10.5)
                continue

            # 4. Heading ######, #####, ####, ###, ##, #
            m_h46 = re.match(r"^#{4,6}\s+(.+)$", line)
            if m_h46:
                p = self.doc.add_paragraph()
                p.paragraph_format.space_before = Pt(8)
                p.paragraph_format.space_after = Pt(4)
                p.paragraph_format.first_line_indent = Cm(0)
                p.paragraph_format.line_spacing = 1.5
                self._add_formatted_runs(p, m_h46.group(1).strip(), fn_map=fn_map, size_pt=11.5, base_bold=True)
            elif line.startswith("### "):
                p = self.doc.add_paragraph()
                p.paragraph_format.space_before = Pt(8)
                p.paragraph_format.space_after = Pt(4)
                p.paragraph_format.line_spacing = 1.5
                self._add_formatted_runs(p, line[4:].strip(), fn_map=fn_map, size_pt=12, base_bold=True)
            elif line.startswith("## ") or line.startswith("# "):
                clean_h = re.sub(r"^#+\s*", "", line)
                p = self.doc.add_paragraph()
                p.paragraph_format.space_before = Pt(10)
                p.paragraph_format.space_after = Pt(6)
                p.paragraph_format.line_spacing = 1.5
                self._add_formatted_runs(p, clean_h, fn_map=fn_map, size_pt=12, base_bold=True)
            elif line.startswith("> "):
                p = self.doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.left_indent = Cm(1.5)
                p.paragraph_format.first_line_indent = Cm(0)
                p.paragraph_format.line_spacing = 1.15
                p.paragraph_format.space_after = Pt(4)
                self._add_formatted_runs(p, line[2:].strip(), fn_map=fn_map, size_pt=11)
            elif line.startswith("- ") or line.startswith("* "):
                p = self.doc.add_paragraph(style="List Bullet")
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.line_spacing = 1.5
                p.paragraph_format.space_after = Pt(4)
                self._add_formatted_runs(p, line[2:].strip(), fn_map=fn_map, size_pt=12)
            else:
                p = self.doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.line_spacing = 1.5
                p.paragraph_format.first_line_indent = Cm(1.25)
                p.paragraph_format.space_after = Pt(6)
                self._add_formatted_runs(p, line, fn_map=fn_map, size_pt=12)
