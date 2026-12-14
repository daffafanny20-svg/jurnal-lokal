import re
from typing import List, Dict, Any, Optional
from backend.app.llm.client import LLMClient


class JudgeMixin:
    async def judge_section(
        self,
        section_title: str,
        section_guidance: str,
        current_content_md: str,
        project_context: dict,
        sources: list = None,
        audit_only: bool = False,
    ) -> dict:
        raw_md = (current_content_md or "").strip()
        if not raw_md:
            return {
                "score": 0,
                "verdict": "KOSONG",
                "issues": ["Naskah bab masih kosong, belum dapat diaudit."],
                "revised_content_md": "",
                "judge_model": self.judge_client.model,
            }

        fn_split = re.split(
            r"(\n---\s*\n###\s*Catatan Kaki[\s\S]*$|\n###\s*Catatan Kaki[\s\S]*$)",
            raw_md,
            maxsplit=1,
        )
        body_part = fn_split[0].strip()
        footnote_block = fn_split[1] if len(fn_split) > 1 else ""

        custom_rqs = [
            q.strip()
            for q in (project_context.get("custom_research_questions") or [])
            if q and q.strip()
        ]
        rq_rule_text = (
            "Daftar Rumusan Masalah Asli Pengguna (WAJIB dipatuhi 1-banding-1):\n"
            + "\n".join([f"  {i+1}. {q}" for i, q in enumerate(custom_rqs)])
            if custom_rqs
            else "Rumusan Masalah Otomatis (harus tajam, konsisten antar-bab, dan terjawab tuntas)."
        )

        raw_doc_type = (project_context.get("doc_type") or "skripsi").strip().lower()
        doc_profile = self._get_doc_type_profile(raw_doc_type)
        doc_type = doc_profile["label"]
        title = project_context.get("title", "Penelitian")
        theme = project_context.get("theme", "")

        skripsi_extra_criteria = (
            "\n7. **Koherensi Lintas-Bab Skripsi (Teori ↔ Metode ↔ Temuan):** Khusus Skripsi, pastikan argumen Bab IV mendialogkan temuan langsung dengan teori Bab II dan penelitian terdahulu, serta Bab II memuat matriks komparasi penelitian terdahulu bila relevan."
            "\n8. **Kedalaman Analisis Dampak & Interpretasi Tabel:** Pastikan setiap tabel/angka statistik atau kutipan wawancara tidak sekadar dipajang, melainkan ditafsirkan maknanya serta disertai analisis dampak teoretis, praktis, dan kebijakan/sosial."
            if raw_doc_type == "skripsi"
            else ""
        )

        output_format_block = (
            """FORMAT KELUARAN WAJIB (MODE ANALISA & DETEKSI SAJA — DILARANG MENULIS ULANG NASKAH BAB):
SKOR: <angka 0-100>
STATUS: <LULUS atau PERLU_REVISI>
TEMUAN_AUDIT:
- <instruksi spesifik bypass ZeroGPT / variasi struktur kalimat yang wajib diterapkan Humanizer>
- <instruksi spesifik parafrase anti-plagiarisme untuk kalimat/definisi yang terlalu kaku atau mirip sumber>
- <maksimal 5 poin konkret, singkat, dan langsung dapat dieksekusi oleh Humanizer>"""
            if audit_only
            else """FORMAT KELUARAN WAJIB (IKUTI PERSIS PEMISAH INI):
SKOR: <angka 0-100>
STATUS: <LULUS atau PERLU_REVISI>
TEMUAN_AUDIT:
- <poin temuan/evaluasi 1>
- <poin temuan/evaluasi 2>
===NASKAH_REVISI===
<Tuliskan naskah bab lengkap yang sudah diperbaiki sesuai semua aturan di atas, dengan mempertahankan seluruh penanda footnote [^1], [^2], dst. JANGAN tulis ulang blok ### Catatan Kaki di bagian bawah.>"""
        )

        task_line = (
            "Tugas Anda HANYA menganalisa dan mendeteksi celah pada naskah bab (JANGAN menulis ulang isi bab). Fokuskan analisa pada: "
            "(1) Pola AI Detector / ZeroGPT (kalimat monoton, low burstiness, pembuka berulang, frasa klise AI, transisi mekanis), "
            "(2) Risiko Plagiarisme / kemiripan teks (definisi/kutipan kaku menyerupai salinan langsung tanpa parafrase sintesis, atau minimnya analisis mandiri), dan "
            "(3) Kepatuhan struktur, rumusan masalah, dan penanda footnote [^n]. Keluarkan HANYA SKOR, STATUS, dan daftar TEMUAN_AUDIT yang akan diteruskan ke Humanizer untuk ditulis ulang."
            if audit_only
            else "Tugas Anda adalah mengaudit naskah bab secara ketat berdasarkan aturan baku berikut, lalu jika ada pelanggaran atau skor < 90, langsung tuliskan versi perbaikan utuhnya tanpa mengubah penanda footnote `[^1]`, `[^2]`, dst."
        )

        system_prompt = f"""Anda adalah AI Academic Judge & Auditor Kualitas Karya Ilmiah ({doc_type}) berbahasa Indonesia (EYD V).
{task_line}

KRITERIA AUDIT WAJIB:
1. **Kesesuaian Struktur & Sub-bab:** Sub-bab harus lengkap sesuai panduan bagian (`{section_guidance}`), judul bab tidak boleh ditulis ganda/berulang.
2. **Penguncian Rumusan Masalah:** Naskah tidak boleh melebar ke topik luar. Pada Bab Pendahuluan bunyi Rumusan Masalah harus sama persis; pada Bab Pembahasan sub-bab harus menjawab 1-banding-1; pada Bab Penutup jumlah poin Kesimpulan harus persis sama dengan jumlah pertanyaan Rumusan Masalah.
3. **Keseimbangan Footnote & Analisis Mandiri:** Tidak boleh setiap kalimat ditempeli footnote. Harus ada kalimat pengantar tanpa footnote, kalimat kutipan/konsep dengan footnote (`[^1]`, `[^2]`), diikuti kalimat analisis/kesimpulan teoretis penulis sendiri tanpa footnote.
4. **Halaman Spesifik:** Penanda kutipan tidak boleh merujuk rentang total halaman artikel, dan seluruh penanda `[^n]` yang ada pada naskah asli WAJIB dipertahankan.
5. **Bebas Pola AI (Humanizer):** DILARANG keras ada frasa klise AI seperti *"Dalam era modern/globalisasi yang terus berkembang"*, *"Di tengah pesatnya..."*, *"Tidak dapat dipungkiri bahwa"*, *"Penting untuk dicatat bahwa"*, *"Perlu digarisbawahi bahwa"*, *"Kesimpulannya,"*, *"Secara keseluruhan,"*, serta diksi terjemahan kaku (*"krusial"*, *"lanskap"*, *"menyelami"*, *"menggarisbawahi"*, *"holistik"*).
6. **Kualitas Bahasa Akademik:** Bahasa Indonesia baku (EYD V), mengalir, argumentatif, dan ritme kalimat bervariasi.{skripsi_extra_criteria}

{output_format_block}"""

        user_prompt = f"""Proyek: {doc_type} - {title}
Tema: {theme}
Bagian yang Diaudit: {section_title}
Panduan Sub-bab: {section_guidance}

{rq_rule_text}

NASKAH BADAN BAB UNTUK DIAUDIT:
{body_part}"""

        if not hasattr(self, "judge_client"):
            self.judge_client = LLMClient(purpose="judge")
        raw_judge_out = await self.judge_client.generate_completion(system_prompt, user_prompt)
        if raw_judge_out.startswith("[KESALAHAN"):
            return {
                "score": 0,
                "verdict": "ERROR_JUDGE",
                "issues": [f"AI Judge gagal dihubungi: {raw_judge_out}"],
                "revised_content_md": raw_md,
                "judge_model": self.judge_client.model,
            }

        score_match = re.search(r"SKOR\s*:\s*(\d{1,3})", raw_judge_out, flags=re.IGNORECASE)
        score = min(100, max(0, int(score_match.group(1)))) if score_match else 80

        status_match = re.search(r"STATUS\s*:\s*(LULUS|PERLU_REVISI)", raw_judge_out, flags=re.IGNORECASE)
        verdict = status_match.group(1).upper() if status_match else ("LULUS" if score >= 90 else "PERLU_REVISI")

        issues = []
        m_issues = re.search(
            r"TEMUAN_AUDIT\s*:\s*([\s\S]*?)(?:===NASKAH_REVISI===|$)",
            raw_judge_out,
            flags=re.IGNORECASE,
        )
        if m_issues:
            for ln in m_issues.group(1).splitlines():
                clean_ln = re.sub(r"^[-*?\d\.\)\s]+", "", ln).strip()
                if clean_ln:
                    issues.append(clean_ln)
        if not issues:
            issues = ["Struktur, rumusan masalah, footnote, dan gaya bahasa sudah sesuai pedoman."]

        if audit_only:
            return {
                "score": score,
                "verdict": verdict,
                "issues": issues[:6],
                "revised_content_md": "",
                "judge_model": self.judge_client.model,
            }

        revised_body = body_part
        if "===NASKAH_REVISI===" in raw_judge_out:
            candidate = raw_judge_out.split("===NASKAH_REVISI===", 1)[1].strip()
            candidate = re.split(
                r"\n---\s*\n###\s*Catatan Kaki[\s\S]*$|\n###\s*Catatan Kaki[\s\S]*$",
                candidate,
                maxsplit=1,
            )[0].strip()
            if len(candidate) > max(120, int(len(body_part) * 0.45)):
                candidate = self._clean_duplicate_headings(candidate, section_title)
                if (project_context.get("doc_type") or "").lower().strip() == "makalah":
                    candidate = self._normalize_makalah_subheadings(candidate)
                revised_body = candidate

        final_revised_md = (
            f"{revised_body}\n\n{footnote_block.strip()}"
            if footnote_block.strip()
            else revised_body
        )

        return {
            "score": score,
            "verdict": verdict,
            "issues": issues,
            "revised_content_md": final_revised_md,
            "judge_model": self.judge_client.model,
        }
