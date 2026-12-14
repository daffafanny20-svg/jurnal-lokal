export function renderSearchUI(projectId) {
    return `
        <div class="card">
            <h2>2. Pencarian & Input Sumber Literatur</h2>
            <div id="search-project-context" style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 14px; margin-bottom: 14px; font-size: 13px; color: #475569;">
                Memuat konteks judul & tema proyek...
            </div>

            <!-- PILIHAN JALUR INTEGRASI REFERENSI EKSKLUSIF (ZOTERO ATAU MENDELEY) -->
            <div id="citation-manager-selector-box" style="margin-bottom: 16px; padding: 12px 14px; border: 1px solid #cbd5e1; border-radius: 8px; background: #ffffff;">
                <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
                    <div>
                        <strong style="font-size: 13.5px; color: #0f172a;">Jalur Integrasi Referensi &amp; Sitasi Word (Pilih Salah Satu)</strong>
                        <div id="citation-manager-hint" style="font-size: 12px; color: #64748b; margin-top: 2px;">
                            Menentukan akun reference manager tujuan sinkronisasi sumber &amp; format field sitasi saat ekspor Word (.docx).
                        </div>
                    </div>
                    <div style="display: inline-flex; gap: 8px; flex-wrap: wrap;" role="radiogroup" aria-label="Pilih jalur integrasi referensi">
                        <button type="button" id="btn-cm-zotero" data-citation-manager="zotero" aria-checked="true" style="width: auto; margin: 0; padding: 7px 14px; border-radius: 8px; border: 2px solid #cc2936; background: #fef2f2; color: #991b1b; font-size: 12.5px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; gap: 6px;">
                            <span>&#9679;</span>
                            <span>Integrasi Zotero</span>
                            <span id="cm-zotero-status" style="font-size: 10.5px; font-weight: 600; padding: 1px 7px; border-radius: 999px; background: #e2e8f0; color: #475569;">Cek...</span>
                        </button>
                        <button type="button" id="btn-cm-mendeley" data-citation-manager="mendeley" aria-checked="false" style="width: auto; margin: 0; padding: 7px 14px; border-radius: 8px; border: 1.5px solid #cbd5e1; background: #f8fafc; color: #475569; font-size: 12.5px; font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; gap: 6px;">
                            <span>&#9675;</span>
                            <span>Integrasi Mendeley</span>
                            <span id="cm-mendeley-status" style="font-size: 10.5px; font-weight: 600; padding: 1px 7px; border-radius: 999px; background: #e2e8f0; color: #475569;">Cek...</span>
                        </button>
                    </div>
                </div>
                <div id="citation-manager-active-note" style="margin-top: 8px; font-size: 11.5px; color: #334155; background: #f8fafc; border-radius: 6px; padding: 7px 10px; border: 1px dashed #cbd5e1;">
                    Jalur aktif: <strong>Zotero</strong> &mdash; sumber tersinkron otomatis ke akun Zotero Anda &amp; sitasi Word langsung siap diedit (Add/Edit Citation).
                </div>
            </div>

            <!-- PANEL SUMBER BAWAAN USER (OPSIONAL) -->
            <div style="margin-bottom: 16px; border: 1px solid #99f6e4; border-radius: 8px; background: #f0fdfa; padding: 12px 14px;">
                <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
                    <div>
                        <strong style="color: #4f46e5; font-size: 14px;">+ Tambah Sumber Sendiri (Opsional - PDF / DOCX / TXT / Buku / Regulasi)</strong>
                        <div style="font-size: 12px; color: #475569;">
                            Gunakan fitur ini jika Anda membawa jurnal, file PDF/Word, buku cetak, atau peraturan sendiri. Bisa digabung dengan pencarian otomatis atau dipakai mandiri.
                        </div>
                    </div>
                    <button type="button" id="btn-toggle-user-source" style="width: auto; margin: 0; padding: 6px 12px; background: #4f46e5; color: white; border: none; border-radius: 6px; cursor: pointer; font-size: 12px; font-weight: 600;">
                        Buka Form Sumber Sendiri
                    </button>
                </div>

                <div id="user-source-panel" style="display: none; margin-top: 12px; padding-top: 12px; border-top: 1px dashed #5eead4;">
                    <div style="display: flex; gap: 8px; margin-bottom: 12px;">
                        <button type="button" class="user-src-tab-btn" data-tab="upload" style="width: auto; margin: 0; padding: 6px 14px; font-size: 12px; font-weight: 600; border-radius: 6px; border: 1px solid #4f46e5; background: #4f46e5; color: #fff; cursor: pointer;">
                            1. Upload File (PDF / DOCX / TXT)
                        </button>
                        <button type="button" class="user-src-tab-btn" data-tab="manual" style="width: auto; margin: 0; padding: 6px 14px; font-size: 12px; font-weight: 600; border-radius: 6px; border: 1px solid #4f46e5; background: #fff; color: #4f46e5; cursor: pointer;">
                            2. Input Manual (Buku Fisik / URL / Kutipan)
                        </button>
                    </div>

                    <!-- TAB UPLOAD FILE -->
                    <form id="user-upload-form" style="display: flex; flex-direction: column; gap: 8px;">
                        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; align-items: start;">
                            <div style="min-width: 0;">
                                <label style="font-size: 12px; font-weight: 600;">Pilih File (PDF / DOCX / TXT):</label>
                                <div style="display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 4px;">
                                    <input type="file" id="user-src-file" accept=".pdf,.docx,.txt,.md" required style="margin: 0; background: #fff; padding: 6px; flex: 1 1 200px; min-width: 0; width: 100%; max-width: 100%; box-sizing: border-box;">
                                    <button type="button" id="btn-qwen-extract-file" style="width: auto; margin: 0; padding: 7px 11px; background: #4f46e5; color: #fff; border: none; border-radius: 6px; cursor: pointer; font-size: 12px; font-weight: 600; white-space: nowrap; flex-shrink: 0;">
                                        Deteksi Metadata (9Router)
                                    </button>
                                </div>
                                <div id="qwen-file-status" style="font-size: 11px; color: #4f46e5; margin-top: 4px;"></div>
                            </div>
                            <div style="min-width: 0;">
                                <label style="font-size: 12px; font-weight: 600;">Jenis Referensi:</label>
                                <select id="user-upload-type" style="margin: 4px 0 0 0; background: #fff; width: 100%; box-sizing: border-box;">
                                    <option value="journal-article">Jurnal / Artikel Ilmiah</option>
                                    <option value="book">Buku / Monograf</option>
                                    <option value="statute">Peraturan / Undang-Undang</option>
                                </select>
                            </div>
                        </div>
                        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 8px;">
                            <input type="text" id="user-upload-title" placeholder="Judul Referensi (kosongkan agar otomatis dari nama file)" style="margin: 0; background: #fff;">
                            <input type="text" id="user-upload-authors" placeholder="Nama Penulis (contoh: Ahmad Fauzi; Siti Aminah)" style="margin: 0; background: #fff;">
                            <input type="number" id="user-upload-year" placeholder="Tahun Terbit (misal: 2024)" style="margin: 0; background: #fff;">
                        </div>
                        <button type="submit" id="btn-submit-user-upload" style="width: auto; align-self: flex-start; margin: 0; padding: 8px 16px; background: #4f46e5; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: 600;">
                            Unggah & Masukkan ke Daftar Sumber
                        </button>
                    </form>

                    <!-- TAB INPUT MANUAL (ADAPTIF SESUAI JENIS SUMBER) -->
                    <form id="user-manual-form" style="display: none; flex-direction: column; gap: 10px;">
                        <div style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center; background: #f5f3ff; padding: 8px 10px; border: 1px solid #ddd6fe; border-radius: 6px;">
                            <input type="text" id="user-man-url" placeholder="Tempel Link URL Artikel / DOI / Peraturan di sini untuk deteksi otomatis..." style="margin: 0; background: #fff; flex: 1; min-width: 240px;">
                            <button type="button" id="btn-qwen-extract-url" style="width: auto; margin: 0; padding: 8px 14px; background: #4f46e5; color: #fff; border: none; border-radius: 6px; cursor: pointer; font-size: 12px; font-weight: 600; flex-shrink: 0;">
                                Ambil & Deteksi via 9Router
                            </button>
                            <div id="qwen-url-status" style="width: 100%; font-size: 11px; color: #4f46e5;"></div>
                        </div>

                        <!-- BARIS UTAMA: JENIS SUMBER, JUDUL, PENULIS -->
                        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 8px;">
                            <div style="min-width: 0;">
                                <label style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Jenis Sumber:</label>
                                <select id="user-man-type" style="margin: 0; background: #fff; width: 100%;">
                                    <option value="journal-article">Jurnal / Artikel Ilmiah</option>
                                    <option value="book">Buku Cetak / Kitab / Laporan</option>
                                    <option value="statute">Peraturan / UU / PSAK / Fatwa</option>
                                </select>
                            </div>
                            <div style="min-width: 0;">
                                <label id="lbl-man-title" style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Judul Artikel Ilmiah *</label>
                                <input type="text" id="user-man-title" placeholder="Judul lengkap artikel jurnal *" required style="margin: 0; background: #fff;">
                            </div>
                            <div style="min-width: 0;">
                                <label id="lbl-man-authors" style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Penulis:</label>
                                <input type="text" id="user-man-authors" placeholder="Contoh: Ahmad Fauzi; Siti Aminah" style="margin: 0; background: #fff;">
                            </div>
                        </div>

                        <!-- FIELD KHUSUS: JURNAL / ARTIKEL ILMIAH -->
                        <div id="man-fields-journal" style="display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 8px; padding: 10px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px;">
                            <div style="min-width: 0;">
                                <label style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Nama Jurnal:</label>
                                <input type="text" id="user-man-venue" placeholder="Contoh: Jurnal Akuntansi & Keuangan" style="margin: 0; background: #fff;">
                            </div>
                            <div style="min-width: 0;">
                                <label style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Jenis / Indeksasi Jurnal:</label>
                                <select id="user-man-journal-cat" style="margin: 0; background: #fff; width: 100%;">
                                    <option value="">-- Pilih Jenis Jurnal (Opsional) --</option>
                                    <option value="Jurnal Nasional Terakreditasi (Sinta 1-2)">Nasional Terakreditasi (Sinta 1–2)</option>
                                    <option value="Jurnal Nasional Terakreditasi (Sinta 3-6)">Nasional Terakreditasi (Sinta 3–6)</option>
                                    <option value="Jurnal Internasional Bereputasi (Scopus/WoS)">Internasional Bereputasi (Scopus/WoS)</option>
                                    <option value="Jurnal Nasional / Prosiding">Nasional Non-Sinta / Prosiding</option>
                                </select>
                            </div>
                            <div style="min-width: 0;">
                                <label style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">DOI:</label>
                                <input type="text" id="user-man-doi" placeholder="Contoh: 10.58890/jkb.v16i1.240" style="margin: 0; background: #fff;">
                            </div>
                            <div style="min-width: 0;">
                                <label style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Volume:</label>
                                <input type="text" id="user-man-volume" placeholder="Contoh: 16" style="margin: 0; background: #fff;">
                            </div>
                            <div style="min-width: 0;">
                                <label style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Nomor / Issue:</label>
                                <input type="text" id="user-man-issue" placeholder="Contoh: 1" style="margin: 0; background: #fff;">
                            </div>
                        </div>

                        <!-- FIELD KHUSUS: BUKU / KITAB / LAPORAN -->
                        <div id="man-fields-book" style="display: none; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 8px; padding: 10px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px;">
                            <div style="min-width: 0;">
                                <label style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Penerbit / Institusi:</label>
                                <input type="text" id="user-man-publisher-book" placeholder="Contoh: Rajawali Pers / PT Indofood CBP" style="margin: 0; background: #fff;">
                            </div>
                            <div style="min-width: 0;">
                                <label style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Kota Terbit:</label>
                                <input type="text" id="user-man-city" placeholder="Contoh: Jakarta / Depok" style="margin: 0; background: #fff;">
                            </div>
                        </div>

                        <!-- FIELD KHUSUS: PERATURAN / UU / PSAK / FATWA -->
                        <div id="man-fields-statute" style="display: none; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 8px; padding: 10px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px;">
                            <div style="min-width: 0;">
                                <label style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Instansi / Sumber Resmi:</label>
                                <input type="text" id="user-man-publisher-statute" placeholder="Contoh: JDIH BPK RI / OJK / DSAK IAI / DSN-MUI" style="margin: 0; background: #fff;">
                            </div>
                        </div>

                        <!-- BARIS BERSAMA: TAHUN & HALAMAN / PASAL -->
                        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 8px;">
                            <div style="min-width: 0;">
                                <label id="lbl-man-year" style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Tahun Terbit:</label>
                                <input type="number" id="user-man-year" placeholder="Contoh: 2024" style="margin: 0; background: #fff;">
                            </div>
                            <div style="min-width: 0;">
                                <label id="lbl-man-pages" style="font-size: 11.5px; font-weight: 600; margin-bottom: 3px;">Rentang Halaman Artikel:</label>
                                <input type="text" id="user-man-pages" placeholder="Contoh: 19-32" style="margin: 0; background: #fff;">
                            </div>
                        </div>

                        <textarea id="user-man-excerpt" rows="3" placeholder="Tempel kutipan penting, intisari teori, temuan utama, atau bunyi pasal agar dikutip akurat oleh AI..." style="width: 100%; padding: 8px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 13px; background: #fff;"></textarea>
                        <button type="submit" id="btn-submit-user-manual" style="width: auto; align-self: flex-start; margin: 0; padding: 8px 16px; background: #4f46e5; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: 600;">
                            Simpan Sumber Manual
                        </button>
                    </form>
                </div>
            </div>

            <!-- PENCARIAN OTOMATIS MULTI-DATABASE -->
            <form id="search-form" style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center;">
                <input type="text" id="query" placeholder="Cari otomatis online atau gunakan sumber sendiri di atas..." required style="flex: 1; min-width: 260px; padding: 9px 12px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 14px;">
                <button type="submit" style="width: auto; margin: 0; padding: 9px 18px; background: #007bff; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: 600;">Cari Sumber Online</button>
            </form>
            <div id="keyword-suggestions-box" style="margin-top: 10px; padding: 10px 12px; background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px;">
                <div style="font-size: 12px; font-weight: 600; color: #1e40af; margin-bottom: 6px;">
                    Opsi Kata Kunci Rekomendasi (otomatis dari Judul & Tema ? klik untuk langsung mencari, atau lewati jika hanya memakai sumber sendiri):
                </div>
                <div id="keyword-suggestion-chips" style="display: flex; flex-wrap: wrap; gap: 6px;"></div>
            </div>

            <!-- DAFTAR SUMBER TERPILIH PROYEK (LANGSUNG MUNCUL BAIK SUMBER USER MAUPUN ONLINE) -->
            <div id="selected-sources-container" style="margin-top: 1.2rem; padding: 12px 14px; background: #eef9ff; border: 1px solid #bae6fd; border-radius: 8px;">
                <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 8px;">
                    <h4 style="margin: 0; color: #0369a1;">Daftar Sumber Terpilih Proyek (<span id="selected-sources-count">0</span> Sumber)</h4>
                    <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap;">
                        <a id="btn-export-ris" href="/api/projects/${projectId}/sources/export/ris" target="_blank" style="display: inline-block; padding: 6px 11px; background: #4f46e5; color: #ffffff; text-decoration: none; border-radius: 6px; font-size: 12px; font-weight: 600;">Export .RIS (Zotero/Mendeley)</a>
                        <a id="btn-export-bib" href="/api/projects/${projectId}/sources/export/bib" target="_blank" style="display: inline-block; padding: 6px 11px; background: #4f46e5; color: #ffffff; text-decoration: none; border-radius: 6px; font-size: 12px; font-weight: 600;">Export .BIB (BibTeX)</a>
                        <button type="button" id="goto-outline-direct" style="width: auto; margin: 0; padding: 7px 14px; background: #0284c7; color: white; border: none; border-radius: 6px; cursor: pointer; font-size: 13px; font-weight: 600;">
                            Lanjut ke Outline &amp; Penulisan &rarr;
                        </button>
                    </div>
                </div>
                <ul id="selected-sources-list" style="margin: 0; padding-left: 20px; font-size: 13px; color: #334155;">
                    <li style="color: #64748b;">Belum ada sumber dipilih. Unggah/input sumber sendiri di atas atau cari dari database online.</li>
                </ul>

                <!-- PANEL EDIT METADATA SUMBER TERPILIH -->
                <div id="edit-source-meta-panel" style="display: none; margin-top: 12px; padding: 12px; background: #ffffff; border: 1.5px solid #0284c7; border-radius: 8px;">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                        <strong style="font-size: 13.5px; color: #0369a1;">Edit Metadata Sumber Referensi</strong>
                        <button type="button" id="btn-close-edit-src" style="width: auto; margin: 0; padding: 3px 9px; font-size: 11.5px; background: #e2e8f0; color: #475569;">Tutup</button>
                    </div>
                    <input type="hidden" id="edit-src-id">
                    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 8px;">
                        <div style="grid-column: 1 / -1;">
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">Judul Sumber *</label>
                            <input type="text" id="edit-src-title" style="margin: 3px 0 0 0; font-size: 13px;">
                        </div>
                        <div style="grid-column: 1 / -1;">
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">Penulis (pisahkan beberapa penulis dengan titik koma ';')</label>
                            <input type="text" id="edit-src-authors" placeholder="Contoh: Ahmad Fauzi; Siti Aminah" style="margin: 3px 0 0 0; font-size: 13px;">
                        </div>
                        <div>
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">Jenis Referensi</label>
                            <select id="edit-src-type" style="margin: 3px 0 0 0; font-size: 13px;">
                                <option value="journal-article">Artikel Jurnal</option>
                                <option value="book">Buku / Kitab</option>
                                <option value="statute">Peraturan / UU / Fatwa</option>
                                <option value="thesis">Skripsi / Tesis / Disertasi</option>
                                <option value="conference-paper">Prosiding / Konferensi</option>
                            </select>
                        </div>
                        <div>
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">Tahun Terbit</label>
                            <input type="number" id="edit-src-year" placeholder="2024" style="margin: 3px 0 0 0; font-size: 13px;">
                        </div>
                        <div>
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">Nama Jurnal / Venue</label>
                            <input type="text" id="edit-src-venue" style="margin: 3px 0 0 0; font-size: 13px;">
                        </div>
                        <div>
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">Penerbit</label>
                            <input type="text" id="edit-src-publisher" style="margin: 3px 0 0 0; font-size: 13px;">
                        </div>
                        <div>
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">Volume</label>
                            <input type="text" id="edit-src-volume" placeholder="Misal: 12" style="margin: 3px 0 0 0; font-size: 13px;">
                        </div>
                        <div>
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">Nomor / Issue</label>
                            <input type="text" id="edit-src-issue" placeholder="Misal: 2" style="margin: 3px 0 0 0; font-size: 13px;">
                        </div>
                        <div>
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">Halaman</label>
                            <input type="text" id="edit-src-pages" placeholder="Misal: 45-62" style="margin: 3px 0 0 0; font-size: 13px;">
                        </div>
                        <div>
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">Kota Terbit</label>
                            <input type="text" id="edit-src-city" placeholder="Misal: Jakarta" style="margin: 3px 0 0 0; font-size: 13px;">
                        </div>
                        <div>
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">DOI</label>
                            <input type="text" id="edit-src-doi" placeholder="10.xxxx/..." style="margin: 3px 0 0 0; font-size: 13px;">
                        </div>
                        <div>
                            <label style="font-size: 11.5px; font-weight: 700; color: #475569;">URL</label>
                            <input type="text" id="edit-src-url" placeholder="https://..." style="margin: 3px 0 0 0; font-size: 13px;">
                        </div>
                    </div>
                    <div style="margin-top: 10px; display: flex; align-items: center; gap: 10px;">
                        <button type="button" id="btn-save-edit-src" style="width: auto; margin: 0; padding: 7px 16px; background: #0284c7; color: #fff; font-size: 13px; font-weight: 600;">Simpan Metadata Sumber</button>
                        <span id="edit-src-status" style="font-size: 12.5px; color: #047857; font-weight: 600;"></span>
                    </div>
                </div>
            </div>

            <div id="search-results" style="margin-top: 1.5rem;"></div>
        </div>
    `;
}
