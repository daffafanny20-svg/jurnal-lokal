// ==============================================================================
// Progressive UI Enhancer: Upload Dropzone Interaktif & Preset Tahun Cepat
// ==============================================================================
(() => {
    function formatBytes(bytes) {
        if (!bytes || bytes <= 0) return '';
        const units = ['B', 'KB', 'MB', 'GB'];
        const i = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
        return `${(bytes / Math.pow(1024, i)).toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
    }

    function enhanceFileInput(input) {
        if (!input || input.dataset.lstEnhanced === '1') return;
        input.dataset.lstEnhanced = '1';

        const acceptText = (input.getAttribute('accept') || '')
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean)
            .join(', ');

        const card = document.createElement('div');
        card.className = 'lst-upload-card';
        card.setAttribute('role', 'button');
        card.setAttribute('tabindex', '0');

        const defaultTitle = 'Pilih atau seret berkas ke sini';
        const defaultSub = acceptText
            ? `Format didukung: ${acceptText} • Klik untuk memilih file`
            : 'Klik untuk memilih berkas dari perangkat Anda';

        card.innerHTML = `
            <div class="lst-upload-left">
                <div class="lst-upload-badge">
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
                        <polyline points="17 8 12 3 7 8"/>
                        <line x1="12" y1="3" x2="12" y2="15"/>
                    </svg>
                </div>
                <div class="lst-upload-meta">
                    <div class="lst-upload-title">${defaultTitle}</div>
                    <div class="lst-upload-sub">${defaultSub}</div>
                </div>
            </div>
            <div class="lst-upload-cta">Pilih File</div>
        `;

        const titleEl = card.querySelector('.lst-upload-title');
        const subEl = card.querySelector('.lst-upload-sub');
        const ctaEl = card.querySelector('.lst-upload-cta');

        function syncFileState() {
            const files = input.files;
            if (files && files.length > 0) {
                const f = files[0];
                card.classList.add('has-file');
                titleEl.textContent = f.name;
                const sizeStr = formatBytes(f.size);
                subEl.textContent = sizeStr ? `Siap diproses • Ukuran: ${sizeStr}` : 'Berkas siap diproses';
                ctaEl.textContent = 'Ganti File';
            } else {
                card.classList.remove('has-file');
                titleEl.textContent = defaultTitle;
                subEl.textContent = defaultSub;
                ctaEl.textContent = 'Pilih File';
            }
        }

        // Sembunyikan input file asli tanpa menghapusnya agar semua event & .files tetap utuh
        input.style.position = 'absolute';
        input.style.opacity = '0';
        input.style.width = '1px';
        input.style.height = '1px';
        input.style.pointerEvents = 'none';
        input.style.overflow = 'hidden';

        input.parentNode.insertBefore(card, input.nextSibling);

        card.addEventListener('click', () => input.click());
        card.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                input.click();
            }
        });

        card.addEventListener('dragover', (e) => {
            e.preventDefault();
            card.classList.add('is-dragover');
        });
        card.addEventListener('dragleave', () => {
            card.classList.remove('is-dragover');
        });
        card.addEventListener('drop', (e) => {
            e.preventDefault();
            card.classList.remove('is-dragover');
            if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                try {
                    input.files = e.dataTransfer.files;
                } catch (_) {}
                input.dispatchEvent(new Event('change', { bubbles: true }));
                syncFileState();
            }
        });

        input.addEventListener('change', syncFileState);
        syncFileState();
    }

    function enhanceYearInput(numInput) {
        if (!numInput || numInput.dataset.lstYearEnhanced === '1') return;
        const idLower = (numInput.id || numInput.name || '').toLowerCase();
        const labelText = (numInput.closest('div')?.querySelector('label')?.textContent || '').toLowerCase();
        if (!idLower.includes('year') && !idLower.includes('tahun') && !labelText.includes('tahun')) {
            return;
        }
        numInput.dataset.lstYearEnhanced = '1';

        const presets = ['2015', '2020', '2022', '2024'];
        const bar = document.createElement('div');
        bar.className = 'lst-year-presets';

        presets.forEach((yr) => {
            const chip = document.createElement('button');
            chip.type = 'button';
            chip.className = 'lst-year-chip';
            chip.textContent = yr + '+';
            if (String(numInput.value) === yr) chip.classList.add('is-selected');

            chip.addEventListener('click', () => {
                numInput.value = yr;
                numInput.dispatchEvent(new Event('input', { bubbles: true }));
                numInput.dispatchEvent(new Event('change', { bubbles: true }));
                bar.querySelectorAll('.lst-year-chip').forEach((c) => {
                    c.classList.toggle('is-selected', c === chip);
                });
            });
            bar.appendChild(chip);
        });

        numInput.addEventListener('input', () => {
            bar.querySelectorAll('.lst-year-chip').forEach((c) => {
                c.classList.toggle('is-selected', c.textContent.replace('+', '') === String(numInput.value));
            });
        });

        numInput.parentNode.appendChild(bar);
    }

    function scanDashboardControls() {
        const dash = document.getElementById('app-dashboard-shell') || document.body;
        dash.querySelectorAll('input[type="file"]').forEach(enhanceFileInput);
        // Preset tahun dipindahkan ke dalam pop-up kalender tahun agar layout sejajar
    }

    document.addEventListener('DOMContentLoaded', () => {
        scanDashboardControls();
        const dash = document.getElementById('app-dashboard-shell') || document.body;
        if ('MutationObserver' in window) {
            const mo = new MutationObserver(() => {
                window.__LST_60FPS_TICK__ ? window.__LST_60FPS_TICK__(scanDashboardControls) : scanDashboardControls();
            });
            mo.observe(dash, { childList: true, subtree: true });
        }
    });
})();


