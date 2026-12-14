import re
import json
import asyncio
from typing import Any, Dict, List
from backend.app.llm.client import LLMClient


async def _call_humanizer_combo_async(system_prompt: str, user_prompt: str) -> str:
    """Gunakan jalur resmi LLMClient(purpose='humanize') -> 9Router 'humanizer-combo' secara langsung."""
    client = LLMClient(purpose="humanize")
    return await client.generate_completion(system_prompt, user_prompt)


def _run_coro_sync(coro) -> str:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(lambda: asyncio.run(coro)).result(timeout=120)
    return asyncio.run(coro)


def extract_page_quotes_with_ai(title: str, page_texts: Dict[str, str], max_pages: int = 12) -> tuple[List[Dict[str, str]], str]:
    """Baca teks per halaman PDF dengan 9Router (humanizer-combo) dan ambil kutipan + nomor halaman asli."""
    if not isinstance(page_texts, dict) or not page_texts:
        return [], "empty"

    sorted_pgs = sorted(page_texts.keys(), key=lambda x: int(re.sub(r"\D", "", str(x)) or 0))
    if len(sorted_pgs) > max_pages:
        step = len(sorted_pgs) / float(max_pages)
        chosen = [sorted_pgs[int(i * step)] for i in range(max_pages)]
    else:
        chosen = sorted_pgs

    chunks = []
    for pg in chosen:
        clean_txt = re.sub(r"\s+", " ", str(page_texts.get(pg) or "")).strip()[:550]
        if clean_txt:
            chunks.append(f"[HALAMAN {pg}]: {clean_txt}")

    if not chunks:
        return [], "empty"

    sys_prompt = (
        "Anda asisten ekstraksi kutipan dan nomor halaman PDF akademik berbahasa Indonesia. "
        "Jawab HANYA dengan JSON array valid tanpa teks pengantar dan tanpa blok markdown."
    )
    user_prompt = (
        f"Judul Sumber: {title}\n"
        "Tugas: Baca potongan isi tiap halaman di bawah ini, lalu ekstrak 5 sampai 8 poin/kutipan penting untuk sitasi karya ilmiah.\n"
        "Aturan wajib:\n"
        "1. Nilai 'page' HARUS sama persis dengan angka pada label [HALAMAN X] tempat gagasan/kutipan tersebut tertulis.\n"
        "2. Jangan mengarang nomor halaman di luar label yang diberikan.\n"
        '3. Format output WAJIB JSON array: [{"page": "176", "topic": "topik singkat", "quote": "kutipan atau ringkasan isi halaman"}]\n\n'
        + "\n".join(chunks)
    )

    try:
        raw_resp = _run_coro_sync(_call_humanizer_combo_async(sys_prompt, user_prompt))
    except Exception as e:
        print(f"[AI Page Reader] humanizer-combo error: {e}")
        return [], "none"

    if not raw_resp or raw_resp.startswith("[KESALAHAN"):
        print(f"[AI Page Reader] humanizer-combo gagal: {str(raw_resp)[:160]}")
        return [], "none"

    m_json = re.search(r"\[[\s\S]*\]", raw_resp)
    if not m_json:
        return [], "9router:humanizer-combo"

    try:
        items = json.loads(m_json.group(0))
        valid_quotes: List[Dict[str, str]] = []
        valid_pg_set = {str(p) for p in sorted_pgs}
        for it in items:
            if not isinstance(it, dict):
                continue
            pg_str = re.sub(r"\D", "", str(it.get("page") or ""))
            if pg_str in valid_pg_set:
                valid_quotes.append({
                    "page": pg_str,
                    "topic": str(it.get("topic") or "").strip()[:180],
                    "quote": str(it.get("quote") or "").strip()[:350],
                })
        return valid_quotes, "9router:humanizer-combo"
    except Exception:
        return [], "9router:humanizer-combo"
