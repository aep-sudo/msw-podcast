(function () {
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!reduce) document.documentElement.classList.add("js");

  function formatCount(value, decimals, suffix) {
    return value.toFixed(decimals).replace(".", ",") + suffix;
  }

  function countUp() {
    var nodes = document.querySelectorAll("[data-count]");
    nodes.forEach(function (node) {
      var target = Number(node.getAttribute("data-count"));
      var decimals = Number(node.getAttribute("data-decimals") || "0");
      var suffix = node.getAttribute("data-suffix") || "";
      if (reduce || !isFinite(target)) {
        node.textContent = formatCount(target, decimals, suffix);
        return;
      }
      var start = performance.now();
      var dur = 900;
      function frame(ts) {
        var p = Math.min(1, (ts - start) / dur);
        var value = target * (1 - Math.pow(1 - p, 3));
        node.textContent = formatCount(value, decimals, suffix);
        if (p < 1) requestAnimationFrame(frame);
      }
      requestAnimationFrame(frame);
    });
  }
  countUp();

  function reveal() {
    var nodes = document.querySelectorAll(".reveal");
    if (reduce || !("IntersectionObserver" in window)) {
      nodes.forEach(function (node) { node.classList.add("in"); });
      return;
    }
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });
    nodes.forEach(function (node) { observer.observe(node); });
    window.setTimeout(function () {
      nodes.forEach(function (node) { node.classList.add("in"); });
    }, 1200);
  }
  reveal();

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

  function fmtPrice(value) {
    return Number(value).toLocaleString("de-DE", { maximumFractionDigits: 2 });
  }
  function fmtPct(value) {
    if (value === null || value === undefined) return "–";
    var n = Number(value);
    var sign = n > 0 ? "+" : "";
    return sign + n.toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%";
  }
  function dirClass(value) {
    return Number(value) < 0 ? "down" : "up";
  }
  function arrow(value) {
    return Number(value) < 0 ? "▼" : "▲";
  }
  function sparkline(values, change) {
    if (!values || values.length < 2) return "";
    var min = Math.min.apply(null, values);
    var max = Math.max.apply(null, values);
    var span = max - min || 1;
    var pts = values.map(function (value, index) {
      var x = (index / (values.length - 1)) * 72;
      var y = 22 - ((value - min) / span) * 18;
      return x.toFixed(1) + "," + y.toFixed(1);
    }).join(" ");
    return '<svg class="spark" viewBox="0 0 72 24" aria-hidden="true"><polyline fill="none" stroke="currentColor" stroke-width="1.5" points="' + pts + '"/></svg>';
  }

  var film = document.querySelector("[data-yt]");
  if (film) {
    var play = film.querySelector(".yt-play");
    if (play) {
      play.addEventListener("click", function () {
        var id = film.getAttribute("data-yt");
        var title = film.getAttribute("data-title") || "YouTube-Video";
        var iframe = document.createElement("iframe");
        iframe.src = "https://www.youtube-nocookie.com/embed/" + encodeURIComponent(id) + "?autoplay=1&rel=0";
        iframe.title = title;
        iframe.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share";
        iframe.allowFullscreen = true;
        iframe.referrerPolicy = "strict-origin-when-cross-origin";
        iframe.loading = "lazy";
        film.replaceChildren(iframe);
      });
    }
  }

  var copyBtn = document.getElementById("copy-link");
  var shareStatus = document.getElementById("share-status");
  if (copyBtn) {
    copyBtn.addEventListener("click", function () {
      var url = copyBtn.getAttribute("data-url") || window.location.href;
      function done(ok) {
        if (shareStatus) shareStatus.textContent = ok ? "Link kopiert." : "Link konnte nicht kopiert werden.";
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(function () { done(true); }).catch(function () { done(false); });
      } else {
        done(false);
      }
    });
  }

  var stand = document.getElementById("quote-stand");
  if (stand) {
    fetch(stand.getAttribute("data-src"), { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        var quotes = data.quotes || [];
        var track = document.getElementById("quote-ticker");
        if (track && quotes.length) {
          var html = quotes.map(function (q) {
            var cls = dirClass(q.change_pct);
            return '<span class="quote"><b>' + q.symbol + "</b> " + fmtPrice(q.price) + ' <span class="' + cls + '">' + arrow(q.change_pct) + " " + fmtPct(q.change_pct) + "</span></span>";
          }).join("");
          track.innerHTML = html + html;
        }
        var when = data.updated ? new Date(data.updated) : null;
        if (when && !isNaN(when.getTime())) {
          var label = when.toLocaleTimeString("de-DE", { timeZone: "America/New_York", hour: "2-digit", minute: "2-digit" });
          stand.textContent = "Stand: " + label + " ET · verzögert";
        }
      })
      .catch(function () {
        stand.textContent = "Stand: Kurse nicht verfügbar · verzögert";
      });
  }
})();
