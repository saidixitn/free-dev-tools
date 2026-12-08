/* Motion for Free Dev Tools.
   - Blocks marked .rv rise in as they scroll into view (only when <head> added .mo-on).
   - Numbers with data-count count up, the split-flap counter rolls, the live log cascades.
   - Relative times and the "next check" countdown are computed here so static pages never go stale.
   Everyone who asked their device for reduced motion gets the finished state straight away. */
(() => {
  window.__mo = 1;
  const root = document.documentElement;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const on = root.classList.contains('mo-on') && !reduce;

  // --- count up -------------------------------------------------------------------------------
  function countUp(el) {
    const to = Number(el.dataset.count);
    if (!Number.isFinite(to)) return;
    if (!on) { el.textContent = to.toLocaleString('en-US'); return; }
    const t0 = performance.now(), dur = 1100 + Math.min(to, 400);
    el.textContent = '0';
    const step = (t) => {
      const p = Math.min(1, (t - t0) / dur), eased = 1 - Math.pow(1 - p, 4);
      el.textContent = Math.round(to * eased).toLocaleString('en-US');
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // --- split-flap counter ---------------------------------------------------------------------
  document.querySelectorAll('.odo').forEach((odo) => {
    const value = String(odo.dataset.value || '0');
    const digits = '0123456789'.split('').map((d) => `<span>${d}</span>`).join('');
    odo.innerHTML = [...value].map((ch, i) => /\d/.test(ch)
      ? `<span class="flap" style="--n:${ch};--i:${i}"><span class="strip">${digits}</span></span>`
      : `<span class="flap-sep">${ch}</span>`).join('');
    const go = () => odo.classList.add('roll');
    on ? setTimeout(go, 350) : go();
  });

  // --- reveal on scroll -----------------------------------------------------------------------
  const blocks = [...document.querySelectorAll('.rv')];
  const show = (el) => {
    el.classList.add('in');
    el.querySelectorAll('[data-count]').forEach(countUp);
  };
  if (on) {
    const io = new IntersectionObserver((entries) => entries.forEach((en) => {
      if (en.isIntersecting) { show(en.target); io.unobserve(en.target); }
    }), { rootMargin: '0px 0px -10% 0px', threshold: 0.01 });
    blocks.forEach((el) => io.observe(el));
  } else {
    blocks.forEach(show);
    root.classList.add('mo-done');
  }
  // numbers outside any .rv block (e.g. the hero) count on load
  document.querySelectorAll('[data-count]').forEach((el) => { if (!el.closest('.rv')) countUp(el); });

  // --- relative times ("12 min ago") ----------------------------------------------------------
  const rel = () => document.querySelectorAll('time[datetime]').forEach((t) => {
    const d = Date.parse(t.getAttribute('datetime'));
    if (!d) return;
    const m = Math.max(1, Math.round((Date.now() - d) / 6e4));
    t.textContent = m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`;
  });
  rel(); setInterval(rel, 60000);

  // --- next scheduled check (every N hours at minute M, UTC) -------------------------------------
  const next = document.getElementById('nextRun');
  if (next) {
    const every = Number(next.dataset.every) || 6, minute = Number(next.dataset.minute) || 0;
    const tick = () => {
      const now = Date.now(), d = new Date(now);
      let t = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), 0, minute);
      while (t <= now) t += every * 3600e3;
      const m = Math.max(1, Math.round((t - now) / 6e4));
      next.textContent = m >= 60 ? `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m` : `${m} min`;
    };
    tick(); setInterval(tick, 30000);
  }

  // --- theme toggle ---------------------------------------------------------------------------
  document.querySelectorAll('[data-theme-toggle]').forEach((b) => b.addEventListener('click', () => {
    const t = root.dataset.theme === 'dark' ? 'light' : 'dark';
    const apply = () => { root.dataset.theme = t; try { localStorage.setItem('theme', t); } catch (e) {} };
    document.startViewTransition && on ? document.startViewTransition(apply) : apply();
  }));

  // --- cursor spotlight on cards --------------------------------------------------------------
  document.addEventListener('pointermove', (ev) => {
    const c = ev.target.closest && ev.target.closest('.card,.cat-card,.step');
    if (!c) return;
    const r = c.getBoundingClientRect();
    c.style.setProperty('--mx', `${ev.clientX - r.left}px`);
    c.style.setProperty('--my', `${ev.clientY - r.top}px`);
  }, { passive: true });

  // --- ⌘K command palette ---------------------------------------------------------------------
  const box = document.getElementById('cmdk');
  if (box) {
    const base = document.body.dataset.base || '';
    const input = document.getElementById('cmdk-q'), list = document.getElementById('cmdk-list');
    let data = null, items = [], sel = 0, lastFocus = null;
    const esc = (v) => String(v).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
    const fav = (d) => `https://www.google.com/s2/favicons?domain=${encodeURIComponent(d)}&sz=64`;
    const load = () => data ? Promise.resolve(data) : fetch(`${base}/search.json`).then((r) => r.json()).then((j) => (data = j));
    const score = (text, words) => {
      text = text.toLowerCase();
      let s = 0;
      for (const w of words) { const i = text.indexOf(w); if (i < 0) return -1; s += i === 0 ? 3 : text[i - 1] === ' ' ? 2 : 1; }
      return s;
    };
    const render = () => {
      if (!data) return;
      const words = input.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      let out = [];
      if (!words.length) {
        out = [{ h: 'Jump to' }, ...data.pages.map((p) => ({ k: 'page', ...p })), { h: 'Categories' }, ...data.cats.slice(0, 6).map((c) => ({ k: 'cat', ...c }))];
      } else {
        const tools = data.tools.map((t) => ({ ...t, k: 'tool', s: Math.max(score(t.n, words) * 3, score(`${t.n} ${t.c} ${t.k || ''} ${t.f} ${t.d}`, words)) }))
          .filter((t) => t.s >= 0).sort((a, b) => b.s - a.s).slice(0, 8);
        const cats = data.cats.map((c) => ({ ...c, k: 'cat', s: score(c.n, words) })).filter((c) => c.s >= 0).slice(0, 3);
        const pages = data.pages.map((p) => ({ ...p, k: 'page', s: score(p.n, words) })).filter((p) => p.s >= 0);
        if (tools.length) out.push({ h: 'Tools' }, ...tools);
        if (cats.length) out.push({ h: 'Categories' }, ...cats);
        if (pages.length) out.push({ h: 'Pages' }, ...pages);
      }
      items = out.filter((o) => !o.h); sel = Math.min(sel, Math.max(0, items.length - 1));
      let n = -1;
      list.innerHTML = out.length ? out.map((o) => {
        if (o.h) return `<li class="cmdk-h mono" role="presentation">${o.h}</li>`;
        n++;
        const ico = o.k === 'tool' ? `<span class="logo sm" data-l="${esc(o.n[0])}"><img src="${fav(o.d)}" alt="" loading="lazy" onerror="this.remove()"></span>`
          : o.k === 'cat' ? `<span class="cat-ico sm cc-${o.cc}">${o.i}</span>` : `<span class="cmdk-arrow">→</span>`;
        const sub = o.k === 'tool' ? `<small>${esc(o.f)}</small>` : o.k === 'cat' ? `<small>${o.count} tools</small>` : '';
        const tag = o.k === 'tool' ? (o.v ? '<span class="status verified">Verified</span>' : `<span class="cmdk-cat mono">${esc(o.c)}</span>`) : '';
        return `<li role="option" id="cmdk-${n}" aria-selected="${n === sel}" data-n="${n}"><a href="${base}${o.u}">${ico}<span class="cmdk-text"><b>${esc(o.n)}</b>${sub}</span>${tag}</a></li>`;
      }).join('') : `<li class="cmdk-empty">No matches. Try “postgres”, “email” or “ai”.</li>`;
      input.setAttribute('aria-activedescendant', items.length ? `cmdk-${sel}` : '');
    };
    const move = (d) => {
      if (!items.length) return;
      sel = (sel + d + items.length) % items.length;
      list.querySelectorAll('[role=option]').forEach((li) => li.setAttribute('aria-selected', String(Number(li.dataset.n) === sel)));
      const cur = list.querySelector(`[data-n="${sel}"]`); cur && cur.scrollIntoView({ block: 'nearest' });
      input.setAttribute('aria-activedescendant', `cmdk-${sel}`);
    };
    const open = () => {
      lastFocus = document.activeElement; box.hidden = false; root.classList.add('cmdk-open');
      requestAnimationFrame(() => box.classList.add('open')); input.value = ''; sel = 0; input.focus();
      load().then(render).catch(() => { list.innerHTML = '<li class="cmdk-empty">Search is unavailable right now.</li>'; });
    };
    const close = () => {
      box.classList.remove('open'); root.classList.remove('cmdk-open');
      setTimeout(() => { box.hidden = true; }, on ? 160 : 0); lastFocus && lastFocus.focus && lastFocus.focus();
    };
    document.querySelectorAll('[data-cmdk]').forEach((b) => b.addEventListener('click', open));
    box.addEventListener('click', (ev) => { if (ev.target.closest('[data-close]')) close(); });
    input.addEventListener('input', () => { sel = 0; render(); });
    list.addEventListener('mousemove', (ev) => { const li = ev.target.closest('[role=option]'); if (li && Number(li.dataset.n) !== sel) { sel = Number(li.dataset.n) - 0; move(0); } });
    document.addEventListener('keydown', (ev) => {
      const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
      if ((ev.key === 'k' && (ev.metaKey || ev.ctrlKey)) || (ev.key === '/' && !typing && box.hidden)) { ev.preventDefault(); box.hidden ? open() : close(); return; }
      if (box.hidden) return;
      if (ev.key === 'Escape') { ev.preventDefault(); close(); }
      else if (ev.key === 'ArrowDown') { ev.preventDefault(); move(1); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); move(-1); }
      else if (ev.key === 'Enter') { const a = list.querySelector(`[data-n="${sel}"] a`); if (a) { ev.preventDefault(); location.href = a.href; } }
      else if (ev.key === 'Tab') { ev.preventDefault(); input.focus(); }
    });
  }

  // --- thin loading bar when leaving the page -------------------------------------------------
  const bar = document.querySelector('.loadbar');
  document.addEventListener('click', (ev) => {
    const a = ev.target.closest('a[href]');
    if (!a || !bar || ev.metaKey || ev.ctrlKey || a.target === '_blank') return;
    const url = new URL(a.href, location.href);
    if (url.origin !== location.origin || (url.pathname === location.pathname && url.hash)) return;
    bar.classList.add('go');
  });
  window.addEventListener('pageshow', () => bar && bar.classList.remove('go'));
})();
