import re


class TextCleanerMixin:
    def _clean_duplicate_headings(self, text: str, section_title: str = "") -> str:
        """Menghapus judul bab/sub-bab yang tercetak ganda di baris awal teks."""
        if not text:
            return text
        lines = text.splitlines()
        while lines and not lines[0].strip():
            lines.pop(0)
        if not lines:
            return ""
        first_clean = re.sub(r"^[#*\s]+", "", lines[0]).strip().upper()
        title_clean = re.sub(r"^[#*\s]+", "", (section_title or "")).strip().upper()
        if title_clean and first_clean == title_clean:
            lines.pop(0)
        elif re.match(r"^BAB\s+[IVXLC]+\b", first_clean) and len(lines) > 1:
            second_clean = re.sub(r"^[#*\s]+", "", lines[1]).strip().upper()
            if first_clean == second_clean:
                lines.pop(0)
        return "\n".join(lines).lstrip()

    def _clean_ai_tics_and_noise(self, text: str) -> str:
        """Menghapus frasa klise detektor AI bahasa Indonesia & spasi tanda baca rusak."""
        if not text:
            return text

        text = text.replace("\u2014", ", ").replace("\u2013", "-")
        text = re.sub(r"\s+([.,;:!?])", r"\1", text)
        text = re.sub(r" {2,}", " ", text)

        replacements = [
            (r"\bdiharapkan dapat meningkatkan\b", "turut memperkuat"),
            (r"\bdiharapkan dapat ditemukan\b", "merumuskan"),
            (r"\bdiharapkan dapat\b", "berupaya"),
            (r"\bmemberikan kontribusi pada\b", "mendukung"),
            (r"\bmemberikan kontribusi\b", "berperan"),
            (r"\bsolusi yang efektif\b", "langkah penanganan tepat"),
            (r"\bkeadilan substantif yang nyata\b", "perlindungan hukum yang adil"),
            (r"\bimpunitas terselubung\b", "pelaku yang bebas dari jerat pidana"),
            (r"\bmenunjukkan tren peningkatan yang mengkhawatirkan\b", "terus meningkat belakangan ini"),
            (r"\bsering\s*kali\b", "kerap"),
            (r"\bsecara mendalam\b", "secara rinci"),
            (r"\bsecara komprehensif\b", "secara menyeluruh"),
            (r"\bkomprehensif\b", "menyeluruh"),
            (r"\bkrusial\b", "penting"),
            (r"\bmencerminkan\b", "memperlihatkan"),
            (r"\bmengintegrasikan\b", "memadukan"),
            (r"\bkompleksitas\b", "kerumitan"),
            (r"\bsinkronisasi\b", "keselarasan"),
            (r"\brekonstruksi\b", "penataan ulang"),
            (r"\btransformasi\b", "perubahan"),
            (r"\bberdasarkan pembahasan di atas,?\s*", ""),
            (r"\bdari uraian tersebut,?\s*", ""),
            (r"\bpada dasarnya,?\s*", ""),
            (r"\bdengan demikian,?\s*", ""),
            (r"\bole[h] karena itu,?\s*", "Karena itu, "),
            (r"\byang mana\b", "yang"),
            (r"\bdi mana\b", "ketika"),
            (r"\bdalam rangka untuk\b", "untuk"),
            (r"\bdibawah umur\b", "di bawah umur"),
        ]
        for pat, rep in replacements:
            text = re.sub(pat, rep, text, flags=re.IGNORECASE)

        # Tambahan pembersih klise akademik GPT tingkat lanjut
        adv_replacements = [
            (r"\bsecara parsial-linier\b", "secara terpisah"),
            (r"\bsecara menyeluruh\b", "secara utuh"),
            (r"\bKesenjangan tersebut mendorong perlunya\b", "Kondisi ini menuntut"),
            (r"\bmenjadi fondasi mutlak guna\b", "berperan besar dalam"),
            (r"\bmenghadapi berbagai guncangan eksternal\b", "menahan gejolak pasar"),
            (r"\bmenjaga kelangsungan usaha mereka di tengah ketatnya tekanan moneter\b", "bertahan saat bunga pinjaman naik"),
            (r"\bbelum tuntas sepenuhnya\b", "masih menyisakan banyak celah"),
            (r"\bvolatilitas harga pangan\b", "naik-turunnya harga pangan"),
            (r"\bkinerja fundamental keuangan\b", "kondisi keuangan perusahaan"),
            (r"\bkorporasi sektor pangan\b", "perusahaan pangan"),
        ]
        for pat, rep in adv_replacements:
            text = re.sub(pat, rep, text, flags=re.IGNORECASE)

        return text

    def _break_ai_sentence_patterns(self, text: str) -> str:
        """Memecah klausa ', sehingga...' berulang dan memvariasikan panjang kalimat."""
        if not text:
            return text
        text = self._clean_ai_tics_and_noise(text)

        lines = text.splitlines()
        out_lines = []
        for ln in lines:
            s = ln.strip()
            if not s or s.startswith("#") or re.match(r"^(\d+\.|[A-Z]\.|[-*])\s+", s):
                out_lines.append(ln)
                continue

            # Pecah klausa ekor ", sehingga ..." menjadi kalimat baru yang tegas
            s = re.sub(
                r",\s+sehingga\s+([a-z])",
                lambda m: ". Akibatnya, " + m.group(1),
                s,
                count=2,
            )

            sentences = re.split(r"(?<=[.!?])\s+", s)
            varied_sentences = []
            for sent in sentences:
                words = sent.split()
                if len(words) > 21:
                    split_sent = re.sub(
                        r",\s+(sementara|sedangkan|namun|tetapi|sehingga)\s+([a-z])",
                        lambda m: ". " + m.group(2).upper(),
                        sent,
                        count=1,
                    )
                    varied_sentences.append(split_sent)
                else:
                    varied_sentences.append(sent)

            rebuilt = " ".join(varied_sentences)
            rebuilt = re.sub(r"(^|\.\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), rebuilt)
            rebuilt = re.sub(r"\s+([.,;:!?])", r"\1", rebuilt)
            out_lines.append(rebuilt)

        return "\n".join(out_lines).strip()

    def _reattach_missing_footnotes(self, orig_chunk: str, rewritten_chunk: str) -> str:
        """Menyisipkan kembali tanda footnote [^n] jika terhapus oleh Humanizer."""
        orig_markers = re.findall(r"\[\^\d+\]", orig_chunk)
        if not orig_markers:
            return rewritten_chunk
        missing = [m for m in dict.fromkeys(orig_markers) if m not in rewritten_chunk]
        if not missing:
            return rewritten_chunk

        sentences = re.split(r"(?<=[.!?])\s+", rewritten_chunk.strip())
        if not sentences:
            return rewritten_chunk.rstrip() + " " + " ".join(missing)

        step = max(1, len(sentences) // (len(missing) + 1))
        for i, marker in enumerate(missing):
            target_idx = min(len(sentences) - 1, (i + 1) * step)
            s = sentences[target_idx].rstrip()
            if s and s[-1] in ".!?":
                sentences[target_idx] = f"{s[:-1]} {marker}{s[-1]}"
            else:
                sentences[target_idx] = f"{s} {marker}"
        return " ".join(sentences)
