(function () {
  var input = document.getElementById("episoden-suche");
  var status = document.getElementById("suche-status");
  if (!input) return;

  var items = Array.prototype.slice.call(document.querySelectorAll("#episoden-liste li"));

  function apply() {
    var q = input.value.trim().toLowerCase();
    var shown = 0;
    for (var i = 0; i < items.length; i++) {
      var title = items[i].getAttribute("data-title") || "";
      var hit = !q || title.indexOf(q) !== -1;
      items[i].hidden = !hit;
      if (hit) shown++;
    }
    if (!status) return;
    if (!q) {
      status.textContent = items.length + " Folgen";
    } else if (shown === 0) {
      status.textContent = "Keine Folge gefunden.";
    } else if (shown === 1) {
      status.textContent = "1 Folge gefunden.";
    } else {
      status.textContent = shown + " Folgen gefunden.";
    }
  }

  input.addEventListener("input", apply);
  apply();
})();
