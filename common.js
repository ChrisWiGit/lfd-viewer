// Shared helpers for all pages: game selection (?game=…), data loading, header navigation.
(function () {
  const params = new URLSearchParams(location.search);
  const game = (params.get('game') || 'xwing').replace(/[^a-z0-9_-]/gi, '');

  function loadScript(src) {
    return new Promise((ok, fail) => {
      const s = document.createElement('script');
      s.src = src;
      s.onload = ok;
      s.onerror = () => fail(new Error('Could not load ' + src));
      document.head.appendChild(s);
    });
  }

  // Loads extracted/games.js and the given files of the current game (missing files are skipped).
  async function load(...files) {
    await loadScript('extracted/games.js').catch(() => {});
    for (const f of files) await loadScript('extracted/' + game + '/' + f).catch(() => {});
    return (window.LFD_GAMES || {})[game] || null;
  }

  function link(page, extra) {
    return page + '?game=' + encodeURIComponent(game) + (extra || '');
  }

  // Fills <nav id="nav"> and the game name in <span id="gamename">.
  function nav(active, info) {
    const items = [
      ['images', 'Images', link('images.html', '&type=DELT')],
      ['animations', 'Animations', link('images.html', '&type=ANIM')],
      ['films', 'Films', link('films.html')],
      ['scenes', 'Scenes', link('films.html', '&view=scenes')],
      ['sounds', 'Sounds', link('sounds.html')],
      ['music', 'Music', link('music.html')],
      ['briefings', 'Briefings', link('briefings.html')],
      ['pilot', 'Pilot', link('pilot.html')],
      ['models', 'Models', link('models.html')],
      ['cockpits', 'Cockpits', link('cockpits.html')],
      ...(game === 'xwing' ? [['trench', 'Trench', link('trench.html')]] : []),
    ];
    const el = document.getElementById('nav');
    if (el) {
      el.innerHTML = '<a href="index.html">All games</a>' + items.map(([k, label, href]) =>
        '<a href="' + href + '"' + (k === active ? ' aria-current="page"' : '') + '>' + label + '</a>').join('');
    }
    const gn = document.getElementById('gamename');
    if (gn) gn.textContent = info ? info.title : game;
    if (info) document.title = info.title + ' · ' + document.title;
  }

  const noData = '<p class="empty">No data for this game yet. Run <b>python extract.py &lt;game folder&gt;</b> ' +
    '(see README), then reload this page.</p>';

  // Keyboard control of a page's entries (films, sounds, models …):
  //  arrow keys move to the nearest entry in that direction (left/right go to the previous/next
  //  entry when there is none beside it); ArrowDown in the search box goes to the first entry;
  //  Enter opens the focused entry (its own click), Enter again on the open one or Space plays.
  // opts.items: CSS selector of the entries; opts.play(el): play / pause the focused entry;
  // opts.open(el): what Enter does (default: el.click()).
  function keynav(opts) {
    const isCur = el => el.hasAttribute('aria-current') && el.getAttribute('aria-current') !== 'false';
    const items = () => [...document.querySelectorAll(opts.items)].filter(el => el.getClientRects().length);
    const header = () => { const h = document.querySelector('header'); return h && getComputedStyle(h).position === 'sticky' ? h.getBoundingClientRect().bottom : 0; };
    function go(el) {
      el.focus({ preventScroll: true });
      const r = el.getBoundingClientRect(), top = header() + 8, bot = innerHeight - 8;
      if (r.top < top) scrollBy(0, r.top - top);
      else if (r.bottom > bot) scrollBy(0, Math.min(r.bottom - bot, r.top - top));
    }
    function near(a, all, key) {
      const ra = a.getBoundingClientRect(), ax = (ra.left + ra.right) / 2, ay = (ra.top + ra.bottom) / 2;
      let best = null, bs = Infinity;
      for (const el of all) {
        if (el === a) continue;
        const r = el.getBoundingClientRect(), x = (r.left + r.right) / 2, y = (r.top + r.bottom) / 2;
        let along, side;
        if (key === 'ArrowDown') { along = r.top - ra.bottom; side = Math.abs(x - ax); if (y <= ay + 1) continue; }
        else if (key === 'ArrowUp') { along = ra.top - r.bottom; side = Math.abs(x - ax); if (y >= ay - 1) continue; }
        else {
          // left / right only within the same row
          if (r.bottom <= ra.top + 2 || r.top >= ra.bottom - 2) continue;
          along = key === 'ArrowRight' ? r.left - ra.right : ra.left - r.right; side = Math.abs(y - ay);
          if (key === 'ArrowRight' ? x <= ax + 1 : x >= ax - 1) continue;
        }
        const s = Math.max(along, 0) * 4 + side;
        if (s < bs) { bs = s; best = el; }
      }
      if (!best && (key === 'ArrowLeft' || key === 'ArrowRight')) best = all[all.indexOf(a) + (key === 'ArrowRight' ? 1 : -1)] || null;
      return best;
    }
    document.addEventListener('keydown', e => {
      if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || document.querySelector('dialog[open]')) return;
      const a = document.activeElement, all = items(), inList = all.includes(a);
      const tag = a && a.tagName, typing = /INPUT|SELECT|TEXTAREA/.test(tag);
      if (e.key.startsWith('Arrow')) {
        if (typing && !(a.type === 'search' && e.key === 'ArrowDown')) return;
        if (!inList) {
          if (a && a !== document.body && !typing && a.closest('header,nav,.side .ctl,.bar,.ctl')) return;
          const c = all.find(isCur) || all[0];
          if (c) { e.preventDefault(); go(c); }
          return;
        }
        const n = near(a, all, e.key);
        e.preventDefault();
        if (n) go(n);
      } else if (inList && (e.key === 'Enter' || e.key === ' ')) {
        if (opts.play && isCur(a)) { e.preventDefault(); opts.play(a); }
        else if (opts.open && (e.key === 'Enter' || opts.play || !/^(BUTTON|A)$/.test(a.tagName))) { e.preventDefault(); opts.open(a); }
        else if (e.key === ' ' && opts.play) { e.preventDefault(); a.click(); }
      }
    });
    // pages that rebuild their list keep the keyboard focus on the same entry
    return {
      keep(fn) {
        const a = document.activeElement, all = items(), i = all.indexOf(a);
        const id = a && a.dataset ? JSON.stringify(a.dataset) : null;
        fn();
        if (i < 0) return;
        const now = items();
        const same = now.find(el => JSON.stringify(el.dataset) === id && id !== '{}') || now[Math.min(i, now.length - 1)];
        if (same) same.focus({ preventScroll: true });
      },
    };
  }

  window.LFD = { game, params, loadScript, load, link, nav, noData, keynav };
})();
