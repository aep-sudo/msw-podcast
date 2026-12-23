(function () {
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function frankfurtNow() {
    return new Date(new Date().toLocaleString("en-US", { timeZone: "Europe/Berlin" }));
  }

  function tickClock() {
    var clock = document.getElementById("live-clock");
    var market = document.getElementById("market-status");
    if (!clock || !market) return;
    var now = frankfurtNow();
    var hh = String(now.getHours()).padStart(2, "0");
    var mm = String(now.getMinutes()).padStart(2, "0");
    var ss = String(now.getSeconds()).padStart(2, "0");
    clock.textContent = hh + ":" + mm + ":" + ss + " FFM";
    var day = now.getDay();
    var mins = now.getHours() * 60 + now.getMinutes();
    var open = day >= 1 && day <= 5 && mins >= 9 * 60 && mins < 17 * 60 + 30;
    market.textContent = open ? "XETRA OFFEN" : "XETRA GESCHLOSSEN";
    market.className = "market " + (open ? "open" : "closed");
  }
  tickClock();
  setInterval(tickClock, 1000);

  function countUp() {
    var nodes = document.querySelectorAll("[data-count]");
    nodes.forEach(function (node) {
      var target = Number(node.getAttribute("data-count"));
      var decimals = Number(node.getAttribute("data-decimals") || "0");
      var suffix = node.getAttribute("data-suffix") || "";
      if (reduce || !isFinite(target)) {
        node.textContent = target.toFixed(decimals).replace(".", ",") + suffix;
        return;
      }
      var start = performance.now();
      var dur = 900;
      function frame(ts) {
        var p = Math.min(1, (ts - start) / dur);
        var value = target * (1 - Math.pow(1 - p, 3));
        node.textContent = value.toFixed(decimals).replace(".", ",") + suffix;
        if (p < 1) requestAnimationFrame(frame);
      }
      requestAnimationFrame(frame);
    });
  }
  countUp();

  var input = document.getElementById("global-search");
  var box = document.getElementById("search-results");
  if (input && box) {
    var data = [];
    fetch(input.getAttribute("data-src"))
      .then(function (r) { return r.json(); })
      .then(function (json) { data = json; })
      .catch(function () { data = []; });

    function render() {
      var q = input.value.trim().toLowerCase();
      var base = (input.getAttribute("data-src") || "episodes.json").replace(/episodes\.json$/, "");
      box.innerHTML = "";
      if (!q) { box.classList.remove("open"); return; }
      var hits = data.filter(function (ep) { return ep.title.toLowerCase().indexOf(q) !== -1; }).slice(0, 8);
      if (!hits.length) {
        box.innerHTML = "<a href=\"" + base + "episoden/index.html\">Keine Folge gefunden</a>";
      } else {
        hits.forEach(function (ep) {
          var a = document.createElement("a");
          a.href = base + ep.href;
          a.textContent = ep.title;
          box.appendChild(a);
        });
      }
      box.classList.add("open");
    }
    input.addEventListener("input", render);
    input.addEventListener("focus", render);
    document.addEventListener("click", function (ev) {
      if (!box.contains(ev.target) && ev.target !== input) box.classList.remove("open");
    });
  }

  var table = document.getElementById("episode-table");
  if (table) {
    var filter = document.getElementById("table-filter");
    var ressort = document.getElementById("table-ressort");
    var rows = Array.prototype.slice.call(table.tBodies[0].rows);
    function apply() {
      var q = (filter && filter.value || "").trim().toLowerCase();
      var r = ressort && ressort.value || "";
      rows.forEach(function (row) {
        var text = row.textContent.toLowerCase();
        var tags = row.getAttribute("data-ressorts") || "";
        var ok = (!q || text.indexOf(q) !== -1) && (!r || tags.indexOf(r) !== -1);
        row.hidden = !ok;
      });
    }
    if (filter) filter.addEventListener("input", apply);
    if (ressort) ressort.addEventListener("change", apply);
    Array.prototype.forEach.call(table.tHead.rows[0].cells, function (th, index) {
      th.addEventListener("click", function () {
        var dir = th.getAttribute("data-dir") === "asc" ? "desc" : "asc";
        Array.prototype.forEach.call(table.tHead.rows[0].cells, function (other) { other.removeAttribute("data-dir"); });
        th.setAttribute("data-dir", dir);
        rows.sort(function (a, b) {
          var av = a.cells[index].getAttribute("data-sort") || a.cells[index].textContent;
          var bv = b.cells[index].getAttribute("data-sort") || b.cells[index].textContent;
          if (av < bv) return dir === "asc" ? -1 : 1;
          if (av > bv) return dir === "asc" ? 1 : -1;
          return 0;
        });
        rows.forEach(function (row) { table.tBodies[0].appendChild(row); });
      });
    });
  }
})();
