(() => {
  'use strict';

  const PAGE = document.body.dataset.page || 'overview';

  const PHASE_META = {
    now: { badge: 'Do Now', title: 'Urgent & Current Tasks' },
    winter: { badge: 'Upcoming', title: 'Dormant & Off-Season Prep' },
    spring: { badge: 'Next Season', title: 'Active Growth & Training' },
  };

  const SHOP_CATS = {
    treatments: { title: 'Pest & Disease Treatments' },
    tools: { title: 'Trellis, Pruning & Tools' },
    soil: { title: 'Soil, Mulch & Replacements' },
    other: { title: 'Other Supplies' },
  };

  const WHEN_LABELS = {
    now: 'Grab Now',
    winter: 'Upcoming Season',
    spring: 'Active Season',
  };

  const VALID_STATUSES = [
    'Confirmed',
    'High Confidence',
    'Medium-High',
    'Verify in Spring',
    'Seasonal Annual',
  ];

  function esc(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function escGuideStep(str) {
    return esc(str).replace(
      /&lt;(\/?)(strong|em|code|br\s*\/?)&gt;/gi,
      (_, slash, tag) => `<${slash}${tag.toLowerCase().replace(/\s+/g, '')}>`
    );
  }

  const PAGE_LOAD_TS = Date.now();

  function safeUrl(u) {
    const s = String(u ?? '').trim();
    if (!s) return '';
    for (let i = 0; i < s.length; i++) {
      const code = s.charCodeAt(i);
      if (code < 32 || code === 127) return '';
    }
    if (s.startsWith('//')) return '';
    const schemeMatch = s.match(/^([a-z][a-z0-9+.-]*):/i);
    if (schemeMatch && !/^https?$/i.test(schemeMatch[1])) {
      return '';
    }
    return s;
  }

  function relUrl(u) {
    const s = safeUrl(u);
    if (!s) return '';
    const rel = (s.startsWith('/') && !s.startsWith('//')) ? s.slice(1) : s;
    if (rel.startsWith('assets/guides/')) {
      return rel + (rel.includes('?') ? '&' : '?') + 'v=' + PAGE_LOAD_TS;
    }
    return rel;
  }

  function safeHttpUrl(u) {
    const s = safeUrl(u);
    return /^https?:\/\//i.test(s) ? s : '';
  }

  function normalizeGuideLink(link) {
    const s = safeUrl(link);
    if (!s) return '';
    if (/^\/guides\.html/i.test(s)) return s.slice(1);
    if (/^\/guides\/?(?=$|[?#])/i.test(s)) {
      return 'guides.html' + s.replace(/^\/guides\/?/i, '');
    }
    return relUrl(s);
  }

  function bindActivate(el, fn) {
    if (!el) return;
    el.setAttribute('role', 'button');
    el.setAttribute('tabindex', '0');
    el.onclick = fn;
    el.onkeydown = (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        fn(e);
      }
    };
  }

  function todayIso() {
    const d = new Date();
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${y}-${m}-${day}`;
  }

  function readFileAsDataURL(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ''));
      reader.onerror = () => reject(new Error('Could not read selected image file'));
      reader.readAsDataURL(file);
    });
  }

  const THEME_KEY = 'garden-theme';
  const THEME_ORDER = ['auto', 'dark', 'light'];

  const NAV_ICONS = {
    leaf: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/></svg>`,
    overview: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>`,
    tasks: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>`,
    shopping: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="21" r="1"/><circle cx="19" cy="21" r="1"/><path d="M2.05 2.05h2l2.66 12.42a2 2 0 0 0 2 1.58h9.78a2 2 0 0 0 1.95-1.57l1.65-7.43H5.12"/></svg>`,
    guides: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>`,
    catalog: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 20h10"/><path d="M10 20c5.5-2.5.8-6.4 3-10"/><path d="M9.5 9.4c1.1.8 1.8 2.2 2.3 3.7-2 .4-3.5.4-4.8-.3-1.2-.6-2.3-1.9-3-4.2 2.8-.5 4.4 0 5.5.8Z"/><path d="M14.1 6a7 7 0 0 0-1.1 4c1.9-.1 3.3-.6 4.3-1.4 1-1 1.6-2.3 1.7-4.6-2.7.1-4 1-4.9 2Z"/></svg>`,
    sun: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>`,
    moon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>`,
    auto: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 3v18"/><path d="M12 8l5.2 3M12 12l6.5 3.8M12 16l4 2.4"/></svg>`,
  };

  function getThemePref() {
    try {
      const saved = localStorage.getItem(THEME_KEY);
      return THEME_ORDER.includes(saved) ? saved : 'auto';
    } catch (_) {
      return 'auto';
    }
  }

  function resolveTheme(pref) {
    if (pref === 'dark' || pref === 'light') return pref;
    const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    return prefersDark ? 'dark' : 'light';
  }

  function updateThemeButtons(pref, resolved) {
    const label = pref === 'auto'
      ? `Theme: Auto (${resolved === 'dark' ? 'Dark' : 'Light'})`
      : (pref === 'dark' ? 'Theme: Dark' : 'Theme: Light');
    const icon = pref === 'auto' ? NAV_ICONS.auto : (pref === 'dark' ? NAV_ICONS.moon : NAV_ICONS.sun);
    document.querySelectorAll('[data-theme-toggle]').forEach(btn => {
      btn.innerHTML = icon;
      btn.setAttribute('aria-label', label);
      btn.setAttribute('title', label);
      if (btn.hasAttribute('data-tooltip')) {
        btn.setAttribute('data-tooltip', label);
      }
    });
  }

  function applyTheme(pref, persist = true) {
    const safePref = THEME_ORDER.includes(pref) ? pref : 'auto';
    if (persist) {
      try {
        localStorage.setItem(THEME_KEY, safePref);
      } catch (_) {}
    }
    const resolved = resolveTheme(safePref);
    document.documentElement.dataset.themePref = safePref;
    document.documentElement.dataset.theme = resolved;
    updateThemeButtons(safePref, resolved);
    return { pref: safePref, resolved };
  }

  function cycleTheme() {
    const cur = getThemePref();
    const next = THEME_ORDER[(THEME_ORDER.indexOf(cur) + 1) % THEME_ORDER.length];
    const { resolved } = applyTheme(next, true);
    const msg = next === 'auto'
      ? `Theme: Auto (${resolved === 'dark' ? 'Dark' : 'Light'})`
      : `Theme: ${next === 'dark' ? 'Dark' : 'Light'}`;
    showToast(msg);
  }

  if (window.matchMedia) {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onSystemChange = () => {
      if (getThemePref() === 'auto') applyTheme('auto', false);
    };
    if (typeof mq.addEventListener === 'function') mq.addEventListener('change', onSystemChange);
    else if (typeof mq.addListener === 'function') mq.addListener(onSystemChange);
  }

  function checkSvg() {
    return `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`;
  }

  function showToast(msg) {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => el.classList.remove('show'), 2500);
  }

  let lastFocusedEl = null;

  function openLightbox(src, caption) {
    const safeSrc = relUrl(src);
    if (!safeSrc) return;
    const lb = document.getElementById('lightbox');
    const lbImg = document.getElementById('lbImg');
    const lbCap = document.getElementById('lbCap');
    const lbClose = document.getElementById('lbClose');
    if (!lb) return;
    lastFocusedEl = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    lbImg.src = safeSrc;
    lbCap.textContent = caption || '';
    lb.classList.add('open');
    if (lbClose) lbClose.focus();
  }

  function closeLightbox() {
    const lb = document.getElementById('lightbox');
    if (!lb || !lb.classList.contains('open')) return;
    lb.classList.remove('open');
    if (lastFocusedEl && lastFocusedEl.isConnected) {
      lastFocusedEl.focus();
    }
    lastFocusedEl = null;
  }

  function mountChrome() {
    const navEl = document.getElementById('appNav');
    if (navEl) {
      navEl.innerHTML = `
        <aside class="app-rail" aria-label="Garden pages">
          <a class="rail-brand" href="./" data-tooltip="My Garden" aria-label="My Garden">
            ${NAV_ICONS.leaf}
          </a>
          <div class="rail-nav">
            <a class="rail-link ${PAGE === 'overview' ? 'active' : ''}" href="./" data-tooltip="Overview" aria-label="Overview">
              ${NAV_ICONS.overview}
            </a>
            <a class="rail-link ${PAGE === 'tasks' ? 'active' : ''}" href="tasks.html" data-tooltip="Tasks To Do" aria-label="Tasks To Do">
              ${NAV_ICONS.tasks}
              <span class="rail-badge urgent num" id="navTaskCount">&ndash;</span>
            </a>
            <a class="rail-link ${PAGE === 'shopping' ? 'active' : ''}" href="shopping.html" data-tooltip="Things To Buy" aria-label="Things To Buy">
              ${NAV_ICONS.shopping}
              <span class="rail-badge num" id="navShopCount">&ndash;</span>
            </a>
            <a class="rail-link ${PAGE === 'guides' ? 'active' : ''}" href="guides.html" data-tooltip="Care Guides" aria-label="Care Guides">
              ${NAV_ICONS.guides}
            </a>
            <a class="rail-link ${PAGE === 'catalog' ? 'active' : ''}" href="catalog.html" data-tooltip="Plant Catalog" aria-label="Plant Catalog">
              ${NAV_ICONS.catalog}
              <span class="rail-badge num" id="navPlantCount">&ndash;</span>
            </a>
          </div>
          <div class="rail-spacer"></div>
          <button type="button" class="rail-link rail-theme-btn" id="themeToggleBtn" data-theme-toggle="1" data-tooltip="Theme" aria-label="Toggle theme"></button>
        </aside>

        <nav class="mobile-bottom-bar" aria-label="Mobile garden navigation">
          <a class="bottom-nav-link ${PAGE === 'overview' ? 'active' : ''}" href="./">
            <span class="bottom-nav-icon">${NAV_ICONS.overview}</span>
            <span class="bottom-nav-label">Home</span>
          </a>
          <a class="bottom-nav-link ${PAGE === 'tasks' ? 'active' : ''}" href="tasks.html">
            <span class="bottom-nav-icon">
              ${NAV_ICONS.tasks}
              <span class="rail-badge urgent num" id="mobTaskCount">&ndash;</span>
            </span>
            <span class="bottom-nav-label">Tasks</span>
          </a>
          <a class="bottom-nav-link ${PAGE === 'shopping' ? 'active' : ''}" href="shopping.html">
            <span class="bottom-nav-icon">
              ${NAV_ICONS.shopping}
              <span class="rail-badge num" id="mobShopCount">&ndash;</span>
            </span>
            <span class="bottom-nav-label">Buy</span>
          </a>
          <a class="bottom-nav-link ${PAGE === 'guides' ? 'active' : ''}" href="guides.html">
            <span class="bottom-nav-icon">${NAV_ICONS.guides}</span>
            <span class="bottom-nav-label">Guides</span>
          </a>
          <a class="bottom-nav-link ${PAGE === 'catalog' ? 'active' : ''}" href="catalog.html">
            <span class="bottom-nav-icon">
              ${NAV_ICONS.catalog}
              <span class="rail-badge num" id="mobPlantCount">&ndash;</span>
            </span>
            <span class="bottom-nav-label">Plants</span>
          </a>
        </nav>
      `;
    }

    const footEl = document.getElementById('appFooter');
    if (footEl) {
      footEl.innerHTML = `
        <footer class="app-meta-bar">
          <div class="container footer-inner">
            <div id="footerBrand">My Garden</div>
          </div>
        </footer>
        <div class="lightbox" id="lightbox" role="dialog" aria-modal="true" aria-label="Photo preview">
          <button class="lb-close" id="lbClose" aria-label="Close">&times;</button>
          <img id="lbImg" src="" alt="">
          <div class="lb-caption" id="lbCap"></div>
        </div>
        <div class="toast" id="toast" role="status" aria-live="polite"></div>
      `;
      const lb = document.getElementById('lightbox');
      document.getElementById('lbClose').onclick = closeLightbox;
      lb.onclick = (e) => { if (e.target === lb) closeLightbox(); };
      document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeLightbox(); });
    }

    document.querySelectorAll('[data-theme-toggle]').forEach(btn => {
      btn.onclick = cycleTheme;
    });
    applyTheme(getThemePref(), false);

    if (window.location.protocol === 'file:') {
      const banner = document.getElementById('serverBanner');
      if (banner) {
        banner.classList.add('visible');
        banner.textContent = 'My Garden cannot load from a local file directly. Please open it through the app.';
      }
    }
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, {
      headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
      ...opts,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || 'Something went wrong. Please try again.');
    }
    return data;
  }

  function showServerBanner(msg) {
    const banner = document.getElementById('serverBanner');
    if (banner && !banner.classList.contains('visible')) {
      banner.classList.add('visible');
      banner.textContent = msg || 'Unable to load your garden data right now. Please check that the app is running and refresh the page.';
    }
  }

  async function refreshNavCounts() {
    try {
      const summary = await api('api/summary');
      const c = summary.counts;
      ['navTaskCount', 'mobTaskCount'].forEach(id => {
        const el = document.getElementById(id);
        if (!el) return;
        el.textContent = c.open_tasks;
        el.classList.toggle('urgent', c.urgent_tasks > 0);
      });
      ['navShopCount', 'mobShopCount'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.textContent = c.needed_shopping;
      });
      ['navPlantCount', 'mobPlantCount'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.textContent = c.total_plants;
      });
      const gardenName = summary.profile && (summary.profile.garden_name || '').trim();
      const brandLink = document.querySelector('.rail-brand');
      if (brandLink && gardenName) {
        brandLink.setAttribute('data-tooltip', gardenName);
        brandLink.setAttribute('aria-label', gardenName);
      }
      const footerBrand = document.getElementById('footerBrand');
      if (footerBrand && gardenName) {
        footerBrand.textContent = gardenName;
      }
      return summary;
    } catch (err) {
      showServerBanner();
      return null;
    }
  }

  // ==================== PAGE 1: OVERVIEW ====================
  async function initOverview() {
    let currentSummary = await refreshNavCounts();
    if (!currentSummary) return;

    const profForm = document.getElementById('profileForm');
    const toggleProfBtn = document.getElementById('toggleProfileForm');
    const cancelProfBtn = document.getElementById('cancelProfileForm');

    function populateProfileForm(profile) {
      if (!profForm || !profile) return;
      document.getElementById('profGardenName').value = profile.garden_name || '';
      document.getElementById('profLocation').value = profile.location || '';
      document.getElementById('profClimate').value = profile.climate || '';
      document.getElementById('profFrost').value = profile.frost_window || '';
      document.getElementById('profSoil').value = profile.soil_notes || '';
      document.getElementById('profSafety').value = profile.safety_notes || '';
    }

    if (toggleProfBtn && profForm) {
      toggleProfBtn.onclick = () => {
        const willOpen = !profForm.classList.contains('open');
        if (willOpen && currentSummary) {
          populateProfileForm(currentSummary.profile);
        }
        profForm.classList.toggle('open', willOpen);
        if (willOpen) {
          document.getElementById('profGardenName').focus();
        }
      };
    }
    if (cancelProfBtn && profForm) {
      cancelProfBtn.onclick = () => profForm.classList.remove('open');
    }
    if (profForm) {
      profForm.onsubmit = async (e) => {
        e.preventDefault();
        const saveBtn = document.getElementById('saveProfileBtn');
        if (saveBtn) saveBtn.disabled = true;
        try {
          const updates = {
            garden_name: document.getElementById('profGardenName').value.trim(),
            location: document.getElementById('profLocation').value.trim(),
            climate: document.getElementById('profClimate').value.trim(),
            frost_window: document.getElementById('profFrost').value.trim(),
            soil_notes: document.getElementById('profSoil').value.trim(),
            safety_notes: document.getElementById('profSafety').value.trim(),
          };
          await api('api/profile', {
            method: 'PATCH',
            body: JSON.stringify(updates),
          });
          profForm.classList.remove('open');
          showToast('Garden profile updated');
          const fresh = await refreshNavCounts();
          if (fresh) {
            currentSummary = fresh;
            renderOverview(fresh);
          }
        } catch (err) {
          showToast(err.message || 'Could not update profile');
        } finally {
          if (saveBtn) saveBtn.disabled = false;
        }
      };
    }

    renderOverview(currentSummary);
  }

  function renderOverview(summary) {
    const { counts, profile, zones, urgent_tasks, grab_now_shopping } = summary;
    const gardenName = (profile.garden_name || '').trim() || 'My Garden';

    const locEl = document.getElementById('heroLocation');
    if (locEl) {
      locEl.textContent = profile.location || 'Seasonal Care Hub';
    }
    const titleEl = document.getElementById('heroTitle');
    if (titleEl) {
      titleEl.textContent = gardenName;
    }
    document.getElementById('heroUrgentLabel').textContent =
      counts.urgent_tasks > 0 ? `Urgent (${counts.urgent_tasks})` : 'All Tasks';

    document.getElementById('statTasksValue').textContent =
      counts.open_tasks === 0 ? 'All done!' : `${counts.open_tasks} open`;
    document.getElementById('statTasksSub').textContent =
      `${counts.urgent_tasks} urgent now · ${counts.done_tasks} completed`;

    document.getElementById('statShopValue').textContent =
      counts.needed_shopping === 0 ? 'All stocked!' : `${counts.needed_shopping} to buy`;
    document.getElementById('statShopSub').textContent =
      `${counts.grab_now_shopping} grab now · ${counts.bought_shopping} bought`;

    document.getElementById('statGuidesValue').textContent = `${counts.total_guides} guides`;
    const guidesSub = document.getElementById('statGuidesSub');
    if (guidesSub) {
      guidesSub.textContent = counts.total_guides === 0
        ? 'No care guides yet'
        : 'Pruning, pest & care guides';
    }
    document.getElementById('statPlantsValue').textContent = `${counts.total_plants} plants`;
    document.getElementById('statPlantsSub').textContent = `${counts.total_zones} garden zones · Multi-photo catalog`;

    // Urgent Tasks preview
    const tasksList = document.getElementById('dashUrgentTasks');
    if (!urgent_tasks.length) {
      tasksList.innerHTML = `<li class="dash-row"><div class="dash-row-main"><div class="dash-row-title">No urgent tasks right now!</div><div class="dash-row-meta">Head to Tasks To Do to add or schedule seasonal care.</div></div></li>`;
    } else {
      tasksList.innerHTML = urgent_tasks.map(t => `
        <li class="dash-row">
          <button type="button" class="check-btn" data-quick-task="${t.id}" aria-label="Mark task done">${checkSvg()}</button>
          <div class="dash-row-main">
            <div class="dash-row-title">${esc(t.title)}</div>
            <div class="dash-row-meta">
              <span class="tag-chip neutral">${esc(t.plant_label)}</span>
              ${t.weather_window ? `<span class="weather-chip">${esc(t.weather_window)}</span>` : ''}
            </div>
          </div>
        </li>
      `).join('');
      tasksList.querySelectorAll('[data-quick-task]').forEach(btn => {
        btn.onclick = async () => {
          btn.disabled = true;
          try {
            await api(`api/tasks/${btn.dataset.quickTask}`, {
              method: 'PATCH',
              body: JSON.stringify({ done: true }),
            });
            showToast('Task completed');
            const fresh = await refreshNavCounts();
            if (fresh) renderOverview(fresh);
          } catch (err) {
            btn.disabled = false;
            showToast(err.message || 'Could not update task');
          }
        };
      });
    }

    // Grab Next shopping preview
    const shopList = document.getElementById('dashShopping');
    if (!grab_now_shopping.length) {
      shopList.innerHTML = `<li class="dash-row"><div class="dash-row-main"><div class="dash-row-title">Shopping list is completely checked off!</div><div class="dash-row-meta">Add new supplies anytime on the Things To Buy page.</div></div></li>`;
    } else {
      shopList.innerHTML = grab_now_shopping.map(item => `
        <li class="dash-row">
          <button type="button" class="check-btn" data-quick-shop="${item.id}" aria-label="Mark bought">${checkSvg()}</button>
          <div class="dash-row-main">
            <div class="dash-row-title">${esc(item.name)}</div>
            <div class="dash-row-meta">
              ${item.ru ? `<span>${esc(item.ru)}</span>` : ''}
              ${item.qty ? `<span class="meta-pill">${esc(item.qty)}</span>` : ''}
              <span class="meta-pill when-${esc(item.when_needed)}">${WHEN_LABELS[item.when_needed] || 'Seasonal'}</span>
            </div>
          </div>
        </li>
      `).join('');
      shopList.querySelectorAll('[data-quick-shop]').forEach(btn => {
        btn.onclick = async () => {
          btn.disabled = true;
          try {
            await api(`api/shopping/${btn.dataset.quickShop}`, {
              method: 'PATCH',
              body: JSON.stringify({ bought: true }),
            });
            showToast('Marked as bought');
            const fresh = await refreshNavCounts();
            if (fresh) renderOverview(fresh);
          } catch (err) {
            btn.disabled = false;
            showToast(err.message || 'Could not update item');
          }
        };
      });
    }

    // Zones overview grid
    const zonesEl = document.getElementById('dashZones');
    if (!zones.length) {
      zonesEl.innerHTML = `<div class="empty-state" style="grid-column:1/-1;"><h3>No garden zones yet</h3><p>Zones will appear here once added to your garden.</p></div>`;
    } else {
      zonesEl.innerHTML = zones.map(z => `
        <a class="zone-tile" href="catalog.html?zone=${encodeURIComponent(z.id)}">
          <div class="zone-tile-top">
            <span class="zone-tag">Zone ${esc(z.num)}</span>
            <span class="zone-count-badge num">${z.plant_count} ${z.plant_count === 1 ? 'entry' : 'plants'}</span>
          </div>
          <h3>${esc(z.title)}</h3>
          ${z.ru ? `<div class="zone-tile-ru">${esc(z.ru)}</div>` : ''}
          <p>${esc(z.description || 'Browse plants in this zone.')}</p>
        </a>
      `).join('');
    }

    // Garden profile
    const climateParts = [profile.climate, profile.frost_window].filter(Boolean);
    const climateHtml = climateParts.length
      ? climateParts.map(p => esc(p)).join('<br><br>')
      : '<span class="muted">Not set yet — add your location, climate, and frost window.</span>';
    const soilHtml = profile.soil_notes
      ? esc(profile.soil_notes)
      : '<span class="muted">Not set yet — add your soil, pH, and irrigation notes.</span>';
    const safetyHtml = profile.safety_notes
      ? esc(profile.safety_notes)
      : '<span class="muted">Not set yet — add kid, pet, or treatment safety notes.</span>';

    document.getElementById('dashProfile').innerHTML = `
      <div class="profile-box">
        <strong>Climate &amp; Frost Window</strong>
        ${climateHtml}
      </div>
      <div class="profile-box">
        <strong>Soil &amp; Irrigation</strong>
        ${soilHtml}
      </div>
      <div class="profile-box">
        <strong>Safety &amp; Preferences</strong>
        ${safetyHtml}
      </div>
    `;
  }

  // ==================== PAGE 2: TASKS TO DO ====================
  async function initTasks() {
    const params = new URLSearchParams(window.location.search);
    const validFilters = new Set(['all', 'now', 'winter', 'spring', 'done']);
    const initialFilter = params.get('filter') || 'all';
    let activeFilter = validFilters.has(initialFilter) ? initialFilter : 'all';
    let tasksData = null;

    const form = document.getElementById('taskForm');
    const careForm = document.getElementById('careForm');
    document.getElementById('careDate').value = todayIso();

    async function load() {
      try {
        tasksData = await api('api/tasks');
        populatePlantSelect();
        render();
        refreshNavCounts();
      } catch (err) {
        showServerBanner(err.message);
      }
    }

    function populatePlantSelect() {
      const sel = document.getElementById('newTaskPlant');
      if (!sel) return;
      const prevVal = sel.value;
      sel.innerHTML = '';
      const addOpt = (parent, value, text, zoneId, plantId, plantLabel) => {
        const opt = document.createElement('option');
        opt.value = value;
        opt.textContent = text;
        opt.dataset.zoneId = zoneId;
        opt.dataset.plantId = plantId;
        opt.dataset.plantLabel = plantLabel;
        parent.appendChild(opt);
      };
      addOpt(sel, 'general', 'General Garden', 'general', '', 'General Garden');
      const zoneGroup = document.createElement('optgroup');
      zoneGroup.label = 'Garden Zones';
      tasksData.zones.forEach(z => {
        addOpt(zoneGroup, `zone:${z.id}`, z.title, z.id, '', z.title);
      });
      sel.appendChild(zoneGroup);
      const plantGroup = document.createElement('optgroup');
      plantGroup.label = 'Specific Plants';
      tasksData.plants.forEach(p => {
        addOpt(plantGroup, `plant:${p.id}`, `${p.name} (${p.zone_label})`, p.zone_id, p.id, p.name);
      });
      sel.appendChild(plantGroup);
      if (prevVal && Array.from(sel.options).some(o => o.value === prevVal)) {
        sel.value = prevVal;
      }
    }

    function openEditTask(t) {
      document.getElementById('taskFormTitle').textContent = 'Edit Task';
      document.getElementById('editTaskId').value = String(t.id);
      document.getElementById('newTaskTitle').value = t.title || '';
      document.getElementById('newTaskPhase').value = t.phase || 'now';
      document.getElementById('newTaskRu').value = t.ru || '';
      document.getElementById('newTaskWeather').value = t.weather_window || '';
      document.getElementById('newTaskNotes').value = t.notes || '';

      const sel = document.getElementById('newTaskPlant');
      sel.querySelectorAll('[data-temp-custom]').forEach(o => o.remove());
      let matched = false;
      if (t.plant_id) {
        const byPlant = Array.from(sel.options).find(o => o.dataset.plantId === t.plant_id);
        if (byPlant) {
          sel.value = byPlant.value;
          matched = true;
        }
      }
      if (!matched) {
        const byZoneLabel = Array.from(sel.options).find(
          o => !o.dataset.plantId
            && o.dataset.zoneId === (t.zone_id || 'general')
            && o.dataset.plantLabel === (t.plant_label || 'General Garden')
        );
        if (byZoneLabel) {
          sel.value = byZoneLabel.value;
          matched = true;
        }
      }
      if (!matched) {
        const customOpt = document.createElement('option');
        customOpt.value = 'custom';
        customOpt.dataset.tempCustom = '1';
        customOpt.dataset.zoneId = t.zone_id || 'general';
        customOpt.dataset.plantId = t.plant_id || '';
        customOpt.dataset.plantLabel = t.plant_label || 'General Garden';
        customOpt.textContent = t.plant_label || 'General Garden';
        sel.insertBefore(customOpt, sel.firstChild);
        sel.value = 'custom';
      }

      form.classList.add('open');
      form.scrollIntoView({ behavior: 'smooth', block: 'center' });
      document.getElementById('newTaskTitle').focus();
    }

    function resetTaskForm() {
      form.reset();
      const sel = document.getElementById('newTaskPlant');
      if (sel) sel.querySelectorAll('[data-temp-custom]').forEach(o => o.remove());
      document.getElementById('editTaskId').value = '';
      document.getElementById('taskFormTitle').textContent = 'Add a Garden Task';
      form.classList.remove('open');
    }

    document.getElementById('toggleTaskForm').onclick = () => {
      if (form.classList.contains('open') && !document.getElementById('editTaskId').value) {
        resetTaskForm();
      } else {
        resetTaskForm();
        form.classList.add('open');
        document.getElementById('newTaskTitle').focus();
      }
    };
    document.getElementById('cancelTaskForm').onclick = resetTaskForm;

    form.onsubmit = async (e) => {
      e.preventDefault();
      const editId = document.getElementById('editTaskId').value;
      const sel = document.getElementById('newTaskPlant');
      const selectedOpt = sel.selectedOptions && sel.selectedOptions[0];
      const ds = selectedOpt ? selectedOpt.dataset : {};
      const payload = {
        title: document.getElementById('newTaskTitle').value.trim(),
        phase: document.getElementById('newTaskPhase').value,
        zone_id: ds.zoneId || 'general',
        plant_id: ds.plantId || null,
        plant_label: ds.plantLabel || 'General Garden',
        ru: document.getElementById('newTaskRu').value.trim(),
        weather_window: document.getElementById('newTaskWeather').value.trim(),
        notes: document.getElementById('newTaskNotes').value.trim(),
      };
      if (!payload.title) return;

      const saveBtn = document.getElementById('saveTaskBtn');
      if (saveBtn) saveBtn.disabled = true;
      try {
        if (editId) {
          await api(`api/tasks/${editId}`, { method: 'PATCH', body: JSON.stringify(payload) });
          showToast('Task updated');
        } else {
          await api('api/tasks', { method: 'POST', body: JSON.stringify(payload) });
          if (activeFilter === 'done') activeFilter = 'all';
          showToast('Task saved');
        }
        resetTaskForm();
        await load();
      } catch (err) {
        showToast(err.message || 'Could not save task');
      } finally {
        if (saveBtn) saveBtn.disabled = false;
      }
    };

    function resetCareForm() {
      careForm.reset();
      document.getElementById('editCareId').value = '';
      document.getElementById('careFormTitle').textContent = 'Log Completed Treatment or Work';
      document.getElementById('careDate').value = todayIso();
      careForm.classList.remove('open');
    }

    function openEditCare(entry) {
      document.getElementById('careFormTitle').textContent = 'Edit Care Log Entry';
      document.getElementById('editCareId').value = String(entry.id);
      document.getElementById('careDate').value = entry.logged_date || todayIso();
      document.getElementById('carePlant').value = entry.plant_label || '';
      document.getElementById('careAction').value = entry.action || '';
      document.getElementById('careProduct').value = entry.product_dose || '';
      document.getElementById('careNotes').value = entry.notes || '';
      careForm.classList.add('open');
      careForm.scrollIntoView({ behavior: 'smooth', block: 'center' });
      document.getElementById('careAction').focus();
    }

    document.getElementById('toggleCareForm').onclick = () => {
      if (careForm.classList.contains('open') && !document.getElementById('editCareId').value) {
        resetCareForm();
      } else {
        resetCareForm();
        careForm.classList.add('open');
        document.getElementById('carePlant').focus();
      }
    };
    document.getElementById('cancelCareForm').onclick = resetCareForm;
    careForm.onsubmit = async (e) => {
      e.preventDefault();
      const editId = document.getElementById('editCareId').value;
      const payload = {
        logged_date: document.getElementById('careDate').value,
        plant_label: document.getElementById('carePlant').value.trim(),
        action: document.getElementById('careAction').value.trim(),
        product_dose: document.getElementById('careProduct').value.trim(),
        notes: document.getElementById('careNotes').value.trim(),
      };
      if (!payload.action) return;
      const saveBtn = document.getElementById('saveCareBtn');
      if (saveBtn) saveBtn.disabled = true;
      try {
        if (editId) {
          await api(`api/care-log/${editId}`, { method: 'PATCH', body: JSON.stringify(payload) });
          showToast('Care log entry updated');
        } else {
          await api('api/care-log', { method: 'POST', body: JSON.stringify(payload) });
          showToast('Care log entry saved');
        }
        resetCareForm();
        await load();
      } catch (err) {
        showToast(err.message || 'Could not save care log entry');
      } finally {
        if (saveBtn) saveBtn.disabled = false;
      }
    };

    function render() {
      const tasks = tasksData.tasks;
      const openTasks = tasks.filter(t => !t.done);
      const doneCount = tasks.length - openTasks.length;
      document.getElementById('taskProgressText').textContent = `${doneCount} / ${tasks.length} done`;
      document.getElementById('taskProgressBar').style.width = `${tasks.length ? (doneCount / tasks.length) * 100 : 0}%`;

      const counts = {
        all: openTasks.length,
        now: openTasks.filter(t => t.phase === 'now').length,
        winter: openTasks.filter(t => t.phase === 'winter').length,
        spring: openTasks.filter(t => t.phase === 'spring').length,
        done: doneCount,
      };

      const filterDefs = [
        { id: 'all', label: 'All Open', count: counts.all },
        { id: 'now', label: 'Do Now', count: counts.now, dot: 'dot-urgent' },
        { id: 'winter', label: 'Upcoming', count: counts.winter, dot: 'dot-winter' },
        { id: 'spring', label: 'Next Season', count: counts.spring, dot: 'dot-spring' },
        { id: 'done', label: 'Completed', count: counts.done },
      ];

      const filtersEl = document.getElementById('taskFilters');
      filtersEl.innerHTML = filterDefs.map(f => `
        <button type="button" class="pill-btn ${activeFilter === f.id ? 'active' : ''}" data-tfilter="${f.id}">
          ${f.dot ? `<span class="dot ${f.dot}"></span>` : ''}
          ${f.label}
          <span class="pill-count num">${f.count}</span>
        </button>
      `).join('');
      filtersEl.querySelectorAll('.pill-btn').forEach(btn => {
        btn.onclick = () => {
          activeFilter = btn.dataset.tfilter;
          render();
        };
      });

      const visible = tasks.filter(t => {
        if (activeFilter === 'done') return !!t.done;
        if (t.done) return false;
        if (activeFilter === 'all') return true;
        return t.phase === activeFilter;
      });

      const container = document.getElementById('tasksContainer');
      if (!visible.length) {
        if (activeFilter === 'done') {
          container.innerHTML = `<div class="empty-state"><h3>No completed tasks yet</h3><p>Check off tasks as you finish them and they&rsquo;ll appear here.</p></div>`;
        } else {
          const doneInScope = activeFilter === 'all'
            ? doneCount
            : tasks.filter(t => t.phase === activeFilter && !!t.done).length;
          if (doneInScope > 0) {
            container.innerHTML = `<div class="empty-state"><h3>All caught up!</h3><p>All ${doneInScope} ${doneInScope === 1 ? 'task' : 'tasks'} here ${doneInScope === 1 ? 'is' : 'are'} done. View them in the <strong>Completed</strong> tab or add a new task above.</p></div>`;
          } else {
            container.innerHTML = `<div class="empty-state"><h3>No tasks in this view</h3><p>Add a task above or pick another seasonal phase.</p></div>`;
          }
        }
      } else {
        const phasesToShow = (activeFilter === 'all' || activeFilter === 'done')
          ? ['now', 'winter', 'spring'].filter(ph => visible.some(t => t.phase === ph))
          : [activeFilter];

        container.innerHTML = phasesToShow.map(ph => {
          const meta = PHASE_META[ph] || PHASE_META.now;
          const items = visible.filter(t => t.phase === ph);
          if (activeFilter === 'done') {
            items.sort((a, b) => String(b.completed_at || '').localeCompare(String(a.completed_at || '')) || a.id - b.id);
          }
          const doneInPhase = tasks.filter(t => t.phase === ph && !!t.done).length;
          const phaseMetaText = activeFilter === 'done'
            ? `${items.length} completed`
            : `${items.length} open${doneInPhase ? ` &middot; ${doneInPhase} done` : ''}`;

          return `
            <div class="phase-group">
              <div class="phase-header">
                <div class="phase-title-wrap">
                  <span class="phase-badge ${ph}">${meta.badge}</span>
                  <h2 class="phase-heading">${meta.title}</h2>
                </div>
                <span class="phase-meta num">${phaseMetaText}</span>
              </div>
              <div class="task-grid">
                ${items.map(t => {
                  const plantHref = t.plant_id
                    ? `catalog.html?zone=${encodeURIComponent(t.zone_id || 'all')}#plant-${encodeURIComponent(t.plant_id)}`
                    : (t.zone_id && t.zone_id !== 'general' ? `catalog.html?zone=${encodeURIComponent(t.zone_id)}` : null);
                  const plantChip = plantHref
                    ? `<a class="tag-chip" href="${plantHref}">${esc(t.plant_label)} &rarr;</a>`
                    : `<span class="tag-chip neutral">${esc(t.plant_label)}</span>`;

                  const thumbSrc = relUrl(t.thumb);
                  const fullPhotoSrc = relUrl(t.full_photo || t.thumb);
                  const thumbHtml = thumbSrc
                    ? `<div class="task-thumb" data-zoom="${esc(fullPhotoSrc)}" data-cap="${esc(t.thumb_cap || t.title)}">
                         <img src="${esc(thumbSrc)}" alt="${esc(t.title)}" loading="lazy">
                       </div>`
                    : '';
                  const guideHref = normalizeGuideLink(t.guide_link);

                  return `
                    <article class="task-card phase-${esc(t.phase)} ${t.done ? 'done' : ''}">
                      <button type="button" class="check-btn ${t.done ? 'checked' : ''}" data-toggle-task="${t.id}" aria-label="Toggle task complete">
                        ${checkSvg()}
                      </button>
                      <div class="task-main">
                        <div class="task-top-row">
                          ${plantChip}
                          ${t.weather_window ? `<span class="weather-chip">${esc(t.weather_window)}</span>` : ''}
                          <div class="row-actions">
                            <button type="button" class="icon-action" data-edit-task="${t.id}" title="Edit task">Edit</button>
                            <button type="button" class="icon-action danger" data-del-task="${t.id}" title="Delete task">&times;</button>
                          </div>
                        </div>
                        <h3 class="task-title">${esc(t.title)}</h3>
                        ${t.ru ? `<div class="task-ru">${esc(t.ru)}</div>` : ''}
                        ${t.notes ? `<p class="task-notes">${esc(t.notes)}</p>` : ''}
                        ${t.completed_at ? `<div class="task-completed-stamp">Completed ${esc(t.completed_at)}</div>` : ''}
                        <div class="task-footer">
                          ${guideHref ? `<a class="inline-action" href="${esc(guideHref)}">${esc(t.guide_label || 'Open guide')} &rarr;</a>` : ''}
                          ${t.done ? `<button type="button" class="inline-action" data-log-task="${t.id}">+ Record in Care Log</button>` : ''}
                        </div>
                      </div>
                      ${thumbHtml}
                    </article>
                  `;
                }).join('')}
              </div>
            </div>
          `;
        }).join('');

        container.querySelectorAll('[data-toggle-task]').forEach(btn => {
          btn.onclick = async () => {
            const t = tasks.find(x => x.id === Number(btn.dataset.toggleTask));
            if (!t) return;
            btn.disabled = true;
            try {
              await api(`api/tasks/${t.id}`, { method: 'PATCH', body: JSON.stringify({ done: !t.done }) });
              showToast(!t.done ? 'Moved to Completed' : 'Reopened task');
              await load();
            } catch (err) {
              btn.disabled = false;
              showToast(err.message || 'Could not update task');
            }
          };
        });
        container.querySelectorAll('[data-edit-task]').forEach(btn => {
          btn.onclick = () => {
            const t = tasks.find(x => x.id === Number(btn.dataset.editTask));
            if (t) openEditTask(t);
          };
        });
        container.querySelectorAll('[data-del-task]').forEach(btn => {
          btn.onclick = async () => {
            if (!confirm('Delete this task?')) return;
            btn.disabled = true;
            try {
              await api(`api/tasks/${btn.dataset.delTask}`, { method: 'DELETE' });
              showToast('Task deleted');
              await load();
            } catch (err) {
              btn.disabled = false;
              showToast(err.message || 'Could not delete task');
            }
          };
        });
        container.querySelectorAll('[data-log-task]').forEach(btn => {
          btn.onclick = () => {
            const t = tasks.find(x => x.id === Number(btn.dataset.logTask));
            if (!t) return;
            resetCareForm();
            document.getElementById('careDate').value = todayIso();
            document.getElementById('carePlant').value = t.plant_label || '';
            document.getElementById('careAction').value = t.title || '';
            careForm.classList.add('open');
            careForm.scrollIntoView({ behavior: 'smooth', block: 'center' });
            document.getElementById('careProduct').focus();
          };
        });
        container.querySelectorAll('.task-thumb').forEach(box => {
          bindActivate(box, () => openLightbox(box.dataset.zoom, box.dataset.cap));
        });
      }

      // Render Care History Log
      const logEl = document.getElementById('careLogContainer');
      const entries = tasksData.care_log;
      if (!entries.length) {
        logEl.innerHTML = `<div class="empty-state"><h3>No care history logged yet</h3><p>When you finish spraying, pruning, or fertilizing, click <strong>+ Log Care Entry</strong> to keep a permanent record of dates and doses.</p></div>`;
      } else {
        logEl.innerHTML = `
          <div class="care-log-table-wrap">
            <ul class="care-log-list">
              ${entries.map(e => `
                <li class="care-log-row">
                  <span class="care-date num">${esc(e.logged_date)}</span>
                  <div>
                    <div class="shop-name">${esc(e.action)}</div>
                    <div class="shop-meta">
                      <span class="tag-chip neutral">${esc(e.plant_label)}</span>
                      ${e.product_dose ? `<span class="meta-pill">${esc(e.product_dose)}</span>` : ''}
                    </div>
                    ${e.notes ? `<p class="shop-note">${esc(e.notes)}</p>` : ''}
                  </div>
                  <div class="row-actions">
                    <button type="button" class="icon-action" data-edit-care="${e.id}" title="Edit entry">Edit</button>
                    <button type="button" class="icon-action danger" data-del-care="${e.id}" title="Delete entry">&times;</button>
                  </div>
                </li>
              `).join('')}
            </ul>
          </div>
        `;
        logEl.querySelectorAll('[data-edit-care]').forEach(btn => {
          btn.onclick = () => {
            const entry = entries.find(x => x.id === Number(btn.dataset.editCare));
            if (entry) openEditCare(entry);
          };
        });
        logEl.querySelectorAll('[data-del-care]').forEach(btn => {
          btn.onclick = async () => {
            if (!confirm('Remove this care log entry?')) return;
            btn.disabled = true;
            try {
              await api(`api/care-log/${btn.dataset.delCare}`, { method: 'DELETE' });
              showToast('Care log entry removed');
              await load();
            } catch (err) {
              btn.disabled = false;
              showToast(err.message || 'Could not remove care log entry');
            }
          };
        });
      }
    }

    await load();
  }

  // ==================== PAGE 3: THINGS TO BUY ====================
  async function initShopping() {
    const params = new URLSearchParams(window.location.search);
    const rawFilter = params.get('filter') || 'all';
    const rawWhen = params.get('when') || 'all';
    const validCategories = new Set(['all', 'treatments', 'tools', 'soil', 'other', 'bought']);
    const validWhen = new Set(['all', 'now', 'winter', 'spring']);
    let activeFilter = 'all';
    let activeWhen = validWhen.has(rawWhen) ? rawWhen : 'all';
    if (rawFilter === 'needed') {
      activeFilter = 'all';
    } else if (validCategories.has(rawFilter)) {
      activeFilter = rawFilter;
    } else if (validWhen.has(rawFilter) && rawFilter !== 'all') {
      activeWhen = rawFilter;
    }
    let shopData = null;
    const form = document.getElementById('shopForm');

    async function load() {
      try {
        shopData = await api('api/shopping');
        render();
        refreshNavCounts();
      } catch (err) {
        showServerBanner(err.message);
      }
    }

    function openEditItem(item) {
      document.getElementById('shopFormTitle').textContent = 'Edit Shopping Item';
      document.getElementById('editShopId').value = String(item.id);
      document.getElementById('newShopName').value = item.name || '';
      document.getElementById('newShopRu').value = item.ru || '';
      document.getElementById('newShopCat').value = item.category || 'other';
      document.getElementById('newShopWhen').value = item.when_needed || 'winter';
      document.getElementById('newShopQty').value = item.qty || '';
      document.getElementById('newShopFor').value = item.for_plant || '';
      document.getElementById('newShopNote').value = item.notes || '';
      form.classList.add('open');
      form.scrollIntoView({ behavior: 'smooth', block: 'center' });
      document.getElementById('newShopName').focus();
    }

    function resetForm() {
      form.reset();
      document.getElementById('editShopId').value = '';
      document.getElementById('shopFormTitle').textContent = 'Add an Item to Buy';
      form.classList.remove('open');
    }

    document.getElementById('toggleShopForm').onclick = () => {
      if (form.classList.contains('open') && !document.getElementById('editShopId').value) {
        resetForm();
      } else {
        resetForm();
        form.classList.add('open');
        document.getElementById('newShopName').focus();
      }
    };
    document.getElementById('cancelShopForm').onclick = resetForm;

    form.onsubmit = async (e) => {
      e.preventDefault();
      const editId = document.getElementById('editShopId').value;
      const payload = {
        name: document.getElementById('newShopName').value.trim(),
        ru: document.getElementById('newShopRu').value.trim(),
        category: document.getElementById('newShopCat').value,
        when_needed: document.getElementById('newShopWhen').value,
        qty: document.getElementById('newShopQty').value.trim(),
        for_plant: document.getElementById('newShopFor').value.trim(),
        notes: document.getElementById('newShopNote').value.trim(),
      };
      if (!payload.name) return;

      const saveBtn = document.getElementById('saveShopBtn');
      if (saveBtn) saveBtn.disabled = true;
      try {
        if (editId) {
          await api(`api/shopping/${editId}`, { method: 'PATCH', body: JSON.stringify(payload) });
          showToast('Item updated');
        } else {
          await api('api/shopping', { method: 'POST', body: JSON.stringify(payload) });
          if (activeFilter === 'bought') activeFilter = 'all';
          if (activeFilter !== 'all' && activeFilter !== payload.category) activeFilter = 'all';
          if (activeWhen !== 'all' && activeWhen !== payload.when_needed) activeWhen = 'all';
          showToast('Item saved');
        }
        resetForm();
        await load();
      } catch (err) {
        showToast(err.message || 'Could not save item');
      } finally {
        if (saveBtn) saveBtn.disabled = false;
      }
    };

    document.getElementById('copyShopBtn').onclick = async () => {
      const needed = (shopData?.items || []).filter(i => !i.bought);
      if (!needed.length) {
        showToast('All shopping items are already bought!');
        return;
      }
      const lines = ['My Garden — Shopping List', ''];
      ['treatments', 'tools', 'soil', 'other'].forEach(catKey => {
        const items = needed.filter(i => i.category === catKey);
        if (!items.length) return;
        lines.push(`${SHOP_CATS[catKey].title}:`);
        items.forEach(i => {
          const ru = i.ru ? ` / ${i.ru}` : '';
          const qty = i.qty ? ` — ${i.qty}` : '';
          lines.push(`- [ ] ${i.name}${ru}${qty}`);
        });
        lines.push('');
      });
      const text = lines.join('\n').trim();
      try {
        await navigator.clipboard.writeText(text);
        showToast(`Copied ${needed.length} needed items to clipboard`);
      } catch (_) {
        const ta = document.createElement('textarea');
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        ta.remove();
        showToast(`Copied ${needed.length} needed items`);
      }
    };

    function render() {
      const items = shopData.items;
      const neededItems = items.filter(i => !i.bought);
      const boughtCount = items.length - neededItems.length;
      document.getElementById('shopProgressText').textContent = `${boughtCount} / ${items.length} bought`;
      document.getElementById('shopProgressBar').style.width = `${items.length ? (boughtCount / items.length) * 100 : 0}%`;

      const neededForWhen = activeWhen === 'all'
        ? neededItems
        : neededItems.filter(i => i.when_needed === activeWhen);

      const counts = {
        all: neededForWhen.length,
        treatments: neededForWhen.filter(i => i.category === 'treatments').length,
        tools: neededForWhen.filter(i => i.category === 'tools').length,
        soil: neededForWhen.filter(i => i.category === 'soil').length,
        other: neededForWhen.filter(i => i.category === 'other').length,
        bought: boughtCount,
      };
      const hasNeededOther = neededItems.some(i => i.category === 'other');

      const filterDefs = [
        { id: 'all', label: 'Still Needed', count: counts.all },
        { id: 'treatments', label: 'Pest & Disease', count: counts.treatments },
        { id: 'tools', label: 'Trellis & Tools', count: counts.tools },
        { id: 'soil', label: 'Soil & Plants', count: counts.soil },
        ...(hasNeededOther || activeFilter === 'other' ? [{ id: 'other', label: 'Other', count: counts.other }] : []),
        { id: 'bought', label: 'Bought', count: counts.bought },
      ];

      const filtersEl = document.getElementById('shopFilters');
      filtersEl.innerHTML = filterDefs.map(f => `
        <button type="button" class="pill-btn ${activeFilter === f.id ? 'active' : ''}" data-sfilter="${f.id}">
          ${f.label}
          <span class="pill-count num">${f.count}</span>
        </button>
      `).join('');
      filtersEl.querySelectorAll('.pill-btn').forEach(btn => {
        btn.onclick = () => {
          const next = btn.dataset.sfilter;
          if (next === 'bought') {
            activeWhen = 'all';
          }
          activeFilter = next;
          render();
        };
      });

      const itemsInCategoryScope = items.filter(item => {
        if (activeFilter === 'bought') return !!item.bought;
        if (item.bought) return false;
        if (activeFilter === 'all') return true;
        return item.category === activeFilter;
      });

      const whenDefs = [
        { id: 'all', label: 'Any Time', count: itemsInCategoryScope.length },
        { id: 'now', label: WHEN_LABELS.now, count: itemsInCategoryScope.filter(i => i.when_needed === 'now').length, dot: 'dot-urgent' },
        { id: 'winter', label: WHEN_LABELS.winter, count: itemsInCategoryScope.filter(i => i.when_needed === 'winter').length, dot: 'dot-winter' },
        { id: 'spring', label: WHEN_LABELS.spring, count: itemsInCategoryScope.filter(i => i.when_needed === 'spring').length, dot: 'dot-spring' },
      ];

      const whenEl = document.getElementById('shopWhenFilters');
      if (whenEl) {
        whenEl.innerHTML = whenDefs.map(w => `
          <button type="button" class="pill-btn ${activeWhen === w.id ? 'active' : ''}" data-swhen="${w.id}">
            ${w.dot ? `<span class="dot ${w.dot}"></span>` : ''}
            ${w.label}
            <span class="pill-count num">${w.count}</span>
          </button>
        `).join('');
        whenEl.querySelectorAll('.pill-btn').forEach(btn => {
          btn.onclick = () => {
            activeWhen = btn.dataset.swhen;
            render();
          };
        });
      }

      const visible = itemsInCategoryScope.filter(item => (
        activeWhen === 'all' ? true : item.when_needed === activeWhen
      ));

      const container = document.getElementById('shopContainer');
      if (!visible.length) {
        const whenLabel = WHEN_LABELS[activeWhen] || '';
        if (activeFilter === 'bought') {
          if (activeWhen !== 'all' && boughtCount > 0) {
            container.innerHTML = `<div class="empty-state"><h3>No ${esc(whenLabel)} items in Bought</h3><p>Switch timing to <strong>Any Time</strong> to see all ${boughtCount} bought ${boughtCount === 1 ? 'item' : 'items'}.</p></div>`;
          } else {
            container.innerHTML = `<div class="empty-state"><h3>No bought items yet</h3><p>Check off supplies as you pick them up and they&rsquo;ll appear here.</p></div>`;
          }
        } else {
          const boughtInScope = items.filter(i => (
            !!i.bought
            && (activeFilter === 'all' || i.category === activeFilter)
            && (activeWhen === 'all' || i.when_needed === activeWhen)
          )).length;
          if (boughtInScope > 0) {
            const labelPrefix = activeWhen !== 'all' ? `${esc(whenLabel)} ` : '';
            container.innerHTML = `<div class="empty-state"><h3>All stocked!</h3><p>All ${boughtInScope} ${labelPrefix}${boughtInScope === 1 ? 'item' : 'items'} here ${boughtInScope === 1 ? 'is' : 'are'} bought. View them in the <strong>Bought</strong> tab${activeWhen !== 'all' ? ' or switch timing to <strong>Any Time</strong>' : ' or add a new item above'}.</p></div>`;
          } else if (activeWhen !== 'all') {
            container.innerHTML = `<div class="empty-state"><h3>No ${esc(whenLabel)} items here</h3><p>Switch timing to <strong>Any Time</strong> or pick another category.</p></div>`;
          } else {
            container.innerHTML = `<div class="empty-state"><h3>No items in this view</h3><p>Add a supply above or pick another category.</p></div>`;
          }
        }
        return;
      }

      const catKeys = ['treatments', 'tools', 'soil', 'other'].filter(k => visible.some(i => i.category === k));
      container.innerHTML = `<div class="shop-grid">${catKeys.map(catKey => {
        const meta = SHOP_CATS[catKey] || SHOP_CATS.other;
        const list = visible.filter(i => i.category === catKey);
        if (activeFilter === 'bought') {
          list.sort((a, b) => String(b.bought_at || '').localeCompare(String(a.bought_at || '')) || a.id - b.id);
        }
        const badgeText = activeFilter === 'bought'
          ? `${list.length} bought`
          : `${list.length} left`;

        return `
          <div class="shop-category">
            <div class="shop-cat-head">
              <div>
                <h2 class="shop-cat-title">${meta.title}</h2>
              </div>
              <span class="shop-cat-badge num">${badgeText}</span>
            </div>
            <ul class="shop-list">
              ${list.map(item => `
                <li class="shop-item ${item.bought ? 'bought' : ''}">
                  <button type="button" class="check-btn ${item.bought ? 'checked' : ''}" data-toggle-shop="${item.id}" aria-label="Toggle bought">
                    ${checkSvg()}
                  </button>
                  <div class="shop-body">
                    <div class="shop-name-row">
                      <div>
                        <div class="shop-name">${esc(item.name)}</div>
                        ${item.ru ? `<div class="shop-ru">${esc(item.ru)}</div>` : ''}
                      </div>
                      <div class="row-actions">
                        <button type="button" class="icon-action" data-edit-shop="${item.id}" title="Edit item">Edit</button>
                        <button type="button" class="icon-action danger" data-del-shop="${item.id}" title="Delete item">&times;</button>
                      </div>
                    </div>
                    <div class="shop-meta">
                      ${item.qty ? `<span class="meta-pill">${esc(item.qty)}</span>` : ''}
                      <span class="meta-pill when-${esc(item.when_needed)}">${WHEN_LABELS[item.when_needed] || 'Seasonal'}</span>
                      ${item.for_plant ? (item.plant_id
                        ? `<a class="tag-chip" href="catalog.html#plant-${encodeURIComponent(item.plant_id)}">${esc(item.for_plant)}</a>`
                        : `<span class="meta-pill">${esc(item.for_plant)}</span>`
                      ) : ''}
                    </div>
                    ${item.notes ? `<p class="shop-note">${esc(item.notes)}</p>` : ''}
                    ${item.bought_at ? `<div class="task-completed-stamp">Bought ${esc(item.bought_at)}</div>` : ''}
                  </div>
                </li>
              `).join('')}
            </ul>
          </div>
        `;
      }).join('')}</div>`;

      container.querySelectorAll('[data-toggle-shop]').forEach(btn => {
        btn.onclick = async () => {
          const item = items.find(x => x.id === Number(btn.dataset.toggleShop));
          if (!item) return;
          btn.disabled = true;
          try {
            await api(`api/shopping/${item.id}`, { method: 'PATCH', body: JSON.stringify({ bought: !item.bought }) });
            showToast(!item.bought ? 'Moved to Bought' : 'Moved back to Still Needed');
            await load();
          } catch (err) {
            btn.disabled = false;
            showToast(err.message || 'Could not update item');
          }
        };
      });
      container.querySelectorAll('[data-edit-shop]').forEach(btn => {
        btn.onclick = () => {
          const item = items.find(x => x.id === Number(btn.dataset.editShop));
          if (item) openEditItem(item);
        };
      });
      container.querySelectorAll('[data-del-shop]').forEach(btn => {
        btn.onclick = async () => {
          if (!confirm('Delete this item?')) return;
          btn.disabled = true;
          try {
            await api(`api/shopping/${btn.dataset.delShop}`, { method: 'DELETE' });
            showToast('Item deleted');
            await load();
          } catch (err) {
            btn.disabled = false;
            showToast(err.message || 'Could not delete item');
          }
        };
      });
    }

    await load();
  }

  // ==================== PAGE 4: CARE & PRUNING GUIDES ====================
  async function initGuides() {
    refreshNavCounts();
    let guidesData;
    try {
      guidesData = await api('api/guides');
    } catch (err) {
      showServerBanner(err.message);
      return;
    }
    const { guides } = guidesData;
    const params = new URLSearchParams(window.location.search);
    const requestedTab = params.has('tab') ? Math.max(0, Number(params.get('tab') || 0)) : null;
    const targetHashId = (window.location.hash || '').replace(/^#/, '');

    const jumpBar = document.getElementById('guideJumpBar');
    if (jumpBar) {
      if (guides.length > 1) {
        jumpBar.innerHTML = `
          <span class="guide-jump-label">Jump to guide:</span>
          <div class="pills">
            ${guides.map(g => {
              const label = (g.content && g.content.jump_label) || g.title;
              return `<a class="pill-btn guide-jump-pill" href="#guide-${esc(g.id)}">${esc(label)}</a>`;
            }).join('')}
          </div>
        `;
      } else {
        jumpBar.innerHTML = '';
      }
    }

    const container = document.getElementById('guidesContainer');
    container.innerHTML = '';
    if (!guides.length) {
      container.innerHTML = `
        <div class="empty-state">
          <h3>No care or pruning guides yet</h3>
          <p>Your pruning diagrams, pest alerts, and seasonal care guides will appear here once added.</p>
          <a class="btn btn-outline btn-sm" href="catalog.html">Browse Plant Catalog</a>
        </div>
      `;
      return;
    }

    let appliedDefaultTab = false;

    guides.forEach(g => {
      if (g.guide_type === 'pruning_tabs') {
        const tabs = g.content.tabs || [];
        const care = g.content.care || [];
        const cardId = `guide-${g.id}`;
        let activeTab = 0;
        if (requestedTab !== null) {
          if (targetHashId === cardId || (!targetHashId && !appliedDefaultTab)) {
            activeTab = requestedTab < tabs.length ? requestedTab : 0;
            appliedDefaultTab = true;
          }
        }

        const art = document.createElement('article');
        art.className = 'guide-card';
        art.id = cardId;
        art.innerHTML = `
          <div class="guide-header">
            <div>
              <h2>${esc(g.title)}</h2>
              <div class="guide-timing">${esc(g.timing)}</div>
            </div>
            <div class="pg-tabs">
              ${tabs.map((tab, i) => `<button type="button" class="pg-tab ${i === activeTab ? 'active' : ''}" data-pg-idx="${i}">${esc(tab.label)}</button>`).join('')}
            </div>
          </div>
          <div class="guide-content">
            <div class="pg-body">
              <div class="pg-visual">
                <div class="pg-img-box">
                  <img class="pg-main-img" src="" alt="" loading="lazy">
                  <span class="zoom-hint">Click to zoom</span>
                </div>
                <div class="pg-visual-foot">
                  <span class="pg-visual-caption"></span>
                  <div class="pg-visual-links">
                    <a class="pg-orig-link" href="#" target="_blank" rel="noopener noreferrer">Open original photo &nearr;</a>
                    <a class="pg-orig-alt-link" href="#" target="_blank" rel="noopener noreferrer" style="display:none">90&deg; Side / Close-up &nearr;</a>
                  </div>
                </div>
              </div>
              <div class="pg-steps-card">
                <h3 class="pg-heading"></h3>
                <div class="pg-tab-timing" style="display:none"></div>
                <p class="pg-summary"></p>
                <ol class="pg-steps"></ol>
                <div class="pg-steps-foot" style="display:none">
                  <a class="inline-action pg-catalog-link" href="#">View plant in catalog &rarr;</a>
                </div>
              </div>
            </div>
            <div class="pg-care-grid">
              ${care.map(c => `<div class="pg-care-box"><strong>${esc(c.title)}</strong>${esc(c.text)}</div>`).join('')}
            </div>
          </div>
        `;

        function showTab(idx) {
          activeTab = idx;
          const t = tabs[idx] || tabs[0];
          if (!t) return;
          const visualEl = art.querySelector('.pg-visual');
          const img = art.querySelector('.pg-main-img');
          const box = art.querySelector('.pg-img-box');
          const annotatedSrc = relUrl(t.annotated || '');
          const origSrc = relUrl(t.original || '');
          const origAltSrc = relUrl(t.original_alt || '');

          if (annotatedSrc) {
            visualEl.style.display = '';
            img.src = annotatedSrc;
            img.alt = t.heading || g.title;
            bindActivate(box, () => openLightbox(annotatedSrc, `${t.heading || g.title} — Annotated Diagram`));
          } else {
            visualEl.style.display = 'none';
          }

          const capEl = art.querySelector('.pg-visual-caption');
          capEl.textContent = t.visual_caption || g.content.visual_caption || 'Annotated pruning plan from your garden';

          const origLink = art.querySelector('.pg-orig-link');
          if (origSrc) {
            origLink.href = origSrc;
            origLink.style.display = '';
            origLink.textContent = origAltSrc ? 'Straight-on original ↗' : 'Open original unannotated photo ↗';
          } else {
            origLink.style.display = 'none';
          }

          const altLink = art.querySelector('.pg-orig-alt-link');
          if (origAltSrc) {
            altLink.href = origAltSrc;
            altLink.style.display = '';
          } else {
            altLink.style.display = 'none';
          }

          art.querySelector('.pg-heading').textContent = t.heading || t.label || '';
          const timingEl = art.querySelector('.pg-tab-timing');
          if (t.timing) {
            timingEl.textContent = t.timing;
            timingEl.style.display = '';
          } else {
            timingEl.style.display = 'none';
          }
          art.querySelector('.pg-summary').textContent = t.summary || '';
          art.querySelector('.pg-steps').innerHTML = (t.steps || []).map(s => `<li>${escGuideStep(s)}</li>`).join('');

          const footEl = art.querySelector('.pg-steps-foot');
          const catLink = art.querySelector('.pg-catalog-link');
          if (t.plant_id) {
            catLink.href = `catalog.html#plant-${encodeURIComponent(t.plant_id)}`;
            footEl.style.display = '';
          } else {
            footEl.style.display = 'none';
          }

          art.querySelectorAll('.pg-tab').forEach((b, bi) => b.classList.toggle('active', bi === idx));
        }

        art.querySelectorAll('.pg-tab').forEach(btn => {
          btn.onclick = () => showTab(Number(btn.dataset.pgIdx));
        });
        showTab(activeTab);
        container.appendChild(art);
      } else if (g.guide_type === 'pest_alert') {
        const c = g.content || {};
        const thumbSrc = relUrl(c.thumb || '');
        const fullSrc = relUrl(c.full || c.thumb || '');
        const art = document.createElement('article');
        art.className = 'aphid-card';
        art.id = `guide-${g.id}`;
        art.innerHTML = `
          ${thumbSrc ? `
          <div class="aphid-media">
            <div class="aphid-photo-box">
              <img src="${esc(thumbSrc)}" alt="${esc(g.title)}" loading="lazy">
              <span class="zoom-hint">Click to zoom close-up</span>
            </div>
            <div class="pg-visual-foot">
              <span>${esc(c.photo_label || '')}</span>
              ${fullSrc ? `<a href="${esc(fullSrc)}" target="_blank" rel="noopener noreferrer">Original photo &nearr;</a>` : ''}
            </div>
          </div>` : ''}
          <div class="aphid-body" ${thumbSrc ? '' : 'style="grid-column:1/-1;"'}>
            <div>
              ${g.badge ? `<span class="alert-badge"><span class="dot dot-urgent"></span> ${esc(g.badge)}</span>` : ''}
              <h2>${esc(g.title)}</h2>
              ${g.subtitle ? `<p class="aphid-sub">${esc(g.subtitle)}</p>` : ''}
            </div>
            <div class="aphid-steps">
              ${(c.steps || []).map(st => `
                <div class="aphid-step">
                  <strong>${esc(st.heading || '')}</strong>
                  ${escGuideStep(st.body || '')}
                </div>
              `).join('')}
            </div>
            <div class="card-links">
              <div class="card-links-left">
                ${g.plant_id ? `<a class="inline-action" href="catalog.html#plant-${encodeURIComponent(g.plant_id)}">View plant in catalog &rarr;</a>` : ''}
                <a class="inline-action" href="tasks.html?filter=now">Check urgent tasks &rarr;</a>
                <a class="inline-action" href="shopping.html">Open shopping list &rarr;</a>
              </div>
            </div>
          </div>
        `;
        const pbox = art.querySelector('.aphid-photo-box');
        if (pbox && fullSrc) {
          bindActivate(pbox, () => openLightbox(fullSrc, c.photo_caption || g.title));
        }
        container.appendChild(art);
      } else {
        // Generic 'care_note' guide
        const c = g.content || {};
        const imgSrc = relUrl(c.image || c.thumb || '');
        const steps = Array.isArray(c.steps) ? c.steps : [];
        const care = Array.isArray(c.care) ? c.care : [];
        const art = document.createElement('article');
        art.className = 'guide-card';
        art.id = `guide-${g.id}`;
        art.innerHTML = `
          <div class="guide-header">
            <div>
              <h2>${esc(g.title)}</h2>
              ${g.timing ? `<div class="guide-timing">${esc(g.timing)}</div>` : ''}
              ${g.subtitle ? `<div class="guide-timing">${esc(g.subtitle)}</div>` : ''}
            </div>
            ${g.badge ? `<span class="alert-badge">${esc(g.badge)}</span>` : ''}
          </div>
          <div class="guide-content">
            ${imgSrc ? `
              <div class="pg-body">
                <div class="pg-visual">
                  <div class="pg-img-box">
                    <img class="pg-main-img" src="${esc(imgSrc)}" alt="${esc(g.title)}" loading="lazy">
                    <span class="zoom-hint">Click to zoom</span>
                  </div>
                  ${c.caption ? `<div class="pg-visual-foot"><span class="pg-visual-caption">${esc(c.caption)}</span></div>` : ''}
                </div>
                <div class="pg-steps-card">
                  ${c.summary ? `<p class="pg-summary">${esc(c.summary)}</p>` : ''}
                  ${steps.length ? `<ol class="pg-steps">${steps.map(s => typeof s === 'string' ? `<li>${escGuideStep(s)}</li>` : `<li><strong>${esc(s.heading || '')}</strong> ${escGuideStep(s.body || '')}</li>`).join('')}</ol>` : ''}
                  ${g.plant_id ? `<div class="pg-steps-foot"><a class="inline-action" href="catalog.html#plant-${encodeURIComponent(g.plant_id)}">View plant in catalog &rarr;</a></div>` : ''}
                </div>
              </div>
            ` : `
              <div class="pg-steps-card">
                ${c.summary ? `<p class="pg-summary">${esc(c.summary)}</p>` : ''}
                ${steps.length ? `<ol class="pg-steps">${steps.map(s => typeof s === 'string' ? `<li>${escGuideStep(s)}</li>` : `<li><strong>${esc(s.heading || '')}</strong> ${escGuideStep(s.body || '')}</li>`).join('')}</ol>` : ''}
                ${g.plant_id ? `<div class="pg-steps-foot"><a class="inline-action" href="catalog.html#plant-${encodeURIComponent(g.plant_id)}">View plant in catalog &rarr;</a></div>` : ''}
              </div>
            `}
            ${care.length ? `<div class="pg-care-grid">${care.map(b => `<div class="pg-care-box"><strong>${esc(b.title || '')}</strong>${esc(b.text || '')}</div>`).join('')}</div>` : ''}
          </div>
        `;
        const box = art.querySelector('.pg-img-box');
        if (box && imgSrc) {
          bindActivate(box, () => openLightbox(imgSrc, c.caption || g.title));
        }
        container.appendChild(art);
      }
    });

    if (targetHashId) {
      const targetEl = document.getElementById(targetHashId);
      if (targetEl) {
        setTimeout(() => targetEl.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60);
      }
    }
  }

  // ==================== PAGE 5: PLANT CATALOG ====================
  async function initCatalog() {
    refreshNavCounts();
    const params = new URLSearchParams(window.location.search);
    let activeZone = params.get('zone') || 'all';
    let viewMode = 'detailed';
    let catalogData;
    let guidesData;
    try {
      [catalogData, guidesData] = await Promise.all([
        api('api/catalog'),
        api('api/guides').catch(() => ({ guides: [] })),
      ]);
    } catch (err) {
      showServerBanner(err.message);
      return;
    }
    let data = catalogData;

    const plantGuideLinks = {};
    (guidesData.guides || []).forEach(g => {
      if (g.plant_id) {
        plantGuideLinks[g.plant_id] = plantGuideLinks[g.plant_id] || [];
        plantGuideLinks[g.plant_id].push({
          href: `guides.html#guide-${encodeURIComponent(g.id)}`,
          label: g.guide_type === 'pest_alert' ? 'Pest guide' : 'Care guide',
        });
      }
      const tabs = (g.content && Array.isArray(g.content.tabs)) ? g.content.tabs : [];
      tabs.forEach((tab, idx) => {
        if (tab && tab.plant_id) {
          plantGuideLinks[tab.plant_id] = plantGuideLinks[tab.plant_id] || [];
          plantGuideLinks[tab.plant_id].push({
            href: `guides.html?tab=${idx}#guide-${encodeURIComponent(g.id)}`,
            label: 'Pruning guide',
          });
        }
      });
    });

    const searchEl = document.getElementById('search');
    const searchClear = document.getElementById('searchClear');
    const plantForm = document.getElementById('plantForm');
    const togglePlantBtn = document.getElementById('togglePlantForm');
    const cancelPlantBtn = document.getElementById('cancelPlantForm');
    const plantFormError = document.getElementById('plantFormError');
    const newPlantZoneEl = document.getElementById('newPlantZone');
    const newPlantPhotoDateEl = document.getElementById('newPlantPhotoDate');

    function populatePlantZoneSelect() {
      if (!newPlantZoneEl) return;
      const currentVal = newPlantZoneEl.value;
      newPlantZoneEl.innerHTML = data.zones.map(z =>
        `<option value="${esc(z.id)}">${esc(z.title)}${z.ru ? ` (${esc(z.ru)})` : ''}</option>`
      ).join('');
      if (currentVal && data.zones.some(z => z.id === currentVal)) {
        newPlantZoneEl.value = currentVal;
      } else if (activeZone !== 'all' && data.zones.some(z => z.id === activeZone)) {
        newPlantZoneEl.value = activeZone;
      }
    }

    function showPlantFormError(msg) {
      if (!plantFormError) return;
      plantFormError.textContent = msg || '';
      plantFormError.classList.toggle('visible', Boolean(msg));
    }

    function resetPlantForm() {
      if (!plantForm) return;
      plantForm.reset();
      if (newPlantPhotoDateEl) newPlantPhotoDateEl.value = todayIso();
      showPlantFormError('');
      plantForm.classList.remove('open');
    }

    populatePlantZoneSelect();
    if (newPlantPhotoDateEl) newPlantPhotoDateEl.value = todayIso();

    if (togglePlantBtn && plantForm) {
      togglePlantBtn.onclick = () => {
        if (plantForm.classList.contains('open')) {
          resetPlantForm();
        } else {
          populatePlantZoneSelect();
          if (newPlantPhotoDateEl && !newPlantPhotoDateEl.value) {
            newPlantPhotoDateEl.value = todayIso();
          }
          showPlantFormError('');
          plantForm.classList.add('open');
          document.getElementById('newPlantName').focus();
        }
      };
    }
    if (cancelPlantBtn) cancelPlantBtn.onclick = resetPlantForm;

    if (plantForm) {
      plantForm.onsubmit = async (e) => {
        e.preventDefault();
        showPlantFormError('');
        const saveBtn = document.getElementById('savePlantBtn');
        const name = document.getElementById('newPlantName').value.trim();
        const zoneId = newPlantZoneEl.value;
        if (!name) {
          showPlantFormError('English name is required.');
          return;
        }
        if (!zoneId) {
          showPlantFormError('Please select a garden zone.');
          return;
        }

        const payload = {
          name,
          ru: document.getElementById('newPlantRu').value.trim(),
          sci: document.getElementById('newPlantSci').value.trim(),
          zone_id: zoneId,
          order_label: document.getElementById('newPlantOrder').value.trim(),
          status: document.getElementById('newPlantStatus').value,
          notes: document.getElementById('newPlantNotes').value.trim(),
          wiki: document.getElementById('newPlantWiki').value.trim(),
        };

        const refUrl = document.getElementById('newPlantRefUrl').value.trim();
        const refAttr = document.getElementById('newPlantRefAttr').value.trim();
        if (refUrl) {
          payload.refs = [{ url: refUrl, attribution: refAttr }];
        }

        const photoInput = document.getElementById('newPlantPhotoFile');
        const photoFile = photoInput && photoInput.files ? photoInput.files[0] : null;
        if (photoFile) {
          if (photoFile.size > 20 * 1024 * 1024) {
            showPlantFormError('Initial garden photo must be 20 MB or smaller.');
            return;
          }
          try {
            const contentBase64 = await readFileAsDataURL(photoFile);
            payload.photo = {
              filename: photoFile.name || 'photo.jpg',
              content_base64: contentBase64,
              taken_date: (newPlantPhotoDateEl && newPlantPhotoDateEl.value) || todayIso(),
              caption: document.getElementById('newPlantPhotoCaption').value.trim(),
            };
          } catch (err) {
            showPlantFormError(err.message);
            return;
          }
        }

        saveBtn.disabled = true;
        const prevLabel = saveBtn.textContent;
        saveBtn.textContent = 'Saving...';
        try {
          const res = await api('api/plants', {
            method: 'POST',
            body: JSON.stringify(payload),
          });
          const created = res.plant;
          resetPlantForm();
          data = await api('api/catalog');
          populatePlantZoneSelect();
          searchEl.value = '';
          if (activeZone !== 'all' && activeZone !== created.zone_id) {
            activeZone = created.zone_id;
          }
          if (viewMode !== 'detailed') {
            viewMode = 'detailed';
            document.querySelectorAll('.view-btn').forEach(b => b.classList.toggle('active', b.dataset.view === 'detailed'));
          }
          render();
          refreshNavCounts();
          showToast(`${created.name} added to catalog`);
          const cardEl = document.getElementById(`plant-${created.id}`);
          if (cardEl) {
            cardEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
            cardEl.classList.add('highlight-pulse');
          }
        } catch (err) {
          showPlantFormError(err.message || 'Failed to add plant.');
        } finally {
          saveBtn.disabled = false;
          saveBtn.textContent = prevLabel;
        }
      };
    }

    function updatePlantCard(updatedPlant, selectedPhotoId = null) {
      const idx = data.plants.findIndex(item => item.id === updatedPlant.id);
      if (idx >= 0) {
        data.plants[idx] = updatedPlant;
      }
      renderZonePills();
      refreshNavCounts();
      const existingCard = document.getElementById(`plant-${updatedPlant.id}`);
      if (existingCard && viewMode === 'detailed') {
        const nextCard = buildDetailedCard(updatedPlant, selectedPhotoId);
        existingCard.replaceWith(nextCard);
      } else {
        render();
      }
    }

    function renderZonePills() {
      const counts = {};
      data.plants.forEach(p => { counts[p.zone_id] = (counts[p.zone_id] || 0) + 1; });
      const defs = [
        { id: 'all', label: 'All Zones', count: data.plants.length },
        ...data.zones.map(z => ({ id: z.id, label: z.title, count: counts[z.id] || 0 })),
      ];
      const el = document.getElementById('zoneFilters');
      el.innerHTML = defs.map(d => `
        <button type="button" class="pill-btn ${activeZone === d.id ? 'active' : ''}" data-zone="${esc(d.id)}">
          ${esc(d.label)}
          <span class="pill-count num">${d.count}</span>
        </button>
      `).join('');
      el.querySelectorAll('.pill-btn').forEach(btn => {
        btn.onclick = () => {
          activeZone = btn.dataset.zone;
          render();
        };
      });
    }

    function formatLocalLabel(p, ph) {
      if (!ph) return 'Your Garden';
      if (ph.taken_date) return `Your Garden · ${ph.taken_date}`;
      if (p.photo_label && p.photo_label !== 'Photo needed') return `Your Garden · ${p.photo_label}`;
      return 'Your Garden';
    }

    function formatLocalZoomCaption(p, ph) {
      const base = `${p.name}${p.ru ? ' / ' + p.ru : ''} — Your Garden`;
      const parts = [ph && ph.taken_date, (ph && ph.caption) || (p.photo_label !== 'Photo needed' ? p.photo_label : '')].filter(Boolean);
      return parts.length ? `${base} (${parts.join(' · ')})` : base;
    }

    function buildDetailedCard(p, initialPhotoId = null) {
      const card = document.createElement('article');
      card.className = 'card';
      card.id = `plant-${p.id}`;
      const badgeClass = p.status === 'Seasonal Annual'
        ? 'annual'
        : (p.status.includes('Verify') || p.status.includes('Medium') ? 'warn' : '');

      const photos = (Array.isArray(p.photos) && p.photos.length)
        ? p.photos
        : (p.local_thumb ? [{
            id: null,
            thumb_path: p.local_thumb,
            full_path: p.local_full || p.local_thumb,
            taken_date: '',
            caption: p.photo_label || '',
            is_cover: 1,
          }] : []);

      let activeIdx = 0;
      if (initialPhotoId !== null && photos.length) {
        const foundIdx = photos.findIndex(ph => ph.id === initialPhotoId);
        if (foundIdx >= 0) activeIdx = foundIdx;
      } else if (photos.length) {
        const coverIdx = photos.findIndex(ph => !!ph.is_cover);
        activeIdx = coverIdx >= 0 ? coverIdx : 0;
      }
      const activePhoto = photos[activeIdx] || null;

      const localPane = activePhoto
        ? `<div class="pane local-pane">
             <span class="pane-label" data-local-pane-label="1">${esc(formatLocalLabel(p, activePhoto))}</span>
             <div class="img-box local-box" data-zoom="${esc(relUrl(activePhoto.full_path || activePhoto.thumb_path))}" data-cap="${esc(formatLocalZoomCaption(p, activePhoto))}">
               <img class="local-main" src="${esc(relUrl(activePhoto.thumb_path))}" alt="${esc(p.name)} in your garden" loading="lazy">
             </div>
             <div class="thumb-strip local-thumb-strip">
               ${photos.map((ph, i) => `
                 <button type="button" class="thumb-btn ${i === activeIdx ? 'active' : ''}" data-local-idx="${i}" title="${esc([ph.taken_date, ph.caption].filter(Boolean).join(' — ') || `Garden photo ${i + 1}`)}" aria-label="Show garden photo ${i + 1}">
                   <img src="${esc(relUrl(ph.thumb_path))}" alt="${esc(p.name)} garden photo ${i + 1}" loading="lazy">
                   ${ph.is_cover ? '<span class="thumb-cover-pip" title="Cover photo">&#9733;</span>' : ''}
                 </button>
               `).join('')}
             </div>
             <div class="local-meta-bar">
               <div class="local-photo-cap" data-local-cap="1"></div>
               <div class="local-photo-actions">
                 <span data-cover-slot="1"></span>
                 <a class="strip-btn" data-local-full-link="1" href="${esc(relUrl(activePhoto.full_path || activePhoto.thumb_path))}" target="_blank" rel="noopener noreferrer">Full size &nearr;</a>
                 ${activePhoto.id !== null ? '<button type="button" class="strip-btn danger" data-del-photo="1">Delete</button>' : ''}
                 <button type="button" class="strip-btn primary" data-toggle-add-photo="1">+ Add Photo</button>
               </div>
             </div>
           </div>`
        : `<div class="pane local-pane">
             <span class="pane-label">Your Garden</span>
             <div class="no-photo">
               <strong>Photo needed</strong>
               <span>Take a photo of ${esc(p.name)} and upload it right here.</span>
             </div>
             <div class="local-strip">
               <span>${esc(p.order_label || p.zone_label)}</span>
               <button type="button" class="strip-btn primary" data-toggle-add-photo="1">+ Add Photo</button>
             </div>
           </div>`;

      const refs = (Array.isArray(p.refs) ? p.refs : [])
        .map(r => ({ ...r, safeUrl: safeHttpUrl(r && r.url) }))
        .filter(r => r.safeUrl);
      const firstRef = refs[0] || null;
      const thumbsHtml = refs.map((r, i) =>
        `<img src="${esc(r.safeUrl)}" data-idx="${i}" class="${i === 0 ? 'active' : ''}" alt="Reference ${i + 1}" title="${esc(r.attr || '')}" referrerpolicy="no-referrer" loading="lazy">`
      ).join('');

      const refPane = firstRef
        ? `<div class="pane ref-pane">
             <span class="pane-label ref">Reference Photo</span>
             <div class="img-box ref-box" data-zoom="${esc(firstRef.safeUrl.replace('/medium.', '/large.'))}" data-cap="${esc(p.name)}${p.ru ? ' / ' + esc(p.ru) : ''}${p.sci ? ' (' + esc(p.sci) + ')' : ''} — ${esc(firstRef.attr || 'Reference')}">
               <img class="ref-main" src="${esc(firstRef.safeUrl)}" alt="${esc(p.name)} reference photo" referrerpolicy="no-referrer" loading="lazy">
             </div>
             <div class="thumb-strip">${thumbsHtml}</div>
             <div class="ref-meta-bar" data-ref-attr="1">${esc(firstRef.attr || 'Reference photo')}</div>
           </div>`
        : `<div class="pane ref-pane">
             <span class="pane-label ref">Reference Photo</span>
             <div class="no-photo">
               <strong>No reference photo</strong>
               <span>Add a reference photo link in <em>Edit note / status</em> below.</span>
             </div>
             <div class="thumb-strip"></div>
             <div class="ref-meta-bar" data-ref-attr="1">No reference attribution</div>
           </div>`;

      const guideBtn = (plantGuideLinks[p.id] || [])
        .map(gl => `<a class="inline-action" href="${gl.href}">${esc(gl.label)} &rarr;</a>`)
        .join('');

      const eyebrowParts = [p.zone_label, p.order_label].filter(Boolean);
      const wikiHref = safeHttpUrl(p.wiki);

      card.innerHTML = `
        <div class="card-head">
          <div>
            <div class="eyebrow">${esc(eyebrowParts.join(' · '))}</div>
            <h3 class="card-title">${esc(p.name)}</h3>
            ${p.ru ? `<div class="ru-name">${esc(p.ru)}</div>` : ''}
            ${p.sci ? `<div class="sci">${esc(p.sci)}</div>` : ''}
          </div>
          <span class="badge ${badgeClass}">${esc(p.status)}</span>
        </div>
        <div class="compare-row">
          ${localPane}
          ${refPane}
        </div>
        <form class="inline-photo-form">
          <div class="inline-photo-head">
            <strong>Add Garden Photo &middot; ${esc(p.name)}</strong>
          </div>
          <div class="form-grid">
            <div class="form-field span-2">
              <label>Photo File *</label>
              <input type="file" name="photoFile" accept="image/*" required>
            </div>
            <div class="form-field">
              <label>Shoot Date</label>
              <input type="date" name="takenDate" value="${esc(todayIso())}">
            </div>
            <div class="form-field">
              <label>Caption (optional)</label>
              <input type="text" name="caption" placeholder="e.g., Spring blossom or bark check">
            </div>
          </div>
          <label class="checkbox-inline">
            <input type="checkbox" name="setCover" ${photos.length === 0 ? 'checked' : ''}>
            Set as cover photo for this plant
          </label>
          <div class="form-error" data-photo-error="1" role="alert"></div>
          <div class="form-actions">
            <button type="button" class="btn btn-outline btn-xs" data-cancel-photo="1">Cancel</button>
            <button type="submit" class="btn btn-primary btn-xs" data-submit-photo="1">Upload Photo</button>
          </div>
        </form>
        <div class="card-foot">
          <p class="notes">${esc(p.notes)}</p>
          <div class="card-links">
            <div class="card-links-left">
              ${guideBtn}
              <button type="button" class="inline-action" data-edit-plant="1">Edit note / status</button>
            </div>
            ${wikiHref ? `<a class="wiki-link" href="${esc(wikiHref)}" target="_blank" rel="noopener noreferrer">Wikipedia &nearr;</a>` : ''}
          </div>
          <div class="inline-editor-wrap">
            <form class="inline-status-form">
              <div class="form-grid">
                <div class="form-field">
                  <label>ID Status</label>
                  <select name="status">
                    ${VALID_STATUSES.map(st => `<option value="${esc(st)}" ${st === p.status ? 'selected' : ''}>${esc(st)}</option>`).join('')}
                  </select>
                </div>
                <div class="form-field span-2">
                  <label>Care &amp; Observation Notes</label>
                  <textarea name="notes">${esc(p.notes)}</textarea>
                </div>
              </div>
              <div class="inline-editor-actions">
                <button type="button" class="btn btn-danger-outline btn-xs" data-delete-plant="1">Delete plant</button>
                <div class="inline-editor-actions-right">
                  <button type="button" class="btn btn-outline btn-xs" data-cancel-edit="1">Cancel</button>
                  <button type="submit" class="btn btn-primary btn-xs">Save Changes</button>
                </div>
              </div>
            </form>
            <form class="inline-ref-form">
              <div class="inline-ref-title">Add Reference Photo Link</div>
              <div class="form-grid">
                <div class="form-field">
                  <label>Image Link</label>
                  <input type="url" name="refUrl" required placeholder="https://...">
                </div>
                <div class="form-field">
                  <label>Attribution (optional)</label>
                  <input type="text" name="refAttr" placeholder="e.g., iNaturalist · CC-BY">
                </div>
              </div>
              <div class="form-error" data-ref-error="1" role="alert"></div>
              <div class="form-actions">
                <button type="submit" class="btn btn-outline btn-xs">Add Reference</button>
              </div>
            </form>
          </div>
        </div>
      `;

      // Wire local multi-photo gallery
      const localPaneEl = card.querySelector('.local-pane');
      const localBox = card.querySelector('.local-box');
      const localMain = card.querySelector('.local-main');
      const localPaneLabel = card.querySelector('[data-local-pane-label]');
      const localCapEl = card.querySelector('[data-local-cap]');
      const coverSlot = card.querySelector('[data-cover-slot]');
      const fullResLink = card.querySelector('[data-local-full-link]');
      const delPhotoBtn = card.querySelector('[data-del-photo]');
      const localThumbBtns = card.querySelectorAll('.local-thumb-strip .thumb-btn');

      function renderActiveLocalMeta() {
        if (!photos.length) return;
        const ph = photos[activeIdx] || photos[0];
        const fullSrc = relUrl(ph.full_path || ph.thumb_path);
        const thumbSrc = relUrl(ph.thumb_path);

        if (localMain) localMain.src = thumbSrc;
        if (localBox) {
          localBox.dataset.zoom = fullSrc;
          localBox.dataset.cap = formatLocalZoomCaption(p, ph);
        }
        if (localPaneLabel) localPaneLabel.textContent = formatLocalLabel(p, ph);
        if (fullResLink) fullResLink.href = fullSrc;
        if (localCapEl) {
          const capText = ph.caption || (p.photo_label && p.photo_label !== 'Photo needed' ? p.photo_label : '');
          if (ph.taken_date || capText) {
            localCapEl.innerHTML = `${ph.taken_date ? `<span class="local-photo-date num">${esc(ph.taken_date)}</span> ` : ''}${esc(capText)}`;
            localCapEl.style.display = '';
          } else {
            localCapEl.innerHTML = '';
            localCapEl.style.display = 'none';
          }
        }
        localThumbBtns.forEach((btn, i) => btn.classList.toggle('active', i === activeIdx));

        if (coverSlot) {
          if (ph.is_cover) {
            coverSlot.innerHTML = `<span class="cover-badge">&#9733; Cover</span>`;
          } else if (ph.id !== null) {
            coverSlot.innerHTML = `<button type="button" class="strip-btn" data-set-cover="${ph.id}">Set cover</button>`;
            const setCoverBtn = coverSlot.querySelector('[data-set-cover]');
            setCoverBtn.onclick = async () => {
              setCoverBtn.disabled = true;
              try {
                const res = await api(`api/plants/${encodeURIComponent(p.id)}/photos/${ph.id}`, {
                  method: 'PATCH',
                  body: JSON.stringify({ is_cover: true }),
                });
                showToast(`Updated cover photo for ${p.name}`);
                updatePlantCard(res.plant, res.photo.id);
              } catch (err) {
                setCoverBtn.disabled = false;
                showToast(err.message || 'Could not update cover photo');
              }
            };
          } else {
            coverSlot.innerHTML = '';
          }
        }

        if (delPhotoBtn && ph.id !== null) {
          delPhotoBtn.onclick = async () => {
            if (!confirm(`Delete this garden photo from ${p.name}?`)) return;
            delPhotoBtn.disabled = true;
            try {
              const res = await api(`api/plants/${encodeURIComponent(p.id)}/photos/${ph.id}`, {
                method: 'DELETE',
              });
              showToast('Photo deleted');
              updatePlantCard(res.plant);
            } catch (err) {
              delPhotoBtn.disabled = false;
              showToast(err.message || 'Could not delete photo');
            }
          };
        }
      }

      if (photos.length) {
        renderActiveLocalMeta();
        localThumbBtns.forEach(btn => {
          btn.onclick = () => {
            activeIdx = Number(btn.dataset.localIdx);
            renderActiveLocalMeta();
          };
        });
      }

      // Wire reference gallery thumbnails
      const refMain = card.querySelector('.ref-main');
      const refBox = card.querySelector('.ref-box');
      const refAttrEl = card.querySelector('[data-ref-attr]');
      const stripImgs = card.querySelectorAll('.ref-pane .thumb-strip img');
      stripImgs.forEach(img => {
        bindActivate(img, () => {
          const i = Number(img.dataset.idx);
          const r = refs[i];
          if (!r || !refMain || !refBox) return;
          refMain.src = r.safeUrl;
          refBox.dataset.zoom = r.safeUrl.replace('/medium.', '/large.');
          refBox.dataset.cap = `${p.name}${p.ru ? ' / ' + p.ru : ''}${p.sci ? ' (' + p.sci + ')' : ''} — ${r.attr || 'Reference'}`;
          if (refAttrEl) refAttrEl.textContent = r.attr || 'Reference photo';
          stripImgs.forEach(t => t.classList.remove('active'));
          img.classList.add('active');
        });
      });

      card.querySelectorAll('.img-box').forEach(box => {
        bindActivate(box, () => openLightbox(box.dataset.zoom, box.dataset.cap));
      });

      // Wire inline + Add Photo form
      const photoForm = card.querySelector('.inline-photo-form');
      const editorWrap = card.querySelector('.inline-editor-wrap');
      const photoErrEl = card.querySelector('[data-photo-error]');
      const togglePhotoBtn = localPaneEl ? localPaneEl.querySelector('[data-toggle-add-photo]') : null;
      if (togglePhotoBtn && photoForm) {
        togglePhotoBtn.onclick = () => {
          const willOpen = !photoForm.classList.contains('open');
          if (willOpen && editorWrap) editorWrap.classList.remove('open');
          photoForm.classList.toggle('open', willOpen);
          if (willOpen) {
            photoErrEl.textContent = '';
            photoErrEl.classList.remove('visible');
            const dtInput = photoForm.querySelector('[name="takenDate"]');
            if (dtInput && !dtInput.value) dtInput.value = todayIso();
          }
        };
      }
      card.querySelector('[data-cancel-photo]').onclick = () => {
        photoForm.reset();
        photoForm.querySelector('[name="takenDate"]').value = todayIso();
        photoErrEl.textContent = '';
        photoErrEl.classList.remove('visible');
        photoForm.classList.remove('open');
      };
      photoForm.onsubmit = async (e) => {
        e.preventDefault();
        photoErrEl.textContent = '';
        photoErrEl.classList.remove('visible');
        const fileInput = photoForm.querySelector('[name="photoFile"]');
        const file = fileInput.files && fileInput.files[0];
        if (!file) {
          photoErrEl.textContent = 'Please choose an image file.';
          photoErrEl.classList.add('visible');
          return;
        }
        if (file.size > 20 * 1024 * 1024) {
          photoErrEl.textContent = 'Photo exceeds maximum size of 20 MB.';
          photoErrEl.classList.add('visible');
          return;
        }
        const submitBtn = photoForm.querySelector('[data-submit-photo]');
        submitBtn.disabled = true;
        const prevText = submitBtn.textContent;
        submitBtn.textContent = 'Uploading...';
        try {
          const contentBase64 = await readFileAsDataURL(file);
          const payload = {
            filename: file.name || 'photo.jpg',
            content_base64: contentBase64,
            taken_date: photoForm.querySelector('[name="takenDate"]').value || todayIso(),
            caption: photoForm.querySelector('[name="caption"]').value.trim(),
            set_cover: photoForm.querySelector('[name="setCover"]').checked,
          };
          const res = await api(`api/plants/${encodeURIComponent(p.id)}/photos`, {
            method: 'POST',
            body: JSON.stringify(payload),
          });
          showToast(`Photo uploaded for ${p.name}`);
          updatePlantCard(res.plant, res.photo.id);
        } catch (err) {
          photoErrEl.textContent = err.message || 'Photo upload failed.';
          photoErrEl.classList.add('visible');
          submitBtn.disabled = false;
          submitBtn.textContent = prevText;
        }
      };

      // Wire inline Edit note / status, Delete plant & Add Reference URL
      const statusForm = card.querySelector('.inline-status-form');
      const refForm = card.querySelector('.inline-ref-form');
      const refErrEl = card.querySelector('[data-ref-error]');
      card.querySelector('[data-edit-plant]').onclick = () => {
        const willOpen = !editorWrap.classList.contains('open');
        if (willOpen) photoForm.classList.remove('open');
        editorWrap.classList.toggle('open', willOpen);
      };
      card.querySelector('[data-cancel-edit]').onclick = () => editorWrap.classList.remove('open');

      const deletePlantBtn = card.querySelector('[data-delete-plant]');

      statusForm.onsubmit = async (e) => {
        e.preventDefault();
        const submitBtn = statusForm.querySelector('[type="submit"]');
        const status = statusForm.querySelector('[name="status"]').value;
        const notes = statusForm.querySelector('[name="notes"]').value.trim();
        if (submitBtn) submitBtn.disabled = true;
        try {
          const res = await api(`api/plants/${encodeURIComponent(p.id)}`, {
            method: 'PATCH',
            body: JSON.stringify({ status, notes }),
          });
          showToast(`${p.name} updated`);
          const selectedPhotoId = photos[activeIdx] ? photos[activeIdx].id : null;
          updatePlantCard(res.plant, selectedPhotoId);
        } catch (err) {
          showToast(err.message || 'Could not update plant');
        } finally {
          if (submitBtn) submitBtn.disabled = false;
        }
      };

      deletePlantBtn.onclick = async () => {
        if (!confirm(`Delete "${p.name}" and all its photos?`)) return;
        deletePlantBtn.disabled = true;
        try {
          await api(`api/plants/${encodeURIComponent(p.id)}`, { method: 'DELETE' });
          showToast(`${p.name} deleted`);
          data = await api('api/catalog');
          populatePlantZoneSelect();
          render();
          refreshNavCounts();
        } catch (err) {
          showToast(err.message || 'Could not delete plant');
        } finally {
          deletePlantBtn.disabled = false;
        }
      };

      refForm.onsubmit = async (e) => {
        e.preventDefault();
        refErrEl.textContent = '';
        refErrEl.classList.remove('visible');
        const url = refForm.querySelector('[name="refUrl"]').value.trim();
        const attribution = refForm.querySelector('[name="refAttr"]').value.trim();
        if (!url) return;
        const submitBtn = refForm.querySelector('[type="submit"]');
        if (submitBtn) submitBtn.disabled = true;
        try {
          const res = await api(`api/plants/${encodeURIComponent(p.id)}/refs`, {
            method: 'POST',
            body: JSON.stringify({ url, attribution }),
          });
          showToast(`Reference photo added to ${p.name}`);
          const selectedPhotoId = photos[activeIdx] ? photos[activeIdx].id : null;
          updatePlantCard(res.plant, selectedPhotoId);
        } catch (err) {
          refErrEl.textContent = err.message || 'Could not add reference photo.';
          refErrEl.classList.add('visible');
        } finally {
          if (submitBtn) submitBtn.disabled = false;
        }
      };

      return card;
    }

    function buildCompactCard(p) {
      const card = document.createElement('article');
      card.className = 'compact-card';
      card.id = `plant-${p.id}`;
      const badgeClass = p.status === 'Seasonal Annual'
        ? 'annual'
        : (p.status.includes('Verify') || p.status.includes('Medium') ? 'warn' : '');
      const localThumb = relUrl(p.local_thumb);
      const localFull = relUrl(p.local_full || p.local_thumb);
      const firstRefUrl = p.refs && p.refs[0] ? safeHttpUrl(p.refs[0].url) : '';
      const thumbSrc = localThumb || firstRefUrl;
      const fullSrc = localFull || (firstRefUrl ? firstRefUrl.replace('/medium.', '/large.') : '');
      const isRefFallback = !localThumb;

      const photoBody = thumbSrc
        ? `<span class="pane-label ${isRefFallback ? 'ref' : ''}">${isRefFallback ? 'Reference (Photo needed)' : esc(p.order_label)}</span>
           <img src="${esc(thumbSrc)}" alt="${esc(p.name)}" referrerpolicy="no-referrer" loading="lazy">`
        : `<span class="pane-label">Photo needed</span>
           <div class="no-photo"><strong>Photo needed</strong><span>Click Compare &rarr; to add a photo</span></div>`;

      card.innerHTML = `
        <div class="compact-photo" ${fullSrc ? `data-zoom="${esc(fullSrc)}" data-cap="${esc(p.name)}${p.ru ? ' / ' + esc(p.ru) : ''}${p.sci ? ' (' + esc(p.sci) + ')' : ''}"` : ''}>
          ${photoBody}
        </div>
        <div class="compact-body">
          <h3 class="compact-title">${esc(p.name)}</h3>
          ${p.ru ? `<div class="compact-ru">${esc(p.ru)}</div>` : ''}
          ${p.sci ? `<div class="compact-sci">${esc(p.sci)}</div>` : ''}
          <p class="compact-notes">${esc(p.notes)}</p>
          <div class="compact-foot">
            <span class="badge ${badgeClass}">${esc(p.status)}</span>
            <button type="button" class="inline-action" data-inspect="${esc(p.id)}">Compare &rarr;</button>
          </div>
        </div>
      `;

      if (fullSrc) {
        bindActivate(card.querySelector('.compact-photo'), () => openLightbox(fullSrc, `${p.name}${p.ru ? ' / ' + p.ru : ''}${p.sci ? ' (' + p.sci + ')' : ''}`));
      }
      card.querySelector('[data-inspect]').onclick = () => {
        viewMode = 'detailed';
        document.querySelectorAll('.view-btn').forEach(b => b.classList.toggle('active', b.dataset.view === 'detailed'));
        render();
        const target = document.getElementById(`plant-${p.id}`);
        if (target) {
          target.scrollIntoView({ behavior: 'smooth', block: 'center' });
          target.classList.add('highlight-pulse');
        }
      };
      return card;
    }

    function render() {
      renderZonePills();
      const q = searchEl.value.trim().toLowerCase();
      searchClear.classList.toggle('visible', q.length > 0);

      const filtered = data.plants.filter(p => {
        if (activeZone !== 'all' && p.zone_id !== activeZone) return false;
        if (!q) return true;
        const hay = [p.name, p.ru, p.sci, p.zone_label, p.order_label, p.photo_label, p.notes, p.status].join(' ').toLowerCase();
        return hay.includes(q);
      });

      document.getElementById('countPill').textContent = `${filtered.length} of ${data.plants.length} plants`;
      const container = document.getElementById('catalogContainer');
      container.innerHTML = '';

      if (!data.plants.length) {
        container.innerHTML = `
          <div class="empty-state">
            <h3>Your plant catalog is empty</h3>
            <p>Click <strong>+ Add Plant</strong> above to start cataloging your garden.</p>
          </div>
        `;
        return;
      }

      if (!filtered.length) {
        container.innerHTML = `
          <div class="empty-state">
            <h3>No matching plants found</h3>
            <p>Try searching by common name, Latin scientific name, zone, or care notes.</p>
            <button type="button" class="btn btn-outline btn-sm" id="clearAllSearch">Clear search &amp; zone filter</button>
          </div>
        `;
        document.getElementById('clearAllSearch').onclick = () => {
          searchEl.value = '';
          activeZone = 'all';
          render();
        };
        return;
      }

      const visibleZones = data.zones.filter(z => filtered.some(p => p.zone_id === z.id));
      visibleZones.forEach(z => {
        const zonePlants = filtered.filter(p => p.zone_id === z.id);
        const sec = document.createElement('section');
        sec.className = 'zone-group';
        sec.id = `zone-${z.id}`;
        sec.innerHTML = `
          <div class="zone-banner">
            <div>
              <div class="zone-tag">Zone ${esc(z.num)}</div>
              <h2>${esc(z.title)}</h2>${z.ru ? `<span class="zone-ru">${esc(z.ru)}</span>` : ''}
              <p>${esc(z.description)}</p>
            </div>
            <span class="zone-count-badge num">${zonePlants.length} ${zonePlants.length === 1 ? 'entry' : 'plants'}</span>
          </div>
        `;

        const grid = document.createElement('div');
        grid.className = viewMode === 'compact' ? 'compact-grid' : 'plant-grid';
        zonePlants.forEach(p => {
          grid.appendChild(viewMode === 'compact' ? buildCompactCard(p) : buildDetailedCard(p));
        });

        sec.appendChild(grid);
        container.appendChild(sec);
      });
    }

    searchEl.addEventListener('input', render);
    searchClear.onclick = () => {
      searchEl.value = '';
      render();
      searchEl.focus();
    };
    document.querySelectorAll('.view-btn').forEach(btn => {
      btn.onclick = () => {
        viewMode = btn.dataset.view;
        document.querySelectorAll('.view-btn').forEach(b => b.classList.toggle('active', b === btn));
        render();
      };
    });

    render();

    // Handle deep-link hash (#plant-<id>)
    if (window.location.hash && window.location.hash.startsWith('#plant-')) {
      const el = document.getElementById(window.location.hash.slice(1));
      if (el) {
        setTimeout(() => {
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
          el.classList.add('highlight-pulse');
        }, 120);
      }
    }
  }

  // ==================== BOOTSTRAP ====================
  mountChrome();
  if (window.location.protocol !== 'file:') {
    if (PAGE === 'overview') initOverview();
    else if (PAGE === 'tasks') initTasks();
    else if (PAGE === 'shopping') initShopping();
    else if (PAGE === 'guides') initGuides();
    else if (PAGE === 'catalog') initCatalog();
  }
})();
