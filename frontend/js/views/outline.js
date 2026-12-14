export function renderOutlineUI(projectId) {
    return `
        <div class="card" id="project-meta-card" style="margin-bottom: 1.5rem; border-left: 4px solid #4f46e5;">
            <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
                <div>
                    <h3 id="outline-meta-heading" style="margin: 0; color: #4f46e5;">Identitas, Judul &amp; Tema Proyek</h3>
                    <p id="outline-meta-title-preview" style="color: #475569; font-size: 13px; margin: 4px 0 0 0; font-weight: 600;">
                        Memuat informasi proyek...
                    </p>
                </div>
                <button type="button" id="toggle-outline-meta" style="width: auto; padding: 6px 12px; font-size: 13px; background: #4f46e5; margin: 0;">
                    Edit Judul &amp; Identitas
                </button>
            </div>
            <div id="outline-meta-panel" style="display: none; margin-top: 14px; border-top: 1px solid #e2e8f0; padding-top: 12px;">
                <div style="display: flex; flex-direction: column; gap: 10px;">
                    <div>
                        <label id="meta-label-title" style="font-size: 12px; font-weight: 700; color: #334155;">Judul Karya Ilmiah:</label>
                        <input type="text" id="meta-edit-title" placeholder="Judul lengkap karya ilmiah" style="margin: 4px 0 0 0; background: #fff;">
                    </div>
                    <div>
                        <label style="font-size: 12px; font-weight: 700; color: #334155;">Tema / Fokus Kajian:</label>
                        <input type="text" id="meta-edit-theme" placeholder="Tema atau ruang lingkup utama" style="margin: 4px 0 0 0; background: #fff;">
                    </div>

                    <!-- Khusus Makalah & Skripsi (Identitas Sampul) -->
                    <div id="meta-cover-fields-grid" style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 10px;">
                        <div>
                            <label style="font-size: 12px; font-weight: 700;">Nama Penulis:</label>
                            <input type="text" id="meta-edit-author" style="margin: 4px 0 0 0; background: #fff;">
                        </div>
                        <div>
                            <label style="font-size: 12px; font-weight: 700;">NIM:</label>
                            <input type="text" id="meta-edit-nim" style="margin: 4px 0 0 0; background: #fff;">
                        </div>
                        <div id="meta-wrap-course">
                            <label style="font-size: 12px; font-weight: 700;">Mata Kuliah:</label>
                            <input type="text" id="meta-edit-course" placeholder="Contoh: Hukum Pajak" style="margin: 4px 0 0 0; background: #fff;">
                        </div>
                        <div id="meta-wrap-adv1">
                            <label id="meta-label-adv1" style="font-size: 12px; font-weight: 700;">Dosen Pembimbing 1:</label>
                            <input type="text" id="meta-edit-adv1" style="margin: 4px 0 0 0; background: #fff;">
                        </div>
                        <div id="meta-wrap-adv2">
                            <label style="font-size: 12px; font-weight: 700;">Dosen Pembimbing 2 (Opsional):</label>
                            <input type="text" id="meta-edit-adv2" style="margin: 4px 0 0 0; background: #fff;">
                        </div>
                        <div>
                            <label style="font-size: 12px; font-weight: 700;">Program Studi:</label>
                            <input type="text" id="meta-edit-prodi" style="margin: 4px 0 0 0; background: #fff;">
                        </div>
                        <div>
                            <label style="font-size: 12px; font-weight: 700;">Fakultas:</label>
                            <input type="text" id="meta-edit-fakultas" style="margin: 4px 0 0 0; background: #fff;">
                        </div>
                        <div>
                            <label style="font-size: 12px; font-weight: 700;">Universitas / Institusi:</label>
                            <input type="text" id="meta-edit-univ" style="margin: 4px 0 0 0; background: #fff;">
                        </div>
                        <div>
                            <label style="font-size: 12px; font-weight: 700;">Kota:</label>
                            <input type="text" id="meta-edit-city" style="margin: 4px 0 0 0; background: #fff;">
                        </div>
                        <div>
                            <label style="font-size: 12px; font-weight: 700;">Bulan &amp; Tahun:</label>
                            <input type="text" id="meta-edit-monthyear" placeholder="Contoh: Desember 2026" style="margin: 4px 0 0 0; background: #fff;">
                        </div>
                    </div>

                    <!-- Khusus Artikel Jurnal Ilmiah (Daftar Penulis Jurnal) -->
                    <div id="meta-journal-authors-box" style="display: none; padding: 12px; background: #f0fdfa; border: 1px solid #99f6e4; border-radius: 6px;">
                        <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; flex-wrap: wrap;">
                            <strong style="font-size: 13px; color: #4f46e5;">Daftar Penulis Artikel Jurnal (Nama, Afiliasi &amp; Email)</strong>
                            <button type="button" id="btn-meta-add-jauthor" style="width: auto; margin: 0; padding: 5px 10px; font-size: 12px; background: #4f46e5; color: #fff;">
                                + Tambah Penulis
                            </button>
                        </div>
                        <div id="meta-journal-authors-list" style="display: flex; flex-direction: column; gap: 8px;"></div>
                    </div>
                </div>

                <div style="margin-top: 12px; display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                    <button type="button" id="btn-save-outline-meta" style="width: auto; margin: 0; padding: 8px 16px; background: #4f46e5; font-size: 13px;">
                        Simpan Perubahan
                    </button>
                    <span id="outline-meta-status" style="font-size: 12.5px; color: #047857; font-weight: 600;"></span>
                </div>
            </div>
        </div>

        <div class="card" style="margin-bottom: 1.5rem; border-left: 4px solid #4f46e5;">
            <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
                <div>
                    <h3 style="margin: 0;">Rumusan Masalah Proyek (Opsional)</h3>
                    <p style="color: #475569; font-size: 13px; margin: 4px 0 0 0;">
                        Isi hingga 5 poin rumusan masalah sendiri atau kosongkan agar AI menyusunnya otomatis dari sumber referensi terpilih.
                    </p>
                </div>
                <button type="button" id="toggle-outline-rq" style="width: auto; padding: 6px 12px; font-size: 13px; background: #475569; margin: 0;">
                    Tampilkan / Ubah 5 Kolom Rumusan Masalah
                </button>
            </div>
            <div id="outline-rq-panel" style="display: none; margin-top: 12px;">
                <div style="display: flex; flex-direction: column; gap: 8px;">
                    <input type="text" class="outline-rq-input" placeholder="Rumusan Masalah 1 (kosongkan jika otomatis)" style="margin: 0;">
                    <input type="text" class="outline-rq-input" placeholder="Rumusan Masalah 2 (opsional)" style="margin: 0;">
                    <input type="text" class="outline-rq-input" placeholder="Rumusan Masalah 3 (opsional)" style="margin: 0;">
                    <input type="text" class="outline-rq-input" placeholder="Rumusan Masalah 4 (opsional)" style="margin: 0;">
                    <input type="text" class="outline-rq-input" placeholder="Rumusan Masalah 5 (opsional)" style="margin: 0;">
                </div>
                <button type="button" id="save-outline-rq" style="margin-top: 10px; width: auto; padding: 8px 16px; background: #4f46e5; font-size: 13px;">
                    Simpan Rumusan Masalah
                </button>
            </div>
        </div>

        <div class="card" id="research-inputs-card" style="margin-bottom: 1.5rem; border-left: 4px solid #4f46e5;">
            <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
                <div>
                    <h3 style="margin: 0; color: #4c1d95;">Data Penelitian, Transkrip Wawancara &amp; Gambar Lampiran</h3>
                    <p style="color: #475569; font-size: 13px; margin: 4px 0 0 0;">
                        Unggah Excel/CSV (olah tabel &amp; uji hipotesis), Audio wawancara (transkrip otomatis ala noScribe), atau Gambar lampiran. Seluruh hasil otomatis dibaca AI saat menulis <strong>Bab IV</strong>.
                    </p>
                </div>
                <button type="button" id="toggle-ri-panel" style="width: auto; padding: 6px 12px; font-size: 13px; background: #4f46e5; margin: 0;">
                    Buka Panel Data &amp; Lampiran
                </button>
            </div>

            <div id="ri-panel-body" style="display: none; margin-top: 14px; border-top: 1px solid #e2e8f0; padding-top: 14px;">
                <div style="display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px;">
                    <button type="button" class="ri-tab-btn active" data-ri-tab="data" style="width:auto; margin:0; padding:7px 13px; font-size:12.5px; background:#4f46e5; color:#fff;">1. Olah Data &amp; Uji Hipotesis (Excel/CSV)</button>
                    <button type="button" class="ri-tab-btn" data-ri-tab="audio" style="width:auto; margin:0; padding:7px 13px; font-size:12.5px; background:#e2e8f0; color:#475569;">2. Transkrip Audio Wawancara</button>
                    <button type="button" class="ri-tab-btn" data-ri-tab="image" style="width:auto; margin:0; padding:7px 13px; font-size:12.5px; background:#e2e8f0; color:#475569;">3. Gambar Lampiran</button>
                    <button type="button" class="ri-tab-btn" data-ri-tab="diagram" style="width:auto; margin:0; padding:7px 13px; font-size:12.5px; background:#e2e8f0; color:#475569;">4. Bagan Akademik (Kerangka &amp; Alur)</button>
                </div>

                <!-- Tab 1: Data Excel/CSV -->
                <div id="ri-tab-data" class="ri-tab-pane" style="background:#f8fafc; padding:12px; border:1px solid #e2e8f0; border-radius:8px;">
                    <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(190px, 1fr)); gap:10px; align-items:end;">
                        <div>
                            <label style="font-size:12px; font-weight:700;">File Data (.xlsx / .csv):</label>
                            <input type="file" id="ri-data-file" accept=".csv,.xlsx,.xls" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700;">Jenis Uji Statistik Skripsi:</label>
                            <select id="ri-data-test" style="margin:4px 0 0 0; background:#fff;">
                                <option value="financial_ratios">Analisis Rasio Keuangan &amp; Tren Time-Series (Arus Kas / Liabilitas)</option>
                                <option value="full_skripsi_suite">Paket Lengkap Skripsi (OLS Berganda + Asumsi Klasik + Korelasi + Grafik)</option>
                                <option value="multiple_regression">Regresi Linear Berganda (Multi-X -&gt; Y + Asumsi Klasik &amp; Dampak)</option>
                                <option value="regression">Regresi Linear Sederhana (X -&gt; Y + Asumsi Klasik)</option>
                                <option value="reliability">Validitas &amp; Reliabilitas Kuesioner (Cronbach's Alpha)</option>
                                <option value="correlation">Korelasi &amp; Matriks Korelasi (Pearson &amp; Spearman)</option>
                                <option value="ttest">Uji Beda (Independent t-test + Cohen's d)</option>
                                <option value="anova">One-Way ANOVA (Uji Beda &gt;2 Kelompok + Eta²)</option>
                                <option value="mann_whitney">Uji Non-Parametrik (Mann-Whitney U)</option>
                            </select>
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700;">Judul / Label Dataset (Opsional):</label>
                            <input type="text" id="ri-data-label" placeholder="Misal: Kuesioner Responden N=60" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                    </div>
                    <button type="button" id="btn-ri-upload-data" style="margin-top:10px; width:auto; padding:8px 16px; background:#4f46e5; font-size:13px;">
                        Proses Data, Buat Tabel &amp; Cek Hipotesis
                    </button>
                    <span id="ri-data-status" style="margin-left:10px; font-size:12.5px; color:#475569;"></span>
                </div>

                <!-- Tab 2: Audio Wawancara -->
                <div id="ri-tab-audio" class="ri-tab-pane" style="display:none; background:#f8fafc; padding:12px; border:1px solid #e2e8f0; border-radius:8px;">
                    <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(195px, 1fr)); gap:10px; align-items:end;">
                        <div>
                            <label style="font-size:12px; font-weight:700;">Rekaman Audio (.mp3 / .wav / .m4a):</label>
                            <input type="file" id="ri-audio-file" accept=".mp3,.wav,.m4a,.ogg,.flac,.webm" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700;">Nama Lengkap yang Diwawancarai:</label>
                            <input type="text" id="ri-audio-informant" placeholder="Misal: H. Ahmad Fauzi" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700;">Jabatan / Status Narasumber:</label>
                            <input type="text" id="ri-audio-role" placeholder="Misal: Kepala KUA Kecamatan X" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700;">Tanggal Wawancara:</label>
                            <input type="date" id="ri-audio-date" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700;">Waktu Wawancara:</label>
                            <input type="text" id="ri-audio-time" placeholder="Misal: 09.30 WIB" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700;">Tempat Wawancara:</label>
                            <input type="text" id="ri-audio-place" placeholder="Misal: Kantor KUA, Tulungagung" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700;">Model Transkrip Lokal (Whisper):</label>
                            <select id="ri-audio-model" style="margin:4px 0 0 0; background:#fff;">
                                <option value="base">Base (Cepat, cocok CPU laptop)</option>
                                <option value="small">Small (Lebih akurat Bahasa Indonesia)</option>
                            </select>
                        </div>
                    </div>
                    <div style="margin-top:10px; display:flex; align-items:center; gap:8px;">
                        <input type="checkbox" id="ri-audio-zotero" checked style="width:auto; margin:0;">
                        <label for="ri-audio-zotero" style="font-size:12.5px; color:#475569; cursor:pointer;">
                            <strong>Otomatis kirim ke Zotero (format Newspaper Article)</strong> &amp; simpan sebagai sumber Footnote Bab IV
                        </label>
                    </div>
                    <button type="button" id="btn-ri-upload-audio" style="margin-top:10px; width:auto; padding:8px 16px; background:#4f46e5; font-size:13px;">
                        Transkrip Audio &amp; Sinkron Zotero
                    </button>
                    <span id="ri-audio-status" style="margin-left:10px; font-size:12.5px; color:#475569;"></span>
                </div>

                <!-- Tab 3: Gambar Lampiran -->
                <div id="ri-tab-image" class="ri-tab-pane" style="display:none; background:#f8fafc; padding:12px; border:1px solid #e2e8f0; border-radius:8px;">
                    <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:10px; align-items:end;">
                        <div>
                            <label style="font-size:12px; font-weight:700;">Gambar Lampiran (.jpg / .png / .webp):</label>
                            <input type="file" id="ri-img-file" accept=".jpg,.jpeg,.png,.webp" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700;">Judul / Keterangan Lampiran:</label>
                            <input type="text" id="ri-img-caption" placeholder="Misal: Dokumentasi Wawancara / Bagan Struktur" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                    </div>
                    <button type="button" id="btn-ri-upload-img" style="margin-top:10px; width:auto; padding:8px 16px; background:#0284c7; font-size:13px;">
                        Unggah &amp; Buat Deskripsi Lampiran
                    </button>
                    <span id="ri-img-status" style="margin-left:10px; font-size:12.5px; color:#475569;"></span>
                </div>

                <!-- Tab 4: Generator Bagan Akademik 300 DPI -->
                <div id="ri-tab-diagram" class="ri-tab-pane" style="display:none; background:#f8fafc; padding:12px; border:1px solid #e2e8f0; border-radius:8px;">
                    <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:10px; align-items:end;">
                        <div>
                            <label style="font-size:12px; font-weight:700;">Jenis Bagan Akademik:</label>
                            <select id="ri-diag-type" style="margin:4px 0 0 0; background:#fff;">
                                <option value="kerangka_berpikir">Kerangka Berpikir (Bab II: X1, X2 -&gt; Y)</option>
                                <option value="alur_penelitian">Alur Prosedur Penelitian (Bab III)</option>
                            </select>
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700;">Judul Bagan:</label>
                            <input type="text" id="ri-diag-title" placeholder="Misal: Kerangka Berpikir Penelitian" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700;">Variabel X / Tahapan (pisahkan koma):</label>
                            <input type="text" id="ri-diag-nodes" placeholder="Misal: Literasi Keuangan (X1), Kualitas Layanan (X2)" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                        <div id="ri-diag-target-wrap">
                            <label style="font-size:12px; font-weight:700;">Variabel Dependen Y (Khusus Kerangka):</label>
                            <input type="text" id="ri-diag-target" placeholder="Misal: Keputusan Menabung (Y)" style="margin:4px 0 0 0; background:#fff;">
                        </div>
                    </div>
                    <button type="button" id="btn-ri-create-diagram" style="margin-top:10px; width:auto; padding:8px 16px; background:#059669; font-size:13px;">
                        Buat Bagan Akademik 300 DPI
                    </button>
                    <span id="ri-diag-status" style="margin-left:10px; font-size:12.5px; color:#475569;"></span>
                </div>

                <div style="margin-top: 16px;">
                    <strong style="font-size: 13.5px; color: #334155;">Daftar Data, Transkrip &amp; Lampiran Tersimpan:</strong>
                    <div id="ri-items-list" style="margin-top: 8px; display: flex; flex-direction: column; gap: 10px;">
                        <p style="font-size:12.5px; color:#64748b; margin:0;">Memuat data penelitian...</p>
                    </div>
                </div>
            </div>
        </div>

        <div class="card">
            <h2>3. Penyusunan Outline & Penulisan Bertahap (Per Bab)</h2>
            <p style="color: #475569; font-size: 14px; margin-top: -0.5rem;">
                Sistem akan menulis satu bab pada satu waktu. Tinjau dan konfirmasi hasil tiap bab sebelum melanjutkan ke bab berikutnya.
            </p>
            <div class="ai-engine-bar" style="margin-bottom: 12px;">
                <div class="ai-engine-pills">
                    <span class="ai-engine-label">Mode AI (Reasoning &amp; Generate):</span>
                    <button type="button" class="ai-engine-pill is-active" data-ai-engine="standard">Standar (9Router)</button>
                    <button type="button" class="ai-engine-pill" data-ai-engine="ultra_premium">Premium <span class="ai-quota-chip"></span> <span class="ai-engine-lock"></span></button>
                    <button type="button" class="ai-engine-pill" data-ai-engine="deep_analysis">Analisis Mendalam <span class="ai-quota-chip"></span> <span class="ai-engine-lock"></span></button>
                </div>
                <span class="ai-engine-hint">Aktif: Standar (9Router).</span>
            </div>
            <button id="generate-outline">Buat Outline Sesuai Pedoman</button>
            <div id="outline-stepper" style="margin-top: 1.25rem;"></div>
            <div id="active-chapter-workspace" style="margin-top: 1.5rem;"></div>
        </div>
        <div class="card" style="margin-top: 2rem;">
            <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 12px;">
                <h3 style="margin: 0;">4. Ekspor Dokumen &amp; Konfirmasi Penyelesaian Proyek</h3>
                <span id="project-completion-badge" style="font-size: 12px; font-weight: 700; padding: 4px 12px; border-radius: 999px; background: #fef3c7; color: #be123c;">
                    Status: Belum Selesai
                </span>
            </div>
            <div style="display: flex; flex-wrap: wrap; gap: 10px; align-items: center;">
                <a id="export-docx" href="/api/projects/${projectId}/export/docx" target="_blank" style="display: inline-block; padding: 10px 15px; background: #2b579a; color: white; text-decoration: none; border-radius: 6px; font-weight: 600;">Download Word (.docx)</a>
                <button type="button" id="btn-run-qa-report" style="width: auto; margin: 0; padding: 10px 15px; background: #4f46e5; color: #fff; border: none; border-radius: 6px; font-weight: 600; cursor: pointer;">Cek Kelayakan &amp; Pratinjau (QA)</button>
                <button type="button" id="btn-confirm-project-done" style="width: auto; margin: 0; padding: 10px 16px; background: #047857; color: #fff; border: none; border-radius: 6px; font-weight: 700; cursor: pointer;">
                    &#10003; Konfirmasi Proyek Selesai
                </button>
                <button type="button" id="btn-reopen-project-draft" style="display: none; width: auto; margin: 0; padding: 9px 14px; background: #e2e8f0; color: #475569; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 12.5px; font-weight: 600; cursor: pointer;">
                    Buka Kembali (Belum Selesai)
                </button>
            </div>
            <p id="project-completion-hint" style="font-size: 12.5px; color: #475569; margin: 10px 0 0 0;">
                Klik <strong>Konfirmasi Proyek Selesai</strong> jika seluruh bagian naskah sudah final agar statusnya tercatat <strong>Selesai</strong> di <strong>Lihat Arsip Proyek</strong>.
            </p>
            <div id="qa-report" style="margin-top: 1rem;"></div>
        </div>
    `;
}
