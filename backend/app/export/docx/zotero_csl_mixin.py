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


class ZoteroCslMixin:
    def _build_zotero_csl_payload(self, src_obj: Dict[str, Any], page: str = "", fn_num: int = 1, formatted_html: str = "") -> Dict[str, Any]:
        """Bangun payload JSON standar ADDIN ZOTERO_ITEM CSL_CITATION yang valid tanpa memicu warning Zotero Word."""
        proj_d = getattr(self, "project", None)
        active_uid = str((proj_d.get("zotero_user_id") if isinstance(proj_d, dict) else "") or "").strip()
        raw_d = src_obj.get("raw") if isinstance(src_obj.get("raw"), dict) else {}
        by_user = raw_d.get("zotero_by_user") if isinstance(raw_d.get("zotero_by_user"), dict) else {}

        z_key = ""
        z_uid = ""
        if active_uid:
            z_rec = by_user.get(active_uid) if isinstance(by_user.get(active_uid), dict) else {}
            if not z_rec:
                legacy_rec = raw_d.get("zotero") if isinstance(raw_d.get("zotero"), dict) else {}
                if str(legacy_rec.get("user_id") or "").strip() == active_uid:
                    z_rec = legacy_rec
            z_key = str(z_rec.get("zotero_item_key") or z_rec.get("key") or "").strip()
            if z_key:
                z_uid = active_uid

        is_statute = (src_obj.get("type") or "").lower() in ("statute", "legislation", "regulation") or bool(
            re.match(r"^(Undang-Undang|UU\s+No|Peraturan\s+Pemerintah|PP\s+No|Peraturan\s+Komisi|Peraturan\s+KPPU|Peraturan\s+Presiden|Perpres|Peraturan\s+Menteri|Permen)", str(src_obj.get("title") or ""), re.I)
        )
        flags_csl = src_obj.get("flags") if isinstance(src_obj.get("flags"), dict) else {}
        is_newspaper = (
            (src_obj.get("type") or "").lower() in ("newspaper-article", "newspaperarticle", "newspaper", "interview", "wawancara")
            or bool(flags_csl.get("is_interview"))
        )
        is_book = (src_obj.get("type") or "").lower() in ("book", "book-chapter", "report")
        csl_type = (
            "legislation" if is_statute
            else ("article-newspaper" if is_newspaper else ("book" if is_book else "article-journal"))
        )

        csl_authors = []
        for a in (src_obj.get("authors") or []):
            if isinstance(a, dict):
                fam = (a.get("family") or a.get("name") or "").strip()
                giv = (a.get("given") or "").strip()
                if fam or giv:
                    entry = {"family": fam} if fam else {}
                    if giv:
                        entry["given"] = giv
                    csl_authors.append(entry)
            elif isinstance(a, str) and a.strip():
                parts = a.strip().split()
                csl_authors.append({"family": parts[-1], "given": " ".join(parts[:-1])} if len(parts) > 1 else {"family": parts[0]})

        item_uri = f"http://zotero.org/users/{z_uid}/items/{z_key}" if (z_uid and z_key) else (
            f"http://zotero.org/users/local/{z_uid or '0'}/items/{z_key}" if z_key else f"http://zotero.org/users/0/items/SRC{src_obj.get('id', fn_num)}"
        )

        item_data: Dict[str, Any] = {
            "id": item_uri,
            "type": csl_type,
            "title": (src_obj.get("title") or "").strip(),
        }
        if csl_authors:
            item_data["author"] = csl_authors
        if src_obj.get("venue") and not is_book and not is_statute:
            item_data["container-title"] = str(src_obj["venue"]).strip()
        if src_obj.get("volume"):
            item_data["volume"] = str(src_obj["volume"]).strip()
        if src_obj.get("issue"):
            item_data["issue"] = str(src_obj["issue"]).strip()
        if src_obj.get("pages"):
            item_data["page"] = str(src_obj["pages"]).strip()
        if src_obj.get("doi"):
            item_data["DOI"] = re.sub(r"^https?://(dx\.)?doi\.org/", "", str(src_obj["doi"]), flags=re.I).strip()
        if src_obj.get("url"):
            item_data["URL"] = str(src_obj["url"]).strip()
        if src_obj.get("publisher"):
            item_data["publisher"] = str(src_obj["publisher"]).strip()
        if src_obj.get("city"):
            item_data["publisher-place"] = str(src_obj["city"]).strip()
        raw_idate = str(flags_csl.get("interview_date") or "").strip()
        m_ymd = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", raw_idate)
        if is_newspaper and m_ymd:
            item_data["issued"] = {"date-parts": [[int(m_ymd.group(1)), int(m_ymd.group(2)), int(m_ymd.group(3))]]}
        elif src_obj.get("year"):
            try:
                item_data["issued"] = {"date-parts": [[int(src_obj["year"])]]}
            except Exception:
                pass
        if is_newspaper and flags_csl.get("interview_time"):
            item_data["section"] = str(flags_csl.get("interview_time")).strip()

        cit_item: Dict[str, Any] = {
            "id": item_uri,
            "uris": [item_uri],
            "itemData": item_data,
        }
        if not z_key:
            cit_item["embedded"] = True

        clean_pg = re.sub(r"^(hlm|hal|p|pp)\.?\s*", "", str(page or "").strip(), flags=re.I)
        if clean_pg and "?" not in clean_pg and not is_statute:
            cit_item["locator"] = clean_pg
            cit_item["label"] = "page"

        html_cit = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", formatted_html or "")
        plain_cit = re.sub(r"<[^>]+>", "", html_cit)
        cit_id = hashlib.md5(f"{fn_num}:{item_uri}:{clean_pg}".encode("utf-8")).hexdigest()[:8]

        return {
            "citationID": cit_id,
            "properties": {
                "formattedCitation": html_cit,
                "plainCitation": plain_cit,
                "noteIndex": fn_num,
            },
            "citationItems": [cit_item],
            "schema": "https://github.com/citation-style-language/schema/raw/master/csl-citation.json",
        }

    def _inject_zotero_doc_prefs(self):
        """Sematkan ZOTERO_PREF_1 pada custom properties .docx agar dikenali Zotero Word Add-in."""
        try:
            import inspect
            from docx.opc.part import Part
            from docx.opc.packuri import PackURI

            pref_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
                'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
                '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="ZOTERO_PREF_1">'
                '<vt:lpwstr>&lt;data data-version="3" zotero-version="7.0.0"&gt;'
                '&lt;session id="skripsikuZoteroSession"/&gt;'
                '&lt;style id="http://www.zotero.org/styles/chicago-fullnote-bibliography" '
                'locale="id-ID" hasBibliography="1" bibliographyStyleHasBeenSet="1"/&gt;'
                '&lt;prefs&gt;&lt;pref name="fieldType" value="Field"/&gt;'
                '&lt;pref name="noteType" value="footnotes"/&gt;&lt;/prefs&gt;&lt;/data&gt;'
                '</vt:lpwstr></property></Properties>'
            ).encode("utf-8")

            partname = PackURI("/docProps/custom.xml")
            ctype = "application/vnd.openxmlformats-officedocument.custom-properties+xml"
            reltype = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties"

            params = list(inspect.signature(Part.__init__).parameters.keys())
            if len(params) >= 4 and params[3] == "package":
                custom_part = Part(partname, ctype, self.doc.part.package, pref_xml)
            else:
                custom_part = Part(partname, ctype, pref_xml, self.doc.part.package)

            self.doc.part.package.relate_to(custom_part, reltype)
        except Exception:
            pass
