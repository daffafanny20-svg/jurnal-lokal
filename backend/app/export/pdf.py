import os
import pathlib
import shutil
import subprocess
import tempfile


def convert_to_pdf(docx_path: str, output_dir: str) -> str:
    abs_docx = os.path.abspath(docx_path)
    abs_out_dir = os.path.abspath(output_dir)
    os.makedirs(abs_out_dir, exist_ok=True)

    pdf_filename = os.path.splitext(os.path.basename(abs_docx))[0] + ".pdf"
    abs_pdf = os.path.join(abs_out_dir, pdf_filename)

    if os.path.exists(abs_pdf):
        os.remove(abs_pdf)

    # 1. Coba Microsoft Word di Windows via PowerShell COM Automation
    if os.name == "nt":
        ps_script = (
            "$word = New-Object -ComObject Word.Application; "
            "$word.Visible = $false; "
            f"$doc = $word.Documents.Open('{abs_docx.replace(chr(39), chr(39)*2)}'); "
            f"$doc.SaveAs([ref]'{abs_pdf.replace(chr(39), chr(39)*2)}', [ref]17); "
            "$doc.Close([ref]$false); "
            "$word.Quit();"
        )
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if res.returncode == 0 and os.path.exists(abs_pdf):
            return abs_pdf

    # 2. Fallback ke LibreOffice (soffice) dengan profil terisolasi agar aman untuk concurrent request di Linux
    soffice_bin = shutil.which("soffice") or r"C:\Program Files\LibreOffice\program\soffice.exe"
    if os.path.exists(soffice_bin) or shutil.which("soffice"):
        with tempfile.TemporaryDirectory(prefix="lo_prof_") as profile_dir:
            profile_uri = pathlib.Path(profile_dir).resolve().as_uri()
            subprocess.run(
                [
                    soffice_bin,
                    "--headless",
                    "--nologo",
                    "--nofirststartwizard",
                    "--norestore",
                    f"-env:UserInstallation={profile_uri}",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    abs_out_dir,
                    abs_docx,
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=120,
            )
        if os.path.exists(abs_pdf):
            return abs_pdf

    raise RuntimeError(
        "Konversi PDF gagal: Microsoft Word tidak merespons dan LibreOffice tidak ditemukan. "
        "Gunakan tombol Download Word (.docx) terlebih dahulu."
    )