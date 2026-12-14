// ==============================================================================
// Journal Multi-Author Form Enhancer (Afiliasi, Email & Penulis 2, 3, dst.)
// ==============================================================================
(() => {
    function getSavedJournalMeta() {
        try {
            return JSON.parse(localStorage.getItem('skripsiku_journal_author_meta') || '{}');
        } catch (_) {
            return {};
        }
    }

    function saveJournalMeta(aff, email) {
        try {
            localStorage.setItem('skripsiku_journal_author_meta', JSON.stringify({ affiliation: aff, email: email }));
        } catch (_) {}
    }

    function addExtraAuthorRow(listEl, data = {}) {
        const idx = listEl.querySelectorAll('.lst-jauthor-extra-row').length + 2;
        const row = document.createElement('div');
        row.className = 'lst-jauthor-extra-row';
        row.innerHTML = `
            <div class="lst-jauthor-extra-head">
                <span>Penulis ${idx} (Tanpa Gelar)</span>
                <button type="button" class="lst-jauthor-del-btn">Hapus</button>
            </div>
            <div class="lst-jauthor-extra-grid">
                <div>
                    <label style="display:block; font-size:0.74rem; font-weight:600; margin-bottom:4px;">Nama Penulis ${idx}:</label>
                    <input type="text" class="lst-ja-name" placeholder="Nama lengkap tanpa gelar" value="${(data.name || '').replace(/"/g, '&quot;')}" style="width:100%; height:38px;">
                </div>
                <div>
                    <label style="display:block; font-size:0.74rem; font-weight:600; margin-bottom:4px;">Afiliasi / Institusi (Kota, Negara):</label>
                    <input type="text" class="lst-ja-aff" placeholder="Contoh: UIN SATU Tulungagung, Tulungagung, Indonesia" value="${(data.affiliation || '').replace(/"/g, '&quot;')}" style="width:100%; height:38px;">
                </div>
                <div>
                    <label style="display:block; font-size:0.74rem; font-weight:600; margin-bottom:4px;">Email Penulis ${idx}:</label>
                    <input type="email" class="lst-ja-email" placeholder="nama@email.ac.id" value="${(data.email || '').replace(/"/g, '&quot;')}" style="width:100%; height:38px;">
                </div>
            </div>
        `;
        row.querySelector('.lst-jauthor-del-btn').addEventListener('click', () => {
            row.remove();
            // Perbarui penomoran Penulis 2, 3, ...
            listEl.querySelectorAll('.lst-jauthor-extra-row').forEach((r, i) => {
                const n = i + 2;
                const sp = r.querySelector('.lst-jauthor-extra-head span');
                if (sp) sp.textContent = `Penulis ${n} (Tanpa Gelar)`;
            });
        });
        listEl.appendChild(row);
    }

    function collectJournalAuthors() {
        const name1 = (document.getElementById('init-author-name')?.value || '').trim();
        const aff1 = (document.getElementById('init-journal-aff1')?.value || '').trim();
        const email1 = (document.getElementById('init-journal-email1')?.value || '').trim();
        if (aff1 || email1) saveJournalMeta(aff1, email1);

        const authors = [];
        if (name1) {
            authors.push({ name: name1, affiliation: aff1, email: email1 });
        }
        document.querySelectorAll('#lst-jauthors-extra-list .lst-jauthor-extra-row').forEach((row) => {
            const nm = (row.querySelector('.lst-ja-name')?.value || '').trim();
            const af = (row.querySelector('.lst-ja-aff')?.value || '').trim();
            const em = (row.querySelector('.lst-ja-email')?.value || '').trim();
            if (nm) authors.push({ name: nm, affiliation: af, email: em });
        });
        return authors;
    }

    function syncJournalAuthorBox() {
        const authorInp = document.getElementById('init-author-name');
        const nimInp = document.getElementById('init-student-id');
        if (!authorInp || !nimInp) return;

        let box = document.getElementById('lst-journal-authors-box');
        if (!box) {
            const saved = getSavedJournalMeta();
            const defaultAff = saved.affiliation || 'Universitas Islam Negeri Sayyid Ali Rahmatullah Tulungagung, Tulungagung, Indonesia';
            const defaultEmail = saved.email || '';

            // Temukan baris yang membungkus Nama Penulis & NIM agar bersandingan rapi tepat di bawahnya
            let anchorRow = authorInp.parentElement;
            while (anchorRow && anchorRow.parentElement && !anchorRow.contains(nimInp)) {
                anchorRow = anchorRow.parentElement;
            }
            if (!anchorRow || !anchorRow.parentNode) return;

            box = document.createElement('div');
            box.id = 'lst-journal-authors-box';
            box.className = 'lst-jauthors-box';
            box.innerHTML = `
                <div class="lst-jauthors-head">
                    <div>
                        <strong>Identitas Penulis Artikel Jurnal (Template Baku)</strong>
                        <small>Nama Penulis 1 diambil dari kolom Nama Penulis di atas (tanpa gelar). Tambahkan Penulis 2, 3, dst. bila lebih dari satu.</small>
                    </div>
                    <button type="button" id="lst-btn-add-jauthor" class="lst-jauthor-add-btn">+ Tambah Penulis</button>
                </div>
                <div class="lst-jauthor-grid">
                    <div>
                        <label for="init-journal-aff1" style="display:block; font-size:0.78rem; font-weight:600; margin-bottom:4px;">Afiliasi / Institusi Penulis 1 (Kota, Negara):</label>
                        <input type="text" id="init-journal-aff1" placeholder="Contoh: UIN SATU Tulungagung, Tulungagung, Indonesia" value="${defaultAff.replace(/"/g, '&quot;')}" style="width:100%; height:38px;">
                    </div>
                    <div>
                        <label for="init-journal-email1" style="display:block; font-size:0.78rem; font-weight:600; margin-bottom:4px;">Email Penulis 1:</label>
                        <input type="email" id="init-journal-email1" placeholder="contoh@uinsatu.ac.id" value="${defaultEmail.replace(/"/g, '&quot;')}" style="width:100%; height:38px;">
                    </div>
                </div>
                <div id="lst-jauthors-extra-list"></div>
            `;

            anchorRow.parentNode.insertBefore(box, anchorRow.nextSibling);

            const addBtn = document.getElementById('lst-btn-add-jauthor');
            const extraList = document.getElementById('lst-jauthors-extra-list');
            addBtn?.addEventListener('click', () => addExtraAuthorRow(extraList, { affiliation: document.getElementById('init-journal-aff1')?.value || defaultAff }));
        }

        const dt = (document.getElementById('doc_type')?.value || '').toLowerCase().trim();
        box.style.display = dt === 'jurnal' ? 'block' : 'none';
    }

    // Intercept POST /api/projects/ agar otomatis menyertakan journal_authors saat membuat Jurnal
    if (!window.__LST_JOURNAL_AUTHORS_FETCH__) {
        window.__LST_JOURNAL_AUTHORS_FETCH__ = true;
        const origFetch = window.fetch.bind(window);
        window.fetch = async function (input, init) {
            try {
                const url = typeof input === 'string' ? input : (input?.url || '');
                const method = (init?.method || 'GET').toUpperCase();
                if (method === 'POST' && /\/api\/projects\/?$/i.test(url) && typeof init?.body === 'string') {
                    const bodyObj = JSON.parse(init.body);
                    if (String(bodyObj.doc_type || '').toLowerCase() === 'jurnal') {
                        bodyObj.journal_authors = collectJournalAuthors();
                        init = { ...init, body: JSON.stringify(bodyObj) };
                    }
                }
            } catch (_) {}
            return origFetch(input, init);
        };
    }

    document.addEventListener('DOMContentLoaded', () => {
        syncJournalAuthorBox();
        const dash = document.getElementById('app-dashboard-shell') || document.body;
        if ('MutationObserver' in window) {
            let scheduled = false;
            const mo = new MutationObserver(() => {
                if (scheduled) return;
                scheduled = true;
                requestAnimationFrame(() => {
                    scheduled = false;
                    syncJournalAuthorBox();
                });
            });
            mo.observe(dash, { childList: true, subtree: true });
        }
    });

    document.addEventListener('change', (e) => {
        if (e.target && e.target.id === 'doc_type') syncJournalAuthorBox();
    });
    document.addEventListener('click', () => setTimeout(syncJournalAuthorBox, 40));
})();

