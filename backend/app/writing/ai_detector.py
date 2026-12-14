import math
import re
from typing import Any, Dict, List

try:
    from aidetect import analyze_text as _lynote_analyze_text
    HAS_LYNOTE = True
except Exception:
    _lynote_analyze_text = None
    HAS_LYNOTE = False

ID_AI_MARKERS = [
    r"\bsehingga akibatnya\b",
    r"\bsehingga ketika\b",
    r"\bsangat penting untuk\b",
    r"\bpenting untuk dicatat\b",
    r"\bdalam konteks ini\b",
    r"\bsecara signifikan\b",
    r"\bsecara menyeluruh\b",
    r"\bsecara berkelanjutan\b",
    r"\bsecara komprehensif\b",
    r"\bsecara holistik\b",
    r"\bsaling terkait erat\b",
    r"\bmemainkan peran krusial\b",
    r"\bmemegang peranan penting\b",
    r"\bdi era digital\b",
    r"\bkesimpulannya,?\b",
    r"\bpada akhirnya,?\b",
    r"\bdi sisi lain,?\b",
    r"\bselain itu,?\b",
    r"\bdengan demikian,?\b",
    r"\bhal ini menunjukkan bahwa\b",
    r"\bupaya untuk meningkatkan\b",
    r"\bpemahaman mendalam\b",
    r"\binteraksi kompleks\b",
    r"\u2014",
    r"\bbukan\s+(?:sekadar|semata|hanya)\b",
    r"\bmelainkan\b",
    r"\bresearch\s+gap\b",
    r"\bsecara\s+konseptual\b",
    r"\bsecara\s+operasional\b",
    r"\bmemperkaya\s+khazanah\b",
    r"\bmemperluas\s+cakrawala\b",
    r"\bbab\s+(?:pertama|kedua|ketiga|keempat|kelima)\s+(?:memuat|menyajikan|menjelaskan|memaparkan)\b",
    r"\bgarda\s+depan\b",
    r"\bcelah\s+regulasi\b",
    r"\baktor\s+intelektual\b",
    r"\bekosistem\s+digital\b",
    r"\bjeratan\s+utang\b",
    r"\bpusaran\s+permainan\b",
    r"\bimbal\s+hasil\s+instan\b",
    r"\bdalam\s+bingkai\b",
    r"\bsecara\s+(?:tidak\s+adil|otomatis|masif|efektif|tegas|utuh|luas|nyata|ketat|sistematis|langsung)\b",
]


def _split_sentences_safe(text: str) -> List[str]:
    protected = text or ""
    protected = re.sub(
        r"\b(No|UU|PP|Perpres|Permen|Pasal|Ayat|hlm|hal|dkk|et\s+al|Dr|Prof|H|Hj|S\.H|M\.H|M\.Ag|M\.Pd|S\.Pd|M\.Si|Vol)\.\s*",
        lambda m: m.group(0).replace(".", "__DOT__"),
        protected,
    )
    protected = re.sub(r"(?m)^([A-Z]|\d+)\.\s+", r"\1__DOT__ ", protected)
    raw = [s.strip() for s in re.split(r"(?<=[.!?])\s+", protected.strip()) if s.strip()]
    return [s.replace("__DOT__", ".") for s in raw if len(s.split()) >= 2]


def _score_single_sentence(sentence: str, doc_avg_words: float, doc_std_words: float) -> Dict[str, Any]:
    words = sentence.split()
    wc = len(words)
    s_low = sentence.lower()

    marker_hits = 0
    matched_phrases: List[str] = []
    for pat in ID_AI_MARKERS:
        m = re.search(pat, s_low, flags=re.IGNORECASE)
        if m:
            marker_hits += 1
            matched_phrases.append(m.group(0))

    # Deteksi kepadatan adverbia 'secara + kata sifat', kopula kaku, dan fragmen klise 3-5 kata
    secara_hits = len(re.findall(r"\bsecara\s+[a-z]+\b", s_low))
    kopula_hits = len(re.findall(r"\b(?:merupakan|adalah|yakni|yaitu)\b", s_low))
    short_fragment_penalty = 18.0 if (3 <= wc <= 6 and not re.match(r"^(?:bab|sub|tabel|gambar|\d+\.)", s_low)) else 0.0

    # Pola kalimat AI khas: panjang seragam di kisaran 15-27 kata atau banyak adverbia 'secara ...'
    uniformity_score = short_fragment_penalty + (secara_hits * 11.0) + (max(0, kopula_hits - 1) * 9.0)
    if 15 <= wc <= 27 and abs(wc - doc_avg_words) <= max(2.5, doc_std_words * 0.45):
        uniformity_score += 20.0
    elif 14 <= wc <= 28:
        uniformity_score += 10.0

    comma_count = sentence.count(",")
    clause_score = min(22.0, comma_count * 7.5) if comma_count >= 2 else 0.0

    # Transisi pembuka klise AI
    opener_penalty = 0.0
    if re.match(
        r"^(selain itu|dengan demikian|oleh karena itu|di sisi lain|dalam konteks|hal ini|lebih lanjut|selanjutnya|sebagai kesimpulan)\b",
        s_low,
    ):
        opener_penalty = 20.0

    marker_score = min(48.0, marker_hits * 24.0)
    sent_ai_prob = int(min(98, max(4, round(8.0 + uniformity_score + clause_score + opener_penalty + marker_score))))

    if sent_ai_prob >= 65:
        label = "ai"
    elif sent_ai_prob >= 38:
        label = "mixed"
    else:
        label = "human"

    return {
        "text": sentence,
        "ai_probability": sent_ai_prob,
        "label": label,
        "word_count": wc,
        "signals": matched_phrases,
    }


def audit_ai_content(text: str) -> Dict[str, Any]:
    clean = (text or "").strip()
    if not clean:
        return {
            "engine": "lynote-aidetect + id-stylometry",
            "lynote_active": HAS_LYNOTE,
            "ai_percentage": 0,
            "human_percentage": 100,
            "verdict": "insufficient_text",
            "verdict_label": "Teks Kosong",
            "confidence": "low",
            "word_count": 0,
            "sentence_count": 0,
            "signals": [],
            "sentences": [],
        }

    sentences = _split_sentences_safe(clean)
    lengths = [len(s.split()) for s in sentences] or [len(clean.split())]
    avg_w = sum(lengths) / len(lengths)
    var_w = sum((x - avg_w) ** 2 for x in lengths) / len(lengths)
    std_w = math.sqrt(var_w)

    # 1. Jalankan lynote-ai/ai-text-detector (aidetect) jika terpasang
    lynote_score = None
    lynote_conf = "medium"
    lynote_signals: List[str] = []
    if HAS_LYNOTE and _lynote_analyze_text is not None:
        try:
            res = _lynote_analyze_text(clean)
            lynote_score = float(getattr(res, "score", 0) or 0)
            lynote_conf = str(getattr(res, "confidence", "medium") or "medium")
            if hasattr(res, "strongest_signals"):
                for sig in res.strongest_signals()[:4]:
                    note = getattr(sig, "note", None) or getattr(sig, "name", "")
                    if note:
                        lynote_signals.append(str(note))
        except Exception:
            lynote_score = None

    # 2. Audit per kalimat (mendukung Bahasa Indonesia & Inggris)
    sentence_audits = [_score_single_sentence(s, avg_w, std_w) for s in sentences]
    if sentence_audits:
        avg_sent_ai = sum(x["ai_probability"] for x in sentence_audits) / len(sentence_audits)
        high_ai_ratio = sum(1 for x in sentence_audits if x["label"] == "ai") / len(sentence_audits)
    else:
        avg_sent_ai = 15.0
        high_ai_ratio = 0.0

    # Penalti keseragaman panjang kalimat dokumen (burstiness rendah = ciri khas LLM)
    burstiness_risk = max(0.0, (7.2 - std_w) * 6.5)
    id_doc_score = min(98.0, max(5.0, (0.65 * avg_sent_ai) + (25.0 * high_ai_ratio) + burstiness_risk))

    # Gabungkan skor lynote-aidetect + analisis kalimat Bahasa Indonesia
    if lynote_score is not None and lynote_score > 0:
        combined_ai = int(round((0.45 * lynote_score) + (0.55 * id_doc_score)))
    else:
        combined_ai = int(round(id_doc_score))

    combined_ai = min(99, max(4, combined_ai))
    human_pct = max(1, 100 - combined_ai)

    if combined_ai >= 60:
        verdict = "high_ai_likelihood"
        verdict_label = "Terindikasi AI Tinggi"
    elif combined_ai >= 30:
        verdict = "mixed_or_uncertain"
        verdict_label = "Campuran (Human + AI)"
    else:
        verdict = "low_ai_likelihood"
        verdict_label = "Alami / Lolos Audit Manusia"

    all_signals = list(lynote_signals)
    if std_w < 5.5:
        all_signals.append(f"Ritme panjang kalimat terlalu seragam (Std Dev: {std_w:.1f} kata)")
    else:
        all_signals.append(f"Variasi ritme kalimat alami (Std Dev: {std_w:.1f} kata)")

    flagged_count = sum(1 for x in sentence_audits if x["label"] == "ai")
    if flagged_count > 0:
        all_signals.append(f"{flagged_count} dari {len(sentence_audits)} kalimat terdeteksi berpola AI")

    return {
        "engine": "lynote-aidetect + id-stylometry" if HAS_LYNOTE else "id-stylometry",
        "lynote_active": HAS_LYNOTE,
        "ai_percentage": combined_ai,
        "human_percentage": human_pct,
        "verdict": verdict,
        "verdict_label": verdict_label,
        "confidence": lynote_conf if len(clean.split()) >= 60 else "low",
        "word_count": len(clean.split()),
        "sentence_count": len(sentence_audits),
        "std_sentence_words": round(std_w, 1),
        "signals": all_signals[:5],
        "sentences": sentence_audits,
    }
