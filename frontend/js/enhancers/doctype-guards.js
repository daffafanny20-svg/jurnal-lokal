// ==============================================================================
// Auto-Lock & Hide Redundant DocType Dropdown on Card Selection
// ==============================================================================
(() => {
    const TYPE_LABELS = {
        makalah: 'Makalah Akademik',
        jurnal: 'Artikel Jurnal Ilmiah',
        skripsi: 'Skripsi / Tugas Akhir',
    };

    let selectedCardType = null;

    function isDocTypeSelect(sel) {
        if (!sel || sel.tagName !== 'SELECT') return false;
        const optsText = Array.from(sel.options || [])
            .map((o) => `${o.value || ''} ${o.textContent || ''}`.toLowerCase())
            .join(' ');
        const hits = ['makalah', 'jurnal', 'skripsi'].filter((k) => optsText.includes(k));
        return hits.length >= 2;
    }

    function detectCardDocType(targetEl) {
        if (!targetEl) return null;
        // Abaikan klik di dalam area Library Search agar tidak tertukar dengan filter sumber/jenis pustaka
        if (targetEl.closest('#workspace-library, [id*="library"], .lst-src-filter-bar')) return null;

        const card = targetEl.closest(
            '[data-doc-type], [data-doctype], [data-project-type], .doc-type-card, .lst-tile, .card, button'
        );
        if (!card) return null;

        const attrVal = (
            card.getAttribute('data-doc-type') ||
            card.getAttribute('data-doctype') ||
            card.getAttribute('data-project-type') ||
            card.getAttribute('onclick') ||
            ''
        ).toLowerCase();

        if (attrVal.includes('makalah')) return 'makalah';
        if (attrVal.includes('jurnal') || attrVal.includes('journal')) return 'jurnal';
        if (attrVal.includes('skripsi') || attrVal.includes('thesis')) return 'skripsi';

        // Cek teks kartu pemilihan karya di workspace Penulisan Karya
        const txt = (card.textContent || '').toLowerCase().replace(/\s+/g, ' ').trim();
        if (txt.length > 260) return null;
        if (txt.includes('mulai buat makalah') || txt.includes('makalah akademik')) return 'makalah';
        if (txt.includes('mulai buat jurnal') || txt.includes('artikel jurnal ilmiah')) return 'jurnal';
        if (txt.includes('mulai buat skripsi') || txt.includes('skripsi / tugas akhir')) return 'skripsi';

        return null;
    }

    function findMatchingOptionValue(sel, typeKey) {
        const opts = Array.from(sel.options || []);
        const exact = opts.find((o) => String(o.value || '').toLowerCase() === typeKey);
        if (exact) return exact.value;
        const partial = opts.find((o) => {
            const comb = `${o.value || ''} ${o.textContent || ''}`.toLowerCase();
            if (typeKey === 'jurnal') return comb.includes('jurnal') || comb.includes('journal');
            if (typeKey === 'skripsi') return comb.includes('skripsi') || comb.includes('thesis');
            return comb.includes(typeKey);
        });
        return partial ? partial.value : null;
    }

    function lockDocTypeSelect(sel, forcedType) {
        if (!sel) return;

        // 1. Jika kartu baru diklik, sinkronkan nilai <select> dan picu event agar aturan kartu ikut berjalan
        if (forcedType) {
            const matchVal = findMatchingOptionValue(sel, forcedType);
            if (matchVal !== null && sel.value !== matchVal) {
                sel.value = matchVal;
                sel.dispatchEvent(new Event('input', { bubbles: true }));
                sel.dispatchEvent(new Event('change', { bubbles: true }));
            }
        }

        const currentOpt = Array.from(sel.options || []).find((o) => o.value === sel.value);
        const currentKey = forcedType || (
            String(sel.value || '').toLowerCase().includes('jurnal') ? 'jurnal'
            : String(sel.value || '').toLowerCase().includes('skripsi') ? 'skripsi'
            : 'makalah'
        );
        const displayLabel = TYPE_LABELS[currentKey] || (currentOpt ? currentOpt.textContent.trim() : currentKey);

        // 2. Sembunyikan <select>, custom dropdown .lst-select-wrap, dan label/grup field-nya
        sel.classList.add('lst-doctype-locked-hidden');
        const nextWrap = sel.nextElementSibling?.classList.contains('lst-select-wrap')
            ? sel.nextElementSibling
            : sel.parentElement?.querySelector('.lst-select-wrap');
        if (nextWrap) nextWrap.classList.add('lst-doctype-locked-hidden');

        // Cari wrapper field terdekat (mis. .form-group / div berisi 1 label + 1 select)
        const fieldGroup = sel.closest('.form-group, .input-group') || sel.parentElement;
        if (fieldGroup && fieldGroup.querySelectorAll('input:not([type="hidden"]), textarea').length === 0) {
            fieldGroup.classList.add('lst-doctype-locked-hidden');
            // Tampilkan lencana ringkas read-only tepat di atas grup yang disembunyikan
            let pill = fieldGroup.previousElementSibling;
            if (!pill || !pill.classList.contains('lst-doctype-locked-pill')) {
                pill = document.createElement('div');
                pill.className = 'lst-doctype-locked-pill';
                fieldGroup.parentNode.insertBefore(pill, fieldGroup);
            }
            pill.innerHTML = `<span class="lst-dt-dot"></span><span>Jenis Karya: ${displayLabel}</span><small>&bull; Otomatis</small>`;
        } else if (sel.id) {
            const lbl = document.querySelector(`label[for="${sel.id}"]`);
            if (lbl) lbl.classList.add('lst-doctype-locked-hidden');
        }
    }

    function applyLockToVisibleDocTypeSelects() {
        const dash = document.getElementById('app-dashboard-shell') || document.body;
        dash.querySelectorAll('select').forEach((sel) => {
            if (!isDocTypeSelect(sel)) return;
            // Kunci & sembunyikan otomatis bila kartu sudah dipilih ATAU select sudah punya nilai preset
            if (selectedCardType || (sel.value && sel.value.trim() !== '')) {
                lockDocTypeSelect(sel, selectedCardType);
            }
        });
    }

    document.addEventListener('click', (e) => {
        const detected = detectCardDocType(e.target);
        if (detected) {
            selectedCardType = detected;
            setTimeout(applyLockToVisibleDocTypeSelects, 20);
            setTimeout(applyLockToVisibleDocTypeSelects, 120);
            setTimeout(applyLockToVisibleDocTypeSelects, 300);
        }
    }, true);

    document.addEventListener('DOMContentLoaded', () => {
        applyLockToVisibleDocTypeSelects();
        const dash = document.getElementById('app-dashboard-shell') || document.body;
        if ('MutationObserver' in window) {
            let scheduled = false;
            const mo = new MutationObserver(() => {
                if (scheduled) return;
                scheduled = true;
                requestAnimationFrame(() => {
                    scheduled = false;
                    applyLockToVisibleDocTypeSelects();
                });
            });
            mo.observe(dash, { childList: true, subtree: true });
        }
    });
})();


// ==============================================================================
// Skripsi-Only Feature Guard (Masukkan Data & Pengolahan Transkrip)
// ==============================================================================
(() => {
    const projectTypeCache = new Map();
    const DATA_TEXT_RE = /(masukkan\s*data|input\s*data|pengolahan\s*transkrip|olah\s*transkrip|transkrip\s*wawancara|data\s*(?:penelitian|lapangan|empiris)|research\s*input)/i;
    const PROTECTED_ID_RE = /^(app-dashboard-shell|app-landing-shell|workspace-|project-view|main-content)/i;

    function normType(raw) {
        const s = String(raw || '').toLowerCase().trim();
        if (!s) return '';
        if (s.includes('skripsi') || s.includes('thesis') || s.includes('tugas akhir')) return 'skripsi';
        if (s.includes('makalah') || s.includes('paper')) return 'makalah';
        if (s.includes('jurnal') || s.includes('journal') || s.includes('artikel')) return 'jurnal';
        return '';
    }

    function cacheProjectRecord(obj) {
        if (!obj || typeof obj !== 'object') return;
        const pid = obj.id ?? obj.project_id ?? obj._id;
        const rawType = obj.doc_type || obj.document_type || obj.project_type || obj.jenis || obj.type;
        const t = normType(rawType);
        if (pid !== undefined && pid !== null && t) {
            projectTypeCache.set(String(pid), t);
        }
    }

    function ingestProjectsPayload(payload) {
        if (!payload) return;
        if (Array.isArray(payload)) {
            payload.forEach(cacheProjectRecord);
        } else if (typeof payload === 'object') {
            cacheProjectRecord(payload);
            const nested = payload.projects || payload.items || payload.data || payload.project;
            if (Array.isArray(nested)) nested.forEach(cacheProjectRecord);
            else if (nested && typeof nested === 'object') cacheProjectRecord(nested);
        }
    }

    function getActiveDocType() {
        // 1. Cek dari active project id di localStorage + cache API
        const activeId = localStorage.getItem('skripsiku_active_project_id');
        if (activeId && projectTypeCache.has(String(activeId))) {
            return projectTypeCache.get(String(activeId));
        }

        const dash = document.getElementById('app-dashboard-shell') || document.body;

        // 2. Cek dari badge / header proyek aktif yang sedang terlihat
        const badgeSelectors = [
            '#project-doc-type',
            '#project-type-badge',
            '[data-active-doc-type]',
            '.project-header .badge',
            '#project-view .badge',
            '.lst-doctype-locked-pill',
        ];
        for (const sel of badgeSelectors) {
            const el = dash.querySelector(sel);
            if (!el) continue;
            const st = window.getComputedStyle(el);
            if (st.display === 'none' || st.visibility === 'hidden') continue;
            const t = normType(el.getAttribute('data-active-doc-type') || el.textContent);
            if (t) return t;
        }

        // 3. Cek dari <select> jenis dokumen di form proyek bila ada
        const selects = dash.querySelectorAll('select');
        for (const sel of selects) {
            const optsTxt = Array.from(sel.options || []).map((o) => o.value + ' ' + o.textContent).join(' ').toLowerCase();
            if (optsTxt.includes('skripsi') && (optsTxt.includes('makalah') || optsTxt.includes('jurnal'))) {
                const t = normType(sel.value);
                if (t) return t;
            }
        }

        return '';
    }

    function isProtectedContainer(el) {
        if (!el || el === document.body || el === document.documentElement) return true;
        if (el.id && PROTECTED_ID_RE.test(el.id)) return true;
        if (el.querySelector('#workspace-writing, #workspace-library, #workspace-ppt, #workspace-humanizer')) return true;
        return false;
    }

    function collectSkripsiOnlyElements() {
        const dash = document.getElementById('app-dashboard-shell') || document.body;
        const found = new Set();

        // A. Elemen berdasarkan atribut / ID eksplisit
        dash.querySelectorAll(
            '[id*="research-input" i], [id*="research_input" i], [id*="transkrip" i], [id*="transcript" i], ' +
            '[data-tab*="research" i], [data-tab*="transkrip" i], [data-tab*="transcript" i], [data-tab*="data-penelitian" i], ' +
            '[data-section*="research" i], [data-section*="transkrip" i], [data-target*="research-input" i], [data-target*="transkrip" i]'
        ).forEach((el) => {
            if (!isProtectedContainer(el)) found.add(el);
        });

        // B. Tombol / tab navigasi dengan teks Masukkan Data atau Pengolahan Transkrip
        dash.querySelectorAll('button, a, [role="tab"], .tab-btn, .nav-tab').forEach((btn) => {
            if (btn.closest('.lst-src-filter-bar, .feature-sidebar')) return;
            const txt = (btn.textContent || '').replace(/\s+/g, ' ').trim();
            if (txt.length > 0 && txt.length <= 80 && DATA_TEXT_RE.test(txt)) {
                found.add(btn);
            }
        });

        // C. Kartu / panel / section yang judulnya adalah Masukkan Data atau Pengolahan Transkrip
        dash.querySelectorAll('h2, h3, h4, .card-title, .section-title').forEach((hd) => {
            if (hd.closest('.lst-landing')) return;
            const txt = (hd.textContent || '').replace(/\s+/g, ' ').trim();
            if (txt.length > 0 && txt.length <= 90 && DATA_TEXT_RE.test(txt)) {
                const container = hd.closest('.card, section, .tab-pane, .panel, [id*="research" i], [id*="transkrip" i]') || hd.parentElement;
                if (container && !isProtectedContainer(container)) {
                    found.add(container);
                }
            }
        });

        return Array.from(found);
    }

    function enforceSkripsiOnlyVisibility() {
        const docType = getActiveDocType();
        if (!docType) return;

        const allowResearchInputs = (docType === 'skripsi' || docType === 'jurnal');
        const targets = collectSkripsiOnlyElements();
        if (!targets.length) return;

        let hidActiveTab = false;
        let tabParent = null;

        targets.forEach((el) => {
            if (!allowResearchInputs) {
                const isTab = el.matches('button, a, [role="tab"], .tab-btn, .nav-tab');
                if (isTab && (el.classList.contains('active') || el.getAttribute('aria-selected') === 'true')) {
                    hidActiveTab = true;
                    tabParent = el.parentElement;
                }
                el.classList.add('lst-skripsi-only-hidden');
            } else {
                el.classList.remove('lst-skripsi-only-hidden');
            }
        });

        // Jika tab yang sedang aktif baru saja disembunyikan, pindah otomatis ke tab pertama yang terlihat
        if (hidActiveTab && tabParent) {
            const fallbackTab = Array.from(tabParent.querySelectorAll('button, a, [role="tab"], .tab-btn, .nav-tab'))
                .find((b) => !b.classList.contains('lst-skripsi-only-hidden') && window.getComputedStyle(b).display !== 'none');
            if (fallbackTab) fallbackTab.click();
        }
    }

    // Intercept fetch read-only untuk menyimpan mapping project_id -> doc_type
    if (!window.__LST_SKRIPSI_GUARD_FETCH__) {
        window.__LST_SKRIPSI_GUARD_FETCH__ = true;
        const origFetch = window.fetch.bind(window);
        window.fetch = async function (...args) {
            const res = await origFetch(...args);
            try {
                const reqUrl = typeof args[0] === 'string' ? args[0] : (args[0]?.url || '');
                if (reqUrl.includes('/api/projects') && res.ok) {
                    res.clone().json().then((payload) => {
                        ingestProjectsPayload(payload);
                        setTimeout(enforceSkripsiOnlyVisibility, 40);
                        setTimeout(enforceSkripsiOnlyVisibility, 200);
                    }).catch(() => {});
                }
            } catch (_) {}
            return res;
        };
    }

    document.addEventListener('DOMContentLoaded', () => {
        enforceSkripsiOnlyVisibility();
        const dash = document.getElementById('app-dashboard-shell') || document.body;
        if ('MutationObserver' in window) {
            let scheduled = false;
            const mo = new MutationObserver(() => {
                if (scheduled) return;
                scheduled = true;
                requestAnimationFrame(() => {
                    scheduled = false;
                    enforceSkripsiOnlyVisibility();
                });
            });
            mo.observe(dash, { childList: true, subtree: true });
        }
    });

    document.addEventListener('click', () => {
        setTimeout(enforceSkripsiOnlyVisibility, 50);
        setTimeout(enforceSkripsiOnlyVisibility, 220);
    });
})();


