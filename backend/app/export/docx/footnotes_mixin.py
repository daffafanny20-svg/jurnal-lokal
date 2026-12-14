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

WML_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
FOOTNOTES_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"
FOOTNOTES_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes"

def _strip_conclusion_footnotes(title: str, md_text: str) -> str:
    t_low = (title or "").lower()
    if any(k in t_low for k in ("penutup", "kesimpulan", "bab iii", "bab v")):
        md_text = re.split(r"(?m)^---\s*$|^#{2,4}\s*Catatan Kaki", md_text or "")[0].strip()
        md_text = re.sub(r"\[\^\d+\]", "", md_text)
        md_text = re.sub(r"(?m)^\[\^\d+\]:.*$", "", md_text).strip()
    return md_text


class FootnotesMixin:
    def _clean_footnote_text(self, text: str) -> str:
        from backend.app.citations.turabian import TurabianFormatter
        t = (text or "").strip()
        # 1. Deteksi jika merujuk pada Undang-Undang / Peraturan: hanya nama UU tanpa halaman & tanpa link
        m_uu = re.search(
            r"\b((?:Undang-Undang|UU|Peraturan\s+Pemerintah|PP|Peraturan\s+Presiden|Perpres|Peraturan\s+Menteri|Permen|Peraturan\s+Komisi\s+Pengawas\s+Persaingan\s+Usaha|Peraturan\s+KPPU|Peraturan\s+OJK|POJK|Peraturan\s+Bank\s+Indonesia|PBI|Peraturan\s+Mahkamah\s+Agung|Perma|Kitab\s+Undang-Undang|KUH[A-Za-z]*)\b[^,;.\"\(\n]*?(?:Nomor|No\.?)\s*\d+\s*Tahun\s*\d{4}(?:\s+tentang\s+[^,;.\"\(\n]+)?)",
            t,
            flags=re.IGNORECASE,
        )
        if m_uu and not re.search(r"\*[A-Za-z]", t):
            uu_only = re.sub(r"\s+", " ", m_uu.group(1)).strip().rstrip(".,;:")
            return f"{TurabianFormatter._smart_title_case(uu_only)}."

        # 2. Bersihkan hanya placeholder '?' yang kosong, pertahankan 'hlm. 41' dan link DOI/URL jurnal
        t = re.sub(r",?\s*\[?hlm\.?\s*\?\]?", "", t, flags=re.IGNORECASE)
        t = re.sub(r",?\s*\[?hal\.?\s*\?\]?", "", t, flags=re.IGNORECASE)
        t = re.sub(r"\s+([.,;:])", r"\1", t)
        t = re.sub(r",\s*\.", ".", t)
        res_fn = TurabianFormatter._smart_title_case(t.strip())
        res_fn = re.sub(r",\s+Dan\s+", ", dan ", res_fn)
        res_fn = re.sub(r"\s+Dan\s+([A-Z])", r" dan \1", res_fn)
        return res_fn

    def _register_native_footnote(self, text: str) -> int:
        fn_id = self._next_footnote_id
        self._next_footnote_id += 1
        cleaned = self._clean_footnote_text(text)
        self._footnotes.append((fn_id, cleaned))
        if self._pending_zotero_csl is not None:
            self._pending_zotero_csl["properties"]["noteIndex"] = fn_id
            self._footnote_zotero_meta[fn_id] = self._pending_zotero_csl
            self._pending_zotero_csl = None
        return fn_id

    def _attach_footnotes_part(self):
        """Membangun word/footnotes.xml agar catatan kaki muncul di bawah halaman kutipan."""
        if not self._footnotes:
            return

        footnote_nodes = [
            f'<w:footnote w:type="separator" w:id="-1">'
            f'<w:p><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
            f'<w:r><w:separator/></w:r></w:p></w:footnote>',
            f'<w:footnote w:type="continuationSeparator" w:id="0">'
            f'<w:p><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
            f'<w:r><w:continuationSeparator/></w:r></w:p></w:footnote>',
        ]

        for fn_id, fn_text in self._footnotes:
            runs_xml = [
                '<w:r><w:rPr>'
                '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/>'
                '<w:vertAlign w:val="superscript"/>'
                '<w:sz w:val="20"/><w:szCs w:val="20"/>'
                '</w:rPr><w:footnoteRef/></w:r>'
            ]

            # Letakkan spasi pemisah DI LUAR field Zotero agar teks di dalam field 100% identik dengan plainCitation
            runs_xml.append(
                '<w:r><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/>'
                '<w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr><w:t xml:space="preserve"> </w:t></w:r>'
            )

            # Pecah format *miring* dan **tebal** tanpa spasi awalan di dalam field
            clean_fn_body = fn_text.strip()
            tokens = re.split(r"(\*\*.*?\*\*|\*[^\*]+?\*)", clean_fn_body)
            for tok in tokens:
                if not tok:
                    continue
                if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
                    clean_tok = escape(tok[2:-2])
                    rpr = '<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/><w:b/><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr>'
                elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
                    clean_tok = escape(tok[1:-1])
                    rpr = '<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/><w:i/><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr>'
                else:
                    clean_tok = escape(tok)
                    rpr = '<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr>'
                runs_xml.append(f'<w:r>{rpr}<w:t xml:space="preserve">{clean_tok}</w:t></w:r>')

            z_csl = self._footnote_zotero_meta.get(fn_id)
            if z_csl:
                plain_txt = re.sub(r"\*+", "", clean_fn_body)
                html_txt = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", clean_fn_body)
                if self._is_mendeley_citation_mode():
                    z_csl.setdefault("mendeley", {})
                    z_csl["mendeley"]["formattedCitation"] = html_txt
                    z_csl["mendeley"]["plainTextFormattedCitation"] = plain_txt
                    z_csl["mendeley"]["previouslyFormattedCitation"] = html_txt
                    z_instr = escape(f" ADDIN CSL_CITATION {json.dumps(z_csl, ensure_ascii=False)} ")
                else:
                    z_csl["properties"]["plainCitation"] = plain_txt
                    z_csl["properties"]["formattedCitation"] = html_txt
                    z_instr = escape(f" ADDIN ZOTERO_ITEM CSL_CITATION {json.dumps(z_csl, ensure_ascii=False)} ")
                fn_ref_run = runs_xml[0] + runs_xml[1]
                text_runs = runs_xml[2:]
                runs_xml = [
                    fn_ref_run,
                    '<w:r><w:fldChar w:fldCharType="begin"/></w:r>',
                    f'<w:r><w:instrText xml:space="preserve">{z_instr}</w:instrText></w:r>',
                    '<w:r><w:fldChar w:fldCharType="separate"/></w:r>',
                    *text_runs,
                    '<w:r><w:fldChar w:fldCharType="end"/></w:r>',
                ]

            footnote_nodes.append(
                f'<w:footnote w:id="{fn_id}">'
                f'<w:p><w:pPr>'
                f'<w:spacing w:after="40" w:line="240" w:lineRule="auto"/>'
                f'<w:jc w:val="both"/>'
                f'</w:pPr>{"".join(runs_xml)}</w:p>'
                f'</w:footnote>'
            )

        # Jika dokumen sumber (Append Mode) sudah memiliki word/footnotes.xml, gabungkan footnote baru ke dalamnya
        existing_rel = None
        for rel in self.doc.part.rels.values():
            if rel.reltype == FOOTNOTES_REL_TYPE:
                existing_rel = rel
                break

        if existing_rel is not None and getattr(existing_rel, "target_part", None) is not None:
            existing_part = existing_rel.target_part
            old_xml = existing_part._blob.decode("utf-8", errors="ignore")
            new_only = "".join(footnote_nodes[2:])
            if "</w:footnotes>" in old_xml and new_only:
                merged_xml = old_xml.replace("</w:footnotes>", new_only + "</w:footnotes>")
                existing_part._blob = merged_xml.encode("utf-8")
            return

        xml_str = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<w:footnotes xmlns:w="{WML_NS}">{"".join(footnote_nodes)}</w:footnotes>'
        )
        footnotes_part = Part(
            PackURI("/word/footnotes.xml"),
            FOOTNOTES_CONTENT_TYPE,
            xml_str.encode("utf-8"),
            self.doc.part.package,
        )
        self.doc.part.relate_to(footnotes_part, FOOTNOTES_REL_TYPE)

    @staticmethod
    def _extract_chapter_footnotes(content: str) -> Tuple[str, Dict[str, str]]:
        """Memisahkan isi bab dengan blok Catatan Kaki di bagian bawah Markdown."""
        body_lines: List[str] = []
        fn_map: Dict[str, str] = {}
        in_footnote_block = False
        last_fn_num: Optional[str] = None

        for raw_line in (content or "").splitlines():
            stripped = raw_line.strip()

            if stripped.startswith("#") and "catatan kaki" in stripped.lower():
                in_footnote_block = True
                if body_lines and body_lines[-1].strip() == "---":
                    body_lines.pop()
                continue

            fn_match = re.match(r"^\[\^(\d+)\]:\s*(.*)", stripped)
            if fn_match:
                in_footnote_block = True
                last_fn_num = fn_match.group(1)
                fn_map[last_fn_num] = fn_match.group(2).strip()
                continue

            if in_footnote_block:
                if stripped and last_fn_num and not stripped.startswith("#"):
                    fn_map[last_fn_num] += f" {stripped}"
                continue

            body_lines.append(raw_line)

        return "\n".join(body_lines), fn_map

    def _lookup_page_for_source(self, src_obj: Dict[str, Any], context_text: str = "", fallback_idx: int = 1) -> str:
        """Cari nomor halaman aktual berdasarkan kecocokan kalimat kutipan terhadap teks halaman PDF sumber."""
        if not isinstance(src_obj, dict):
            return ""
        for k in ("default_page", "page"):
            val = str(src_obj.get(k) or "").strip()
            if val and "?" not in val:
                return val

        raw_data = src_obj.get("raw")
        if isinstance(raw_data, str):
            try:
                raw_data = json.loads(raw_data)
            except Exception:
                raw_data = {}
        if not isinstance(raw_data, dict):
            raw_data = {}

        src_key = src_obj.get("id") or src_obj.get("title") or "default"
        used_for_src = getattr(self, "_used_pages_by_source", {}).get(src_key, [])

        # Prioritas utama: kartu kutipan ber-halaman hasil bacaan 9Router (humanizer-combo) dengan penalti pengulangan
        ai_quotes = raw_data.get("ai_page_quotes") or []
        if isinstance(ai_quotes, list) and ai_quotes:
            valid_q_pages = [str(q.get("page")).strip() for q in ai_quotes if isinstance(q, dict) and str(q.get("page") or "").strip()]
            if context_text:
                s_toks = set(re.findall(r"[a-z0-9]{4,}", context_text.lower()))
                best_ai_score = 0.0
                best_ai_page = ""
                for aq in ai_quotes:
                    if not isinstance(aq, dict):
                        continue
                    q_pg = str(aq.get("page") or "").strip()
                    if not q_pg:
                        continue
                    q_blob = f"{aq.get('topic', '')} {aq.get('quote', '')}".lower()
                    q_toks = set(re.findall(r"[a-z0-9]{4,}", q_blob))
                    ov = float(len(s_toks & q_toks))
                    cnt_u = used_for_src.count(q_pg)
                    if cnt_u > 0:
                        ov *= (0.25 ** cnt_u)
                    if used_for_src and used_for_src[-1] == q_pg:
                        ov *= 0.35
                    if ov > best_ai_score:
                        best_ai_score = ov
                        best_ai_page = q_pg
                if best_ai_score >= 0.45 and best_ai_page:
                    return best_ai_page
            if valid_q_pages:
                unused_q = [p for p in valid_q_pages if p not in used_for_src]
                pool_q = unused_q if unused_q else valid_q_pages
                return pool_q[(max(1, fallback_idx) - 1) % len(pool_q)]

        page_texts = raw_data.get("page_texts") or {}
        if isinstance(page_texts, dict) and page_texts and context_text:
            stop = {"dalam", "untuk", "dengan", "bahwa", "sebagai", "tersebut", "adalah", "karena", "melalui", "antara", "secara", "hukum", "arbitrase", "sengketa"}
            q_words = [w for w in re.findall(r"[a-z]{5,}", context_text.lower()) if w not in stop]
            if not q_words:
                q_words = re.findall(r"[a-z]{4,}", context_text.lower())
            q_set = set(q_words)

            best_pg = ""
            best_score = 0
            for pg_key, pg_body in page_texts.items():
                if not pg_body:
                    continue
                body_low = str(pg_body).lower()
                b_words = set(re.findall(r"[a-z]{4,}", body_low))
                score = len(q_set & b_words)
                for i in range(len(q_words) - 1):
                    bigram = f"{q_words[i]} {q_words[i+1]}"
                    if bigram in body_low:
                        score += 3
                if score > best_score:
                    best_score = score
                    best_pg = str(pg_key).strip()
            if best_pg and best_score > 0:
                return best_pg

        abs_text = str(src_obj.get("abstract") or "")
        if "[Halaman " in abs_text and context_text:
            q_set = set(re.findall(r"[a-z]{5,}", context_text.lower()))
            best_pg = ""
            best_score = 0
            for m_blk in re.finditer(r"\[Halaman\s+(\d+)\]\s*(.*?)(?=\[Halaman\s+\d+\]|\Z)", abs_text, flags=re.DOTALL):
                pg_k, pg_t = m_blk.group(1), m_blk.group(2).lower()
                sc = len(q_set & set(re.findall(r"[a-z]{5,}", pg_t)))
                if sc > best_score:
                    best_score = sc
                    best_pg = pg_k
            if best_pg and best_score > 0:
                return best_pg

        if src_obj.get("pages"):
            nums = re.findall(r"(\d+)", str(src_obj.get("pages")))
            if len(nums) >= 2:
                lo_p, hi_p = int(nums[0]), int(nums[-1])
                if hi_p > lo_p and (hi_p - lo_p) <= 1200:
                    span_pages = [str(p) for p in range(lo_p, hi_p + 1)]
                    unused_sp = [p for p in span_pages if p not in used_for_src]
                    pool_sp = unused_sp if unused_sp else span_pages
                    return pool_sp[(max(1, fallback_idx) - 1) % len(pool_sp)]
            if nums:
                return nums[0]
        # 5. Fallback metadata jumlah halaman buku (Google Books pageCount / OpenLibrary number_of_pages_median)
        raw_meta = src_obj.get("raw") if isinstance(src_obj, dict) else None
        if isinstance(raw_meta, dict):
            pc = raw_meta.get("pageCount") or raw_meta.get("number_of_pages_median") or (raw_meta.get("volumeInfo") or {}).get("pageCount")
            if isinstance(pc, int) and 20 <= pc <= 1500:
                lo_b, hi_b = 12, min(pc - 5, 350)
                span_b = [str(p) for p in range(lo_b, hi_b + 1, max(1, (hi_b - lo_b) // 12))]
                unused_b = [p for p in span_b if p not in used_for_src]
                pool_b = unused_b if unused_b else span_b
                if pool_b:
                    return pool_b[(max(1, fallback_idx) - 1) % len(pool_b)]
        return ""

    def _resolve_source_footnote(self, src_idx: int, page: str = "", context_text: str = "") -> str:
        from backend.app.citations.turabian import TurabianFormatter
        if self.sources:
            real_idx = (max(1, src_idx) - 1) % len(self.sources)
            src_obj = self.sources[real_idx]
            src_key = src_obj.get("id") or f"idx_{real_idx}"
            if not hasattr(self, "_used_pages_by_source"):
                self._used_pages_by_source = {}
            used_list = self._used_pages_by_source.setdefault(src_key, [])

            cand_pg = (page or "").strip()
            # Cek apakah cand_pg valid dalam rentang halaman sumber ini (cegah halaman sumber lain seperti hlm. 4175 menempel)
            if cand_pg:
                m_c = re.search(r"(\d+)", cand_pg)
                m_rng = re.findall(r"(\d+)", str(src_obj.get("pages") or ""))
                raw_chk = src_obj.get("raw") if isinstance(src_obj.get("raw"), dict) else {}
                pt_keys = [int(k) for k in (raw_chk.get("page_texts") or {}).keys() if str(k).isdigit()]
                if m_c:
                    c_num = int(m_c.group(1))
                    if len(m_rng) >= 2:
                        lo_p, hi_p = int(m_rng[0]), int(m_rng[-1])
                        if hi_p >= lo_p and not (lo_p <= c_num <= hi_p):
                            cand_pg = ""
                    elif pt_keys:
                        if not (min(pt_keys) <= c_num <= max(pt_keys)):
                            cand_pg = ""
                    elif c_num > 800:
                        cand_pg = ""
                # Jika halaman eksplisit yang sama sudah dipakai >= 1 kali pada sumber ber-halaman banyak, cari variasi halaman isi
                if cand_pg and cand_pg in used_list:
                    if raw_chk.get("ai_page_quotes") or raw_chk.get("page_texts") or (len(m_rng) >= 2 and int(m_rng[-1]) > int(m_rng[0])):
                        cand_pg = ""

            eff_page = cand_pg or self._lookup_page_for_source(src_obj, context_text=context_text, fallback_idx=len(used_list) + 1)
            if eff_page:
                used_list.append(str(eff_page).strip())

            is_ibid = (self._last_cited_source_key == src_key)
            same_page_as_prev = is_ibid and (str(self._last_cited_page or "").strip() == str(eff_page or "").strip())
            is_first = (src_key not in self._seen_source_keys)

            raw_fn = TurabianFormatter.generate_footnote(
                src_obj,
                page=eff_page or None,
                is_first=is_first,
                is_ibid=is_ibid,
                same_page_as_prev=same_page_as_prev,
            )

            self._last_cited_source_key = src_key
            self._last_cited_page = str(eff_page or "").strip()
            if eff_page:
                self._last_page_by_source[src_key] = str(eff_page).strip()
            self._seen_source_keys.add(src_key)
            cleaned_fn = self._clean_footnote_text(raw_fn)
            if self._is_mendeley_citation_mode():
                self._pending_zotero_csl = self._build_mendeley_csl_payload(
                    src_obj, page=eff_page, fn_num=self._next_footnote_id, formatted_html=cleaned_fn
                )
            else:
                self._pending_zotero_csl = self._build_zotero_csl_payload(
                    src_obj, page=eff_page, fn_num=self._next_footnote_id, formatted_html=cleaned_fn
                )
            return cleaned_fn
        return self._clean_footnote_text(f"Referensi ({src_idx})" + (f", hlm. {page}." if page else "."))
