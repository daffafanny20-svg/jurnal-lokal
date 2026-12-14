"""
Skripsi Statistical Analysis Suite (Opsi A)
Menggunakan statsmodels & pingouin (+ scipy/pandas fallback) untuk menghasilkan
tabel statistik tingkat skripsi S1:
- Regresi Linear Berganda (OLS), Uji F simultan, Uji t parsial, Adjusted R2
- Uji Asumsi Klasik: Normalitas (Shapiro-Wilk), Multikolinearitas (VIF),
  Heteroskedastisitas (Breusch-Pagan), Autokorelasi (Durbin-Watson)
- Analisis Dampak (Standardized Beta, Effect Size Cohen's d / f2 / Eta-squared,
  Sumbangan Efektif & Relatif)
- Uji Validitas (Item-Total) & Reliabilitas Kuesioner (Cronbach's Alpha)
- One-Way ANOVA, Mann-Whitney U, Independent t-test, Matriks Korelasi
"""

from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from scipy import stats


def _interpret_cohen_d(d: float) -> str:
    ad = abs(d)
    if ad >= 0.8:
        return "Besar (Large)"
    if ad >= 0.5:
        return "Sedang (Medium)"
    if ad >= 0.2:
        return "Kecil (Small)"
    return "Sangat Kecil (Negligible)"


def _interpret_f2(f2: float) -> str:
    if f2 >= 0.35:
        return "Besar (Large)"
    if f2 >= 0.15:
        return "Sedang (Medium)"
    if f2 >= 0.02:
        return "Kecil (Small)"
    return "Sangat Kecil"


def _parse_x_cols(df: pd.DataFrame, x_col: Optional[str], y_col: str, num_cols: List[str]) -> List[str]:
    if x_col:
        parts = [c.strip() for c in str(x_col).split(",") if c.strip() and c.strip() in df.columns and c.strip() != y_col]
        valid = [c for c in parts if pd.api.types.is_numeric_dtype(df[c])]
        if valid:
            return valid
    return [c for c in num_cols if c != y_col][:6]


def _run_multiple_regression(
    df: pd.DataFrame,
    x_cols: List[str],
    y_col: str,
    alpha: float = 0.05,
) -> Dict[str, Any]:
    import statsmodels.api as sm
    from statsmodels.stats.outliers_influence import variance_inflation_factor
    from statsmodels.stats.diagnostic import het_breuschpagan
    from statsmodels.stats.stattools import durbin_watson

    sub = df[x_cols + [y_col]].dropna().astype(float)
    n = len(sub)
    if n < max(5, len(x_cols) + 2):
        return {
            "test_type": "multiple_regression",
            "decision": f"Jumlah data valid (N={n}) belum mencukupi untuk regresi berganda dengan {len(x_cols)} prediktor.",
            "table_md": "",
        }

    X_raw = sub[x_cols]
    y = sub[y_col]
    X = sm.add_constant(X_raw, has_constant="add")
    model = sm.OLS(y, X).fit()

    # Standardized Beta & Sumbangan Efektif (SE%)
    y_std = float(y.std(ddof=1)) or 1.0
    betas: Dict[str, float] = {}
    se_pct: Dict[str, float] = {}
    for col in x_cols:
        x_std = float(X_raw[col].std(ddof=1)) or 1.0
        beta = float(model.params[col]) * (x_std / y_std)
        r_xy = float(X_raw[col].corr(y)) if n > 2 else 0.0
        betas[col] = beta
        se_pct[col] = beta * r_xy * 100.0

    # VIF (Multikolinearitas)
    vifs: Dict[str, float] = {}
    if len(x_cols) >= 2:
        X_vals = X.values
        for idx, col in enumerate(x_cols, start=1):
            try:
                vifs[col] = float(variance_inflation_factor(X_vals, idx))
            except Exception:
                vifs[col] = 1.0
    else:
        vifs[x_cols[0]] = 1.0

    # Uji Asumsi Klasik
    resid = model.resid
    sw_stat, sw_p = stats.shapiro(resid[:5000]) if len(resid) >= 3 else (0.0, 1.0)
    try:
        bp_lm, bp_p, _, _ = het_breuschpagan(resid, X)
    except Exception:
        bp_lm, bp_p = 0.0, 1.0
    dw_val = float(durbin_watson(resid))
    max_vif = max(vifs.values()) if vifs else 1.0

    r_sq = float(model.rsquared)
    adj_r_sq = float(model.rsquared_adj)
    f_stat = float(model.fvalue) if model.fvalue is not None else 0.0
    f_p = float(model.f_pvalue) if model.f_pvalue is not None else 1.0
    f2_effect = r_sq / max(1.0 - r_sq, 1e-6)

    # Tabel 1: Ringkasan Model & Uji F Simultan
    summary_md = "\n".join([
        "##### Ringkasan Model & Uji F Simultan",
        "| N | R | R-Square | Adjusted R-Square | F-hitung | Sig. F (p-value) | Effect Size ($f^2$) | Durbin-Watson |",
        "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        f"| {n} | {np.sqrt(max(r_sq, 0.0)):.4f} | {r_sq:.4f} ({r_sq*100:.1f}%) | {adj_r_sq:.4f} ({adj_r_sq*100:.1f}%) | {f_stat:.3f} | {f_p:.4f} | {f2_effect:.3f} ({_interpret_f2(f2_effect)}) | {dw_val:.3f} |",
    ])

    # Tabel 2: Koefisien Parsial & Analisis Dampak
    coef_lines = [
        "##### Koefisien Regresi, Uji t Parsial & Analisis Dampak Variabel",
        "| Variabel | B (Unstd.) | Std. Error | Beta (Std.) | t-hitung | Sig. (p) | VIF | Sumbangan Efektif (%) | Status |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        f"| (Konstanta) | {float(model.params['const']):.4f} | {float(model.bse['const']):.4f} | - | {float(model.tvalues['const']):.3f} | {float(model.pvalues['const']):.4f} | - | - | Basis |",
    ]
    sig_vars = []
    for col in x_cols:
        pval = float(model.pvalues[col])
        is_sig = pval < alpha
        if is_sig:
            sig_vars.append(f"{col} (Beta={betas[col]:.3f}, SE={se_pct[col]:.1f}%, p={pval:.4f})")
        coef_lines.append(
            f"| {col} | {float(model.params[col]):.4f} | {float(model.bse[col]):.4f} | {betas[col]:.4f} | "
            f"{float(model.tvalues[col]):.3f} | {pval:.4f} | {vifs[col]:.3f} | {se_pct[col]:.2f}% | "
            f"{'Signifikan' if is_sig else 'Tidak Signifikan'} |"
        )
    coef_md = "\n".join(coef_lines)

    # Tabel 3: Uji Asumsi Klasik
    norm_ok = sw_p >= alpha
    vif_ok = max_vif < 10.0
    het_ok = bp_p >= alpha
    dw_ok = 1.5 <= dw_val <= 2.5
    classic_md = "\n".join([
        "##### Uji Asumsi Klasik",
        "| Uji Asumsi | Metode | Nilai Statistik | Sig. / Batas | Keterangan |",
        "| :--- | :--- | :---: | :---: | :--- |",
        f"| Normalitas Residual | Shapiro-Wilk | W = {sw_stat:.4f} | p = {sw_p:.4f} | {'Normal (Terpenuhi)' if norm_ok else 'Tidak Normal (Perlu Perhatian)'} |",
        f"| Multikolinearitas | Max VIF | {max_vif:.3f} | < 10,00 | {'Bebas Multikolinearitas' if vif_ok else 'Indikasi Multikolinearitas'} |",
        f"| Heteroskedastisitas | Breusch-Pagan | LM = {bp_lm:.4f} | p = {bp_p:.4f} | {'Homoskedastis (Terpenuhi)' if het_ok else 'Indikasi Heteroskedastisitas'} |",
        f"| Autokorelasi | Durbin-Watson | DW = {dw_val:.3f} | 1,50 – 2,50 | {'Bebas Autokorelasi' if dw_ok else 'Perlu Cek Autokorelasi'} |",
    ])

    eq_terms = " + ".join([f"({float(model.params[c]):.3f}*{c})" for c in x_cols])
    sim_txt = (
        f"Secara simultan (Uji F), variabel {', '.join(x_cols)} berpengaruh signifikan terhadap {y_col} "
        f"(F = {f_stat:.3f}, p = {f_p:.4f} < {alpha}) dengan daya jelas Adjusted R-Square = {adj_r_sq*100:.1f}% "
        f"(Effect Size f^2 = {f2_effect:.3f}, kategori {_interpret_f2(f2_effect)})."
        if f_p < alpha
        else f"Secara simultan (Uji F), variabel {', '.join(x_cols)} belum menunjukkan pengaruh signifikan terhadap {y_col} (F = {f_stat:.3f}, p = {f_p:.4f} >= {alpha})."
    )
    parsial_txt = (
        f" Secara parsial, faktor berdampak signifikan adalah: {'; '.join(sig_vars)}."
        if sig_vars
        else " Secara parsial, belum ada variabel prediktor yang signifikan pada alpha=0,05."
    )
    decision = f"{sim_txt}{parsial_txt} Persamaan: {y_col} = {float(model.params['const']):.3f} + {eq_terms}."

    return {
        "test_type": "multiple_regression",
        "x_cols": x_cols,
        "y": y_col,
        "n": n,
        "r_square": round(r_sq, 4),
        "adj_r_square": round(adj_r_sq, 4),
        "f_stat": round(f_stat, 4),
        "f_pvalue": round(f_p, 4),
        "effect_size_f2": round(f2_effect, 4),
        "betas": {k: round(v, 4) for k, v in betas.items()},
        "effective_contributions_pct": {k: round(v, 2) for k, v in se_pct.items()},
        "vifs": {k: round(v, 3) for k, v in vifs.items()},
        "classic_assumptions": {
            "normality_p": round(float(sw_p), 4),
            "max_vif": round(float(max_vif), 3),
            "breusch_pagan_p": round(float(bp_p), 4),
            "durbin_watson": round(float(dw_val), 3),
        },
        "decision": decision,
        "table_md": f"{summary_md}\n\n{coef_md}\n\n{classic_md}",
    }


def _run_reliability_validity(df: pd.DataFrame, cols: List[str]) -> Dict[str, Any]:
    import pingouin as pg

    sub = df[cols].dropna().astype(float)
    n = len(sub)
    if n < 3 or len(cols) < 2:
        return {
            "test_type": "reliability",
            "decision": "Minimal diperlukan 2 item numerik dan N>=3 untuk uji validitas & reliabilitas.",
            "table_md": "",
        }

    ca_val, ci = pg.cronbach_alpha(data=sub)
    total_score = sub.sum(axis=1)

    rows = [
        "##### Uji Validitas Item (Corrected Item-Total) & Reliabilitas Instrumen",
        "| Item / Indikator | N | r-hitung (Item-Total) | p-value | Status Validitas |",
        "| :--- | :---: | :---: | :---: | :--- |",
    ]
    valid_count = 0
    for c in cols:
        rest_total = total_score - sub[c]
        r_it, p_it = stats.pearsonr(sub[c], rest_total) if rest_total.std() > 0 and sub[c].std() > 0 else (0.0, 1.0)
        is_valid = (r_it >= 0.30) and (p_it < 0.05)
        if is_valid:
            valid_count += 1
        rows.append(
            f"| {c} | {n} | {r_it:.4f} | {p_it:.4f} | {'Valid' if is_valid else 'Perlu Tinjauan (r < 0,30)'} |"
        )

    rel_status = (
        "Sangat Reliabel" if ca_val >= 0.80
        else ("Reliabel (Diterima)" if ca_val >= 0.70
        else ("Cukup Reliabel" if ca_val >= 0.60 else "Kurang Reliabel (< 0,60)"))
    )
    rows.append("")
    rows.append(f"**Cronbach's Alpha:** `{ca_val:.4f}` (95% CI: [{ci[0]:.3f}, {ci[1]:.3f}]) — **{rel_status}** ({valid_count}/{len(cols)} item valid).")

    return {
        "test_type": "reliability",
        "n": n,
        "cronbach_alpha": round(float(ca_val), 4),
        "valid_items": valid_count,
        "total_items": len(cols),
        "decision": f"Instrumen memiliki Cronbach's Alpha = {ca_val:.4f} ({rel_status}) dengan {valid_count} dari {len(cols)} item memenuhi kriteria validitas (r >= 0,30, p < 0,05).",
        "table_md": "\n".join(rows),
    }


def _run_anova(df: pd.DataFrame, group_col: Optional[str], y_col: str, alpha: float = 0.05) -> Dict[str, Any]:
    import pingouin as pg

    # Pilih kolom kategori yang benar-benar mewakili kelompok (2..12 kategori, bukan kolom ID seperti Responden_ID)
    cat_cols = [
        c for c in df.columns
        if c != y_col
        and not pd.api.types.is_numeric_dtype(df[c])
        and 2 <= int(df[c].nunique(dropna=True)) <= 12
    ]
    gcol = None
    if group_col and group_col in df.columns and group_col != y_col:
        is_valid_group = (not pd.api.types.is_numeric_dtype(df[group_col])) or int(df[group_col].nunique(dropna=True)) <= 10
        if is_valid_group and 2 <= int(df[group_col].nunique(dropna=True)) <= 12:
            gcol = group_col
    if not gcol and cat_cols:
        gcol = cat_cols[0]
    if not gcol:
        return {
            "test_type": "anova",
            "decision": "Uji One-Way ANOVA memerlukan 1 kolom kategori/kelompok (mis. kelompok/kelas/wilayah) dan 1 kolom numerik.",
            "table_md": "",
        }
    sub = df[[gcol, y_col]].dropna()
    if sub[gcol].nunique() < 2 or len(sub) < 4:
        return {
            "test_type": "anova",
            "decision": f"Jumlah kelompok pada '{gcol}' tidak mencukupi untuk ANOVA.",
            "table_md": "",
        }

    aov = pg.anova(data=sub, dv=y_col, between=gcol, detailed=True)
    row = aov.iloc[0]
    f_val = float(row["F"])
    p_val = float(row["p_unc"] if "p_unc" in row.index else row["p-unc"])
    np2 = float(row["np2"])
    sig = p_val < alpha

    table_md = "\n".join([
        f"##### Hasil Uji One-Way ANOVA ({y_col} berdasarkan {gcol})",
        "| Sumber Variasi | df | F-hitung | p-value (Sig.) | Effect Size ($\\eta_p^2$) | Keputusan |",
        "| :--- | :---: | :---: | :---: | :---: | :--- |",
        f"| Antar Kelompok ({gcol}) | {int(row['DF'])} | {f_val:.4f} | {p_val:.4f} | {np2:.4f} | {'Signifikan (Ha Diterima)' if sig else 'Tidak Signifikan (H0 Diterima)'} |",
    ])
    decision = (
        f"Ha Diterima: Terdapat perbedaan signifikan {y_col} antar kelompok {gcol} (F = {f_val:.3f}, p = {p_val:.4f} < {alpha}, Eta-squared = {np2:.4f})."
        if sig
        else f"H0 Diterima: Tidak terdapat perbedaan signifikan {y_col} antar kelompok {gcol} (F = {f_val:.3f}, p = {p_val:.4f} >= {alpha})."
    )
    return {
        "test_type": "anova",
        "group_col": gcol,
        "y": y_col,
        "f_stat": round(f_val, 4),
        "p_value": round(p_val, 4),
        "eta_squared": round(np2, 4),
        "decision": decision,
        "table_md": table_md,
    }


def _run_ttest_or_mwu(df: pd.DataFrame, x: str, y: str, test_type: str, alpha: float = 0.05) -> Dict[str, Any]:
    import pingouin as pg

    pair = df[[x, y]].dropna().astype(float)
    n = len(pair)
    if n < 3:
        return {"test_type": test_type, "decision": f"Data valid (N={n}) terlalu sedikit.", "table_md": ""}
    xv, yv = pair[x], pair[y]

    if test_type == "mann_whitney":
        res = pg.mwu(xv, yv)
        u_col = "U_val" if "U_val" in res.columns else "U-val"
        p_col = "p_val" if "p_val" in res.columns else "p-val"
        u_val = float(res[u_col].iloc[0])
        p_val = float(res[p_col].iloc[0])
        rbc = float(res["RBC"].iloc[0])
        sig = p_val < alpha
        table_md = "\n".join([
            "| Uji Non-Parametrik | Variabel | N | U-Statistik | p-value (Sig.) | Rank-Biserial (Effect Size) | Keputusan |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :--- |",
            f"| Mann-Whitney U | {x} vs {y} | {n} | {u_val:.2f} | {p_val:.4f} | {rbc:.4f} | {'Signifikan (Ha Diterima)' if sig else 'Tidak Signifikan (H0 Diterima)'} |",
        ])
        decision = (
            f"Ha Diterima: Terdapat perbedaan distribusi signifikan antara {x} dan {y} (U = {u_val:.2f}, p = {p_val:.4f} < {alpha}, RBC = {rbc:.3f})."
            if sig
            else f"H0 Diterima: Tidak terdapat perbedaan signifikan antara {x} dan {y} (U = {u_val:.2f}, p = {p_val:.4f} >= {alpha})."
        )
        return {"test_type": "mann_whitney", "x": x, "y": y, "n": n, "u_stat": round(u_val, 4), "p_value": round(p_val, 4), "rbc": round(rbc, 4), "decision": decision, "table_md": table_md}

    res = pg.ttest(xv, yv, correction="auto")
    p_col = "p_val" if "p_val" in res.columns else "p-val"
    d_col = "cohen_d" if "cohen_d" in res.columns else "cohen-d"
    t_stat = float(res["T"].iloc[0])
    p_val = float(res[p_col].iloc[0])
    d_val = float(res[d_col].iloc[0])
    sig = p_val < alpha
    d_label = _interpret_cohen_d(d_val)
    table_md = "\n".join([
        "| Uji Statistik | Variabel | N | Mean | t-hitung | p-value (Sig.) | Cohen's d (Effect Size) | Keputusan |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
        f"| Independent t-test | {x} vs {y} | {n} | {xv.mean():.3f} vs {yv.mean():.3f} | {t_stat:.4f} | {p_val:.4f} | {d_val:.3f} ({d_label}) | {'Signifikan (Ha Diterima)' if sig else 'Tidak Signifikan (H0 Diterima)'} |",
    ])
    decision = (
        f"Ha Diterima: Terdapat perbedaan signifikan antara {x} dan {y} (t = {t_stat:.3f}, p = {p_val:.4f} < {alpha}, Cohen's d = {d_val:.3f} / dampak {d_label})."
        if sig
        else f"H0 Diterima: Tidak terdapat perbedaan signifikan antara {x} dan {y} (t = {t_stat:.3f}, p = {p_val:.4f} >= {alpha}, Cohen's d = {d_val:.3f})."
    )
    return {
        "test_type": "ttest",
        "x": x,
        "y": y,
        "n": n,
        "t_stat": round(t_stat, 4),
        "p_value": round(p_val, 4),
        "cohen_d": round(d_val, 4),
        "decision": decision,
        "table_md": table_md,
    }


def _run_correlation_matrix(df: pd.DataFrame, x: str, y: str, num_cols: List[str], alpha: float = 0.05) -> Dict[str, Any]:
    pair = df[[x, y]].dropna().astype(float)
    n = len(pair)
    if n < 3:
        return {"test_type": "correlation", "decision": f"Data valid (N={n}) terlalu sedikit.", "table_md": ""}
    r_val, p_val = stats.pearsonr(pair[x], pair[y])
    rho_val, rho_p = stats.spearmanr(pair[x], pair[y])
    sig = p_val < alpha
    direction = "positif" if r_val >= 0 else "negatif"

    lines = [
        "| Metode Korelasi | Variabel | N | Koefisien (r / rho) | p-value (Sig.) | Keputusan (alpha=0,05) |",
        "| :--- | :--- | :---: | :---: | :---: | :--- |",
        f"| Pearson | {x} -> {y} | {n} | {r_val:.4f} | {p_val:.4f} | {'Signifikan (Ha Diterima)' if sig else 'Tidak Signifikan'} |",
        f"| Spearman | {x} -> {y} | {n} | {rho_val:.4f} | {rho_p:.4f} | {'Signifikan (Ha Diterima)' if rho_p < alpha else 'Tidak Signifikan'} |",
    ]

    if len(num_cols) >= 3:
        cols_m = num_cols[:6]
        corr_df = df[cols_m].dropna().corr()
        lines.append("")
        lines.append("##### Matriks Korelasi Pearson Antar Variabel")
        lines.append("| Variabel | " + " | ".join(cols_m) + " |")
        lines.append("| :--- | " + " | ".join([":---:" for _ in cols_m]) + " |")
        for r_col in cols_m:
            vals = [f"{corr_df.loc[r_col, c_col]:.3f}" for c_col in cols_m]
            lines.append(f"| {r_col} | " + " | ".join(vals) + " |")

    decision = (
        f"Ha Diterima: Terdapat hubungan {direction} yang signifikan antara {x} dan {y} (r = {r_val:.4f}, p = {p_val:.4f} < {alpha})."
        if sig
        else f"H0 Diterima: Tidak terdapat hubungan signifikan antara {x} dan {y} (r = {r_val:.4f}, p = {p_val:.4f} >= {alpha})."
    )
    return {
        "test_type": "correlation",
        "x": x,
        "y": y,
        "n": n,
        "r": round(float(r_val), 4),
        "p_value": round(float(p_val), 4),
        "decision": decision,
        "table_md": "\n".join(lines),
    }


def _run_financial_ratio_timeseries(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Analisis Rasio Keuangan & Tren Time-Series (khusus Jurnal & Skripsi Keuangan Emiten, mis. 2020-2024).
    Otomatis mendeteksi kolom Tahun/Periode, Arus Kas Operasi (OCF), Liabilitas Lancar, & Total Liabilitas
    (atau fallback generik ke kolom numerik time-series apa pun).
    """
    cols = list(df.columns)
    year_col = next(
        (c for c in cols if any(k in str(c).lower() for k in ("tahun", "year", "periode", "period"))),
        cols[0],
    )
    work = df.dropna(subset=[year_col]).copy()
    if len(work) < 2:
        return {
            "test_type": "financial_ratios",
            "decision": "Minimal diperlukan 2 periode tahun untuk analisis rasio keuangan & tren time-series.",
            "table_md": "",
        }

    num_cols = [c for c in work.select_dtypes(include="number").columns if c != year_col]
    if not num_cols:
        return {
            "test_type": "financial_ratios",
            "decision": "Tidak ditemukan kolom angka keuangan untuk dihitung rasionya.",
            "table_md": "",
        }

    def _find_col(keywords):
        for c in num_cols:
            cl = str(c).lower()
            if any(k in cl for k in keywords):
                return c
        return None

    ocf_col = _find_col(("arus_kas_operasi", "arus kas operasi", "ocf", "operating_cash", "kas_operasi", "cfo")) or num_cols[0]
    curr_liab_col = _find_col(("liabilitas_lancar", "liabilitas lancar", "kewajiban_lancar", "utang_lancar", "current_liab", "jangka_pendek"))
    tot_liab_col = _find_col(("total_liabilitas", "total liabilitas", "total_kewajiban", "total_utang", "total_debt", "total_liab"))

    # Fallback jika nama kolom keuangan berbeda
    others = [c for c in num_cols if c != ocf_col]
    if not curr_liab_col and len(others) >= 1:
        curr_liab_col = others[0]
    if not tot_liab_col and len(others) >= 2:
        tot_liab_col = next((c for c in others if c != curr_liab_col), None)

    years = [str(v).replace(".0", "").strip() for v in work[year_col].tolist()]
    ocf_vals = work[ocf_col].astype(float).tolist()
    curr_vals = work[curr_liab_col].astype(float).tolist() if curr_liab_col else []
    tot_vals = work[tot_liab_col].astype(float).tolist() if tot_liab_col else []

    liq_ratios = [round(o / c, 4) if (curr_vals and c != 0) else None for o, c in zip(ocf_vals, curr_vals)] if curr_vals else []
    solv_ratios = [round(o / t, 4) if (tot_vals and t != 0) else None for o, t in zip(ocf_vals, tot_vals)] if tot_vals else []

    def _pretty_col(name: Optional[str]) -> str:
        return re.sub(r"\s+", " ", str(name or "").replace("_", " ")).strip()

    ocf_lbl = _pretty_col(ocf_col)
    curr_lbl = _pretty_col(curr_liab_col) if curr_liab_col else ""
    tot_lbl = _pretty_col(tot_liab_col) if tot_liab_col else ""

    def _health_liq(v: Optional[float]) -> str:
        if v is None:
            return "-"
        if v >= 1.0:
            return "Sangat Sehat (>=1,00x)"
        if v >= 0.50:
            return "Memadai (0,50x-0,99x)"
        if v >= 0.25:
            return "Kurang Memadai / Tertekan (<0,50x)"
        return "Rentan (<0,25x)"

    # Tabel 1: Ikhtisar Nominal & Rasio Cakupan Arus Kas
    t1_hdr = ["Tahun", ocf_lbl]
    if curr_liab_col:
        t1_hdr.append(curr_lbl)
    if tot_liab_col:
        t1_hdr.append(tot_lbl)
    if liq_ratios:
        t1_hdr.append("Rasio Likuiditas (OCF/LL)")
    if solv_ratios:
        t1_hdr.append("Rasio Solvabilitas (OCF/TL)")
    if liq_ratios:
        t1_hdr.append("Status Likuiditas")

    t1_lines = [
        "#### Tabel 1. Analisis Rasio Cakupan Arus Kas Operasi terhadap Kewajiban Keuangan",
        "| " + " | ".join(t1_hdr) + " |",
        "| " + " | ".join([":---:"] * len(t1_hdr)) + " |",
    ]
    for i, yr in enumerate(years):
        row = [yr, f"{ocf_vals[i]:,.2f}"]
        if curr_liab_col:
            row.append(f"{curr_vals[i]:,.2f}")
        if tot_liab_col:
            row.append(f"{tot_vals[i]:,.2f}")
        if liq_ratios:
            lv = liq_ratios[i]
            row.append(f"{lv:.4f}x ({lv*100:.1f}%)" if lv is not None else "-")
        if solv_ratios:
            sv = solv_ratios[i]
            row.append(f"{sv:.4f}x ({sv*100:.1f}%)" if sv is not None else "-")
        if liq_ratios:
            row.append(_health_liq(liq_ratios[i]))
        t1_lines.append("| " + " | ".join(row) + " |")

    valid_liq = [v for v in liq_ratios if v is not None]
    valid_solv = [v for v in solv_ratios if v is not None]
    avg_liq = float(np.mean(valid_liq)) if valid_liq else 0.0
    avg_solv = float(np.mean(valid_solv)) if valid_solv else 0.0
    avg_row = ["**Rata-rata**", f"**{np.mean(ocf_vals):,.2f}**"]
    if curr_liab_col:
        avg_row.append(f"**{np.mean(curr_vals):,.2f}**")
    if tot_liab_col:
        avg_row.append(f"**{np.mean(tot_vals):,.2f}**")
    if liq_ratios:
        avg_row.append(f"**{avg_liq:.4f}x ({avg_liq*100:.1f}%)**")
    if solv_ratios:
        avg_row.append(f"**{avg_solv:.4f}x ({avg_solv*100:.1f}%)**")
    if liq_ratios:
        avg_row.append(f"**{_health_liq(avg_liq)}**")
    t1_lines.append("| " + " | ".join(avg_row) + " |")

    # Tabel 2: Pertumbuhan Tahunan (YoY %) & Fluktuasi
    def _yoy(arr: List[float], idx: int) -> str:
        if idx == 0 or arr[idx - 1] == 0:
            return "Basis"
        pct = ((arr[idx] - arr[idx - 1]) / abs(arr[idx - 1])) * 100.0
        return f"{pct:+.2f}%"

    t2_lines = [
        "#### Tabel 2. Tren Pertumbuhan Tahunan (YoY %) dan Fluktuasi",
        f"| Tahun | YoY {ocf_lbl} | " + (f"YoY {curr_lbl} | " if curr_liab_col else "") + (f"YoY {tot_lbl} | " if tot_liab_col else "") + "Arah Fluktuasi Rasio Likuiditas |",
        "| :---: | :---: | " + (":---: | " if curr_liab_col else "") + (":---: | " if tot_liab_col else "") + ":--- |",
    ]
    for i, yr in enumerate(years):
        if i == 0 or not liq_ratios or liq_ratios[i] is None or liq_ratios[i - 1] is None:
            fluk = "Tahun Basis"
        else:
            diff = (liq_ratios[i] - liq_ratios[i - 1]) * 100.0
            fluk = f"Naik ({diff:+.1f} poin %)" if diff > 0.05 else (f"Turun ({diff:+.1f} poin %)" if diff < -0.05 else "Stabil")
        r_str = f"| {yr} | {_yoy(ocf_vals, i)} | "
        if curr_liab_col:
            r_str += f"{_yoy(curr_vals, i)} | "
        if tot_liab_col:
            r_str += f"{_yoy(tot_vals, i)} | "
        r_str += f"{fluk} |"
        t2_lines.append(r_str)

    peak_liq_yr = years[int(np.argmax(valid_liq))] if valid_liq else years[0]
    low_liq_yr = years[int(np.argmin(valid_liq))] if valid_liq else years[0]
    decision = (
        f"Selama periode {years[0]}–{years[-1]}, rata-rata Rasio Likuiditas Arus Kas Operasi ({ocf_col}/{curr_liab_col}) "
        f"mencapai {avg_liq:.4f}x ({avg_liq*100:.1f}%, kategori {_health_liq(avg_liq)}), tertinggi pada tahun {peak_liq_yr} ({max(valid_liq):.4f}x) "
        f"dan terendah pada tahun {low_liq_yr} ({min(valid_liq):.4f}x). "
        + (
            f"Sementara itu, rata-rata Rasio Solvabilitas Arus Kas terhadap Total Liabilitas ({ocf_col}/{tot_liab_col}) sebesar {avg_solv:.4f}x ({avg_solv*100:.1f}%)."
            if valid_solv
            else ""
        )
    )

    return {
        "test_type": "financial_ratios",
        "year_col": year_col,
        "years": years,
        "ocf_col": ocf_col,
        "curr_liab_col": curr_liab_col,
        "tot_liab_col": tot_liab_col,
        "ocf_vals": ocf_vals,
        "curr_vals": curr_vals,
        "tot_vals": tot_vals,
        "liq_ratios": liq_ratios,
        "solv_ratios": solv_ratios,
        "avg_liq": round(avg_liq, 4),
        "avg_solv": round(avg_solv, 4),
        "decision": decision,
        "table_md": "\n".join(t1_lines) + "\n\n" + "\n".join(t2_lines),
    }


def run_skripsi_statistical_analysis(
    df: pd.DataFrame,
    test_type: str = "regression",
    x_col: Optional[str] = None,
    y_col: Optional[str] = None,
    alpha: float = 0.05,
) -> Dict[str, Any]:
    """Entry point utama analisis statistik skripsi & jurnal dengan fallback aman."""
    num_cols = list(df.select_dtypes(include="number").columns)
    ttype = (test_type or "regression").lower().strip()

    if ttype == "financial_ratios":
        return _run_financial_ratio_timeseries(df)

    if ttype == "anova":
        target_y = y_col if (y_col and y_col in num_cols) else (num_cols[-1] if num_cols else "")
        if not target_y:
            return {"test_type": "anova", "decision": "Tidak ada kolom numerik untuk variabel dependen.", "table_md": ""}
        return _run_anova(df, x_col, target_y, alpha=alpha)

    if len(num_cols) < 2:
        return {
            "test_type": ttype,
            "summary": "Minimal diperlukan 2 kolom numerik untuk menjalankan uji hipotesis otomatis.",
            "table_md": "",
            "decision": "Belum diuji (kolom numerik < 2)",
        }

    if ttype == "reliability":
        rel_cols = _parse_x_cols(df, x_col, "", num_cols) if x_col else num_cols[:12]
        return _run_reliability_validity(df, rel_cols)

    # Tentukan Y dan X default
    y = y_col if (y_col and y_col in num_cols) else num_cols[-1]
    x_list = _parse_x_cols(df, x_col, y, num_cols)
    x_primary = x_list[0] if x_list else next((c for c in num_cols if c != y), num_cols[0])

    if ttype in ("ttest", "mann_whitney"):
        return _run_ttest_or_mwu(df, x_primary, y, ttype, alpha=alpha)

    if ttype == "correlation":
        return _run_correlation_matrix(df, x_primary, y, num_cols, alpha=alpha)

    if ttype in ("multiple_regression", "full_skripsi_suite") or (ttype == "regression" and len(x_list) >= 2 and x_col and "," in str(x_col)):
        reg_res = _run_multiple_regression(df, x_list, y, alpha=alpha)
        if ttype == "full_skripsi_suite" and len(num_cols) >= 3:
            corr_res = _run_correlation_matrix(df, x_primary, y, num_cols, alpha=alpha)
            reg_res["test_type"] = "full_skripsi_suite"
            reg_res["table_md"] = f"{reg_res.get('table_md', '')}\n\n{corr_res.get('table_md', '')}"
        return reg_res

    # Default: Regresi Linear (single X -> Y) juga memakai statsmodels OLS + Asumsi Klasik!
    return _run_multiple_regression(df, [x_primary], y, alpha=alpha)
