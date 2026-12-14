import json
import re
from typing import Dict, List, Optional

LEGAL_CONCEPT_EXPANSIONS = {
    "hukum ekonomi syariah": [
        "perbankan syariah", "jaminan produk halal", "surat berharga syariah negara",
        "pengelolaan zakat", "wakaf", "asuransi syariah", "sektor keuangan", "ekonomi syariah"
    ],
    "ekonomi syariah": [
        "perbankan syariah", "jaminan produk halal", "surat berharga syariah negara",
        "pengelolaan zakat", "wakaf", "sektor keuangan"
    ],
    "perbankan syariah": ["perbankan syariah", "bank indonesia", "otoritas jasa keuangan", "sektor keuangan"],
    "akad": ["perbankan syariah", "sektor keuangan", "perdagangan", "perlindungan konsumen"],
    "riba": ["perbankan syariah", "sektor keuangan"],
    "gadai": ["jaminan fidusia", "perbankan syariah", "sektor keuangan"],
    "halal": ["jaminan produk halal", "perlindungan konsumen", "pangan"],
    "zakat": ["pengelolaan zakat"],
    "hukum waris": ["peradilan agama", "administrasi kependudukan", "perkawinan", "agraria"],
    "waris": ["peradilan agama", "administrasi kependudukan", "perkawinan", "agraria"],
    "ahli waris": ["peradilan agama", "administrasi kependudukan", "perkawinan"],
    "kewarisan": ["peradilan agama", "administrasi kependudukan", "perkawinan"],
    "perkawinan": ["perkawinan", "peradilan agama", "administrasi kependudukan"],
    "perceraian": ["perkawinan", "peradilan agama"],
    "hibah": ["peradilan agama", "pengelolaan zakat", "wakaf"],
    "wasiat": ["peradilan agama", "wakaf"],
    "wakaf": ["wakaf"],
    "jual beli": ["perdagangan", "perlindungan konsumen", "informasi dan transaksi elektronik"],
    "e-commerce": ["perdagangan", "informasi dan transaksi elektronik", "perlindungan konsumen"],
    "transaksi elektronik": ["informasi dan transaksi elektronik", "perlindungan konsumen", "perdagangan"],
    "perlindungan konsumen": ["perlindungan konsumen", "perdagangan", "jaminan produk halal"],
    "hak cipta": ["hak cipta", "kekayaan intelektual"],
    "merek": ["merek dan indikasi geografis", "kekayaan intelektual"],
    "paten": ["paten", "kekayaan intelektual"],
    "kepailitan": ["kepailitan dan penundaan kewajiban pembayaran utang"],
    "persaingan usaha": ["larangan praktek monopoli dan persaingan usaha tidak sehat"],
    "pajak": ["ketentuan umum dan tata cara perpajakan", "pajak penghasilan", "pajak pertambahan nilai", "harmonisasi peraturan perpajakan"],
    "ketenagakerjaan": ["ketenagakerjaan", "cipta kerja"],
    "pidana": ["kitab undang-undang hukum pidana", "hukum acara pidana"],
    "perdata": ["jaminan fidusia", "hak tanggungan", "perdagangan", "perseroan terbatas"],
}

GENERIC_LEGAL_WORDS = {
    "hukum", "analisis", "tinjauan", "studi", "perspektif", "implementasi",
    "pengaruh", "penerapan", "efektivitas", "peran", "upaya", "strategi",
    "undang", "peraturan", "dalam", "dan", "atau", "yang", "untuk", "pada",
    "tentang", "terhadap", "bagaimana", "mengapa", "apakah", "menurut", "berdasarkan",
    "kasus", "kabupaten", "kota", "tahun", "indonesia", "nasional"
}

_AI_EXPANSION_CACHE: Dict[str, object] = {}


def _clean_tokens(text: str) -> List[str]:
    words = [
        w for w in re.findall(r"[a-zA-Z0-9\u00C0-\u024F]{3,}", (text or "").lower())
        if w not in GENERIC_LEGAL_WORDS
    ]
    out: List[str] = []
    for w in words:
        if w not in out:
            out.append(w)
    return out


def expand_legal_concepts(query: str) -> List[str]:
    """Memperluas kueri menjadi daftar frasa UU/regulasi Indonesia yang relevan secara otomatis."""
    q_low = re.sub(r"\s+", " ", (query or "")).strip().lower()
    if not q_low:
        return []

    if q_low in _AI_EXPANSION_CACHE and isinstance(_AI_EXPANSION_CACHE[q_low], list):
        return list(_AI_EXPANSION_CACHE[q_low])

    expanded: List[str] = []
    for key, terms in LEGAL_CONCEPT_EXPANSIONS.items():
        if key in q_low or all(w in q_low for w in key.split() if len(w) > 3):
            for t in terms:
                if t not in expanded:
                    expanded.append(t)

    core_words = _clean_tokens(q_low)
    if core_words:
        core_phrase = " ".join(core_words)
        if core_phrase not in expanded:
            expanded.insert(0, core_phrase)
        for w in core_words:
            if w not in expanded:
                expanded.append(w)

    res = expanded[:8]
    _AI_EXPANSION_CACHE[q_low] = res
    return list(res)


async def expand_legal_concepts_ai(query: str) -> List[str]:
    """Ekspansi kata kunci regulasi dinamis memakai AI (9Router) + kamus konseptual (ber-cache)."""
    ctx = await expand_contextual_queries(query=query)
    return ctx.get("regulation_queries") or expand_legal_concepts(query)


async def expand_contextual_queries(
    query: str,
    title: str = "",
    theme: str = "",
    research_questions: Optional[List[str]] = None,
) -> Dict[str, List[str]]:
    """
    Memperluas kata kunci secara otomatis untuk Buku, Jurnal, dan Regulasi/UU
    dengan tetap menjaga keselarasan pada: Kata Kunci Utama + Judul + Tema + Rumusan Masalah.
    """
    q_clean = re.sub(r"\s+", " ", (query or "")).strip()
    t_clean = re.sub(r"\s+", " ", (title or "")).strip()
    th_clean = re.sub(r"\s+", " ", (theme or "")).strip()
    rqs = [re.sub(r"\s+", " ", x).strip() for x in (research_questions or []) if x and x.strip()]

    cache_key = f"ctx::{q_clean.lower()}||{t_clean.lower()}||{th_clean.lower()}||{'|'.join(r.lower() for r in rqs)}"
    if cache_key in _AI_EXPANSION_CACHE and isinstance(_AI_EXPANSION_CACHE[cache_key], dict):
        cached = _AI_EXPANSION_CACHE[cache_key]
        return {k: list(v) for k, v in cached.items()}

    q_toks = _clean_tokens(q_clean)
    th_toks = _clean_tokens(th_clean)
    ti_toks = _clean_tokens(t_clean)
    rq_toks: List[str] = []
    for r in rqs:
        for w in _clean_tokens(r):
            if w not in rq_toks:
                rq_toks.append(w)

    def _dedup_phrases(items: List[str], max_len: int = 6) -> List[str]:
        out: List[str] = []
        for it in items:
            c = re.sub(r"\s+", " ", (it or "")).strip()
            if len(c) >= 3 and c.lower() not in [x.lower() for x in out]:
                out.append(c)
        return out[:max_len]

    # Basis deterministik yang terikat erat pada Kata Kunci Utama + Tema + Judul + Rumusan Masalah
    anchor_phrase = " ".join(q_toks[:3]) if q_toks else q_clean
    q_plus_theme = " ".join(list(dict.fromkeys(q_toks[:2] + th_toks[:2]))[:3])
    q_plus_rq = " ".join(list(dict.fromkeys(q_toks[:2] + rq_toks[:2]))[:3])
    q_plus_title = " ".join(list(dict.fromkeys(q_toks[:2] + ti_toks[:2]))[:3])

    base_books = _dedup_phrases([
        q_clean,
        anchor_phrase,
        q_plus_theme,
        " ".join(th_toks[:3]),
        " ".join(ti_toks[:3]),
        q_plus_rq,
    ])
    base_journals = _dedup_phrases([
        q_clean,
        q_plus_rq,
        q_plus_theme,
        q_plus_title,
        " ".join(rq_toks[:3]),
        " ".join(ti_toks[:3]),
    ])
    base_regs = _dedup_phrases(
        expand_legal_concepts(f"{q_clean} {th_clean} {' '.join(rqs)}") + [anchor_phrase, q_plus_theme]
    )

    # Perkaya dengan AI (9Router) agar menjangkau sinonim akademik, istilah buku teks, dan UU terkait
    if q_clean:
        try:
            from backend.app.llm.client import LLMClient
            client = LLMClient(purpose="humanize")
            rq_str = "; ".join(rqs[:3]) if rqs else "-"
            sys_p = (
                "Anda pustakawan hukum dan akademik Indonesia. "
                "Jawab HANYA dengan JSON object valid tanpa markdown atau penjelasan."
            )
            usr_p = (
                f"Kata kunci utama user: {q_clean}\n"
                f"Tema penelitian: {th_clean or '-'}\n"
                f"Judul penelitian: {t_clean or '-'}\n"
                f"Rumusan masalah user: {rq_str}\n\n"
                "Buat perluasan frasa pencarian pendek (2-4 kata per frasa) yang WAJIB tetap sejalan dengan kata kunci utama, tema, judul, dan rumusan masalah di atas (jangan menyimpang ke topik lain):\n"
                '1. "books": 3 frasa konsep/teori untuk mencari buku referensi (gabungan Indonesia/Inggris).\n'
                '2. "journals": 3 frasa fokus variabel/kasus untuk mencari artikel jurnal.\n'
                '3. "regulations": 4 frasa resmi (2-3 kata) yang benar-benar ada di judul UU/PP/Inpres pada database JDIH BPK RI (hindari istilah buku teks seperti "kitab undang-undang" atau "asas", gunakan frasa judul UU seperti "peradilan agama", "perkawinan", "administrasi kependudukan", "perbankan syariah").\n'
                'Format JSON wajib: {"books": [...], "journals": [...], "regulations": [...]}'
            )
            raw = await client.generate_completion(sys_p, usr_p)
            m = re.search(r"\{.*\}", raw or "", re.S)
            if m:
                parsed = json.loads(m.group(0))
                ai_books = [re.sub(r"[^a-zA-Z0-9\s\-]", "", str(x)).strip() for x in (parsed.get("books") or [])]
                ai_journals = [re.sub(r"[^a-zA-Z0-9\s\-]", "", str(x)).strip() for x in (parsed.get("journals") or [])]
                ai_regs = [re.sub(r"[^a-zA-Z0-9\s\-]", "", str(x)).strip().lower() for x in (parsed.get("regulations") or [])]

                base_books = _dedup_phrases([q_clean] + ai_books + base_books, max_len=6)
                base_journals = _dedup_phrases([q_clean] + ai_journals + base_journals, max_len=6)
                base_regs = _dedup_phrases(ai_regs + base_regs, max_len=8)
        except Exception:
            pass

    result = {
        "books": base_books or [q_clean],
        "journals": base_journals or [q_clean],
        "regulations": base_regs or [q_clean],
    }
    _AI_EXPANSION_CACHE[cache_key] = result
    return {k: list(v) for k, v in result.items()}
