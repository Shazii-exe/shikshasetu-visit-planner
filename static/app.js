// Small helpers and motion only. All the maths happens in scoring.py on the server.
(function () {
  "use strict";

  var calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Scroll reveal: cards fade up one after another as they come into view.
  var revealables = document.querySelectorAll("main .card, main .stat, main .tile, main .how, main .trust");
  var seen = new Map();
  revealables.forEach(function (el) {
    var parent = el.parentElement;
    var i = seen.get(parent) || 0;
    seen.set(parent, i + 1);
    el.classList.add("reveal");
    el.style.setProperty("--i", Math.min(i, 8));
  });
  function show(el) {
    el.classList.add("in");
    setTimeout(function () { el.style.setProperty("--i", 0); }, 1400);
  }
  if (calm || !("IntersectionObserver" in window)) {
    revealables.forEach(show);
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { show(e.target); io.unobserve(e.target); }
      });
    }, { rootMargin: "0px 0px -40px 0px", threshold: 0.05 });
    revealables.forEach(function (el) { io.observe(el); });
  }

  // Count-up numbers (stats, quotas, totals). Keeps prefixes like "Rs" and decimals.
  function countUp(el) {
    var m = el.textContent.trim().match(/^(\D*?)([\d,]+(?:\.\d+)?)(.*)$/);
    if (!m) return;
    var target = parseFloat(m[2].replace(/,/g, ""));
    var decimals = (m[2].split(".")[1] || "").length;
    var commas = m[2].indexOf(",") !== -1;
    var start = null;
    var dur = 900;
    function fmt(v) {
      var s = v.toFixed(decimals);
      return commas ? Number(s).toLocaleString("en-IN", { minimumFractionDigits: decimals }) : s;
    }
    function step(t) {
      if (start === null) start = t;
      var p = Math.min((t - start) / dur, 1);
      var eased = 1 - Math.pow(1 - p, 3);
      el.textContent = m[1] + fmt(target * eased) + m[3];
      if (p < 1) requestAnimationFrame(step);
      else el.textContent = m[1] + fmt(target) + m[3];
    }
    requestAnimationFrame(step);
  }
  if (!calm) {
    var counters = document.querySelectorAll(".stat-num, .quota-num, .total-num, .big-num");
    if ("IntersectionObserver" in window) {
      var co = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (e.isIntersecting) { countUp(e.target); co.unobserve(e.target); }
        });
      });
      counters.forEach(function (el) { co.observe(el); });
    }
  }

  // Header gets a shadow once the page scrolls.
  var topbar = document.querySelector(".topbar");
  if (topbar) {
    var onScroll = function () { topbar.classList.toggle("scrolled", window.scrollY > 8); };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  // Role switch: a pill slides to the chosen role before the page changes.
  var seg = document.querySelector(".role-seg");
  if (seg) {
    var pill = document.createElement("span");
    pill.className = "pill";
    pill.setAttribute("aria-hidden", "true");
    seg.insertBefore(pill, seg.firstChild);
    var place = function (btn) {
      pill.style.width = btn.offsetWidth + "px";
      pill.style.transform = "translateX(" + btn.offsetLeft + "px)";
    };
    var on = seg.querySelector(".seg-btn.on");
    if (on) {
      pill.style.transition = "none";
      place(on);
      pill.offsetWidth; // apply the start position before turning transitions back on
      pill.style.transition = "";
    }
    seg.querySelectorAll(".seg-btn").forEach(function (btn) {
      btn.addEventListener("click", function (ev) {
        if (btn.classList.contains("on") || calm) return;
        ev.preventDefault();
        seg.querySelectorAll(".seg-btn").forEach(function (b) { b.classList.remove("on"); });
        btn.classList.add("on");
        place(btn);
        var form = btn.form;
        var hidden = document.createElement("input");
        hidden.type = "hidden"; hidden.name = "role"; hidden.value = btn.value;
        form.appendChild(hidden);
        setTimeout(function () { form.submit(); }, 260);
      });
    });
  }

  // Phone menu: the sidebar slides in from the left. Escape or a tap outside closes it.
  var side = document.getElementById("side");
  var sideBtn = document.querySelector(".side-toggle");
  if (side && sideBtn) {
    var setSide = function (open) {
      side.classList.toggle("open", open);
      sideBtn.setAttribute("aria-expanded", open ? "true" : "false");
    };
    sideBtn.addEventListener("click", function (ev) { ev.stopPropagation(); setSide(!side.classList.contains("open")); });
    document.addEventListener("click", function (ev) {
      if (side.classList.contains("open") && !side.contains(ev.target)) setSide(false);
    });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && side.classList.contains("open")) { setSide(false); sideBtn.focus(); }
    });
  }

  // Show / hide panels ("Show the sum", "Show the math") with a smooth height change.
  function openPanel(panel) {
    panel.hidden = false;
    if (calm) return;
    var h = panel.scrollHeight;
    panel.animate([{ height: "0px", opacity: 0 }, { height: h + "px", opacity: 1 }],
      { duration: 320, easing: "cubic-bezier(.2,.7,.2,1)" });
  }
  function closePanel(panel) {
    if (calm) { panel.hidden = true; return; }
    var h = panel.scrollHeight;
    var a = panel.animate([{ height: h + "px", opacity: 1 }, { height: "0px", opacity: 0 }],
      { duration: 240, easing: "cubic-bezier(.2,.7,.2,1)" });
    a.onfinish = function () { panel.hidden = true; };
  }
  document.querySelectorAll("[data-toggle]").forEach(function (btn) {
    var panel = document.getElementById(btn.dataset.toggle);
    if (!panel) return;
    var showText = btn.textContent;
    var hideText = showText.replace("Show", "Hide");
    btn.addEventListener("click", function () {
      var open = panel.hidden;
      if (open) openPanel(panel); else closePanel(panel);
      btn.setAttribute("aria-expanded", String(open));
      btn.textContent = open ? hideText : showText;
    });
  });

  // Compare two children (Ranking page).
  var toggle = document.getElementById("compare-toggle");
  if (toggle && window.COMPARE_URL) {
    var panel = document.getElementById("compare-panel");
    var help = document.getElementById("compare-help");
    var result = document.getElementById("compare-result");
    var picks = [];
    var pickButtons = document.querySelectorAll("[data-pick]");

    var refresh = function () {
      pickButtons.forEach(function (b) {
        var picked = picks.indexOf(b.dataset.pick) !== -1;
        b.setAttribute("aria-pressed", String(picked));
        b.textContent = picked ? "Picked " + b.dataset.pick : "Pick to compare";
        var card = document.getElementById("card-" + b.dataset.pick);
        if (card) card.classList.toggle("picked", picked);
      });
      result.innerHTML = "";
      if (picks.length < 2) {
        help.textContent = picks.length === 0
          ? "Press \"Pick to compare\" on two children."
          : "Picked " + picks[0] + ". Now pick one more child.";
        return;
      }
      help.textContent = "Comparing " + picks[0] + " and " + picks[1] + ".";
      fetch(window.COMPARE_URL + "?a=" + encodeURIComponent(picks[0]) + "&b=" + encodeURIComponent(picks[1]))
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (d.error) { result.textContent = d.error; return; }
          var rows = d.factors.map(function (f) {
            return "<tr><th scope=\"row\">" + f.label + "</th><td>" + f.a + "</td><td>" + f.b + "</td><td>" +
              (Number(f.diff) > 0 ? "+" : "") + f.diff + "</td></tr>";
          }).join("");
          result.innerHTML =
            "<p class=\"finding\"><strong>" + d.summary + "</strong></p>" +
            "<table class=\"compare-table\"><thead><tr><th scope=\"col\">Part</th><th scope=\"col\">" + d.a +
            "</th><th scope=\"col\">" + d.b + "</th><th scope=\"col\">Difference (" + d.a + " minus " + d.b + ")</th></tr></thead>" +
            "<tbody>" + rows + "</tbody><tfoot><tr><th scope=\"row\">Total</th><td>" + d.score_a + "</td><td>" +
            d.score_b + "</td><td>" + (Number(d.gap) > 0 ? "+" : "") + d.gap + "</td></tr></tfoot></table>";
          panel.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
        });
    };

    toggle.addEventListener("click", function () {
      var turnOn = toggle.getAttribute("aria-pressed") !== "true";
      toggle.setAttribute("aria-pressed", String(turnOn));
      toggle.textContent = turnOn ? "Stop comparing" : "Compare two children";
      panel.hidden = !turnOn;
      pickButtons.forEach(function (b) { b.hidden = !turnOn; });
      if (!turnOn) picks = [];
      refresh();
    });
    pickButtons.forEach(function (b) {
      b.addEventListener("click", function () {
        var id = b.dataset.pick;
        var at = picks.indexOf(id);
        if (at !== -1) picks.splice(at, 1);
        else { picks.push(id); if (picks.length > 2) picks.shift(); }
        refresh();
      });
    });
    document.getElementById("compare-clear").addEventListener("click", function () { picks = []; refresh(); });
  }

  // Live weight sliders (Settings page). The server rebalances and re-ranks;
  // the browser only animates rows sliding to their new places.
  var form = document.getElementById("weights-form");
  if (form && window.LIVE_URL) {
    var sliders = form.querySelectorAll("[data-weight]");
    var list = document.getElementById("live-list");
    var total = document.getElementById("w-total");
    var timer = null;
    var seq = 0;

    var fill = function (s) { s.style.setProperty("--fill", s.value + "%"); };
    sliders.forEach(fill);

    var query = function (changed) {
      var p = new URLSearchParams();
      sliders.forEach(function (s) { p.set(s.dataset.weight, s.value); });
      ["distance_cap", "high", "medium"].forEach(function (n) { p.set(n, form.elements[n].value); });
      if (changed) p.set("changed", changed);
      return p.toString();
    };

    var bump = function (out) {
      out.classList.remove("bump");
      out.offsetWidth;
      out.classList.add("bump");
      setTimeout(function () { out.classList.remove("bump"); }, 250);
    };

    var render = function (rows) {
      // FLIP: remember where each row was, redraw, then slide from old to new place.
      var before = {};
      var oldScore = {};
      list.querySelectorAll("li[data-id]").forEach(function (li) {
        before[li.dataset.id] = li.getBoundingClientRect().top;
        oldScore[li.dataset.id] = li.dataset.score;
      });
      list.innerHTML = rows.map(function (r) {
        var move = r.saved_rank - r.rank;
        var text = move > 0 ? "↑ up " + move : move < 0 ? "↓ down " + (-move) : "same place";
        var cls = move > 0 ? "up" : move < 0 ? "down" : "";
        return "<li data-id=\"" + r.id + "\" data-score=\"" + r.score + "\"><span class=\"live-rank\">#" + r.rank +
          "</span> <strong>" + r.id + "</strong> <span class=\"live-score\">" + r.score +
          "</span> <span class=\"chip chip-" + r.group.toLowerCase() + "\">" + r.group +
          "</span> <span class=\"live-move " + cls + "\">" + text + "</span></li>";
      }).join("");
      if (calm) return;
      list.querySelectorAll("li[data-id]").forEach(function (li) {
        var id = li.dataset.id;
        if (before[id] !== undefined) {
          var dy = before[id] - li.getBoundingClientRect().top;
          if (dy) li.animate([{ transform: "translateY(" + dy + "px)" }, { transform: "none" }],
            { duration: 450, easing: "cubic-bezier(.2,.7,.2,1)" });
        }
        if (oldScore[id] !== undefined && oldScore[id] !== li.dataset.score) {
          li.classList.add("changed");
          setTimeout(function () { li.classList.remove("changed"); }, 700);
        }
      });
    };

    // Give the first server-drawn list the ids the animation needs.
    list.querySelectorAll("li").forEach(function (li) {
      li.dataset.id = li.querySelector("strong").textContent.trim();
      li.dataset.score = li.querySelector(".live-score").textContent.trim();
    });

    var update = function (changed) {
      var mine = ++seq;
      fetch(window.LIVE_URL + "?" + query(changed))
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (mine !== seq || d.error) return;
          var sum = 0;
          sliders.forEach(function (s) {
            var v = d.weights[s.dataset.weight];
            var out = document.getElementById("wv-" + s.dataset.weight);
            if (String(out.textContent) !== String(v)) bump(out);
            s.value = v;
            out.textContent = v;
            fill(s);
            sum += Number(v);
          });
          total.textContent = sum;
          render(d.rows);
        });
    };

    var later = function (changed) {
      clearTimeout(timer);
      timer = setTimeout(function () { update(changed); }, 120);
    };

    sliders.forEach(function (s) {
      s.addEventListener("input", function () {
        document.getElementById("wv-" + s.dataset.weight).textContent = s.value;
        fill(s);
        later(s.dataset.weight);
      });
    });
    form.querySelectorAll("[data-live]").forEach(function (i) {
      i.addEventListener("input", function () { later(null); });
    });
  }
})();
