import math
import re
from typing import List, Dict, Any, Optional
from rapidfuzz import fuzz
from rank_bm25 import BM25Okapi

STOPWORDS_RANK = {
    "dan", "atau", "yang", "di", "ke", "dari", "untuk", "pada", "dalam", "dengan",
    "tentang", "terhadap", "analisis", "studi", "tinjauan", "pengaruh", "implementasi",
    "perspektif", "menurut", "berdasarkan", "kasus", "kabupaten", "kota", "tahun",
    "upaya", "peran", "strategi", "efektivitas", "pelaksanaan", "penerapan",
    "the", "and", "of", "in", "to", "a", "an", "for", "on", "with", "study", "analysis",
}


class SourceRankingEngine:
    def __init__(self):
        pass

    def normalize_str(self, text: str) -> str:
        if not text:
            return ""
        return re.sub(r"[^a-z0-9]", "", text.lower())

    @staticmethod
    def _extract_keywords(text: str) -> List[str]:
        words = [
            w for w in re.findall(r"[a-zA-Z0-9\u00C0-\u024F]{3,}", (text or "").lower())
            if w not in STOPWORDS_RANK
        ]
        seen: List[str] = []
        for w in words:
            if w not in seen:
                seen.append(w)
        return seen

    @classmethod
    def _build_bigrams(cls, tokens: List[str]) -> List[str]:
        return [f"{tokens[i]} {tokens[i+1]}" for i in range(len(tokens) - 1)]

    def deduplicate(self, sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        seen_dois = set()
        unique_sources = []

        for s in sources:
            doi = s.get("doi")
            if doi:
                norm_doi = doi.strip().lower()
                if norm_doi in seen_dois:
                    existing = next(item for item in unique_sources if (item.get("doi") or "").strip().lower() == norm_doi)
                    if not existing.get("abstract") and s.get("abstract"):
                        existing["abstract"] = s.get("abstract")
                    continue
                seen_dois.add(norm_doi)
                unique_sources.append(s)
            else:
                title = self.normalize_str(s.get("title", ""))
                authors = s.get("authors", [])
                first_author = self.normalize_str(authors[0].get("family", "")) if authors else ""
                year = str(s.get("year", ""))

                is_dup = False
                for existing in unique_sources:
                    if not existing.get("doi"):
                        ex_title = self.normalize_str(existing.get("title", ""))
                        ex_authors = existing.get("authors", [])
                        ex_first_author = self.normalize_str(ex_authors[0].get("family", "")) if ex_authors else ""
                        ex_year = str(existing.get("year", ""))

                        title_sim = fuzz.ratio(title, ex_title)
                        if title_sim > 85 and year == ex_year and first_author == ex_first_author:
                            is_dup = True
                            if not existing.get("abstract") and s.get("abstract"):
                                existing["abstract"] = s.get("abstract")
                            break
                if not is_dup:
                    unique_sources.append(s)

        return unique_sources

    def calculate_scores(
        self,
        sources: List[Dict[str, Any]],
        query_text: str,
        user_keywords: Optional[str] = None,
        project_title: Optional[str] = None,
        project_theme: Optional[str] = None,
        research_questions: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        if not sources:
            return []

        from backend.app.sources.legal_expander import expand_legal_concepts

        rq_joined = " ".join(research_questions or [])
        kw_tokens = self._extract_keywords(user_keywords or query_text)
        title_tokens = self._extract_keywords(project_title or "")
        theme_tokens = self._extract_keywords(project_theme or "")
        rq_tokens = self._extract_keywords(rq_joined)
        expanded_terms = expand_legal_concepts(f"{user_keywords or ''} {project_theme or ''} {rq_joined}")
        exp_tokens = self._extract_keywords(" ".join(expanded_terms))
        all_tokens = self._extract_keywords(
            f"{user_keywords or ''} {project_theme or ''} {project_title or ''} {rq_joined} {query_text or ''}"
        )

        kw_bigrams = self._build_bigrams(kw_tokens)
        proj_bigrams = self._build_bigrams(theme_tokens + title_tokens)

        tokenized_corpus = []
        for s in sources:
            t = s.get("title") or ""
            a = s.get("abstract") or ""
            combined = f"{t} {t} {t} {a}".lower()
            tokenized_corpus.append(re.findall(r"\w+", combined))

        bm25 = BM25Okapi(tokenized_corpus)
        tokenized_query = all_tokens if all_tokens else re.findall(r"\w+", (query_text or "").lower())
        bm25_scores = bm25.get_scores(tokenized_query)
        max_bm25 = max(bm25_scores) if len(bm25_scores) > 0 and max(bm25_scores) > 0 else 1.0

        scored_sources = []
        for i, s in enumerate(sources):
            stype = (s.get("type") or "").lower().strip()
            origin = (s.get("origin_db") or "").lower().strip()
            is_statute = stype in ("statute", "legislation", "regulation") or origin in ("jdih_bpk", "peraturan_go_id")
            is_book = stype in ("book", "monograph", "book-chapter", "reference-book", "edited-book") or (
                origin in ("openlibrary", "google_books", "crossref_books", "doab", "bintang_pusnas", "archive_org", "repo_uinsatu")
                and stype not in ("journal-article", "article", "thesis", "dissertation")
            )

            title_low = (s.get("title") or "").lower()
            abs_low = (s.get("abstract") or "").lower()
            full_text = f"{title_low} {abs_low}"

            matched_all = [w for w in all_tokens if w in full_text]
            if all_tokens and len(matched_all) == 0 and not is_statute:
                continue

            # 1. Kesesuaian terhadap Kata Kunci yang Dipilih User (maks. 35 poin)
            if kw_tokens:
                kw_in_title = sum(1 for w in kw_tokens if w in title_low)
                kw_in_any = sum(1 for w in kw_tokens if w in full_text)
                kw_ratio = (0.65 * (kw_in_title / len(kw_tokens))) + (0.35 * (kw_in_any / len(kw_tokens)))
                kw_phrase_bonus = min(8.0, sum(4.0 for bg in kw_bigrams if bg in full_text))
                kw_pts = min(35.0, (kw_ratio * 27.0) + kw_phrase_bonus)
            else:
                kw_pts = 18.0

            # 2. Kesesuaian terhadap Judul, Tema, & Rumusan Masalah Proyek (maks. 30 poin)
            proj_pool = list(dict.fromkeys(theme_tokens + title_tokens + rq_tokens))
            if proj_pool:
                proj_in_title = sum(1 for w in proj_pool if w in title_low)
                proj_in_any = sum(1 for w in proj_pool if w in full_text)
                proj_ratio = (0.65 * (proj_in_title / len(proj_pool))) + (0.35 * (proj_in_any / len(proj_pool)))
                proj_phrase_bonus = min(7.0, sum(3.5 for bg in proj_bigrams if bg in full_text))
                proj_pts = min(30.0, (proj_ratio * 23.0) + proj_phrase_bonus)
            else:
                proj_pts = kw_pts * 0.85

            # Khusus Peraturan/UU: nilai kecocokan konsep ekspansi kontekstual (kueri + tema + judul + rumusan masalah)
            if is_statute:
                flags = s.get("flags") or {}
                mapped_topic = str(flags.get("matched_legal_topic") or "").lower()
                exp_hits = sum(1 for ph in expanded_terms if ph in full_text)
                if (mapped_topic and mapped_topic in full_text) or exp_hits > 0:
                    kw_pts = max(kw_pts, min(34.0, 25.0 + (exp_hits * 3.0)))
                    proj_pts = max(proj_pts, min(29.0, 22.0 + (exp_hits * 2.5)))
                q_statute_refs = re.findall(r"(?:uu|undang-undang|pp|perpres|permen|pojk|perma|pasal|nomor|no\.?)\s*\d+(?:\s*tahun\s*\d{4})?", f"{query_text or ''} {user_keywords or ''}".lower())
                if q_statute_refs and any(ref.strip() in full_text for ref in q_statute_refs):
                    kw_pts = min(35.0, max(kw_pts + 10.0, 28.0))
                    proj_pts = min(30.0, max(proj_pts + 8.0, 24.0))
            elif is_book and abs_low:
                # Untuk Buku, judul sering bersifat umum (misal 'Hukum Dagang'), sehingga isi/daftar isi di abstract diberi bobot utama
                abs_kw_hits = sum(1 for w in kw_tokens if w in abs_low) if kw_tokens else 0
                abs_proj_hits = sum(1 for w in proj_pool if w in abs_low) if proj_pool else 0
                if kw_tokens and abs_kw_hits > 0:
                    kw_pts = min(35.0, max(kw_pts, (abs_kw_hits / len(kw_tokens)) * 32.0))
                if proj_pool and abs_proj_hits > 0:
                    proj_pts = min(30.0, max(proj_pts, (abs_proj_hits / len(proj_pool)) * 27.0))

            # 3. Kepadatan Semantik BM25 Terkalibrasi akar kuadrat (maks. 15 poin)
            bm25_norm = float(bm25_scores[i] / max_bm25) if max_bm25 > 0 else 0.0
            bm25_pts = math.sqrt(max(0.0, bm25_norm)) * 15.0

            topic_relevance_total = round(min(80.0, kw_pts + proj_pts + bm25_pts), 1)

            # 4. Kelengkapan Metadata Bibliografi yang Adil untuk Buku, UU, dan Jurnal (maks. 10 poin)
            meta_pts = 0.0
            if is_statute:
                if s.get("title"):
                    meta_pts += 4.0
                if s.get("publisher"):
                    meta_pts += 3.0
                if s.get("year"):
                    meta_pts += 3.0
            elif is_book:
                if s.get("publisher"):
                    meta_pts += 3.5
                if s.get("city") or s.get("pages") or (s.get("flags") or {}).get("isbn"):
                    meta_pts += 3.5
                if s.get("abstract"):
                    meta_pts += 3.0
            else:
                if s.get("venue"):
                    meta_pts += 3.0
                if s.get("doi"):
                    meta_pts += 3.5
                if s.get("abstract"):
                    meta_pts += 3.5

            # 5. Kebaruan / Status Berlaku & Akses Sumber (maks. 10 poin)
            year = s.get("year")
            recency_pts = 0.0
            if is_statute:
                recency_pts = 6.0
            elif year:
                try:
                    y = int(year)
                    if y >= 2022:
                        recency_pts = 6.0
                    elif y >= 2018:
                        recency_pts = 4.5
                    elif y >= 2012:
                        recency_pts = 3.0
                    else:
                        recency_pts = 2.0
                except Exception:
                    recency_pts = 2.0

            oa_pts = 4.0 if (s.get("oa_url") or s.get("url")) else 0.0

            total_score = round(min(100.0, topic_relevance_total + meta_pts + recency_pts + oa_pts), 1)

            breakdown = {
                "bm25_score": topic_relevance_total,
                "keyword_match_score": round(kw_pts, 1),
                "title_theme_match_score": round(proj_pts, 1),
                "recency_score": round(recency_pts, 1),
                "citation_score": round(min(10.0, (math.log((s.get("cited_by_count", 0) or 0) + 1) / math.log(101)) * 10.0), 1),
                "completeness_score": round(meta_pts, 1),
                "open_access_score": round(oa_pts, 1),
            }

            s_copy = dict(s)
            s_copy["relevance_score"] = total_score
            s_copy["score_breakdown"] = breakdown
            scored_sources.append(s_copy)

        scored_sources.sort(key=lambda x: x["relevance_score"], reverse=True)
        return scored_sources
