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

from .docx.zotero_csl_mixin import ZoteroCslMixin
from .docx.mendeley_csl_mixin import MendeleyCslMixin
from .docx.footnotes_mixin import (
    FootnotesMixin,
    WML_NS,
    FOOTNOTES_CONTENT_TYPE,
    FOOTNOTES_REL_TYPE,
    _strip_conclusion_footnotes,
)
from .docx.markdown_mixin import MarkdownMixin
from .docx.academic_layout_mixin import AcademicLayoutMixin
from .docx.journal_template_mixin import JournalTemplateMixin


class DocxBuilder(
    ZoteroCslMixin,
    MendeleyCslMixin,
    FootnotesMixin,
    MarkdownMixin,
    AcademicLayoutMixin,
    JournalTemplateMixin,
):
    def __init__(
        self,
        project_data: Dict[str, Any],
        sections: List[Dict[str, str]],
        sources: Optional[List[Dict[str, Any]]] = None,
    ):
        self.project = project_data
        self.sections = sections
        self.sources = sources or []
        self.doc = Document()
        self._footnotes: List[Tuple[int, str]] = []
        self._next_footnote_id = 1
        self._last_cited_source_key = None
        self._last_cited_page = ""
        self._seen_source_keys = set()
        self._last_page_by_source = {}
        self._footnote_zotero_meta = {}
        self._pending_zotero_csl = None

    def _init_next_footnote_id_from_doc(self):
        """Deteksi ID footnote tertinggi pada dokumen asli (Append Mode) agar penomoran lanjutan tidak bentrok."""
        try:
            for rel in self.doc.part.rels.values():
                if rel.reltype == FOOTNOTES_REL_TYPE and getattr(rel, "target_part", None) is not None:
                    xml_txt = rel.target_part._blob.decode("utf-8", errors="ignore")
                    ids = [int(x) for x in re.findall(r'w:id="(\d+)"', xml_txt)]
                    if ids:
                        self._next_footnote_id = max(ids) + 1
                    break
        except Exception:
            pass

    def _build_append_continuation(self, output_path: str, base_draft_path: str, locked_titles: List[str]):
        """Buka file .docx asli milik user, pertahankan isinya 100%, lalu tambahkan bab lanjutan di akhir."""
        self.doc = Document(base_draft_path)
        self._init_next_footnote_id_from_doc()
        locked_set = {str(t or "").strip().upper() for t in (locked_titles or [])}

        appended_any = False
        for sec in self.sections:
            sec_title = (sec.get("title") or "BAB").strip()
            if sec_title.upper() in locked_set:
                continue
            self.doc.add_page_break()
            h_p = self.doc.add_paragraph()
            h_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            h_p.paragraph_format.space_after = Pt(14)
            h_p.paragraph_format.line_spacing = 1.5
            self._set_run_font(h_p.add_run(sec_title.upper()), size_pt=14, bold=True)
            self._render_markdown_content(sec.get("content", ""))
            appended_any = True

        if appended_any and self.sources:
            self._build_bibliography()

        self._attach_footnotes_part()
        self._inject_citation_doc_prefs()

        out_dir = os.path.dirname(output_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        self.doc.save(output_path)
        return output_path

    def build(self, output_path: str):
        proj_settings = self.project.get("project_settings") or {}
        base_draft_path = (proj_settings.get("base_draft_path") or "").strip()
        if proj_settings.get("continuation_mode") and base_draft_path and os.path.exists(base_draft_path) and base_draft_path.lower().endswith(".docx"):
            return self._build_append_continuation(
                output_path,
                base_draft_path,
                proj_settings.get("locked_original_titles") or [],
            )

        if (self.project.get("doc_type") or "").lower().strip() == "jurnal":
            return self._build_journal_document(output_path)

        custom_style = proj_settings.get("custom_style_profile") if isinstance(proj_settings.get("custom_style_profile"), dict) else None
        for section in self.doc.sections:
            if custom_style:
                section.page_width = Cm(float(custom_style.get("page_width_cm") or 21.0))
                section.page_height = Cm(float(custom_style.get("page_height_cm") or 29.7))
                section.top_margin = Cm(float(custom_style.get("top_cm") or 4.0))
                section.left_margin = Cm(float(custom_style.get("left_cm") or 4.0))
                section.bottom_margin = Cm(float(custom_style.get("bottom_cm") or 3.0))
                section.right_margin = Cm(float(custom_style.get("right_cm") or 3.0))
            else:
                section.top_margin = Cm(4.0)
                section.left_margin = Cm(4.0)
                section.bottom_margin = Cm(3.0)
                section.right_margin = Cm(3.0)

        self._build_cover_page()

        for idx, sec in enumerate(self.sections):
            if idx > 0:
                self.doc.add_page_break()

            h_p = self.doc.add_paragraph()
            h_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            h_p.paragraph_format.space_after = Pt(14)
            h_p.paragraph_format.line_spacing = 1.5
            self._set_run_font(h_p.add_run((sec.get("title") or "BAB").upper()), size_pt=14, bold=True)

            self._render_markdown_content(sec.get("content", ""))

        self._build_bibliography()
        if (self.project.get("doc_type") or "").lower().strip() == "skripsi":
            self._build_skripsi_appendices()
        self._attach_footnotes_part()
        self._inject_citation_doc_prefs()

        out_dir = os.path.dirname(output_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        self._apply_academic_ruler_and_headings()
        self.doc.save(output_path)
        return output_path