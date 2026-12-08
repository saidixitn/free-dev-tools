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

  // --- next scheduled check (cron: 23 0,6,12,18 * * *) ----------------------------------------
  const next = document.getElementById('nextRun');
  if (next) {
    const tick = () => {
      const now = new Date();
      let best = null;
      for (let day = 0; day < 2; day++) for (const h of [0, 6, 12, 18]) {
        const t = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + day, h, 23);
        if (t > now && (best === null || t < best)) best = t;
      }
      const m = Math.round((best - now) / 6e4);
      next.textContent = m >= 60 ? `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m` : `${m} min`;
    };
    tick(); setInterval(tick, 30000);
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
