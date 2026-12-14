import json
import re
from typing import List, Dict, Any
from backend.app.llm.client import LLMClient

class QueryGenerator:
    def __init__(self, llm_client: LLMClient = None):
        self.llm_client = llm_client or LLMClient()

    async def generate_queries(self, title: str, theme: str, keywords: List[str] = None) -> Dict[str, Any]:
        keywords = keywords or []
        kw_str = ", ".join(keywords) if keywords else "tidak ada"
        
        system_prompt = """Anda adalah pakar strategi pencarian literatur akademik.
Tugas Anda adalah menghasilkan 6 hingga 10 query pencarian akademik yang sangat akurat dan relevan berdasarkan Judul, Tema, dan Kata Kunci yang diberikan.
Query harus mencakup bahasa INDONESIA dan INGGRIS, serta dikelompokkan berdasarkan peran: 'teori', 'penelitian_terdahulu', dan 'metode'.
Keluaran HARUS berupa objek JSON valid dengan struktur persis berikut tanpa teks tambahan:
{
  "queries": [
    {"query": "...", "language": "id", "role": "teori"},
    {"query": "...", "language": "en", "role": "penelitian_terdahulu"},
    ...
  ]
}"""

        user_prompt = f"""Judul: {title}
Tema: {theme}
Kata Kunci Tambahan: {kw_str}

Berikan daftar 6-10 query pencarian akademik terstruktur JSON:"""

        try:
            response_text = await self.llm_client.generate(system_prompt, user_prompt)
            # Bersihkan markdown code block jika ada
            clean_text = re.sub(r'```json|```', '', response_text).strip()
            data = json.loads(clean_text)
            if "queries" in data and isinstance(data["queries"], list):
                return data
        except Exception as e:
            print(f"LLM Query Generation failed: {e}. Falling back to rule-based generator.")

        # Fallback rule-based / keyword extraction
        return self._fallback_queries(title, theme, keywords)

    def _fallback_queries(self, title: str, theme: str, keywords: List[str]) -> Dict[str, Any]:
        stopwords = {"dan", "atau", "yang", "di", "ke", "dari", "untuk", "pada", "dalam", "dengan", "the", "and", "of", "in", "to", "a", "an"}
        
        def extract_clean_terms(text):
            words = re.findall(r'\b[a-zA-Z]{3,}\b', text.lower())
            return [w for w in words if w not in stopwords]

        t_terms = extract_clean_terms(title)
        th_terms = extract_clean_terms(theme)
        all_terms = list(set(t_terms + th_terms + [kw.lower() for kw in keywords]))

        queries = []
        # Kombinasi n-gram / term dasar
        if len(all_terms) >= 2:
            q1 = f"{all_terms[0]} {all_terms[1]}"
            queries.append({"query": q1, "language": "id", "role": "teori"})
        if len(all_terms) >= 3:
            q2 = f"{all_terms[1]} {all_terms[2]}"
            queries.append({"query": q2, "language": "id", "role": "penelitian_terdahulu"})
        
        queries.append({"query": theme, "language": "id", "role": "teori"})
        queries.append({"query": title, "language": "id", "role": "metode"})
        
        return {"queries": queries}
