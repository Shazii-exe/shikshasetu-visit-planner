// Small helpers only. All the maths happens in scoring.py on the server.
(function () {
  "use strict";

  // Show / hide panels ("Show the sum", "Show the math").
  document.querySelectorAll("[data-toggle]").forEach(function (btn) {
    var panel = document.getElementById(btn.dataset.toggle);
    if (!panel) return;
    var showText = btn.textContent;
    var hideText = showText.replace("Show", "Hide");
    btn.addEventListener("click", function () {
      var open = panel.hidden;
      panel.hidden = !open;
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

    function refresh() {
      pickButtons.forEach(function (b) {
        var on = picks.indexOf(b.dataset.pick) !== -1;
        b.setAttribute("aria-pressed", String(on));
        b.textContent = on ? "Picked " + b.dataset.pick : "Pick to compare";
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
        });
    }

    toggle.addEventListener("click", function () {
      var on = toggle.getAttribute("aria-pressed") !== "true";
      toggle.setAttribute("aria-pressed", String(on));
      toggle.textContent = on ? "Stop comparing" : "Compare two children";
      panel.hidden = !on;
      pickButtons.forEach(function (b) { b.hidden = !on; });
      if (!on) picks = [];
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

  // Live weight sliders (Settings page). The server rebalances and re-ranks.
  var form = document.getElementById("weights-form");
  if (form && window.LIVE_URL) {
    var sliders = form.querySelectorAll("[data-weight]");
    var list = document.getElementById("live-list");
    var total = document.getElementById("w-total");
    var timer = null;
    var seq = 0;

    function query(changed) {
      var p = new URLSearchParams();
      sliders.forEach(function (s) { p.set(s.dataset.weight, s.value); });
      ["distance_cap", "high", "medium"].forEach(function (n) { p.set(n, form.elements[n].value); });
      if (changed) p.set("changed", changed);
      return p.toString();
    }

    function update(changed) {
      var mine = ++seq;
      fetch(window.LIVE_URL + "?" + query(changed))
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (mine !== seq || d.error) return;
          var sum = 0;
          sliders.forEach(function (s) {
            var v = d.weights[s.dataset.weight];
            s.value = v;
            document.getElementById("wv-" + s.dataset.weight).textContent = v;
            sum += Number(v);
          });
          total.textContent = sum;
          list.innerHTML = d.rows.map(function (r) {
            var move = r.saved_rank - r.rank;
            var text = move > 0 ? "↑ up " + move : move < 0 ? "↓ down " + (-move) : "same place";
            var cls = move > 0 ? "up" : move < 0 ? "down" : "";
            return "<li><span class=\"live-rank\">#" + r.rank + "</span> <strong>" + r.id + "</strong> <span class=\"live-score\">" +
              r.score + "</span> <span class=\"chip chip-" + r.group.toLowerCase() + "\">" + r.group +
              "</span> <span class=\"live-move " + cls + "\">" + text + "</span></li>";
          }).join("");
        });
    }

    function later(changed) {
      clearTimeout(timer);
      timer = setTimeout(function () { update(changed); }, 120);
    }

    sliders.forEach(function (s) {
      s.addEventListener("input", function () {
        document.getElementById("wv-" + s.dataset.weight).textContent = s.value;
        later(s.dataset.weight);
      });
    });
    form.querySelectorAll("[data-live]").forEach(function (i) {
      i.addEventListener("input", function () { later(null); });
    });
  }
})();
