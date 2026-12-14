export function renderProjectForm() {
    return `
        <div class="card" id="existing-projects-card" style="display: none; margin-bottom: 1.5rem; border-left: 4px solid #059669;">
            <h3 style="margin-top: 0;">Lanjutkan Proyek Jurnal Tersimpan</h3>
            <p style="font-size: 13px; color: #475569; margin-top: -4px;">
                Pilih proyek jurnal yang sudah ada di database lokal Anda:
            </p>
            <div style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap;">
                <select id="existing-project-select" style="flex: 1; min-width: 240px; margin: 0;"></select>
                <button type="button" id="btn-open-existing-search" style="width: auto; background: #0284c7; color: #fff; margin: 0; padding: 10px 14px;">1. Cari Sumber</button>
                <button type="button" id="btn-open-existing-outline" style="width: auto; background: #4f46e5; color: #fff; margin: 0; padding: 10px 14px;">2. Kerangka &amp; Tulis</button>
            </div>
        </div>

        <div class="card">
            <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; margin-bottom:10px;">
                <h2 style="margin:0;">1. Buat Artikel Jurnal Baru dari 0</h2>
                <span style="font-size:11px; font-weight:700; padding:3px 10px; border-radius:999px; background:#ecfdf5; color:#047857; border:1px solid #a7f3d0;">FORMAT IMRaD &bull; LOKAL</span>
            </div>
            <form id="project-form">
                <input type="text" id="title" placeholder="Judul Artikel Jurnal" required>
                <input type="text" id="theme" placeholder="Tema / Fokus Kajian Jurnal" required>
                <select id="doc_type" style="display: none;">
                    <option value="jurnal" selected>Jurnal</option>
                </select>

                <div style="margin: 12px 0; padding: 12px; border: 1px solid #99f6e4; border-radius: 6px; background: #f0fdfa;">
                    <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 8px;">
                        <div>
                            <strong style="color: #4f46e5; font-size: 14px;">Identitas Penulis Jurnal (Auto-Fill)</strong>
                            <div style="font-size: 12px; color: #475569;">
                                Tersimpan di browser lokal Anda untuk pengisian otomatis proyek jurnal berikutnya.
                            </div>
                        </div>
                        <button type="button" id="btn-init-save-profile" style="width: auto; margin: 0; padding: 5px 10px; background: #4f46e5; color: #fff; font-size: 12px;">
                            Simpan Profil Auto-Fill
                        </button>
                    </div>

                    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px;">
                        <div>
                            <label style="font-size: 12px; font-weight: bold;">Nama Penulis Utama:</label>
                            <input type="text" id="init-author-name" list="init-authors-list" value="" placeholder="Nama lengkap penulis" style="margin: 4px 0 0 0; background: #fff;">
                            <datalist id="init-authors-list"></datalist>
                        </div>
                        <div>
                            <label style="font-size: 12px; font-weight: bold;">NIM / ID Penulis (Opsional):</label>
                            <input type="text" id="init-student-id" list="init-nims-list" value="" placeholder="NIM / NIDN / ORCID" style="margin: 4px 0 0 0; background: #fff;">
                            <datalist id="init-nims-list"></datalist>
                        </div>
                    </div>
                </div>

                <div style="margin: 12px 0; padding: 12px; border: 1px solid #cbd5e1; border-radius: 6px; background: #f8fafc;">
                    <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; font-weight: 600; color: #334155; margin: 0;">
                        <input type="checkbox" id="toggle-custom-rq" style="width: auto; margin: 0;">
                        Isi Rumusan Masalah Sendiri (Opsional - Maksimal 5 Poin)
                    </label>
                    <p style="font-size: 12px; color: #64748b; margin: 4px 0 0 0;">
                        Centang jika ingin menentukan rumusan masalah sendiri (1&ndash;5 poin). Jika dikosongkan, AI akan merumuskannya otomatis berdasarkan sumber yang dipilih.
                    </p>
                    <div id="custom-rq-fields" style="display: none; margin-top: 10px; flex-direction: column; gap: 8px;">
                        <input type="text" class="custom-rq-input" placeholder="Rumusan Masalah 1 (opsional)" style="margin: 0;">
                        <input type="text" class="custom-rq-input" placeholder="Rumusan Masalah 2 (opsional)" style="margin: 0;">
                        <input type="text" class="custom-rq-input" placeholder="Rumusan Masalah 3 (opsional)" style="margin: 0;">
                        <input type="text" class="custom-rq-input" placeholder="Rumusan Masalah 4 (opsional)" style="margin: 0;">
                        <input type="text" class="custom-rq-input" placeholder="Rumusan Masalah 5 (opsional)" style="margin: 0;">
                    </div>
                </div>

                <div id="custom-template-upload-box" style="margin: 12px 0; padding: 12px; border: 1px dashed #a5b4fc; border-radius: 6px; background: #eef2ff;">
                    <label style="display:block; font-size: 12.5px; font-weight: 700; color: #312e81; margin-bottom: 4px;">
                        Upload Template / Pedoman Jurnal (.docx) <span style="background:#059669; color:#fff; font-size:10px; padding:2px 7px; border-radius:999px; margin-left:4px;">OTOMATIS &bull; LOKAL</span>
                    </label>
                    <p style="font-size: 11.5px; color: #475569; margin: 0 0 8px 0;">
                        Opsional: Unggah template jurnal tujuan (.docx). Sistem otomatis membaca ukuran kertas, margin, font, spasi, serta menganalisis pola penomoran &amp; gaya sitasi memakai API Anda.
                    </p>
                    <input type="file" id="init-custom-template-file" accept=".docx" style="margin: 0; background: #fff; padding: 6px; width: 100%; box-sizing: border-box;">
                </div>

                <button type="submit" id="btn-save-project" class="btn-primary" style="background:#4f46e5;">Simpan Jurnal &amp; Lanjut ke Pencarian Sumber &rarr;</button>
            </form>
        </div>
    `;
}
