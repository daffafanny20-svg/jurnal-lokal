import html
import re
import httpx
from typing import List, Dict, Any

_CROSSREF_META_CACHE: Dict[str, Dict[str, str]] = {}


class TurabianFormatter:
    @staticmethod
    def _enrich_metadata_from_crossref(source: Dict[str, Any]) -> Dict[str, str]:
        """Lengkapi DOI, nama jurnal (venue), volume, dan issue dari CrossRef API bila kosong/generik."""
        raw_doi = (source.get("doi") or "").strip()
        raw_doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", raw_doi, flags=re.IGNORECASE).strip()
        clean_title = re.sub(r"\s+", " ", (source.get("title") or "")).strip()

        cache_key = raw_doi.lower() if raw_doi else clean_title.lower()
        if not cache_key or len(cache_key) < 6:
            return {}
        if cache_key in _CROSSREF_META_CACHE:
            return _CROSSREF_META_CACHE[cache_key]

        meta: Dict[str, str] = {}
        try:
            with httpx.Client(timeout=5.0) as client:
                # 1. Cek langsung via DOI jika ada
                if raw_doi:
                    r = client.get(f"https://api.crossref.org/works/{raw_doi}")
                    if r.status_code == 200:
                        it = r.json().get("message", {})
                        ct = (it.get("container-title") or [""])[0].strip()
                        if ct:
                            meta["venue"] = ct
                        if it.get("volume"):
                            meta["volume"] = str(it.get("volume")).strip()
                        if it.get("issue"):
                            meta["issue"] = str(it.get("issue")).strip()
                        if it.get("page"):
                            meta["pages"] = str(it.get("page")).strip()
                        meta["doi"] = f"https://doi.org/{raw_doi}"

                # 2. Jika venue atau DOI belum didapat, cari berdasarkan judul di CrossRef
                if (not meta.get("venue") or not meta.get("doi")) and len(clean_title) >= 12:
                    r2 = client.get(
                        "https://api.crossref.org/works",
                        params={"query.title": clean_title, "rows": 3, "select": "DOI,title,container-title,volume,issue,page"},
                    )
                    if r2.status_code == 200:
                        q_words = set(re.findall(r"[a-z0-9]{4,}", clean_title.lower()))
                        for it in r2.json().get("message", {}).get("items", []):
                            it_titles = it.get("title") or []
                            if not it_titles:
                                continue
                            c_words = set(re.findall(r"[a-z0-9]{4,}", it_titles[0].lower()))
                            if q_words and len(q_words & c_words) / max(1, len(q_words)) >= 0.60:
                                doi_val = (it.get("DOI") or "").strip()
                                ct_val = (it.get("container-title") or [""])[0].strip()
                                if doi_val and not meta.get("doi"):
                                    meta["doi"] = f"https://doi.org/{doi_val}"
                                if ct_val and not meta.get("venue"):
                                    meta["venue"] = ct_val
                                if it.get("volume") and not meta.get("volume"):
                                    meta["volume"] = str(it.get("volume")).strip()
                                if it.get("issue") and not meta.get("issue"):
                                    meta["issue"] = str(it.get("issue")).strip()
                                if it.get("page") and not meta.get("pages"):
                                    meta["pages"] = str(it.get("page")).strip()
                                break
        except Exception:
            pass

        _CROSSREF_META_CACHE[cache_key] = meta
        # Terapkan langsung ke dict source agar dipakai konsisten di footnote & daftar pustaka
        for k in ("venue", "volume", "issue", "pages", "doi"):
            cur_val = str(source.get(k) or "").strip()
            if meta.get(k) and (not cur_val or cur_val.lower() == "jurnal"):
                source[k] = meta[k]
        return meta

    @staticmethod
    def _apply_zotero_item_metadata(source: Dict[str, Any]) -> None:
        """Gunakan data item Zotero (bila sudah tersinkron) agar sitasi konsisten dengan library Zotero user."""
        raw_d = source.get("raw") if isinstance(source.get("raw"), dict) else {}
        z_data = raw_d.get("zotero") if isinstance(raw_d.get("zotero"), dict) else {}
        item_data = z_data.get("data") if isinstance(z_data.get("data"), dict) else z_data
        if not isinstance(item_data, dict) or not item_data:
            return

        if item_data.get("title") and not source.get("title"):
            source["title"] = item_data["title"]
        if item_data.get("publicationTitle") and (not source.get("venue") or str(source.get("venue")).lower() in ("", "jurnal", "jurnal ilmiah")):
            source["venue"] = item_data["publicationTitle"]
        if item_data.get("volume") and not source.get("volume"):
            source["volume"] = item_data["volume"]
        if item_data.get("issue") and not source.get("issue"):
            source["issue"] = item_data["issue"]
        if item_data.get("pages") and not source.get("pages"):
            source["pages"] = item_data["pages"]
        if item_data.get("DOI") and not source.get("doi"):
            source["doi"] = item_data["DOI"]
        if item_data.get("date") and not source.get("year"):
            m_yr = re.search(r"(\d{4})", str(item_data["date"]))
            if m_yr:
                source["year"] = int(m_yr.group(1))

        creators = item_data.get("creators")
        if isinstance(creators, list) and creators and not source.get("authors"):
            mapped_authors = []
            for c in creators:
                if isinstance(c, dict):
                    if c.get("name"):
                        mapped_authors.append({"given": "", "family": str(c["name"]).strip()})
                    else:
                        mapped_authors.append({
                            "given": str(c.get("firstName") or "").strip(),
                            "family": str(c.get("lastName") or "").strip(),
                        })
            if mapped_authors:
                source["authors"] = mapped_authors

    @staticmethod
    def _is_corporate_author(full_name: str) -> bool:
        """Deteksi apakah nama penulis merupakan institusi/perusahaan/lembaga (tidak boleh dibalik seperti nama orang)."""
        s = re.sub(r"\s+", " ", (full_name or "").strip())
        if not s:
            return False
        low = s.lower()
        corp_prefixes = (
            "pt ", "pt. ", "cv ", "cv. ", "ud ", "ud. ", "ikatan ", "dewan ",
            "kementerian ", "otoritas ", "bank ", "badan ", "lembaga ", "universitas ",
            "institut ", "direktorat ", "komisi ", "mahkamah ", "republik ",
            "pemerintah ", "majelis ", "yayasan ", "perusahaan ", "perseroan ",
            "pusat ", "biro ", "dinas ", "asosiasi ", "himpunan ", "organisasi ",
            "world ", "united nations", "international ", "ministry ", "department ",
        )
        if any(low.startswith(p) for p in corp_prefixes):
            return True
        corp_tokens = (
            "tbk", "persero", "indonesia", "iai", "dsak", "ojk", "bps", "bpk",
            "dsn-mui", "mui", "kppu", "idx", "bei", "inc.", "ltd.", "corp.",
            "foundation", "association", "institute", "organization",
        )
        words = set(re.findall(r"[a-z0-9\-]+", low))
        if any(t.rstrip(".") in words for t in corp_tokens) and len(words) >= 2:
            return True
        return False

    @staticmethod
    def _smart_title_case(text: str) -> str:
        """Ubah teks menjadi Capitalize Each Word dengan menjaga singkatan hukum/akuntansi & URL, serta membersihkan HTML entity & newline."""
        if not text:
            return ""
        text = re.sub(r"\s+", " ", html.unescape(str(text))).strip()
        keep_upper = {
            "UU", "PP", "PERPRES", "PERMEN", "SEMA", "PERMA", "BASYARNAS", "BANI",
            "MUI", "DSN", "OJK", "POJK", "BI", "PBI", "MA", "MK", "PN", "PA", "PT", "CV", "UD",
            "HIR", "RBG", "KUHP", "UUD", "MPR", "DPR", "BPK", "KPK", "KPPU", "KUHPERDATA", "KUHD",
            "RI", "SK", "LPJ", "SPK", "HKI", "AI", "PDF", "DOI",
            "PSAK", "DSAK", "IAI", "CBP", "ICBP", "INDF", "IDX", "BEI", "IFRS", "IAS",
            "BUMN", "BPS", "UMKM", "GDP", "PDB", "ROA", "ROE", "DER", "OCF", "SPSS", "SEM", "PLS", "ANOVA",
        }
        keep_exact = {
            "et": "et", "al.": "al.", "al": "al", "t.t.": "t.t.", "t.p.": "t.p.",
            "t.t.p.": "t.t.p.", "hlm.": "hlm.", "vol.": "vol.", "ibid.": "Ibid.", "ibid": "Ibid",
            "tbk": "Tbk", "tbk.": "Tbk.", "yoy": "YoY",
        }
        tokens = re.split(r"(\s+)", text.strip())
        out = []
        for idx, tok in enumerate(tokens):
            if not tok or tok.isspace():
                out.append(tok)
                continue
            low = tok.lower()
            if low.startswith(("http://", "https://", "doi.org/")):
                out.append(tok)
                continue
            if low in keep_exact:
                out.append(keep_exact[low])
                continue
            if low == "no.":
                prev_tok = tokens[idx - 2] if idx >= 2 else ""
                out.append("no." if prev_tok.endswith(",") else "No.")
                continue
            m = re.match(r"^([^A-Za-z0-9]*)([A-Za-z0-9\-]+)([^A-Za-z0-9]*)$", tok)
            if not m:
                out.append(tok)
                continue
            pre, core, post = m.groups()
            if core.lower() in keep_exact:
                out.append(f"{pre}{keep_exact[core.lower()]}{post}")
            elif core.upper() in keep_upper:
                out.append(f"{pre}{core.upper()}{post}")
            elif "-" in core:
                parts = [
                    p.upper() if p.upper() in keep_upper else (p[:1].upper() + p[1:].lower() if p else "")
                    for p in core.split("-")
                ]
                out.append(f"{pre}{'-'.join(parts)}{post}")
            else:
                out.append(f"{pre}{core[:1].upper() + core[1:].lower()}{post}")
        return "".join(out)

    @staticmethod
    def _normalize_statute_title(raw: str) -> str:
        s = re.sub(r"^Republik Indonesia[.,]?\s*", "", (raw or "").strip(), flags=re.IGNORECASE).strip().rstrip(".")
        s = re.sub(r"^Ppu\b", "Peraturan KPPU", s, flags=re.IGNORECASE)
        s = TurabianFormatter._smart_title_case(s)
        s = re.sub(r"\bKppu\b", "KPPU", s)
        s = re.sub(r"\bUu\b", "UU", s)
        s = re.sub(r"\bPp\b", "PP", s)
        return s

    @staticmethod
    def _is_statute_source(source: Dict[str, Any], title: str) -> bool:
        return (
            (source.get("type") or "").lower() in ["statute", "legislation", "regulation"]
            or (source.get("origin_db") or "").lower() in ["jdih_bpk", "peraturan_go_id"]
            or bool(re.match(
                r"^(Undang-Undang|UU\s+No|Peraturan\s+Pemerintah|PP\s+No|Peraturan\s+Presiden|Perpres|Peraturan\s+Menteri|Permen|Peraturan\s+Komisi|Peraturan\s+KPPU|Peraturan\s+OJK|POJK|Peraturan\s+Bank\s+Indonesia|PBI|Peraturan\s+Mahkamah\s+Agung|Perma|Kitab\s+Undang-Undang|KUH)",
                title,
                flags=re.IGNORECASE,
            ))
        )

    @staticmethod
    def _clean_single_author_parts(author: Any) -> tuple[str, str]:
        """Kembalikan tuple (given, family) yang sudah dibersihkan dari NIM, gelar akademik, dan noise scraping."""
        def _strip_noise(s: str) -> str:
            s = re.sub(r"^\s*\d{6,20}\s+", "", s or "").strip()
            s = re.sub(r"\b\d{6,20}\b", "", s).strip()
            for g in [
                "Dr.", "Prof.", "H.", "Hj.", "M.Pd.I.", "M.Pd.", "M.Ag.", "S.Pd.I.", "S.Pd.",
                "S.Kom.", "M.Kom.", "S.T.", "M.T.", "S.Sos.", "M.Si.", "S.H.I.", "M.H.I.",
                "S.H.", "M.H.", "S.E.I.", "S.E.", "M.E.", "M.M.", "M.Ak.", "M.Sy.", "S.Sy.",
                "Ph.D.", "Lc.", "M.A.", "M.Sc.",
            ]:
                # Wajib cocok sebagai token gelar utuh (dengan titik & batas kata/koma/akhir), agar tidak memotong nama seperti Hairunnisa/Majid/Mahrus
                s = re.sub(r"(?:^|(?<=[\s,]))" + re.escape(g) + r"(?=\s|,|$)", "", s, flags=re.IGNORECASE)
            s = re.sub(r"[\s,]+\bdan\b[\s,]*$", "", s, flags=re.IGNORECASE)
            s = re.sub(r"^[\s,]*\bdan\b[\s,]+", "", s, flags=re.IGNORECASE)
            s = re.sub(r"\s*,\s*$", "", s)
            s = re.sub(r"\s+", " ", s).strip(" ,.-")
            return s

        if isinstance(author, str):
            full = TurabianFormatter._smart_title_case(_strip_noise(author))
            parts = full.split()
            if len(parts) <= 1:
                return ("", full)
            return (" ".join(parts[:-1]), parts[-1])
        if not isinstance(author, dict):
            return ("", "")
        given = TurabianFormatter._smart_title_case(_strip_noise(author.get("given") or ""))
        family = TurabianFormatter._smart_title_case(_strip_noise(author.get("family") or ""))
        return (given, family)

    @staticmethod
    def format_authors_footnote(authors: List[Any], short_form: bool = False) -> str:
        """
        Aturan Turabian Footnote:
        - Pertama kali (full note): 1 penulis (A), 2 penulis (A dan B), 3 penulis (A, B, dan C), >= 4 penulis (A et al.)
        - Pengulangan tidak berurutan (shortened note): hanya Nama Belakang (family) penulis pertama (+ et al. bila >= 4).
        """
        if not authors:
            return "Tanpa Penulis"

        parsed = []
        for a in authors:
            given, family = TurabianFormatter._clean_single_author_parts(a)
            full = f"{given} {family}".strip() if (given and family) else (family or given)
            if TurabianFormatter._is_corporate_author(full):
                last = full
            else:
                raw_last = family or full
                last = raw_last if len(raw_last.split()) > 4 else (raw_last.split()[-1] if raw_last else "")
            if full:
                parsed.append((full, last))

        if not parsed:
            return "Tanpa Penulis"

        n = len(parsed)
        if short_form:
            if n == 1:
                return parsed[0][1]
            elif n == 2:
                return f"{parsed[0][1]} dan {parsed[1][1]}"
            elif n == 3:
                return f"{parsed[0][1]}, {parsed[1][1]}, dan {parsed[2][1]}"
            else:
                return f"{parsed[0][1]} et al."

        if n == 1:
            return parsed[0][0]
        elif n == 2:
            return f"{parsed[0][0]} dan {parsed[1][0]}"
        elif n == 3:
            return f"{parsed[0][0]}, {parsed[1][0]}, dan {parsed[2][0]}"
        else:
            return f"{parsed[0][0]} et al."

    @staticmethod
    def _normalize_doi_url(doi: str) -> str:
        clean = (doi or "").strip()
        if not clean:
            return ""
        if clean.startswith("http://") or clean.startswith("https://"):
            return clean
        return f"https://doi.org/{clean}"

    @staticmethod
    def _get_journal_link(source: Dict[str, Any], raw_title: str) -> str:
        """Ambil link DOI resmi jurnal; jika kosong cari via CrossRef; hindari link CORE API mentah."""
        TurabianFormatter._apply_zotero_item_metadata(source)
        TurabianFormatter._enrich_metadata_from_crossref(source)
        doi_url = TurabianFormatter._normalize_doi_url(source.get("doi") or "")
        if doi_url:
            return doi_url

        url = (source.get("url") or "").strip()
        if "doi.org/" in url.lower():
            return url

        if url and not any(bad in url.lower() for bad in ["core.ac.uk/download", "api.core.ac.uk", "semanticscholar.org"]):
            return url
        return ""

    @staticmethod
    def generate_footnote(
        source: Dict[str, Any],
        page: str = None,
        is_first: bool = True,
        is_ibid: bool = False,
        same_page_as_prev: bool = False,
    ) -> str:
        TurabianFormatter._apply_zotero_item_metadata(source)
        raw_title = (source.get("title") or "Tanpa Judul").rstrip(".")
        title = TurabianFormatter._smart_title_case(raw_title)
        is_statute = TurabianFormatter._is_statute_source(source, raw_title)

        # Aturan 1: Pengulangan berurutan (sumber sama persis dengan footnote tepat sebelumnya) -> Ibid.
        if is_ibid:
            if is_statute:
                return "Ibid."
            raw_pg_ibid = str(page or "").strip()
            clean_pg_ibid = ""
            if raw_pg_ibid and "?" not in raw_pg_ibid:
                clean_pg_ibid = raw_pg_ibid if re.match(r"^(hlm|hal|p|pp)\.", raw_pg_ibid, re.I) else f"hlm. {raw_pg_ibid}"
            if same_page_as_prev or not clean_pg_ibid:
                return "Ibid."
            return f"Ibid., {clean_pg_ibid}."

        # Aturan 2: Undang-Undang / Peraturan Perundang-undangan -> hanya nama UU (tanpa hlm. dan tanpa link)
        if is_statute:
            clean_uu = TurabianFormatter._normalize_statute_title(raw_title)
            if not is_first:
                # Bentuk singkat UU untuk pengulangan tidak berurutan (misal: UU No. 30 Tahun 1999.)
                m_short_uu = re.match(r"^(Undang-Undang\s+(?:Nomor|No\.?)\s*\d+\s+Tahun\s+\d{4})", clean_uu, flags=re.IGNORECASE)
                if m_short_uu:
                    return f"{TurabianFormatter._smart_title_case(m_short_uu.group(1))}."
            return f"{clean_uu}."

        # Aturan 2b: Wawancara Lapangan / Newspaper Article (sinkron dengan format Zotero newspaperArticle)
        flags_d = source.get("flags") if isinstance(source.get("flags"), dict) else {}
        is_newspaper_interview = (
            (source.get("type") or "").lower() in ["newspaper-article", "newspaperarticle", "newspaper", "interview", "wawancara"]
            or (source.get("origin_db") or "").lower() == "wawancara_lapangan"
            or bool(flags_d.get("is_interview"))
        )
        if is_newspaper_interview:
            date_disp = (flags_d.get("interview_date_display") or str(source.get("year") or "t.t.")).strip()
            place_disp = (source.get("venue") or flags_d.get("interview_place") or "Lokasi Penelitian").strip()
            if not is_first:
                short_authors = TurabianFormatter.format_authors_footnote(source.get("authors") or [], short_form=True)
                return f'{short_authors}, "{raw_title}," {date_disp}.'
            inf_author = (flags_d.get("informant_name") or TurabianFormatter.format_authors_footnote(source.get("authors") or [], short_form=False)).strip()
            return f'{inf_author}, "{raw_title}," *{place_disp}*, {date_disp}.'

        # Lengkapi metadata jurnal (venue, volume, issue, doi) dari CrossRef jika belum lengkap
        TurabianFormatter._enrich_metadata_from_crossref(source)

        is_book = (source.get("type") or "").lower() in ["book", "book-chapter", "report"]
        raw_page = str(page or source.get("default_page") or source.get("page") or "").strip()
        if (not raw_page or "?" in raw_page) and source.get("pages"):
            m_first_pg = re.search(r"(\d+)", str(source.get("pages")))
            if m_first_pg:
                raw_page = m_first_pg.group(1)

        clean_pg = ""
        if raw_page and "?" not in raw_page:
            clean_pg = raw_page if re.match(r"^(hlm|hal|p|pp)\.", raw_page, re.I) else f"hlm. {raw_page}"

        # Aturan 3: Pengulangan tidak berurutan (sudah pernah dikutip sebelumnya) -> Shortened Note Turabian
        if not is_first:
            short_authors = TurabianFormatter.format_authors_footnote(source.get("authors") or [], short_form=True)
            words = title.split()
            short_title = title if len(words) <= 5 else " ".join(words[:5]) + "..."
            eff_short_pg = clean_pg
            if not eff_short_pg and source.get("pages"):
                m_sp = re.search(r"(\d+)", str(source.get("pages")))
                if m_sp:
                    eff_short_pg = f"hlm. {m_sp.group(1)}"
            pg_part = f", {eff_short_pg}" if eff_short_pg else ""
            if is_book:
                return f"{short_authors}, *{short_title}*{pg_part}."
            return f'{short_authors}, "{short_title}"{pg_part}.'

        # Aturan 4: Kemunculan pertama (Full Footnote Turabian)
        authors = TurabianFormatter.format_authors_footnote(source.get("authors") or [], short_form=False)
        year = source.get("year") or "t.t."
        publisher = TurabianFormatter._smart_title_case(source["publisher"]) if source.get("publisher") else "t.p."
        city = TurabianFormatter._smart_title_case(source["city"]) if source.get("city") else "t.t.p."

        if is_book:
            base = f"{authors}, *{title}* ({city}: {publisher}, {year})"
            if clean_pg:
                base += f", {clean_pg}"
            return f"{base}."

        raw_venue = (source.get("venue") or "").strip()
        if not raw_venue or raw_venue.lower() in ("jurnal", "jurnal ilmiah"):
            # Coba ambil dari raw metadata atau publisher (form upload/URL menyimpan nama jurnal di publisher)
            raw_d = source.get("raw") if isinstance(source.get("raw"), dict) else {}
            raw_venue = (
                raw_d.get("venue")
                or raw_d.get("journal_name")
                or (source.get("publisher") or "")
            ).strip()
            if raw_venue.lower() in ("t.p.", "jurnal", "jurnal ilmiah"):
                raw_venue = ""
        venue = TurabianFormatter._smart_title_case(raw_venue) if raw_venue else "Jurnal Ilmiah"

        volume = source.get("volume") or ""
        issue = source.get("issue") or ""
        vol_str = f" {volume}" if volume else ""
        issue_str = f", no. {issue}" if issue else ""
        base = f'{authors}, "{title}," *{venue}*{vol_str}{issue_str} ({year})'
        if clean_pg:
            base += f", {clean_pg}"
        j_link = TurabianFormatter._get_journal_link(source, raw_title)
        if j_link:
            base += f", {j_link}."
        else:
            base += "."
        return base

    @staticmethod
    def generate_bibliography_entry(source: Dict[str, Any]) -> str:
        raw_title = (source.get("title") or "Tanpa Judul").rstrip(".")
        title = TurabianFormatter._smart_title_case(raw_title)

        if TurabianFormatter._is_statute_source(source, raw_title):
            clean_uu = TurabianFormatter._normalize_statute_title(raw_title)
            return f"Republik Indonesia. *{clean_uu}*."

        TurabianFormatter._enrich_metadata_from_crossref(source)

        authors = source.get("authors") or []
        if not authors:
            author_str = "Tanpa Penulis"
        else:
            formatted = []
            for idx, a in enumerate(authors):
                given, family = TurabianFormatter._clean_single_author_parts(a)
                full_a = f"{given} {family}".strip() if (given and family) else (family or given)
                if idx == 0:
                    if TurabianFormatter._is_corporate_author(full_a):
                        formatted.append(full_a)
                    else:
                        formatted.append(f"{family}, {given}".strip(", ") if (family or given) else "Tanpa Penulis")
                else:
                    formatted.append(full_a)
            if len(formatted) == 1:
                author_str = formatted[0]
            elif len(formatted) == 2:
                author_str = f"{formatted[0]}, dan {formatted[1]}"
            elif len(formatted) == 3:
                author_str = f"{formatted[0]}, {formatted[1]}, dan {formatted[2]}"
            else:
                author_str = f"{formatted[0]}, et al."

        author_dot = author_str if author_str.endswith(".") else f"{author_str}."

        year = source.get("year") or "t.t."
        publisher = TurabianFormatter._smart_title_case(source["publisher"]) if source.get("publisher") else "t.p."
        city = TurabianFormatter._smart_title_case(source["city"]) if source.get("city") else "t.t.p."
        flags_bib = source.get("flags") if isinstance(source.get("flags"), dict) else {}
        is_news_bib = (
            (source.get("type") or "").lower() in ["newspaper-article", "newspaperarticle", "newspaper", "interview", "wawancara"]
            or (source.get("origin_db") or "").lower() == "wawancara_lapangan"
            or bool(flags_bib.get("is_interview"))
        )
        if is_news_bib:
            date_disp = (flags_bib.get("interview_date_display") or str(year)).strip()
            place_disp = (source.get("venue") or flags_bib.get("interview_place") or "Lokasi Penelitian").strip()
            return f'{author_dot} "{raw_title}." *{place_disp}*, {date_disp}.'

        is_book = (source.get("type") or "").lower() in ["book", "book-chapter", "report"]

        if is_book:
            return f"{author_dot} *{title}*. {city}: {publisher}, {year}."

        raw_venue = (source.get("venue") or "").strip()
        if not raw_venue or raw_venue.lower() in ("jurnal", "jurnal ilmiah"):
            raw_d = source.get("raw") if isinstance(source.get("raw"), dict) else {}
            raw_venue = (
                raw_d.get("venue")
                or raw_d.get("journal_name")
                or (source.get("publisher") or "")
            ).strip()
            if raw_venue.lower() in ("t.p.", "jurnal", "jurnal ilmiah"):
                raw_venue = ""
        venue = TurabianFormatter._smart_title_case(raw_venue) if raw_venue else "Jurnal Ilmiah"

        volume = source.get("volume") or ""
        issue = source.get("issue") or ""
        vol_str = f" {volume}" if volume else ""
        issue_str = f", no. {issue}" if issue else ""
        entry = f'{author_dot} "{title}." *{venue}*{vol_str}{issue_str} ({year})'
        j_link = TurabianFormatter._get_journal_link(source, raw_title)
        if j_link:
            entry += f". {j_link}."
        else:
            entry += "."
        return entry
