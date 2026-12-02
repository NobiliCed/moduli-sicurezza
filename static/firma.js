/* Riquadri di firma a schermo: disegno con dito, penna o mouse; salva un PNG nel campo nascosto */
(function () {
  document.querySelectorAll("[data-firma]").forEach(function (box) {
    var tela = box.querySelector("canvas");
    var campo = box.querySelector("input[type=hidden]");
    var ctx, larghezza = 0, disegna = false, ultimo = null, tracciato = false;

    function prepara() {
      var r = tela.getBoundingClientRect();
      if (Math.round(r.width) === larghezza) return;
      if (tracciato) return;                       // non cancellare una firma già fatta
      larghezza = Math.round(r.width);
      var dpr = window.devicePixelRatio || 1;
      tela.width = Math.round(r.width * dpr);
      tela.height = Math.round(r.height * dpr);
      ctx = tela.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.lineWidth = 2.4;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.strokeStyle = "#0c0b0b";
    }
    function punto(e) {
      var r = tela.getBoundingClientRect();
      return { x: e.clientX - r.left, y: e.clientY - r.top };
    }
    tela.addEventListener("pointerdown", function (e) {
      e.preventDefault();
      tela.setPointerCapture(e.pointerId);
      disegna = true;
      ultimo = punto(e);
      ctx.beginPath();
      ctx.arc(ultimo.x, ultimo.y, ctx.lineWidth / 2, 0, Math.PI * 2);
      ctx.fillStyle = ctx.strokeStyle;
      ctx.fill();
    });
    tela.addEventListener("pointermove", function (e) {
      if (!disegna) return;
      var p = punto(e);
      ctx.beginPath();
      ctx.moveTo(ultimo.x, ultimo.y);
      ctx.lineTo(p.x, p.y);
      ctx.stroke();
      ultimo = p;
    });
    function fine() {
      if (!disegna) return;
      disegna = false;
      tracciato = true;
      campo.value = tela.toDataURL("image/png");
      box.classList.add("firmata");
    }
    tela.addEventListener("pointerup", fine);
    tela.addEventListener("pointercancel", fine);
    box.querySelector("[data-cancella]").addEventListener("click", function () {
      ctx.clearRect(0, 0, tela.width, tela.height);
      campo.value = "";
      tracciato = false;
      box.classList.remove("firmata");
    });
    prepara();
    window.addEventListener("resize", prepara);
  });
})();
