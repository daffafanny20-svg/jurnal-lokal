// ============================================================================
// Modul 3: Penyusunan Outline, Penulisan Per Bab & AI Judge
// ============================================================================
import { renderProjectForm } from '../views/project.js?v=2026120421';
import { renderSearchUI } from '../views/search.js?v=2026120801';
import { renderOutlineUI } from '../views/outline.js?v=2026120802';

const _escOutHtml = (s) => String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');

// Shared global bridge agar fungsi & state lintas modul ES tetap sinkron
window.AppState = window.AppState || {};

function initOutline() {
    initResearchInputsPanel();
    initProjectCompletionPanel();
    initProjectMetadataEditor();
    initQaReportPanel();
    const toggleOutlineRq = document.getElementById('toggle-outline-rq');
    const outlineRqPanel = document.getElementById('outline-rq-panel');
    const outlineRqInputs = Array.from(document.querySelectorAll('.outline-rq-input'));

    if (outlineRqInputs.length > 0 && window.currentResearchQuestions.length > 0) {
        window.currentResearchQuestions.forEach((val, idx) => {
            if (outlineRqInputs[idx]) outlineRqInputs[idx].value = val;
        });
        if (outlineRqPanel) outlineRqPanel.style.display = 'block';
    }

    toggleOutlineRq?.addEventListener('click', () => {
        if (outlineRqPanel) {
            outlineRqPanel.style.display = outlineRqPanel.style.display === 'none' ? 'block' : 'none';
        }
    });

    document.getElementById('save-outline-rq')?.addEventListener('click', async () => {
        const updatedRqs = outlineRqInputs.map(inp => inp.value.trim()).filter(Boolean).slice(0, 5);
        const res = await fetch(`/api/projects/${window.currentProjectId}/research-questions`, {
            method: 'PATCH',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ research_questions: updatedRqs })
        });
        if (res.ok) {
            window.currentResearchQuestions = updatedRqs;
            alert(updatedRqs.length > 0
                ? `Berhasil menyimpan ${updatedRqs.length} rumusan masalah kustom. Seluruh bab akan mengacu pada rumusan ini & sumber terpilih.`
                : 'Rumusan masalah dikosongkan. AI akan menyusun rumusan masalah secara otomatis.');
        } else {
            alert('Gagal menyimpan rumusan masalah.');
        }
    });

    const btnOutline = document.getElementById('generate-outline');
    if (!btnOutline || btnOutline.dataset.bound === 'true') return;
    btnOutline.dataset.bound = 'true';
    window.syncAIEngineSelectors?.();

    const syncOutlineCitationModeUI = async () => {
        let cm = (window.activeProjectMeta?.citation_manager || '').toLowerCase();
        if (!cm && window.currentProjectId) {
            try {
                const pRes = await fetch(`/api/projects/${window.currentProjectId}`);
                if (pRes.ok) {
                    const pData = await pRes.json();
                    cm = (pData.citation_manager || pData.project_settings?.citation_manager || 'zotero').toLowerCase();
                    window.activeProjectMeta = window.activeProjectMeta || {};
                    window.activeProjectMeta.citation_manager = cm;
                }
            } catch (_) {}
        }
        const isMendeley = cm === 'mendeley';
        const docxLink = document.getElementById('export-docx');
        if (docxLink) {
            docxLink.textContent = isMendeley
                ? 'Download Word (.docx) · Mendeley'
                : 'Download Word (.docx) · Zotero';
        }
        const audioLbl = document.querySelector('label[for="ri-audio-zotero"] strong');
        if (audioLbl) {
            audioLbl.textContent = isMendeley
                ? 'Otomatis kirim ke Mendeley (format Newspaper Article)'
                : 'Otomatis kirim ke Zotero (format Newspaper Article)';
        }
    };
    syncOutlineCitationModeUI();

    ['export-docx'].forEach((expId) => {
        const expEl = document.getElementById(expId);
        if (!expEl || expEl.dataset.authDownloadBound === 'true') return;
        expEl.dataset.authDownloadBound = 'true';
        expEl.addEventListener('click', async (e) => {
            const href = expEl.getAttribute('href');
            if (!href || href === '#') return;
            e.preventDefault();
            const origText = expEl.textContent;
            expEl.textContent = 'Mengunduh...';
            try {
                const res = await fetch(href);
                if (!res.ok) {
                    const errTxt = await res.text().catch(() => '');
                    alert(`Gagal mengunduh dokumen (${res.status}): ${errTxt || 'Periksa sesi login Anda.'}`);
                    return;
                }
                const blob = await res.blob();
                const objUrl = URL.createObjectURL(blob);
                const tmp = document.createElement('a');
                tmp.href = objUrl;
                tmp.download = `skripsiku_proyek_${window.currentProjectId || 'export'}.docx`;
                document.body.appendChild(tmp);
                tmp.click();
                tmp.remove();
                setTimeout(() => URL.revokeObjectURL(objUrl), 5000);
            } catch (err) {
                alert(`Gagal terhubung ke server: ${err.message}`);
            } finally {
                expEl.textContent = origText;
            }
        });
    });

    let hasExistingDrafts = false;

    function mountOutlineWorkspace(outlineNodes) {
        let stepperEl = document.getElementById('outline-stepper') || document.getElementById('outline-container');
        let workspaceEl = document.getElementById('active-chapter-workspace') || document.getElementById('writing-container');

        if (!stepperEl) {
            stepperEl = document.createElement('div');
            stepperEl.id = 'outline-stepper';
            stepperEl.style.marginTop = '1.25rem';
            btnOutline.insertAdjacentElement('afterend', stepperEl);
        }
        if (!workspaceEl) {
            workspaceEl = document.createElement('div');
            workspaceEl.id = 'active-chapter-workspace';
            workspaceEl.style.marginTop = '1.5rem';
            stepperEl.insertAdjacentElement('afterend', workspaceEl);
        }

        // Pulihkan status tiap bab dari database (confirmed / review / ready / locked)
        let firstUnconfirmedIdx = -1;
        const chapterState = outlineNodes.map((node, index) => {
            const savedMd = String(node.content_md || '');
            const hasText = savedMd.trim().length > 0;
            const rawSt = String(node.status || '').toLowerCase();
            let mappedStatus = 'locked';

            if (rawSt === 'confirmed' || rawSt === 'done' || rawSt === 'completed') {
                mappedStatus = 'confirmed';
            } else if (hasText || rawSt === 'review' || rawSt === 'draft') {
                mappedStatus = 'review';
                if (firstUnconfirmedIdx === -1) firstUnconfirmedIdx = index;
            } else if (firstUnconfirmedIdx === -1) {
                mappedStatus = 'ready';
                firstUnconfirmedIdx = index;
            } else {
                mappedStatus = 'locked';
            }

            return {
                ...node,
                index,
                status: mappedStatus,
                content_md: savedMd,
                warnings: [],
                judge_report: null
            };
        });

        // Jika semua bab sudah terkonfirmasi, buka bab terakhir agar tetap bisa ditinjau/diedit
        let activeIdx = firstUnconfirmedIdx !== -1 ? firstUnconfirmedIdx : Math.max(0, chapterState.length - 1);

        hasExistingDrafts = chapterState.some(c => (c.content_md || '').trim().length > 0);
        if (hasExistingDrafts) {
            btnOutline.textContent = 'Reset & Susun Ulang Outline (Hapus Draf Bab)';
            btnOutline.style.background = '#be123c';
        } else {
            btnOutline.textContent = 'Buat Outline Sesuai Pedoman';
            btnOutline.style.background = '';
        }

        function getDocTypeProfile() {
            const cached = (window.__skripsikuProjectsCache || []).find(x => Number(x.id) === Number(window.currentProjectId));
            const dt = String(window.activeProjectMeta?.doc_type || cached?.doc_type || 'skripsi').toLowerCase().trim();
            if (dt === 'jurnal') {
                return {
                    docType: 'jurnal',
                    unitLabel: 'Bagian Jurnal',
                    addBtnLabel: '+ Tambah Bagian Jurnal',
                    titlePlaceholder: 'Contoh: TINJAUAN LITERATUR / DISKUSI LANJUTAN',
                    guidancePlaceholder: 'Panduan singkat isi bagian (opsional)',
                    kindOptions: [
                        { value: 'abstract', label: 'Abstrak (abstract)' },
                        { value: 'introduction', label: 'Pendahuluan (introduction)' },
                        { value: 'literature_review', label: 'Tinjauan Literatur (literature_review)' },
                        { value: 'methodology', label: 'Metode (methodology)' },
                        { value: 'discussion', label: 'Hasil & Pembahasan (discussion)' },
                        { value: 'conclusion', label: 'Simpulan (conclusion)' },
                        { value: 'body', label: 'Bagian Tambahan (body)' },
                    ],
                    revisePlaceholder: 'Contoh: Pertajam analisis pasal & bedah putusan pada sub-judul kedua tanpa mengubah paragraf pertama...',
                    quickPrompts: [
                        'Pertajam analisis pasal & putusan konkret dari sumber terpilih',
                        'Perkuat sintesis literatur dengan footnote tanpa bodynote',
                        'Padatkan kalimat agar lebih analitis sesuai gaya jurnal IMRaD',
                    ],
                };
            }
            if (dt === 'makalah') {
                return {
                    docType: 'makalah',
                    unitLabel: 'Bab Makalah',
                    addBtnLabel: '+ Tambah Bab Makalah',
                    titlePlaceholder: 'Contoh: BAB II TINJAUAN PUSTAKA',
                    guidancePlaceholder: 'Contoh: A. Pengertian, B. Dasar Hukum, C. Analisis',
                    kindOptions: [
                        { value: 'introduction', label: 'Pendahuluan (introduction)' },
                        { value: 'literature_review', label: 'Tinjauan Pustaka (literature_review)' },
                        { value: 'discussion', label: 'Pembahasan (discussion)' },
                        { value: 'conclusion', label: 'Penutup (conclusion)' },
                        { value: 'body', label: 'Bab Tambahan (body)' },
                    ],
                    revisePlaceholder: 'Contoh: Tambahkan analisis Pasal 185 KHI pada sub-bab B tanpa mengubah sub-bab A...',
                    quickPrompts: [
                        'Perdalam pembahasan agar menjawab seluruh Rumusan Masalah',
                        'Tambahkan dasar pasal/regulasi yang relevan pada sub-bab ini',
                        'Ubah poin-poin menjadi paragraf naratif mengalir tanpa bullet',
                    ],
                };
            }
            return {
                docType: 'skripsi',
                unitLabel: 'Bab Skripsi',
                addBtnLabel: '+ Tambah Bab Skripsi',
                titlePlaceholder: 'Contoh: BAB III KAJIAN TEORETIS LANJUTAN',
                guidancePlaceholder: 'Contoh: 3.1 Konsep Utama, 3.2 Kerangka Normatif',
                kindOptions: [
                    { value: 'introduction', label: 'Bab I Pendahuluan (introduction)' },
                    { value: 'literature_review', label: 'Bab II Tinjauan Pustaka (literature_review)' },
                    { value: 'methodology', label: 'Bab III Metode Penelitian (methodology)' },
                    { value: 'discussion', label: 'Bab IV Hasil & Pembahasan (discussion)' },
                    { value: 'conclusion', label: 'Bab V Penutup (conclusion)' },
                    { value: 'body', label: 'Bab Tambahan (body)' },
                ],
                revisePlaceholder: 'Contoh: Tambahkan analisis Pasal 185 KHI & perbandingan doktrin pada sub-bab 4.2 tanpa mengubah paragraf pertama...',
                quickPrompts: [
                    'Perdalam analisis kerangka teori dan pasal hukum terkait',
                    'Tambahkan perbandingan doktrin dengan footnote sumber terpilih',
                    'Perluas uraian pembahasan sebanyak 2-3 paragraf analitis',
                ],
            };
        }

        async function reloadOutlineFromServer(keepNodeId = null) {
            try {
                const res = await fetch(`/api/projects/${window.currentProjectId}/outline/`);
                if (res.ok) {
                    const updatedNodes = await res.json();
                    if (Array.isArray(updatedNodes) && updatedNodes.length > 0) {
                        mountOutlineWorkspace(updatedNodes);
                        if (keepNodeId) {
                            const targetEl = document.querySelector(`.stepper-item[data-node-id="${keepNodeId}"]`);
                            targetEl?.click();
                        }
                    } else {
                        stepperEl.innerHTML = '<p style="color:#64748b;">Outline kosong. Klik tombol Buat Outline atau Tambah Bagian.</p>';
                        workspaceEl.innerHTML = '';
                    }
                }
            } catch (e) {}
        }

        let autoSaveTimer = null;

        async function createChapterSnapshot(ch, label) {
            const txt = String(ch?.content_md || '');
            if (!txt.trim() || !window.currentProjectId || !ch?.id) return;
            try {
                await fetch(`/api/projects/${window.currentProjectId}/generate/sections/${ch.id}/snapshots`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ content_md: txt, label: label || 'Snapshot' })
                });
            } catch (e) {}
        }

        async function loadChapterSnapshots(ch) {
            const listEl = document.getElementById('chapter-snapshots-list');
            const countEl = document.getElementById('chapter-snapshots-count');
            if (!listEl || !window.currentProjectId || !ch?.id) return;
            try {
                const res = await fetch(`/api/projects/${window.currentProjectId}/generate/sections/${ch.id}/snapshots`);
                if (!res.ok) return;
                const data = await res.json();
                const snaps = Array.isArray(data.snapshots) ? data.snapshots : [];
                if (countEl) countEl.textContent = String(snaps.length);
                if (snaps.length === 0) {
                    listEl.innerHTML = '<div style="font-size:12px; color:#64748b;">Belum ada riwayat versi tersimpan untuk bab ini. Versi lama akan direkam otomatis saat Anda menyimpan suntingan atau menjalankan Tulis Ulang / Humanize / AI Judge.</div>';
                    return;
                }
                listEl.innerHTML = snaps.map(sn => `
                    <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; padding:8px 10px; background:#fff; border:1px solid #e2e8f0; border-radius:6px;">
                        <div style="min-width:0; flex:1;">
                            <div style="font-size:12.5px; font-weight:700; color:#334155;">${_escOutHtml(sn.label)} <span style="font-weight:500; color:#64748b;">&bull; ${_escOutHtml(sn.created_at)} &bull; ${_escOutHtml(sn.word_count)} kata</span></div>
                            <div style="font-size:11.5px; color:#64748b; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${_escOutHtml(sn.preview || '')}</div>
                        </div>
                        <button type="button" class="btn-restore-snapshot" data-snap-id="${_escOutHtml(sn.id)}" style="width:auto; margin:0; padding:5px 10px; font-size:12px; background:#0284c7; color:#fff; white-space:nowrap;">
                            Pulihkan
                        </button>
                    </div>
                `).join('');

                listEl.querySelectorAll('.btn-restore-snapshot').forEach(btn => {
                    btn.addEventListener('click', async () => {
                        const snapId = btn.dataset.snapId;
                        if (!confirm('Pulihkan versi ini ke editor bab? Draf saat ini akan dicadangkan otomatis sebelum dipulihkan.')) return;
                        btn.disabled = true;
                        btn.textContent = 'Memulihkan...';
                        try {
                            const rRes = await fetch(`/api/projects/${window.currentProjectId}/generate/sections/${ch.id}/snapshots/${snapId}/restore`, {
                                method: 'POST'
                            });
                            if (!rRes.ok) {
                                alert(`Gagal memulihkan versi (${rRes.status})`);
                                return;
                            }
                            const rData = await rRes.json();
                            ch.content_md = rData.content_md || ch.content_md;
                            renderStepper();
                            renderActiveChapter();
                        } catch (err) {
                            alert(`Gagal memulihkan versi: ${err.message}`);
                        }
                    });
                });
            } catch (e) {}
        }

        function countWords(text) {
            const clean = (text || '').trim();
            return clean ? clean.split(/\s+/).length : 0;
        }

        function renderStepper() {
            const profile = getDocTypeProfile();
            const badgeMap = {
                locked: { label: 'Terkunci', bg: '#e2e8f0', color: '#64748b' },
                ready: { label: 'Siap Ditulis', bg: '#dbeafe', color: '#4338ca' },
                generating: { label: 'Menulis...', bg: '#fef3c7', color: '#be123c' },
                review: { label: 'Draf Tersimpan (Tinjau)', bg: '#ffedd5', color: '#c2410c' },
                confirmed: { label: 'Terkonfirmasi ?', bg: '#dcfce7', color: '#047857' }
            };

            stepperEl.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
                    <h3 style="margin:0;">Progres Penulisan (${chapterState.filter(c => c.status === 'confirmed').length}/${chapterState.length} ${profile.unitLabel} Dikonfirmasi)</h3>
                    <button type="button" id="btn-toggle-add-node" style="width:auto; margin:0; padding:6px 12px; font-size:12.5px; background:#4f46e5; color:#fff; border-radius:6px;">
                        ${profile.addBtnLabel}
                    </button>
                </div>

                <div id="add-outline-node-form" style="display:none; margin-bottom:12px; padding:12px; background:#f0fdfa; border:1px solid #99f6e4; border-radius:8px;">
                    <strong style="font-size:13px; color:#4f46e5; display:block; margin-bottom:8px;">Tambah ${profile.unitLabel} Baru</strong>
                    <div style="display:grid; grid-template-columns:1.5fr 1fr; gap:8px; margin-bottom:8px;">
                        <input type="text" id="new-node-title" placeholder="${profile.titlePlaceholder}" style="margin:0; background:#fff; font-size:13px;">
                        <select id="new-node-kind" style="margin:0; background:#fff; font-size:13px;">
                            ${profile.kindOptions.map(o => `<option value="${o.value}">${o.label}</option>`).join('')}
                        </select>
                    </div>
                    <input type="text" id="new-node-guidance" placeholder="${profile.guidancePlaceholder}" style="margin:0 0 8px 0; background:#fff; font-size:13px;">
                    <div style="display:flex; gap:8px;">
                        <button type="button" id="btn-submit-new-node" style="width:auto; margin:0; padding:7px 14px; font-size:12.5px; background:#4f46e5; color:#fff;">Simpan ${profile.unitLabel}</button>
                        <button type="button" id="btn-cancel-new-node" style="width:auto; margin:0; padding:7px 12px; font-size:12.5px; background:#e2e8f0; color:#475569;">Batal</button>
                    </div>
                </div>

                <div id="edit-outline-node-form" style="display:none; margin-bottom:12px; padding:12px; background:#eff6ff; border:1px solid #93c5fd; border-radius:8px;">
                    <strong style="font-size:13px; color:#4338ca; display:block; margin-bottom:8px;">Edit ${profile.unitLabel}</strong>
                    <input type="hidden" id="edit-node-id">
                    <div style="display:grid; grid-template-columns:1.5fr 1fr; gap:8px; margin-bottom:8px;">
                        <input type="text" id="edit-node-title" placeholder="Judul bagian/bab" style="margin:0; background:#fff; font-size:13px;">
                        <select id="edit-node-kind" style="margin:0; background:#fff; font-size:13px;">
                            ${profile.kindOptions.map(o => `<option value="${o.value}">${o.label}</option>`).join('')}
                        </select>
                    </div>
                    <input type="text" id="edit-node-guidance" placeholder="Panduan isi / sub-bab" style="margin:0 0 8px 0; background:#fff; font-size:13px;">
                    <div style="display:flex; gap:8px;">
                        <button type="button" id="btn-submit-edit-node" style="width:auto; margin:0; padding:7px 14px; font-size:12.5px; background:#4f46e5; color:#fff;">Simpan Perubahan</button>
                        <button type="button" id="btn-cancel-edit-node" style="width:auto; margin:0; padding:7px 12px; font-size:12.5px; background:#e2e8f0; color:#475569;">Batal</button>
                    </div>
                </div>

                <div style="display: flex; flex-direction: column; gap: 8px;">
                    ${chapterState.map((ch, idx) => {
                        const badge = badgeMap[ch.status] || badgeMap.ready;
                        const isActive = idx === activeIdx;
                        const canOpen = ch.status !== 'locked';
                        const wc = countWords(ch.content_md);
                        return `
                            <div data-idx="${idx}" data-node-id="${ch.id}" class="stepper-item" style="
                                display: flex; justify-content: space-between; align-items: center; gap: 10px;
                                padding: 10px 14px; border-radius: 6px;
                                border: ${isActive ? '2px solid #4f46e5' : '1px solid #cbd5e1'};
                                background: ${isActive ? '#eff6ff' : '#ffffff'};
                                cursor: ${canOpen ? 'pointer' : 'not-allowed'};
                                opacity: ${ch.status === 'locked' ? '0.68' : '1'};
                            ">
                                <div style="flex:1; min-width:0;">
                                    <strong>${_escOutHtml(ch.title)}</strong> ${wc > 0 ? `<span style="font-size:11.5px; color:#4f46e5; font-weight:600;">(${wc} kata tersimpan)</span>` : ''}
                                    <div style="font-size: 12px; color: #475569;">${_escOutHtml(ch.guidance || '')}</div>
                                </div>
                                <div style="display:flex; align-items:center; gap:6px; flex-shrink:0;">
                                    <span style="font-size: 12px; font-weight: bold; padding: 4px 10px; border-radius: 999px; background: ${badge.bg}; color: ${badge.color}; white-space: nowrap;">
                                        ${badge.label}
                                    </span>
                                    <button type="button" class="btn-edit-outline-node" data-idx="${idx}" title="Edit Judul &amp; Panduan" style="width:auto; margin:0; padding:4px 8px; font-size:11.5px; background:#e2e8f0; color:#334155; border-radius:4px;">Edit</button>
                                    <button type="button" class="btn-del-outline-node" data-idx="${idx}" title="Hapus Bagian" style="width:auto; margin:0; padding:4px 8px; font-size:11.5px; background:#fee2e2; color:#b91c1c; border-radius:4px;">Hapus</button>
                                </div>
                            </div>
                        `;
                    }).join('')}
                </div>
            `;

            // Bind Tambah Node Outline
            const addForm = document.getElementById('add-outline-node-form');
            const editForm = document.getElementById('edit-outline-node-form');
            document.getElementById('btn-toggle-add-node')?.addEventListener('click', () => {
                if (editForm) editForm.style.display = 'none';
                if (addForm) addForm.style.display = addForm.style.display === 'none' ? 'block' : 'none';
            });
            document.getElementById('btn-cancel-new-node')?.addEventListener('click', () => {
                if (addForm) addForm.style.display = 'none';
            });
            document.getElementById('btn-submit-new-node')?.addEventListener('click', async () => {
                const titleVal = (document.getElementById('new-node-title')?.value || '').trim();
                const kindVal = document.getElementById('new-node-kind')?.value || 'body';
                const guidanceVal = (document.getElementById('new-node-guidance')?.value || '').trim();
                if (!titleVal) {
                    alert('Judul bagian/bab tidak boleh kosong.');
                    return;
                }
                const res = await fetch(`/api/projects/${window.currentProjectId}/outline/`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ title: titleVal, kind: kindVal, guidance: guidanceVal })
                });
                if (!res.ok) {
                    alert(`Gagal menambah bagian outline (${res.status})`);
                    return;
                }
                const created = await res.json();
                await reloadOutlineFromServer(created.id);
            });

            // Bind Edit Node Outline
            document.getElementById('btn-cancel-edit-node')?.addEventListener('click', () => {
                if (editForm) editForm.style.display = 'none';
            });
            document.getElementById('btn-submit-edit-node')?.addEventListener('click', async () => {
                const nodeId = Number(document.getElementById('edit-node-id')?.value || 0);
                const titleVal = (document.getElementById('edit-node-title')?.value || '').trim();
                const kindVal = document.getElementById('edit-node-kind')?.value || 'body';
                const guidanceVal = (document.getElementById('edit-node-guidance')?.value || '').trim();
                if (!nodeId || !titleVal) {
                    alert('Judul bagian/bab tidak boleh kosong.');
                    return;
                }
                const res = await fetch(`/api/projects/${window.currentProjectId}/outline/${nodeId}`, {
                    method: 'PATCH',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ title: titleVal, kind: kindVal, guidance: guidanceVal })
                });
                if (!res.ok) {
                    alert(`Gagal menyimpan perubahan outline (${res.status})`);
                    return;
                }
                const updated = await res.json();
                const targetCh = chapterState.find(x => Number(x.id) === nodeId);
                if (targetCh) {
                    targetCh.title = updated.title;
                    targetCh.kind = updated.kind;
                    targetCh.guidance = updated.guidance;
                }
                renderStepper();
                renderActiveChapter();
            });

            stepperEl.querySelectorAll('.btn-edit-outline-node').forEach(btn => {
                btn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    const idx = Number(btn.dataset.idx);
                    const ch = chapterState[idx];
                    if (!ch || !editForm) return;
                    if (addForm) addForm.style.display = 'none';
                    editForm.style.display = 'block';
                    document.getElementById('edit-node-id').value = String(ch.id);
                    document.getElementById('edit-node-title').value = ch.title || '';
                    document.getElementById('edit-node-guidance').value = ch.guidance || '';
                    const kindSel = document.getElementById('edit-node-kind');
                    if (kindSel && ch.kind) kindSel.value = ch.kind;
                });
            });

            stepperEl.querySelectorAll('.btn-del-outline-node').forEach(btn => {
                btn.addEventListener('click', async (e) => {
                    e.stopPropagation();
                    const idx = Number(btn.dataset.idx);
                    const ch = chapterState[idx];
                    if (!ch) return;
                    if (chapterState.length <= 1) {
                        alert('Minimal harus ada 1 bagian/bab dalam outline.');
                        return;
                    }
                    const wc = countWords(ch.content_md);
                    const msg = wc > 0
                        ? `Hapus "${ch.title}" beserta ${wc} kata draf yang tersimpan di dalamnya?`
                        : `Hapus "${ch.title}" dari outline?`;
                    if (!confirm(msg)) return;
                    const res = await fetch(`/api/projects/${window.currentProjectId}/outline/${ch.id}`, {
                        method: 'DELETE'
                    });
                    if (!res.ok) {
                        alert(`Gagal menghapus bagian outline (${res.status})`);
                        return;
                    }
                    await reloadOutlineFromServer();
                });
            });

            stepperEl.querySelectorAll('.stepper-item').forEach(el => {
                el.addEventListener('click', () => {
                    const idx = Number(el.dataset.idx);
                    if (chapterState[idx].status !== 'locked') {
                        activeIdx = idx;
                        renderStepper();
                        renderActiveChapter();
                    }
                });
            });
        }

        async function runGenerateChapter(idx) {
            const ch = chapterState[idx];
            ch.status = 'generating';
            renderStepper();
            renderActiveChapter();

            try {
                const genRes = await fetch(`/api/projects/${window.currentProjectId}/generate/`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        node_id: Number(ch.id),
                        ai_engine: window.getSelectedAIEngine ? window.getSelectedAIEngine() : 'standard'
                    })
                });
                if (!genRes.ok) {
                    const errDetail = await genRes.text();
                    ch.content_md = `[ERROR SERVER ${genRes.status}]: ${errDetail}`;
                    ch.status = 'review';
                    renderStepper();
                    renderActiveChapter();
                    return;
                }
                const data = await genRes.json();
                ch.content_md = data.content_md || '[Output AI kosong - coba tekan Tulis Ulang Bab Ini]';
                ch.warnings = data.warnings || [];
                ch.status = 'review';
                hasExistingDrafts = true;
                btnOutline.textContent = 'Reset & Susun Ulang Outline (Hapus Draf Bab)';
                btnOutline.style.background = '#be123c';
            } catch (err) {
                ch.content_md = `[Gagal menghubungi server: ${err.message}]`;
                ch.status = 'review';
            }

            renderStepper();
            renderActiveChapter();
        }

        async function saveChapterRevision(idx, silent = false) {
            const ch = chapterState[idx];
            const textarea = document.getElementById('active-chapter-editor');
            if (!textarea) return;
            ch.content_md = textarea.value;

            const resSave = await fetch(`/api/projects/${window.currentProjectId}/generate/sections/${ch.id}`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ content_md: ch.content_md })
            });
            if (!resSave.ok) {
                alert(`Gagal menyimpan perubahan (${resSave.status})`);
                return;
            }
            if (!silent) {
                alert(`Perubahan pada ${ch.title} berhasil disimpan.`);
            }
        }

        function renderActiveChapter() {
            const ch = chapterState[activeIdx];
            const nextCh = chapterState[activeIdx + 1];

            if (ch.status === 'ready') {
                workspaceEl.innerHTML = `
                    <div style="border: 1px solid #93c5fd; background: #f8fafc; padding: 1.25rem; border-radius: 8px;">
                        <h3 style="margin-top: 0;">Tahap ${activeIdx + 1} dari ${chapterState.length}: ${_escOutHtml(ch.title)}</h3>
                        <p style="font-size: 14px; color: #475569;"><strong>Panduan Pedoman:</strong> ${_escOutHtml(ch.guidance || '-')}</p>
                        <button id="btn-generate-current" style="background: #4f46e5; color: white; padding: 12px; font-size: 15px;">
                            Mulai Tulis ${_escOutHtml(ch.title)}
                        </button>
                    </div>
                `;
                if (typeof window.syncAIEngineSelectors === 'function') window.syncAIEngineSelectors();
                document.getElementById('btn-generate-current')?.addEventListener('click', () => runGenerateChapter(activeIdx));
                return;
            }

            if (ch.status === 'generating') {
                workspaceEl.innerHTML = `
                    <div style="border: 1px solid #fcd34d; background: #fffbeb; padding: 1.5rem; border-radius: 8px;">
                        <h3 style="margin-top: 0; color: #be123c;">Sedang Menulis ${ch.title}...</h3>
                        <p style="margin-bottom: 0; color: #78350f;">
                            9Router AI sedang menyusun naskah. Mohon tunggu 20–90 detik dan jangan tutup halaman ini.
                        </p>
                    </div>
                `;
                return;
            }

            const warningHtml = (ch.warnings && ch.warnings.length > 0)
                ? `<div style="background: #fef2f2; border: 1px solid #fecaca; color: #991b1b; padding: 8px 12px; border-radius: 4px; margin-bottom: 10px; font-size: 13px;">${ch.warnings.join('<br>')}</div>`
                : '';

            const nextButtonLabel = nextCh
                ? `Konfirmasi ${ch.title} & Lanjut ke ${nextCh.title} &rarr;`
                : `Konfirmasi ${ch.title} & Selesaikan Naskah &check;`;

            workspaceEl.innerHTML = `
                <div style="border: 1px solid #cbd5e1; background: #ffffff; padding: 1.25rem; border-radius: 8px;">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                        <h3 style="margin: 0;">Hasil Draf: ${ch.title}</h3>
                        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
                            <span id="autosave-status" style="font-size: 12px; color: #64748b;"></span>
                            <span id="word-counter" style="font-size: 13px; color: #475569; font-weight: bold;">
                                ${countWords(ch.content_md)} kata
                            </span>
                        </div>
                    </div>
                    ${warningHtml}
                    <textarea id="active-chapter-editor" rows="16" style="width: 100%; box-sizing: border-box; padding: 12px; font-family: inherit; font-size: 14px; line-height: 1.65; border: 1px solid #94a3b8; border-radius: 6px;">${ch.content_md}</textarea>

                    ${(() => {
                        if (!ch.judge_report) {
                            return '<div id="judge-report-box" style="display: none; margin-top: 12px; padding: 12px; border-radius: 6px; border: 1px solid #c4b5fd; background: #f5f3ff;"></div>';
                        }
                        const jr = ch.judge_report;
                        const isPass = jr.verdict === 'LULUS' || jr.score >= 92;
                        const badgeBg = isPass ? '#dcfce7' : '#fef3c7';
                        const badgeColor = isPass ? '#166534' : '#be123c';
                        const autoNote = jr.auto_applied
                            ? '<span style="font-size: 12px; color: #4338ca; font-weight: 600;">? Perbaikan otomatis telah diterapkan ke draf di atas</span>'
                            : '<span style="font-size: 12px; color: #047857; font-weight: 600;">? Lolos standar kualitas tanpa perlu revisi besar</span>';
                        return `
                            <div id="judge-report-box" style="display: block; margin-top: 12px; padding: 12px; border-radius: 6px; border: 1px solid #c4b5fd; background: #f5f3ff;">
                                <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 6px;">
                                    <strong style="color: #4c1d95;">Auto-Judge (${jr.judge_model})</strong>
                                    <span style="padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: bold; background: ${badgeBg}; color: ${badgeColor};">
                                        Skor: ${jr.score}/100 (${jr.verdict})
                                    </span>
                                </div>
                                <div style="margin-bottom: 6px;">${autoNote}</div>
                                <ul style="margin: 0; padding-left: 18px; font-size: 13px; color: #475569;">
                                    ${(jr.issues || []).map(it => `<li>${it}</li>`).join('')}
                                </ul>
                            </div>
                        `;
                    })()}

                    ${(() => {
                        const prof = getDocTypeProfile();
                        return `
                            <div id="custom-revise-box" style="margin-top: 12px; padding: 12px; background: #f0f9ff; border: 1px solid #bae6fd; border-radius: 6px;">
                                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; margin-bottom:6px;">
                                    <strong style="font-size: 13px; color: #0369a1;">Revisi Terarah Berbasis Instruksi (${prof.docType.toUpperCase()})</strong>
                                    <span style="font-size: 11.5px; color: #475569;">Draf saat ini otomatis dicadangkan di Riwayat Versi</span>
                                </div>
                                <div style="display:flex; gap:6px; flex-wrap:wrap; margin-bottom:8px;">
                                    ${prof.quickPrompts.map(qp => `
                                        <button type="button" class="btn-quick-revise-chip" data-prompt="${qp.replace(/"/g, '&quot;')}" style="width:auto; margin:0; padding:4px 9px; font-size:11.5px; background:#e0f2fe; color:#0369a1; border:1px solid #7dd3fc; border-radius:999px; cursor:pointer;">
                                            + ${qp}
                                        </button>
                                    `).join('')}
                                </div>
                                <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:stretch;">
                                    <input type="text" id="custom-revise-input" placeholder="${prof.revisePlaceholder}" style="flex:1; min-width:240px; margin:0; background:#fff; font-size:13px;">
                                    <button type="button" id="btn-run-custom-revise" style="width:auto; margin:0; padding:8px 16px; background:#0284c7; color:#fff; font-size:13px; font-weight:600; white-space:nowrap;">
                                        Revisi Sesuai Instruksi
                                    </button>
                                </div>
                            </div>
                        `;
                    })()}

                    <div style="display: flex; gap: 10px; margin-top: 12px; flex-wrap: wrap;">
                        <button id="btn-save-draft" style="flex: 1; min-width: 140px; background: #475569; margin: 0;">Simpan Suntingan</button>
                        <button id="btn-humanize-chapter" style="flex: 1; min-width: 180px; background: #4f46e5; margin: 0;">Humanize / Haluskan Ulang</button>
                        <button id="btn-judge-chapter" style="flex: 1; min-width: 190px; background: #4f46e5; margin: 0;">Audit & Perbaiki (AI Judge)</button>
                        <button id="btn-regenerate-chapter" style="flex: 1; min-width: 140px; background: #e11d48; margin: 0;">Tulis Ulang Bab Ini</button>
                    </div>

                    <button id="btn-confirm-next" style="margin-top: 12px; background: #059669; font-size: 15px; padding: 12px;">
                        ${nextButtonLabel}
                    </button>
                    <div id="chapter-snapshots-panel" style="margin-top: 14px; padding: 10px 12px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px;">
                        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
                            <strong style="font-size: 12.5px; color: #475569;">Riwayat Versi Bab (<span id="chapter-snapshots-count">0</span>/5 tersimpan)</strong>
                            <button type="button" id="toggle-chapter-snapshots" style="width:auto; margin:0; padding:4px 10px; font-size:12px; background:#475569; color:#fff;">
                                Tampilkan / Sembunyikan Riwayat
                            </button>
                        </div>
                        <div id="chapter-snapshots-list" style="display:none; margin-top:8px; flex-direction:column; gap:6px;"></div>
                    </div>
                </div>
            `;

            const editorEl = document.getElementById('active-chapter-editor');
            const autoSaveEl = document.getElementById('autosave-status');
            editorEl?.addEventListener('input', () => {
                ch.content_md = editorEl.value;
                const wcEl = document.getElementById('word-counter');
                if (wcEl) wcEl.textContent = `${countWords(ch.content_md)} kata`;
                if (autoSaveEl) {
                    autoSaveEl.textContent = 'Menunggu simpan otomatis...';
                    autoSaveEl.style.color = '#be123c';
                }
                if (autoSaveTimer) clearTimeout(autoSaveTimer);
                const targetIdx = activeIdx;
                autoSaveTimer = setTimeout(async () => {
                    if (autoSaveEl) autoSaveEl.textContent = 'Menyimpan otomatis...';
                    await saveChapterRevision(targetIdx, true);
                    if (autoSaveEl) {
                        const nowStr = new Date().toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
                        autoSaveEl.textContent = `Tersimpan otomatis ${nowStr}`;
                        autoSaveEl.style.color = '#047857';
                    }
                }, 2500);
            });

            document.getElementById('toggle-chapter-snapshots')?.addEventListener('click', () => {
                const listEl = document.getElementById('chapter-snapshots-list');
                if (!listEl) return;
                const isHidden = listEl.style.display === 'none';
                listEl.style.display = isHidden ? 'flex' : 'none';
                if (isHidden) loadChapterSnapshots(ch);
            });
            loadChapterSnapshots(ch);

            document.getElementById('btn-save-draft')?.addEventListener('click', async () => {
                if (autoSaveTimer) clearTimeout(autoSaveTimer);
                await saveChapterRevision(activeIdx, false);
                await createChapterSnapshot(ch, 'Simpan Manual');
                loadChapterSnapshots(ch);
            });
            document.querySelectorAll('.btn-quick-revise-chip').forEach(chip => {
                chip.addEventListener('click', () => {
                    const inp = document.getElementById('custom-revise-input');
                    if (inp) {
                        inp.value = chip.dataset.prompt || '';
                        inp.focus();
                    }
                });
            });

            document.getElementById('btn-run-custom-revise')?.addEventListener('click', async () => {
                const inp = document.getElementById('custom-revise-input');
                const instruction = (inp?.value || '').trim();
                const currentText = editorEl ? editorEl.value : ch.content_md;
                if (!instruction) {
                    alert('Tulis instruksi revisi terlebih dahulu atau klik salah satu contoh cepat di atas.');
                    inp?.focus();
                    return;
                }
                if (!currentText || !currentText.trim()) {
                    alert('Teks bab masih kosong.');
                    return;
                }
                const btnRev = document.getElementById('btn-run-custom-revise');
                if (btnRev) {
                    btnRev.disabled = true;
                    btnRev.textContent = 'Merevisi sesuai instruksi...';
                    btnRev.style.opacity = '0.7';
                }
                try {
                    const rRes = await fetch(`/api/projects/${window.currentProjectId}/generate/revise`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            node_id: Number(ch.id),
                            content_md: currentText,
                            instruction,
                            ai_engine: window.getSelectedAIEngine ? window.getSelectedAIEngine() : 'standard'
                        })
                    });
                    if (!rRes.ok) {
                        const errR = await rRes.text();
                        alert(`Gagal menjalankan revisi terarah (${rRes.status}): ${errR}`);
                    } else {
                        const rData = await rRes.json();
                        ch.content_md = rData.content_md || currentText;
                        renderStepper();
                        renderActiveChapter();
                    }
                } catch (err) {
                    alert(`Gagal menghubungi server: ${err.message}`);
                } finally {
                    const btnAfter = document.getElementById('btn-run-custom-revise');
                    if (btnAfter) {
                        btnAfter.disabled = false;
                        btnAfter.textContent = 'Revisi Sesuai Instruksi';
                        btnAfter.style.opacity = '1';
                    }
                }
            });

            document.getElementById('btn-humanize-chapter')?.addEventListener('click', async () => {
                const currentText = editorEl ? editorEl.value : ch.content_md;
                if (!currentText || !currentText.trim()) {
                    alert('Teks bab masih kosong.');
                    return;
                }
                const btnHum = document.getElementById('btn-humanize-chapter');
                if (btnHum) {
                    btnHum.disabled = true;
                    btnHum.textContent = 'Menghaluskan bahasa...';
                    btnHum.style.opacity = '0.7';
                }
                try {
                    ch.content_md = currentText;
                    await createChapterSnapshot(ch, 'Sebelum Humanize');
                    const hRes = await fetch(`/api/projects/${window.currentProjectId}/generate/humanize`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            node_id: Number(ch.id),
                            content_md: currentText,
                            ai_engine: window.getSelectedAIEngine ? window.getSelectedAIEngine() : 'standard'
                        })
                    });
                    if (!hRes.ok) {
                        const errH = await hRes.text();
                        alert(`Gagal menghaluskan (${hRes.status}): ${errH}`);
                    } else {
                        const hData = await hRes.json();
                        ch.content_md = hData.content_md || currentText;
                        renderActiveChapter();
                        await saveChapterRevision(activeIdx, true);
                    }
                } catch (err) {
                    alert(`Gagal menghubungi server: ${err.message}`);
                } finally {
                    const btnAfter = document.getElementById('btn-humanize-chapter');
                    if (btnAfter) {
                        btnAfter.disabled = false;
                        btnAfter.textContent = 'Humanize / Haluskan Ulang';
                        btnAfter.style.opacity = '1';
                    }
                }
            });

            document.getElementById('btn-judge-chapter')?.addEventListener('click', async () => {
                const currentText = editorEl ? editorEl.value : ch.content_md;
                if (!currentText || !currentText.trim()) {
                    alert('Teks bab masih kosong.');
                    return;
                }
                const btnJudge = document.getElementById('btn-judge-chapter');
                if (btnJudge) {
                    btnJudge.disabled = true;
                    btnJudge.textContent = 'Mengaudit kualitas...';
                    btnJudge.style.opacity = '0.7';
                }
                try {
                    ch.content_md = currentText;
                    await createChapterSnapshot(ch, 'Sebelum AI Judge');
                    const jRes = await fetch(`/api/projects/${window.currentProjectId}/generate/judge`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            node_id: Number(ch.id),
                            content_md: currentText,
                            ai_engine: window.getSelectedAIEngine ? window.getSelectedAIEngine() : 'standard'
                        })
                    });
                    if (!jRes.ok) {
                        const errJ = await jRes.text();
                        alert(`Gagal mengaudit (${jRes.status}): ${errJ}`);
                    } else {
                        const jData = await jRes.json();
                        ch.judge_report = jData;
                        if (jData.auto_applied && jData.revised_content_md) {
                            ch.content_md = jData.revised_content_md;
                            renderActiveChapter();
                            await saveChapterRevision(activeIdx, true);
                        } else {
                            renderActiveChapter();
                            const box = document.getElementById('judge-report-box');
                            if (box && jData.revised_content_md && jData.revised_content_md !== currentText) {
                                box.style.display = 'block';
                                box.innerHTML = `
                                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                                        <strong style="color:#4c1d95;">Auto-Judge (${jData.judge_model})</strong>
                                        <span style="padding:3px 10px; border-radius:999px; font-size:12px; font-weight:bold; background:#fef3c7; color:#be123c;">Skor: ${jData.score}/100 (${jData.verdict})</span>
                                    </div>
                                    <ul style="margin:0 0 8px 0; padding-left:18px; font-size:13px; color:#475569;">
                                        ${(jData.issues || []).map(it => `<li>${it}</li>`).join('')}
                                    </ul>
                                    <button type="button" id="btn-apply-judge-revision" style="width: auto; padding: 7px 14px; font-size: 13px; background: #4338ca; margin: 0;">
                                        Terapkan Naskah Perbaikan AI Judge & Simpan
                                    </button>
                                `;
                                document.getElementById('btn-apply-judge-revision')?.addEventListener('click', async () => {
                                    ch.content_md = jData.revised_content_md || currentText;
                                    renderActiveChapter();
                                    await saveChapterRevision(activeIdx, false);
                                });
                            }
                        }
                    }
                } catch (err) {
                    alert(`Gagal menghubungi AI Judge: ${err.message}`);
                } finally {
                    const btnAfter = document.getElementById('btn-judge-chapter');
                    if (btnAfter) {
                        btnAfter.disabled = false;
                        btnAfter.textContent = 'Audit & Perbaiki (AI Judge)';
                        btnAfter.style.opacity = '1';
                    }
                }
            });

            document.getElementById('btn-regenerate-chapter')?.addEventListener('click', async () => {
                if (confirm(`Tulis ulang ${ch.title}? Draf saat ini akan dicadangkan di Riwayat Versi sebelum diganti.`)) {
                    await createChapterSnapshot(ch, 'Sebelum Tulis Ulang');
                    runGenerateChapter(activeIdx);
                }
            });

            document.getElementById('btn-confirm-next')?.addEventListener('click', async () => {
                await saveChapterRevision(activeIdx, true);
                ch.status = 'confirmed';

                if (nextCh) {
                    if (nextCh.status === 'locked') nextCh.status = 'ready';
                    activeIdx = activeIdx + 1;
                    renderStepper();
                    renderActiveChapter();
                } else {
                    renderStepper();
                    workspaceEl.innerHTML = `
                        <div style="border: 2px solid #059669; background: #f0fdf4; padding: 1.5rem; border-radius: 8px;">
                            <h3 style="margin-top: 0; color: #047857;">Seluruh Bab Telah Dikonfirmasi!</h3>
                            <p style="color: #166534; margin-bottom: 12px;">Semua bab telah tersimpan. Silakan unduh dokumen di bagian 4 di bawah, lalu konfirmasi penyelesaian proyek agar statusnya tercatat <strong>Selesai</strong> di arsip.</p>
                            <button type="button" id="btn-inline-confirm-project-done" style="width: auto; margin: 0; padding: 9px 16px; background: #047857; color: #fff; border: none; border-radius: 6px; font-weight: 700; cursor: pointer;">
                                &#10003; Konfirmasi Proyek Selesai Sekarang
                            </button>
                        </div>
                    `;
                    document.getElementById('btn-inline-confirm-project-done')?.addEventListener('click', () => {
                        document.getElementById('btn-confirm-project-done')?.click();
                    });
                }
            });
        }

        renderStepper();
        renderActiveChapter();
    }

    // 1. Otomatis muat outline & draf bab yang sudah tersimpan saat proyek dibuka dari Arsip Proyek
    (async () => {
        if (!window.currentProjectId) return;
        try {
            const existingRes = await fetch(`/api/projects/${window.currentProjectId}/outline/`);
            if (existingRes.ok) {
                const existingOutline = await existingRes.json();
                if (Array.isArray(existingOutline) && existingOutline.length > 0) {
                    mountOutlineWorkspace(existingOutline);
                }
            }
        } catch (err) {
            console.warn('Gagal memuat progres outline tersimpan:', err);
        }
    })();

    // 2. Tombol Buat / Reset Outline
    btnOutline.addEventListener('click', async () => {
        if (hasExistingDrafts) {
            const ok = confirm(
                'Proyek ini sudah memiliki draf bab yang tersimpan.\n' +
                'Menyusun ulang outline akan MENGHAPUS seluruh isi Bab 1, Bab 2, dst. yang sudah ditulis.\n\n' +
                'Lanjutkan reset outline?'
            );
            if (!ok) return;
        }

        let stepperEl = document.getElementById('outline-stepper') || document.getElementById('outline-container');
        let workspaceEl = document.getElementById('active-chapter-workspace') || document.getElementById('writing-container');
        if (stepperEl) stepperEl.innerHTML = '<p style="color:#4f46e5;">Menyusun outline otomatis sesuai pedoman...</p>';
        if (workspaceEl) workspaceEl.innerHTML = '';

        try {
            const res = await fetch(`/api/projects/${window.currentProjectId}/outline/generate`, {
                method: 'POST'
            });
            if (!res.ok) {
                const errText = await res.text();
                if (stepperEl) stepperEl.innerHTML = `<p style="color:#dc2626;">Gagal membuat outline (${res.status}): ${errText}</p>`;
                return;
            }
            const outline = await res.json();
            if (!Array.isArray(outline) || outline.length === 0) {
                if (stepperEl) stepperEl.innerHTML = '<p style="color:#dc2626;">Outline kosong. Pastikan detail proyek sudah tersimpan.</p>';
                return;
            }
            mountOutlineWorkspace(outline);
        } catch (err) {
            if (stepperEl) stepperEl.innerHTML = `<p style="color:#dc2626;">Error JavaScript: ${err.message}</p>`;
        }
    });
}

document.addEventListener('DOMContentLoaded', init);




// Ekspos fungsi modul ke global window agar dapat dipanggil lintas modul & HTML
window.initOutline = initOutline;


function initResearchInputsPanel() {
    const toggleBtn = document.getElementById('toggle-ri-panel');
    const bodyEl = document.getElementById('ri-panel-body');
    const listEl = document.getElementById('ri-items-list');
    if (!toggleBtn || !bodyEl || toggleBtn.dataset.bound === 'true') return;
    toggleBtn.dataset.bound = 'true';

    toggleBtn.addEventListener('click', () => {
        const isOpen = bodyEl.style.display !== 'none';
        bodyEl.style.display = isOpen ? 'none' : 'block';
        toggleBtn.textContent = isOpen ? 'Buka Panel Data & Lampiran' : 'Tutup Panel Data & Lampiran';
        if (!isOpen) loadResearchInputs();
    });

    // Tab switcher
    document.querySelectorAll('.ri-tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const target = btn.dataset.riTab;
            document.querySelectorAll('.ri-tab-btn').forEach(b => {
                const active = b.dataset.riTab === target;
                b.style.background = active ? '#4f46e5' : '#e2e8f0';
                b.style.color = active ? '#fff' : '#475569';
            });
            document.querySelectorAll('.ri-tab-pane').forEach(p => {
                p.style.display = p.id === `ri-tab-${target}` ? 'block' : 'none';
            });
        });
    });

    async function loadResearchInputs() {
        if (!window.currentProjectId || !listEl) return;
        try {
            const res = await fetch(`/api/projects/${window.currentProjectId}/research-inputs/`);
            if (!res.ok) return;
            const data = await res.json();
            renderResearchInputs(data.items || []);
        } catch (e) {
            listEl.innerHTML = `<p style="color:#dc2626; font-size:12.5px;">Gagal memuat data: ${e.message}</p>`;
        }
    }

    function escapeHtml(s) {
        return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    function renderResearchInputs(items) {
        if (!listEl) return;
        if (!items.length) {
            listEl.innerHTML = '<p style="font-size:12.5px; color:#64748b; margin:0;">Belum ada data statistik, transkrip wawancara, atau gambar lampiran yang diunggah pada proyek ini.</p>';
            return;
        }
        listEl.innerHTML = items.map(it => {
            const kindBadge = it.kind === 'data'
                ? '<span style="background:#dcfce7; color:#166534; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700;">DATA &amp; HIPOTESIS</span>'
                : (it.kind === 'audio'
                    ? '<span style="background:#f3e8ff; color:#6b21a8; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700;">TRANSKRIP WAWANCARA</span>'
                    : (it.kind === 'diagram'
                        ? '<span style="background:#fef3c7; color:#92400e; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700;">BAGAN AKADEMIK</span>'
                        : '<span style="background:#e0f2fe; color:#075985; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700;">GAMBAR LAMPIRAN</span>'));

            let extraControls = '';
            if (it.kind === 'data' && Array.isArray(it.numeric_columns) && it.numeric_columns.length >= 2) {
                const optsX = it.numeric_columns.map(c => `<option value="${escapeHtml(c)}" ${it.hypothesis?.x === c ? 'selected' : ''}>X: ${escapeHtml(c)}</option>`).join('');
                const optsY = it.numeric_columns.map(c => `<option value="${escapeHtml(c)}" ${it.hypothesis?.y === c ? 'selected' : ''}>Y: ${escapeHtml(c)}</option>`).join('');
                const curT = it.hypothesis?.test_type || 'regression';
                extraControls = `
                    <div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center; margin-top:8px; padding:8px; background:#f8fafc; border-radius:6px; border:1px dashed #cbd5e1;">
                        <select class="ri-re-x" data-id="${it.id}" style="width:auto; margin:0; padding:4px 8px; font-size:12px;">${optsX}</select>
                        <select class="ri-re-y" data-id="${it.id}" style="width:auto; margin:0; padding:4px 8px; font-size:12px;">${optsY}</select>
                        <select class="ri-re-test" data-id="${it.id}" style="width:auto; margin:0; padding:4px 8px; font-size:12px;">
                            <option value="financial_ratios" ${curT === 'financial_ratios' ? 'selected' : ''}>Rasio Keuangan &amp; Tren Time-Series</option>
                            <option value="full_skripsi_suite" ${curT === 'full_skripsi_suite' ? 'selected' : ''}>Paket Lengkap Skripsi</option>
                            <option value="multiple_regression" ${curT === 'multiple_regression' ? 'selected' : ''}>Regresi Berganda (OLS)</option>
                            <option value="regression" ${curT === 'regression' ? 'selected' : ''}>Regresi Linear</option>
                            <option value="reliability" ${curT === 'reliability' ? 'selected' : ''}>Validitas &amp; Cronbach Alpha</option>
                            <option value="correlation" ${curT === 'correlation' ? 'selected' : ''}>Korelasi &amp; Matriks</option>
                            <option value="ttest" ${curT === 'ttest' ? 'selected' : ''}>Uji-t (+ Cohen's d)</option>
                            <option value="anova" ${curT === 'anova' ? 'selected' : ''}>One-Way ANOVA</option>
                            <option value="mann_whitney" ${curT === 'mann_whitney' ? 'selected' : ''}>Mann-Whitney U</option>
                        </select>
                        <button type="button" class="btn-ri-reanalyze" data-id="${it.id}" style="width:auto; margin:0; padding:4px 10px; font-size:12px; background:#4f46e5;">Uji Ulang Statistik</button>
                    </div>`;
            }

            const zotInfo = (it.kind === 'audio' && it.zotero_sync?.detail)
                ? `<div style="margin-top:6px; font-size:11.5px; padding:5px 8px; border-radius:5px; background:${it.zotero_sync.status === 'synced' ? '#ecfdf5; color:#065f46; border:1px solid #a7f3d0;' : '#fffbeb; color:#be123c; border:1px solid #fde68a;'}"><strong>Zotero (Newspaper):</strong> ${escapeHtml(it.zotero_sync.detail)}${it.footnote_preview ? `<br><strong>Footnote:</strong> ${escapeHtml(it.footnote_preview)}` : ''}</div>`
                : '';

            const imgThumb = (it.kind === 'image' || it.kind === 'diagram') && it.url
                ? `<img src="${it.url}" alt="${escapeHtml(it.label)}" style="max-height:180px; border-radius:6px; border:1px solid #e2e8f0; margin-top:8px; display:block;">`
                : '';

            const chartsThumbs = (it.kind === 'data' && Array.isArray(it.charts) && it.charts.length)
                ? `<div style="display:flex; gap:10px; flex-wrap:wrap; margin-top:8px;">${it.charts.map(c => `<a href="${c.url}" target="_blank" title="${escapeHtml(c.title)}"><img src="${c.url}" alt="${escapeHtml(c.title)}" style="max-height:150px; border-radius:6px; border:1px solid #cbd5e1; background:#fff;"></a>`).join('')}</div>`
                : '';

            return `
                <div style="border:1px solid #e2e8f0; border-radius:8px; padding:10px 12px; background:#fff;">
                    <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
                        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                            ${kindBadge}
                            <strong style="font-size:13px; color:#0f172a;">${escapeHtml(it.label)}</strong>
                        </div>
                        <div style="display:flex; gap:6px;">
                            <button type="button" class="btn-ri-copy" data-id="${it.id}" style="width:auto; margin:0; padding:4px 9px; font-size:11.5px; background:#475569;">Salin Markdown</button>
                            <button type="button" class="btn-ri-del" data-id="${it.id}" style="width:auto; margin:0; padding:4px 9px; font-size:11.5px; background:#dc2626;">Hapus</button>
                        </div>
                    </div>
                    ${zotInfo}${imgThumb}${chartsThumbs}
                    ${extraControls}
                    <pre style="margin:8px 0 0 0; padding:8px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px; font-size:11.5px; white-space:pre-wrap; max-height:180px; overflow:auto; color:#475569;">${escapeHtml(it.markdown || '')}</pre>
                </div>`;
        }).join('');

        // Bind tombol salin, hapus & uji ulang
        listEl.querySelectorAll('.btn-ri-copy').forEach(btn => {
            btn.addEventListener('click', () => {
                const found = items.find(x => x.id === btn.dataset.id);
                if (found?.markdown) {
                    navigator.clipboard?.writeText(found.markdown);
                    btn.textContent = 'Tersalin!';
                    setTimeout(() => { btn.textContent = 'Salin Markdown'; }, 1500);
                }
            });
        });

        listEl.querySelectorAll('.btn-ri-del').forEach(btn => {
            btn.addEventListener('click', async () => {
                if (!confirm('Hapus item data/lampiran ini dari proyek?')) return;
                const r = await fetch(`/api/projects/${window.currentProjectId}/research-inputs/${btn.dataset.id}`, { method: 'DELETE' });
                if (r.ok) loadResearchInputs();
            });
        });

        listEl.querySelectorAll('.btn-ri-reanalyze').forEach(btn => {
            btn.addEventListener('click', async () => {
                const id = btn.dataset.id;
                const xCol = listEl.querySelector(`.ri-re-x[data-id="${id}"]`)?.value;
                const yCol = listEl.querySelector(`.ri-re-y[data-id="${id}"]`)?.value;
                const tType = listEl.querySelector(`.ri-re-test[data-id="${id}"]`)?.value || 'regression';
                btn.disabled = true;
                btn.textContent = 'Menghitung...';
                try {
                    const r = await fetch(`/api/projects/${window.currentProjectId}/research-inputs/data/${id}/analyze`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ test_type: tType, x_col: xCol, y_col: yCol })
                    });
                    if (r.ok) loadResearchInputs();
                } finally {
                    btn.disabled = false;
                }
            });
        });
    }

    // Handler Upload Data Excel/CSV
    document.getElementById('btn-ri-upload-data')?.addEventListener('click', async () => {
        const fileInp = document.getElementById('ri-data-file');
        const statusEl = document.getElementById('ri-data-status');
        if (!fileInp?.files?.length) { alert('Pilih file Excel (.xlsx) atau CSV terlebih dahulu.'); return; }
        const fd = new FormData();
        fd.append('file', fileInp.files[0]);
        fd.append('test_type', document.getElementById('ri-data-test')?.value || 'regression');
        fd.append('label', document.getElementById('ri-data-label')?.value || '');
        if (statusEl) statusEl.textContent = 'Mengolah statistik & uji hipotesis...';
        try {
            const res = await fetch(`/api/projects/${window.currentProjectId}/research-inputs/data`, { method: 'POST', body: fd });
            if (!res.ok) throw new Error(await res.text());
            if (statusEl) statusEl.textContent = 'Selesai! Tabel & hasil uji tersimpan.';
            fileInp.value = '';
            loadResearchInputs();
        } catch (e) {
            if (statusEl) statusEl.textContent = 'Gagal: ' + e.message;
        }
    });

    // Handler Upload Audio Wawancara
    document.getElementById('btn-ri-upload-audio')?.addEventListener('click', async () => {
        const fileInp = document.getElementById('ri-audio-file');
        const statusEl = document.getElementById('ri-audio-status');
        if (!fileInp?.files?.length) { alert('Pilih file rekaman audio wawancara terlebih dahulu.'); return; }
        const fd = new FormData();
        fd.append('file', fileInp.files[0]);
        fd.append('informant', document.getElementById('ri-audio-informant')?.value || 'Informan');
        fd.append('informant_role', document.getElementById('ri-audio-role')?.value || '');
        fd.append('interview_date', document.getElementById('ri-audio-date')?.value || '');
        fd.append('interview_time', document.getElementById('ri-audio-time')?.value || '');
        fd.append('interview_place', document.getElementById('ri-audio-place')?.value || '');
        fd.append('sync_zotero', document.getElementById('ri-audio-zotero')?.checked ? 'true' : 'false');
        fd.append('model_size', document.getElementById('ri-audio-model')?.value || 'base');
        fd.append('language', 'id');
        if (statusEl) statusEl.textContent = 'Mentranskrip audio lokal (faster-whisper)... Mohon tunggu (pertama kali mengunduh model ~140 MB).';
        try {
            const res = await fetch(`/api/projects/${window.currentProjectId}/research-inputs/audio`, { method: 'POST', body: fd });
            if (!res.ok) throw new Error(await res.text());
            if (statusEl) statusEl.textContent = 'Transkripsi wawancara selesai dan tersimpan!';
            fileInp.value = '';
            loadResearchInputs();
        } catch (e) {
            if (statusEl) statusEl.textContent = 'Gagal: ' + e.message;
        }
    });

    // Handler Upload Gambar Lampiran
    document.getElementById('btn-ri-upload-img')?.addEventListener('click', async () => {
        const fileInp = document.getElementById('ri-img-file');
        const statusEl = document.getElementById('ri-img-status');
        if (!fileInp?.files?.length) { alert('Pilih file gambar lampiran terlebih dahulu.'); return; }
        const fd = new FormData();
        fd.append('file', fileInp.files[0]);
        fd.append('caption', document.getElementById('ri-img-caption')?.value || '');
        if (statusEl) statusEl.textContent = 'Mengunggah & membuat deskripsi gambar...';
        try {
            const res = await fetch(`/api/projects/${window.currentProjectId}/research-inputs/image`, { method: 'POST', body: fd });
            if (!res.ok) throw new Error(await res.text());
            if (statusEl) statusEl.textContent = 'Gambar lampiran tersimpan!';
            fileInp.value = '';
            loadResearchInputs();
        } catch (e) {
            if (statusEl) statusEl.textContent = 'Gagal: ' + e.message;
        }
    });

    // Handler Generator Bagan Akademik 300 DPI (Kerangka Berpikir & Alur Penelitian)
    document.getElementById('ri-diag-type')?.addEventListener('change', (e) => {
        const wrap = document.getElementById('ri-diag-target-wrap');
        if (wrap) wrap.style.display = e.target.value === 'alur_penelitian' ? 'none' : 'block';
    });

    document.getElementById('btn-ri-create-diagram')?.addEventListener('click', async () => {
        const statusEl = document.getElementById('ri-diag-status');
        const diagType = document.getElementById('ri-diag-type')?.value || 'kerangka_berpikir';
        const title = (document.getElementById('ri-diag-title')?.value || '').trim();
        const rawNodes = (document.getElementById('ri-diag-nodes')?.value || '').trim();
        const targetVar = (document.getElementById('ri-diag-target')?.value || '').trim() || 'Variabel Dependen (Y)';
        const nodes = rawNodes ? rawNodes.split(',').map(s => s.trim()).filter(Boolean) : [];
        if (statusEl) statusEl.textContent = 'Membuat bagan akademik 300 DPI...';
        try {
            const res = await fetch(`/api/projects/${window.currentProjectId}/research-inputs/diagram`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ diagram_type: diagType, title: title || null, nodes, target_var: targetVar }),
            });
            if (!res.ok) throw new Error(await res.text());
            if (statusEl) statusEl.textContent = 'Bagan 300 DPI berhasil dibuat & tersimpan!';
            loadResearchInputs();
        } catch (e) {
            if (statusEl) statusEl.textContent = 'Gagal: ' + e.message;
        }
    });
}


function initProjectCompletionPanel() {
    const btnDone = document.getElementById('btn-confirm-project-done');
    const btnReopen = document.getElementById('btn-reopen-project-draft');
    const badgeEl = document.getElementById('project-completion-badge');
    const hintEl = document.getElementById('project-completion-hint');
    if (!btnDone || btnDone.dataset.bound === 'true') return;
    btnDone.dataset.bound = 'true';

    const renderStatusState = (isDone) => {
        if (badgeEl) {
            badgeEl.textContent = isDone ? 'Status: Selesai ?' : 'Status: Belum Selesai';
            badgeEl.style.background = isDone ? '#dcfce7' : '#fef3c7';
            badgeEl.style.color = isDone ? '#047857' : '#be123c';
        }
        if (isDone) {
            btnDone.innerHTML = '&#10003; Proyek Sudah Selesai';
            btnDone.style.background = '#166534';
            btnDone.disabled = true;
            btnDone.style.opacity = '0.88';
            btnDone.style.cursor = 'default';
            if (btnReopen) btnReopen.style.display = 'inline-block';
            if (hintEl) {
                hintEl.innerHTML = 'Proyek ini telah dikonfirmasi <strong>Selesai</strong> dan tampil dengan badge hijau <strong>Selesai</strong> di menu <strong>Lihat Arsip Proyek</strong>.';
            }
        } else {
            btnDone.innerHTML = '&#10003; Konfirmasi Proyek Selesai';
            btnDone.style.background = '#047857';
            btnDone.disabled = false;
            btnDone.style.opacity = '1';
            btnDone.style.cursor = 'pointer';
            if (btnReopen) btnReopen.style.display = 'none';
            if (hintEl) {
                hintEl.innerHTML = 'Klik <strong>Konfirmasi Proyek Selesai</strong> jika seluruh bagian naskah sudah final agar statusnya tercatat <strong>Selesai</strong> di <strong>Lihat Arsip Proyek</strong>.';
            }
        }
    };

    const syncCurrentProjectStatus = async () => {
        const pid = window.currentProjectId;
        if (!pid) return;
        const cached = (window.__skripsikuProjectsCache || []).find(x => Number(x.id) === Number(pid));
        if (cached) {
            const st = String(cached.status || '').toLowerCase();
            renderStatusState(['completed', 'done', 'selesai', 'finished'].includes(st));
        }
        try {
            const res = await fetch(`/api/projects/${pid}`);
            if (res.ok) {
                const proj = await res.json();
                const st = String(proj.status || '').toLowerCase();
                renderStatusState(['completed', 'done', 'selesai', 'finished'].includes(st));
            }
        } catch (e) {}
    };

    const submitStatusChange = async (targetStatus) => {
        const pid = window.currentProjectId;
        if (!pid) return;
        try {
            const res = await fetch(`/api/projects/${pid}/status`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ status: targetStatus })
            });
            if (!res.ok) {
                const errTxt = await res.text();
                alert(`Gagal memperbarui status proyek (${res.status}): ${errTxt}`);
                return;
            }
            const updatedProj = await res.json();
            const isDone = String(updatedProj.status || '').toLowerCase() === 'completed';
            renderStatusState(isDone);

            // Perbarui cache proyek & sidebar Lihat Arsip Proyek secara langsung
            if (Array.isArray(window.__skripsikuProjectsCache)) {
                const idx = window.__skripsikuProjectsCache.findIndex(x => Number(x.id) === Number(pid));
                if (idx !== -1) {
                    window.__skripsikuProjectsCache[idx] = { ...window.__skripsikuProjectsCache[idx], ...updatedProj };
                }
            }
            if (typeof window.refreshSidebarData === 'function') {
                await window.refreshSidebarData();
            } else if (typeof window.renderSidebarProjects === 'function') {
                window.renderSidebarProjects(window.__skripsikuProjectsCache || []);
            }

            if (isDone) {
                alert('Proyek berhasil dikonfirmasi SELESAI! Anda diarahkan kembali ke halaman utama. Jika belum sempat mengekspor, Anda tetap bisa mengunduh Word/PDF kapan saja lewat menu Lihat Arsip Proyek.');
                window.currentProjectId = null;
                try { localStorage.removeItem('skripsiku_active_project_id'); } catch (e) {}
                if (typeof window.switchWorkspace === 'function') window.switchWorkspace('writing');
                if (typeof window.init === 'function') window.init();
                if (typeof window.syncTopNavbar === 'function') window.syncTopNavbar();
                window.scrollTo({ top: 0, behavior: 'smooth' });
            }
        } catch (e) {
            alert(`Gagal menghubungi server: ${e.message}`);
        }
    };

    btnDone.addEventListener('click', () => {
        if (confirm('Konfirmasi bahwa proyek ini sudah selesai dikerjakan? Status di Lihat Arsip Proyek akan berubah menjadi "Selesai".')) {
            submitStatusChange('completed');
        }
    });

    btnReopen?.addEventListener('click', () => {
        if (confirm('Ubah status proyek kembali menjadi "Belum Selesai" untuk revisi lanjutan?')) {
            submitStatusChange('draft');
        }
    });

    syncCurrentProjectStatus();
}


function initProjectMetadataEditor() {
    const toggleBtn = document.getElementById('toggle-outline-meta');
    const panelEl = document.getElementById('outline-meta-panel');
    const headingEl = document.getElementById('outline-meta-heading');
    const previewEl = document.getElementById('outline-meta-title-preview');
    const saveBtn = document.getElementById('btn-save-outline-meta');
    const statusEl = document.getElementById('outline-meta-status');
    const coverGridEl = document.getElementById('meta-cover-fields-grid');
    const wrapCourseEl = document.getElementById('meta-wrap-course');
    const wrapAdv2El = document.getElementById('meta-wrap-adv2');
    const labelAdv1El = document.getElementById('meta-label-adv1');
    const labelTitleEl = document.getElementById('meta-label-title');
    const jBoxEl = document.getElementById('meta-journal-authors-box');
    const jListEl = document.getElementById('meta-journal-authors-list');
    const btnAddJAuthor = document.getElementById('btn-meta-add-jauthor');

    if (!toggleBtn || !panelEl || toggleBtn.dataset.bound === 'true') return;
    toggleBtn.dataset.bound = 'true';

    let currentDocType = 'skripsi';
    let defaultOpenLabel = 'Edit Judul & Identitas';

    const fields = {
        title: () => document.getElementById('meta-edit-title'),
        theme: () => document.getElementById('meta-edit-theme'),
        author_name: () => document.getElementById('meta-edit-author'),
        student_id: () => document.getElementById('meta-edit-nim'),
        course_name: () => document.getElementById('meta-edit-course'),
        advisor_1: () => document.getElementById('meta-edit-adv1'),
        advisor_2: () => document.getElementById('meta-edit-adv2'),
        study_program: () => document.getElementById('meta-edit-prodi'),
        faculty: () => document.getElementById('meta-edit-fakultas'),
        university: () => document.getElementById('meta-edit-univ'),
        city: () => document.getElementById('meta-edit-city'),
        month_year: () => document.getElementById('meta-edit-monthyear'),
    };

    const escapeAttr = (v) => String(v || '').replace(/"/g, '&quot;');

    const addJournalAuthorRow = (author = {}) => {
        if (!jListEl) return;
        const row = document.createElement('div');
        row.className = 'meta-jauthor-row';
        row.style.cssText = 'display:grid; grid-template-columns:1fr 1.2fr 1fr auto; gap:8px; align-items:center; background:#fff; padding:8px; border:1px solid #cbd5e1; border-radius:6px;';
        row.innerHTML = `
            <input type="text" class="mj-name" placeholder="Nama Lengkap Penulis" value="${escapeAttr(author.name)}" style="margin:0; font-size:12.5px;">
            <input type="text" class="mj-aff" placeholder="Afiliasi / Institusi, Kota, Negara" value="${escapeAttr(author.affiliation)}" style="margin:0; font-size:12.5px;">
            <input type="email" class="mj-email" placeholder="Email Penulis" value="${escapeAttr(author.email)}" style="margin:0; font-size:12.5px;">
            <button type="button" class="mj-remove" title="Hapus Penulis" style="width:auto; margin:0; padding:6px 10px; font-size:12px; background:#dc2626; color:#fff;">Hapus</button>
        `;
        row.querySelector('.mj-remove')?.addEventListener('click', () => {
            if (jListEl.querySelectorAll('.meta-jauthor-row').length > 1) {
                row.remove();
            } else {
                alert('Minimal harus ada 1 penulis artikel jurnal.');
            }
        });
        jListEl.appendChild(row);
    };

    const applyDocTypeLayout = (docType) => {
        currentDocType = String(docType || 'skripsi').toLowerCase().trim();
        if (currentDocType === 'jurnal') {
            defaultOpenLabel = 'Edit Judul, Tema & Penulis Jurnal';
            if (headingEl) headingEl.textContent = 'Identitas Artikel Jurnal (Judul, Tema & Penulis)';
            if (labelTitleEl) labelTitleEl.textContent = 'Judul Artikel Jurnal:';
            if (coverGridEl) coverGridEl.style.display = 'none';
            if (jBoxEl) jBoxEl.style.display = 'block';
        } else if (currentDocType === 'makalah') {
            defaultOpenLabel = 'Edit Judul, Tema & Sampul Makalah';
            if (headingEl) headingEl.textContent = 'Identitas Makalah (Judul, Tema & Sampul)';
            if (labelTitleEl) labelTitleEl.textContent = 'Judul Makalah:';
            if (coverGridEl) coverGridEl.style.display = 'grid';
            if (jBoxEl) jBoxEl.style.display = 'none';
            if (wrapCourseEl) wrapCourseEl.style.display = 'block';
            if (wrapAdv2El) wrapAdv2El.style.display = 'none';
            if (labelAdv1El) labelAdv1El.textContent = 'Dosen Pengampu Mata Kuliah:';
        } else {
            defaultOpenLabel = 'Edit Judul, Tema & Sampul Skripsi';
            if (headingEl) headingEl.textContent = 'Identitas Skripsi (Judul, Tema & Sampul)';
            if (labelTitleEl) labelTitleEl.textContent = 'Judul Skripsi:';
            if (coverGridEl) coverGridEl.style.display = 'grid';
            if (jBoxEl) jBoxEl.style.display = 'none';
            if (wrapCourseEl) wrapCourseEl.style.display = 'none';
            if (wrapAdv2El) wrapAdv2El.style.display = 'block';
            if (labelAdv1El) labelAdv1El.textContent = 'Dosen Pembimbing 1:';
        }
        if (panelEl.style.display === 'none') {
            toggleBtn.textContent = defaultOpenLabel;
        }
    };

    const fillFromProject = (proj) => {
        if (!proj) return;
        applyDocTypeLayout(proj.doc_type);
        if (previewEl) {
            const dtype = (proj.doc_type || 'Naskah').toUpperCase();
            previewEl.textContent = `[#${proj.id} - ${dtype}] ${proj.title || 'Tanpa Judul'}`;
        }
        Object.entries(fields).forEach(([k, getter]) => {
            const el = getter();
            if (el) el.value = proj[k] || '';
        });

        if (currentDocType === 'jurnal' && jListEl) {
            jListEl.innerHTML = '';
            const jAuthors = Array.isArray(proj.journal_authors) && proj.journal_authors.length > 0
                ? proj.journal_authors
                : [{ name: proj.author_name || '', affiliation: proj.university || '', email: '' }];
            jAuthors.forEach(a => addJournalAuthorRow(a));
        }
    };

    btnAddJAuthor?.addEventListener('click', () => addJournalAuthorRow({}));

    toggleBtn.addEventListener('click', () => {
        const isOpen = panelEl.style.display !== 'none';
        panelEl.style.display = isOpen ? 'none' : 'block';
        toggleBtn.textContent = isOpen ? defaultOpenLabel : 'Tutup Panel Edit';
    });

    (async () => {
        const pid = window.currentProjectId;
        if (!pid) return;
        try {
            const res = await fetch(`/api/projects/${pid}`);
            if (res.ok) fillFromProject(await res.json());
        } catch (e) {}
    })();

    saveBtn?.addEventListener('click', async () => {
        const pid = window.currentProjectId;
        if (!pid) return;

        const titleVal = fields.title()?.value || '';
        const themeVal = fields.theme()?.value || '';
        if (!titleVal.trim()) {
            alert('Judul karya ilmiah tidak boleh kosong.');
            return;
        }

        const payload = { title: titleVal, theme: themeVal };

        if (currentDocType === 'jurnal') {
            const rows = Array.from(jListEl?.querySelectorAll('.meta-jauthor-row') || []);
            const jAuthors = rows.map(r => ({
                name: (r.querySelector('.mj-name')?.value || '').trim(),
                affiliation: (r.querySelector('.mj-aff')?.value || '').trim(),
                email: (r.querySelector('.mj-email')?.value || '').trim(),
            })).filter(a => a.name);
            if (jAuthors.length === 0) {
                alert('Minimal 1 nama penulis jurnal harus diisi.');
                return;
            }
            payload.journal_authors = jAuthors;
        } else {
            ['author_name', 'student_id', 'advisor_1', 'study_program', 'faculty', 'university', 'city', 'month_year'].forEach(k => {
                const el = fields[k]();
                if (el) payload[k] = el.value;
            });
            if (currentDocType === 'makalah') {
                payload.course_name = fields.course_name()?.value || '';
            } else {
                payload.advisor_2 = fields.advisor_2()?.value || '';
            }
        }

        saveBtn.disabled = true;
        if (statusEl) statusEl.textContent = 'Menyimpan...';
        try {
            const res = await fetch(`/api/projects/${pid}/metadata`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            if (!res.ok) {
                const errTxt = await res.text();
                alert(`Gagal menyimpan identitas proyek (${res.status}): ${errTxt}`);
                if (statusEl) statusEl.textContent = '';
                return;
            }
            const updated = await res.json();
            fillFromProject(updated);
            window.activeProjectMeta = {
                ...(window.activeProjectMeta || {}),
                title: updated.title || '',
                theme: updated.theme || '',
                doc_type: updated.doc_type || ''
            };
            if (Array.isArray(window.__skripsikuProjectsCache)) {
                const idx = window.__skripsikuProjectsCache.findIndex(x => Number(x.id) === Number(pid));
                if (idx !== -1) {
                    window.__skripsikuProjectsCache[idx] = { ...window.__skripsikuProjectsCache[idx], ...updated };
                }
            }
            if (typeof window.refreshSidebarData === 'function') {
                await window.refreshSidebarData();
            }
            if (statusEl) {
                statusEl.textContent = '? Perubahan berhasil disimpan & disinkronkan!';
                setTimeout(() => { if (statusEl) statusEl.textContent = ''; }, 4000);
            }
        } catch (err) {
            alert(`Gagal menghubungi server: ${err.message}`);
        } finally {
            saveBtn.disabled = false;
        }
    });
}


function initQaReportPanel() {
    const btnQa = document.getElementById('btn-run-qa-report');
    const reportEl = document.getElementById('qa-report');
    if (!btnQa || !reportEl || btnQa.dataset.bound === 'true') return;
    btnQa.dataset.bound = 'true';

    btnQa.addEventListener('click', async () => {
        const pid = window.currentProjectId;
        if (!pid) return;
        btnQa.disabled = true;
        btnQa.textContent = 'Mengaudit naskah...';
        reportEl.innerHTML = '<div style="padding:14px; color:#334155; font-size:14px; font-weight:500;">Sedang menghitung estimasi halaman dan memeriksa kelayakan naskah...</div>';

        try {
            const res = await fetch(`/api/projects/${pid}/export/qa-report`);
            if (!res.ok) {
                const errTxt = await res.text();
                reportEl.innerHTML = `<div style="padding:14px; color:#b91c1c; background:#fef2f2; border:1px solid #fecaca; border-radius:8px; font-size:13.5px;">Gagal menjalankan audit QA (${res.status}): ${errTxt}</div>`;
                return;
            }
            const data = await res.json();
            const sum = data.summary || {};
            const sc = Number(data.score || 0);

            const verdictBg = sc >= 85 ? '#dcfce7' : (sc >= 60 ? '#fef3c7' : '#fee2e2');
            const verdictColor = sc >= 85 ? '#14532d' : (sc >= 60 ? '#78350f' : '#7f1d1d');

            const levelStyle = {
                pass: { bg: '#f0fdf4', border: '#86efac', color: '#14532d', badgeBg: '#059669', badgeText: 'LOLOS' },
                warning: { bg: '#fffbeb', border: '#fcd34d', color: '#78350f', badgeBg: '#e11d48', badgeText: 'PERINGATAN' },
                error: { bg: '#fef2f2', border: '#fca5a5', color: '#7f1d1d', badgeBg: '#dc2626', badgeText: 'WAJIB PERBAIKI' },
            };

            const checksHtml = (data.checks || []).map(c => {
                const st = levelStyle[c.level] || levelStyle.warning;
                const cleanMsg = String(c.message || '').replace(/\?/g, '-');
                return `
                    <div style="display:flex; align-items:flex-start; gap:10px; padding:10px 12px; border-radius:6px; background:${st.bg}; border:1px solid ${st.border}; color:${st.color}; font-size:13.5px; line-height:1.5;">
                        <span style="display:inline-block; padding:2px 8px; border-radius:4px; background:${st.badgeBg}; color:#ffffff; font-size:11px; font-weight:700; letter-spacing:0.3px; white-space:nowrap; margin-top:2px;">${st.badgeText}</span>
                        <div style="color:#0f172a;"><strong style="color:${st.color};">${c.category}:</strong> ${cleanMsg}</div>
                    </div>
                `;
            }).join('');

            const rowsHtml = (data.sections || []).map(s => {
                const isEmpty = Number(s.word_count || 0) === 0;
                const stBadge = isEmpty
                    ? '<span style="padding:3px 10px; border-radius:999px; background:#fee2e2; color:#991b1b; font-size:12px; font-weight:700;">Kosong</span>'
                    : '<span style="padding:3px 10px; border-radius:999px; background:#dcfce7; color:#166534; font-size:12px; font-weight:700;">Terisi</span>';
                return `
                    <tr style="border-bottom:1px solid #cbd5e1;">
                        <td style="padding:9px 10px; font-weight:700; color:#0f172a;">${s.title}</td>
                        <td style="padding:9px 10px; text-align:center;">${stBadge}</td>
                        <td style="padding:9px 10px; text-align:right; color:#0f172a; font-weight:600;">${Number(s.word_count || 0).toLocaleString('id-ID')}</td>
                        <td style="padding:9px 10px; text-align:right; color:#475569;">~${s.est_pages} hlm</td>
                        <td style="padding:9px 10px; text-align:right; color:#0f172a; font-weight:600;">${s.footnote_count}</td>
                    </tr>
                `;
            }).join('');

            reportEl.innerHTML = `
                <div style="border:1.5px solid #94a3b8; border-radius:8px; padding:16px; background:#ffffff; color:#0f172a;">
                    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:14px; padding-bottom:10px; border-bottom:1px solid #e2e8f0;">
                        <div>
                            <strong style="font-size:16px; color:#0f172a;">Laporan QA Pra-Ekspor (${String(data.doc_type || '').toUpperCase()})</strong>
                            <div style="font-size:13.5px; color:#475569; margin-top:2px;">${data.title || ''}</div>
                        </div>
                        <span style="padding:6px 14px; border-radius:999px; font-size:13.5px; font-weight:700; background:${verdictBg}; color:${verdictColor}; border:1px solid currentColor;">
                            Skor ${sc}/100 &bull; ${data.verdict}
                        </span>
                    </div>

                    <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(145px, 1fr)); gap:10px; margin-bottom:16px;">
                        <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:6px; padding:10px 12px;">
                            <div style="font-size:12.5px; color:#475569; font-weight:600;">Total Kata</div>
                            <div style="font-size:1.25rem; font-weight:800; color:#0f172a;">${Number(sum.total_words || 0).toLocaleString('id-ID')}</div>
                        </div>
                        <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:6px; padding:10px 12px;">
                            <div style="font-size:12.5px; color:#475569; font-weight:600;">Estimasi Halaman</div>
                            <div style="font-size:1.25rem; font-weight:800; color:#4338ca;">~${sum.est_pages || 0} hlm</div>
                        </div>
                        <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:6px; padding:10px 12px;">
                            <div style="font-size:12.5px; color:#475569; font-weight:600;">Bab Terisi</div>
                            <div style="font-size:1.25rem; font-weight:800; color:#4f46e5;">${sum.filled_sections || 0}/${sum.total_sections || 0}</div>
                        </div>
                        <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:6px; padding:10px 12px;">
                            <div style="font-size:12.5px; color:#475569; font-weight:600;">Sumber / Footnote</div>
                            <div style="font-size:1.25rem; font-weight:800; color:#0f172a;">${sum.selected_sources || 0} / ${sum.total_footnotes || 0}</div>
                        </div>
                    </div>

                    <div style="display:flex; flex-direction:column; gap:8px; margin-bottom:16px;">
                        ${checksHtml}
                    </div>

                    <strong style="display:block; font-size:14px; color:#0f172a; margin-bottom:8px;">Pratinjau Struktur &amp; Sebaran Bab</strong>
                    <div style="overflow-x:auto; background:#ffffff; border:1px solid #cbd5e1; border-radius:6px;">
                        <table style="width:100%; border-collapse:collapse; font-size:13.5px;">
                            <thead>
                                <tr style="background:#e2e8f0; color:#0f172a; border-bottom:1.5px solid #94a3b8;">
                                    <th style="padding:9px 10px; text-align:left;">Bagian / Bab</th>
                                    <th style="padding:9px 10px; text-align:center;">Status</th>
                                    <th style="padding:9px 10px; text-align:right;">Kata</th>
                                    <th style="padding:9px 10px; text-align:right;">Est. Halaman</th>
                                    <th style="padding:9px 10px; text-align:right;">Footnote</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                </div>
            `;
        } catch (err) {
            reportEl.innerHTML = `<div style="padding:14px; color:#b91c1c; background:#fef2f2; border:1px solid #fecaca; border-radius:8px; font-size:13.5px;">Gagal menghubungi server QA: ${err.message}</div>`;
        } finally {
            btnQa.disabled = false;
            btnQa.textContent = 'Cek Kelayakan & Pratinjau (QA)';
        }
    });
}
