"""
Peta Penomoran Lampiran Tunggal untuk Skripsi.
Dipakai bersama oleh generate.py (konteks penulisan & rujukan silang di Bab II-IV)
dan DocxBuilder._build_skripsi_appendices() agar nomor Lampiran 1..N 100% sinkron.
"""

from typing import Any, Dict, List


_TEST_LABELS = {
    "financial_ratios": "Analisis Rasio Keuangan & Tren Time-Series",
    "full_skripsi_suite": "Paket Lengkap OLS, Asumsi Klasik & Korelasi",
    "multiple_regression": "Regresi Linear Berganda (OLS)",
    "regression": "Regresi Linear & Asumsi Klasik",
    "reliability": "Validitas & Reliabilitas (Cronbach's Alpha)",
    "correlation": "Korelasi & Matriks Korelasi",
    "ttest": "Uji-t (Independent t-test)",
    "anova": "One-Way ANOVA",
    "mann_whitney": "Mann-Whitney U",
}


def compute_skripsi_appendix_map(ri_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Mengembalikan daftar terurut item Lampiran 1..N sesuai standar urutan Skripsi:
    1. Output Pengolahan Data Statistik & Grafik (kind == 'data')
    2. Transkrip Wawancara Lengkap (kind == 'audio')
    3. Bagan Akademik & Dokumentasi Penelitian (kind in ('diagram', 'image'))
    Setiap entri berisi: number, title, kind, items (list of ri dicts), ids (set of item ids).
    """
    items = [it for it in (ri_items or []) if isinstance(it, dict)]
    entries: List[Dict[str, Any]] = []
    num = 1

    # 1. Data statistik
    for it in items:
        if (it.get("kind") or "").lower() == "data":
            ttype = ((it.get("hypothesis") or {}).get("test_type") or "").lower()
            t_lbl = _TEST_LABELS.get(ttype, ttype.upper() if ttype else "Statistik")
            base_lbl = it.get("label") or it.get("filename") or "Dataset"
            entries.append({
                "number": num,
                "title": f"Output Pengolahan Data Statistik ({t_lbl}) — {base_lbl}",
                "kind": "data",
                "items": [it],
                "ids": {it.get("id")},
            })
            num += 1

    # 2. Audio wawancara
    for it in items:
        if (it.get("kind") or "").lower() == "audio":
            entries.append({
                "number": num,
                "title": f"Transkrip Wawancara — {it.get('label') or 'Informan'}",
                "kind": "audio",
                "items": [it],
                "ids": {it.get("id")},
            })
            num += 1

    # 3. Bagan & dokumentasi gambar (digabung 1 lampiran)
    visuals = [it for it in items if (it.get("kind") or "").lower() in ("diagram", "image")]
    if visuals:
        entries.append({
            "number": num,
            "title": "Bagan Akademik dan Dokumentasi Penelitian",
            "kind": "visual",
            "items": visuals,
            "ids": {it.get("id") for it in visuals},
        })
        num += 1

    return entries


def get_appendix_number_for_item(appendix_entries: List[Dict[str, Any]], item_id: Any) -> int | None:
    for e in appendix_entries:
        if item_id in e.get("ids", set()):
            return e["number"]
    return None
