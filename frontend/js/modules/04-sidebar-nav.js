// ============================================================================
// Modul 4: Sidebar Daftar Proyek, Hapus Massal & Navbar Atas
// ============================================================================
import { renderProjectForm } from '../views/project.js?v=2026120421';
import { renderSearchUI } from '../views/search.js?v=2026120801';
import { renderOutlineUI } from '../views/outline.js?v=2026120802';

const _escSbHtml = (s) => String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');

// Shared global bridge agar fungsi & state lintas modul ES tetap sinkron
window.AppState = window.AppState || {};

// --- Sidebar Proyek (Status Selesai / Belum & Tanggal Pembuatan) + Navigasi ---
let sidebarFilterMode = 'all';
let sidebarSearchTerm = '';

function formatProjectDate(rawDate) {
    if (!rawDate) return 'Tanggal tidak tercatat';
    try {
        const d = new Date(rawDate);
        if (isNaN(d.getTime())) return String(rawDate).slice(0, 16);
        return d.toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
    } catch (e) {
        return String(rawDate);
    }
}

function isProjectCompleted(p) {
    if (!p) return false;
    if (p.is_completed === true || p.completed === true) return true;
    const st = String(p.status || p.state || '').toLowerCase();
    if (['completed', 'done', 'selesai', 'finished', 'exported'].includes(st)) return true;
    if (typeof p.completed_chapters === 'number' && typeof p.total_chapters === 'number' && p.total_chapters > 0) {
        return p.completed_chapters >= p.total_chapters;
    }
    if (Array.isArray(p.sections) && p.sections.length > 0) {
        return p.sections.every(s => (s.content_md || '').trim().length > 120);
    }
    return false;
}

let _sidebarRefreshTimer = null;

function openProjectSidebar() {
    if (_sidebarRefreshTimer) {
        clearTimeout(_sidebarRefreshTimer);
        _sidebarRefreshTimer = null;
    }
    requestAnimationFrame(() => {
        document.getElementById('skripsiku-sidebar')?.classList.add('open');
        document.getElementById('skripsiku-sidebar-backdrop')?.classList.add('open');
    });
    _sidebarRefreshTimer = setTimeout(() => {
        _sidebarRefreshTimer = null;
        refreshSidebarData();
    }, 220);
}

function closeProjectSidebar() {
    if (_sidebarRefreshTimer) {
        clearTimeout(_sidebarRefreshTimer);
        _sidebarRefreshTimer = null;
    }
    document.getElementById('skripsiku-sidebar')?.classList.remove('open');
    document.getElementById('skripsiku-sidebar-backdrop')?.classList.remove('open');
}

async function refreshSidebarData() {
    try {
        const res = await fetch('/api/projects/');
        if (res.ok) {
            const list = await res.json();
            const sorted = [...(list || [])].sort((a, b) => b.id - a.id);
            window.__skripsikuProjectsCache = sorted;
            renderSidebarProjects(sorted);
        }
    } catch (e) {}
}

function renderSidebarProjects(list) {
    ensureSidebarRestoreToolbar();
    const container = document.getElementById('sidebar-project-list');
    const items = Array.isArray(list) ? list : (window.__skripsikuProjectsCache || []);
    if (!container) return;

    const filtered = items.filter(p => {
        const done = isProjectCompleted(p);
        if (sidebarFilterMode === 'done' && !done) return false;
        if (sidebarFilterMode === 'progress' && done) return false;
        if (sidebarSearchTerm) {
            const q = sidebarSearchTerm.toLowerCase();
            const hay = `#${p.id} ${p.title || ''} ${p.doc_type || ''} ${p.theme || ''}`.toLowerCase();
            if (!hay.includes(q)) return false;
        }
        return true;
    });

    if (filtered.length === 0) {
        container.innerHTML = `<div style="text-align:center; color:#64748b; padding:28px 14px; font-size:0.84rem;">Tidak ada proyek yang sesuai filter.</div>`;
        return;
    }

    container.innerHTML = filtered.map(p => {
        const done = isProjectCompleted(p);
        const statusCls = done ? 'done' : 'progress';
        const statusLabel = done ? 'Selesai' : 'Belum Selesai';
        const dateText = formatProjectDate(p.created_at || p.updated_at || p.created_date);
        const isCurrent = Number(window.currentProjectId) === Number(p.id);
        return `
            <div class="sb-project-item ${isCurrent ? 'is-current' : ''}">
                <div class="sb-item-top">
                    <label style="display:inline-flex; align-items:center; gap:7px; margin:0; cursor:pointer;">
                        <input type="checkbox" class="sb-item-checkbox" value="${_escSbHtml(p.id)}" ${window.__sbSelectedIds?.has(Number(p.id)) ? 'checked' : ''} style="width:15px; height:15px; accent-color:#4f46e5; cursor:pointer;">
                        <span class="sb-doc-pill">#${_escSbHtml(p.id)} &bull; ${_escSbHtml((p.doc_type || 'Naskah').toUpperCase())}</span>
                    </label>
                    <span class="sb-status-pill ${statusCls}">${statusLabel}</span>
                </div>
                <div class="sb-item-title" title="${_escSbHtml(p.title || '')}">${_escSbHtml(p.title || 'Tanpa Judul')}</div>
                <div class="sb-item-meta">
                    <span>Dibuat: ${dateText}</span>
                </div>
                <div class="sb-item-actions">
                    <button type="button" class="btn-secondary" data-sb-open-search="${p.id}">1. Referensi</button>
                    <button type="button" class="btn-primary" data-sb-open-outline="${p.id}">2. Kerangka &amp; Tulis</button>
                    <button type="button" class="btn-secondary" data-sb-backup-project="${p.id}" title="Unduh Cadangan Proyek (.json)" style="flex:0 0 auto; padding:6px 9px; background:#4f46e5; color:#fff; border:none;">Backup</button>
                    <button type="button" class="btn-danger" data-sb-delete-project="${p.id}" title="Hapus Proyek" style="flex:0 0 auto; padding:6px 10px;">Hapus</button>
                </div>
                <div class="sb-item-actions" style="margin-top:6px;">
                    <button type="button" class="btn-secondary" data-sb-export-docx="${p.id}" title="Ekspor naskah ke Microsoft Word (.docx)" style="background:#eff6ff; color:#1d4ed8; border-color:#bfdbfe; font-weight:700;">Ekspor Word (.docx)</button>
                </div>
            </div>
        `;
    }).join('');
    if (typeof syncSidebarSelectionUI === 'function') syncSidebarSelectionUI();
}

function openProjectFromSidebar(projId, viewName) {
    const items = window.__skripsikuProjectsCache || [];
    const proj = items.find(x => Number(x.id) === Number(projId));
    window.currentProjectId = Number(projId);
    try { localStorage.setItem('skripsiku_active_project_id', String(window.currentProjectId)); } catch (e) {}
    window.currentResearchQuestions = proj?.research_questions || [];
    window.activeProjectMeta = {
        title: proj?.title || '',
        theme: proj?.theme || '',
        doc_type: proj?.doc_type || '',
        research_questions: proj?.research_questions || []
    };
    closeProjectSidebar();
    const mainEl = document.querySelector('.app-main');
    if (viewName === 'search') {
        mainEl.innerHTML = renderSearchUI(window.currentProjectId);
        initSearch();
    } else {
        mainEl.innerHTML = renderOutlineUI(window.currentProjectId);
        initOutline();
    }
    syncTopNavbar();
}

const navHistoryStack = [];
let navHistoryIndex = -1;
let isNavigatingHistory = false;

function recordNavState(viewName) {
    if (isNavigatingHistory) return;
    const snap = {
        view: viewName,
        projectId: window.currentProjectId,
        meta: JSON.parse(JSON.stringify(window.activeProjectMeta || {})),
        rqs: [...(window.currentResearchQuestions || [])],
    };
    const prev = navHistoryStack[navHistoryIndex];
    if (prev && prev.view === snap.view && prev.projectId === snap.projectId) return;
    navHistoryStack.splice(navHistoryIndex + 1);
    navHistoryStack.push(snap);
    navHistoryIndex = navHistoryStack.length - 1;
    updateHeaderNavButtons();
}

function updateHeaderNavButtons() {
    const backBtn = document.getElementById('btn-header-back');
    const redoBtn = document.getElementById('btn-header-redo');
    if (backBtn) backBtn.disabled = navHistoryIndex <= 0 && !window.currentProjectId;
    if (redoBtn) redoBtn.disabled = navHistoryIndex >= navHistoryStack.length - 1;
}

function applyNavSnapshot(snap) {
    if (!snap) return;
    isNavigatingHistory = true;
    try {
        window.currentProjectId = snap.projectId || null;
        window.activeProjectMeta = snap.meta || { title: '', theme: '', doc_type: '', research_questions: [] };
        window.currentResearchQuestions = snap.rqs || [];
        if (window.currentProjectId) {
            localStorage.setItem('skripsiku_active_project_id', String(window.currentProjectId));
        } else {
            localStorage.removeItem('skripsiku_active_project_id');
        }
        const mainEl = document.querySelector('.app-main');
        if (snap.view === 'search' && window.currentProjectId) {
            mainEl.innerHTML = renderSearchUI(window.currentProjectId);
            initSearch();
        } else if (snap.view === 'outline' && window.currentProjectId) {
            mainEl.innerHTML = renderOutlineUI(window.currentProjectId);
            initOutline();
        } else {
            init();
        }
        syncTopNavbar();
    } finally {
        isNavigatingHistory = false;
        updateHeaderNavButtons();
    }
}

function syncTopNavbar() {
    const ctrl = document.getElementById('header-project-controls');
    const lbl = document.getElementById('nav-active-project-label');
    if (ctrl) ctrl.style.display = window.currentProjectId ? 'flex' : 'none';
    if (lbl && window.currentProjectId) {
        const docT = (window.activeProjectMeta?.doc_type || '').toUpperCase();
        const ttl = window.activeProjectMeta?.title || 'Proyek Aktif';
        lbl.textContent = `[#${window.currentProjectId}] ${docT ? docT + ' • ' : ''}${ttl}`;
        lbl.title = lbl.textContent;
    }
    const mainEl = document.querySelector('.app-main');
    const isSearchView = Boolean(mainEl?.querySelector('#search-query-input, .search-panel'));
    const btnSearch = document.getElementById('btn-nav-search');
    const btnOutline = document.getElementById('btn-nav-outline');
    if (btnSearch) btnSearch.classList.toggle('is-active', Boolean(window.currentProjectId && isSearchView));
    if (btnOutline) btnOutline.classList.toggle('is-active', Boolean(window.currentProjectId && !isSearchView));

    if (!isNavigatingHistory) {
        const currentView = !window.currentProjectId ? 'home' : (isSearchView ? 'search' : 'outline');
        recordNavState(currentView);
    }
    updateHeaderNavButtons();
}

// Dropdown Akun Header (#dash-user-bar)
document.addEventListener('click', (ev) => {
    const userBar = document.getElementById('dash-user-bar');
    if (!userBar) return;
    const trigger = ev.target.closest('#btn-dash-account-menu');
    if (trigger) {
        ev.stopPropagation();
        const open = userBar.classList.toggle('is-open');
        trigger.setAttribute('aria-expanded', open ? 'true' : 'false');
        return;
    }
    if (ev.target.closest('.lst-acct-item') || !ev.target.closest('#dash-user-bar')) {
        userBar.classList.remove('is-open');
        document.getElementById('btn-dash-account-menu')?.setAttribute('aria-expanded', 'false');
    }
});

document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
        document.getElementById('dash-user-bar')?.classList.remove('is-open');
        document.getElementById('btn-dash-account-menu')?.setAttribute('aria-expanded', 'false');
    }
});

document.addEventListener('input', (ev) => {
    if (ev.target && ev.target.id === 'sidebar-search-input') {
        sidebarSearchTerm = ev.target.value || '';
        renderSidebarProjects();
    }
});

document.addEventListener('click', (ev) => {
    if (ev.target.closest('#brand-home-trigger')) {
        window.currentProjectId = null;
        try { localStorage.removeItem('skripsiku_active_project_id'); } catch (e) {}
        closeProjectSidebar();
        init();
        syncTopNavbar();
        return;
    }

    const modeCard = ev.target.closest('.home-mode-card[data-start-doctype]');
    if (modeCard) {
        const docTypeVal = (modeCard.getAttribute('data-start-doctype') || '').toLowerCase();
        const launcher = document.getElementById('home-launcher-section');
        const formWrap = document.getElementById('project-form-wrapper');
        if (launcher) launcher.style.display = 'none';
        if (formWrap) formWrap.style.display = 'block';

        const labelMap = {
            makalah: 'Makalah (3 Bab)',
            jurnal: 'Jurnal Ilmiah',
            skripsi: 'Skripsi (5 Bab)'
        };
        const formHeading = formWrap?.querySelector('.card h2, h2');
        if (formHeading) {
            formHeading.textContent = `1. Buat Proyek ${labelMap[docTypeVal] || docTypeVal.toUpperCase()} Baru`;
        }

        const docSelect = document.getElementById('doc_type');
        if (docSelect && docTypeVal) {
            docSelect.value = docTypeVal;
            docSelect.dispatchEvent(new Event('change', { bubbles: true }));
        }
        return;
    }

    if (ev.target.id === 'skripsiku-sidebar-backdrop') {
        closeProjectSidebar();
        return;
    }

    const btn = ev.target.closest('button');
    if (!btn) return;

    if (btn.id === 'btn-toggle-sidebar' || btn.id === 'btn-hero-open-sidebar') {
        openProjectSidebar();
    } else if (btn.id === 'btn-close-sidebar') {
        closeProjectSidebar();
    } else if (btn.classList.contains('sb-filter-btn')) {
        sidebarFilterMode = btn.getAttribute('data-filter') || 'all';
        document.querySelectorAll('.sb-filter-btn').forEach(b => b.classList.toggle('active', b === btn));
        renderSidebarProjects();
    } else if (btn.hasAttribute('data-sb-open-search')) {
        openProjectFromSidebar(btn.getAttribute('data-sb-open-search'), 'search');
    } else if (btn.hasAttribute('data-sb-open-outline')) {
        openProjectFromSidebar(btn.getAttribute('data-sb-open-outline'), 'outline');
    } else if (btn.hasAttribute('data-sb-export-docx')) {
        const pid = btn.getAttribute('data-sb-export-docx');
        if (pid) window.open(`/api/projects/${encodeURIComponent(pid)}/export/docx`, '_blank', 'noopener');
    } else if (btn.id === 'btn-sidebar-new-project') {
        window.currentProjectId = null;
        try { localStorage.removeItem('skripsiku_active_project_id'); } catch (e) {}
        closeProjectSidebar();
        init();
        syncTopNavbar();
    } else if (btn.id === 'btn-back-to-launcher') {
        const launcher = document.getElementById('home-launcher-section');
        const formWrap = document.getElementById('project-form-wrapper');
        if (formWrap) formWrap.style.display = 'none';
        if (launcher) launcher.style.display = 'block';
    } else if (btn.id === 'btn-header-back') {
        const formWrap = document.getElementById('project-form-wrapper');
        const launcher = document.getElementById('home-launcher-section');
        if (!window.currentProjectId && formWrap && formWrap.style.display !== 'none') {
            formWrap.style.display = 'none';
            if (launcher) launcher.style.display = 'block';
            return;
        }
        if (navHistoryIndex > 0) {
            navHistoryIndex -= 1;
            applyNavSnapshot(navHistoryStack[navHistoryIndex]);
        } else if (window.currentProjectId) {
            window.currentProjectId = null;
            try { localStorage.removeItem('skripsiku_active_project_id'); } catch (e) {}
            init();
            syncTopNavbar();
        }
    } else if (btn.id === 'btn-header-redo') {
        if (navHistoryIndex < navHistoryStack.length - 1) {
            navHistoryIndex += 1;
            applyNavSnapshot(navHistoryStack[navHistoryIndex]);
        }
    } else if (btn.id === 'btn-nav-search' && window.currentProjectId) {
        const mainEl = document.querySelector('.app-main');
        mainEl.innerHTML = renderSearchUI(window.currentProjectId);
        initSearch();
        syncTopNavbar();
    } else if (btn.id === 'btn-nav-outline' && window.currentProjectId) {
        const mainEl = document.querySelector('.app-main');
        mainEl.innerHTML = renderOutlineUI(window.currentProjectId);
        initOutline();
        syncTopNavbar();
    }
});


// --- Fungsi Hapus Proyek dari Aplikasi ---
async function deleteProjectById(targetId) {
    const pid = Number(targetId);
    if (!pid) return;
    const items = window.__skripsikuProjectsCache || [];
    const proj = items.find(x => Number(x.id) === pid);
    const label = proj ? `[#${pid}] ${proj.title}` : `#${pid}`;
    if (!confirm(`Yakin ingin menghapus proyek ${label} secara permanen? Semua bab dan referensinya akan ikut terhapus.`)) {
        return;
    }
    try {
        const res = await fetch(`/api/projects/${pid}`, { method: 'DELETE' });
        if (!res.ok) {
            alert('Gagal menghapus proyek dari server.');
            return;
        }
        window.__skripsikuProjectsCache = items.filter(x => Number(x.id) !== pid);
        renderSidebarProjects(window.__skripsikuProjectsCache);

        if (Number(window.currentProjectId) === pid) {
            window.currentProjectId = null;
            try { localStorage.removeItem('skripsiku_active_project_id'); } catch (e) {}
            closeProjectSidebar();
            init();
            syncTopNavbar();
        }
    } catch (err) {
        alert('Terjadi kesalahan jaringan saat menghapus proyek.');
    }
}

document.addEventListener('click', (ev) => {
    const btn = ev.target.closest('button');
    if (!btn) return;
    if (btn.id === 'btn-nav-delete-project' && window.currentProjectId) {
        deleteProjectById(window.currentProjectId);
    } else if (btn.hasAttribute('data-sb-delete-project')) {
        deleteProjectById(btn.getAttribute('data-sb-delete-project'));
    }
});


// --- Logika Select All & Hapus Terpilih di Sidebar ---
window.__sbSelectedIds = window.__sbSelectedIds || new Set();

function syncSidebarSelectionUI() {
    const checkboxes = Array.from(document.querySelectorAll('.sb-item-checkbox'));
    const validIds = new Set((window.__skripsikuProjectsCache || []).map(x => Number(x.id)));
    for (const id of Array.from(window.__sbSelectedIds)) {
        if (!validIds.has(id)) window.__sbSelectedIds.delete(id);
    }
    const selectAllCb = document.getElementById('sb-select-all-checkbox');
    const countEl = document.getElementById('sb-selected-count');
    const delBtn = document.getElementById('btn-sb-delete-selected');

    const totalSelected = window.__sbSelectedIds.size;
    if (countEl) countEl.textContent = String(totalSelected);
    if (delBtn) delBtn.disabled = totalSelected === 0;

    if (selectAllCb) {
        if (checkboxes.length === 0) {
            selectAllCb.checked = false;
            selectAllCb.indeterminate = false;
        } else {
            const checkedInView = checkboxes.filter(cb => cb.checked).length;
            selectAllCb.checked = checkedInView > 0 && checkedInView === checkboxes.length;
            selectAllCb.indeterminate = checkedInView > 0 && checkedInView < checkboxes.length;
        }
    }
}

document.addEventListener('change', (ev) => {
    const target = ev.target;
    if (!target) return;
    if (target.id === 'sb-select-all-checkbox') {
        const checkboxes = Array.from(document.querySelectorAll('.sb-item-checkbox'));
        checkboxes.forEach(cb => {
            cb.checked = target.checked;
            const pid = Number(cb.value);
            if (target.checked) window.__sbSelectedIds.add(pid);
            else window.__sbSelectedIds.delete(pid);
        });
        syncSidebarSelectionUI();
    } else if (target.classList.contains('sb-item-checkbox')) {
        const pid = Number(target.value);
        if (target.checked) window.__sbSelectedIds.add(pid);
        else window.__sbSelectedIds.delete(pid);
        syncSidebarSelectionUI();
    }
});

document.addEventListener('click', async (ev) => {
    const btn = ev.target.closest('button');
    if (!btn || btn.id !== 'btn-sb-delete-selected') return;
    const ids = Array.from(window.__sbSelectedIds);
    if (ids.length === 0) return;
    if (!confirm(`Yakin ingin menghapus ${ids.length} proyek terpilih secara permanen?`)) return;

    btn.disabled = true;
    const origText = btn.textContent;
    btn.textContent = 'Menghapus...';
    try {
        for (const pid of ids) {
            await fetch(`/api/projects/${pid}`, { method: 'DELETE' });
            window.__sbSelectedIds.delete(pid);
            if (Number(window.currentProjectId) === pid) {
                window.currentProjectId = null;
                try { localStorage.removeItem('skripsiku_active_project_id'); } catch (e) {}
            }
        }
        const items = window.__skripsikuProjectsCache || [];
        window.__skripsikuProjectsCache = items.filter(x => !ids.includes(Number(x.id)));
        renderSidebarProjects(window.__skripsikuProjectsCache);
        syncSidebarSelectionUI();
        if (!window.currentProjectId) {
            init();
            syncTopNavbar();
        }
    } finally {
        btn.textContent = origText;
        syncSidebarSelectionUI();
    }
});



// Ekspos fungsi modul ke global window agar dapat dipanggil lintas modul & HTML
window.formatProjectDate = formatProjectDate;
window.isProjectCompleted = isProjectCompleted;
window.openProjectSidebar = openProjectSidebar;
window.closeProjectSidebar = closeProjectSidebar;
window.refreshSidebarData = refreshSidebarData;
window.renderSidebarProjects = renderSidebarProjects;
window.openProjectFromSidebar = openProjectFromSidebar;
window.recordNavState = recordNavState;
window.updateHeaderNavButtons = updateHeaderNavButtons;
window.applyNavSnapshot = applyNavSnapshot;
window.syncTopNavbar = syncTopNavbar;
window.deleteProjectById = deleteProjectById;
window.syncSidebarSelectionUI = syncSidebarSelectionUI;

Object.defineProperties(window, {
    navHistoryStack: {
        get() { return navHistoryStack; },
        configurable: true
    },
    navHistoryIndex: {
        get() { return navHistoryIndex; },
        set(v) { navHistoryIndex = v; },
        configurable: true
    },
    isNavigatingHistory: {
        get() { return isNavigatingHistory; },
        set(v) { isNavigatingHistory = v; },
        configurable: true
    }
});


// === BACKUP & RESTORE PROYEK LOKAL (.JSON) DI SIDEBAR ARSIP ===
function ensureSidebarRestoreToolbar() {
    const listEl = document.getElementById('sidebar-project-list');
    if (!listEl || document.getElementById('sb-restore-toolbar')) return;
    const bar = document.createElement('div');
    bar.id = 'sb-restore-toolbar';
    bar.style.cssText = 'display:flex; align-items:center; justify-content:space-between; gap:8px; padding:8px 10px; margin-bottom:10px; background:#f0fdfa; border:1px dashed #14b8a6; border-radius:8px;';
    bar.innerHTML = `
        <span style="font-size:12px; color:#4f46e5; font-weight:600;">Cadangan Proyek Lokal (.json)</span>
        <input type="file" id="sb-restore-file-input" accept=".json" autocomplete="off" style="display:none;">
        <button type="button" id="sb-btn-restore-project" style="width:auto; margin:0; padding:5px 10px; font-size:12px; background:#4f46e5; color:#fff; border:none; border-radius:6px; cursor:pointer; font-weight:600;">
            + Restore (.json)
        </button>
    `;
    listEl.insertAdjacentElement('beforebegin', bar);

    const fileInp = document.getElementById('sb-restore-file-input');
    const btnRestore = document.getElementById('sb-btn-restore-project');

    btnRestore?.addEventListener('click', () => {
        if (fileInp) {
            fileInp.value = '';
            fileInp.click();
        }
    });

    fileInp?.addEventListener('change', async () => {
        const f = fileInp.files?.[0];
        if (!f) return;
        if (btnRestore) {
            btnRestore.disabled = true;
            btnRestore.textContent = 'Memulihkan...';
        }
        try {
            const fd = new FormData();
            fd.append('file', f);
            const res = await fetch('/api/projects/restore', { method: 'POST', body: fd });
            if (!res.ok) {
                const errTxt = await res.text();
                alert(`Gagal memulihkan proyek (${res.status}): ${errTxt}`);
                return;
            }
            const restored = await res.json();
            alert(`Proyek "#${restored.id} - ${restored.title}" berhasil dipulihkan ke Arsip Proyek!`);
            await refreshSidebarData();
        } catch (err) {
            alert(`Gagal menghubungi server: ${err.message}`);
        } finally {
            fileInp.value = '';
            if (btnRestore) {
                btnRestore.disabled = false;
                btnRestore.textContent = '+ Restore (.json)';
            }
        }
    });
}

document.addEventListener('click', (e) => {
    const btn = e.target.closest?.('[data-sb-backup-project]');
    if (!btn) return;
    const pid = btn.getAttribute('data-sb-backup-project');
    if (pid) {
        window.open(`/api/projects/${pid}/backup`, '_blank');
    }
});
