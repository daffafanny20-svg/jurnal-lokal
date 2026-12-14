"""
Generator Bagan Akademik 300 DPI Otomatis untuk Skripsi (Opsi E):
- Kerangka Berpikir (Bab II): Variabel X1, X2, ... -> Variabel Y (+ Hipotesis)
- Alur / Prosedur Penelitian (Bab III): Langkah metodologis berurutan
Output berupa PNG 300 DPI tajam siap sisip langsung ke Markdown & Word (.docx).
"""

import os
import textwrap
from typing import Dict, List


def generate_academic_diagram(
    diagram_type: str,
    title: str,
    nodes: List[str],
    output_dir: str,
    project_id: int,
    item_id: str,
    target_var: str = "Variabel Dependen (Y)",
) -> Dict[str, str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch

    os.makedirs(output_dir, exist_ok=True)
    dtype = (diagram_type or "kerangka_berpikir").lower().strip()
    clean_nodes = [n.strip() for n in (nodes or []) if n and n.strip()][:6]

    if dtype == "alur_penelitian":
        steps = clean_nodes or [
            "Identifikasi Masalah & Kajian Pustaka",
            "Perumusan Hipotesis / Fokus Penelitian",
            "Pengumpulan Data & Uji Instrumen",
            "Analisis Data, Uji Asumsi & Hipotesis",
            "Pembahasan, Analisis Dampak & Kesimpulan",
        ]
        fig_h = max(4.2, len(steps) * 1.15)
        fig, ax = plt.subplots(figsize=(7.2, fig_h))
        ax.set_xlim(0, 10)
        ax.set_ylim(0, len(steps) * 2 + 1)
        ax.axis("off")

        ax.text(5.0, len(steps) * 2 + 0.55, title or "Alur Prosedur Penelitian", ha="center", va="center", fontsize=12, fontweight="bold", color="#0f172a")
        for idx, step in enumerate(steps):
            y = (len(steps) - 1 - idx) * 2 + 0.8
            box = FancyBboxPatch((1.3, y - 0.55), 7.4, 1.1, boxstyle="round,pad=0.12,rounding_size=0.18", facecolor="#eff6ff", edgecolor="#1e3a8a", linewidth=1.4)
            ax.add_patch(box)
            wrapped = "\n".join(textwrap.wrap(f"{idx+1}. {step}", width=48))
            ax.text(5.0, y, wrapped, ha="center", va="center", fontsize=9.8, fontweight="bold", color="#0f172a")
            if idx < len(steps) - 1:
                ax.annotate("", xy=(5.0, y - 1.45), xytext=(5.0, y - 0.58), arrowprops=dict(arrowstyle="->", color="#2563eb", lw=1.8))

        fname = f"diagram_{item_id}_alur.png"
        caption = title or "Bagan Alur Prosedur Penelitian"
    else:
        xs = clean_nodes or ["Variabel Independen (X1)", "Variabel Independen (X2)"]
        fig_h = max(3.8, len(xs) * 1.15)
        fig, ax = plt.subplots(figsize=(7.8, fig_h))
        ax.set_xlim(0, 10)
        ax.set_ylim(0, len(xs) * 2 + 1)
        ax.axis("off")

        ax.text(5.0, len(xs) * 2 + 0.55, title or "Kerangka Berpikir Penelitian", ha="center", va="center", fontsize=12, fontweight="bold", color="#0f172a")
        mid_y = (len(xs) * 2) / 2.0

        # Kotak Variabel Y di kanan
        y_box = FancyBboxPatch((6.4, mid_y - 0.85), 3.1, 1.7, boxstyle="round,pad=0.12,rounding_size=0.18", facecolor="#ecfdf5", edgecolor="#047857", linewidth=1.6)
        ax.add_patch(y_box)
        ax.text(7.95, mid_y, "\n".join(textwrap.wrap(target_var, width=22)), ha="center", va="center", fontsize=10, fontweight="bold", color="#064e3b")

        # Kotak Variabel X di kiri + panah hipotesis ke Y
        for idx, xname in enumerate(xs):
            y = (len(xs) - 1 - idx) * 2 + 0.9
            x_box = FancyBboxPatch((0.5, y - 0.55), 3.6, 1.1, boxstyle="round,pad=0.12,rounding_size=0.18", facecolor="#eef2ff", edgecolor="#4338ca", linewidth=1.4)
            ax.add_patch(x_box)
            ax.text(2.3, y, "\n".join(textwrap.wrap(xname, width=26)), ha="center", va="center", fontsize=9.5, fontweight="bold", color="#1e1b4b")
            ax.annotate("", xy=(6.35, mid_y), xytext=(4.15, y), arrowprops=dict(arrowstyle="->", color="#4f46e5", lw=1.7))
            ax.text(5.25, (y + mid_y) / 2 + 0.18, f"H{idx+1}", ha="center", va="center", fontsize=8.5, fontweight="bold", color="#4338ca")

        fname = f"diagram_{item_id}_kerangka.png"
        caption = title or "Bagan Kerangka Berpikir Penelitian"

    fpath = os.path.join(output_dir, fname)
    fig.tight_layout()
    fig.savefig(fpath, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    url = f"/static/project_assets/{project_id}/{fname}"
    return {
        "title": caption,
        "diagram_type": dtype,
        "url": url,
        "file_path": fpath,
        "markdown": f"![{caption}]({url})\n*{caption}*",
    }
