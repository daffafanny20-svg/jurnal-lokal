import asyncio
import math
import io
import random
import re
import httpx
from typing import List, Dict, Any, Optional, Tuple
from backend.app.config import settings
from backend.app.llm.client import LLMClient

from .text_cleaner_mixin import TextCleanerMixin
from .doc_rules_mixin import DocRulesMixin
from .humanizer_mixin import HumanizerMixin
from .citation_mixin import (
    CitationMixin,
    _match_exact_pdf_page,
    _sanitize_footnotes_in_markdown,
)
from .prompt_rules_mixin import (
    PromptRulesMixin,
    ANTI_AI_BURSTINESS_RULES,
    _align_tujuan_with_rumusan_masalah,
)
from .judge_mixin import JudgeMixin


class WritingEngine(
    TextCleanerMixin,
    DocRulesMixin,
    HumanizerMixin,
    CitationMixin,
    PromptRulesMixin,
    JudgeMixin,
):
    def __init__(self, llm_client: LLMClient = None):
        self.llm_client = llm_client or LLMClient()


    async def write_section(
        self,
        section_title: str,
        section_guidance: str,
        sources: List[Dict[str, Any]],
        project_context: Dict[str, Any],
        outline_node_kind: str = "body",
        previous_chapters_summary: str = "",
    ) -> Dict[str, Any]:
        # Smart Source Routing per Bab (hemat 50-65% token input & fokus analisis lebih tajam)
        _doc_t = (project_context.get("doc_type") or "skripsi").lower().strip()
        _sec_t = (section_title or "").lower()
        _is_concl = (
            outline_node_kind == "conclusion"
            or "penutup" in _sec_t
            or "kesimpulan" in _sec_t
            or ("bab v" in _sec_t and _doc_t == "skripsi")
            or ("bab iii" in _sec_t and _doc_t == "makalah")
        )

        if _is_concl:
            routed_sources = []
        else:
            all_src = list(sources or [])
            if _doc_t == "skripsi":
                if "bab i" in _sec_t and "bab ii" not in _sec_t and "bab iii" not in _sec_t and "bab iv" not in _sec_t:
                    max_src, pref_roles = 8, ("teori", "penelitian_terdahulu", "data")
                elif "bab ii" in _sec_t and "bab iii" not in _sec_t:
                    max_src, pref_roles = 12, ("teori", "penelitian_terdahulu")
                elif "bab iii" in _sec_t or outline_node_kind == "methodology":
                    max_src, pref_roles = 6, ("metode", "teori")
                elif "bab iv" in _sec_t or "pembahasan" in _sec_t or "hasil" in _sec_t:
                    max_src, pref_roles = 10, ("data", "teori", "penelitian_terdahulu")
                else:
                    max_src, pref_roles = 10, ("teori", "data", "penelitian_terdahulu")
            else:
                max_src, pref_roles = 10, ("teori", "penelitian_terdahulu", "data")

            def _src_priority(item):
                flags = item.get("flags") if isinstance(item.get("flags"), dict) else {}
                is_interview = bool(flags.get("is_interview")) or (item.get("type") or "").lower() in ("newspaper-article", "interview", "wawancara")
                is_user = bool(flags.get("user_provided")) or (item.get("origin_db") or "").lower() == "user_manual"
                role = (item.get("role") or "teori").lower()
                role_rank = pref_roles.index(role) if role in pref_roles else 9
                if ("bab iv" in _sec_t or "pembahasan" in _sec_t) and is_interview:
                    return (0, 0, random.random())
                return (0 if is_user else 1, role_rank, random.random())

            all_src.sort(key=_src_priority)
            routed_sources = all_src[:max_src]
            random.shuffle(routed_sources)

        shuffled_sources = routed_sources

        # Buat pola urutan sitasi acak (non-sekuensial) agar AI tidak mengutip Sumber 1 -> 2 -> 3 secara berurutan
        n_src = len(shuffled_sources)
        random_cite_plan = ""
        if n_src >= 2:
            pool_indices = list(range(1, n_src + 1))
            seq = []
            last_pick = None
            for _ in range(max(8, n_src * 2)):
                choices = [i for i in pool_indices if i != last_pick] or pool_indices
                pick = random.choice(choices)
                seq.append(f"Sumber {pick}")
                last_pick = pick
            random_cite_plan = " -> ".join(seq)

        custom_rqs = [q.strip() for q in (project_context.get("custom_research_questions") or []) if q and q.strip()][:5]
        if custom_rqs:
            rq_lines = "\n".join([f"  {i+1}. {q}" for i, q in enumerate(custom_rqs)])
            sub_map_makalah = "\n".join([f"    * Sub-bab {chr(65 + i)}. khusus menjawab pertanyaan no. {i+1}: \"{q}\"" for i, q in enumerate(custom_rqs)])
            sub_map_skripsi = "\n".join([f"    * Sub-bab 4.{i+2} khusus menjawab pertanyaan no. {i+1}: \"{q}\"" for i, q in enumerate(custom_rqs)])
            custom_rq_instruction = (
                "======================================================================\n"
                "KUNCI RUMUSAN MASALAH ASLI PENGGUNA (DILARANG KERAS MENGUBAH/MENGGANTI):\n"
                f"{rq_lines}\n"
                "======================================================================\n"
                "ATURAN MUTLAK PENGUNCIAN TOPIK & RUMUSAN MASALAH:\n"
                "1. **SALIN PERSIS KATA PER KATA:** Pada sub-bab Rumusan Masalah (Bab I), Anda WAJIB menyalin seluruh daftar pertanyaan di atas secara identik 100% (kata demi kata, tanda baca, dan urutannya). DILARANG memparafrase, menambah poin baru, mengurangi, atau mengganti pertanyaan tersebut.\n"
                "2. **FOKUS TUNGGAL & DILARANG MELEBAR:** Seluruh uraian Latar Belakang, Tinjauan Pustaka, Pembahasan, dan Kesimpulan HANYA BOLEH membahas ruang lingkup yang ditanyakan pada daftar Rumusan Masalah di atas. DILARANG keras membahas topik lain yang keluar dari pertanyaan tersebut.\n"
                "3. **PEMETAAN SUB-BAB PEMBAHASAN 1-BANDING-1:**\n"
                f"  - Jika dokumen MAKALAH (Bab II Pembahasan): langsung mulai dari huruf A., buat sub-bab tepat sebanyak {len(custom_rqs)} sub-bab pembahasan berikut:\n{sub_map_makalah}\n"
                f"  - Jika dokumen SKRIPSI (Bab IV Pembahasan): setelah Sub-bab 4.1 (Paparan Data/Objek), buat sub-bab tepat sebanyak {len(custom_rqs)} sub-bab analisis berikut:\n{sub_map_skripsi}\n"
                "  - Jika dokumen JURNAL (4.2 Pembahasan): bagi sub-heading pembahasan secara tegas untuk menjawab setiap butir pertanyaan di atas secara berurutan.\n"
                "4. **KESIMPULAN TERKUNCI:** Pada Bab Penutup, poin-poin Kesimpulan WAJIB berjumlah persis "
                f"{len(custom_rqs)} poin yang masing-masing menjawab langsung pertanyaan 1 sampai {len(custom_rqs)} di atas.\n\n"
            )
        else:
            custom_rq_instruction = (
                "RUMUSAN MASALAH OTOMATIS:\n"
                "- Pengguna tidak mengisi rumusan masalah manual; rumuskan 2-3 pertanyaan masalah yang tajam dan relevan berdasarkan Judul, Tema, serta sumber referensi terpilih.\n\n"
            )

        sources_text = ""
        ref_preview_lines = []
        max_snippet_chars = 900 if _doc_t == "skripsi" else 700

        for i, s in enumerate(shuffled_sources, 1):
            fn_template, page_rule = self._format_footnote_template(s)
            bounds = self._parse_page_bounds(self._resolve_pages(s))
            pdf_snippets = self._extract_pdf_page_snippets(s, start_page=bounds[0] if bounds else None)

            sources_text += f"Sumber [{i}]:\n"
            sources_text += f"    Format Footnote: {fn_template}\n"
            sources_text += f"    Aturan Halaman: {page_rule}\n"
            if pdf_snippets:
                sources_text += f"    Cuplikan Isi Per Halaman PDF:\n{pdf_snippets[:max_snippet_chars]}\n"
            elif s.get("abstract"):
                sources_text += f"    Abstrak/Isi: {str(s.get('abstract'))[:550]}\n"

            fallback_example = fn_template.replace(
                "[NOMOR_HALAMAN_SPESIFIK]",
                str(bounds[0]) if bounds else "[hlm. ?]"
            )
            ref_preview_lines.append(f"[^{i}]: {fallback_example}")

        if _is_concl:
            sources_text = "(BAB PENUTUP: Dilarang menyertakan sitasi atau footnote baru. Tarik kesimpulan murni dari ringkasan Bab Pembahasan.)\n"

        if not sources_text.strip():
            sources_text = (
                "(Belum ada sumber referensi yang dipilih. Tulis kerangka teoretis umum "
                "dengan penanda [PERLU REFERENSI] pada bagian yang memerlukan kutipan.)\n"
            )

        doc_type = (project_context.get("doc_type") or "skripsi").lower().strip()
        research_type = project_context.get("research_type", "literature")
        title = project_context.get("title", "Penelitian")
        theme = project_context.get("theme", "Tema Umum")

        special_instruction = self._build_doc_type_instruction(
            doc_type=doc_type,
            outline_node_kind=outline_node_kind,
            section_title=section_title,
            research_type=research_type,
        )

        effective_guidance = section_guidance
        title_lower = (section_title or "").lower()
        if doc_type == "makalah" and (
            outline_node_kind == "introduction" or "bab i" in title_lower or "pendahuluan" in title_lower
        ):
            effective_guidance = "1.1 Latar Belakang, 1.2 Rumusan Masalah, 1.3 Tujuan Penelitian"

        effective_guidance = re.sub(r"(?:A\.|2\.1)\s*(?:Pengertian|Tinjauan)\s+Umum[^,;\n]*[,;]?\s*", "", effective_guidance or "", flags=re.I)
        effective_guidance = re.sub(r"Pembahasan Rumusan Masalah\s+(?:Pertama|Kedua|Ketiga|Keempat|\d+)\s*:\s*", "", effective_guidance, flags=re.I).strip()

        sec_low = (section_title or "").lower()
        if doc_type == "skripsi":
            if re.search(r"\bbab\s*i\b", sec_low):
                target_words_label = "minimal 1.100-1.500 kata"
            elif re.search(r"\bbab\s*ii\b", sec_low):
                target_words_label = "minimal 2.600-3.500 kata"
            elif re.search(r"\bbab\s*iii\b", sec_low):
                target_words_label = "minimal 1.200-1.700 kata"
            elif re.search(r"\bbab\s*iv\b", sec_low) or "pembahasan" in sec_low:
                target_words_label = "minimal 2.500-3.500 kata"
            elif re.search(r"\bbab\s*v\b", sec_low) or "penutup" in sec_low:
                target_words_label = "500-800 kata"
            else:
                target_words_label = "1.500-2.200 kata per bab"
        else:
            if "bab i" in sec_low and "bab ii" not in sec_low:
                target_words_label = "minimal 650-900 kata"
            elif "bab ii" in sec_low and "bab iii" not in sec_low:
                target_words_label = "minimal 2.600-3.500 kata"
            else:
                target_words_label = "700-1.100 kata per bagian"

        system_prompt = f"""Anda adalah akademisi dan penulis karya ilmiah (Hukum/Syariah/Sosial) berbahasa Indonesia yang menulis secara alami, reflektif, kritis, dan mengalir layaknya manusia.
Tugas Anda adalah menulis naskah {doc_type.upper()} yang utuh, mendalam, dan tuntas di semua sub-bab yang ditentukan (target {target_words_label}).

GAYA PENULISAN ALAMI MANUSIA & KESEIMBANGAN ANALISIS (SANGAT PENTING):
1. **JANGAN MENEMPELKAN FOOTNOTE DI SETIAP KALIMAT:** Dalam setiap paragraf, terapkan komposisi alami berikut:
   - **Kalimat Pengantar / Kontekstualisasi (TANPA footnote):** Kalimat pembuka paragraf atau transisi ide yang murni narasi dan logika penulis sendiri.
   - **Kalimat Bukti / Konsep dari Referensi (DENGAN footnote `[^1]`, `[^2]`, dst.):** Hanya berikan footnote pada kalimat yang mengambil fakta, definisi tokoh, atau temuan dari sumber terpilih.
   - **Kalimat Analisis & Kesimpulan Teoretis Mandiri (TANPA footnote):** Setelah mengutip satu atau beberapa sumber, WAJIB tambahkan 1-2 kalimat penjabaran, kritik, atau kesimpulan teoretis yang dirumuskan sendiri oleh penulis dari gabungan teori tersebut. Kalimat kesimpulan sendiri ini **TIDAK BOLEH** diberi footnote.
2. **ACAK & SILANGKAN SUMBER DALAM SATU HALAMAN/PARAGRAF:**
   - DILARANG membahas sumber secara berurutan (paragraf 1 Sumber 1, paragraf 2 Sumber 2). Padukan 2-3 sumber berbeda secara acak dan tematik dalam satu halaman/sub-bab.
3. **ATURAN HALAMAN SPESIFIK PADA FOOTNOTE (WAJIB DIPATUHI):**
   - DILARANG menuliskan total rentang halaman seluruh artikel (seperti `hlm. 145-162`) di dalam footnote!
   - Ganti slot `[NOMOR_HALAMAN_SPESIFIK]` dengan **1 angka halaman spesifik** (atau 2 halaman berurutan jika ide melintas halaman, misal `hlm. 147` atau `hlm. 158-159`) yang **berada di dalam Rentang Halaman Valid** sumber tersebut dan sesuai dengan bagian yang dikutip.
   - Jika sumber yang sama dikutip kembali di bagian lain untuk gagasan berbeda, gunakan nomor halaman spesifik lain yang sesuai dalam rentangnya (dengan format singkat `Nama Belakang Penulis, "Judul Singkat," hlm. ...` atau `Ibid., hlm. ...` jika berurutan langsung).
   - Sertakan tautan DOI (`https://doi.org/...`) pada kemunculan pertama tiap sumber jurnal.
4. **WAJIB MENCANTUMKAN PASAL & AYAT SPESIFIK PADA REGULASI:**
   - Setiap kali menyebut Undang-Undang, Peraturan Pemerintah, atau Peraturan Lembaga/KPPU, **DILARANG** hanya menyebut nama peraturannya secara umum. Wajib cantumkan **nomor Pasal dan Ayat spesifik** berdasarkan teks sumber yang tersedia (misalnya: *Pasal 36*, *Pasal 44 ayat (4)*, *Pasal 47 ayat (2) UU Nomor 5 Tahun 1999*, atau *Pasal ... Peraturan KPPU Nomor 2 Tahun 2022*).
5. **ANTI-REPETISI & KONSISTENSI RUMUSAN MASALAH (WAJIB):**
   - Urutan sub-bab (`A.`, `B.`, `C.` atau `2.1`, `2.2`, `2.3`) **WAJIB 100% SELARAS** dengan urutan pertanyaan Rumusan Masalah Bab I (Sub-bab pertama menjawab Rumusan Masalah 1, Sub-bab kedua menjawab Rumusan Masalah 2).
   - **DILARANG MENGULANG ARGUMEN YANG SAMA** di paragraf berbeda. Setiap paragraf dalam satu sub-bab wajib membedah sudut pandang, pasal, atau indikator analisis yang berbeda secara progresif.
6. Di bagian paling akhir tulisan bab, cantumkan daftar catatan kaki dengan format persis:
   `---`
   `### Catatan Kaki (Footnote)`
   `[^1]: Nama Lengkap Penulis, *Judul Karya*, Nama Jurnal (Tahun), hlm. 147, https://doi.org/....`
   `[^2]: ...`
5. **DILARANG MENGULANG JUDUL BAB:** Tuliskan judul bab (misalnya `## BAB I PENDAHULUAN`) **HANYA SATU KALI** di baris paling atas, lalu langsung masuk ke sub-bab `1.1`. Jangan pernah menulis judul `BAB I` atau `PENDAHULUAN` dua kali dengan format berbeda.
6. Gunakan bahasa Indonesia akademik yang baku (EYD V), variatif, dan tidak kaku.
7. **ATURAN HUMANIZER (BEBAS POLA KALIMAT AI):**
  - **DILARANG KLISE AI:** Jangan pernah memulai kalimat atau paragraf dengan *"Dalam era modern/globalisasi yang terus berkembang"*, *"Di tengah pesatnya..."*, *"Tidak dapat dipungkiri bahwa"*, *"Penting untuk dicatat bahwa"*, *"Perlu digarisbawahi bahwa"*, atau menutup paragraf dengan *"Kesimpulannya,"* / *"Secara keseluruhan,"*. Langsung masuk ke inti argumen hukum/teoretis.
  - **HINDARI DIKSI KLISE TERJEMAHAN AI:** Jangan mengulang kata seperti *"krusial"*, *"lanskap"*, *"menyelami"*, *"menggarisbawahi"*, *"menavigasi"*, *"holistik"*, *"sinergi"*, atau *"katalisator"*. Gunakan istilah ilmiah yang konkret dan presisi.
  - **VARIASI RITME & TRANSISI:** Gabungkan kalimat pendek yang tegas dengan kalimat analitis yang mendalam. Dilarang memulai beberapa kalimat berturut-turut dengan konjungsi klise yang sama (*"Selain itu,... Di samping itu,... Lebih lanjut,..."*).
  - **NARASI MENGALIR (BUKAN DAFTAR POIN BERLEBIHAN):** Tulis dalam paragraf akademis yang utuh dan argumentatif; hindari kebiasaan memecah setiap penjelasan menjadi daftar 3 poin berulang-ulang.
"""

        prev_context_block = ""
        if previous_chapters_summary and previous_chapters_summary.strip():
            prev_context_block = f"""RINGKASAN BAB-BAB SEBELUMNYA YANG SUDAH DIKONFIRMASI PENULIS:
{previous_chapters_summary}

"""

        user_prompt = f"""Proyek: {doc_type.upper()} - {title}
Tema/Fokus: {theme}
Jenis Penelitian: {research_type}

Bagian yang harus ditulis: {section_title}
Panduan Bagian: {effective_guidance}

{custom_rq_instruction}{special_instruction}
{prev_context_block}POOL SUMBER REFERENSI TERPILIH (Total {len(shuffled_sources)} sumber — pilih dan silangkan secara acak, cantumkan NOMOR HALAMAN SPESIFIK sesuai bagian yang dikutip bukan total halaman, serta sertakan kesimpulan teoretis penulis sendiri tanpa footnote):
{sources_text}

Tuliskan naskah {section_title} sesuai aturan jenis dokumen {doc_type.upper()} beserta daftar Catatan Kaki (Footnote) berhalaman spesifik di bagian akhir:"""

        system_prompt = system_prompt + """
GAYA PENULISAN MANUSIAWI (WAJIB):
- Hindari kalimat pembuka klise seperti "Dalam konteks ini", "Berdasarkan uraian tersebut", "Secara keseluruhan", "Dapat disimpulkan bahwa", "Hal ini menunjukkan", atau "Yang mana".
- Variasikan panjang kalimat secara alami: selang-selingkan kalimat pendek tegas (6-10 kata) dengan kalimat analisis hukum yang lebih panjang (25-38 kata).
- Gunakan kalimat aktif yang langsung menyebut subjek norma atau pelakunya, jangan menumpuk imbuhan pasif (di-...-kan) dalam satu kalimat.
- DILARANG KERAS mengulang pola kontras klise AI seperti "bukan sekadar X, melainkan Y" atau "tidak hanya X, tetapi juga Y" lebih dari 1 kali dalam satu bab.
- DILARANG menuliskan format footnote di dalam badan kalimat (misalnya "menurut Saifullah, et al., hlm. 3" atau "Kajian Mukri, dkk., hlm. 118"). Di badan teks cukup sebut nama tokohnya secara alami lalu tempelkan penanda footnote `[^1]` di akhir kalimat.
"""
        content_md = await LLMClient(purpose="writing").generate_completion(system_prompt, user_prompt)

        # Auto-Expand jika Bab I < 620 kata atau Bab II < 2550 kata (sebelum kunci footnote & Humanizer 12%)
        if isinstance(content_md, str) and content_md.strip() and not content_md.startswith("[KESALAHAN"):
            _sec_chk = (section_title or "").lower()
            _min_target = 0
            if re.search(r"\bbab\s*i\b", _sec_chk) and not re.search(r"\bbab\s*ii\b", _sec_chk):
                _min_target = 1050 if doc_type == "skripsi" else 620
            elif re.search(r"\bbab\s*ii\b", _sec_chk) and not re.search(r"\bbab\s*iii\b", _sec_chk):
                _min_target = 2550
            elif doc_type == "skripsi" and (re.search(r"\bbab\s*iv\b", _sec_chk) or "pembahasan" in _sec_chk):
                _min_target = 2200

            for _exp_round in range(1):
                if _min_target <= 0:
                    break
                _body_only = re.split(r"(?m)^---\s*$|^###\s*Catatan Kaki", content_md)[0]
                _cur_words = len(_body_only.split())
                if _cur_words >= _min_target:
                    break
                _deficit = (_min_target - _cur_words) + 220
                print(f"[Auto-Expand Round {_exp_round+1}] {section_title}: {_cur_words}/{_min_target} kata -> memperdalam +{_deficit} kata...", flush=True)
                _expand_prompt = f"""Naskah {section_title} di bawah ini baru mencapai {_cur_words} kata, sedangkan standar wajib minimal adalah {_min_target} kata.

TUGAS PERLUASAN MENDALAM (TAMBAHKAN MINIMAL {_deficit} KATA LAGI):
1. Pertahankan seluruh struktur heading yang sudah ada (jangan mengubah judul sub-bab, Rumusan Masalah, maupun Tujuan Penelitian).
2. Perluas setiap sub-bab pembahasan/latar belakang dengan menambahkan **2 sampai 3 paragraf analitis baru per sub-bab** (masing-masing 130-170 kata) yang menguraikan:
   - Pendalaman aspek konseptual, doktrinal, serta **kutipan Pasal dan Ayat spesifik dari sumber regulasi** yang belum dibahas pada paragraf sebelumnya (DILARANG mengulang ide atau kalimat yang sudah tertulis di paragraf atas).
   - Silang referensi tambahan dari POOL SUMBER di bawah dengan penanda `[^n]` dan angka halaman spesifik (gunakan `Nama Penulis, *et al.*, hlm. XX.` atau `*Ibid.*, hlm. XX.` untuk pengulangan).
   - Paragraf analisis kritis dan sintesis teoretis mandiri penulis **TANPA footnote** di akhir sub-bab.
3. Pertahankan gaya bahasa akademis alami manusia (bebas klise AI, kalimat aktif bervariasi) dan cantumkan seluruh daftar `[^1]: ...` lengkap di bagian paling akhir.

POOL SUMBER REFERENSI:
{sources_text}

NASKAH SAAT INI UNTUK DIPERLUAS SECARA UTUH (TULIS ULANG LENGKAP BESERTA TAMBAHAN PARAGRAFNYA):
{content_md}"""
                _expanded = await LLMClient(purpose="writing").generate_completion(system_prompt, _expand_prompt)
                if isinstance(_expanded, str) and not _expanded.startswith("[KESALAHAN"):
                    _new_body = re.split(r"(?m)^---\s*$|^###\s*Catatan Kaki", _expanded)[0]
                    if len(_new_body.split()) > _cur_words:
                        content_md = _expanded
        if not content_md.startswith("[KESALAHAN"):
            content_md = self._clean_duplicate_headings(content_md, section_title)
            if (project_context.get("doc_type") or "").lower().strip() == "makalah":
                content_md = self._normalize_makalah_subheadings(content_md)
            content_md = self._replace_generic_rq_headings(
                content_md,
                prev_summary=previous_chapters_summary or "",
                custom_rqs=project_context.get("rumusan_masalah") if isinstance(project_context, dict) else None,
            )
            content_md = re.sub(
                    r"(?m)^(#{2,4}\s*[A-Z]\.\s*)Pembahasan\s+Rumusan\s+Masalah\s+(?:Pertama|Kedua|Ketiga|Keempat|Kelima|\d+)\s*:\s*",
                    r"\1",
                    content_md,
                    flags=re.IGNORECASE,
                )

        warnings = []
        if not shuffled_sources:
            warnings.append("Peringatan: Belum ada sumber referensi berstatus 'selected' untuk proyek ini.")
        elif len(shuffled_sources) < 3:
            warnings.append(f"Catatan: Baru {len(shuffled_sources)} sumber yang dipilih. Tambahkan minimal 5 referensi agar sintesis lintas sumber lebih kaya.")

        if "[hlm. ?]" in content_md or "[NOMOR_HALAMAN_SPESIFIK]" in content_md:
            warnings.append("Sebagian footnote belum memiliki angka halaman spesifik. Periksa dan lengkapi nomor halaman kutipan sebelum ekspor final.")

        uncited = []
        for idx, s in enumerate(shuffled_sources, 1):
            author_first = self._format_author_normal(s).split(",")[0].split(" dan ")[0].strip()
            if author_first and author_first != "Anonim" and author_first not in content_md:
                uncited.append(f"Sumber [{idx}] ({author_first})")

        if uncited:
            warnings.append(f"Sumber terpilih yang belum tersitasi di bab ini: {', '.join(uncited)}")

        # 1. Kunci exact page & footnote pada draf SEBELUM Humanizer berjalan agar pencocokan
        #    ke raw["page_texts"] memakai diksi asli & tidak hilang saat diparafrase.
        _srcs_ctx = locals().get("sources") if isinstance(locals().get("sources"), list) else None
        if isinstance(content_md, str) and content_md.strip() and not content_md.startswith("[KESALAHAN"):
            content_md = _sanitize_footnotes_in_markdown(content_md, sources=_srcs_ctx)

        if ref_preview_lines and "Catatan Kaki" not in content_md and not content_md.startswith("[KESALAHAN"):
            content_md = (
                content_md.strip()
                + "\n\n---\n### Catatan Kaki (Footnote)\n"
                + "\n".join(ref_preview_lines)
            )

        # Auto-Humanize & AI Detector dijalankan 1x di router generate.py setelah Auto-Judge selesai

        return {
            "content_md": content_md,
            "status": "done",
            "warnings": warnings,
        }


    def _post_process_human_rhythm(self, text: str) -> str:
        """Scrubber deterministik untuk memecah konektor awal paragraf klise AI."""
        replacements = [
            (r"(?m)^Selain itu,\s+([a-z])", lambda m: m.group(1).upper()),
            (r"(?m)^Lebih lanjut,\s+([a-z])", lambda m: m.group(1).upper()),
            (r"(?m)^Di sisi lain,\s+([a-z])", lambda m: "Sebaliknya, " + m.group(1)),
            (r"(?m)^Dengan demikian,\s+([a-z])", lambda m: "Konsekuensinya, " + m.group(1)),
            (r"(?m)^Oleh karena itu,\s+([a-z])", lambda m: "Atas dasar itu, " + m.group(1)),
            (r"(?m)^Berdasarkan hal tersebut,\s+([a-z])", lambda m: "Merujuk pada ketentuan tersebut, " + m.group(1)),
            (r"(?m)^Dalam konteks ini,\s+([a-z])", lambda m: m.group(1).upper()),
            (r"\bmemainkan peran penting dalam\b", "berfungsi langsung dalam"),
            (r"\bsangat krusial\b", "menentukan"),
            (r"\bsecara komprehensif\b", "secara menyeluruh"),
            (r"\bsecara holistik\b", "secara utuh"),
        ]
        out = text
        for pat, repl in replacements:
            out = re.sub(pat, repl, out)
        return out

