// ============================================================================
// Modul 2: Pencarian Referensi Proyek, Upload Sumber & Sync Zotero
// ============================================================================
import { renderProjectForm } from '../views/project.js?v=2026120421';
import { renderSearchUI } from '../views/search.js?v=2026120801';
import { renderOutlineUI } from '../views/outline.js?v=2026120802';

// Shared global bridge agar fungsi & state lintas modul ES tetap sinkron
window.AppState = window.AppState || {};

function buildKeywordSuggestions(title, theme, rqs = []) {
    const stopwords = new Set([
        'dan', 'atau', 'yang', 'di', 'ke', 'dari', 'untuk', 'pada', 'dalam', 'dengan',
        'tentang', 'terhadap', 'analisis', 'studi', 'tinjauan', 'pengaruh', 'implementasi',
        'perspektif', 'menurut', 'berdasarkan', 'kasus', 'kabupaten', 'kota', 'tahun',
        'upaya', 'peran', 'strategi', 'efektivitas', 'pelaksanaan', 'penerapan',
        'bagaimana', 'apa', 'mengapa', 'sejauh', 'mana', 'faktor', 'variabel', 'dampak', 'hubungan', 'tingkat'
    ]);

    const extractTerms = (txt) => {
        const words = (txt || '').toLowerCase().match(/[a-z0-9\u00C0-\u024F]{3,}/g) || [];
        return [...new Set(words.filter(w => !stopwords.has(w)))];
    };

    const suggestions = [];
    const seen = new Set();
    const addOption = (label, queryText, badgeColor = '#dbeafe', textColor = '#1e40af') => {
        const cleanQ = (queryText || '').replace(/\s+/g, ' ').trim();
        if (!cleanQ || cleanQ.length < 3) return;
        const key = cleanQ.toLowerCase();
        if (seen.has(key)) return;
        seen.add(key);
        suggestions.push({ label, query: cleanQ, badgeColor, textColor });
    };

    const cleanTheme = (theme || '').trim();
    const cleanTitle = (title || '').trim();
    const themeTerms = extractTerms(cleanTheme);
    const titleTerms = extractTerms(cleanTitle);

    // 1. Tema Utama persis
    if (cleanTheme) {
        addOption('Tema Utama', cleanTheme, '#dbeafe', '#1e40af');
    }

    // 2. Frasa Inti Judul (3-4 kata kunci utama)
    if (titleTerms.length >= 2) {
        addOption('Inti Judul', titleTerms.slice(0, 4).join(' '), '#dbeafe', '#1e40af');
    }
    if (titleTerms.length >= 5) {
        addOption('Variabel Lanjutan', titleTerms.slice(2, 6).join(' '), '#e0e7ff', '#3730a3');
    }

    // 3. Kombinasi Tema + Kata Kunci Judul (cocok untuk Buku Teori)
    if (themeTerms.length && titleTerms.length) {
        const combined = [...new Set([...themeTerms.slice(0, 2), ...titleTerms.slice(0, 2)])];
        if (combined.length >= 2) {
            addOption('Buku & Teori', combined.join(' '), '#fef3c7', '#be123c');
        }
    }

    // 4. Opsi khusus Peraturan / UU (2 kata kunci hukum utama agar JDIH BPK akurat)
    const legalPool = [...new Set([...themeTerms, ...titleTerms])];
    if (legalPool.length >= 2) {
        addOption('Regulasi / UU', legalPool.slice(0, 2).join(' '), '#dcfce7', '#166534');
    } else if (legalPool.length === 1) {
        addOption('Regulasi / UU', legalPool[0], '#dcfce7', '#166534');
    }

    // 5. Turunan dari Rumusan Masalah (jika ada)
    (rqs || []).slice(0, 2).forEach((rq, idx) => {
        const rqTerms = extractTerms(rq);
        if (rqTerms.length >= 2) {
            addOption(`Fokus RM ${idx + 1}`, rqTerms.slice(0, 4).join(' '), '#f1f5f9', '#475569');
        }
    });

    return suggestions.slice(0, 7);
}

async function initSearch() {
    ['btn-export-ris', 'btn-export-bib'].forEach((expId) => {
        const expEl = document.getElementById(expId);
        if (!expEl || expEl.dataset.authDownloadBound === 'true') return;
        expEl.dataset.authDownloadBound = 'true';
        expEl.addEventListener('click', async (e) => {
            const href = expEl.getAttribute('href');
            if (!href || href === '#') return;
            e.preventDefault();
            try {
                const res = await fetch(href);
                if (!res.ok) {
                    const errTxt = await res.text().catch(() => '');
                    alert(`Gagal mengekspor referensi (${res.status}): ${errTxt || 'Periksa sesi login Anda.'}`);
                    return;
                }
                const blob = await res.blob();
                const objUrl = URL.createObjectURL(blob);
                const tmp = document.createElement('a');
                tmp.href = objUrl;
                const ext = expId === 'btn-export-bib' ? 'bib' : 'ris';
                tmp.download = `referensi_proyek_${window.currentProjectId || 'export'}.${ext}`;
                document.body.appendChild(tmp);
                tmp.click();
                tmp.remove();
                setTimeout(() => URL.revokeObjectURL(objUrl), 5000);
            } catch (err) {
                alert(`Gagal terhubung ke server: ${err.message}`);
            }
        });
    });

    const ctxBox = document.getElementById('search-project-context');
    const chipsBox = document.getElementById('keyword-suggestion-chips');
    const queryInput = document.getElementById('query');
    const searchForm = document.getElementById('search-form');

    // Ambil metadata proyek terbaru dari server agar konteks & jalur integrasi (Zotero/Mendeley) selalu sinkron
    if (window.currentProjectId) {
        try {
            const pRes = await fetch(`/api/projects/${window.currentProjectId}`);
            if (pRes.ok) {
                const pData = await pRes.json();
                window.activeProjectMeta = {
                    title: pData.title || '',
                    theme: pData.theme || '',
                    doc_type: pData.doc_type || '',
                    research_questions: pData.research_questions || window.currentResearchQuestions || [],
                    citation_manager: (pData.citation_manager || pData.project_settings?.citation_manager || 'zotero').toLowerCase(),
                };
            }
        } catch (e) {}
    }

    const getActiveCitationManager = () => {
        const cm = (window.activeProjectMeta?.citation_manager || 'zotero').toLowerCase();
        return cm === 'mendeley' ? 'mendeley' : 'zotero';
    };

    const syncCitationManagerSelectorUI = () => {
        const prof = window.SkripsikuAuth?.getProfile?.() || {};
        const zConn = Boolean(prof.zotero_connected);
        const mConn = Boolean(prof.mendeley_connected);
        const activeCm = getActiveCitationManager();

        const btnZ = document.getElementById('btn-cm-zotero');
        const btnM = document.getElementById('btn-cm-mendeley');
        const stZ = document.getElementById('cm-zotero-status');
        const stM = document.getElementById('cm-mendeley-status');
        const noteEl = document.getElementById('citation-manager-active-note');

        if (stZ) {
            stZ.textContent = zConn ? 'Aktif' : 'Belum Tersambung';
            stZ.style.background = zConn ? '#dcfce7' : '#e2e8f0';
            stZ.style.color = zConn ? '#166534' : '#475569';
        }
        if (stM) {
            stM.textContent = mConn ? 'Aktif' : 'Belum Tersambung';
            stM.style.background = mConn ? '#dcfce7' : '#e2e8f0';
            stM.style.color = mConn ? '#166534' : '#475569';
        }

        if (btnZ) {
            const isZ = activeCm === 'zotero';
            btnZ.setAttribute('aria-checked', String(isZ));
            btnZ.style.border = isZ ? '2px solid #cc2936' : '1.5px solid #cbd5e1';
            btnZ.style.background = isZ ? '#fef2f2' : '#f8fafc';
            btnZ.style.color = isZ ? '#991b1b' : '#475569';
            btnZ.style.fontWeight = isZ ? '700' : '600';
            const dot = btnZ.querySelector('span');
            if (dot) dot.innerHTML = isZ ? '&#9679;' : '&#9675;';
        }
        if (btnM) {
            const isM = activeCm === 'mendeley';
            btnM.setAttribute('aria-checked', String(isM));
            btnM.style.border = isM ? '2px solid #9d1620' : '1.5px solid #cbd5e1';
            btnM.style.background = isM ? '#fff1f2' : '#f8fafc';
            btnM.style.color = isM ? '#881337' : '#475569';
            btnM.style.fontWeight = isM ? '700' : '600';
            const dot = btnM.querySelector('span');
            if (dot) dot.innerHTML = isM ? '&#9679;' : '&#9675;';
        }

        if (noteEl) {
            if (activeCm === 'mendeley') {
                const warn = !mConn
                    ? ' <span style="color:#b91c1c;">(Akun Mendeley belum tersambung &mdash; hubungkan dulu di Pengaturan Profil.)</span>'
                    : '';
                noteEl.innerHTML = `Jalur aktif: <strong>Mendeley</strong> &mdash; sumber tersinkron khusus ke akun Mendeley Anda &amp; ekspor Word (.docx) memakai format khusus Mendeley (klik 1x <em>Convert</em> di panel Mendeley Cite Word untuk edit sitasi).${warn}`;
            } else {
                const warn = !zConn
                    ? ' <span style="color:#b91c1c;">(Akun Zotero belum tersambung &mdash; hubungkan dulu di Pengaturan Profil.)</span>'
                    : '';
                noteEl.innerHTML = `Jalur aktif: <strong>Zotero</strong> &mdash; sumber tersinkron khusus ke akun Zotero Anda &amp; ekspor Word (.docx) langsung siap diedit (<em>Add/Edit Citation</em>) di Zotero Word.${warn}`;
            }
        }
    };

    const bindCitationManagerSelector = () => {
        ['btn-cm-zotero', 'btn-cm-mendeley'].forEach((btnId) => {
            const btn = document.getElementById(btnId);
            if (!btn || btn.dataset.cmBound === 'true') return;
            btn.dataset.cmBound = 'true';
            btn.addEventListener('click', async () => {
                const targetCm = btn.dataset.citationManager === 'mendeley' ? 'mendeley' : 'zotero';
                if (!window.currentProjectId) return;
                if (getActiveCitationManager() === targetCm) return;
                try {
                    const res = await fetch(`/api/projects/${window.currentProjectId}/citation-manager`, {
                        method: 'PATCH',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ citation_manager: targetCm }),
                    });
                    if (res.ok) {
                        const updated = await res.json();
                        window.activeProjectMeta = window.activeProjectMeta || {};
                        window.activeProjectMeta.citation_manager = updated.citation_manager || targetCm;
                        syncCitationManagerSelectorUI();
                    } else {
                        const errD = await res.json().catch(() => ({}));
                        alert(errD.detail || 'Gagal mengganti jalur integrasi referensi.');
                    }
                } catch (_) {
                    alert('Gagal menghubungi server untuk mengganti jalur integrasi.');
                }
            });
        });
        syncCitationManagerSelectorUI();
    };

    bindCitationManagerSelector();
    if (!window._cmProfileListenerBound) {
        window._cmProfileListenerBound = true;
        window.addEventListener('skripsiku:profile-updated', () => {
            if (document.getElementById('citation-manager-selector-box')) {
                syncCitationManagerSelectorUI();
            }
        });
    }

    const syncSourceToActiveManager = async (sourceId) => {
        const cm = getActiveCitationManager();
        const label = cm === 'mendeley' ? 'Mendeley' : 'Zotero';
        const endpoint = cm === 'mendeley'
            ? `/api/projects/${window.currentProjectId}/export/sync/mendeley?source_id=${sourceId}`
            : `/api/projects/${window.currentProjectId}/export/sync/zotero?mode=auto&source_id=${sourceId}`;
        try {
            const res = await fetch(endpoint, { method: 'POST' });
            const data = await res.json();
            return {
                ok: data.status === 'ok',
                label,
                message: data.message || '',
            };
        } catch (_) {
            return {
                ok: false,
                label,
                message: `Tersimpan lokal (gagal menghubungi endpoint sync ${label}).`,
            };
        }
    };
    window._syncSourceToActiveManager = syncSourceToActiveManager;

    const escHtml = (s) => String(s ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    const safeHref = (u) => {
        const raw = String(u || '').trim();
        return /^https?:\/\//i.test(raw) ? escHtml(raw) : '#';
    };

    if (ctxBox) {
        const tDisp = escHtml(window.activeProjectMeta.title || '-');
        const thDisp = escHtml(window.activeProjectMeta.theme || '-');
        ctxBox.innerHTML = `<strong>Judul:</strong> ${tDisp}<br><strong>Tema:</strong> ${thDisp}`;
    }

    if (chipsBox) {
        const opts = buildKeywordSuggestions(
            window.activeProjectMeta.title,
            window.activeProjectMeta.theme,
            window.activeProjectMeta.research_questions
        );
        if (opts.length > 0) {
            chipsBox.innerHTML = opts.map(opt => `
                <button type="button" class="kw-suggest-chip" data-kw="${escHtml(opt.query)}" style="
                    width: auto; margin: 0; padding: 5px 11px; font-size: 12px;
                    background: #ffffff; color: #334155; border: 1px solid #93c5fd;
                    border-radius: 999px; cursor: pointer; display: inline-flex; align-items: center; gap: 6px;
                ">
                    <span style="font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 999px; background: ${opt.badgeColor}; color: ${opt.textColor};">${escHtml(opt.label)}</span>
                    <span>${escHtml(opt.query)}</span>
                </button>
            `).join('');

            chipsBox.querySelectorAll('.kw-suggest-chip').forEach(btn => {
                btn.addEventListener('click', () => {
                    if (queryInput) {
                        queryInput.value = btn.dataset.kw;
                        queryInput.focus();
                    }
                    searchForm?.dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
                });
            });
        } else {
            chipsBox.innerHTML = '<span style="font-size: 12px; color: #64748b;">Silakan ketik kata kunci pada kolom di atas.</span>';
        }
    }


    // === HANDLER SUMBER BAWAAN USER & REFRESH DAFTAR TERPILIH ===
    const refreshSelectedSourcesBox = async () => {
        if (!window.currentProjectId) return;
        try {
            const sRes = await fetch(`/api/projects/${window.currentProjectId}/sources/selected`);
            if (!sRes.ok) return;
            const items = await sRes.json();
            window.selectedSourcesCache = items;
            const countEl = document.getElementById('selected-sources-count');
            const listEl = document.getElementById('selected-sources-list');
            if (countEl) countEl.textContent = String(items.length);
            if (listEl) {
                if (!items.length) {
                    listEl.innerHTML = '<li style="color: #64748b;">Belum ada sumber dipilih. Unggah/input sumber sendiri di atas atau cari dari database online.</li>';
                } else {
                    listEl.innerHTML = items.map(item => {
                        const badge = item.user_provided
                            ? '<span style="font-size:10px; font-weight:700; padding:1px 6px; border-radius:999px; background:#ccfbf1; color:#4f46e5; margin-right:6px;">SUMBER USER</span>'
                            : '<span style="font-size:10px; font-weight:700; padding:1px 6px; border-radius:999px; background:#dbeafe; color:#1e40af; margin-right:6px;">ONLINE</span>';
                        return `<li style="margin-bottom: 6px;">
                            ${badge}<strong>${escHtml(item.title)}</strong> (${escHtml(item.year || 't.t.')})
                            <button type="button" class="btn-edit-selected-src" data-src-id="${escHtml(item.id)}" style="width:auto; margin:0 0 0 8px; padding:1px 8px; font-size:11px; background:#e0f2fe; color:#0369a1; border:1px solid #7dd3fc; border-radius:4px; cursor:pointer; font-weight:600;">Edit Metadata</button>
                            <button type="button" class="btn-remove-selected-src" data-src-id="${escHtml(item.id)}" style="width:auto; margin:0 0 0 4px; padding:1px 7px; font-size:11px; background:#fee2e2; color:#b91c1c; border:1px solid #fecaca; border-radius:4px; cursor:pointer;">Hapus</button>
                        </li>`;
                    }).join('');
                    listEl.querySelectorAll('.btn-remove-selected-src').forEach(btn => {
                        btn.addEventListener('click', async () => {
                            const sid = btn.dataset.srcId;
                            await fetch(`/api/projects/${window.currentProjectId}/sources/${sid}`, { method: 'DELETE' });
                            refreshSelectedSourcesBox();

    document.getElementById('btn-close-edit-src')?.addEventListener('click', () => {
        const panel = document.getElementById('edit-source-meta-panel');
        if (panel) panel.style.display = 'none';
    });

    document.getElementById('btn-save-edit-src')?.addEventListener('click', async () => {
        const sid = document.getElementById('edit-src-id')?.value;
        const titleVal = (document.getElementById('edit-src-title')?.value || '').trim();
        const stEl = document.getElementById('edit-src-status');
        if (!sid || !titleVal) {
            alert('Judul sumber tidak boleh kosong.');
            return;
        }
        const rawYear = (document.getElementById('edit-src-year')?.value || '').trim();
        const payload = {
            title: titleVal,
            authors_text: document.getElementById('edit-src-authors')?.value || '',
            source_type: document.getElementById('edit-src-type')?.value || 'journal-article',
            year: rawYear ? parseInt(rawYear, 10) : null,
            venue: document.getElementById('edit-src-venue')?.value || '',
            publisher: document.getElementById('edit-src-publisher')?.value || '',
            volume: document.getElementById('edit-src-volume')?.value || '',
            issue: document.getElementById('edit-src-issue')?.value || '',
            pages: document.getElementById('edit-src-pages')?.value || '',
            city: document.getElementById('edit-src-city')?.value || '',
            doi: document.getElementById('edit-src-doi')?.value || '',
            url: document.getElementById('edit-src-url')?.value || '',
        };
        const btnSave = document.getElementById('btn-save-edit-src');
        if (btnSave) btnSave.disabled = true;
        try {
            const res = await fetch(`/api/sources/${sid}`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            if (!res.ok) {
                alert(`Gagal menyimpan metadata (${res.status})`);
                return;
            }
            if (stEl) stEl.textContent = 'Metadata berhasil diperbarui!';
            await refreshSelectedSourcesBox();
            setTimeout(() => {
                const panel = document.getElementById('edit-source-meta-panel');
                if (panel) panel.style.display = 'none';
            }, 900);
        } catch (err) {
            alert(`Gagal menghubungi server: ${err.message}`);
        } finally {
            if (btnSave) btnSave.disabled = false;
        }
    });
                        });
                    });
                    listEl.querySelectorAll('.btn-edit-selected-src').forEach(btn => {
                        btn.addEventListener('click', async () => {
                            const sid = btn.dataset.srcId;
                            const panel = document.getElementById('edit-source-meta-panel');
                            const stEl = document.getElementById('edit-src-status');
                            if (!panel) return;
                            try {
                                const res = await fetch(`/api/sources/${sid}`);
                                if (!res.ok) {
                                    alert(`Gagal memuat detail sumber (${res.status})`);
                                    return;
                                }
                                const d = await res.json();
                                document.getElementById('edit-src-id').value = String(d.id);
                                document.getElementById('edit-src-title').value = d.title || '';
                                document.getElementById('edit-src-authors').value = d.authors_text || '';
                                document.getElementById('edit-src-type').value = d.type || 'journal-article';
                                document.getElementById('edit-src-year').value = d.year || '';
                                document.getElementById('edit-src-venue').value = d.venue || '';
                                document.getElementById('edit-src-publisher').value = d.publisher || '';
                                document.getElementById('edit-src-volume').value = d.volume || '';
                                document.getElementById('edit-src-issue').value = d.issue || '';
                                document.getElementById('edit-src-pages').value = d.pages || '';
                                document.getElementById('edit-src-city').value = d.city || '';
                                document.getElementById('edit-src-doi').value = d.doi || '';
                                document.getElementById('edit-src-url').value = d.url || '';
                                if (stEl) stEl.textContent = '';
                                panel.style.display = 'block';
                                panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                            } catch (err) {
                                alert(`Gagal mengambil metadata: ${err.message}`);
                            }
                        });
                    });
                }
            }
        } catch (err) {
            console.warn('Gagal memuat sumber terpilih:', err);
        }
    };
    refreshSelectedSourcesBox();

    document.getElementById('goto-outline-direct')?.addEventListener('click', () => {
        const mainEl = document.querySelector('.app-main');
        syncTopNavbar();
                            mainEl.innerHTML = renderOutlineUI(window.currentProjectId);
        initOutline();
    });

    const toggleUserBtn = document.getElementById('btn-toggle-user-source');
    const userPanel = document.getElementById('user-source-panel');
    toggleUserBtn?.addEventListener('click', () => {
        if (!userPanel) return;
        const isHidden = userPanel.style.display === 'none';
        userPanel.style.display = isHidden ? 'block' : 'none';
        toggleUserBtn.textContent = isHidden ? 'Tutup Form Sumber Sendiri' : 'Buka Form Sumber Sendiri';
    });

    document.querySelectorAll('.user-src-tab-btn').forEach(tabBtn => {
        tabBtn.addEventListener('click', () => {
            const target = tabBtn.dataset.tab;
            document.querySelectorAll('.user-src-tab-btn').forEach(b => {
                const active = b.dataset.tab === target;
                b.style.background = active ? '#4f46e5' : '#fff';
                b.style.color = active ? '#fff' : '#4f46e5';
            });
            const upForm = document.getElementById('user-upload-form');
            const manForm = document.getElementById('user-manual-form');
            if (upForm) upForm.style.display = target === 'upload' ? 'flex' : 'none';
            if (manForm) manForm.style.display = target === 'manual' ? 'flex' : 'none';
        });
    });


    // === AUTO-DETECT METADATA VIA 9ROUTER (SAAT PILIH FILE ATAU KLIK DETEKSI URL) ===
    const runQwenFileExtract = async () => {
        const fileInp = document.getElementById('user-src-file');
        const statusEl = document.getElementById('qwen-file-status');
        if (!fileInp?.files?.length) {
            alert('Pilih file PDF, DOCX, atau TXT terlebih dahulu.');
            return;
        }
        if (statusEl) statusEl.textContent = 'Sedang membaca dokumen & mengekstrak author/judul via 9Router...';
        try {
            const fd = new FormData();
            fd.append('file', fileInp.files[0]);
            const res = await fetch('/api/sources/auto-extract', { method: 'POST', body: fd });
            const data = await res.json();
            if (res.ok && data.status === 'success' && data.metadata) {
                const m = data.metadata;
                const tInp = document.getElementById('user-upload-title');
                const aInp = document.getElementById('user-upload-authors');
                const yInp = document.getElementById('user-upload-year');
                const typeSel = document.getElementById('user-upload-type');
                if (tInp && m.title) tInp.value = m.title;
                if (aInp && m.authors_text) aInp.value = m.authors_text;
                if (yInp && m.year) yInp.value = m.year;
                if (typeSel && m.source_type) typeSel.value = m.source_type;
                if (statusEl) statusEl.textContent = `Selesai (${data.model_used}): Judul, penulis, dan tahun otomatis terisi!`;
            } else {
                if (statusEl) statusEl.textContent = data.detail || 'Gagal mendeteksi metadata otomatis.';
            }
        } catch (err) {
            if (statusEl) statusEl.textContent = 'Error terhubung ke 9Router.';
        }
    };

    document.getElementById('user-src-file')?.addEventListener('change', () => {
        if (document.getElementById('user-src-file')?.files?.length) {
            runQwenFileExtract();
        }
    });
    document.getElementById('btn-qwen-extract-file')?.addEventListener('click', runQwenFileExtract);

    // === ADAPTIVE FORM INPUT MANUAL BERDASARKAN JENIS SUMBER (JURNAL / BUKU / PERATURAN) ===
    const syncManualSourceFields = () => {
        const stype = document.getElementById('user-man-type')?.value || 'journal-article';
        const boxJournal = document.getElementById('man-fields-journal');
        const boxBook = document.getElementById('man-fields-book');
        const boxStatute = document.getElementById('man-fields-statute');
        const lblTitle = document.getElementById('lbl-man-title');
        const inpTitle = document.getElementById('user-man-title');
        const lblAuth = document.getElementById('lbl-man-authors');
        const inpAuth = document.getElementById('user-man-authors');
        const lblYear = document.getElementById('lbl-man-year');
        const lblPages = document.getElementById('lbl-man-pages');
        const inpPages = document.getElementById('user-man-pages');
        const inpExcerpt = document.getElementById('user-man-excerpt');

        if (boxJournal) boxJournal.style.display = stype === 'journal-article' ? 'grid' : 'none';
        if (boxBook) boxBook.style.display = stype === 'book' ? 'grid' : 'none';
        if (boxStatute) boxStatute.style.display = stype === 'statute' ? 'grid' : 'none';

        if (stype === 'journal-article') {
            if (lblTitle) lblTitle.textContent = 'Judul Artikel Ilmiah *';
            if (inpTitle) inpTitle.placeholder = 'Judul lengkap artikel jurnal *';
            if (lblAuth) lblAuth.textContent = 'Penulis:';
            if (inpAuth) inpAuth.placeholder = 'Contoh: Ahmad Fauzi; Siti Aminah';
            if (lblYear) lblYear.textContent = 'Tahun Terbit:';
            if (lblPages) lblPages.textContent = 'Rentang Halaman Artikel:';
            if (inpPages) inpPages.placeholder = 'Contoh: 19-32';
            if (inpExcerpt) inpExcerpt.placeholder = 'Tempel intisari temuan, metode, atau kutipan penting dari artikel jurnal ini...';
        } else if (stype === 'book') {
            if (lblTitle) lblTitle.textContent = 'Judul Buku / Kitab / Laporan *';
            if (inpTitle) inpTitle.placeholder = 'Judul lengkap buku, kitab, atau laporan tahunan *';
            if (lblAuth) lblAuth.textContent = 'Penulis / Lembaga:';
            if (inpAuth) inpAuth.placeholder = 'Contoh: Wahbah az-Zuhaili atau PT Indofood CBP Tbk';
            if (lblYear) lblYear.textContent = 'Tahun Terbit:';
            if (lblPages) lblPages.textContent = 'Halaman Dikutip:';
            if (inpPages) inpPages.placeholder = 'Contoh: hlm. 45-48';
            if (inpExcerpt) inpExcerpt.placeholder = 'Tempel definisi teori, konsep kunci, atau kutipan halaman buku ini...';
        } else {
            if (lblTitle) lblTitle.textContent = 'Nama Peraturan / Standar *';
            if (inpTitle) inpTitle.placeholder = 'Contoh: Peraturan OJK Nomor 14/POJK.04/2022 Tahun 2022 *';
            if (lblAuth) lblAuth.textContent = 'Lembaga Penetap:';
            if (inpAuth) inpAuth.placeholder = 'Contoh: Republik Indonesia / OJK / DSAK IAI';
            if (lblYear) lblYear.textContent = 'Tahun Penetapan:';
            if (lblPages) lblPages.textContent = 'Pasal / Paragraf Utama:';
            if (inpPages) inpPages.placeholder = 'Contoh: Pasal 2 ayat (1) atau Paragraf 10-14';
            if (inpExcerpt) inpExcerpt.placeholder = 'Tempel bunyi pasal atau intisari ketentuan peraturan/PSAK/fatwa ini...';
        }
    };
    document.getElementById('user-man-type')?.addEventListener('change', syncManualSourceFields);
    syncManualSourceFields();

    document.getElementById('btn-qwen-extract-url')?.addEventListener('click', async () => {
        const urlInp = document.getElementById('user-man-url');
        const statusEl = document.getElementById('qwen-url-status');
        const urlVal = urlInp?.value.trim() || '';
        if (!urlVal) {
            alert('Tempelkan link URL atau DOI terlebih dahulu.');
            return;
        }
        const btn = document.getElementById('btn-qwen-extract-url');
        if (btn) { btn.disabled = true; btn.textContent = 'Membaca URL...'; }
        if (statusEl) statusEl.textContent = 'Mengambil halaman & mengekstrak metadata via 9Router...';
        try {
            const fd = new FormData();
            fd.append('url', urlVal);
            const res = await fetch('/api/sources/auto-extract', { method: 'POST', body: fd });
            const data = await res.json();
            if (res.ok && data.status === 'success' && data.metadata) {
                const m = data.metadata;
                const typeSel = document.getElementById('user-man-type');
                if (typeSel && m.source_type) {
                    typeSel.value = m.source_type;
                    syncManualSourceFields();
                }
                const tInp = document.getElementById('user-man-title');
                const aInp = document.getElementById('user-man-authors');
                const yInp = document.getElementById('user-man-year');
                const vInp = document.getElementById('user-man-venue');
                const volInp = document.getElementById('user-man-volume');
                const issInp = document.getElementById('user-man-issue');
                const doiInp = document.getElementById('user-man-doi');
                const pBookInp = document.getElementById('user-man-publisher-book');
                const pStatInp = document.getElementById('user-man-publisher-statute');
                const cityInp = document.getElementById('user-man-city');
                const pgInp = document.getElementById('user-man-pages');
                const exInp = document.getElementById('user-man-excerpt');
                if (tInp && m.title) tInp.value = m.title;
                if (aInp && m.authors_text) aInp.value = m.authors_text;
                if (yInp && m.year) yInp.value = m.year;
                if (vInp && (m.venue || (m.source_type === 'journal-article' && m.publisher))) {
                    vInp.value = m.venue || m.publisher;
                }
                if (volInp && m.volume) volInp.value = m.volume;
                if (issInp && m.issue) issInp.value = m.issue;
                if (doiInp && m.doi) doiInp.value = m.doi;
                if (pBookInp && m.publisher) pBookInp.value = m.publisher;
                if (pStatInp && m.publisher) pStatInp.value = m.publisher;
                if (cityInp && m.city) cityInp.value = m.city;
                if (pgInp && m.pages) pgInp.value = m.pages;
                if (exInp && m.excerpt) exInp.value = m.excerpt;
                if (statusEl) statusEl.textContent = `Selesai (${data.model_used}): Seluruh kolom & ringkasan otomatis terisi!`;
            } else {
                if (statusEl) statusEl.textContent = data.detail || 'Gagal mengambil metadata dari URL tersebut.';
            }
        } catch (err) {
            if (statusEl) statusEl.textContent = 'Gagal terhubung ke server / 9Router.';
        } finally {
            if (btn) { btn.disabled = false; btn.textContent = 'Ambil & Deteksi via 9Router'; }
        }
    });

    document.getElementById('user-upload-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fileInp = document.getElementById('user-src-file');
        if (!fileInp?.files?.length) {
            alert('Pilih file PDF, DOCX, atau TXT terlebih dahulu.');
            return;
        }
        const btn = document.getElementById('btn-submit-user-upload');
        if (btn) { btn.disabled = true; btn.textContent = 'Mengunggah & mengekstrak teks...'; }
        try {
            const fd = new FormData();
            fd.append('project_id', String(window.currentProjectId));
            fd.append('title', document.getElementById('user-upload-title')?.value.trim() || '');
            fd.append('authors_text', document.getElementById('user-upload-authors')?.value.trim() || '');
            const yr = document.getElementById('user-upload-year')?.value.trim();
            if (yr) fd.append('year', yr);
            fd.append('source_type', document.getElementById('user-upload-type')?.value || 'journal-article');
            fd.append('file', fileInp.files[0]);

            const res = await fetch('/api/sources/user-upload', { method: 'POST', body: fd });
            const data = await res.json();
            if (!res.ok) {
                alert(data.detail || 'Gagal mengunggah file sumber.');
            } else {
                e.target.reset();
                syncManualSourceFields();
                await refreshSelectedSourcesBox();
                let zMsg = '';
                if (data.source?.id) {
                    const sRes = await syncSourceToActiveManager(data.source.id);
                    zMsg = sRes.message ? `\nStatus ${sRes.label}: ${sRes.message}` : '';
                }
                alert(`Berhasil! File sumber ditambahkan (${data.extracted_chars || 0} karakter teks diekstrak).${zMsg}`);
            }
        } catch (err) {
            alert('Terjadi kesalahan saat mengunggah file.');
        } finally {
            if (btn) { btn.disabled = false; btn.textContent = 'Unggah & Masukkan ke Daftar Sumber'; }
        }
    });

    document.getElementById('user-manual-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const btn = document.getElementById('btn-submit-user-manual');
        if (btn) { btn.disabled = true; btn.textContent = 'Menyimpan sumber...'; }
        try {
            const yrVal = document.getElementById('user-man-year')?.value.trim();
            const stype = document.getElementById('user-man-type')?.value || 'journal-article';
            const pubVal = stype === 'book'
                ? (document.getElementById('user-man-publisher-book')?.value.trim() || null)
                : (stype === 'statute' ? (document.getElementById('user-man-publisher-statute')?.value.trim() || null) : null);
            const payload = {
                project_id: Number(window.currentProjectId),
                source_type: stype,
                title: document.getElementById('user-man-title')?.value.trim() || '',
                authors_text: document.getElementById('user-man-authors')?.value.trim() || '',
                year: yrVal ? Number(yrVal) : null,
                venue: stype === 'journal-article' ? (document.getElementById('user-man-venue')?.value.trim() || null) : null,
                journal_category: stype === 'journal-article' ? (document.getElementById('user-man-journal-cat')?.value.trim() || null) : null,
                doi: stype === 'journal-article' ? (document.getElementById('user-man-doi')?.value.trim() || null) : null,
                volume: stype === 'journal-article' ? (document.getElementById('user-man-volume')?.value.trim() || null) : null,
                issue: stype === 'journal-article' ? (document.getElementById('user-man-issue')?.value.trim() || null) : null,
                city: stype === 'book' ? (document.getElementById('user-man-city')?.value.trim() || null) : null,
                publisher: pubVal,
                pages: document.getElementById('user-man-pages')?.value.trim() || null,
                url: document.getElementById('user-man-url')?.value.trim() || null,
                excerpt: document.getElementById('user-man-excerpt')?.value.trim() || null
            };
            const res = await fetch('/api/sources/user-manual', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (!res.ok) {
                alert(data.detail || 'Gagal menyimpan sumber manual.');
            } else {
                e.target.reset();
                syncManualSourceFields();
                await refreshSelectedSourcesBox();
                let zMsg = '';
                if (data.source?.id) {
                    const sRes = await syncSourceToActiveManager(data.source.id);
                    zMsg = sRes.message ? `\nStatus ${sRes.label}: ${sRes.message}` : '';
                }
                alert(`Sumber manual berhasil ditambahkan!${zMsg}`);
            }
        } catch (err) {
            alert('Terjadi kesalahan saat menyimpan sumber manual.');
        } finally {
            if (btn) { btn.disabled = false; btn.textContent = 'Simpan Sumber Manual'; }
        }
    });

    searchForm?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const query = document.getElementById('query').value;
        const resultsEl = document.getElementById('search-results');
        resultsEl.innerHTML = '<p>Mencari literatur dari multi-database...</p>';

        try {
            const res = await fetch(`/api/projects/${window.currentProjectId}/search/?q=${encodeURIComponent(query)}&limit_per_adapter=20`);
            const results = await res.json();

            window.tempSearchResults = results;
            window.currentSourceFilter = 'all';

            function detectCategory(s) {
                if (s.source_category) return s.source_category;
                const t = (s.type || '').toLowerCase();
                const db = (s.origin_db || '').toLowerCase();
                if (['statute', 'legislation', 'regulation'].includes(t) || ['jdih_bpk', 'peraturan_go_id'].includes(db)) {
                    return 'peraturan';
                }
                if (['book', 'monograph', 'book-chapter', 'reference-book', 'edited-book'].includes(t) || ['bintang_pusnas', 'repo_uinsatu', 'archive_org', 'doab', 'openlibrary', 'google_books', 'crossref_books'].includes(db)) {
                    return 'buku';
                }
                return 'jurnal';
            }

            const jurnalCount = results.filter(s => detectCategory(s) === 'jurnal').length;
            const bukuCount = results.filter(s => detectCategory(s) === 'buku').length;
            const peraturanCount = results.filter(s => detectCategory(s) === 'peraturan').length;

            function renderFilteredList(filterType) {
                window.currentSourceFilter = filterType;
                const listBox = document.getElementById('filtered-results-list');
                if (!listBox) return;

                document.querySelectorAll('.source-filter-btn').forEach(btn => {
                    const active = btn.dataset.filter === filterType;
                    btn.style.background = active ? '#4338ca' : '#e2e8f0';
                    btn.style.color = active ? '#ffffff' : '#334155';
                });

                const mapped = results
                    .map((s, originalIdx) => ({ s, originalIdx, cat: detectCategory(s) }))
                    .filter(item => filterType === 'all' || item.cat === filterType);

                if (mapped.length === 0) {
                    listBox.innerHTML = `<p style="color: #64748b; padding: 12px 0;">Tidak ada sumber pada kategori <strong>${filterType.toUpperCase()}</strong> untuk kata kunci ini.</p>`;
                    return;
                }

                listBox.innerHTML = mapped.map(({ s, originalIdx, cat }) => {
                    const badgeBg = cat === 'peraturan' ? '#dcfce7' : (cat === 'buku' ? '#fef3c7' : '#dbeafe');
                    const badgeColor = cat === 'peraturan' ? '#166534' : (cat === 'buku' ? '#be123c' : '#1e40af');
                    const badgeIcon = cat === 'peraturan'
                        ? '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-2px; margin-right:4px;"><path d="m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="m2 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="M7 21h10"/><path d="M12 3v18"/><path d="M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2"/></svg>'
                        : (cat === 'buku'
                            ? '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-2px; margin-right:4px;"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>'
                            : '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-2px; margin-right:4px;"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>');
                    const badgeLabel = badgeIcon + (cat === 'peraturan' ? 'PERATURAN / UU' : (cat === 'buku' ? 'BUKU' : 'JURNAL'));
                    return `
                        <div style="border-bottom: 1px solid #eee; padding: 10px 0;">
                            <div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 10px;">
                                <div style="max-width: 80%;">
                                    <span style="display: inline-block; font-size: 11px; font-weight: bold; padding: 2px 8px; border-radius: 999px; background: ${badgeBg}; color: ${badgeColor}; margin-bottom: 4px;">
                                        ${badgeLabel}
                                    </span>
                                    <h4 style="margin: 0; font-size: 15px;"><a href="${safeHref(s.url)}" target="_blank" rel="noopener noreferrer">${escHtml(s.title)}</a></h4>
                                    <small style="color: #555;">${escHtml(s.authors && s.authors.length ? s.authors.map(a => a.family || a.given).join(', ') : 'Penulis t.t.')} (${escHtml(s.year || 't.t.')}) | Sumber: <strong>${escHtml(s.origin_db)}</strong>${s.venue ? ` | ${escHtml(s.venue)}` : ''}</small>
                                </div>
                                <button onclick="window.selectSourceItem(${originalIdx})" style="width: auto; padding: 6px 12px; font-size: 13px; background: #28a745; color: white; border: none; cursor: pointer; margin: 0;">Pilih & Sync</button>
                            </div>
                            <div style="margin-top: 5px; background: #f8f9fa; padding: 5px 8px; font-size: 12px; color: #333; border-radius: 4px; display: flex; gap: 12px; align-items: center; flex-wrap: wrap;">
                                <span><strong>Skor Total: ${s.relevance_score || 0}</strong></span>
                                <span>| BM25: ${s.score_breakdown?.bm25_score || 0}</span>
                                <span>| Tahun: ${s.score_breakdown?.recency_score || 0}</span>
                                <span>| Sitasi: ${s.score_breakdown?.citation_score || 0}</span>
                                <span>| Metadata: ${s.score_breakdown?.completeness_score || 0}</span>
                                <span>| OA: ${s.score_breakdown?.open_access_score || 0}</span>
                            </div>
                        </div>
                    `;
                }).join('');
            }

            resultsEl.innerHTML = `
                <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 10px;">
                    <h3 style="margin: 0;">Hasil Pencarian & Ranking Transparan (${results.length} Sumber Unik)</h3>
                    <div style="display: flex; gap: 6px;">
                        <button type="button" class="source-filter-btn" data-filter="all" style="width: auto; padding: 6px 12px; font-size: 13px; border-radius: 6px; margin: 0;">Semua (${results.length})</button>
                        <button type="button" class="source-filter-btn" data-filter="jurnal" style="width: auto; padding: 6px 12px; font-size: 13px; border-radius: 6px; margin: 0;">Jurnal (${jurnalCount})</button>
                        <button type="button" class="source-filter-btn" data-filter="buku" style="width: auto; padding: 6px 12px; font-size: 13px; border-radius: 6px; margin: 0;">Buku (${bukuCount})</button>
                        <button type="button" class="source-filter-btn" data-filter="peraturan" style="width: auto; padding: 6px 12px; font-size: 13px; border-radius: 6px; margin: 0;">Peraturan / UU (${peraturanCount})</button>
                    </div>
                </div>
                <div id="filtered-results-list" style="max-height: 500px; overflow-y: auto; border: 1px solid #ccc; padding: 10px; background: #fff;"></div>
                <button id="goto-outline" style="margin-top: 1rem; background: #007bff; color: white; padding: 10px 20px; border: none; cursor: pointer;">Lanjut ke Outline & Penulisan</button>
            `;

            document.querySelectorAll('.source-filter-btn').forEach(btn => {
                btn.addEventListener('click', () => renderFilteredList(btn.dataset.filter));
            });
            renderFilteredList('all');

            document.getElementById('goto-outline')?.addEventListener('click', () => {
                const mainEl = document.querySelector('.app-main');
                syncTopNavbar();
                            mainEl.innerHTML = renderOutlineUI(window.currentProjectId);
                initOutline();
            });
        } catch (err) {
            resultsEl.innerHTML = '<p style="color: red;">Gagal mengambil hasil pencarian.</p>';
        }
    });
}

window.selectedSourcesCache = window.selectedSourcesCache || [];

window.selectSourceItem = async function(idx) {
    const s = window.tempSearchResults[idx];
    const res = await fetch(`/api/sources/`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(s)
    });
    const savedSource = await res.json();
    const sourceId = savedSource.id;

    await fetch(`/api/projects/${window.currentProjectId}/sources/${sourceId}/select`, {
        method: 'POST'
    });

    if (!window.selectedSourcesCache.some(item => item.title === s.title)) {
        window.selectedSourcesCache.push(s);
    }

    let listContainer = document.getElementById('selected-sources-container');
    if (!listContainer) {
        const resultsEl = document.getElementById('search-results');
        const div = document.createElement('div');
        div.id = 'selected-sources-container';
        div.style.cssText = 'margin-top: 1.5rem; padding: 10px; background: #eef9ff; border: 1px solid #bce8f1;';
        div.innerHTML = '<h4>Daftar Sumber Terpilih:</h4><ul id="selected-sources-list" style="margin: 0; padding-left: 20px;"></ul>';
        resultsEl.appendChild(div);
        listContainer = div;
    }

    const listEl = document.getElementById('selected-sources-list');
    listEl.innerHTML = window.selectedSourcesCache.map(item => `<li><strong>${item.title}</strong> (${item.year || 't.t.'})</li>`).join('');

    const activeCm = (window.activeProjectMeta?.citation_manager || 'zotero').toLowerCase() === 'mendeley' ? 'mendeley' : 'zotero';
    const mgrLabel = activeCm === 'mendeley' ? 'Mendeley' : 'Zotero';
    const syncEndpoint = activeCm === 'mendeley'
        ? `/api/projects/${window.currentProjectId}/export/sync/mendeley?source_id=${sourceId}`
        : `/api/projects/${window.currentProjectId}/export/sync/zotero?mode=auto&source_id=${sourceId}`;
    try {
        const syncRes = await fetch(syncEndpoint, { method: 'POST' });
        const syncData = await syncRes.json();
        if (syncData.status === 'ok') {
            alert(`Sukses (${mgrLabel}): ${syncData.message}`);
        } else {
            alert(`Sumber tersimpan di proyek, namun ${mgrLabel} belum tersinkron: ${syncData.message}`);
        }
    } catch (err) {
        alert(`Sumber terpilih & disimpan ke proyek, tapi gagal menghubungi server sync ${mgrLabel}.`);
    }
};


// Ekspos fungsi modul ke global window agar dapat dipanggil lintas modul & HTML
window.buildKeywordSuggestions = buildKeywordSuggestions;
window.initSearch = initSearch;
