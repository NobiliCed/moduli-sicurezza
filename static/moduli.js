/* Righe ripetibili e piccoli automatismi dei moduli */
(function () {
  document.addEventListener("click", function (e) {
    var add = e.target.closest("[data-aggiungi]");
    if (add) {
      var id = add.dataset.aggiungi;
      var tpl = document.getElementById("tpl-" + id);
      var box = document.getElementById(id);
      box.appendChild(tpl.content.cloneNode(true));
      var campo = box.lastElementChild.querySelector("input,textarea,select");
      if (campo) campo.focus();
      return;
    }
    var rim = e.target.closest(".rimuovi");
    if (rim) {
      var riga = rim.closest(".riga-din"), contenitore = riga.parentElement;
      if (contenitore.children.length > 1) {
        riga.remove();
      } else {
        riga.querySelectorAll("input").forEach(function (i) {
          if (i.type === "checkbox") i.checked = false;
          else if (i.type === "hidden") i.value = "no";
          else i.value = "";
        });
      }
    }
  });
  // checkbox che scrive "si"/"no" nel campo nascosto accanto (serve per le righe ripetute)
  document.addEventListener("change", function (e) {
    if (e.target.matches("input[data-sync]")) {
      e.target.previousElementSibling.value = e.target.checked ? "si" : "no";
    }
  });
  // scrivendo nel campo "Altro" si seleziona la relativa opzione
  document.addEventListener("input", function (e) {
    var radio = e.target.dataset && e.target.dataset.seleziona;
    if (radio && e.target.value) {
      var r = document.getElementById(radio);
      if (r) r.checked = true;
    }
  });
})();
