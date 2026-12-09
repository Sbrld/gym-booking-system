/* Gym Booking System — small progressive enhancements. Every page works without this file. */
(function () {
  "use strict";
  // Translations for the texts built in JavaScript: a {english: translated} map that the
  // server renders into <script id="js-i18n"> (see templates/base.html). English is the fallback.
  var I18N = {};
  try { I18N = JSON.parse(document.getElementById("js-i18n").textContent) || {}; } catch (err) { I18N = {}; }
  var tr = function (s, vars) {
    var out = I18N[s] || s;
    if (vars) Object.keys(vars).forEach(function (k) { out = out.split("%(" + k + ")s").join(vars[k]); });
    return out;
  };
  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  /* ---- mobile navigation ---- */
  var toggle = $("[data-nav-toggle]");
  var nav = toggle && document.getElementById(toggle.getAttribute("aria-controls"));
  if (toggle && nav) {
    var setOpen = function (open) {
      nav.classList.toggle("is-open", open);
      toggle.setAttribute("aria-expanded", String(open));
      toggle.querySelector("use").setAttribute("href", open ? "#i-x" : "#i-menu");
    };
    toggle.addEventListener("click", function () { setOpen(!nav.classList.contains("is-open")); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && nav.classList.contains("is-open")) { setOpen(false); toggle.focus(); }
    });
    document.addEventListener("click", function (e) {
      if (nav.classList.contains("is-open") && !nav.contains(e.target) && !toggle.contains(e.target)) setOpen(false);
    });
  }

  /* ---- show / hide password ---- */
  $$("[data-show-password]").forEach(function (box) {  // legacy checkbox
    box.addEventListener("change", function () {
      document.getElementById(box.dataset.showPassword).type = box.checked ? "text" : "password";
    });
  });
  $$("[data-toggle-password]").forEach(function (btn) {
    btn.hidden = false;
    btn.addEventListener("click", function () {
      var input = document.getElementById(btn.dataset.togglePassword);
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.setAttribute("aria-pressed", String(show));
      btn.textContent = show ? tr("Hide") : tr("Show");
    });
  });

  /* ---- password rules checklist (same rules as check_password_strength) ---- */
  $$("[data-pw-rules]").forEach(function (list) {
    var input = document.getElementById(list.dataset.pwRules);
    var min = parseInt(list.dataset.min, 10) || 8;
    var tests = { len: function (v) { return v.length >= min; }, letter: function (v) { return /[A-Za-z]/.test(v); }, digit: function (v) { return /\d/.test(v); } };
    list.classList.add("is-live");
    var run = function () {
      $$("[data-rule]", list).forEach(function (li) { li.classList.toggle("is-met", tests[li.dataset.rule](input.value)); });
    };
    input.addEventListener("input", run);
    run();
  });

  /* ---- copy to clipboard ---- */
  $$("[data-copy]").forEach(function (btn) {
    if (!navigator.clipboard) return;
    btn.hidden = false;
    btn.addEventListener("click", function () {
      var label = btn.querySelector("span");
      navigator.clipboard.writeText(document.getElementById(btn.dataset.copy).textContent.trim()).then(function () {
        label.textContent = tr("Copied");
        setTimeout(function () { label.textContent = tr("Copy link"); }, 1600);
      });
    });
  });

  /* ---- long dotted/underscored identifiers (test names): allow line breaks after . and _ ---- */
  $$(".test-group-title, .test-name").forEach(function (el) {
    var parts = el.textContent.split(/(?<=[._])/);
    if (parts.length < 2) return;
    el.textContent = "";
    parts.forEach(function (p, i) {
      el.appendChild(document.createTextNode(p));
      if (i < parts.length - 1) el.appendChild(document.createElement("wbr"));
    });
  });

  /* ---- dismissible messages ---- */
  var removeAlert = function (box) {
    var list = box.parentElement;
    box.remove();
    if (list && !list.children.length) list.remove();
  };
  $$("[data-dismiss]").forEach(function (btn) {
    btn.hidden = false;
    btn.addEventListener("click", function () { removeAlert(btn.closest(".alert")); });
  });
  // Success messages disappear by themselves after 6 seconds; errors stay until closed.
  // The timer waits while the pointer or keyboard focus is on the message.
  $$(".messages .alert.ok").forEach(function (box) {
    var timer;
    var start = function () { clearTimeout(timer); timer = setTimeout(function () { removeAlert(box); }, 6000); };
    box.addEventListener("mouseenter", function () { clearTimeout(timer); });
    box.addEventListener("mouseleave", start);
    box.addEventListener("focusin", function () { clearTimeout(timer); });
    box.addEventListener("focusout", start);
    start();
  });

  /* ---- confirmation for destructive buttons ---- */
  // The text may hold {placeholders} filled from the button's table row, so long tables do not
  // repeat a full sentence per row. A button can also inherit data-confirm from its form="" target.
  var confirmText = function (btn) {
    var text = btn.dataset.confirm || (btn.form && btn.form.dataset.confirm);
    if (!text) return null;
    var row = btn.closest("tr");
    if (!row) return text;
    var cell = function (i) { var c = row.cells[i]; return c ? (c.firstChild && c.firstChild.nodeType === 3 ? c.firstChild.textContent : c.textContent).trim() : ""; };
    var input = function (n) { var i = row.querySelector("input[name='" + n + "']"); return i ? i.value : ""; };
    return text.replace(/\{(\w+)\}/g, function (_, k) {
      return ({ name: cell(0), what: cell(1), when: cell(2), title: input("title"), date: input("session_date"),
        time: input("start_time"), taken: btn.dataset.taken || "" })[k] || "";
    });
  };
  document.addEventListener("click", function (e) {
    var el = e.target.closest("[data-confirm], button[form]");
    if (!el) return;
    var text = confirmText(el);
    if (text && !window.confirm(text)) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);

  /* ---- no double submits: mark the pressed button busy ---- */
  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (form.method && form.method.toLowerCase() !== "post") return;
    var btn = e.submitter;
    if (!btn) return;
    if (btn.getAttribute("aria-busy") === "true") { e.preventDefault(); return; }
    // disable after the browser has read the form, so the button's name/value is still sent
    setTimeout(function () { btn.setAttribute("aria-busy", "true"); btn.classList.add("is-busy"); }, 0);
  });

  /* ---- quick amounts for the top-up field ---- */
  $$("[data-amount-chips]").forEach(function (box) {
    var input = document.getElementById(box.dataset.target);
    box.hidden = false;
    var sync = function () {
      $$("[data-amount]", box).forEach(function (c) { c.setAttribute("aria-pressed", String(Number(input.value) === Number(c.dataset.amount))); });
    };
    box.addEventListener("click", function (e) {
      var c = e.target.closest("[data-amount]");
      if (!c) return;
      input.value = c.dataset.amount;
      sync();
      input.focus();
    });
    input.addEventListener("input", sync);
    sync();
  });

  /* ---- slow page notice (/tests runs the suite) ---- */
  $$("[data-slow-link]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
      var bar = document.createElement("div");
      bar.className = "page-busy";
      bar.setAttribute("role", "status");
      bar.innerHTML = '<span class="page-busy-bar"></span><span class="page-busy-text">' + tr("Running the test suite — this takes about a minute…") + '</span>';
      document.body.appendChild(bar);
    });
  });

  /* ---- club occupancy chart ---- */
  var occ = $("[data-occupancy]");
  var dataEl = document.getElementById("club-load-data");
  if (occ && dataEl) {
    var D = JSON.parse(dataEl.textContent);
    var DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].map(function (d) { return tr(d); });
    var days = $("[data-occ-days]", occ), grid = $("[data-occ-grid]", occ), axis = $("[data-occ-axis]", occ);
    var nowHour = parseInt(occ.dataset.nowHour, 10);
    var current = D.today;
    var pad = function (h) { return (h < 10 ? "0" : "") + h + ":00"; };
    grid.style.setProperty("--cols", D.hours.length);
    var draw = function () {
      grid.innerHTML = "";
      D.hours.forEach(function (h, i) {
        var lvl = D.levels[current][i];
        var col = document.createElement("div");
        col.className = "occ-col l" + (lvl >= 7 ? 3 : lvl >= 4 ? 2 : lvl > 0 ? 1 : 0) + (current === D.today && h === nowHour ? " is-now" : "");
        var people = D.people[current][i];
        var text = DAYS[current] + " " + pad(h) + ": " + D.labels[current][i] + (people ? ", " + tr("about %(n)s of %(c)s people", { n: people, c: D.capacity }) : "");
        col.setAttribute("role", "img");
        col.setAttribute("aria-label", text);
        col.title = text;
        for (var s = 0; s < D.steps; s++) {
          var seg = document.createElement("i");
          if (s < lvl) seg.className = "on";
          col.appendChild(seg);
        }
        grid.appendChild(col);
      });
      $$("button", days).forEach(function (b, d) { b.setAttribute("aria-pressed", String(d === current)); });
    };
    DAYS.forEach(function (name, d) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "occ-day";
      b.textContent = name.slice(0, 3);
      if (d === D.today) { var t = document.createElement("span"); t.className = "sr-only"; t.textContent = " " + tr("(today)"); b.appendChild(t); }
      b.title = name;
      if (d === D.today) b.classList.add("is-today");
      b.addEventListener("click", function () { current = d; draw(); });
      days.appendChild(b);
    });
    var n = D.hours.length;
    D.hours.forEach(function (h, i) {
      if (h % 3 === 0) {
        var t = document.createElement("span");
        t.textContent = pad(h).slice(0, 2);
        t.style.left = ((i + 0.5) / n * 100) + "%";
        axis.appendChild(t);
      }
    });
    draw();
  }

  /* ---- in-page tabs (admin): one section at a time, synced with the URL hash ---- */
  $$("[data-tabs]").forEach(function (tabs) {
    var links = $$("a[href^='#']", tabs);
    var panels = links.map(function (a) { return document.getElementById(a.getAttribute("href").slice(1)); });
    var show = function (id, focus) {
      var idx = panels.findIndex(function (p) { return p && p.id === id; });
      if (idx < 0) idx = 0;
      panels.forEach(function (p, i) { if (p) p.hidden = i !== idx; });
      links.forEach(function (a, i) {
        if (i === idx) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
      });
      if (focus && panels[idx]) panels[idx].focus({ preventScroll: true });
    };
    tabs.addEventListener("click", function (e) {
      var a = e.target.closest("a[href^='#']");
      if (!a) return;
      e.preventDefault();
      var id = a.getAttribute("href").slice(1);
      history.replaceState(null, "", "#" + id);
      show(id, true);
    });
    // a deep link to an element inside a panel opens that panel
    var fromHash = function () {
      var h = location.hash.slice(1);
      if (!h) return show(panels[0] && panels[0].id);
      var target = document.getElementById(h);
      var owner = target && panels.find(function (p) { return p && p.contains(target); });
      show(owner ? owner.id : h);
    };
    window.addEventListener("hashchange", fromHash);
    fromHash();
    tabs.classList.add("is-enhanced");
    var box = $("[data-tab-panels]");
    if (box) box.classList.add("is-ready");
  });

  /* ---- jump links on the member page: highlight the section in view ---- */
  var jump = $(".tabs.jump");
  if (jump && "IntersectionObserver" in window) {
    var jl = $$("a[href^='#']", jump);
    var targets = jl.map(function (a) { return document.getElementById(a.getAttribute("href").slice(1)); }).filter(Boolean);
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        jl.forEach(function (a) {
          if (a.getAttribute("href") === "#" + en.target.id) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
        });
      });
    }, { rootMargin: "-30% 0px -60% 0px" });
    targets.forEach(function (t) { io.observe(t); });
  }

  /* ---- table filter + "show more" ---- */
  $$("[data-filter-table]").forEach(function (input) {
    var table = document.getElementById(input.dataset.filterTable);
    if (!table) return;
    table.classList.add("is-paged");
    var rows = $$("tbody tr[data-row]", table);
    var pageSize = parseInt(input.dataset.pageSize || "0", 10) || Infinity;
    var limit = pageSize;
    var counter = document.getElementById(input.dataset.counter);
    var more = document.getElementById(input.dataset.more);
    var empty = $("tr[data-empty]", table);
    var text = rows.map(function (r) { return r.textContent.toLowerCase() + " " + $$("input", r).map(function (i) { return i.value.toLowerCase(); }).join(" "); });
    var apply = function () {
      var q = input.value.trim().toLowerCase();
      var matched = 0, shown = 0;
      rows.forEach(function (r, i) {
        var hit = !q || text[i].indexOf(q) !== -1;
        if (hit) matched++;
        // rows with unsaved edits never disappear behind the filter or the page limit
        var visible = (hit && shown < limit) || r.classList.contains("is-dirty");
        if (visible) shown++;
        r.hidden = !visible;
      });
      if (empty) empty.hidden = matched !== 0;
      if (counter) counter.textContent = (q ? tr("%(m)s of %(n)s match", { m: matched, n: rows.length }) : tr("%(n)s total", { n: rows.length })) + (shown < matched ? " · " + tr("showing %(n)s", { n: shown }) : "");
      if (more) {
        more.hidden = shown >= matched;
        more.textContent = tr("Show %(n)s more", { n: Math.min(pageSize, matched - shown) });
        var foot = more.closest("[data-auto-foot]");
        if (foot) foot.hidden = more.hidden;
      }
    };
    var tool = input.closest("[data-filter-tool]");
    if (tool) tool.hidden = false;
    input.addEventListener("input", function () { limit = pageSize; apply(); });
    if (more) more.addEventListener("click", function () { limit += pageSize; apply(); });
    apply();
  });

  /* ---- editable rows: show which rows have unsaved changes ---- */
  $$("[data-edit-row]").forEach(function (row) {
    var inputs = $$("input", row);
    var initial = inputs.map(function (i) { return i.value; });
    var check = function () {
      var dirty = inputs.some(function (i, k) { return i.value !== initial[k]; });
      row.classList.toggle("is-dirty", dirty);
    };
    inputs.forEach(function (i) { i.addEventListener("input", check); i.addEventListener("change", check); });
  });
  window.addEventListener("beforeunload", function (e) {
    if (document.querySelector("[data-edit-row].is-dirty") && !window.__submitting) { e.preventDefault(); e.returnValue = ""; }
  });
  document.addEventListener("submit", function () { window.__submitting = true; });
})();
