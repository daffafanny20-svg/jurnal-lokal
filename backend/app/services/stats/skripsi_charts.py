"""
Generator Grafik Ilmiah 300 DPI Otomatis untuk Bab IV Skripsi (Opsi B)
Menggunakan matplotlib (Agg backend) + seaborn.
"""

import os
from typing import Any, Dict, List
import pandas as pd


def generate_skripsi_charts(
    df: pd.DataFrame,
    hyp: Dict[str, Any],
    output_dir: str,
    project_id: int,
    item_id: str,
) -> List[Dict[str, str]]:
    """
    Menghasilkan 1-2 grafik akademik 300 DPI yang paling relevan dengan uji statistik
    dan menyimpannya ke output_dir. Mengembalikan list dict {title, url, file_path, markdown}.
    """
    charts: List[Dict[str, str]] = []
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import seaborn as sns
    except Exception:
        return charts

    os.makedirs(output_dir, exist_ok=True)
    sns.set_theme(style="whitegrid", context="paper", font_scale=1.05)

    num_cols = list(df.select_dtypes(include="number").columns)
    ttype = (hyp.get("test_type") or "regression").lower()

    def _save_fig(fig, suffix: str, caption: str):
        fname = f"chart_{item_id}_{suffix}.png"
        fpath = os.path.join(output_dir, fname)
        fig.tight_layout()
        fig.savefig(fpath, dpi=300, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        url = f"/static/project_assets/{project_id}/{fname}"
        charts.append({
            "title": caption,
            "url": url,
            "file_path": fpath,
            "markdown": f"![{caption}]({url})\n*{caption}*",
        })

    # 0. Grafik Khusus Analisis Rasio Keuangan & Tren Time-Series (Jurnal & Skripsi Keuangan)
    if ttype == "financial_ratios":
        years = hyp.get("years") or []
        liq_r = hyp.get("liq_ratios") or []
        solv_r = hyp.get("solv_ratios") or []
        if years and (liq_r or solv_r):
            fig, ax = plt.subplots(figsize=(7.0, 4.0))
            x_idx = list(range(len(years)))
            if liq_r:
                y_liq = [v * 100.0 if v is not None else 0.0 for v in liq_r]
                ax.plot(x_idx, y_liq, marker="o", linewidth=2.2, color="#1d4ed8", label="Likuiditas (OCF / Liabilitas Lancar %)")
                for xi, yi in zip(x_idx, y_liq):
                    ax.annotate(f"{yi:.1f}%", (xi, yi), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8.5, fontweight="bold", color="#1e3a8a")
            if solv_r:
                y_solv = [v * 100.0 if v is not None else 0.0 for v in solv_r]
                ax.plot(x_idx, y_solv, marker="s", linewidth=2.2, color="#059669", label="Solvabilitas (OCF / Total Liabilitas %)")
                for xi, yi in zip(x_idx, y_solv):
                    ax.annotate(f"{yi:.1f}%", (xi, yi), textcoords="offset points", xytext=(0, -14), ha="center", fontsize=8.5, fontweight="bold", color="#065f46")
            ax.set_xticks(x_idx)
            ax.set_xticklabels(years)
            ax.set_ylabel("Rasio Cakupan Arus Kas (%)")
            ax.set_title(f"Tren Rasio Cakupan Arus Kas Operasi ({years[0]}–{years[-1]})", fontweight="bold", pad=12)
            ax.legend(frameon=True, fontsize=8.5, loc="best")
            _save_fig(fig, "ratio_trend", f"Grafik Tren Rasio Likuiditas & Solvabilitas Arus Kas ({years[0]}–{years[-1]})")

        ocf_v = hyp.get("ocf_vals") or []
        curr_v = hyp.get("curr_vals") or []
        tot_v = hyp.get("tot_vals") or []
        if years and ocf_v and (curr_v or tot_v):
            import numpy as np
            fig, ax = plt.subplots(figsize=(7.2, 4.2))
            x_pos = np.arange(len(years))
            series = [(hyp.get("ocf_col") or "Arus Kas Operasi", ocf_v, "#2563eb")]
            if curr_v:
                series.append((hyp.get("curr_liab_col") or "Liabilitas Lancar", curr_v, "#f59e0b"))
            if tot_v:
                series.append((hyp.get("tot_liab_col") or "Total Liabilitas", tot_v, "#dc2626"))
            w = 0.78 / len(series)
            for si, (lbl, vals, col) in enumerate(series):
                offset = (si - (len(series) - 1) / 2.0) * w
                ax.bar(x_pos + offset, vals, width=w, label=lbl, color=col, edgecolor="#1e293b", linewidth=0.5)
            ax.set_xticks(x_pos)
            ax.set_xticklabels(years)
            ax.set_ylabel("Nilai Keuangan")
            ax.set_title(f"Perbandingan Arus Kas Operasi & Kewajiban Keuangan ({years[0]}–{years[-1]})", fontweight="bold", pad=10)
            ax.legend(frameon=True, fontsize=8.5, loc="best")
            _save_fig(fig, "cashflow_bar", f"Grafik Perbandingan Arus Kas Operasi dan Liabilitas ({years[0]}–{years[-1]})")
        return charts

    # 1. Grafik khusus Regresi Berganda / Dampak Variabel (Beta / Sumbangan Efektif)
    if ttype in ("multiple_regression", "full_skripsi_suite", "regression"):
        x_cols = hyp.get("x_cols") or ([hyp.get("x")] if hyp.get("x") else [])
        y_col = hyp.get("y")
        se_map = hyp.get("effective_contributions_pct") or {}
        if len(x_cols) >= 2 and se_map:
            fig, ax = plt.subplots(figsize=(6.8, 3.8))
            labels = list(se_map.keys())
            vals = [float(se_map[k]) for k in labels]
            colors = ["#2563eb" if v >= 0 else "#dc2626" for v in vals]
            bars = ax.barh(labels, vals, color=colors, edgecolor="#1e293b", linewidth=0.6)
            ax.axvline(0, color="#64748b", linewidth=0.8)
            ax.set_xlabel("Sumbangan Efektif terhadap Y (%)")
            ax.set_title(f"Analisis Dampak Prediktor terhadap {y_col}", fontweight="bold", pad=10)
            for bar, v in zip(bars, vals):
                ax.text(v + (0.4 if v >= 0 else -0.4), bar.get_y() + bar.get_height() / 2, f"{v:.1f}%", va="center", ha="left" if v >= 0 else "right", fontsize=9)
            _save_fig(fig, "impact", f"Grafik Analisis Dampak (Sumbangan Efektif) terhadap {y_col}")
        elif len(x_cols) == 1 and y_col and x_cols[0] in df.columns and y_col in df.columns:
            sub = df[[x_cols[0], y_col]].dropna()
            if len(sub) >= 3:
                fig, ax = plt.subplots(figsize=(6.4, 4.0))
                sns.regplot(data=sub, x=x_cols[0], y=y_col, ax=ax, scatter_kws={"alpha": 0.75, "color": "#1e3a8a"}, line_kws={"color": "#dc2626", "linewidth": 2})
                r2 = hyp.get("r_square", 0.0)
                ax.set_title(f"Regresi Linear: {x_cols[0]} terhadap {y_col} (R² = {r2:.3f})", fontweight="bold", pad=10)
                _save_fig(fig, "regplot", f"Diagram Pencar dan Garis Regresi {x_cols[0]} terhadap {y_col}")

    # 2. Grafik Perbandingan Kelompok (t-test / Mann-Whitney / ANOVA)
    if ttype in ("ttest", "mann_whitney"):
        x_col, y_col = hyp.get("x"), hyp.get("y")
        if x_col in df.columns and y_col in df.columns:
            melted = df[[x_col, y_col]].dropna().melt(var_name="Variabel", value_name="Nilai")
            fig, ax = plt.subplots(figsize=(6.0, 4.0))
            sns.boxplot(data=melted, x="Variabel", y="Nilai", hue="Variabel", legend=False, ax=ax, palette=["#3b82f6", "#10b981"], width=0.5)
            sns.stripplot(data=melted, x="Variabel", y="Nilai", ax=ax, color="#0f172a", alpha=0.45, size=4)
            ax.set_title(f"Perbandingan Distribusi {x_col} vs {y_col}", fontweight="bold", pad=10)
            _save_fig(fig, "boxplot", f"Boxplot Perbandingan {x_col} dan {y_col}")
    elif ttype == "anova":
        gcol, y_col = hyp.get("group_col"), hyp.get("y")
        if gcol in df.columns and y_col in df.columns:
            sub = df[[gcol, y_col]].dropna()
            fig, ax = plt.subplots(figsize=(6.6, 4.0))
            sns.boxplot(data=sub, x=gcol, y=y_col, hue=gcol, legend=False, ax=ax, palette="Set2", width=0.55)
            ax.set_title(f"Sebaran {y_col} Berdasarkan {gcol} (ANOVA)", fontweight="bold", pad=10)
            _save_fig(fig, "anova", f"Boxplot Perbandingan {y_col} Antar Kelompok {gcol}")

    # 3. Heatmap Korelasi (jika >= 3 variabel numerik)
    if len(num_cols) >= 3 and ttype in ("correlation", "multiple_regression", "full_skripsi_suite", "regression"):
        cols_h = num_cols[:8]
        corr = df[cols_h].dropna().corr()
        if not corr.empty:
            fig, ax = plt.subplots(figsize=(6.4, 5.0))
            sns.heatmap(corr, annot=True, fmt=".2f", cmap="coolwarm", center=0, vmin=-1, vmax=1, square=True, linewidths=0.5, ax=ax)
            ax.set_title("Matriks Korelasi Antar Variabel Penelitian", fontweight="bold", pad=10)
            _save_fig(fig, "heatmap", "Heatmap Matriks Korelasi Antar Variabel Penelitian")

    return charts
