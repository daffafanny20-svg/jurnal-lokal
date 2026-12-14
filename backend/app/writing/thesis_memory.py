"""
Structured Thesis Memory Extractor (Opsi C)
Menggantikan pemotongan mentah clean_body[:2500] untuk proyek Skripsi agar
koherensi lintas bab (Bab I -> II -> III -> IV -> V) tetap utuh dan tajam.
"""

import re
from typing import List, Tuple, Any


def _extract_headings(md: str) -> List[str]:
    return [
        re.sub(r"^#{1,6}\s+", "", ln).strip()
        for ln in md.splitlines()
        if re.match(r"^\s*#{2,4}\s+\S+", ln)
    ][:18]


def _extract_markdown_tables(md: str, max_tables: int = 4) -> List[str]:
    tables: List[str] = []
    buf: List[str] = []
    for ln in md.splitlines():
        if ln.strip().startswith("|") and "|" in ln.strip()[1:]:
            buf.append(ln.strip())
        else:
            if len(buf) >= 3:
                tables.append("\n".join(buf[:20]))
                if len(tables) >= max_tables:
                    break
            buf = []
    if len(buf) >= 3 and len(tables) < max_tables:
        tables.append("\n".join(buf[:20]))
    return tables


def _extract_key_paragraphs(md: str, keywords: Tuple[str, ...], max_chars: int = 1800) -> str:
    paras = [p.strip() for p in re.split(r"\n\s*\n", md) if len(p.strip()) > 40 and not p.strip().startswith("|")]
    selected: List[str] = []
    used = 0
    for p in paras:
        low = p.lower()
        if any(k in low for k in keywords):
            if used + len(p) > max_chars:
                break
            selected.append(p)
            used += len(p)
    if not selected and paras:
        selected = paras[:3]
    return "\n\n".join(selected)[:max_chars]


def build_structured_thesis_memory(
    prev_rows: List[Tuple[Any, Any]],
    target_title: str,
    target_kind: str,
    doc_type: str,
) -> str:
    """
    Menyusun memori lintas-bab terstruktur khusus untuk Skripsi.
    Untuk makalah/jurnal tetap mempertahankan perilaku ringkas yang aman.
    """
    is_target_conclusion = (
        (target_kind or "").lower() in ("conclusion", "abstract")
        or any(k in (target_title or "").lower() for k in ("penutup", "kesimpulan", "abstrak"))
    )
    is_skripsi = (doc_type or "skripsi").lower().strip() == "skripsi"

    blocks: List[str] = []
    for p_node, p_sec in prev_rows:
        raw_md = (getattr(p_sec, "content_md", "") or "").strip()
        if not raw_md:
            continue
        clean_body = re.split(r"###\s*Catatan Kaki", raw_md, maxsplit=1)[0].strip()
        p_title = getattr(p_node, "title", "") or ""
        p_low = p_title.lower()

        if is_target_conclusion:
            if "bab i " in p_low or "pendahuluan" in p_low:
                m_rm = re.search(r"((?:1\.2|B\.)\s+Rumusan Masalah[\s\S]{0,1400})", clean_body, flags=re.IGNORECASE)
                excerpt = m_rm.group(1).strip() if m_rm else clean_body[:1400]
                blocks.append(f"=== {p_title} (Acuan Rumusan Masalah) ===\n{excerpt}")
            elif any(k in p_low for k in ("pembahasan", "hasil", "bab ii ", "bab iv ")):
                blocks.append(f"=== {p_title} (Sumber Utama Penarikan Kesimpulan) ===\n{clean_body[:12000]}")
            continue

        if not is_skripsi:
            blocks.append(f"=== {p_title} ===\n{clean_body[:2500]}")
            continue

        # === THESIS MEMORY TERSTRUKTUR KHUSUS SKRIPSI ===
        headings = _extract_headings(clean_body)
        headings_txt = ("Sub-bab: " + "; ".join(headings)) if headings else ""
        tables = _extract_markdown_tables(clean_body, max_tables=2)
        tables_txt = ("\n\nTabel Penting:\n" + "\n\n".join(tables)) if tables else ""

        if "bab i" in p_low and "bab ii" not in p_low and "bab iii" not in p_low and "bab iv" not in p_low:
            m_rm = re.search(r"(1\.2\s+Rumusan Masalah[\s\S]{0,1400})", clean_body, flags=re.IGNORECASE)
            rm_txt = m_rm.group(1).strip() if m_rm else clean_body[:1200]
            key_txt = _extract_key_paragraphs(clean_body, ("masalah", "tujuan", "kesenjangan", "urgensi", "fenomena"), max_chars=1400)
            blocks.append(f"=== MEMORI {p_title} ===\n{headings_txt}\n{rm_txt}\n\nInti Latar Belakang:\n{key_txt}")
        elif "bab ii" in p_low and "bab iii" not in p_low:
            # Ekstrak teori inti, variabel, kerangka berpikir & penelitian terdahulu agar Bab IV bisa berdialog dengan Bab II!
            theory_txt = _extract_key_paragraphs(
                clean_body,
                ("teori", "konsep", "indikator", "variabel", "hipotesis", "kerangka", "penelitian terdahulu", "menurut"),
                max_chars=2400,
            )
            blocks.append(f"=== MEMORI TEORI & PENELITIAN TERDAHULU ({p_title}) ===\n{headings_txt}\n{theory_txt}{tables_txt}")
        elif "bab iii" in p_low or (getattr(p_node, "kind", "") or "").lower() == "methodology":
            method_txt = _extract_key_paragraphs(
                clean_body,
                ("populasi", "sampel", "informan", "instrumen", "analisis", "uji", "regresi", "triangulasi", "variabel", "pendekatan"),
                max_chars=2000,
            )
            blocks.append(f"=== MEMORI METODOLOGI ({p_title}) ===\n{headings_txt}\n{method_txt}{tables_txt}")
        else:
            body_snip = clean_body[:3200]
            blocks.append(f"=== MEMORI {p_title} ===\n{headings_txt}\n{body_snip}{tables_txt}")

    return "\n\n".join(blocks).strip()
