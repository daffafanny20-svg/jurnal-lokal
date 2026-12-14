import asyncio
import inspect
import math
import re
from typing import Any
from ..llm.client import LLMClient
from .ai_detector import audit_ai_content


class HumanizerMixin:
    def _estimate_ai_detection_risk(self, text: str) -> dict[str, Any]:
        if not text or not text.strip():
            return {"risk_score": 0, "sentence_count": 0, "avg_words": 0.0, "std_words": 0.0}

        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if len(s.split()) >= 3]
        if not sentences:
            return {"risk_score": 50, "sentence_count": 0, "avg_words": 0.0, "std_words": 0.0}

        lengths = [len(s.split()) for s in sentences]
        avg_len = sum(lengths) / len(lengths)
        variance = sum((x - avg_len) ** 2 for x in lengths) / len(lengths)
        std_len = math.sqrt(variance)

        ai_markers = len(re.findall(
            r"(\u2014|\bsehingga akibatnya\b|\bsehingga ketika\b|\bsangat penting untuk\b|\bsaling terkait erat\b|\bsecara signifikan\b|\bsecara ketat\b|\bsecara menyeluruh\b|\bsecara berkelanjutan\b|\bkelangsungan operasional\b|\bpemahaman mendalam\b|\binteraksi kompleks\b)",
            text,
            flags=re.IGNORECASE,
        ))

        burstiness_penalty = max(0.0, (7.5 - std_len) * 7.0)
        marker_penalty = min(45.0, ai_markers * 12.0)
        risk = min(99, max(5, int(round(8.0 + burstiness_penalty + marker_penalty))))

        return {
            "risk_score": risk,
            "sentence_count": len(sentences),
            "avg_words": round(avg_len, 1),
            "std_words": round(std_len, 1),
        }

    def _build_smart_humanizer_client(self) -> LLMClient:
        init_params = inspect.signature(LLMClient.__init__).parameters
        if "purpose" in init_params:
            return LLMClient(purpose="humanize")
        return LLMClient()

    def _split_by_subheadings(self, text: str) -> list[tuple[str, str]]:
        heading_pat = r"(?m)^((?:#{1,4}\s+)?(?:\d+\.\d+(?:\.\d+)?\.?|[A-Z]\.)\s+[^\n]+)$"
        normalized = re.sub(heading_pat, r"\n\n\1\n\n", text)
        parts = re.split(heading_pat, normalized.strip())
        blocks: list[tuple[str, str]] = []
        if parts[0].strip():
            blocks.append(("", parts[0].strip()))
        for i in range(1, len(parts), 2):
            head = parts[i].strip()
            body = parts[i + 1].strip() if (i + 1) < len(parts) else ""
            blocks.append((head, body))
        return blocks

    def _heal_micro_fragments(self, text: str) -> str:
        """Memecah kalimat run-on (>32 kata) secara aman tanpa merusak singkatan hukum (No., UU., dkk., hlm.) atau huruf sub-bab."""
        # Lindungi singkatan hukum & angka romawi/arab sebelum pemecahan kalimat
        protected = text
        protected = re.sub(r"\b(No|UU|PP|Perpres|Permen|Pasal|Ayat|Huruf|Angka|hlm|hal|dkk|et\s+al|Dr|Prof|H|Hj|S\.H|M\.H|M\.Ag|M\.Pd|S\.Pd|M\.Si|S\.Sos|Vol|No)\.\s*", lambda m: m.group(0).replace(".", "__DOT__"), protected)
        protected = re.sub(r"(?m)^([A-Z]|\d+)\.\s+", r"\1__DOT__ ", protected)

        protected = re.sub(r";\s*(akibatnya|sehingga|namun|padahal)\b,?\s*", r". \1, ", protected, flags=re.IGNORECASE)
        protected = re.sub(r"(?:^|(?<=[.!?]\s))Sehingga\s+([a-z])", lambda m: "Akibatnya, " + m.group(1), protected)
        protected = re.sub(r",?\s*\bsehingga\s+(akibatnya|ketika|saat)\b,?\s*", r". \1 ", protected, flags=re.IGNORECASE)
        protected = re.sub(r"\.\s+([a-z])", lambda m: ". " + m.group(1).upper(), protected)

        raw_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", protected.strip()) if s.strip()]
        split_sents: list[str] = []
        for s in raw_sents:
            if len(s.split()) > 32:
                parts = re.split(r"\s+(?=sementara\b|sedangkan\b)", s, maxsplit=1, flags=re.IGNORECASE)
                if len(parts) == 2 and len(parts[0].split()) >= 10 and len(parts[1].split()) >= 8:
                    p1 = parts[0].rstrip(",;") + "."
                    p2 = parts[1][0].upper() + parts[1][1:]
                    split_sents.extend([p1, p2])
                    continue
            split_sents.append(s)

        res = " ".join(split_sents).replace("__DOT__", ".")
        # Pulihkan jika ada sisa pola rusak "No, karena " atau "A, karena "
        res = re.sub(r"\b(No|UU|PP|Pasal),\s*karena\s+", r"\1. ", res)
        res = re.sub(r"(?m)^([A-Z]),\s*karena\s+", lambda m: f"{m.group(1)}. {m.group(2).upper()}" if len(m.groups()) > 1 else f"{m.group(1)}. ", res)
        return res

    def _split_into_working_paragraphs(self, body: str) -> list[str]:
        raw_paras = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
        working: list[str] = []
        for p in raw_paras:
            p_st = p.strip()
            if (
                "[[LOCKED_ASSET_" in p_st
                or re.match(r"^(?:#{2,4}\s+|\[\^\d+\]:|\||!\[|>|\[\d{1,2}:\d{2}|\*\*Keputusan Statistik:|\*Keterangan:)", p_st)
            ):
                working.append(p_st)
                continue
            if re.match(r"^\d+\.\s+", p_st):
                # Pertahankan pemisah antar-nomor agar daftar 1.5 Penegasan Istilah tidak melebur
                norm_list = re.sub(r"\s+(?=\d+\.\s+[A-Z])", "\n", p_st)
                lines_clean = [re.sub(r"\s+", " ", ln).strip() for ln in norm_list.splitlines() if ln.strip()]
                working.append("\n".join(lines_clean))
                continue
            p = self._heal_micro_fragments(re.sub(r"\s+", " ", p))
            words = p.split()
            if len(words) > 130:
                sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", p) if s.strip()]
                step = max(3, math.ceil(len(sents) / math.ceil(len(words) / 95)))
                for i in range(0, len(sents), step):
                    working.append(" ".join(sents[i : i + step]))
            else:
                working.append(p)
        return working

    def _deduplicate_paragraph_transitions(self, text: str) -> str:
        replacements_pool = {
            "padahal,": ["Faktanya,", "Di sisi lain,", "Sayangnya,", "Namun,"],
            "alhasil,": ["Dampaknya,", "Akibatnya,", "Konsekuensinya,", "Pada akhirnya,"],
            "karena itu,": ["Oleh sebab itu,", "Maka dari itu,", "Dengan demikian,"],
            "situasi semacam ini": ["Keadaan tersebut", "Tekanan biaya ini", "Kondisi pasar demikian"],
            "meskipun demikian,": ["Kendati begitu,", "Namun,", "Akan tetapi,"],
            "tatkala": ["ketika", "saat", "sewaktu", "manakala"],
            "mengingat": ["karena", "sebab", "lantaran"],
            "pusaran": ["lingkaran", "praktik", "arus"],
            " kini ": [" saat ini ", " dewasa ini ", " belakangan ", " sekarang "],
            " sering ": [" kerap ", " acap ", " banyak ", " tidak jarang "],
        }
        for key, alts in replacements_pool.items():
            pattern = re.compile(re.escape(key), flags=re.IGNORECASE)
            matches = list(pattern.finditer(text))
            if len(matches) > 1:
                idx_alt = 0
                def _rep(m):
                    nonlocal idx_alt
                    if idx_alt == 0:
                        idx_alt += 1
                        return m.group(0)
                    chosen = alts[(idx_alt - 1) % len(alts)]
                    idx_alt += 1
                    return chosen
                text = pattern.sub(_rep, text)
        return text

    async def _humanize_single_paragraph(
        self,
        client: LLMClient,
        para: str,
        sec_label: str,
        para_idx: int,
        total_paras: int,
        banned_openers: list[str],
    ) -> str:
        is_skripsi = (getattr(self, "_active_doc_type", "skripsi") == "skripsi")
        orig_words = len(para.split())
        if (
            orig_words < 14
            or "[[LOCKED_ASSET_" in para
            or re.match(r"^(?:#{1,4}\s+|\d+\.|[-*?]|\[\^\d+\]:|\||!\[|>|\[\d{1,2}:\d{2}|\*\*Keputusan Statistik:|\*Keterangan:)", para.strip())
        ):
            return para.strip()

        # Selective Humanizer (hemat token tanpa menaikkan ZeroGPT):
        # Hanya lewati LLM jika skor lokal <= 8%, variasi panjang kalimat tinggi, dan bebas pola retoris klise AI
        _ai_rhetoric_pat = re.compile(
            r"(?:bukan\s+sekadar|melainkan|secara\s+ideal|realitas\s+empiris|das\s+sollen|das\s+sein|research\s+gap|"
            r"di\s+titik\s+ini|bagi\s+penulis|tidak\s+hanya\b.*\btetapi\s+juga|secara\s+keseluruhan|et\s+al\.,\s*hlm\.|dkk\.,\s*hlm\.|"
            r"khazanah\s+keilmuan|masukan\s+konstruktif|pemangku\s+kepentingan|secara\s+konseptual|secara\s+operasional|"
            r"alur\s+argumentasi|runut\s+dan\s+logis|diharapkan\s+memperkaya|bab\s+ii\s+tinjauan\s+pustaka\s+menguraikan)",
            re.IGNORECASE,
        )
        local_risk = self._estimate_ai_detection_risk(para)
        is_skripsi = (getattr(self, "_active_doc_type", "skripsi") == "skripsi")
        has_judge_notes = bool(getattr(self, "_active_judge_issues", None))
        if not is_skripsi and not getattr(self, "_force_rehumanize", False) and not has_judge_notes and local_risk["risk_score"] <= 8 and local_risk["std_words"] >= 7.5 and not _ai_rhetoric_pat.search(para):
            fast_clean = self._clean_ai_tics_and_noise(self._heal_micro_fragments(para))
            return re.sub(r"\s+([.,;:!?])", r"\1", fast_clean).strip()

        target_min = max(orig_words, int(orig_words * 0.98))
        target_max = int(orig_words * 1.05) + 8 if getattr(self, "_active_doc_type", "skripsi") == "skripsi" else (int(orig_words * 1.22) + 15)
        banned_str = ", ".join(f"'{b}'" for b in banned_openers[-8:]) if banned_openers else "'Padahal,'"

        is_disrupt = bool(getattr(self, "_force_rehumanize", False)) and is_skripsi

        if not is_skripsi:
            # Prompt lama khusus MAKALAH & JURNAL (tetap dipertahankan persis seperti sebelumnya)
            sys_prompt = (
                "Kamu adalah mahasiswa tingkat akhir di Indonesia yang menulis ulang paragraf makalahmu sendiri dengan gaya bahasa tulis yang jernih, mengalir, dan idiomatik agar lolos ZeroGPT (target skor <= 12%).\n\n"
                "TIRU ALUR DAN GAYA PARAGRAF MANUSIA YANG SUDAH LOLOS 0% AI INI:\n"
                "'Stabilitas harga pangan nasional bergantung pada keuangan korporasi pengendali rantai pasok. Dana segar diperlukan guna membiayai produksi harian di tengah tekanan inflasi serta kenaikan harga bahan bakar. Manajemen likuiditas internal perlu dijaga demi meredam gejolak komoditas global. Pencapaian laba bersih menjadi ukuran kesehatan finansial penting. Kendati begitu, efektivitas operasional tetap rentan terhadap lonjakan bunga kredit perbankan.'\n\n"
                "ATURAN WAJIB:\n"
                "1. PERTAHANKAN VOLUME & GAGASAN: Jangan meringkas isi. Panjang hasil setara dengan teks asli (90%-115% jumlah kata), dengan seluruh argumen ekonomi/hukum tetap utuh.\n"
                "2. ALUR KALIMAT MENGALIR (BUKAN KALIMAT TERPUTUS & BUKAN RUN-ON):\n"
                "   - Setiap paragraf terdiri dari 3-4 kalimat yang saling bertaut dengan kata sambung alami ('karena itu,', 'di sisi lain,', 'kendati begitu,', 'alhasil,'). Jangan buat deretan kalimat pendek terpisah titik tanpa penghubung!\n"
                "   - Variasikan panjang kalimat secara organik: 1 kalimat ringkas (6-9 kata) dipadukan dengan kalimat analitis (14-22 kata). JANGAN membuat kalimat raksasa di atas 25 kata.\n"
                "3. LARANGAN KERAS: Jangan tulis 'sangat penting untuk', 'saling terkait erat', 'secara signifikan', 'secara menyeluruh', 'secara berkelanjutan', 'kelangsungan operasional', 'analisis mendalam', 'interaksi kompleks', dan jangan ulang pembuka: " + banned_str + ".\n"
                "4. Pertahankan seluruh tanda footnote [^1] dan singkatan sitasi 'et al.' secara utuh (jangan pecah atau tulis ulang 'et al.' menjadi daftar nama panjang). DILARANG menulis kalimat tanya retoris ('Mungkinkah...?', 'Bukankah...?', 'Apakah...?', 'Mengapa...?') maupun URL DOI mentah di dalam paragraf.\n"
                "5. Keluarkan HANYA 1 paragraf hasil penulisan ulang tanpa judul atau komentar."
            )
            usr_prompt = (
                f"Tulis ulang paragraf ke-{para_idx}/{total_paras} pada bagian '{sec_label}' ini agar mengalir seperti tulisan mahasiswa Indonesia asli (gaya contoh di atas). "
                f"DILARANG MERINGKAS?pertahankan dan kembangkan kedalaman argumen hingga {target_min}-{target_max} kata, sambungkan antar-kalimat dengan konjungsi alami, batasi panjang kalimat 6-22 kata (pecah jika terlalu panjang), hindari pembuka {banned_str}, dan pertahankan semua fakta serta footnote [^n]:\n\n"
                f"{para}"
            )
        elif not is_disrupt:
            sys_prompt = (
                "Anda adalah mahasiswa akhir Hukum Ekonomi Syariah di Indonesia yang menyunting skripsimu sendiri agar bahasanya natural, bervariasi, dan lolos ZeroGPT (skor AI <= 10%).\n\n"
                "ATURAN WAJIB:\n"
                "1. JANGAN TULIS NOMOR HALAMAN DI BADAN KALIMAT: Dilarang keras menuliskan ', hlm. 123' atau ', hal. 45' di dalam kalimat. Cukup pertahankan penanda footnote [^1], [^2] persis di tempatnya!\n"
                "2. SELANG-SELING PEMBUKA KALIMAT (KUNCI LOLOS ZEROGPT): Jangan memulai semua kalimat dengan subjek datar ('Masyarakat...', 'Pelaku...', 'Sindikat...', 'Peneliti...'). Awali sebagian kalimat dengan keterangan konteks ('Di lapangan,', 'Lewat ponsel pintar,', 'Dalam kajian fikih muamalah,', 'Pada praktiknya,'), anak kalimat ('Karena server berada di luar negeri,', 'Ketika saldo taruhan habis,'), lalu selingi kalimat subjek langsung.\n"
                "3. RITME KAYA & BERAGAM: Padukan kalimat lugas (8-12 kata) dengan kalimat analitis mengalir (18-26 kata). Hindari pengulangan kata 'kini', 'sering', 'saja', 'secara' + kata sifat, 'bukan sekadar', 'melainkan', dan pembuka: " + banned_str + ".\n"
                "4. DILARANG MENAMBAH FAKTA/PASAL/BAB BARU di luar paragraf asal, DILARANG menulis kalimat tanya retoris ('Mungkinkah...?', 'Bukankah...?', 'Apakah...?'), dan DILARANG menyisipkan URL DOI mentah di badan kalimat.\n"
                "5. Pertahankan seluruh angka, pasal UU asli, istilah fikih, dan penanda [^1], [^2] menempel tanpa spasi sebelum titik. Keluarkan HANYA 1 paragraf."
            )
            usr_prompt = (
                f"Sunting ulang paragraf ke-{para_idx}/{total_paras} pada '{sec_label}' ini agar pembuka dan panjang kalimatnya bervariasi alami seperti tulisan mahasiswa asli (jangan ulang pola Subjek+Predikat di awal setiap kalimat, jangan tulis ', hlm. ...' di badan kalimat, target {int(orig_words*0.85)}-{target_max} kata). "
                f"Pertahankan fakta, pasal, dan penanda [^n]:\n\n{para}"
            )
        else:
            sys_prompt = (
                "Anda adalah penyunting bahasa skripsi manusia yang merombak total struktur sintaksis paragraf agar skor ZeroGPT turun di bawah 10%.\n\n"
                "ATURAN PEROMBAKAN:\n"
                "1. DILARANG menulis ', hlm. ...' di dalam kalimat; cukup jaga penanda [^1], [^2].\n"
                "2. UBAH POLA SINTAKSIS: Mulailah kalimat secara bergantian dari keterangan situasi/hukum, anak kalimat sebab-akibat ('karena', 'meski', 'padahal', 'saat'), dan pelaku konkret. Campurkan kalimat pendek 8-12 kata dengan kalimat penjelas 18-25 kata.\n"
                "3. NOL KLIS? AI & NOL HALUSINASI: Dilarang memakai 'secara' + kata sifat, 'merupakan', 'bukan sekadar', 'melainkan', 'kini' berulang, serta dilarang menambah informasi/pasal baru di luar teks sumber. Hindari pembuka: " + banned_str + ".\n"
                "4. Pertahankan angka, nama pasal/UU, istilah fikih, dan penanda [^n] secara utuh. Keluarkan HANYA 1 paragraf."
            )
            usr_prompt = (
                f"Rombak ulang paragraf '{sec_label}' ini dengan variasi pembuka kalimat yang organik (keterangan, anak kalimat, dan subjek konkret) agar lolos deteksi ZeroGPT, tanpa ', hlm.' di badan teks, dan jaga penanda [^n]:\n\n{para}"
            )
        if bool(getattr(self, "_is_standalone_paraphrase", False)) and "[^" not in (para or ""):
            # Khusus Parafrase & Cek AI mandiri tanpa footnote: cegah LLM menghalusinasikan mark [^1]/[^n]
            sys_prompt = re.sub(r"Cukup\s+pertahankan\s+penanda\s+footnote\s+\[\^1\],\s*\[\^2\][^\n.]*\.?", "", sys_prompt)
            sys_prompt = re.sub(r";?\s*cukup\s+jaga\s+penanda\s+\[\^1\],\s*\[\^2\]\.?", ".", sys_prompt)
            sys_prompt = re.sub(r",?\s*dan\s+penanda\s+\[\^[^\]]+\](?:,\s*\[\^[^\]]+\])*[^.\n]*", "", sys_prompt)
            sys_prompt = sys_prompt.rstrip() + "\nLARANGAN TAMBAHAN: DILARANG menyisipkan tanda footnote seperti [^1], [^2], atau [^n] maupun catatan kaki."
            usr_prompt = re.sub(r",?\s*(?:dan|serta)\s+(?:jaga\s+)?(?:penanda|footnote)\s+\[\^n\]", "", usr_prompt)

        judge_notes = getattr(self, "_active_judge_issues", None) or []
        judge_note_block = ""
        if judge_notes:
            joined_notes = "\n".join(f"- {n}" for n in judge_notes[:5])
            lang_keep = (
                " Pertahankan bahasa asli bagian ini (jika teks asal berbahasa Inggris/Abstract, tulis ulang tetap dalam bahasa Inggris akademik yang natural)."
                if "abstract" in (sec_label or "").lower()
                else ""
            )
            judge_note_block = (
                "\n\nTEMUAN ANALISA AI JUDGE (WAJIB DITERAPKAN UNTUK BYPASS ZEROGPT & ANTI-PLAGIARISME — "
                "rombak pola kalimat AI dan parafrase bagian yang kaku/mirip sumber tanpa mengubah fakta, istilah ilmiah, atau footnote [^n]):\n"
                f"{joined_notes}{lang_keep}"
            )
            usr_prompt = usr_prompt + judge_note_block

        cand = ""
        try:
            raw = await client.generate_completion(sys_prompt, usr_prompt)
            cand = (raw.get("content") if isinstance(raw, dict) else str(raw or "")).strip()
            cand = re.sub(r"\n+", " ", cand).strip()
        except Exception as exc:
            print(f"[Humanizer Para-{para_idx} Error] {exc}")

        min_ratio = 0.58 if is_skripsi else 0.78
        if len(cand.split()) < max(12, int(orig_words * min_ratio)):
            cand = para

        cand_clean = self._heal_micro_fragments(cand)
        cand_clean = self._reattach_missing_footnotes(para, cand_clean)
        cand_clean = self._clean_ai_tics_and_noise(cand_clean)
        cand_clean = re.sub(r"(?m)^###\s+", "", cand_clean)
        cand_clean = re.sub(r"\s+et\s+al\.(?=\s*(?:\[\^\d+\])?\s*$)", "", cand_clean, flags=re.IGNORECASE)
        cand_clean = re.sub(r"([.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), cand_clean)
        cand_clean = re.sub(r"\bbukan\s+(?:sekadar|semata|hanya)\s+([^,.;]+),\s*melainkan\s+", r"lebih dari \1 karena juga ", cand_clean, flags=re.IGNORECASE)
        cand_clean = re.sub(r"\bbukan\s+([^,.;]+),\s*melainkan\s+", r"bukan \1 tetapi ", cand_clean, flags=re.IGNORECASE)
        cand_clean = re.sub(r"\bsecara\s+(sistematis|signifikan|masif|efektif|otomatis|nyata|komprehensif|menyeluruh)\b", lambda m: {
            "sistematis": "terstruktur",
            "signifikan": "nyata",
            "masif": "luas",
            "efektif": "tepat guna",
            "otomatis": "langsung",
            "nyata": "konkret",
            "komprehensif": "utuh",
            "menyeluruh": "merata",
        }.get(m.group(1).lower(), m.group(1)), cand_clean, flags=re.IGNORECASE)
        cand_clean = re.sub(r"\s*,\s*(?:hlm\.?|hal\.?|p\.?|pp\.?)\s*\d+(?:\s*[-?]\s*\d+)?(?=\s*(?:\[\^\d+\])?[.,;:!?])", "", cand_clean, flags=re.IGNORECASE)
        cand_clean = re.sub(r"[,;]+\s*([.!?])", r"\1", cand_clean)
        cand_clean = re.sub(r"\s+([.,;:!?])", r"\1", cand_clean)
        cand_clean = re.sub(r"([.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), cand_clean)
        cand_clean = re.sub(r"\s+(\[\^\d+\])([.,;:!?])", r"\2\1", cand_clean)
        if cand_clean and cand_clean[0].islower():
            cand_clean = cand_clean[0].upper() + cand_clean[1:]
        return cand_clean

    async def humanize_section(
        self,
        section_title: str = "",
        current_content_md: str = "",
        project_context: dict[str, Any] | None = None,
        *args,
        **kwargs,
    ) -> dict[str, Any]:
        if not current_content_md and section_title and len(section_title) > 120 and args:
            current_content_md, section_title = section_title, str(args[0])
        if not current_content_md:
            current_content_md = kwargs.get("content_md") or kwargs.get("text") or kwargs.get("content") or ""

        if not current_content_md or not str(current_content_md).strip():
            return {"content_md": current_content_md, "status": "edited", "warnings": []}

        cleaned_input = self._clean_duplicate_headings(current_content_md, section_title)
        if section_title:
            esc_title = re.escape(section_title.strip())
            cleaned_input = re.sub(rf"(?im)^[#*\s]*{esc_title}[#*\s]*$", "", cleaned_input)

        before_stats = self._estimate_ai_detection_risk(cleaned_input)
        before_words = len(cleaned_input.split())

        from backend.app.writing.engine import _align_tujuan_with_rumusan_masalah, _sanitize_footnotes_in_markdown
        cleaned_input = _align_tujuan_with_rumusan_masalah(cleaned_input)
        cleaned_input = _sanitize_footnotes_in_markdown(cleaned_input, (project_context or {}).get('sources') if isinstance(project_context, dict) else None)

        body_part = cleaned_input
        bib_part = ""
        bib_match = re.search(r"(?m)^(#+\s*DAFTAR PUSTAKA|DAFTAR PUSTAKA)\b", cleaned_input)
        if bib_match:
            body_part = cleaned_input[:bib_match.start()].strip()
            bib_part = "\n\n" + cleaned_input[bib_match.start():].strip()

        # Kunci 100% data statistik, tabel Markdown, transkrip wawancara & gambar lampiran milik user
        locked_assets: list[str] = []

        def _lock_match(m):
            idx = len(locked_assets)
            locked_assets.append(m.group(0))
            return f"\n\n[[LOCKED_ASSET_{idx}]]\n\n"

        lock_patterns = [
            r"(?m)^####\s+(?:Tabel Statistik Deskriptif|Hasil Uji Hipotesis|Transkrip Wawancara|Lampiran Gambar)[^\n]*",
            r"(?m)(?:^\|[^\n]+\|\s*(?:\n|$))+",
            r"(?m)^!\[[^\]]*\]\(/static/project_assets/[^)]+\)(?:\s*\n+\*Keterangan:\*[^\n]*)?",
            r"(?m)^(?:\[\d{1,2}:\d{2}(?::\d{2})?[^\n]*|\*Berkas:\*[^\n]*|>\s*[\"?][^\n]*)",
            r"(?m)^(?:\*\*Keputusan Statistik:\*\*|\*Keterangan:\*)[^\n]*",
        ]
        for pat in lock_patterns:
            body_part = re.sub(pat, _lock_match, body_part)

        # Ekstrak seluruh baris definisi footnote [^n]: ... agar terlindungi 100% dari Humanizer
        fn_defs: list[str] = []
        body_lines_clean: list[str] = []
        for ln in body_part.splitlines():
            if re.match(r"^\[\^\d+\]:\s*", ln.strip()):
                fn_defs.append(ln.strip())
            else:
                body_lines_clean.append(ln)
        body_part = "\n".join(body_lines_clean).strip()

        _doc_type = ((project_context or {}).get("doc_type") or "skripsi").lower().strip() if isinstance(project_context, dict) else "skripsi"
        self._active_doc_type = _doc_type
        raw_j_issues = kwargs.get("judge_issues") or []
        self._active_judge_issues = [str(x).strip() for x in raw_j_issues if str(x).strip()][:5] if isinstance(raw_j_issues, list) else []
        client = self._build_smart_humanizer_client()
        target_ai_pct = 10.0 if _doc_type == "skripsi" else 15.0
        max_rounds = 2 if _doc_type == "skripsi" else 1
        working_body = body_part
        best_text = ""
        best_audit = None
        prev_round_pct = float(audit_ai_content(cleaned_input).get("ai_percentage", 100))
        rounds_used = 0
        from backend.app.llm.client import ACTIVE_AI_ENGINE
        active_eng = (getattr(client, "ai_engine", None) or ACTIVE_AI_ENGINE.get() or "standard").strip().lower()
        para_sem = asyncio.Semaphore(1 if active_eng in ("ultra_premium", "premium", "deep_analysis") else 3)

        try:
            for round_num in range(1, max_rounds + 1):
                rounds_used = round_num
                self._force_rehumanize = (round_num > 1)

                # Pastikan sub-bab angka (1.1, 1.4.1) & huruf (A.) tanpa '###' tetap terdeteksi sebagai heading terpisah
                norm_body = re.sub(
                    r"(?m)^(?:\*\*)?(\d+\.\d+(?:\.\d+)?\.?\s+[^\n]{3,95})(?:\*\*)?$",
                    r"### \1",
                    working_body,
                )
                norm_body = re.sub(
                    r"(?m)^(?:\*\*)?([A-Z]\.\s+[^\n]{3,95})(?:\*\*)?$",
                    r"### \1",
                    norm_body,
                )
                blocks = self._split_by_subheadings(norm_body)
                rendered_blocks: list[str] = []
                banned_openers: list[str] = []

                for head, body in blocks:
                    if not body:
                        if head:
                            rendered_blocks.append(head)
                        continue

                    is_locked_subhead = bool(re.search(r"\b(Rumusan Masalah|Tujuan Penelitian)\b", head, flags=re.IGNORECASE))
                    if is_locked_subhead:
                        exact_body = re.sub(r"\s+([.,;:!?])", r"\1", body.strip())
                        rendered_blocks.append(f"{head}\n{exact_body}" if head else exact_body)
                        continue

                    paras = self._split_into_working_paragraphs(body)
                    total_p = len(paras)

                    async def _process_one_para(idx_p: int, p_raw: str) -> str:
                        p_strip = p_raw.strip()
                        if not p_strip or "[[LOCKED_ASSET_" in p_strip:
                            return p_strip

                        # Khusus Skripsi: haluskan isi daftar bernomor panjang (mis. 1.5 Penegasan Istilah).
                        # Makalah & Jurnal: tetap kunci daftar bernomor seperti aturan lama.
                        if re.match(r"^\d+\.\s+", p_strip):
                            if _doc_type != "skripsi":
                                return re.sub(r"\s+([.,;:!?])", r"\1", p_strip)
                            num_lines = [ln.strip() for ln in p_strip.splitlines() if ln.strip()]
                            out_nl = []
                            for nl in num_lines:
                                m_item = re.match(r"^(\d+\.\s+[^:\n]{2,65}:\s*)(.+)$", nl)
                                if m_item and len(m_item.group(2).split()) >= 14:
                                    async with para_sem:
                                        rw_desc = await self._humanize_single_paragraph(
                                            client, m_item.group(2).strip(), head or section_title, idx_p, total_p, list(banned_openers)
                                        )
                                    out_nl.append(f"{m_item.group(1)}{rw_desc}")
                                else:
                                    m_def = re.match(r"^(\d+\.\s+)(.+)$", nl)
                                    if m_def and len(m_def.group(2).split()) >= 14:
                                        async with para_sem:
                                            rw_desc = await self._humanize_single_paragraph(
                                                client, m_def.group(2).strip(), head or section_title, idx_p, total_p, list(banned_openers)
                                            )
                                        out_nl.append(f"{m_def.group(1)}{rw_desc}")
                                    else:
                                        out_nl.append(re.sub(r"\s+([.,;:!?])", r"\1", nl))
                            return "\n".join(out_nl)

                        # Pada putaran ulang (round > 1), HANYA humanize ulang paragraf yang masih > 15%
                        if round_num > 1:
                            p_ai = audit_ai_content(p_strip).get("ai_percentage", 0)
                            p_loc = self._estimate_ai_detection_risk(p_strip).get("risk_score", 0)
                            if (p_ai <= 9 and p_loc <= 8) if (_doc_type == "skripsi") else (p_ai <= 14 and p_loc <= 10):
                                return p_strip

                        async with para_sem:
                            rw_p = await self._humanize_single_paragraph(
                                client, p_strip, head or section_title, idx_p, total_p, list(banned_openers)
                            )
                        for s in re.split(r"(?<=[.!?])\s+", rw_p):
                            w2 = " ".join(s.split()[:2])
                            if w2 and w2 not in banned_openers:
                                banned_openers.append(w2)
                        return rw_p

                    rewritten_paras = list(
                        await asyncio.gather(*(_process_one_para(idx, p) for idx, p in enumerate(paras, start=1)))
                    )

                    sec_out = self._deduplicate_paragraph_transitions("\n\n".join(rewritten_paras))
                    rendered_blocks.append(f"{head}\n{sec_out}" if head else sec_out)

                working_body = "\n\n".join(rendered_blocks).strip()

                cand_body = working_body
                if fn_defs:
                    cand_body = cand_body + "\n\n" + "\n".join(fn_defs)
                cand_text = self._clean_duplicate_headings(cand_body + bib_part, section_title)
                for idx_a, orig_asset in enumerate(locked_assets):
                    cand_text = cand_text.replace(f"[[LOCKED_ASSET_{idx_a}]]", orig_asset.strip())
                cand_text = _align_tujuan_with_rumusan_masalah(cand_text)
                cand_text = _sanitize_footnotes_in_markdown(
                    cand_text, (project_context or {}).get("sources") if isinstance(project_context, dict) else None
                )

                cand_audit = audit_ai_content(cand_text)
                cand_pct = float(cand_audit.get("ai_percentage", 100))

                if best_audit is None or cand_pct < float(best_audit.get("ai_percentage", 100)):
                    best_text = cand_text
                    best_audit = cand_audit

                print(
                    f"[Humanizer Putaran {round_num}/{max_rounds}] '{section_title}': "
                    f"AI Detector = {cand_pct}% (Target <= {target_ai_pct}%)"
                )

                if cand_pct <= target_ai_pct:
                    break
                # Early-stop cerdas: bila teks sangat pendek (<45 kata) atau skor stagnan (<2% perbaikan), hentikan tanpa putaran sia-sia
                if before_words < 45 and (prev_round_pct - cand_pct) < 5.0:
                    break
                if round_num > 1 and (prev_round_pct - cand_pct) < 2.0:
                    break
                prev_round_pct = cand_pct
        finally:
            self._force_rehumanize = False

        final_text = re.sub(r"(?im)^(?:---\s*)?#{1,4}\s*Catatan\s+Kaki\s*(?:\(Footnote\))?\s*$", "", best_text)
        final_text = re.sub(r"\s+([.,;:!?])", r"\1", final_text)
        final_text = re.sub(r"\n{3,}", "\n\n", final_text).strip()
        final_audit = best_audit or audit_ai_content(final_text)
        after_stats = self._estimate_ai_detection_risk(final_text)
        after_words = len(final_text.split())

        print(
            f"[Humanizer Cohesive-Flow Selesai] '{section_title}': Putaran={rounds_used} | "
            f"Kata {before_words} -> {after_words} | "
            f"AI Detector={final_audit.get('ai_percentage')}% "
            f"(Std panjang kalimat: {before_stats['std_words']} -> {after_stats['std_words']})"
        )
        return {
            "content_md": final_text,
            "status": "edited",
            "warnings": [],
            "before_risk": before_stats["risk_score"],
            "after_risk": final_audit["ai_percentage"],
            "ai_audit": final_audit,
            "ai_metrics": final_audit,
            "rounds_used": rounds_used,
        }
