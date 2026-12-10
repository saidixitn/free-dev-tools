/* freedevtools: theme, menus, search, directory filters, $0 stack, quick compare, table of contents. No dependencies. */
(function () {
  'use strict';
  var d = document, root = d.documentElement, base = d.body.dataset.base || '';
  var $ = function (s, el) { return (el || d).querySelector(s); };
  var $$ = function (s, el) { return Array.prototype.slice.call((el || d).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var store = {
    get: function (k, f) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : f; } catch (e) { return f; } },
    set: function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode */ } }
  };
  function toast(msg) {
    var t = d.createElement('div'); t.className = 'toast'; t.setAttribute('role', 'status'); t.textContent = msg;
    d.body.appendChild(t); setTimeout(function () { t.remove(); }, 1800);
  }
  function copy(text, msg) {
    (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(function () { toast(msg || 'Copied'); }, function () { toast('Copy failed'); });
  }

  /* theme */
  $$('[data-theme-toggle]').forEach(function (b) {
    b.addEventListener('click', function () {
      var next = root.dataset.theme === 'dark' ? 'light' : 'dark';
      root.dataset.theme = next; try { localStorage.setItem('theme', next); } catch (e) { /* ignore */ }
    });
  });

  /* mega menu */
  var megaBtn = $('[data-mega]'), mega = $('#mega');
  function setMega(open) { if (!megaBtn) return; megaBtn.setAttribute('aria-expanded', open); mega.hidden = !open; }
  if (megaBtn) {
    megaBtn.addEventListener('click', function (ev) { ev.stopPropagation(); setMega(mega.hidden); });
    d.addEventListener('click', function (ev) { if (!mega.hidden && !mega.contains(ev.target)) setMega(false); });
  }

  /* mobile sheet */
  var menuBtn = $('[data-menu]'), sheet = $('#sheet');
  function setMenu(open) {
    if (!menuBtn) return;
    menuBtn.setAttribute('aria-expanded', open); menuBtn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
    sheet.hidden = !open; d.body.classList.toggle('menu-open', open);
  }
  if (menuBtn) menuBtn.addEventListener('click', function () { setMenu(sheet.hidden); });
  matchMedia('(min-width: 901px)').addEventListener('change', function (m) { if (m.matches) setMenu(false); });

  /* search dialog */
  var cmdk = $('#cmdk'), q = $('#cmdk-q'), list = $('#cmdk-list'), data = null, sel = 0, items = [], lastFocus = null;
  function load() {
    if (data) return Promise.resolve(data);
    return fetch(base + '/search.json').then(function (r) { return r.json(); }).then(function (j) { data = j; return j; });
  }
  function score(text, terms) {
    var s = 0; text = text.toLowerCase();
    for (var i = 0; i < terms.length; i++) { var p = text.indexOf(terms[i]); if (p < 0) return -1; s += p === 0 ? 3 : 1; }
    return s;
  }
  function render() {
    var raw = q.value.trim().toLowerCase(), terms = raw.split(/\s+/).filter(Boolean), out = [];
    var nocard = /no ?(credit )?card/.test(raw); if (nocard) terms = terms.filter(function (t) { return !/^(no|card|credit)$/.test(t); });
    function add(label, rows) { if (rows.length) out.push({ h: label }); out.push.apply(out, rows); }
    if (!data) { list.innerHTML = '<li class="cmdk-h">Loading…</li>'; return; }
    var tools = data.tools.map(function (t) {
      if (nocard && t.card !== 'no') return null;
      var s = terms.length ? score(t.n + ' ' + t.d + ' ' + t.c + ' ' + t.k + ' ' + t.f, terms) : 0;
      if (s < 0) return null; if (terms.length && t.n.toLowerCase().indexOf(terms[0]) === 0) s += 10;
      return { s: s, u: t.u, n: t.n, m: t.f, k: t.c };
    }).filter(Boolean).sort(function (a, b) { return b.s - a.s; }).slice(0, raw ? 8 : 6);
    var pick = function (arr, kind) {
      return arr.map(function (x) { var s = terms.length ? score(x.n + ' ' + (x.d || '') + ' ' + (x.k || ''), terms) : 0; return s < 0 ? null : { s: s, u: x.u, n: x.n, m: x.d || (x.count ? x.count + ' tools' : ''), k: kind }; })
        .filter(Boolean).sort(function (a, b) { return b.s - a.s; }).slice(0, raw ? 4 : 3);
    };
    add('Tools', tools);
    if (!nocard) { add('Categories', pick(data.cats, 'Category')); add('Comparisons', pick(data.compares, 'Compare')); add('Guides', pick(data.posts, 'Guide')); add('Pages', pick(data.pages, 'Page')); }
    items = out.filter(function (x) { return !x.h; }); sel = Math.min(sel, Math.max(0, items.length - 1));
    var k = -1;
    list.innerHTML = out.length ? out.map(function (x) {
      if (x.h) return '<li class="cmdk-h" role="presentation">' + esc(x.h) + '</li>';
      k++; return '<li role="option" id="ck-' + k + '" aria-selected="' + (k === sel) + '"><a href="' + esc(base + x.u) + '">' + esc(x.n) + '<em>' + esc(x.k) + '</em><small>' + esc(x.m) + '</small></a></li>';
    }).join('') : '<li class="cmdk-h">No match. Try a category like “email” or “postgres”.</li>';
    q.setAttribute('aria-activedescendant', items.length ? 'ck-' + sel : '');
  }
  function openK() {
    if (!cmdk) return; lastFocus = d.activeElement; setMenu(false); setMega(false);
    cmdk.hidden = false; d.body.classList.add('menu-open'); q.value = ''; sel = 0; render(); q.focus();
    load().then(render);
  }
  function closeK() { if (!cmdk || cmdk.hidden) return; cmdk.hidden = true; d.body.classList.remove('menu-open'); if (lastFocus) lastFocus.focus(); }
  $$('[data-cmdk]').forEach(function (b) { b.addEventListener('click', openK); });
  if (cmdk) {
    $$('[data-close]', cmdk).forEach(function (b) { b.addEventListener('click', closeK); });
    q.addEventListener('input', function () { sel = 0; render(); });
    q.addEventListener('keydown', function (ev) {
      if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
        ev.preventDefault(); sel = (sel + (ev.key === 'ArrowDown' ? 1 : -1) + items.length) % Math.max(items.length, 1); render();
        var on = $('#ck-' + sel); if (on) on.scrollIntoView({ block: 'nearest' });
      } else if (ev.key === 'Enter' && items[sel]) { ev.preventDefault(); location.href = base + items[sel].u; }
    });
  }
  d.addEventListener('keydown', function (ev) {
    var a = d.activeElement || {}, typing = a.isContentEditable || /TEXTAREA|SELECT/.test(a.tagName) || (a.tagName === 'INPUT' && !/checkbox|radio|button|submit/.test(a.type));
    if ((ev.key === 'k' && (ev.metaKey || ev.ctrlKey)) || (ev.key === '/' && !typing)) { ev.preventDefault(); openK(); }
    if (ev.key === 'Escape') { closeK(); setMega(false); setMenu(false); }
  });

  /* copy free plan */
  d.addEventListener('click', function (ev) {
    var b = ev.target.closest('[data-copy-free]'); if (!b) return;
    var row = b.closest('[data-free]'); copy(row.dataset.name + ': ' + row.dataset.free + ' (' + row.dataset.url + ')', 'Free plan copied');
  });

  /* $0 stack */
  var stack = store.get('stack', []);
  var box = $('#stack-builder');
  function inStack(slug) { return stack.some(function (s) { return s.slug === slug; }); }
  function sync() {
    store.set('stack', stack);
    $$('[data-stack-toggle]').forEach(function (b) {
      var src = b.dataset.slug ? b : b.closest('[data-slug]'); if (!src) return;
      var on = inStack(src.dataset.slug); b.classList.toggle('on', on); b.setAttribute('aria-pressed', on);
    });
    if (!box) return;
    var n = stack.length, label = n + ' tool' + (n === 1 ? '' : 's') + ' · $0/mo';
    $('#stack-count').textContent = label; $('#stack-summary').textContent = label;
    $('#stack-copy').hidden = $('#stack-clear').hidden = !n;
    $('#stack-slots').innerHTML = n ? stack.map(function (s) {
      return '<div class="s-slot"><span><a href="' + esc(base + '/tool/' + s.slug + '/') + '">' + esc(s.name) + '</a> · ' + esc(s.cat) + '</span><small>' + esc(s.free) + '</small>' +
        '<button type="button" data-unstack="' + esc(s.slug) + '">Remove</button></div>';
    }).join('') : '<p class="muted">Pick a starter stack or press + on any tool.</p>';
  }
  function toggle(item) {
    if (inStack(item.slug)) stack = stack.filter(function (s) { return s.slug !== item.slug; });
    else { stack.push(item); toast(item.name + ' added to your $0 stack'); }
    sync();
  }
  d.addEventListener('click', function (ev) {
    var b = ev.target.closest('[data-stack-toggle]');
    if (b) { var s = b.dataset.slug ? b : b.closest('[data-slug]'); toggle({ slug: s.dataset.slug, name: s.dataset.name, cat: s.dataset.catName, free: s.dataset.free, url: s.dataset.url, card: s.dataset.card }); return; }
    var u = ev.target.closest('[data-unstack]'); if (u) { stack = stack.filter(function (s) { return s.slug !== u.dataset.unstack; }); sync(); }
  });
  if (box) {
    var presets = JSON.parse(($('#stack-presets') || {}).textContent || '{}');
    var exp = $('#stack-expand'), drawer = $('#stack-drawer');
    var setOpen = function (o) { drawer.hidden = !o; exp.setAttribute('aria-expanded', o); exp.textContent = o ? 'Close' : 'Open'; box.classList.toggle('is-collapsed', !o); };
    exp.addEventListener('click', function () { setOpen(drawer.hidden); });
    $$('.s-preset').forEach(function (b) { b.addEventListener('click', function () { stack = (presets[b.dataset.preset] || []).slice(); sync(); setOpen(true); }); });
    $('#stack-clear').addEventListener('click', function () { stack = []; sync(); });
    $('#stack-copy').addEventListener('click', function () {
      copy('| Tool | Category | Free plan |\n|---|---|---|\n' + stack.map(function (s) { return '| [' + s.name + '](' + s.url + ') | ' + s.cat + ' | ' + s.free + ' |'; }).join('\n'), 'Stack copied as Markdown');
    });
  }
  sync();

  /* directory filters */
  var dq = $('#q');
  if (dq && $('#tools')) {
    var rows = $$('#tools .row'), groups = $$('#tools .group'), pills = $$('.cat-pills [data-cat-select]'), cat = 'all';
    var fCard = $('#f-card'), fVer = $('#f-verified'), sort = $('#sort-tools'), count = $('#count'), none = $('#none'), clear = $('#clear-filters');
    var params = new URLSearchParams(location.search); if (params.get('q')) dq.value = params.get('q');
    var apply = function () {
      var raw = dq.value.trim().toLowerCase(), terms = raw.split(/\s+/).filter(Boolean), shown = 0;
      if (/no ?(credit )?card/.test(raw)) { fCard.checked = true; terms = terms.filter(function (t) { return !/^(no|card|credit)$/.test(t); }); }
      rows.forEach(function (r) {
        var ok = (cat === 'all' || r.dataset.cat === cat) && (!fCard.checked || r.dataset.card === 'no') && (!fVer.checked || r.dataset.state === 'verified') &&
          terms.every(function (t) { return r.dataset.search.indexOf(t) > -1; });
        r.hidden = !ok; if (ok) shown++;
      });
      groups.forEach(function (g) { g.hidden = !$$('.row', g).some(function (r) { return !r.hidden; }); });
      var filtering = cat !== 'all' || raw || fCard.checked || fVer.checked;
      count.textContent = shown + ' tool' + (shown === 1 ? '' : 's'); none.hidden = shown > 0; clear.hidden = !filtering;
      $('#tools').classList.toggle('is-filtering', !!filtering);
    };
    var sortRows = function () {
      groups.forEach(function (g) {
        var wrap = $('.rows', g), rs = $$('.row', wrap);
        rs.sort(function (a, b) {
          if (sort.value === 'name') return a.dataset.name.localeCompare(b.dataset.name);
          if (sort.value === 'verified') return (b.dataset.state === 'verified') - (a.dataset.state === 'verified') || a.dataset.rank - b.dataset.rank;
          return a.dataset.rank - b.dataset.rank;
        }).forEach(function (r) { wrap.appendChild(r); });
      });
    };
    var setCat = function (c) {
      cat = c; pills.forEach(function (p) { var on = p.dataset.catSelect === c; p.classList.toggle('on', on); p.setAttribute('aria-pressed', on); }); apply();
    };
    pills.forEach(function (p) { p.addEventListener('click', function (ev) { ev.preventDefault(); setCat(p.dataset.catSelect); }); });
    [dq, fCard, fVer].forEach(function (el) { el.addEventListener('input', apply); el.addEventListener('change', apply); });
    sort.addEventListener('change', sortRows);
    var reset = function () { dq.value = ''; fCard.checked = fVer.checked = false; setCat('all'); };
    clear.addEventListener('click', reset); $('#none-reset').addEventListener('click', reset);
    if (location.hash && $('[data-cat-select="' + location.hash.slice(1) + '"]')) setCat(location.hash.slice(1)); else apply();
  }

  /* quick compare */
  var qcd = $('#qc-data');
  if (qcd) {
    var Q = JSON.parse(qcd.textContent), qc = $('#qc-cat'), qa = $('#qc-a'), qb = $('#qc-b'), out = $('#qc-result'), essay = $('#qc-essay');
    var card = { yes: 'Card required', no: 'No card', unknown: 'Card not stated' };
    var findCat = function () { return Q.cats.filter(function (c) { return c.slug === qc.value; })[0]; };
    var fill = function () {
      var c = findCat(), opts = c.tools.map(function (t) { return '<option value="' + esc(t.slug) + '">' + esc(t.name) + '</option>'; }).join('');
      qa.innerHTML = opts; qb.innerHTML = opts; qb.selectedIndex = Math.min(1, c.tools.length - 1); show();
    };
    var show = function () {
      var c = findCat(), get = function (s) { return c.tools.filter(function (t) { return t.slug === s; })[0]; }, a = get(qa.value), b = get(qb.value);
      out.innerHTML = [a, b].map(function (t) {
        return '<div class="qc-card"><b><a href="' + esc(base + '/tool/' + t.slug + '/') + '">' + esc(t.name) + '</a></b><p>' + esc(t.free) + '</p>' +
          '<p class="row-meta"><span class="pill ' + (t.card === 'no' ? 'pill-ok' : t.card === 'yes' ? 'pill-warn' : 'pill-mute') + '">' + card[t.card] + '</span>' +
          '<span class="pill ' + (t.state === 'verified' ? 'pill-ok' : 'pill-mute') + '">' + (t.state === 'verified' ? 'Verified' : 'Link checked') + '</span></p></div>';
      }).join('');
      var pair = Q.pairs[a.slug + '|' + b.slug]; essay.hidden = !pair; if (pair) essay.href = base + '/compare/' + pair + '/';
    };
    qc.addEventListener('change', fill); qa.addEventListener('change', show); qb.addEventListener('change', show); show();
  }

  /* guides filter */
  var filters = $$('[data-blog-filter]');
  filters.forEach(function (b) {
    b.addEventListener('click', function () {
      var k = b.dataset.blogFilter;
      filters.forEach(function (x) { var on = x === b; x.classList.toggle('on', on); x.setAttribute('aria-pressed', on); });
      $$('[data-blog-kind]').forEach(function (p) { p.hidden = k !== 'all' && p.dataset.blogKind !== k; });
    });
  });

  /* table of contents: mark the section being read */
  var tocLinks = $$('.toc a[href^="#"]');
  if (tocLinks.length && 'IntersectionObserver' in window) {
    var map = {}; tocLinks.forEach(function (a) { map[decodeURIComponent(a.hash.slice(1))] = a; });
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (en) { if (en.isIntersecting) { tocLinks.forEach(function (a) { a.classList.remove('on'); }); var a = map[en.target.id]; if (a) a.classList.add('on'); } });
    }, { rootMargin: '-20% 0px -70% 0px' });
    Object.keys(map).forEach(function (id) { var h = d.getElementById(id); if (h) io.observe(h); });
  }
})();

/* spotlight that follows the pointer on dark panels */
document.querySelectorAll('[data-spot]').forEach(function (el) {
  el.addEventListener('pointermove', function (ev) {
    var r = el.getBoundingClientRect();
    el.style.setProperty('--mx', (ev.clientX - r.left) + 'px'); el.style.setProperty('--my', (ev.clientY - r.top) + 'px');
  });
});
