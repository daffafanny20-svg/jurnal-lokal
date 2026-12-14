import re
import httpx
from fastapi import HTTPException
from backend.app.writing.engine import WritingEngine


def _build_doctype_revise_rules(doc_type: str, research_type: str, section_title: str) -> str:
    dtype = (doc_type or "skripsi").lower().strip()
    title_up = (section_title or "").upper()
    if dtype == "jurnal":
        no_fn = "ABSTRAK" in title_up or "SIMPULAN" in title_up or "KESIMPULAN" in title_up
        fn_rule = (
            "- Bagian ini (ABSTRAK/SIMPULAN) WAJIB bersih tanpa penanda footnote `[^n]`."
            if no_fn
            else "- Pertahankan seluruh penanda footnote `[^n]` yang ada; DILARANG memakai gaya bodynote `(Nama, Tahun)`."
        )
        return (
            "ATURAN KHUSUS ARTIKEL JURNAL ILMIAH (IMRaD):\n"
            "- Gunakan gaya bahasa akademik padat, analitis, dan paragraf naratif mengalir (hindari daftar bullet kecuali memang diminta pengguna).\n"
            f"{fn_rule}\n"
            "- DILARANG mengarang data lapangan, angka statistik, tabel putusan, atau referensi fiktif di luar daftar sumber proyek.\n"
            "- Gunakan sub-judul Markdown `### ...` jika perlu memisahkan sub-pembahasan."
        )
    if dtype == "makalah":
        return (
            "ATURAN KHUSUS MAKALAH AKADEMIK (3 BAB):\n"
            "- Gunakan penomoran sub-bab huruf kapital (`A.`, `B.`, `C.`) sesuai pedoman makalah.\n"
            "- Tulis dalam paragraf naratif mengalir yang sistematis dan menjawab Rumusan Masalah.\n"
            "- Pertahankan seluruh penanda footnote `[^n]` (gaya Turabian); DILARANG mengubahnya menjadi bodynote `(Nama, Tahun)`."
        )
    return (
        f"ATURAN KHUSUS SKRIPSI / TUGAS AKHIR (Metodologi: {research_type or 'literature'}):\n"
        "- Gunakan struktur dan penomoran sub-bab akademis yang konsisten dengan bab terkait.\n"
        "- Tulis uraian mendalam dalam paragraf naratif mengalir dengan argumentasi teoretis/normatif/empiris yang tajam.\n"
        "- Pertahankan seluruh penanda footnote `[^n]` (gaya Turabian); DILARANG mengarang referensi di luar sumber proyek."
    )


async def _call_llm_for_revision(engine: WritingEngine, system_prompt: str, user_prompt: str) -> str:
    """Jalankan revisi terarah sepenuhnya melalui 9Router (LLMClient dengan auto-failover)."""
    from backend.app.llm.client import LLMClient

    client = getattr(engine, "llm_client", None) or LLMClient(purpose="writing")
    result = await client.generate_completion(system_prompt, user_prompt)
    cleaned = (result or "").strip()
    if not cleaned or cleaned.startswith("[KESALAHAN"):
        raise HTTPException(
            status_code=502,
            detail=cleaned or "9Router gagal memproses revisi terarah.",
        )
    return cleaned
