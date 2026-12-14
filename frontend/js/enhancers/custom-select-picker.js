// ==============================================================================
// Non-Native Modern Dropdown & Custom Calendar/Year Picker (Lazy Student Tools)
// ==============================================================================
(() => {
    const MONTHS_ID = [
        'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
        'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'
    ];
    const DAYS_ID = ['Min', 'Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab'];

    function closeAllPopups(exceptEl) {
        document.querySelectorAll('.lst-select-wrap.is-open').forEach((w) => {
            if (w !== exceptEl) w.classList.remove('is-open', 'lst-open-up');
        });
        document.querySelectorAll('.lst-cal-popover.is-open').forEach((p) => {
            if (p !== exceptEl) p.classList.remove('is-open');
        });
    }

    document.addEventListener('click', (e) => {
        if (!e.target.closest('.lst-select-wrap') && !e.target.closest('.lst-date-wrap')) {
            closeAllPopups(null);
        }
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') closeAllPopups(null);
    });

    // 1. Custom Non-Native Dropdown (<select>)
    function enhanceSelect(sel) {
        if (!sel || sel.multiple || sel.dataset.lstSelectEnhanced === '1') return;
        sel.dataset.lstSelectEnhanced = '1';

        const wrap = document.createElement('div');
        wrap.className = 'lst-select-wrap';

        const trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.className = 'lst-select-trigger';
        trigger.innerHTML = `
            <span class="lst-select-label"></span>
            <svg class="lst-select-chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round">
                <polyline points="6 9 12 15 18 9"></polyline>
            </svg>
        `;

        const menu = document.createElement('div');
        menu.className = 'lst-select-menu';
        menu.setAttribute('role', 'listbox');

        const labelEl = trigger.querySelector('.lst-select-label');

        function syncSelectVisibility() {
            const isHidden = sel.hidden || sel.style.display === 'none' || sel.classList.contains('hidden') || sel.classList.contains('lst-doctype-locked-hidden');
            wrap.style.display = isHidden ? 'none' : '';
        }

        function rebuildOptions() {
            syncSelectVisibility();
            const opts = Array.from(sel.options || []);
            const currentVal = sel.value;
            const selectedOpt = opts.find((o) => o.value === currentVal) || opts[0];
            labelEl.textContent = selectedOpt ? selectedOpt.textContent.trim() : 'Pilih opsi';

            menu.innerHTML = '';
            opts.forEach((opt) => {
                const item = document.createElement('button');
                item.type = 'button';
                item.className = 'lst-select-opt' + (opt.value === sel.value ? ' is-selected' : '');
                item.setAttribute('role', 'option');
                item.disabled = opt.disabled;
                item.innerHTML = `<span>${opt.textContent.trim()}</span><span class="lst-select-check">&#10003;</span>`;
                item.addEventListener('click', (e) => {
                    e.stopPropagation();
                    if (sel.value !== opt.value) {
                        sel.value = opt.value;
                        sel.dispatchEvent(new Event('input', { bubbles: true }));
                        sel.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                    rebuildOptions();
                    wrap.classList.remove('is-open', 'lst-open-up');
                });
                menu.appendChild(item);
            });
        }

        // Sembunyikan <select> asli secara aman tanpa menghapusnya dari DOM
        sel.style.position = 'absolute';
        sel.style.opacity = '0';
        sel.style.width = '1px';
        sel.style.height = '1px';
        sel.style.pointerEvents = 'none';
        sel.style.margin = '0';

        sel.parentNode.insertBefore(wrap, sel.nextSibling);
        wrap.appendChild(trigger);
        wrap.appendChild(menu);

        trigger.addEventListener('click', (e) => {
            e.stopPropagation();
            const willOpen = !wrap.classList.contains('is-open');
            closeAllPopups(wrap);
            if (willOpen) {
                rebuildOptions();
                const rect = trigger.getBoundingClientRect();
                const spaceBelow = window.innerHeight - rect.bottom;
                wrap.classList.toggle('lst-open-up', spaceBelow < 240 && rect.top > 240);
                wrap.classList.add('is-open');
            } else {
                wrap.classList.remove('is-open', 'lst-open-up');
            }
        });

        sel.addEventListener('change', rebuildOptions);
        if ('MutationObserver' in window) {
            const optObs = new MutationObserver(rebuildOptions);
            optObs.observe(sel, { childList: true, subtree: true, attributes: true });
        }
        rebuildOptions();
    }

    // 2. Custom Non-Native Date Calendar Picker (<input type="date">)
    function enhanceDateInput(dateInput) {
        if (!dateInput || dateInput.dataset.lstDateEnhanced === '1') return;
        dateInput.dataset.lstDateEnhanced = '1';

        const wrap = document.createElement('div');
        wrap.className = 'lst-date-wrap';

        const trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.className = 'lst-date-trigger';
        trigger.innerHTML = `
            <span class="lst-date-text">Pilih tanggal</span>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#4f46e5" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
                <rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>
            </svg>
        `;

        const pop = document.createElement('div');
        pop.className = 'lst-cal-popover';

        const textEl = trigger.querySelector('.lst-date-text');
        const today = new Date();
        let viewYear = today.getFullYear();
        let viewMonth = today.getMonth();

        function parseValue() {
            const v = (dateInput.value || '').trim();
            const m = v.match(/^(\d{4})-(\d{2})-(\d{2})$/);
            if (!m) return null;
            return { y: Number(m[1]), m: Number(m[2]) - 1, d: Number(m[3]) };
        }

        function syncLabel() {
            const p = parseValue();
            textEl.textContent = p ? `${p.d} ${MONTHS_ID[p.m]} ${p.y}` : 'Pilih tanggal...';
        }

        function renderCalendar() {
            const sel = parseValue();
            const firstDay = new Date(viewYear, viewMonth, 1).getDay();
            const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();

            let daysHtml = '';
            for (let i = 0; i < firstDay; i++) daysHtml += '<span></span>';
            for (let d = 1; d <= daysInMonth; d++) {
                const isToday = d === today.getDate() && viewMonth === today.getMonth() && viewYear === today.getFullYear();
                const isSel = sel && d === sel.d && viewMonth === sel.m && viewYear === sel.y;
                daysHtml += `<button type="button" class="lst-cal-day ${isToday ? 'is-today' : ''} ${isSel ? 'is-selected' : ''}" data-day="${d}">${d}</button>`;
            }

            pop.innerHTML = `
                <div class="lst-cal-head">
                    <button type="button" class="lst-cal-nav" data-dir="-1">&#8249;</button>
                    <span class="lst-cal-title">${MONTHS_ID[viewMonth]} ${viewYear}</span>
                    <button type="button" class="lst-cal-nav" data-dir="1">&#8250;</button>
                </div>
                <div class="lst-cal-weekdays">${DAYS_ID.map((w) => `<span>${w}</span>`).join('')}</div>
                <div class="lst-cal-days">${daysHtml}</div>
                <div class="lst-cal-foot">
                    <button type="button" class="lst-cal-foot-btn" data-act="today">Hari Ini</button>
                    <button type="button" class="lst-cal-foot-btn" data-act="clear" style="background:#f1f5f9; color:#475569;">Reset</button>
                </div>
            `;

            pop.querySelectorAll('.lst-cal-nav').forEach((btn) => {
                btn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    viewMonth += Number(btn.getAttribute('data-dir'));
                    if (viewMonth < 0) { viewMonth = 11; viewYear -= 1; }
                    if (viewMonth > 11) { viewMonth = 0; viewYear += 1; }
                    renderCalendar();
                });
            });

            pop.querySelectorAll('.lst-cal-day').forEach((btn) => {
                btn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    const dd = String(btn.getAttribute('data-day')).padStart(2, '0');
                    const mm = String(viewMonth + 1).padStart(2, '0');
                    dateInput.value = `${viewYear}-${mm}-${dd}`;
                    dateInput.dispatchEvent(new Event('input', { bubbles: true }));
                    dateInput.dispatchEvent(new Event('change', { bubbles: true }));
                    syncLabel();
                    pop.classList.remove('is-open');
                });
            });

            const todayBtn = pop.querySelector('[data-act="today"]');
            if (todayBtn) {
                todayBtn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    viewYear = today.getFullYear();
                    viewMonth = today.getMonth();
                    const dd = String(today.getDate()).padStart(2, '0');
                    const mm = String(viewMonth + 1).padStart(2, '0');
                    dateInput.value = `${viewYear}-${mm}-${dd}`;
                    dateInput.dispatchEvent(new Event('input', { bubbles: true }));
                    dateInput.dispatchEvent(new Event('change', { bubbles: true }));
                    syncLabel();
                    pop.classList.remove('is-open');
                });
            }

            const clearBtn = pop.querySelector('[data-act="clear"]');
            if (clearBtn) {
                clearBtn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    dateInput.value = '';
                    dateInput.dispatchEvent(new Event('input', { bubbles: true }));
                    dateInput.dispatchEvent(new Event('change', { bubbles: true }));
                    syncLabel();
                    pop.classList.remove('is-open');
                });
            }
        }

        dateInput.style.position = 'absolute';
        dateInput.style.opacity = '0';
        dateInput.style.width = '1px';
        dateInput.style.height = '1px';
        dateInput.style.pointerEvents = 'none';

        dateInput.parentNode.insertBefore(wrap, dateInput.nextSibling);
        wrap.appendChild(trigger);
        wrap.appendChild(pop);

        trigger.addEventListener('click', (e) => {
            e.stopPropagation();
            const willOpen = !pop.classList.contains('is-open');
            closeAllPopups(pop);
            if (willOpen) {
                const p = parseValue();
                if (p) { viewYear = p.y; viewMonth = p.m; }
                renderCalendar();
                pop.classList.add('is-open');
            } else {
                pop.classList.remove('is-open');
            }
        });

        dateInput.addEventListener('change', syncLabel);
        syncLabel();
    }

    // 3. Pop-up Grid Tahun Kustom untuk input angka tahun (mis. lib-year-from)
    function enhanceYearGridPopup(numInput) {
        if (!numInput || numInput.dataset.lstYearGrid === '1') return;
        const idLow = (numInput.id || numInput.name || '').toLowerCase();
        const lblLow = (numInput.closest('div')?.querySelector('label')?.textContent || '').toLowerCase();
        if (!idLow.includes('year') && !idLow.includes('tahun') && !lblLow.includes('tahun')) return;

        numInput.dataset.lstYearGrid = '1';
        const wrap = document.createElement('div');
        wrap.className = 'lst-date-wrap';

        numInput.parentNode.insertBefore(wrap, numInput);
        wrap.appendChild(numInput);
        numInput.style.paddingRight = '42px';

        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'lst-year-pop-btn';
        btn.title = 'Pilih tahun dari kalender';
        btn.innerHTML = `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>`;

        const pop = document.createElement('div');
        pop.className = 'lst-cal-popover';
        wrap.appendChild(btn);
        wrap.appendChild(pop);

        const minYear = Number(numInput.min) || 1950;
        const maxYear = Math.max(Number(numInput.max) || 0, new Date().getFullYear());
        let endYear = maxYear;

        function clampEndYear(val) {
            return Math.min(maxYear, Math.max(minYear + 15, val));
        }

        function renderYears() {
            const curVal = Number(numInput.value || 0);
            endYear = clampEndYear(endYear);
            const startYear = Math.max(minYear, endYear - 15);
            let gridHtml = '';
            for (let y = startYear; y <= endYear; y++) {
                gridHtml += `<button type="button" class="lst-cal-year-btn ${y === curVal ? 'is-selected' : ''}" data-yr="${y}">${y}</button>`;
            }
            const quickYears = [2015, 2020, 2022, 2024].filter((qy) => qy >= minYear && qy <= maxYear);
            const prevDisabled = startYear <= minYear ? 'disabled' : '';
            const nextDisabled = endYear >= maxYear ? 'disabled' : '';
            pop.innerHTML = `
                <div class="lst-cal-head">
                    <button type="button" class="lst-cal-nav" data-shift="-16" ${prevDisabled}>&#8249;</button>
                    <span class="lst-cal-title">${startYear} &ndash; ${endYear}</span>
                    <button type="button" class="lst-cal-nav" data-shift="16" ${nextDisabled}>&#8250;</button>
                </div>
                <div class="lst-cal-years">${gridHtml}</div>
                <div class="lst-cal-quick-row">
                    <span>Cepat:</span>
                    ${quickYears.map((qy) => `<button type="button" class="lst-cal-quick-btn" data-yr="${qy}">${qy}+</button>`).join('')}
                </div>
            `;
            pop.querySelectorAll('.lst-cal-nav').forEach((nb) => {
                nb.addEventListener('click', (e) => {
                    e.stopPropagation();
                    if (nb.disabled) return;
                    endYear = clampEndYear(endYear + Number(nb.getAttribute('data-shift')));
                    renderYears();
                });
            });
            pop.querySelectorAll('.lst-cal-year-btn, .lst-cal-quick-btn').forEach((yb) => {
                yb.addEventListener('click', (e) => {
                    e.stopPropagation();
                    numInput.value = yb.getAttribute('data-yr');
                    numInput.dispatchEvent(new Event('input', { bubbles: true }));
                    numInput.dispatchEvent(new Event('change', { bubbles: true }));
                    pop.classList.remove('is-open');
                });
            });
        }

        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            const willOpen = !pop.classList.contains('is-open');
            closeAllPopups(pop);
            if (willOpen) {
                const curVal = Number(numInput.value || 0);
                if (curVal >= minYear && curVal <= maxYear) {
                    if (curVal < endYear - 15 || curVal > endYear) {
                        endYear = clampEndYear(curVal + 7);
                    }
                }
                renderYears();
                const r = wrap.getBoundingClientRect();
                pop.classList.toggle('lst-pop-right', r.left + 286 > window.innerWidth - 12);
                pop.classList.toggle('lst-pop-up', window.innerHeight - r.bottom < 270 && r.top > 270);
                pop.classList.add('is-open');
            } else {
                pop.classList.remove('is-open', 'lst-pop-right', 'lst-pop-up');
            }
        });
    }

    function scanUnifiedControls() {
        const dash = document.getElementById('app-dashboard-shell') || document.body;
        dash.querySelectorAll('select').forEach(enhanceSelect);
        dash.querySelectorAll('input[type="date"]').forEach(enhanceDateInput);
        dash.querySelectorAll('input[type="number"]').forEach(enhanceYearGridPopup);
    }

    document.addEventListener('DOMContentLoaded', () => {
        scanUnifiedControls();
        const dash = document.getElementById('app-dashboard-shell') || document.body;
        if ('MutationObserver' in window) {
            const mo = new MutationObserver(() => {
                window.__LST_60FPS_TICK__ ? window.__LST_60FPS_TICK__(scanUnifiedControls) : scanUnifiedControls();
            });
            mo.observe(dash, { childList: true, subtree: true });
        }
    });
})();

