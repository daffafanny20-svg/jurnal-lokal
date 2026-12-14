import hashlib
import re
import uuid
from typing import Any, Dict


class MendeleyCslMixin:
    """Mixin khusus jalur Mendeley: menyematkan field ADDIN CSL_CITATION (format Mendeley legacy)
    yang langsung dikenali fitur konversi 1-klik Mendeley Cite di Microsoft Word."""

    def _is_mendeley_citation_mode(self) -> bool:
        proj_d = getattr(self, "project", None)
        if not isinstance(proj_d, dict):
            return False
        return str(proj_d.get("citation_manager") or "zotero").strip().lower() == "mendeley"

    def _build_mendeley_csl_payload(
        self,
        src_obj: Dict[str, Any],
        page: str = "",
        fn_num: int = 1,
        formatted_html: str = "",
    ) -> Dict[str, Any]:
        """Bangun payload JSON standar ADDIN CSL_CITATION kompatibel konverter Mendeley Cite."""
        proj_d = getattr(self, "project", None)
        active_pid = str((proj_d.get("mendeley_profile_id") if isinstance(proj_d, dict) else "") or "").strip()
        raw_d = src_obj.get("raw") if isinstance(src_obj.get("raw"), dict) else {}
        by_user = raw_d.get("mendeley_by_user") if isinstance(raw_d.get("mendeley_by_user"), dict) else {}

        m_uuid = ""
        if active_pid:
            m_rec = by_user.get(active_pid) if isinstance(by_user.get(active_pid), dict) else {}
            m_uuid = str(m_rec.get("uuid") or m_rec.get("document_id") or "").strip()

        if not m_uuid:
            # UUID v5 deterministik berbasis sumber agar tetap valid secara skema walau belum tersinkron ke cloud
            seed = f"skripsiku-mendeley:{src_obj.get('id', fn_num)}:{src_obj.get('doi') or src_obj.get('title') or fn_num}"
            m_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, seed))

        is_statute = (src_obj.get("type") or "").lower() in ("statute", "legislation", "regulation") or bool(
            re.match(
                r"^(Undang-Undang|UU\s+No|Peraturan\s+Pemerintah|PP\s+No|Peraturan\s+Komisi|Peraturan\s+KPPU|Peraturan\s+Presiden|Perpres|Peraturan\s+Menteri|Permen)",
                str(src_obj.get("title") or ""),
                re.I,
            )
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
                csl_authors.append(
                    {"family": parts[-1], "given": " ".join(parts[:-1])} if len(parts) > 1 else {"family": parts[0]}
                )

        item_key = "ITEM-1"
        item_uri = f"http://www.mendeley.com/documents/?uuid={m_uuid}"

        item_data: Dict[str, Any] = {
            "id": item_key,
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
            "id": item_key,
            "itemData": item_data,
            "uris": [item_uri],
        }
        clean_pg = re.sub(r"^(hlm|hal|p|pp)\.?\s*", "", str(page or "").strip(), flags=re.I)
        if clean_pg and "?" not in clean_pg and not is_statute:
            cit_item["locator"] = clean_pg
            cit_item["label"] = "page"

        html_cit = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", formatted_html or "")
        plain_cit = re.sub(r"<[^>]+>", "", html_cit)
        cit_id = hashlib.md5(f"mendeley:{fn_num}:{m_uuid}:{clean_pg}".encode("utf-8")).hexdigest()[:8]

        return {
            "citationID": cit_id,
            "citationItems": [cit_item],
            "mendeley": {
                "formattedCitation": html_cit,
                "plainTextFormattedCitation": plain_cit,
                "previouslyFormattedCitation": html_cit,
            },
            "properties": {
                "noteIndex": fn_num,
            },
            "schema": "https://github.com/citation-style-language/schema/raw/master/csl-citation.json",
        }

    def _inject_mendeley_doc_prefs(self):
        """Sematkan custom properties Mendeley legacy di /docProps/custom.xml tanpa ZOTERO_PREF_1."""
        try:
            import inspect
            from docx.opc.packuri import PackURI
            from docx.opc.part import Part

            pref_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
                'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
                '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="Mendeley Citation Style">'
                '<vt:lpwstr>http://www.zotero.org/styles/chicago-fullnote-bibliography</vt:lpwstr>'
                '</property>'
                '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="3" name="CSL_STYLE_ID">'
                '<vt:lpwstr>http://www.zotero.org/styles/chicago-fullnote-bibliography</vt:lpwstr>'
                '</property>'
                '</Properties>'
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

    def _inject_citation_doc_prefs(self):
        """Dispatcher custom properties .docx sesuai jalur aktif proyek (Zotero atau Mendeley)."""
        if self._is_mendeley_citation_mode():
            self._inject_mendeley_doc_prefs()
        else:
            self._inject_zotero_doc_prefs()
