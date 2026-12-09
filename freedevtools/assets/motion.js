/* Motion & Interactive Controls for Free Dev Tools.
   - Restrained architectural reveals (.rv) only when <head> added .mo-on (never with reduced motion).
   - Right-edge vertical scroll progress indicator.
   - Interactive 01-04 Verification Process stage (#process).
   - Directory filtering/sorting, $0 Stack Builder, Quick Compare, TOC highlight, blog filters, ⌘K palette. */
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
    const t0 = performance.now(), dur = 900 + Math.min(to, 300);
    el.textContent = '0';
    const step = (t) => {
      const p = Math.min(1, (t - t0) / dur), eased = 1 - Math.pow(1 - p, 4);
      el.textContent = Math.round(to * eased).toLocaleString('en-US');
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // --- reveal on scroll -----------------------------------------------------------------------
  const blocks = [...document.querySelectorAll('.rv')];
  const show = (el) => {
    el.classList.add('in');
    el.querySelectorAll('[data-count]').forEach(countUp);
  };
  if (on) {
    const io = new IntersectionObserver((entries) => entries.forEach((en) => {
      if (en.isIntersecting) { show(en.target); io.unobserve(en.target); }
    }), { rootMargin: '0px 0px -8% 0px', threshold: 0.01 });
    blocks.forEach((el) => io.observe(el));
  } else {
    blocks.forEach(show);
    root.classList.add('mo-done');
  }
  document.querySelectorAll('[data-count]').forEach((el) => { if (!el.closest('.rv')) countUp(el); });

  // --- relative times ("12 min ago") ----------------------------------------------------------
  const rel = () => document.querySelectorAll('time[datetime]').forEach((t) => {
    const d = Date.parse(t.getAttribute('datetime'));
    if (!d) return;
    const m = Math.max(1, Math.round((Date.now() - d) / 6e4));
    t.textContent = m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`;
  });
  rel(); setInterval(rel, 60000);

  // --- next scheduled check (every N hours at minute M, UTC) ----------------------------------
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

  // --- theme toggle (dark obsidian default, warm stone light) ---------------------------------
  document.querySelectorAll('[data-theme-toggle]').forEach((b) => b.addEventListener('click', () => {
    const t = root.dataset.theme === 'light' ? 'dark' : 'light';
    const apply = () => { root.dataset.theme = t; try { localStorage.setItem('theme', t); } catch (e) {} };
    document.startViewTransition && on ? document.startViewTransition(apply) : apply();
  }));

  // --- right-edge vertical scroll progress bar ------------------------------------------------
  const prog = document.querySelector('.scroll-progress');
  if (prog && !reduce) {
    let raf = 0;
    const updateProg = () => {
      raf = 0;
      const max = document.documentElement.scrollHeight - window.innerHeight;
      const pct = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
      prog.style.transform = `scaleY(${pct})`;
    };
    window.addEventListener('scroll', () => { if (!raf) raf = requestAnimationFrame(updateProg); }, { passive: true });
    window.addEventListener('resize', () => { if (!raf) raf = requestAnimationFrame(updateProg); }, { passive: true });
    updateProg();
  }

  // --- interactive 01-04 verification process (#process) --------------------------------------
  const proc = document.getElementById('process');
  if (proc) {
    const tabs = [...proc.querySelectorAll('[data-proc-tab]')];
    const dots = [...proc.querySelectorAll('[data-proc-dot]')];
    const infos = [...proc.querySelectorAll('[data-proc-info]')];
    const stages = [...proc.querySelectorAll('[data-proc-stage]')];
    const prevBtn = proc.querySelector('[data-proc-prev]');
    const nextBtn = proc.querySelector('[data-proc-next]');
    let idx = 0;

    const activate = (nextIdx) => {
      const total = tabs.length;
      if (!total) return;
      idx = ((nextIdx % total) + total) % total;
      const step = tabs[idx].dataset.procTab;
      tabs.forEach((t, i) => {
        const active = i === idx;
        t.classList.toggle('is-active', active);
        t.setAttribute('aria-selected', String(active));
        t.setAttribute('tabindex', active ? '0' : '-1');
      });
      dots.forEach((d, i) => {
        const active = i === idx;
        d.classList.toggle('is-active', active);
        d.setAttribute('aria-pressed', String(active));
      });
      infos.forEach((p) => { p.hidden = p.dataset.procInfo !== step; });
      stages.forEach((p) => { p.hidden = p.dataset.procStage !== step; });
    };

    tabs.forEach((t, i) => {
      t.addEventListener('click', () => activate(i));
      t.addEventListener('keydown', (ev) => {
        if (ev.key === 'ArrowRight') { ev.preventDefault(); activate(i + 1); tabs[(i + 1) % tabs.length].focus(); }
        else if (ev.key === 'ArrowLeft') { ev.preventDefault(); activate(i - 1); tabs[(i - 1 + tabs.length) % tabs.length].focus(); }
      });
    });
    dots.forEach((d, i) => d.addEventListener('click', () => activate(i)));
    proc.addEventListener('proc:set', (ev) => { if (ev.detail !== idx) activate(ev.detail); });
    if (prevBtn) prevBtn.addEventListener('click', () => activate(idx - 1));
    if (nextBtn) nextBtn.addEventListener('click', () => activate(idx + 1));
  }

  // --- clipboard helper & code block copy -----------------------------------------------------
  const copyText = async (text, btn, doneLabel = 'Copied!') => {
    const orig = btn.textContent;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement('textarea');
        ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
      }
      btn.textContent = doneLabel;
      btn.classList.add('is-copied');
    } catch (e) {
      btn.textContent = 'Failed';
    }
    setTimeout(() => { btn.textContent = orig; btn.classList.remove('is-copied'); }, 1400);
  };

  document.addEventListener('click', (ev) => {
    const btn = ev.target.closest('[data-copy-free]');
    if (!btn) return;
    ev.preventDefault();
    const card = btn.closest('.card');
    const name = btn.dataset.name || card?.dataset.name || '';
    const free = btn.dataset.free || card?.dataset.free || '';
    const url = btn.dataset.url || card?.dataset.url || location.href;
    if (name) copyText(`${name}: ${free} (${url})`, btn, 'Copied ✓');
  });

  document.querySelectorAll('.prose pre').forEach((pre) => {
    if (pre.parentElement?.classList.contains('code-wrap')) return;
    const wrap = document.createElement('div');
    wrap.className = 'code-wrap';
    pre.parentNode.insertBefore(wrap, pre);
    wrap.appendChild(pre);
    if (pre.dataset.lang) {
      const lang = document.createElement('span');
      lang.className = 'code-lang mono';
      lang.textContent = pre.dataset.lang;
      wrap.appendChild(lang);
    }
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'code-copy';
    btn.textContent = 'Copy';
    btn.setAttribute('aria-label', 'Copy code snippet');
    btn.addEventListener('click', () => copyText(pre.textContent || '', btn, 'Copied ✓'));
    wrap.appendChild(btn);
  });

  // --- $0 stack builder (compact collapsible bar) ---------------------------------------------
  const STACK_KEY = 'fdt_stack_v1';
  const loadStack = () => { try { return JSON.parse(localStorage.getItem(STACK_KEY) || '[]'); } catch (e) { return []; } };
  const saveStack = (arr) => { try { localStorage.setItem(STACK_KEY, JSON.stringify(arr)); } catch (e) {} };
  const escHtml = (v) => String(v).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const basePath = () => document.body.dataset.base || '';

  const stackBox = document.getElementById('stack-builder');
  const stackDrawer = document.getElementById('stack-drawer');
  const stackExpand = document.getElementById('stack-expand');
  const stackCount = document.getElementById('stack-count');
  const slotsEl = document.getElementById('stack-slots');
  const sumEl = document.getElementById('stack-summary');
  const copyStackBtn = document.getElementById('stack-copy');
  const clearStackBtn = document.getElementById('stack-clear');
  const presetsEl = document.getElementById('stack-presets');
  let presets = {};
  if (presetsEl) { try { presets = JSON.parse(presetsEl.textContent || '{}'); } catch (e) {} }

  const setStackExpanded = (openDrawer) => {
    if (!stackBox || !stackDrawer || !stackExpand) return;
    stackBox.classList.toggle('is-collapsed', !openDrawer);
    stackDrawer.hidden = !openDrawer;
    stackExpand.setAttribute('aria-expanded', String(openDrawer));
    const lbl = stackExpand.querySelector('span');
    if (lbl) lbl.textContent = openDrawer ? 'Close' : 'Open';
  };

  if (stackExpand) {
    stackExpand.addEventListener('click', () => {
      setStackExpanded(stackDrawer ? stackDrawer.hidden : false);
    });
  }

  const syncStackUI = () => {
    const stack = loadStack();
    const slugs = new Set(stack.map((s) => s.slug));
    document.querySelectorAll('[data-stack-toggle]').forEach((b) => {
      const card = b.closest('.card');
      const slug = b.dataset.slug || card?.dataset.slug;
      const active = slugs.has(slug);
      b.classList.toggle('on', active);
      b.setAttribute('aria-pressed', String(active));
      if (b.classList.contains('c-mini')) b.textContent = active ? 'In stack ✓' : '+ Stack';
      else b.textContent = active ? 'In $0 Stack ✓' : '+ Add to $0 Stack';
    });
    if (stackCount) {
      stackCount.textContent = stack.length
        ? `${stack.length} tool${stack.length === 1 ? '' : 's'} · $0/mo`
        : '0 tools · $0/mo';
    }
    stackBox?.classList.toggle('has-items', stack.length > 0);
    if (!stackBox || !slotsEl || !sumEl) return;
    if (!stack.length) {
      slotsEl.innerHTML = '<span class="stack-empty muted">Pick a preset above or click <b>+ Stack</b> on any tool below to assemble a $0 stack.</span>';
      sumEl.textContent = '0 tools selected · $0/mo';
      if (copyStackBtn) copyStackBtn.hidden = true;
      if (clearStackBtn) clearStackBtn.hidden = true;
      return;
    }
    slotsEl.innerHTML = stack.map((item) => (
      `<span class="stack-pill"><a href="${basePath()}/tool/${escHtml(item.slug)}/"><b>${escHtml(item.name)}</b>` +
      `<small>${escHtml(item.cat)}</small></a>` +
      `<button type="button" class="stack-rm" data-stack-rm="${escHtml(item.slug)}" aria-label="Remove ${escHtml(item.name)}">×</button></span>`
    )).join('');
    const cardReqs = stack.filter((s) => s.card === 'yes').length;
    const cardNote = cardReqs === 0 ? 'All no-card ✓' : `${cardReqs} require${cardReqs === 1 ? 's' : ''} a card`;
    sumEl.textContent = `${stack.length} tool${stack.length === 1 ? '' : 's'} · $0/mo · ${cardNote}`;
    if (copyStackBtn) copyStackBtn.hidden = false;
    if (clearStackBtn) clearStackBtn.hidden = false;
  };

  document.addEventListener('click', (ev) => {
    const toggle = ev.target.closest('[data-stack-toggle]');
    if (toggle) {
      ev.preventDefault();
      const card = toggle.closest('.card');
      const item = {
        slug: toggle.dataset.slug || card?.dataset.slug || '',
        name: toggle.dataset.name || card?.dataset.name || '',
        cat: toggle.dataset.catName || card?.dataset.catName || '',
        free: toggle.dataset.free || card?.dataset.free || '',
        url: toggle.dataset.url || card?.dataset.url || '',
        card: toggle.dataset.card || card?.dataset.card || 'unknown',
      };
      if (!item.slug) return;
      let stack = loadStack();
      const adding = !stack.some((s) => s.slug === item.slug);
      stack = adding ? [...stack, item] : stack.filter((s) => s.slug !== item.slug);
      saveStack(stack);
      document.querySelectorAll('.s-preset').forEach((p) => p.classList.remove('on'));
      if (adding) setStackExpanded(true);
      syncStackUI();
      return;
    }
    const rm = ev.target.closest('[data-stack-rm]');
    if (rm) {
      const slug = rm.dataset.stackRm;
      saveStack(loadStack().filter((s) => s.slug !== slug));
      document.querySelectorAll('.s-preset').forEach((p) => p.classList.remove('on'));
      syncStackUI();
      return;
    }
    const presetBtn = ev.target.closest('[data-preset]');
    if (presetBtn && presets[presetBtn.dataset.preset]) {
      saveStack(presets[presetBtn.dataset.preset]);
      document.querySelectorAll('.s-preset').forEach((p) => p.classList.toggle('on', p === presetBtn));
      setStackExpanded(true);
      syncStackUI();
    }
  });
  if (copyStackBtn) {
    copyStackBtn.addEventListener('click', () => {
      const stack = loadStack();
      if (!stack.length) return;
      const md = '## My $0 Developer Stack\n' + stack.map((s) => `- **${s.name}** (${s.cat}) — ${s.free} (${s.url})`).join('\n');
      copyText(md, copyStackBtn, 'Copied ✓');
    });
  }
  if (clearStackBtn) {
    clearStackBtn.addEventListener('click', () => {
      saveStack([]);
      document.querySelectorAll('.s-preset').forEach((p) => p.classList.remove('on'));
      setStackExpanded(false);
      syncStackUI();
    });
  }
  syncStackUI();

  // --- directory filtering, sorting & scoped category switcher --------------------------------
  const dir = document.querySelector('.dir');
  if (dir) {
    const q = document.getElementById('q'), fc = document.getElementById('f-card'), fv = document.getElementById('f-verified');
    const sortSel = document.getElementById('sort-tools');
    const cards = [...dir.querySelectorAll('.card')], groups = [...dir.querySelectorAll('.group')];
    const count = document.getElementById('count'), none = document.getElementById('none');
    const clearBtn = document.getElementById('clear-filters'), noneReset = document.getElementById('none-reset');
    const scopeLabel = document.getElementById('scope-label');
    const chips = [...dir.querySelectorAll('.f-chip[data-topic]')];
    const links = [...dir.querySelectorAll('.side a')];
    const catPills = [...dir.querySelectorAll('.cat-pills a')];
    const allBtns = [...dir.querySelectorAll('[data-cat-select="all"]')];
    let topic = 'all';
    let activeCat = groups[0]?.id || 'all';

    groups.forEach((g) => {
      [...g.querySelectorAll('.card')].forEach((c, idx) => { c.dataset.order = String(idx); });
    });

    const stateRank = { verified: 0, link_ok: 1, pending: 2, review: 3, dead: 4 };
    const applySort = () => {
      const mode = sortSel?.value || 'recommended';
      groups.forEach((g) => {
        const container = g.querySelector('.cards');
        if (!container) return;
        const list = [...container.children];
        list.sort((a, b) => {
          if (mode === 'name') return (a.dataset.name || '').localeCompare(b.dataset.name || '');
          if (mode === 'verified') {
            const ra = stateRank[a.dataset.state] ?? 5, rb = stateRank[b.dataset.state] ?? 5;
            if (ra !== rb) return ra - rb;
          }
          return Number(a.dataset.order || 0) - Number(b.dataset.order || 0);
        });
        list.forEach((el) => container.appendChild(el));
      });
    };

    const matchTopic = (r, t) => {
      if (t === 'all') return true;
      const cat = r.dataset.cat || '', tags = (r.dataset.tags || '').split(','), s = r.dataset.search || '';
      if (t === 'oss') return tags.includes('open-source') || tags.includes('self-hosted') || s.includes('open-source') || s.includes('open source') || s.includes('self-host');
      if (t === 'ai') return cat === 'ai-apis' || cat === 'ai-infra' || tags.includes('llm') || tags.includes('ai') || tags.includes('vector-db') || tags.includes('gpu');
      if (t === 'hosting') return cat === 'static-hosting' || cat === 'app-hosting' || cat === 'storage-cdn';
      if (t === 'databases') return cat === 'databases' || tags.includes('postgres') || tags.includes('sqlite') || tags.includes('vector-db');
      if (t === 'auth-email') return cat === 'auth' || cat === 'email';
      if (t === 'ops') return cat === 'monitoring' || cat === 'analytics' || cat === 'ci-cd' || cat === 'testing-quality';
      return true;
    };

    const syncCatButtons = (filtering) => {
      const showAll = !filtering && activeCat === 'all';
      links.forEach((a) => {
        const sel = a.dataset.catSelect || '';
        a.classList.toggle('on', !filtering && sel === activeCat);
      });
      catPills.forEach((a) => {
        const sel = a.dataset.catSelect || '';
        a.classList.toggle('on', !filtering && sel === activeCat);
      });
      allBtns.forEach((b) => b.classList.toggle('on', showAll));
    };

    const run = () => {
      const words = (q?.value || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
      const filtering = Boolean(words.length || fc?.checked || fv?.checked || topic !== 'all');
      let n = 0;
      cards.forEach((r) => {
        const ok = words.every((w) => r.dataset.search.includes(w))
          && (!fc?.checked || r.dataset.card === 'no')
          && (!fv?.checked || r.dataset.state === 'verified')
          && matchTopic(r, topic);
        r.hidden = !ok;
        if (ok) n++;
      });

      let shownCount = 0;
      let activeGroupName = '';
      groups.forEach((g, i) => {
        const vis = cards.filter((r) => !r.hidden && g.contains(r)).length;
        const inScope = filtering || activeCat === 'all' || g.id === activeCat;
        g.hidden = !vis || !inScope;
        g.classList.add('in');
        const cEl = g.querySelector('.count'); if (cEl) cEl.textContent = vis;
        if (links[i]) links[i].classList.toggle('off', filtering && !vis);
        if (catPills[i]) catPills[i].classList.toggle('off', filtering && !vis);
        if (!g.hidden) {
          shownCount += vis;
          if (g.id === activeCat) activeGroupName = g.querySelector('.group-head h2')?.textContent || g.id;
        }
      });

      syncCatButtons(filtering);
      if (scopeLabel) {
        if (filtering) {
          scopeLabel.textContent = `Filtered across all ${cards.length} tools`;
        } else if (activeCat === 'all') {
          scopeLabel.innerHTML = `Viewing all <b>${cards.length}</b> tools · <button type="button" class="textlink" data-cat-select="${escHtml(groups[0]?.id || '')}">Focus on one category</button>`;
        } else {
          scopeLabel.innerHTML = `Viewing <b>${escHtml(activeGroupName)}</b> · <button type="button" class="textlink" data-cat-select="all">Show all ${cards.length}</button>`;
        }
      }
      if (count) {
        if (filtering) count.textContent = `${n} of ${cards.length} tools`;
        else if (activeCat === 'all') count.textContent = `${cards.length} tools`;
        else count.textContent = `${shownCount} in ${activeGroupName || 'category'} (${cards.length} total)`;
      }
      if (clearBtn) clearBtn.hidden = !filtering;
      if (none) none.hidden = n > 0;
    };

    const reset = () => {
      if (q) q.value = '';
      if (fc) fc.checked = false;
      if (fv) fv.checked = false;
      topic = 'all';
      chips.forEach((c) => { const onChip = c.dataset.topic === 'all'; c.classList.toggle('on', onChip); c.setAttribute('aria-pressed', String(onChip)); });
      run();
    };

    dir.addEventListener('click', (ev) => {
      const btn = ev.target.closest('[data-cat-select]');
      if (!btn) return;
      ev.preventDefault();
      activeCat = btn.dataset.catSelect || 'all';
      if (q) q.value = '';
      if (fc) fc.checked = false;
      if (fv) fv.checked = false;
      topic = 'all';
      chips.forEach((c) => { const onChip = c.dataset.topic === 'all'; c.classList.toggle('on', onChip); c.setAttribute('aria-pressed', String(onChip)); });
      run();
      if (btn.closest('.cat-pills')) {
        const head = dir.querySelector('.dir-index-head');
        if (head && head.getBoundingClientRect().top < 64) head.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    });

    [q, fc, fv].forEach((x) => x && x.addEventListener('input', run));
    if (sortSel) sortSel.addEventListener('change', applySort);
    chips.forEach((c) => c.addEventListener('click', () => {
      topic = c.dataset.topic || 'all';
      chips.forEach((b) => { const onChip = b === c; b.classList.toggle('on', onChip); b.setAttribute('aria-pressed', String(onChip)); });
      run();
    }));
    if (clearBtn) clearBtn.addEventListener('click', reset);
    if (noneReset) noneReset.addEventListener('click', reset);
    run();
  }

  // --- interactive quick compare (/compare/) -------------------------------------------------
  const qc = document.getElementById('quick-compare');
  if (qc) {
    const qcDataEl = document.getElementById('qc-data');
    const qcCat = document.getElementById('qc-cat');
    const qcA = document.getElementById('qc-a');
    const qcB = document.getElementById('qc-b');
    const qcRes = document.getElementById('qc-result');
    const qcEssay = document.getElementById('qc-essay');
    let qcData = null;
    if (qcDataEl) { try { qcData = JSON.parse(qcDataEl.textContent || '{}'); } catch (e) {} }
    if (qcData && qcCat && qcA && qcB && qcRes) {
      const catMap = new Map((qcData.cats || []).map((c) => [c.slug, c]));
      const stateLabel = { verified: 'Verified', review: 'Under review', dead: 'Unreachable', link_ok: 'Link checked', pending: 'Queued' };
      const cardLabel = { no: 'No credit card', yes: 'Card required', unknown: 'Not stated' };
      const renderQC = () => {
        const cat = catMap.get(qcCat.value);
        if (!cat) return;
        const ta = cat.tools.find((t) => t.slug === qcA.value) || cat.tools[0];
        const tb = cat.tools.find((t) => t.slug === qcB.value) || cat.tools[1] || cat.tools[0];
        const pairSlug = (qcData.pairs || {})[`${ta.slug}|${tb.slug}`];
        if (qcEssay) {
          if (pairSlug && ta.slug !== tb.slug) {
            qcEssay.href = `${basePath()}/compare/${pairSlug}/`;
            qcEssay.hidden = false;
          } else {
            qcEssay.hidden = true;
          }
        }
        const cardHtml = (t) => (
          `<div class="qc-card">` +
          `<div class="qc-card-top"><a href="${basePath()}/tool/${escHtml(t.slug)}/"><strong>${escHtml(t.name)}</strong><span class="mono muted">${escHtml(t.domain)}</span></a>` +
          `<span class="status ${escHtml(t.state)}">${escHtml(stateLabel[t.state] || 'Listed')}</span></div>` +
          `<p class="qc-free">${escHtml(t.free)}</p>` +
          `<div class="qc-meta"><span class="c-card ${t.card === 'no' ? 'is-no' : t.card === 'yes' ? 'is-req' : ''}"><i></i>${escHtml(cardLabel[t.card] || 'Not stated')}</span>` +
          `<a class="c-go" href="${basePath()}/tool/${escHtml(t.slug)}/">Full details →</a></div></div>`
        );
        qcRes.innerHTML = cardHtml(ta) + cardHtml(tb);
      };
      const fillTools = () => {
        const cat = catMap.get(qcCat.value);
        if (!cat) return;
        const opts = (selIdx) => cat.tools.map((t, i) => `<option value="${escHtml(t.slug)}"${i === selIdx ? ' selected' : ''}>${escHtml(t.name)}</option>`).join('');
        qcA.innerHTML = opts(0);
        qcB.innerHTML = opts(Math.min(1, cat.tools.length - 1));
        renderQC();
      };
      qcCat.addEventListener('change', fillTools);
      qcA.addEventListener('change', renderQC);
      qcB.addEventListener('change', renderQC);
      renderQC();
    }
  }

  // --- blog TOC active section highlight ------------------------------------------------------
  const tocLinks = [...document.querySelectorAll('.toc a[href^="#"]')];
  if (tocLinks.length && 'IntersectionObserver' in window) {
    const headings = tocLinks.map((a) => document.getElementById(a.getAttribute('href').slice(1))).filter(Boolean);
    const setActive = (id) => tocLinks.forEach((a) => a.classList.toggle('is-active', a.getAttribute('href') === '#' + id));
    if (headings[0]) setActive(headings[0].id);
    const tio = new IntersectionObserver((es) => {
      const visible = es.filter((en) => en.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (visible[0]) setActive(visible[0].target.id);
    }, { rootMargin: '-18% 0px -70% 0px' });
    headings.forEach((h) => tio.observe(h));
  }

  // --- blog filter tabs -----------------------------------------------------------------------
  const blogTabs = [...document.querySelectorAll('[data-blog-filter]')];
  if (blogTabs.length) {
    const blogCards = [...document.querySelectorAll('[data-blog-kind]')];
    blogTabs.forEach((tab) => tab.addEventListener('click', () => {
      const f = tab.dataset.blogFilter;
      blogTabs.forEach((t) => { const act = t === tab; t.classList.toggle('on', act); t.setAttribute('aria-pressed', String(act)); });
      blogCards.forEach((c) => { c.hidden = f !== 'all' && c.dataset.blogKind !== f; });
    }));
  }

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
        out = [
          { h: 'Jump to' }, ...data.pages.map((p) => ({ k: 'page', ...p })),
          ...(data.posts && data.posts.length ? [{ h: 'Writing' }, ...data.posts.slice(0, 3).map((p) => ({ k: 'post', ...p }))] : []),
          { h: 'Categories' }, ...data.cats.slice(0, 6).map((c) => ({ k: 'cat', ...c })),
        ];
      } else {
        const tools = data.tools.map((t) => {
          const cardHint = t.card === 'no' ? 'no card no credit card' : t.card === 'yes' ? 'card required' : '';
          return { ...t, k: 'tool', s: Math.max(score(t.n, words) * 3, score(`${t.n} ${t.c} ${t.k || ''} ${t.f} ${t.d} ${cardHint}`, words)) };
        }).filter((t) => t.s >= 0).sort((a, b) => b.s - a.s).slice(0, 8);
        const compares = (data.compares || []).map((c) => ({ ...c, k: 'compare', s: score(`${c.n} ${c.d || ''}`, words) }))
          .filter((c) => c.s >= 0).sort((a, b) => b.s - a.s).slice(0, 4);
        const posts = (data.posts || []).map((p) => ({ ...p, k: 'post', s: score(`${p.n} ${p.d || ''} ${p.k || ''}`, words) }))
          .filter((p) => p.s >= 0).sort((a, b) => b.s - a.s).slice(0, 4);
        const cats = data.cats.map((c) => ({ ...c, k: 'cat', s: score(c.n, words) })).filter((c) => c.s >= 0).slice(0, 3);
        const pages = data.pages.map((p) => ({ ...p, k: 'page', s: score(p.n, words) })).filter((p) => p.s >= 0);
        if (tools.length) out.push({ h: 'Tools' }, ...tools);
        if (compares.length) out.push({ h: 'Comparisons' }, ...compares);
        if (posts.length) out.push({ h: 'Writing' }, ...posts);
        if (cats.length) out.push({ h: 'Categories' }, ...cats);
        if (pages.length) out.push({ h: 'Pages' }, ...pages);
      }
      items = out.filter((o) => !o.h); sel = Math.min(sel, Math.max(0, items.length - 1));
      let n = -1;
      list.innerHTML = out.length ? out.map((o) => {
        if (o.h) return `<li class="cmdk-h mono" role="presentation">${o.h}</li>`;
        n++;
        const ico = o.k === 'tool' ? `<span class="logo sm" data-l="${esc(o.n[0])}"><img src="${fav(o.d)}" alt="" loading="lazy" onerror="this.remove()"></span>`
          : o.k === 'cat' ? `<span class="cmdk-badge mono">§</span>`
          : o.k === 'compare' ? `<span class="cmdk-badge mono">VS</span>`
          : o.k === 'post' ? `<span class="cmdk-badge mono">01</span>`
          : `<span class="cmdk-arrow">→</span>`;
        const sub = o.k === 'tool' ? `<small>${esc(o.f)}</small>`
          : o.k === 'cat' ? `<small>${o.count} tools</small>`
          : o.d ? `<small>${esc(o.d)}</small>` : '';
        const tag = o.k === 'tool'
          ? (o.v ? '<span class="status verified">Verified</span>' : (o.card === 'no' ? '<span class="cmdk-cat mono">No card</span>' : `<span class="cmdk-cat mono">${esc(o.c)}</span>`))
          : o.k === 'post' ? `<span class="cmdk-cat mono">${esc(o.kind === 'weekly' ? 'Report' : o.kind || 'Guide')}</span>`
          : o.k === 'compare' ? `<span class="cmdk-cat mono">Compare</span>` : '';
        return `<li role="option" id="cmdk-${n}" aria-selected="${n === sel}" data-n="${n}"><a href="${base}${o.u}">${ico}<span class="cmdk-text"><b>${esc(o.n)}</b>${sub}</span>${tag}</a></li>`;
      }).join('') : `<li class="cmdk-empty">No matches. Try “postgres”, “no card” or “ai”.</li>`;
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
      box.classList.add('open'); input.value = ''; sel = 0; input.focus();
      load().then(render).catch(() => { list.innerHTML = '<li class="cmdk-empty">Search is unavailable right now.</li>'; });
    };
    const close = () => {
      box.classList.remove('open'); root.classList.remove('cmdk-open');
      box.hidden = true; lastFocus && lastFocus.focus && lastFocus.focus();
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


  // --- Atlas-style scroll engine ---------------------------------------------------------------
  // One rAF loop reads the real scroll position and drives every scroll-linked effect:
  //   [data-px]      horizontal drift as the element crosses the viewport (value = % of width)
  //   [data-zoom]    scales up as its block scrolls away
  //   [data-scatter] letters start scattered and assemble as the heading reaches the middle
  //   [data-pin]     a tall track with a sticky stage; publishes --p (0..1) and the active step
  // Plus inertial wheel scrolling on desktop. Nothing runs with reduced motion.
  (() => {
    if (!on) return;
    const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
    const ease = (t) => 1 - Math.pow(1 - t, 3);
    const wide = matchMedia('(min-width: 1000px) and (min-height: 640px)');

    // split headings into letters, words kept together so lines still wrap naturally
    const scatters = [...document.querySelectorAll('[data-scatter]')].map((el) => {
      const words = el.textContent.trim().split(/\s+/);
      el.setAttribute('aria-label', el.textContent.trim());
      el.innerHTML = words.map((w) => `<span class="sc-w" aria-hidden="true">${[...w].map((c) => `<span class="sc-l">${c.replace(/[&<>]/g, (x) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[x]))}</span>`).join('')}</span>`).join(' ');
      const letters = [...el.querySelectorAll('.sc-l')].map((l, i) => {
        const r = Math.sin(i * 12.9898) * 43758.5453, f = r - Math.floor(r);           // stable pseudo-random
        const g = Math.sin(i * 78.233) * 12345.678, h = g - Math.floor(g);
        return { l, dx: (f - .5) * 2, dy: (h - .5) * 2, rot: (f - h) * 50, delay: f * .35 };
      });
      return { el, letters };
    });
    const drifts = [...document.querySelectorAll('[data-px]')].map((el) => ({ el, v: Number(el.dataset.px) || 0 }));
    const zooms = [...document.querySelectorAll('[data-zoom]')];
    const pins = [...document.querySelectorAll('[data-pin]')].map((el) => ({
      el, steps: Number(el.dataset.steps) || 1, step: -1,
      layers: [...el.querySelectorAll('.xl')], words: [...el.querySelectorAll('.giant-word')],
      num: el.querySelector('[data-pin-num]'),
    }));

    // clicking a process tab while pinned scrolls to that step instead of jumping
    pins.forEach((pn) => pn.el.querySelectorAll('[data-proc-tab],[data-proc-dot]').forEach((b, i) => b.addEventListener('click', () => {
      if (!wide.matches) return;
      const k = b.hasAttribute('data-proc-dot') ? Number(b.dataset.procDot) : i;
      const top = pn.el.getBoundingClientRect().top + scrollY;
      scrollToY(top + ((k + .5) / pn.steps) * (pn.el.offsetHeight - innerHeight));
    })));

    // inertial wheel scrolling (fine pointers only; trackpads and touch keep native feel)
    let target = scrollY, cur = scrollY, gliding = false;
    const maxY = () => document.documentElement.scrollHeight - innerHeight;
    const scrollToY = (y) => { if (!gliding) { cur = scrollY; } target = clamp(y, 0, maxY()); gliding = true; };
    const scrollable = (n) => {
      for (; n && n !== document.body; n = n.parentElement) {
        const o = getComputedStyle(n).overflowY;
        if ((o === 'auto' || o === 'scroll') && n.scrollHeight > n.clientHeight) return true;
      }
      return false;
    };
    if (matchMedia('(pointer: fine)').matches) {
      addEventListener('wheel', (ev) => {
        if (ev.ctrlKey || root.classList.contains('cmdk-open') || scrollable(ev.target)) return;
        const coarse = Math.abs(ev.deltaY) >= 50 || ev.deltaMode !== 0;               // mouse wheel, not trackpad
        if (!coarse) { gliding = false; return; }
        ev.preventDefault();
        if (!gliding) { cur = target = scrollY; }
        target = clamp(target + ev.deltaY * (ev.deltaMode === 1 ? 36 : 1), 0, maxY());
        gliding = true;
      }, { passive: false });
      addEventListener('keydown', () => { gliding = false; });
      addEventListener('pointerdown', () => { gliding = false; });
    }

    let vw = innerWidth, vh = innerHeight;
    addEventListener('resize', () => { vw = innerWidth; vh = innerHeight; });

    const frame = () => {
      if (gliding) {
        cur += (target - cur) * .12;
        if (Math.abs(target - cur) < .5) { cur = target; gliding = false; }
        window.scrollTo({ top: cur, behavior: 'instant' });
      }
      for (const d of drifts) {
        const r = d.el.getBoundingClientRect();
        if (r.bottom < -200 || r.top > vh + 200) continue;
        const p = clamp(1 - (r.top + r.height / 2) / vh, -1, 2);                     // 0 at bottom edge, 1 at top
        d.el.style.transform = `translate3d(${(p - .35) * d.v * (vw < 760 ? .3 : 1)}vw,0,0)`;
      }
      for (const z of zooms) {
        const host = z.parentElement.getBoundingClientRect();
        const p = clamp(-host.top / Math.max(1, host.height));
        z.style.transform = `scale(${1 + p * .35})`;
        z.style.opacity = String(1 - p * .7);
      }
      for (const sc of scatters) {
        const r = sc.el.getBoundingClientRect();
        if (r.bottom < -100 || r.top > vh + 100) continue;
        const raw = clamp((vh - r.top) / (vh * .7));                                  // 0 entering, 1 near the middle
        for (const L of sc.letters) {
          const t = ease(clamp((raw - L.delay * .6) / (1 - L.delay * .6)));
          const k = 1 - t;
          L.l.style.transform = k > .001 ? `translate3d(${L.dx * k * vw * .22}px,${L.dy * k * vh * .35}px,0) rotate(${L.rot * k}deg)` : '';
          L.l.style.opacity = String(.08 + .92 * t);
        }
      }
      for (const pn of pins) {
        if (!wide.matches) continue;
        const r = pn.el.getBoundingClientRect();
        if (r.bottom < 0 || r.top > vh) continue;
        const p = clamp(-r.top / Math.max(1, r.height - vh));
        pn.el.style.setProperty('--p', p.toFixed(4));
        const spread = ease(clamp(p * 1.6));                                          // plates come apart early
        pn.layers.forEach((g) => {
          const i = Number(g.dataset.i);
          g.style.transform = `translate3d(0,${(i - 1.5) * -46 * spread}px,0)`;
        });
        const step = Math.min(pn.steps - 1, Math.floor(p * pn.steps));
        if (step !== pn.step) {
          pn.step = step;
          pn.layers.forEach((g) => g.classList.toggle('on', Number(g.dataset.i) === step));
          pn.words.forEach((w, i) => w.classList.toggle('on', i === step));
          if (pn.num) pn.num.textContent = String(step + 1).padStart(2, '0');
          pn.el.dispatchEvent(new CustomEvent('proc:set', { detail: step }));
        }
      }
      requestAnimationFrame(frame);
    };
    root.classList.add('sc-on');
    requestAnimationFrame(frame);
  })();

  // --- wireframe globe: one point per tracked tool, turns slowly, faster while scrolling -------
  (() => {
    const cv = document.querySelector('.hero-globe');
    if (!cv || !cv.getContext) return;
    const ctx = cv.getContext('2d');
    const n = Number(cv.dataset.points) || 180;
    const pts = Array.from({ length: n }, (_, i) => {                                 // Fibonacci sphere
      const y = 1 - (i / (n - 1)) * 2, rad = Math.sqrt(1 - y * y), th = i * 2.399963;
      return [Math.cos(th) * rad, y, Math.sin(th) * rad];
    });
    let rot = 0, last = scrollY, speed = 0, w = 0, h = 0, dpr = 1, mx = 0, my = 0;
    const size = () => { dpr = Math.min(2, devicePixelRatio || 1); w = cv.clientWidth; h = cv.clientHeight; cv.width = w * dpr; cv.height = h * dpr; };
    size(); addEventListener('resize', size);
    addEventListener('pointermove', (ev) => { mx = ev.clientX / innerWidth - .5; my = ev.clientY / innerHeight - .5; }, { passive: true });
    const ink = () => getComputedStyle(document.documentElement).getPropertyValue('--ink').trim() || '#f2efe4';
    const sig = () => getComputedStyle(document.documentElement).getPropertyValue('--signal').trim() || '#4ade80';
    let col = ink(), green = sig();
    new MutationObserver(() => { col = ink(); green = sig(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    const draw = () => {
      const r = cv.getBoundingClientRect();
      if (r.bottom > 0 && r.top < innerHeight) {
        speed += (Math.abs(scrollY - last) * .00035 - speed) * .1; last = scrollY;
        rot += on ? .0018 + speed : 0;
        const tilt = -.35 + my * .25, yaw = rot + mx * .4;
        const R = Math.min(w, h) * .42, cx = w / 2, cy = h / 2;
        const proj = ([x, y, z]) => {
          const c = Math.cos(yaw), s = Math.sin(yaw); let X = x * c + z * s, Z = -x * s + z * c;
          const ct = Math.cos(tilt), st = Math.sin(tilt); const Y = y * ct - Z * st; Z = y * st + Z * ct;
          return [cx + X * R, cy + Y * R, Z];
        };
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
        ctx.lineWidth = 1; ctx.strokeStyle = col;
        for (let k = -4; k <= 4; k++) {                                                // latitude rings
          const y = k / 5, rr = Math.sqrt(1 - y * y); ctx.beginPath();
          for (let a = 0; a <= 64; a++) { const t = a / 64 * Math.PI * 2; const [px, py, pz] = proj([Math.cos(t) * rr, y, Math.sin(t) * rr]); ctx.globalAlpha = pz > 0 ? .22 : .07; a ? ctx.lineTo(px, py) : ctx.moveTo(px, py); }
          ctx.stroke();
        }
        for (let m = 0; m < 12; m++) {                                                 // meridians
          const ph = m / 12 * Math.PI; ctx.beginPath();
          for (let a = 0; a <= 64; a++) { const t = a / 64 * Math.PI * 2; const [px, py] = proj([Math.cos(t) * Math.cos(ph), Math.sin(t), Math.cos(t) * Math.sin(ph)]); a ? ctx.lineTo(px, py) : ctx.moveTo(px, py); }
          ctx.globalAlpha = .1; ctx.stroke();
        }
        pts.forEach((p, i) => {
          const [px, py, pz] = proj(p); if (pz < -.15) return;
          ctx.globalAlpha = .35 + pz * .6; ctx.fillStyle = i % 9 === 0 ? green : col;
          ctx.fillRect(px - 1.5, py - 1.5, 3, 3);
        });
        ctx.globalAlpha = 1;
      }
      if (on) requestAnimationFrame(draw);
    };
    requestAnimationFrame(draw);
  })();

  // --- rolling-text hover on nav links and buttons -------------------------------------------
  document.querySelectorAll('.links a, .cta-btn').forEach((a) => {
    const t = [...a.childNodes].find((n) => n.nodeType === 3 && n.textContent.trim());
    if (!t) return;
    const label = t.textContent.trim(), wrap = document.createElement('span');
    const safe = label.replace(/[&<>"]/g, (x) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[x]));
    wrap.className = 'roll';
    wrap.innerHTML = `<span data-t="${safe}">${safe}</span>`;
    t.replaceWith(wrap);
  });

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

/* Deztopia-style scroll reveals & subtle showreel scroll scale */
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const targets = [
    ...document.querySelectorAll('.dz-statement, .dz-intro-acts, .dz-facts, .dz-card, .dz-disp, .dz-sec-h, .dz-track-left, .dz-track-media, .dz-logo-cell, .dz-foot-wordmark, .dz-foot-block, .answer, .panel, .grave, .feed li, .ow-card, .qc-card, .dz-verdict-band, .dz-spec-strip, .dz-curtain')
  ];
  targets.forEach((el, i) => {
    if (!el.classList.contains('dz-curtain')) el.classList.add('dz-rv');
    if (el.classList.contains('dz-card') || el.classList.contains('dz-disp')) {
      el.style.setProperty('--d', `${(i % 3) * 0.08}s`);
    }
  });
  if (!reduce && 'IntersectionObserver' in window) {
    const io = new IntersectionObserver((es) => es.forEach((en) => {
      if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); }
    }), { rootMargin: '0px 0px -6% 0px', threshold: 0.04 });
    targets.forEach((el) => io.observe(el));
  } else {
    targets.forEach((el) => el.classList.add('in'));
  }

  // Rolling text hover on nav links
  if (!reduce) {
    document.querySelectorAll('.links a').forEach((a) => {
      const txt = a.textContent.trim();
      if (!txt || a.querySelector('.roll')) return;
      const safe = txt.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
      a.innerHTML = `<span class="roll"><span data-t="${safe}">${safe}</span></span>`;
    });
  }

  const reel = document.querySelector('.dz-showreel');
  if (reel && !reduce) {
    let raf = 0;
    const onScroll = () => {
      raf = 0;
      const r = reel.getBoundingClientRect();
      const p = Math.max(0, Math.min(1, (innerHeight - r.top) / (innerHeight + r.height)));
      reel.style.transform = `scale(${(0.97 + p * 0.05).toFixed(4)})`;
    };
    addEventListener('scroll', () => { if (!raf) raf = requestAnimationFrame(onScroll); }, { passive: true });
    onScroll();
  }

  // Interactive "What we track" 18-tab showcase & collapsible full directory
  const trackDataEl = document.getElementById('track-data');
  const trackTabs = [...document.querySelectorAll('[data-track-tab]')];
  if (trackDataEl && trackTabs.length) {
    let trackData = {};
    try { trackData = JSON.parse(trackDataEl.textContent || '{}'); } catch (e) {}
    const mediaEl = document.getElementById('dz-track-media');
    const dekEl = document.getElementById('dz-track-dek');
    const topEl = document.getElementById('dz-track-top');
    const linkEl = document.getElementById('dz-track-link');
    const esc = (v) => String(v).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
    const activateTab = (slug) => {
      const info = trackData[slug];
      if (!info) return;
      trackTabs.forEach((b) => b.classList.toggle('on', b.dataset.trackTab === slug));
      if (mediaEl) mediaEl.innerHTML = (info.tools || []).map((t) => `<span class="dz-track-chip">${t.logo || ''}<span>${esc(t.name)}</span></span>`).join('');
      if (dekEl) dekEl.textContent = info.desc || '';
      if (topEl) topEl.innerHTML = (info.tools || []).map((t) => `<a href="${esc(t.href)}">${esc(t.name)}</a>`).join('');
      if (linkEl) { linkEl.href = info.href; linkEl.textContent = `— View ${info.name} (${info.count})`; }
    };
    trackTabs.forEach((b) => {
      b.addEventListener('click', () => activateTab(b.dataset.trackTab));
      b.addEventListener('mouseenter', () => activateTab(b.dataset.trackTab));
    });
  }

  const toolsSec = document.getElementById('tools');
  document.querySelectorAll('[data-open-dir]').forEach((btn) => btn.addEventListener('click', () => {
    if (!toolsSec) return;
    toolsSec.hidden = false;
    toolsSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }));
  document.querySelectorAll('[data-close-dir]').forEach((btn) => btn.addEventListener('click', () => {
    if (!toolsSec) return;
    toolsSec.hidden = true;
    document.getElementById('what-we-track')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }));
})();

/* Interaction layer: spotlights, 3D tilt, scroll-linked words, footer letters, tab swaps */
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fine = matchMedia('(pointer: fine)').matches;

  // pointer-following spotlight (showreel + card media)
  if (fine) {
    document.querySelectorAll('.dz-showreel, .dz-media, .pg-hero-in, .oc').forEach((el) => {
      el.addEventListener('pointermove', (ev) => {
        const r = el.getBoundingClientRect();
        el.style.setProperty('--mx', `${ev.clientX - r.left}px`);
        el.style.setProperty('--my', `${ev.clientY - r.top}px`);
      });
    });
  }

  // 3D tilt + glare on showreel cards (keeps each card's resting offset)
  if (fine && !reduce && innerWidth > 1060) {
    const base = { 'dz-reel-c0': 12, 'dz-reel-c1': -16, 'dz-reel-c2': 8 };
    document.querySelectorAll('.dz-reel-card').forEach((c) => {
      const y0 = base[[...c.classList].find((k) => k in base)] || 0;
      c.addEventListener('pointermove', (ev) => {
        const r = c.getBoundingClientRect();
        const x = (ev.clientX - r.left) / r.width, y = (ev.clientY - r.top) / r.height;
        c.style.transition = 'transform .12s ease-out, box-shadow .5s';
        c.style.transform = `translateY(${y0 - 8}px) rotateX(${((0.5 - y) * 10).toFixed(2)}deg) rotateY(${((x - 0.5) * 12).toFixed(2)}deg)`;
        c.style.setProperty('--gx', `${(x * 100).toFixed(1)}%`);
        c.style.setProperty('--gy', `${(y * 100).toFixed(1)}%`);
      });
      c.addEventListener('pointerleave', () => { c.style.transition = ''; c.style.transform = ''; });
    });
  }

  // header stack cards: tilt toward the pointer, glare follows
  if (fine && !reduce) {
    document.querySelectorAll('.pg-float').forEach((c) => {
      c.addEventListener('pointermove', (ev) => {
        const r = c.getBoundingClientRect();
        const x = (ev.clientX - r.left) / r.width, y = (ev.clientY - r.top) / r.height;
        c.style.transform = `var(--tf) perspective(800px) rotateX(${((0.5 - y) * 12).toFixed(2)}deg) rotateY(${((x - 0.5) * 14).toFixed(2)}deg) translateZ(20px)`;
        c.style.setProperty('--gx', `${(x * 100).toFixed(1)}%`);
        c.style.setProperty('--gy', `${(y * 100).toFixed(1)}%`);
      });
      c.addEventListener('pointerleave', () => { c.style.transform = ''; });
    });
  }

  // seamless marquee: duplicate the run so -50% lands on an identical frame
  document.querySelectorAll('[data-marquee] .dz-marquee-track').forEach((t) => {
    const span = t.querySelector('span');
    if (span && t.children.length === 1) t.appendChild(span.cloneNode(true));
  });

  // statement fills in word by word as it scrolls through the viewport
  const st = document.querySelector('[data-words]');
  if (st && !reduce) {
    const words = st.textContent.trim().split(/\s+/);
    st.setAttribute('aria-label', st.textContent.trim());
    st.innerHTML = words.map((w) => `<span class="w" aria-hidden="true">${w.replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]))}</span>`).join(' ');
    const ws = [...st.querySelectorAll('.w')];
    let raf = 0;
    const paint = () => {
      raf = 0;
      const r = st.getBoundingClientRect();
      const p = Math.max(0, Math.min(1, (innerHeight * 0.85 - r.top) / (innerHeight * 0.5)));
      ws.forEach((w, i) => {
        const k = Math.max(0, Math.min(1, p * ws.length - i));
        w.style.setProperty('--o', (0.18 + 0.82 * k).toFixed(3));
      });
    };
    addEventListener('scroll', () => { if (!raf) raf = requestAnimationFrame(paint); }, { passive: true });
    paint();
  }

  // footer wordmark letters
  document.querySelectorAll('[data-letters]').forEach((el) => {
    const txt = el.textContent;
    el.setAttribute('aria-label', txt);
    el.innerHTML = [...txt].map((ch, i) => `<span class="l" style="--i:${i}" aria-hidden="true">${ch}</span>`).join('');
  });

  // "What we track": stagger the chips whenever the tab content swaps
  const media = document.getElementById('dz-track-media');
  if (media && !reduce) {
    new MutationObserver(() => {
      media.classList.remove('swap'); void media.offsetWidth; media.classList.add('swap');
    }).observe(media, { childList: true });
  }

  // "Explore" buttons glide to the directory
  document.querySelectorAll('[data-open-dir]').forEach((b) => b.addEventListener('click', () => {
    document.getElementById('tools')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }));
})();

// Blog post: floating section pill (prev / current section / next, with a section menu)
(() => {
  const pill = document.querySelector('[data-pill]');
  if (!pill) return;
  const links = [...pill.querySelectorAll('.tp-menu a')];
  const heads = links.map((a) => document.getElementById(a.getAttribute('href').slice(1))).filter(Boolean);
  const label = pill.querySelector('[data-pill-label]');
  const menu = pill.querySelector('.tp-menu');
  const toggle = pill.querySelector('[data-pill-toggle]');
  const bar = pill.querySelector('.tp-progress');
  const article = document.querySelector('.post-body');
  const smooth = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
  let cur = -1;
  const setCur = (i) => {
    if (i === cur) return;
    cur = i;
    label.textContent = i < 0 ? 'Introduction' : (links[i].lastChild?.textContent || links[i].textContent).trim();
    links.forEach((a, k) => a.classList.toggle('is-active', k === i));
    label.animate?.([{ opacity: 0, transform: 'translateY(6px)' }, { opacity: 1, transform: 'none' }], { duration: 260, easing: 'ease-out' });
  };
  const go = (i) => {
    if (i < 0) { article.scrollIntoView({ behavior: smooth, block: 'start' }); return; }
    heads[Math.min(i, heads.length - 1)]?.scrollIntoView({ behavior: smooth, block: 'start' });
  };
  const onScroll = () => {
    const y = innerHeight * 0.35;
    let i = -1;
    heads.forEach((h, k) => { if (h.getBoundingClientRect().top < y) i = k; });
    setCur(i);
    const r = article.getBoundingClientRect();
    const p = Math.min(1, Math.max(0, (innerHeight * 0.5 - r.top) / r.height));
    bar.style.transform = `scaleX(${p})`;
    pill.classList.toggle('is-shown', r.top < innerHeight * 0.6 && r.bottom > innerHeight * 0.4);
  };
  addEventListener('scroll', onScroll, { passive: true });
  onScroll();
  pill.querySelector('[data-pill-prev]').addEventListener('click', () => go(cur - 1));
  pill.querySelector('[data-pill-next]').addEventListener('click', () => go(cur + 1));
  const close = () => { menu.hidden = true; toggle.setAttribute('aria-expanded', 'false'); };
  toggle.addEventListener('click', () => { const open = menu.hidden; menu.hidden = !open; toggle.setAttribute('aria-expanded', String(open)); });
  links.forEach((a) => a.addEventListener('click', close));
  document.addEventListener('click', (ev) => { if (!pill.contains(ev.target)) close(); });
  document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') close(); });
})();

// Home showreel console: rows arrive on view, then a cursor walks the rows
(() => {
  const vr = document.querySelector('[data-vr]');
  if (!vr) return;
  const rows = [...vr.querySelectorAll('.vr-row')];
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let k = 0, timer = 0;
  const step = () => { rows.forEach((r, i) => r.classList.toggle('is-cur', i === k)); k = (k + 1) % rows.length; };
  const io = new IntersectionObserver(([en]) => {
    if (en.isIntersecting) {
      vr.classList.add('is-in');
      if (!reduce && !timer && rows.length) { step(); timer = setInterval(step, 1800); }
    } else if (timer) { clearInterval(timer); timer = 0; }
  }, { threshold: 0.25 });
  io.observe(vr);
})();

// Directory hero tiles pick a category in the list below
(() => {
  document.querySelectorAll('[data-cat-pick]').forEach((t) => t.addEventListener('click', (ev) => {
    const target = document.querySelector(`.dir [data-cat-select="${t.dataset.catPick}"]`);
    if (!target) return;
    ev.preventDefault();
    target.click();
    document.getElementById('tools')?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
  }));
})();

// Home: logo band reveal, and count-up on the showreel's key figures
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const band = document.querySelector('.dz-brands');
  if (band) {
    if (reduce || !('IntersectionObserver' in window)) band.classList.add('is-in');
    else new IntersectionObserver(([en], o) => { if (en.isIntersecting) { band.classList.add('is-in'); o.disconnect(); } }, { threshold: 0.2 }).observe(band);
  }
  const figs = [...document.querySelectorAll('.rc-fig > span')];
  if (!figs.length || reduce || !('IntersectionObserver' in window)) return;
  figs.forEach((el) => {
    const m = el.textContent.match(/^([\d,.]+)(.*)$/);
    if (!m) return;
    const target = parseFloat(m[1].replace(/,/g, '')), comma = m[1].includes(','), tail = m[2];
    const fmt = (v) => (comma ? Math.round(v).toLocaleString('en-US') : String(Math.round(v))) + tail;
    el.textContent = fmt(0);
    new IntersectionObserver(([en], o) => {
      if (!en.isIntersecting) return;
      o.disconnect();
      const t0 = performance.now(), dur = 1400;
      const tick = (t) => {
        const p = Math.min(1, (t - t0) / dur), eased = 1 - Math.pow(1 - p, 4);
        el.textContent = fmt(target * eased);
        if (p < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }, { threshold: 0.15 }).observe(el);
  });
})();
