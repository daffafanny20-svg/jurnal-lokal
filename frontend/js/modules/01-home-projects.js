// ============================================================================
// Modul 1: Beranda Jurnal Lokal & Pembuatan Proyek Jurnal dari 0
// ============================================================================
import { renderProjectForm } from '../views/project.js?v=2026121401';
import { renderSearchUI } from '../views/search.js?v=2026120801';
import { renderOutlineUI } from '../views/outline.js?v=2026120802';

const _escHomeHtml = (s) => String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');

window.AppState = window.AppState || {};

let currentProjectId = null;
let currentResearchQuestions = [];
let activeProjectMeta = { title: '', theme: '', doc_type: 'jurnal', research_questions: [] };

async function init() {
    const mainEl = document.querySelector('.app-main');
    if (typeof window.syncTopNavbar === 'function') window.syncTopNavbar();

    mainEl.innerHTML = `
        <div style="max-width:880px; margin:0 auto;">
            <div class="home-hero-banner" style="margin-bottom:16px;">
                <div style="max-width:560px;">
                    <span class="badge" style="margin-bottom:8px; background:#ecfdf5; color:#047857;">Mode Lokal &bull; Khusus Artikel Jurnal</span>
                    <h2 style="font-size:1.45rem; margin-bottom:6px; line-height:1.3;">Penulisan Artikel Jurnal Ilmiah dari 0</h2>
                    <p style="margin:0; color:#475569; font-size:0.9rem;">Cari sumber referensi ilmiah langsung di dalam proyek jurnal, unggah template <strong>.docx</strong> jurnal tujuan secara otomatis, susun outline IMRaD, dan ekspor ke Word menggunakan API pribadi Anda.</p>
                </div>
                <div style="display:flex; gap:8px; flex-wrap:wrap;">
                    <button type="button" id="btn-hero-open-sidebar" class="btn-secondary" style="padding:10px 14px;">&#9776; Arsip Jurnal</button>
                    <button type="button" id="btn-hero-open-api" class="btn-primary" style="background:#4f46e5; padding:10px 14px;">&#9881; Pengaturan API</button>
                </div>
            </div>

            <div id="local-api-warning-banner" style="display:none; margin-bottom:14px; padding:12px 15px; border-radius:10px; border:1px solid #fcd34d; background:#fffbeb; color:#92400e; font-size:13px; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap;">
                <div>
                    <strong>API LLM belum diatur.</strong> Pencarian sumber tetap bisa dipakai, tetapi untuk membuat outline, menulis jurnal, dan analisis AI template <code>.docx</code>, masukkan Base URL, API Key, dan Model Anda terlebih dahulu.
                </div>
                <button type="button" id="btn-banner-open-api" style="background:#d97706; color:#fff; border:none; padding:7px 13px; border-radius:7px; font-weight:700; cursor:pointer;">Atur API Sekarang</button>
            </div>

            <div id="project-form-wrapper">
                ${renderProjectForm()}
            </div>
        </div>
    `;

    document.getElementById('btn-hero-open-sidebar')?.addEventListener('click', () => {
        if (typeof window.openProjectSidebar === 'function') window.openProjectSidebar();
    });
    document.getElementById('btn-topbar-open-sidebar')?.addEventListener('click', () => {
        if (typeof window.openProjectSidebar === 'function') window.openProjectSidebar();
    });
    document.getElementById('btn-hero-open-api')?.addEventListener('click', () => {
        if (typeof window.openLocalApiSettingsModal === 'function') window.openLocalApiSettingsModal();
    });
    document.getElementById('btn-banner-open-api')?.addEventListener('click', () => {
        if (typeof window.openLocalApiSettingsModal === 'function') window.openLocalApiSettingsModal();
    });
    document.getElementById('header-brand-home')?.addEventListener('click', () => {
        currentProjectId = null;
        try { localStorage.removeItem('skripsiku_active_project_id'); } catch (_) {}
        init();
    });

    if (typeof window.refreshLocalApiWarningBanner === 'function') {
        window.refreshLocalApiWarningBanner();
    }

    try {
        const listRes = await fetch('/api/projects/');
        if (listRes.ok) {
            const projects = await listRes.json();
            if (Array.isArray(projects) && projects.length > 0) {
                const card = document.getElementById('existing-projects-card');
                const sel = document.getElementById('existing-project-select');
                if (card && sel) {
                    const sorted = [...projects].sort((a, b) => b.id - a.id);
                    window.__skripsikuProjectsCache = sorted;
                    if (typeof window.renderSidebarProjects === 'function') window.renderSidebarProjects(sorted);
                    sel.innerHTML = sorted.map(p =>
                        `<option value="${_escHomeHtml(p.id)}">[#${_escHomeHtml(p.id)}] (JURNAL) ${_escHomeHtml(p.title)}</option>`
                    ).join('');
                    card.style.display = 'block';

                    const openExisting = (targetView) => {
                        const chosenId = Number(sel.value);
                        const chosenProj = sorted.find(x => x.id === chosenId);
                        currentProjectId = chosenId;
                        try { if (currentProjectId) localStorage.setItem('skripsiku_active_project_id', String(currentProjectId)); } catch (_) {}
                        currentResearchQuestions = chosenProj?.research_questions || [];
                        activeProjectMeta = {
                            title: chosenProj?.title || '',
                            theme: chosenProj?.theme || '',
                            doc_type: 'jurnal',
                            research_questions: chosenProj?.research_questions || []
                        };
                        if (typeof window.syncTopNavbar === 'function') window.syncTopNavbar();
                        if (targetView === 'search') {
                            mainEl.innerHTML = renderSearchUI(currentProjectId);
                            if (typeof window.initSearch === 'function') window.initSearch();
                        } else {
                            mainEl.innerHTML = renderOutlineUI(currentProjectId);
                            if (typeof window.initOutline === 'function') window.initOutline();
                        }
                    };

                    document.getElementById('btn-open-existing-search')?.addEventListener('click', () => openExisting('search'));
                    document.getElementById('btn-open-existing-outline')?.addEventListener('click', () => openExisting('outline'));
                }
            }
        }
    } catch (e) {
        console.warn('Gagal memuat daftar proyek jurnal:', e);
    }

    try {
        localStorage.removeItem('skripsiku_active_project_id');
    } catch (_) {}

    let initProfile = {};
    try {
        initProfile = JSON.parse(localStorage.getItem('skripsiku_cover_profile') || '{}');
    } catch (_) {}

    const initAuthorInp = document.getElementById('init-author-name');
    const initNimInp = document.getElementById('init-student-id');
    if (initAuthorInp && initProfile.author_name) initAuthorInp.value = initProfile.author_name;
    if (initNimInp && initProfile.student_id) initNimInp.value = initProfile.student_id;

    // Trigger change pada #doc_type agar enhancer form multi-penulis jurnal aktif otomatis
    const docTypeSel = document.getElementById('doc_type');
    if (docTypeSel) {
        docTypeSel.value = 'jurnal';
        setTimeout(() => {
            docTypeSel.dispatchEvent(new Event('change', { bubbles: true }));
        }, 20);
    }

    const saveInitProfileToStorage = () => {
        const aName = initAuthorInp?.value.trim() || '';
        const sId = initNimInp?.value.trim() || '';
        try {
            const prev = JSON.parse(localStorage.getItem('skripsiku_cover_profile') || '{}');
            localStorage.setItem('skripsiku_cover_profile', JSON.stringify({
                ...prev,
                author_name: aName,
                student_id: sId,
            }));
        } catch (_) {}
    };

    document.getElementById('btn-init-save-profile')?.addEventListener('click', () => {
        saveInitProfileToStorage();
        alert('Profil Auto-Fill penulis berhasil disimpan di browser lokal!');
    });

    const toggleCheckbox = document.getElementById('toggle-custom-rq');
    const rqFieldsContainer = document.getElementById('custom-rq-fields');
    toggleCheckbox?.addEventListener('change', () => {
        if (rqFieldsContainer) {
            rqFieldsContainer.style.display = toggleCheckbox.checked ? 'flex' : 'none';
        }
    });

    document.getElementById('project-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const submitBtn = document.getElementById('btn-save-project') || e.target.querySelector('button[type="submit"]');
        const origBtnHtml = submitBtn ? submitBtn.innerHTML : '';
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.innerHTML = 'Menyimpan proyek &amp; membaca template...';
        }
        try {
            saveInitProfileToStorage();
            const isCustomEnabled = document.getElementById('toggle-custom-rq')?.checked;
            const rqValues = isCustomEnabled
                ? Array.from(document.querySelectorAll('.custom-rq-input'))
                    .map(inp => inp.value.trim())
                    .filter(Boolean)
                    .slice(0, 5)
                : [];

            const data = {
                title: document.getElementById('title').value,
                theme: document.getElementById('theme').value,
                doc_type: 'jurnal',
                research_type: 'literature',
                author_name: initAuthorInp?.value.trim() || null,
                student_id: initNimInp?.value.trim() || null,
                research_questions: rqValues,
            };

            if (Array.isArray(window.__journalAuthorsPayload) && window.__journalAuthorsPayload.length > 0) {
                data.journal_authors = window.__journalAuthorsPayload;
            }

            const res = await fetch('/api/projects/', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            if (!res.ok) {
                const errD = await res.json().catch(() => ({}));
                alert(errD.detail || 'Gagal membuat proyek jurnal baru.');
                return;
            }
            const project = await res.json();

            const tplFileInp = document.getElementById('init-custom-template-file');
            if (tplFileInp?.files?.length) {
                try {
                    const tfd = new FormData();
                    tfd.append('file', tplFileInp.files[0]);
                    const tRes = await fetch(`/api/projects/${project.id}/custom-template`, { method: 'POST', body: tfd });
                    const tData = await tRes.json().catch(() => ({}));
                    if (!tRes.ok) {
                        alert(tData.detail || 'Template .docx gagal dibaca; proyek tetap dibuat dengan format standar.');
                    }
                } catch (_) {}
            }

            currentProjectId = project.id;
            try { if (currentProjectId) localStorage.setItem('skripsiku_active_project_id', String(currentProjectId)); } catch (_) {}
            currentResearchQuestions = project.research_questions || rqValues;
            activeProjectMeta = {
                title: project.title || data.title || '',
                theme: project.theme || data.theme || '',
                doc_type: 'jurnal',
                research_questions: project.research_questions || rqValues,
            };
            if (typeof window.syncTopNavbar === 'function') window.syncTopNavbar();
            mainEl.innerHTML = renderSearchUI(currentProjectId);
            if (typeof window.initSearch === 'function') window.initSearch();
        } finally {
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.innerHTML = origBtnHtml;
            }
        }
    });
}

window.init = init;

Object.defineProperties(window, {
    currentProjectId: {
        get() { return currentProjectId; },
        set(v) { currentProjectId = v; },
        configurable: true
    },
    currentResearchQuestions: {
        get() { return currentResearchQuestions; },
        set(v) { currentResearchQuestions = v; },
        configurable: true
    },
    activeProjectMeta: {
        get() { return activeProjectMeta; },
        set(v) { activeProjectMeta = v; },
        configurable: true
    }
});
