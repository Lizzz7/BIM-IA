/* BIMbo (antes NEXO OBRA) · capa de IA integrada en el panel (lo inyecta nexo.api.http; el index.html del repo no cambia).
   Se engancha a las funciones del panel: pControl, pParte, pValorizaciones, pConfig, resaltar, ir, cargarDatos. */
(function () {
  "use strict";
  const $q = s => document.querySelector(s);
  const e_ = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const sol = x => x == null ? "—" : "S/ " + Number(x).toLocaleString("es-PE", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const num = (x, d = 2) => Number(x).toLocaleString("es-PE", {minimumFractionDigits: d, maximumFractionDigits: d});
  const IA = {aud: null, estado: null, filtro: "", abiertos: {}, narr: {}, parte: null, verTodos: false, dron: null, dronSim: null, dronInf: false, ifc: null, desdeIfc: true};
  const solicitudes = new Map();
  async function pide(ruta, cuerpo) {
    let clave;
    if(ruta === "/api/metrado" && cuerpo && !cuerpo.simular){
      clave = JSON.stringify(cuerpo);
      if(!solicitudes.has(clave)) solicitudes.set(clave,crypto.randomUUID());
      cuerpo = {...cuerpo,request_id:solicitudes.get(clave)};
    }
    const r = await fetch(ruta, cuerpo ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(cuerpo)} : {});
    const j = await r.json().catch(() => ({ok: false, error: "respuesta no válida"}));
    if (!r.ok || j.ok === false) throw new Error(j.error || "HTTP " + r.status);
    if(clave) solicitudes.delete(clave);
    return j;
  }
  const aviso = m => { try { if (typeof toast === "function") toast(m); } catch (_) {} };
  const escribe = () => !IA.estado || IA.estado.puede_escribir;
  const usuario = () => { let u = localStorage.getItem("nexoIA_usuario"); if (!u) { u = prompt("Tu nombre (queda en la bitácora de decisiones):") || "anónimo"; localStorage.setItem("nexoIA_usuario", u); } return u; };

  /* ---------------------------------------------------------------- estilos */
  const css = document.createElement("style");
  css.textContent = `
  [id^="ia"]{--mut:#8291A8}
  [id^="ia"] .inp,[id^="ia"] .ia-txt{border-color:#60739A}
  .ia-badge{display:inline-flex;align-items:center;gap:5px;font-size:10.5px;font-weight:600;letter-spacing:.3px;padding:2px 8px;border-radius:999px;background:linear-gradient(90deg,rgba(229,184,105,.18),rgba(37,99,235,.18));border:1px solid rgba(229,184,105,.5);color:var(--gold)}
  .ia-met{font-size:10px;padding:1px 6px;border-radius:5px;border:1px solid var(--bd2);color:var(--tx2)}
  .ia-met.ml{border-color:#8b5cf6;color:#c4b5fd}.ia-met.det{border-color:var(--cob,#2563eb);color:#93c5fd}
  .ia-chips{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 10px}
  button.ia-chip,button.ia-ej{font:inherit;color:inherit;text-align:start}
  .ia-chip{cursor:pointer;border:1px solid var(--bd2);border-radius:9px;padding:6px 10px;background:var(--elev);min-width:120px}
  .ia-chip.on{border-color:var(--gold);box-shadow:0 0 0 1px var(--gold) inset}
  .ia-chip b{display:block;font-size:15px}.ia-chip span{font-size:11px;color:var(--mut)}
  .ia-h{border-top:1px solid var(--bd);padding:9px 2px}.ia-h:first-child{border-top:0}
  .ia-fila{display:flex;gap:8px;align-items:flex-start}.ia-fila .t{flex:1;min-width:0}
  .ia-acc{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
  .ia-caja{margin-top:8px;padding:10px 12px;border-radius:8px;background:var(--bg);border:1px solid var(--bd);font-size:12.5px;line-height:1.5}
  .ia-caja .lbl{font-size:10.5px;color:var(--mut);text-transform:uppercase;letter-spacing:.4px;margin-top:6px}
  .ia-kv{display:grid;grid-template-columns:auto 1fr;gap:2px 12px;font-size:11.5px;margin-top:4px}.ia-kv div:nth-child(odd){color:var(--mut)}
  .ia-ok{color:#86efac}.ia-mal{color:#fca5a5}
  .ia-txt{width:100%;min-height:74px;resize:vertical;background:var(--bg);color:var(--tx);border:1px solid var(--bd2);border-radius:8px;padding:9px;font:inherit}
  .ia-ej{cursor:pointer;font-size:11px;border:1px dashed var(--bd2);border-radius:999px;padding:2px 9px;color:var(--tx2);background:none}
  .ia-sem{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
  .ia-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin-bottom:10px}
  .ia-kpi{border:1px solid var(--bd2);border-radius:10px;padding:9px 12px;background:var(--elev)}
  .ia-kpi small{display:block;font-size:11px;color:var(--mut)}.ia-kpi b{display:block;font-size:19px;margin:2px 0}.ia-kpi span{font-size:11px;color:var(--tx2)}
  .ia-kpi.ok{border-color:rgba(22,163,74,.6)}.ia-kpi.warn{border-color:rgba(245,158,11,.7)}.ia-kpi.bad{border-color:rgba(220,38,38,.7)}
  .ia-barra{position:relative;display:flex;height:14px;border-radius:7px;overflow:visible;background:var(--bg);border:1px solid var(--bd)}
  .ia-barra i{display:block;height:100%}.ia-barra i:first-child{border-radius:7px 0 0 7px}
  .ia-barra em{position:absolute;top:-4px;bottom:-4px;width:2px;background:var(--gold)}
  .ia-piramide{display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:12px}.ia-piramide div{border:1px solid var(--bd);border-radius:8px;padding:5px 9px;background:var(--bg)}
  .ia-piramide small{display:block;color:var(--mut);font-size:10.5px}.ia-piramide span{color:var(--mut)}
  .ia-mini{display:inline-block;width:60px;height:6px;border-radius:3px;background:var(--bg);border:1px solid var(--bd);vertical-align:middle}.ia-mini i{display:block;height:100%;background:#2563eb;border-radius:3px}
  .ia-chat{max-height:420px;overflow:auto;display:flex;flex-direction:column;gap:8px;padding:4px 2px}
  .ia-msg{display:flex}.ia-msg.yo{justify-content:flex-end}
  .ia-burb{max-width:92%;padding:8px 12px;border-radius:12px;font-size:13px;line-height:1.45;background:var(--elev);border:1px solid var(--bd)}
  .ia-msg.yo .ia-burb{background:rgba(37,99,235,.18);border-color:rgba(37,99,235,.45)}
  .ia-cifras{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}.ia-cifras div{border:1px solid var(--bd2);border-radius:8px;padding:4px 9px}.ia-cifras small{display:block;font-size:10.5px;color:var(--mut)}
  .ia-sim-o{position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:9999;display:flex;align-items:flex-start;justify-content:center;overflow:auto;padding:30px 10px}
  .ia-sim-o[hidden]{display:none}
  .ia-sim{background:var(--card,#111827);color:var(--tx);border:1px solid var(--bd2);border-radius:14px;width:min(980px,100%);padding:0 18px 16px}
  .ia-sim-cinta{margin:0 -18px;padding:7px 18px;background:repeating-linear-gradient(45deg,rgba(229,184,105,.25) 0 12px,rgba(229,184,105,.12) 12px 24px);color:var(--gold);font-weight:700;font-size:12px;letter-spacing:.4px;border-radius:14px 14px 0 0}
  .ia-pasos{display:grid;grid-template-columns:repeat(7,1fr);gap:4px;margin-bottom:12px}
  .ia-pasos button{font:inherit;background:none;cursor:pointer;text-align:center;font-size:11px;padding:6px 2px;border-radius:8px;border:1px solid var(--bd);color:var(--mut)}
  .ia-pasos button span{display:block;font-size:15px;font-weight:700}
  .ia-pasos .on{border-color:var(--gold);color:var(--tx);box-shadow:0 0 0 1px var(--gold) inset}.ia-pasos .ok{color:#86efac;border-color:rgba(22,163,74,.5)}
  .ia-pasos .carga{border-color:var(--gold);color:var(--gold)}
  .ia-sim-c{min-height:300px}
  .ia-rol{margin-left:10px;display:inline-flex;gap:6px;align-items:center;font-size:12px;white-space:nowrap}
  .ia-vista-cinta{position:sticky;top:0;z-index:9998;padding:6px 14px;text-align:center;font-size:12.5px;color:#1f2937;background:repeating-linear-gradient(45deg,#e5b869 0 14px,#f0cd8c 14px 28px)}
  .ia-vista-cinta a{color:#1f2937;font-weight:700;margin-left:10px}
  /* tema global (botones, tarjetas, riel, cabecera, foco): nexo/web/bimbo.css */
  .ia-chip:focus-visible,.ia-ej:focus-visible,.ia-pasos button:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
  @media (hover:hover){.ia-chip:hover,.ia-ej:hover{border-color:var(--gold);color:var(--tx)}}
  /* ===== chat ===== */
  #iaParte h3{text-transform:none;letter-spacing:0;font-size:14px}
  .bb-ven{position:fixed;z-index:9100;display:flex;flex-direction:column;min-width:320px;min-height:260px;max-width:100vw;max-height:100vh;resize:both;overflow:hidden;
    background:linear-gradient(180deg,#141D31,#0E1524);border:1px solid rgba(232,188,110,.4);border-radius:16px;box-shadow:0 30px 80px -20px rgba(0,0,0,.85)}
  .bb-ven.max{left:12px!important;top:12px!important;width:calc(100vw - 24px)!important;height:calc(100vh - 24px)!important;resize:none}
  .bb-ven-bar{display:flex;align-items:center;gap:6px;height:40px;flex:none;padding:0 8px 0 14px;cursor:move;user-select:none;border-bottom:1px solid var(--bd);background:rgba(7,11,20,.45)}
  .bb-ven-tit{font-weight:700;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .bb-ven-b{width:30px;height:30px;border:0;border-radius:8px;background:none;color:var(--tx2);cursor:pointer;font-size:15px}
  .bb-ven-b:hover{background:var(--hover);color:#fff} .bb-ven-b:focus-visible{outline:2px solid var(--gold)}
  .bb-ven-cuerpo{flex:1;min-height:0;overflow:auto;padding:12px;display:flex;flex-direction:column}
  .bb-ven-cuerpo > .card{margin:0!important;border:0;box-shadow:none;background:none;padding:0;flex:1;display:flex;flex-direction:column;min-height:0}
  .bb-ven-cuerpo .bb-chat{flex:1;display:flex;flex-direction:column;min-height:0} .bb-ven-cuerpo .bb-chat .ia-chat{flex:1;max-height:none}
  .bb-ven-cuerpo #iaNube{flex:1;display:flex;flex-direction:column;min-height:0} .bb-ven-cuerpo #iaNubeLienzo{flex:1;height:auto!important;min-height:300px}
  .bb-aqui{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:14px;border-style:dashed}
  @media (prefers-reduced-motion:no-preference){.bb-ven:not([hidden]){animation:bb-ven .22s cubic-bezier(.2,0,0,1)} @keyframes bb-ven{from{opacity:0;transform:translateY(10px) scale(.98)}}}
  .bb-chat{border:1px solid var(--bd);border-radius:14px;background:var(--bg);padding:10px}
  .bb-chat .ia-chat{max-height:460px;padding:4px 4px 8px;scroll-behavior:smooth}
  .ia-msg{gap:8px;align-items:flex-end}
  .bb-av{flex:none;width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font-size:12px;font-weight:800;color:#1a1405;background:linear-gradient(135deg,#E5B869,#F2D49B)}
  .ia-msg.ia .ia-burb{border-bottom-left-radius:4px} .ia-msg.yo .ia-burb{border-bottom-right-radius:4px;background:#1e3a8a;border-color:#2b4fb8;color:#fff}
  .ia-burb{border-radius:14px;padding:9px 13px;box-shadow:0 1px 2px rgba(0,0,0,.2)}
  .bb-escribe{display:inline-flex;gap:4px;align-items:center;height:18px}
  .bb-escribe i{width:7px;height:7px;border-radius:50%;background:var(--gold);opacity:.35}
  .bb-sug{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0 0}
  .bb-sug .ia-ej{font-size:12px;padding:5px 11px;border-style:solid;background:var(--elev)}
  .bb-comp{display:flex;gap:6px;align-items:flex-end;margin-top:8px;padding:6px;border:1px solid #60739A;border-radius:12px;background:var(--surf)}
  .bb-comp:focus-within{border-color:var(--gold);box-shadow:0 0 0 3px rgba(229,184,105,.18)}
  .bb-comp .ia-txt{border:0!important;background:transparent;min-height:40px;padding:8px;outline:none}
  .bb-env{width:38px;height:38px;padding:0;border-radius:50%;display:grid;place-items:center;font-size:17px}
  /* ===== movimiento: solo si el sistema no pide reducirlo ===== */
  @keyframes bb-op{from{opacity:0}}
  @media (prefers-reduced-motion:no-preference){
    .ia-chip:active,.ia-ej:active{transform:scale(.96)}
    .ia-msg.bb-nuevo{animation:bb-msg .2s ease-out both}
    @keyframes bb-msg{from{opacity:0;transform:translateY(6px)}}
    .bb-escribe i{animation:bb-pulso 1s ease-in-out infinite} .bb-escribe i:nth-child(2){animation-delay:.15s} .bb-escribe i:nth-child(3){animation-delay:.3s}
    @keyframes bb-pulso{50%{opacity:1;transform:translateY(-3px)}}
    .ia-sim-o:not([hidden]){animation:bb-op .2s ease-out} .ia-sim-o:not([hidden]) .ia-sim{animation:bb-dlg .25s ease-out}
    @keyframes bb-dlg{from{opacity:0;transform:scale(.98)}}
  }
  @media (prefers-reduced-motion:reduce){.bb-chat .ia-chat{scroll-behavior:auto}}
  .ia-dec{font-size:10.5px;padding:1px 7px;border-radius:999px}.ia-dec.aceptado{background:rgba(22,163,74,.18);color:#86efac}.ia-dec.descartado{background:rgba(148,163,184,.15);color:var(--mut)}
  `;
  document.head.appendChild(css);

  /* diálogo accesible sobre los overlays .ia-sim-o: rol, foco dentro, Escape cierra y devuelve el foco */
  function dialogo(o, cerrar, titulo) {
    const previo = document.activeElement;
    o.setAttribute("role", "dialog"); o.setAttribute("aria-modal", "true"); o.setAttribute("aria-label", titulo);
    const fin = () => { cerrar(); if (previo && previo.focus) previo.focus(); };
    o.onkeydown = ev => { if (ev.key === "Escape") { ev.preventDefault(); fin(); } };
    setTimeout(() => { const f = o.querySelector("input:not([readonly]),button.pri,button"); if (f) f.focus(); }, 0);
    return fin;
  }

  /* ventana flotante (chat, nube de puntos): se arrastra por la barra, se agranda, cambia de tamaño y cierra con Escape.
     Recibe un nodo existente y lo MUEVE adentro (no lo copia): ids, estado y eventos se conservan; al cerrar se devuelve. */
  let zVentana = 9100;
  function ventana(id, titulo, nodo, {ancho = 460, alto = 620, alCerrar, icono = ""} = {}) {
    let v = document.getElementById(id);
    if (!v) {
      v = document.createElement("section"); v.id = id; v.className = "bb-ven"; v.setAttribute("role", "dialog"); v.setAttribute("aria-label", titulo);
      v.innerHTML = `<header class="bb-ven-bar"><span class="bb-ven-tit">${icono} ${e_(titulo)}</span><span style="flex:1"></span>
        <button class="bb-ven-b" type="button" data-max aria-label="Agrandar o restaurar la ventana" title="Agrandar / restaurar">⤢</button>
        <button class="bb-ven-b" type="button" data-cerrar aria-label="Cerrar la ventana ${e_(titulo)}" title="Cerrar (Esc)">✕</button></header><div class="bb-ven-cuerpo"></div>`;
      const w = Math.min(ancho, innerWidth - 24), h = Math.min(alto, innerHeight - 24);
      v.style.cssText = `width:${w}px;height:${h}px;left:${Math.max(12, innerWidth - w - 24)}px;top:${Math.max(12, innerHeight - h - 24)}px`;
      document.body.appendChild(v);
      const bar = v.querySelector(".bb-ven-bar");
      bar.addEventListener("pointerdown", ev => {
        if (ev.target.closest("button")) return;
        const r0 = v.getBoundingClientRect(), dx = ev.clientX - r0.left, dy = ev.clientY - r0.top; bar.setPointerCapture(ev.pointerId);
        const mover = e => { v.style.left = Math.max(0, Math.min(innerWidth - 80, e.clientX - dx)) + "px"; v.style.top = Math.max(0, Math.min(innerHeight - 40, e.clientY - dy)) + "px"; };
        bar.addEventListener("pointermove", mover); bar.addEventListener("pointerup", () => bar.removeEventListener("pointermove", mover), {once: true});
      });
      v.addEventListener("pointerdown", () => { v.style.zIndex = ++zVentana; });
      v.querySelector("[data-max]").onclick = () => v.classList.toggle("max");
      v.addEventListener("keydown", ev => { if (ev.key === "Escape") { ev.stopPropagation(); v._cerrar(); } });
    }
    const cuerpo = v.querySelector(".bb-ven-cuerpo"), origen = {padre: nodo.parentNode, sig: nodo.nextSibling};
    cuerpo.appendChild(nodo);
    v.hidden = false; v.style.zIndex = ++zVentana;
    const previo = document.activeElement;
    v._cerrar = () => { v.hidden = true; if (origen.padre) origen.padre.insertBefore(nodo, origen.sig && origen.sig.parentNode === origen.padre ? origen.sig : null);
      if (alCerrar) alCerrar(); if (previo && previo.focus && document.contains(previo)) previo.focus(); };
    v.querySelector("[data-cerrar]").onclick = () => v._cerrar();
    setTimeout(() => { if (!v.contains(document.activeElement)) (v.querySelector(".bb-ven-cuerpo input:not([type=range]),.bb-ven-cuerpo textarea,.bb-ven-cuerpo button") || v.querySelector("[data-cerrar]")).focus(); }, 0);
    return v;
  }

  /* ---------------------------------------------------------------- contenedores dentro de las páginas existentes */
  function slot(pagina, id, html, antesDe = ".grid") {
    let el = document.getElementById(id);
    if (!el) {
      const pag = $q("#pag-" + pagina); if (!pag) return null;
      el = document.createElement("div"); el.id = id; el.className = "card"; el.style.marginBottom = "14px";
      el.innerHTML = html;
      const ref = pag.querySelector(antesDe); pag.insertBefore(el, ref || pag.firstChild);
    }
    return el;
  }

  /* ================================================================ AUDITOR (página Control) */
  async function cargarAuditoria(forzar) {
    if (IA.aud && !forzar) return IA.aud;
    IA.aud = await pide("/api/ia/auditoria");
    return IA.aud;
  }
  function metodo(h) {
    return h.metodo === "machine learning" ? `<span class="ia-met ml">ML · ${Math.round((h.confianza || 0) * 100)} %</span>` : h.regla[0] === "D" ? `<span class="ia-met det">dron</span>` : `<span class="ia-met det">regla</span>`;
  }
  function sev(h) { return `<span class="tag ${h.severidad === "alta" ? "bad" : h.severidad === "media" ? "warn" : ""}">${h.severidad}</span>`; }

  async function pintarAuditoria() {
    const box = slot("control", "iaAuditoria", `<div class="fila" style="margin:0;justify-content:space-between;gap:10px;flex-wrap:wrap">
        <h3 style="margin:0">Auditoría previa al cierre de la valorización <span class="ia-badge">✦ IA</span></h3>
        <span class="nota" id="iaAudMeta" style="margin:0"></span></div><div id="iaAudCuerpo"><div class="vacio">Auditando el modelo…</div></div>`);
    if (!box) return;
    let a;
    try { a = await cargarAuditoria(); } catch (err) { $q("#iaAudCuerpo").innerHTML = `<div class="vacio">No se pudo auditar: ${e_(err.message)}</div>`; return; }
    const pend = a.hallazgos.filter(h => !h.decision || h.decision.decision === "pendiente").length;
    $q("#iaAudMeta").innerHTML = `Datos v.${e_(a.version_datos)} · ${a.hallazgos.length} hallazgos · ${pend} sin revisar · <a href="#" id="iaRe">recalcular</a>`;
    $q("#iaRe").onclick = ev => { ev.preventDefault(); IA.aud = null; pintarAuditoria(); };
    const reglas = Object.entries(a.resumen);
    const sobre = a.hallazgos.filter(h => (h.impacto_soles || 0) > 0).reduce((s, h) => s + h.impacto_soles, 0);
    let h = `<div class="ia-chips">
      <button type="button" class="ia-chip ${IA.filtro ? "" : "on"}" aria-pressed="${!IA.filtro}" data-f=""><b>${sol(sobre)}</b><span>costo directo en riesgo (sobremedición)</span></button>` +
      reglas.map(([k, r]) => `<button type="button" class="ia-chip ${IA.filtro === k ? "on" : ""}" aria-pressed="${IA.filtro === k}" data-f="${k}"><b>${r.n} <small style="font-size:11px;font-weight:400">${k}</small></b><span>${e_(r.nombre)}${r.impacto_soles ? " · " + sol(r.impacto_soles) : ""}</span></button>`).join("") + `</div>`;
    const lista = a.hallazgos.filter(x => !IA.filtro || x.regla === IA.filtro);
    const vis = IA.verTodos ? lista : lista.slice(0, 12);
    h += vis.map(x => filaHallazgo(x)).join("") || '<div class="vacio">Sin hallazgos.</div>';
    if (lista.length > vis.length) h += `<div style="text-align:center;margin-top:8px"><button class="btn sm" id="iaMas">Ver los ${lista.length} hallazgos</button></div>`;
    if (a.modelos && a.modelos.ML1) h += tarjetaModelo(a.modelos.ML1);
    $q("#iaAudCuerpo").innerHTML = h;
    box.querySelectorAll(".ia-chip").forEach(c => c.onclick = () => { IA.filtro = c.dataset.f; IA.verTodos = false; pintarAuditoria(); });
    if ($q("#iaMas")) $q("#iaMas").onclick = () => { IA.verTodos = true; pintarAuditoria(); };
    box.querySelectorAll("[data-acc]").forEach(b => b.onclick = () => accion(b.dataset.acc, b.dataset.id));
  }

  function filaHallazgo(x) {
    const d = x.decision && x.decision.decision !== "pendiente" ? `<span class="ia-dec ${x.decision.decision}">${x.decision.decision} · ${e_(x.decision.usuario)}</span>` : "";
    const n = IA.narr[x.id];
    let det = "";
    if (IA.abiertos[x.id]) {
      const v = x.evidencia.valores, kv = Object.entries(v).filter(([, y]) => typeof y !== "object" || y === null)
        .map(([k, y]) => `<div>${e_(k)}</div><div>${e_(typeof y === "number" ? num(y, Math.abs(y) < 10 ? 4 : 2) : y)}</div>`).join("");
      const extra = Object.entries(v).filter(([, y]) => y && typeof y === "object")
        .map(([k, y]) => `<div class="lbl">${e_(k)}</div><div style="font-size:11.5px">${Array.isArray(y) ? y.map(z => e_(typeof z === "object" ? JSON.stringify(z) : z)).join("<br>") : e_(JSON.stringify(y))}</div>`).join("");
      det = `<div class="ia-caja">${n ? narracion(n) : `<div class="nota" style="margin:0">Pulsa «Redactar observación» para que la IA la escriba a partir de esta evidencia.</div>`}
        <div class="lbl">Trazabilidad</div><div class="ia-kv"><div>Fuente</div><div>${e_(x.evidencia.fuente)}</div><div>Fórmula</div><div>${e_(x.evidencia.formula)}</div>
        <div>Elementos</div><div>${x.elementos.length} (${x.elementos.slice(0, 6).join(", ")}${x.elementos.length > 6 ? "…" : ""})</div>${kv}</div>${extra}</div>`;
    }
    return `<div class="ia-h"><div class="ia-fila">${sev(x)}<div class="t"><div>${e_(x.titulo)}</div>
      <div class="nota" style="margin:2px 0 0">${metodo(x)} ${e_(x.regla)} · ${e_(x.nombre)}${x.partidas.length ? " · " + x.partidas.map(e_).join(", ") : ""} ${d}</div></div>
      <div style="text-align:right;white-space:nowrap"><b>${x.impacto_soles == null ? "" : sol(x.impacto_soles)}</b></div></div>
      <div class="ia-acc"><button class="btn sm" data-acc="3d" data-id="${x.id}">Ver en 3D</button>
      <button class="btn sm" data-acc="det" data-id="${x.id}">${IA.abiertos[x.id] ? "Ocultar" : "Evidencia"}</button>
      <button class="btn sm" data-acc="narrar" data-id="${x.id}">✦ Redactar observación</button>
      ${escribe() ? `<button class="btn sm" data-acc="aceptado" data-id="${x.id}">Aceptar en expediente</button>
      <button class="btn sm" data-acc="descartado" data-id="${x.id}">Descartar</button>` : ""}</div>${det}</div>`;
  }

  function narracion(n) {
    const v = n.verificacion, tot = v.numeros.length;
    const sello = n.origen === "llm" ? `<span class="ia-ok">✔ redactado por ${e_(n.proveedor)} · ${e_(n.modelo)}</span>` : `<span>redacción por plantilla (${e_(n.origen)})</span>`;
    const chk = v.ok ? `<span class="ia-ok">✔ ${tot} número${tot === 1 ? "" : "s"} verificado${tot === 1 ? "" : "s"} contra la evidencia</span>` : `<span class="ia-mal">✘ sin respaldo: ${v.sin_respaldo.map(e_).join(", ")}</span>`;
    return `<div class="lbl" style="margin-top:0">Observación</div><div>${e_(n.observacion)}</div>
      <div class="lbl">Acción</div><div>${e_(n.accion)}</div>
      <div class="lbl">Responsable</div><div>${e_(n.responsable)} · ${n.afecta_valorizacion ? "afecta la valorización" : "no afecta el monto a valorizar"}</div>
      <div class="nota">${sello} · ${chk}${n.cache ? " · desde caché" : ""} · entrada ${e_(n.huella_entrada)}</div>`;
  }

  function tarjetaModelo(m) {
    return `<div class="ia-caja" style="margin-top:14px"><b>Modelo de ML · segunda opinión geométrica</b> <span class="ia-met ml">${e_(m.modelo)}</span>
      <div class="ia-kv"><div>Aprende</div><div>${e_(m.objetivo)} a partir de ${e_(m.entrada)}</div>
      <div>Validación</div><div>${e_(m.validacion)}</div>
      <div>Resultado</div><div>exactitud ${num(m.exactitud * 100, 1)} % · F1 macro ${num(m.f1_macro, 3)} · ${m.n_elementos} elementos · ${m.n_clases} clases</div>
      <div>Más importa</div><div>${m.importancia_variables.slice(0, 5).map(([k, v]) => `${e_(k)} ${num(v * 100, 1)} %`).join(" · ")}</div>
      <div>Confusiones</div><div>${m.confusiones.map(([k, v]) => `${e_(k)} (${v})`).join(" · ")}</div>
      <div>Umbral</div><div>se reporta solo si P(otro grupo) ≥ ${num(m.umbral_hallazgo * 100, 0)} %; ALI↔LMA no se reporta (mismo sólido en Revit)</div>
      <div>Entrenado</div><div>${e_(m.entrenado)} · datos v.${e_(m.version_datos)}</div></div></div>`;
  }

  async function accion(acc, id) {
    const x = IA.aud.hallazgos.find(h => h.id === id); if (!x) return;
    if (acc === "3d") { ir("visor"); resaltar(x.elementos, x.regla + " · " + x.titulo.slice(0, 60)); return; }
    if (acc === "det") { IA.abiertos[id] = !IA.abiertos[id]; return pintarAuditoria(); }
    if (acc === "narrar") {
      IA.abiertos[id] = true; aviso("La IA está redactando la observación…");
      try { IA.narr[id] = await pide("/api/ia/narrar", {id}); } catch (err) { alert("No se pudo redactar: " + err.message); }
      return pintarAuditoria();
    }
    if (acc === "aceptado" || acc === "descartado") {
      const motivo = acc === "descartado" ? prompt("Motivo para descartar (queda en la bitácora):") : (IA.narr[id]?.observacion || "");
      if (acc === "descartado" && motivo === null) return;
      try { await pide("/api/ia/decision", {id, decision: acc, motivo, usuario: usuario()}); IA.aud = null; IA.costos = null; await pintarAuditoria(); aviso("Decisión registrada en la bitácora"); }
      catch (err) { alert(err.message); }
    }
  }

  /* ================================================================ PARTE DIARIO ASISTIDO · chat de obra y costos */
  const EJEMPLOS = ["Hoy se vació columnas y placas del piso 3 sector A", "Encofrado de vigas del 2do piso, lado B, al 50%",
    "¿Cuánto llevamos valorizado este mes?", "¿Vamos atrasados?", "¿Cuánto hay en riesgo?", "¿Qué capítulo tiene mayor saldo pendiente?"];
  IA.chat = [];
  function pintarParte() {
    const box = slot("parte", "iaParte", `<div class="fila" style="margin:0 0 10px;justify-content:space-between;align-items:center">
        <div style="display:flex;gap:10px;align-items:center"><span class="bb-av" aria-hidden="true" style="width:34px;height:34px;font-size:14px">B</span>
          <div><h3 style="margin:0">BIMbo · parte diario y costos</h3><div class="nota" style="margin:0">Cuéntame el avance o pregúntame por la plata de la obra</div></div></div>
        <span style="display:flex;gap:8px;align-items:center"><label class="nota" style="margin:0">Fecha del parte <input type="date" class="inp" id="iaFecha"></label>
          <button class="btn sm" type="button" id="iaChatVent" title="Abrir el chat en una ventana flotante">⧉ Ventana</button></span></div>
      <div class="bb-chat"><div class="ia-chat" id="iaChat" role="log" aria-live="polite" aria-label="Conversación con BIMbo"><div class="ia-msg ia"><span class="bb-av" aria-hidden="true">B</span><div class="ia-burb">¡Hola! Soy <b>BIMbo</b>. Dime qué se hizo hoy, por ejemplo «vaciamos las columnas del 2do piso, lado A», y lo convierto en metrado y soles listos para registrar.
        También respondo de costos: valorizado del mes, presupuesto, saldo de una partida (04.05.01), atraso o lo que está en riesgo.</div></div></div>
      <div class="bb-sug" aria-label="Ejemplos">${EJEMPLOS.map((t, i) => `<button type="button" class="ia-ej" data-i="${i}">${e_(t)}</button>`).join("")}</div>
      <div class="bb-comp"><textarea class="ia-txt" id="iaTexto" aria-label="Parte diario o pregunta de costos" rows="1" style="flex:1" placeholder="Escribe el avance o una pregunta…  (Enter envía · Shift+Enter, nueva línea)"></textarea>
        ${"webkitSpeechRecognition" in window ? '<button class="btn bb-env" id="iaVoz" title="Dictar" aria-label="Dictar el parte">🎤</button>' : ""}<button class="btn pri bb-env" id="iaInterp" title="Enviar" aria-label="Enviar">➤</button></div></div>`, ".grid");
    if (!box || box.dataset.listo) return;
    box.dataset.listo = 1;
    $q("#iaFecha").value = (typeof S !== "undefined" && S.diaSel) || corte();
    box.querySelectorAll(".ia-ej").forEach(x => x.onclick = () => enviar(EJEMPLOS[+x.dataset.i]));
    $q("#iaInterp").onclick = () => enviar();
    $q("#iaChatVent").onclick = () => $q("#bbVenChat") && !$q("#bbVenChat").hidden ? $q("#bbVenChat")._cerrar() : abrirChat();
    $q("#iaTexto").onkeydown = ev => { if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); enviar(); } };
    $q("#iaTexto").oninput = ev => { const t = ev.target; t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 140) + "px"; };
    if ($q("#iaVoz")) $q("#iaVoz").onclick = () => { const r = new webkitSpeechRecognition(); r.lang = "es-PE"; r.onresult = ev => enviar(ev.results[0][0].transcript); r.start(); aviso("Escuchando…"); };
  }

  function abrirChat() {                         // el chat del parte diario en su propia ventana (lo usa también el robot)
    if (!$q("#iaParte")) pintarParte();
    const card = $q("#iaParte"); if (!card) return;
    let ph = $q("#iaChatAqui");
    if (!ph) { ph = document.createElement("div"); ph.id = "iaChatAqui"; ph.className = "card bb-aqui"; card.parentNode.insertBefore(ph, card); }
    ph.innerHTML = `<span>💬 El chat de BIMbo está abierto en su ventana.</span><button class="btn sm" type="button">Traerlo aquí</button>`; ph.hidden = false;
    const v = ventana("bbVenChat", "BIMbo · parte diario y costos", card, {ancho: 480, alto: Math.min(720, innerHeight - 40), icono: "💬",
      alCerrar: () => { ph.hidden = true; $q("#iaChatVent").textContent = "⧉ Ventana"; }});
    ph.querySelector("button").onclick = () => v._cerrar();
    card.classList.add("bb-en-ven"); $q("#iaChatVent").textContent = "⇲ Volver a la página";
    const c = $q("#iaChat"); if (c) c.scrollTop = c.scrollHeight;
    setTimeout(() => $q("#iaTexto").focus(), 50);
  }

  async function enviar(t) {
    const texto = (t ?? $q("#iaTexto").value).trim(); if (!texto) return;
    $q("#iaTexto").value = ""; $q("#iaTexto").style.height = "";
    IA.chat.push({rol: "yo", texto}, {rol: "ia", cargando: true});
    pintarChat();
    const m = IA.chat[IA.chat.length - 1];
    try { m.r = await pide("/api/ia/parte", {texto, fecha: $q("#iaFecha").value, corte: corte()}); }
    catch (err) { m.error = err.message; }
    m.cargando = false; pintarChat();
  }

  function burbujaParte(p, k, sim, ultimo) {
    let h = "";
    if (p.resumen.length) h += `<div>Entendí ${p.resumen.length === 1 ? "este trabajo" : `estos ${p.resumen.length} trabajos`}; las cantidades salen del modelo (saldo de cada elemento × %):</div>`;
    h += p.resumen.map((r, i) => `<div class="ia-caja"><div class="ia-fila"><div class="t"><b>${e_(r.paquete)} · sector ${e_(r.sector)} · ${e_(r.clase)} · ${num(r.porcentaje, 0)} %</b>
        <div class="nota" style="margin:2px 0 0">${r.grupos.map(e_).join(", ")} · ${r.n_elementos} elementos${r.sin_saldo ? ` · ${r.sin_saldo} ya completos` : ""}</div></div>
        <button class="btn sm" data-ver="${k}:${i}">Ver en 3D</button></div>
        <table style="margin-top:6px"><tbody>${r.partidas.map(x => `<tr><td>${e_(x.item)} <span class="nota">${e_(x.desc)}</span></td><td class="n">${num(x.cantidad, 3)} ${e_(x.und)}</td><td class="n">${sol(x.monto)}</td></tr>`).join("")}</tbody></table></div>`).join("");
    if (p.intencion.dudas && p.intencion.dudas.length) h += `<div style="margin-top:6px">${p.intencion.dudas.map(d => `<div>• ${e_(d)}</div>`).join("")}</div>`;
    const sug = p.intencion.sugerencias || [];
    if (sug.length) h += `<div class="nota" style="margin:6px 0 2px">¿Quisiste decir…?</div><div class="fila" style="margin:0;gap:6px;flex-wrap:wrap">${sug.map(s => `<button type="button" class="ia-ej" data-sug="${e_(s)}">${e_(s)}</button>`).join("")}</div>`;
    if (!p.resumen.length && !(p.intencion.dudas || []).length) h += "<div>No encontré trabajos que registrar en ese texto.</div>";
    if (p.problemas.length) h += `<div class="ia-mal">${p.problemas.map(e_).join("<br>")}</div>`;
    if (sim) h += `<div class="ia-caja"><div class="lbl" style="margin-top:0">Validación del sistema (no se guardó)</div>
        <div>${sim.aplicados.length} valores aceptados · ${sim.rechazados.length} rechazados</div>
        ${sim.alertas.length ? `<div class="ia-mal">${sim.alertas.slice(0, 8).map(e_).join("<br>")}</div>` : '<div class="ia-ok">✔ sin alertas de mayor metrado</div>'}
        ${sim.rechazados.slice(0, 5).map(r => `<div class="ia-mal">${e_(r.id)} ${e_(r.item)}: ${e_(r.motivo)}</div>`).join("")}</div>`;
    if (p.registros.length) {
      const v = bruta(p.monto_total);
      h += `<div class="fila" style="margin-top:8px;gap:8px;justify-content:flex-end;flex-wrap:wrap"><b style="flex:1">Costo directo ${sol(p.monto_total)} · con GG, utilidad e IGV ${sol(v)} · ${p.registros.length} valores</b>`;
      if (p.registrado) h += `<span class="ia-ok">✔ registrado</span>`;
      else if (ultimo) h += `<button class="btn sm" data-sim="${k}">Validar con el sistema</button>${!escribe() ? "" : `<button class="btn sm pri" data-reg="${k}">Registrar ${e_(fmtD(p.fecha))}</button>`}`;
      h += "</div>";
    }
    return h + `<div class="nota" style="margin:4px 0 0">${e_(p.origen === "llm" ? p.proveedor + " · " + p.modelo : "intérprete " + p.origen)}</div>`;
  }

  function burbujaConsulta(r) {
    const org = r.origen === "llm" ? `${r.proveedor} · ${r.modelo}` : r.origen;
    const ver = r.origen === "llm" && r.verificacion && r.verificacion.ok ? ` · <span class="ia-ok">✔ cifras verificadas</span>` : "";
    return `<div>${e_(r.texto)}</div>${r.cifras.length ? `<div class="ia-cifras">${r.cifras.map(c => `<div><small>${e_(c.etiqueta)}</small><b>${sol(c.valor)}</b></div>`).join("")}</div>` : ""}
      <div class="nota" style="margin:4px 0 0">al ${e_(fmtD(r.corte))} · ${e_(org)}${ver} · <a href="#" data-ircostos>ver costos</a></div>`;
  }

  function pintarChat() {
    const c = $q("#iaChat"); if (!c) return;
    const ultParte = IA.chat.map((m, i) => m.r && m.r.tipo === "parte" ? i : -1).reduce((a, b) => Math.max(a, b), -1);
    const nuevo = k => (m => { if (m._visto) return ""; if (!m.cargando) m._visto = true; return " bb-nuevo"; })(IA.chat[k]);
    c.innerHTML = c.firstElementChild.outerHTML + IA.chat.map((m, k) => m.rol === "yo" ? `<div class="ia-msg yo${nuevo(k)}"><div class="ia-burb">${e_(m.texto)}</div></div>`
      : `<div class="ia-msg ia${m.cargando ? " bb-nuevo" : nuevo(k)}"><span class="bb-av" aria-hidden="true">B</span><div class="ia-burb">${m.cargando ? '<span class="bb-escribe" role="status" aria-label="BIMbo está escribiendo"><i></i><i></i><i></i></span>' : m.error ? `<span class="ia-mal">No pude procesarlo: ${e_(m.error)} Intenta de nuevo o reformula el mensaje.</span>`
        : m.r.tipo === "consulta" ? burbujaConsulta(m.r) : burbujaParte(m.r, k, m.sim, k === ultParte)}</div></div>`).join("");
    c.scrollTop = c.scrollHeight;
    c.querySelectorAll("[data-sug]").forEach(b => b.onclick = () => enviar(b.dataset.sug));
    c.querySelectorAll("[data-ircostos]").forEach(b => b.onclick = ev => { ev.preventDefault(); ir("valorizaciones"); });
    c.querySelectorAll("[data-ver]").forEach(b => b.onclick = () => { const [k, i] = b.dataset.ver.split(":").map(Number), r = IA.chat[k].r.resumen[i]; ir("visor"); resaltar(r.elementos, `${r.paquete} ${r.sector} · ${r.clase}`); });
    c.querySelectorAll("[data-sim]").forEach(b => b.onclick = async () => { const m = IA.chat[+b.dataset.sim];
      try { m.sim = await pide("/api/metrado", {fecha: m.r.fecha, simular: true, registros: m.r.registros}); pintarChat(); } catch (err) { alert(err.message); } });
    c.querySelectorAll("[data-reg]").forEach(b => b.onclick = async () => { const m = IA.chat[+b.dataset.reg], p = m.r;
      try { m.sim = m.sim || await pide("/api/metrado", {fecha: p.fecha, simular: true, registros: p.registros}); pintarChat(); } catch (err) { return alert(err.message); }
      if (m.sim.rechazados.length) return alert(`No se puede registrar: ${m.sim.rechazados.length} valor(es) no pasan la validación. Corrige el texto y vuelve a enviarlo.`);
      if (!confirm(`Registrar ${p.registros.length} valores (${sol(p.monto_total)} de costo directo) con fecha ${fmtD(p.fecha)}?${m.sim.alertas.length ? `\n\n⚠ ${m.sim.alertas.length} alerta(s) de mayor metrado:\n${m.sim.alertas.slice(0, 3).join("\n")}` : ""}`)) return;
      try { const r = await pide("/api/metrado", {fecha: p.fecha, simular: false, registros: p.registros, origen: "ia-parte-diario"});
        p.registrado = true; m.sim = null; IA.aud = null; IA.costos = null;
        IA.chat.push({rol: "ia", r: {tipo: "consulta", texto: `Registrado: ${r.aplicados.length} valores por ${sol(r.monto_cd)} de costo directo. Queda en la bitácora con el texto original.`, cifras: [], corte: p.fecha, origen: "registro"}});
        pintarChat(); S.diaSel = p.fecha; await cargarDatos(); } catch (err) { alert("No se pudo registrar: " + err.message); } });
  }

  /* valorización con el pie de presupuesto del panel (mismo redondeo que totalVz) */
  const r2_ = x => Math.round((x + Math.sign(x) * 1e-9) * 100) / 100;
  function bruta(cd) { const p = (typeof S !== "undefined" && S.datos && S.datos.pie) || {}; cd = r2_(cd || 0); const sub = r2_(cd + r2_(cd * (p.gg || 0)) + r2_(cd * (p.ut || 0))); return r2_(sub + r2_(sub * (p.igv || 0))); }

  /* ================================================================ SEMÁFORO (Valorizaciones) */
  async function pintarSemaforo() {
    const box = slot("valorizaciones", "iaSemaforo", `<div class="ia-sem" id="iaSemC"><span class="nota">Auditando…</span></div>`);
    if (!box) return;
    try {
      const a = await cargarAuditoria();
      const pend = a.hallazgos.filter(h => !h.decision || h.decision.decision === "pendiente"), alta = pend.filter(h => h.severidad === "alta");
      const acept = a.hallazgos.filter(h => h.decision && h.decision.decision === "aceptado");
      const enJuego = pend.reduce((s, h) => s + Math.max(0, h.impacto_soles || 0), 0);
      const color = alta.length ? "bad" : pend.length ? "warn" : "ok";
      $q("#iaSemC").innerHTML = `<span class="ia-badge">✦ IA</span><span class="tag ${color}" style="font-size:12px;padding:3px 10px">${alta.length ? "No cerrar todavía" : pend.length ? "Cerrar con observaciones" : "Listo para cerrar"}</span>
        <span>${alta.length} críticos · ${pend.length} sin revisar · <b>${sol(enJuego)}</b> en observación · ${acept.length} aceptados para el expediente</span><span style="flex:1"></span>
        <button class="btn sm" id="iaIrCtrl">Revisar en Control</button>`;
      $q("#iaIrCtrl").onclick = () => ir("control");
    } catch (err) { $q("#iaSemC").innerHTML = `<span class="nota">${e_(err.message)}</span>`; }
  }

  /* ================================================================ CONTROL DE COSTOS (Valorizaciones) */
  async function pintarCostos() {
    const box = slot("valorizaciones", "iaCostos", `<div class="fila" style="margin:0 0 10px;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <h3 style="margin:0">Costos y presupuesto <span class="ia-badge">✦ IA</span></h3>
        <span class="fila" style="margin:0;gap:6px"><button class="btn sm pri" id="iaSimular">▶ Simular flujo paso a paso</button>
        <a class="btn sm" href="/api/ia/export/powerbi.zip" download>⬇ Power BI</a></span></div><div id="iaCostosC"><div class="vacio">Calculando…</div></div>`, ".grid");
    if (!box) return;
    $q("#iaSimular").onclick = abrirSimulacion;
    let c;
    try { c = IA.costos && IA.costos.corte === corte() ? IA.costos : (IA.costos = await pide("/api/ia/costos?corte=" + encodeURIComponent(corte()))); }
    catch (err) { $q("#iaCostosC").innerHTML = `<div class="vacio">${e_(err.message)}</div>`; return; }
    const b = c.presupuesto, d = c.dron, ha = c.hallazgos || {}, cd = b.cd || 1;
    const conf = d ? d.confirmado : 0, riesgo = d ? d.en_riesgo : 0, resto = Math.max(0, c.valorizado - conf - riesgo);
    const pc = x => (100 * x / cd).toFixed(2) + "%";
    const spiCls = c.spi == null ? "" : c.spi >= 1 ? "ok" : c.spi >= 0.9 ? "warn" : "bad";
    let h = `<div class="ia-kpis">
      <div class="ia-kpi"><small>Presupuesto total</small><b>${sol(b.bruta)}</b><span>costo directo ${sol(b.cd)}</span></div>
      <div class="ia-kpi"><small>Valorizado al ${e_(fmtD(c.corte))}</small><b>${sol(c.valorizado)}</b><span>${num(c.avance_pct, 1)} % · programado ${num(c.programado_pct, 1)} %</span></div>
      <div class="ia-kpi ${spiCls}"><small>SPI</small><b>${c.spi == null ? "—" : num(c.spi, 2)}</b><span>${e_(c.estado_plazo || "sin programado")}</span></div>
      <div class="ia-kpi ${riesgo ? "bad" : ""}"><small>En riesgo (dron)</small><b>${sol(riesgo)}</b><span>${d ? `${d.n_alertas} registrados que no se ven` : "sin escaneo"}</span></div>
      <div class="ia-kpi"><small>Por valorizar (dron)</small><b>${sol(d ? d.por_valorizar : null)}</b><span>${d ? "visto y sin registrar" : "sube un vuelo o simula"}</span></div>
      <div class="ia-kpi ok"><small>Neto recomendado</small><b>${sol(c.neto_recomendado)}</b><span>con GG, UT e IGV ${sol(c.valorizacion_neta.bruta)}</span></div></div>
      <div class="ia-barra" title="Sobre el costo directo del presupuesto">
        <i style="width:${pc(conf)};background:#16a34a" title="Confirmado por dron ${sol(conf)}"></i><i style="width:${pc(resto)};background:#2563eb" title="Valorizado sin verificar ${sol(resto)}"></i><i style="width:${pc(riesgo)};background:#dc2626" title="En riesgo ${sol(riesgo)}"></i>
        <em style="left:${pc(c.programado)}" title="Programado ${sol(c.programado)}"></em></div>
      <div class="nota" style="margin:4px 0 10px"><span style="color:#16a34a">■</span> confirmado por dron ${sol(conf)} · <span style="color:#2563eb">■</span> valorizado sin verificar ${sol(resto)} · <span style="color:#dc2626">■</span> en riesgo ${sol(riesgo)} · │ programado ${sol(c.programado)} · saldo por ejecutar ${sol(c.saldo)}</div>
      <div class="ia-piramide">${[["Costo directo", b.cd], [`Gastos generales ${num(b.pct.gg * 100, 0)} %`, b.gg], [`Utilidad ${num(b.pct.ut * 100, 0)} %`, b.ut], ["Subtotal", b.subtotal], [`IGV ${num(b.pct.igv * 100, 0)} %`, b.igv], ["Total", b.bruta]]
        .map(([k, v], i) => `${i ? "<span>→</span>" : ""}<div><small>${k}</small><b>${sol(v)}</b></div>`).join("")}</div>
      <div class="nota" style="margin:6px 0 10px">BIM 5D: <b>${num(c.modelo.pct_modelo, 1)} %</b> del costo directo sale de ${c.modelo.elementos} elementos del modelo de Revit (${c.modelo.partidas_modelo} partidas con elementos, ${c.modelo.partidas_global} globales)${c.cambio_version ? ` · versión ${e_(c.cambio_version.version)} vs ${e_(c.cambio_version.version_anterior)}: <b>${c.cambio_version.diferencia >= 0 ? "+" : ""}${sol(c.cambio_version.diferencia)}</b> en ${c.cambio_version.cambios.length} partidas` : ""}${ha.n_pendientes ? ` · auditoría: ${ha.n_pendientes} hallazgos sin revisar (${sol(ha.pendiente)})` : ""}.</div>
      <table><thead><tr><th>Capítulo</th><th class="n">Presupuesto</th><th class="n">Valorizado</th><th class="n">Avance</th><th class="n">Saldo</th><th class="n">En riesgo</th></tr></thead><tbody>${c.por_capitulo.map(x => `<tr><td>${e_(x.capitulo)} ${e_(x.nombre)}</td><td class="n">${sol(x.presupuesto)}</td><td class="n">${sol(x.valorizado)}</td>
        <td class="n"><span class="ia-mini"><i style="width:${Math.min(100, x.avance_pct)}%"></i></span> ${num(x.avance_pct, 1)} %</td><td class="n">${sol(x.saldo)}</td><td class="n ${x.en_riesgo ? "ia-mal" : ""}">${x.en_riesgo ? sol(x.en_riesgo) : "—"}</td></tr>`).join("")}</tbody></table>
      <div class="nota">Mismas fórmulas que el panel: valorizado = metrado registrado × P.U.; programado = cronograma (lunes a sábado). Neto recomendado = valorizado − en riesgo − hallazgos aceptados.</div>`;
    $q("#iaCostosC").innerHTML = h;
  }

  /* ================================================================ SIMULACIÓN PASO A PASO (no guarda nada) */
  const SIM = {r: null, i: 0, auto: null};
  function abrirSimulacion() {
    let o = $q("#iaSimO");
    if (!o) { o = document.createElement("div"); o.id = "iaSimO"; o.className = "ia-sim-o"; document.body.appendChild(o); }
    o.innerHTML = `<div class="ia-sim"><div class="ia-sim-cinta">SIMULACIÓN · nada se guarda: ni registros, ni escaneos, ni bitácora</div>
      <div class="fila" style="margin:10px 0;gap:8px;flex-wrap:wrap;align-items:center"><b style="flex:1">Del vuelo del dron a la valorización</b>
        <label class="nota" style="margin:0">Fecha de corte <input type="date" class="inp" id="iaSimCorte" value="${e_(IA.simCorte || corte())}"></label>
        <button class="btn sm pri" id="iaSimIr">Simular</button><button class="btn sm" id="iaSimX">Cerrar</button></div>
      <div class="ia-pasos" id="iaSimPasos"></div><div id="iaSimC" class="ia-sim-c"><div class="vacio">Elige la fecha de corte y pulsa «Simular». El sistema genera una nube de puntos como la de un vuelo real (con 2 registros falsos sembrados) y recorre la cadena completa.</div></div>
      <div class="fila" style="margin:10px 0 0;gap:6px;justify-content:flex-end"><button class="btn sm" id="iaSimAnt">◀ Anterior</button><button class="btn sm" id="iaSimAuto">▶ Auto</button><button class="btn sm pri" id="iaSimSig">Siguiente ▶</button></div></div>`;
    o.hidden = false;
    const cerrarSim = dialogo(o, () => { clearInterval(SIM.auto); pararEtapas(); o.hidden = true; }, "Simulación paso a paso");
    $q("#iaSimX").onclick = cerrarSim;
    $q("#iaSimIr").onclick = correrSimulacion;
    $q("#iaSimAnt").onclick = () => irPaso(SIM.i - 1);
    $q("#iaSimSig").onclick = () => irPaso(SIM.i + 1);
    // Auto: primero la obra construyéndose (paso 1, hasta el corte) y luego un paso cada 6 s
    $q("#iaSimAuto").onclick = () => { clearInterval(SIM.auto); if (!SIM.r) return; ET.autoPlay = true; irPaso(0);
      SIM.auto = setInterval(() => { if (SIM.i === 0 && (ET.timer || ET.autoPlay)) return; if (SIM.i >= 6) clearInterval(SIM.auto); else irPaso(SIM.i + 1); }, 6000); };
    if (SIM.r) irPaso(SIM.i); else pasosBarra(-1);
  }
  const TIT = ["Vuelo del dron", "Nube → elementos", "Elementos → partidas", "Metrado", "Soles", "Alertas", "Valorización"];
  function pasosBarra(act, cargando) {
    $q("#iaSimPasos").innerHTML = TIT.map((t, i) => `<button type="button" class="${i === act ? "on" : i < act ? "ok" : ""} ${cargando === i ? "carga" : ""}" ${i === act ? 'aria-current="step"' : ""} data-p="${i}"><span>${i + 1}</span>${t}</button>`).join("");
    $q("#iaSimPasos").querySelectorAll("[data-p]").forEach(x => x.onclick = () => SIM.r && irPaso(+x.dataset.p));
  }
  async function correrSimulacion() {
    clearInterval(SIM.auto); SIM.r = null; IA.simCorte = $q("#iaSimCorte").value || corte();
    let k = 0; pasosBarra(-1, 0);
    const anim = setInterval(() => { k = (k + 1) % 7; pasosBarra(-1, k); }, 1500);
    $q("#iaSimC").innerHTML = '<div class="vacio">Volando, alineando la nube, midiendo cada elemento y valorizando… (≈30 s)</div>';
    try { SIM.r = await pide("/api/ia/simulacion", {corte: IA.simCorte}); clearInterval(anim); irPaso(0); }
    catch (err) { clearInterval(anim); pasosBarra(-1); $q("#iaSimC").innerHTML = `<div class="vacio">${e_(err.message)}</div>`; }
  }
  const fila = (k, v) => `<div>${k}</div><div>${v}</div>`;
  const grande = L => `<div class="ia-kpis">${L.map(([k, v, s, cls]) => `<div class="ia-kpi ${cls || ""}"><small>${k}</small><b>${v}</b><span>${s || ""}</span></div>`).join("")}</div>`;
  const vz = v => `<div class="ia-piramide">${[["Costo directo", v.cd], ["Gastos generales", v.gg], ["Utilidad", v.ut], ["Subtotal", v.subtotal], ["IGV", v.igv], ["Total", v.bruta]].map(([k, x], i) => `${i ? "<span>→</span>" : ""}<div><small>${k}</small><b>${sol(x)}</b></div>`).join("")}</div>`;
  function irPaso(i) {
    if (!SIM.r) return; SIM.i = Math.max(0, Math.min(6, i)); pasosBarra(SIM.i);
    const p = SIM.r.pasos[SIM.i], d = p.datos;
    let h = `<h3 style="margin:0 0 2px">${p.n}. ${e_(p.titulo)}</h3><div class="nota" style="margin:0 0 10px">${e_(p.subtitulo)} · corte ${e_(fmtD(SIM.r.corte))}</div>`;
    if (p.n === 1) h += grande([["Puntos de la nube", num(d.puntos, 0), `de ${num(d.puntos_antes_oclusion, 0)} antes de la oclusión`], ["Fotos / cámaras", d.camaras, "plan de vuelo tipo"],
        ["Desalineación inicial", num(d.desalineacion_m * 100, 1) + " cm", "georreferencia imperfecta (sin RTK)"]]) +
      `<div class="ia-kv">${fila("Plan", e_(d.plan))}${fila("Efectos", `ruido ${num(d.ruido_m * 100, 0)} cm a lo largo del rayo, huecos ${num(d.huecos * 100, 0)} %, grúa, andamio, terreno y vecinos`)}
        ${fila("Verdad conocida", `${d.verdad.construidos} elementos construidos, ${d.verdad.retrasados} retrasados y ${d.verdad.falsos_registrados.length} registros falsos sembrados (el sistema no lo sabe)`)}</div>` + bloqueEtapas();
    if (p.n === 2) h += grande([["Avance físico", num(d.avance_fisico_pct, 1) + " %", `${num(d.concreto_m3.construido, 1)} de ${num(d.concreto_m3.total, 1)} m³ de concreto`],
        ["Construidos (medidos)", d.conteo.construido, `+ ${d.conteo.inferido} inferidos por secuencia`, "ok"], ["Para revisión", d.conteo.dudoso + d.conteo.no_observable, "dudosos o no observables: no adivina"],
        ["Exactitud", d.exactitud == null ? "—" : num(d.exactitud * 100, 1) + " %", "contra la verdad conocida"]]) +
      `<div class="ia-kv">${fila("Alineación ICP", `residuo ${num(d.alineacion.rmse_m * 100, 1)} cm · giro ${num(d.alineacion.giro_z_grados, 2)}° · ${num(d.alineacion.fraccion_emparejada * 100, 0)} % emparejado`)}</div>
      <div class="fila" style="margin:8px 0 0;gap:6px"><button class="btn sm" id="iaSimVer">Ver construidos en 3D</button><button class="btn sm" id="iaSimVerA">Ver alertas en 3D</button></div>`;
    if (p.n === 3) h += grande([["Elementos nuevos", d.elementos_nuevos, "vistos y aún sin registrar"], ["Partidas que avanzan", d.partidas.length, `${d.por_capitulo.length} capítulos`],
        ["Inferidos (aparte)", sol(d.inferidos.monto), `${d.inferidos.elementos} elementos ocultos`]]) +
      `<table><thead><tr><th>Capítulo</th><th class="n">Partidas</th><th class="n">Costo directo</th></tr></thead><tbody>${d.por_capitulo.map(c => `<tr><td>${e_(c.capitulo)} ${e_(c.nombre)}</td><td class="n">${c.partidas}</td><td class="n">${sol(c.monto)}</td></tr>`).join("")}</tbody></table>
      <div class="lbl">Por nivel y tipo</div><table><tbody>${d.grupos.slice(0, 12).map(g => `<tr><td>${e_(g.nivel)}</td><td>${e_(g.grupo)}</td><td class="n">${g.n_elementos}</td><td class="n">${sol(g.monto)}</td></tr>`).join("")}</tbody></table>`;
    if (p.n === 4) h += grande([["Valores de metrado", d.valores, "elemento × partida"], ["Aceptados", d.aceptados, "mismas reglas que el complemento de Revit", "ok"],
        ["Rechazados", d.rechazados.length, "", d.rechazados.length ? "bad" : ""], ["Mayor metrado", d.alertas_mayor_metrado.length, "nunca supera el saldo", d.alertas_mayor_metrado.length ? "bad" : "ok"]]) +
      `<table><thead><tr><th>Partida</th><th class="n">Contrato</th><th class="n">Ejecutado</th><th class="n">+ Dron</th><th class="n">Saldo después</th></tr></thead><tbody>${d.saldo_por_partida.slice(0, 14).map(x => `<tr><td>${e_(x.item)}</td><td class="n">${num(x.contrato, 2)} ${e_(x.und)}</td><td class="n">${num(x.ejecutado_antes, 2)}</td><td class="n"><b>${num(x.propuesto, 2)}</b></td><td class="n">${num(x.saldo_despues, 2)}</td></tr>`).join("")}</tbody></table>`;
    if (p.n === 5) h += grande([["Propuesta (costo directo)", sol(d.propuesta.cd), "metrado × P.U. del presupuesto"], ["Con GG, utilidad e IGV", sol(d.propuesta.bruta), "lo que se cobraría"],
        ["Programado del mes", sol(d.mes.programado), d.periodo ? `valorización N° ${d.periodo.n}` : ""], ["Mes después", sol(d.mes.valorizado_despues), `antes ${sol(d.mes.valorizado_antes)}`]]) + vz(d.propuesta);
    if (p.n === 6) h += grande([["En riesgo", sol(d.en_riesgo), "registrado y el dron no lo ve", d.en_riesgo ? "bad" : "ok"], ["Falsos sembrados", `${d.detectadas.length} de ${d.sembradas.length}`, "detectados por el sistema", d.detectadas.length === d.sembradas.length ? "ok" : "warn"],
        ["Hallazgos del auditor", Object.values(d.resumen_auditor).reduce((s, r) => s + r.n, 0), `impacto ${sol(d.impacto_total)}`]]) +
      d.dron.map(a => `<div class="ia-fila" style="margin-top:6px"><span class="tag ${a.severidad === "alta" ? "bad" : "warn"}">${a.severidad}</span><div class="t">${e_(a.texto)}</div><b>${sol(a.monto)}</b></div>`).join("") +
      (d.hallazgos.length ? `<div class="lbl">Entran al auditor (Control y semáforo)</div>` + d.hallazgos.map(x => `<div class="ia-fila" style="margin-top:4px">${sev(x)}<div class="t">${e_(x.regla)} · ${e_(x.titulo)}</div><b>${sol(x.impacto_soles)}</b></div>`).join("") : "");
    if (p.n === 7) { const a = d.antes, z = d.despues;
      h += grande([["Valorizado", sol(z.valorizado), `antes ${sol(a.valorizado)}`], ["SPI", z.spi == null ? "—" : num(z.spi, 2), `antes ${a.spi == null ? "—" : num(a.spi, 2)} · ${e_(z.estado_plazo || "")}`, z.spi >= 1 ? "ok" : z.spi >= 0.9 ? "warn" : "bad"],
        ["En riesgo", sol(z.en_riesgo), "se descuenta del neto", z.en_riesgo ? "bad" : ""], ["Neto recomendado", sol(z.neto_recomendado), `antes ${sol(a.neto_recomendado)}`, "ok"]]) +
        vz(z.valorizacion_neta) + `<div class="ia-caja" style="font-size:13.5px">${e_(d.conclusion)}</div>
        <div class="nota">Para hacerlo de verdad: Avance por dron (subir la nube o «Probar con nube sintética») › Validar › Registrar.</div>`; }
    $q("#iaSimC").innerHTML = h;
    if ($q("#iaSimVer")) $q("#iaSimVer").onclick = () => { $q("#iaSimO").hidden = true; ir("visor"); resaltar(d.ids_construidos, "Simulación · construidos según el dron"); };
    if ($q("#iaSimVerA")) $q("#iaSimVerA").onclick = () => { if (!d.ids_alerta.length) return aviso("Sin alertas"); $q("#iaSimO").hidden = true; ir("visor"); resaltar(d.ids_alerta, "Simulación · registrado y no visto"); };
    $q("#iaSimAnt").disabled = SIM.i === 0; $q("#iaSimSig").disabled = SIM.i === 6;
    if (p.n === 1) montarEtapas(); else pararEtapas();
  }

  /* ---------------- la obra construyéndose: nube por etapas (solo simulación, en memoria del servidor) */
  const ET = {visor: null, meta: null, corte: null, t: 0, timer: null, vel: 20, diaEl: {}, falsos: new Set()};
  function bloqueEtapas() {
    return `<div class="lbl" style="margin-top:12px">La obra construyéndose · nube de puntos por etapas</div>
      <div class="fila" style="margin:6px 0;gap:8px;flex-wrap:wrap;align-items:center">
        <button class="btn sm pri" id="iaEtPlay">▶ Reproducir</button>
        <input type="range" id="iaEtT" aria-label="Día de obra" min="0" max="100" value="0" style="flex:1;min-width:180px">
        <label class="nota" style="margin:0">velocidad <select class="inp" id="iaEtVel" style="height:26px"><option value="7">1 semana/s</option><option value="20" selected>3 semanas/s</option><option value="45">1.5 meses/s</option></select></label>
        <div class="seg" id="iaEtModo"><button class="on" data-m="fecha">Por fecha</button><button data-m="rgb">Color del concreto</button></div>
        <label class="nota" style="margin:0"><input type="checkbox" id="iaEtMalla" checked> modelo BIM</label>
        <label class="nota" style="margin:0"><input type="checkbox" id="iaEtEnt"> terreno</label></div>
      <div id="iaEtLienzo" style="position:relative;height:440px;border-radius:10px;overflow:hidden;border:1px solid var(--bd)"><div class="vacio" style="position:absolute;inset:0;display:grid;place-items:center">Generando la nube por etapas…</div></div>
      <div id="iaEtLey" class="nota" style="margin:6px 0 0"></div>
      <div class="ia-kpis" id="iaEtTxt" style="margin-top:8px"></div>
      <div class="nota" id="iaEtNota"></div>`;
  }
  function pararEtapas() { clearInterval(ET.timer); ET.timer = null; const b = $q("#iaEtPlay"); if (b) b.textContent = "▶ Reproducir"; }
  async function montarEtapas() {
    const lienzo = $q("#iaEtLienzo"); if (!lienzo) return;
    ET.visor = ET.visor || crearVisor();
    if (!ET.visor.montar(lienzo)) { lienzo.innerHTML = '<div class="vacio">Este navegador no tiene WebGL</div>'; return; }
    try {
      if (ET.corte !== SIM.r.corte) {
        const q = `?corte=${encodeURIComponent(SIM.r.corte)}&semilla=${SIM.r.semilla}`;
        ET.meta = await pide("/api/ia/simulacion/etapas" + q);
        const r = await fetch("/api/ia/simulacion/etapas.bin" + q); if (!r.ok) throw new Error("no se pudo cargar la nube");
        if (!ET.visor.tieneMalla()) ET.visor.cargarMalla(S.geo || await (await fetch("/api/geometria")).json());
        ET.visor.cargarEtapas(await r.arrayBuffer());
        ET.corte = SIM.r.corte; ET.t = ET.meta.dia_corte; ET.paroCorte = false;
        ET.diaEl = Object.fromEntries(ET.meta.elementos.map(([id, dia]) => [id, dia]));
        const V = ET.visor;
        V.cfg.entorno = false; V.cfg.tam = 2; V.cfg.modo = "fecha";
        V.cfg.colorEl = id => { const d = ET.diaEl[id];
          return d != null && d <= ET.t ? [0.09, 0.64, 0.29, 0.08]      // ya construido: el modelo casi invisible, mandan los puntos
                                         : [0.55, 0.6, 0.7, 0.07]; };   // por construir: fantasma gris
      }
      lienzo.querySelector(".vacio")?.remove();
      const M = ET.meta, V = ET.visor, sl = $q("#iaEtT");
      sl.max = M.dia_corte; sl.value = ET.t;
      sl.max = M.dia_fin;
      const fechaDe = d => new Date(new Date(M.inicio + "T00:00:00").getTime() + d * 864e5).toLocaleDateString("es-PE", {day: "2-digit", month: "short", year: "numeric"});
      const pc = d => (100 * d / M.dia_fin).toFixed(1) + "%";
      const ley = () => { $q("#iaEtLey").innerHTML = V.cfg.modo === "fecha"
        ? `<div style="position:relative;height:12px;border-radius:6px;background:linear-gradient(90deg,rgb(30,90,200),rgb(40,200,70),rgb(250,190,20))"><i style="position:absolute;left:${pc(M.dia_corte)};top:-4px;bottom:-4px;width:2px;background:#fff" title="corte"></i></div>
           <div style="position:relative;height:16px"><span style="position:absolute;left:0">${fechaDe(0)} · primeros vaciados</span><span style="position:absolute;left:${pc(M.dia_corte)};transform:translateX(-50%)">▲ corte ${fechaDe(M.dia_corte)} (vuela el dron)</span><span style="position:absolute;right:0">${fechaDe(M.dia_fin)} · último techo</span></div>
           Cada punto toma el color de la fecha en que se vacía su elemento según el cronograma. Modelo BIM: <span style="color:#16a34a">verde</span> = ya construido · gris = por construir.`
        : `Color del concreto: <b style="color:#6b6b6b">gris oscuro</b> = vaciado reciente, <b style="color:#b0b0ae">gris claro</b> = concreto con más días; terreno y excavación en tonos tierra. Modelo BIM: verde = ya construido · gris = por construir.`; };
      ley();
      $q("#iaEtNota").innerHTML = `${num(M.puntos, 0)} puntos · ${M.elementos.length} elementos · ${e_(M.nota)} Arrastra para girar, rueda para acercar, clic derecho para desplazar.`;
      const pintarT = () => { V.cfg.tmax = ET.t; V.dibujar();
        const hechos = M.elementos.filter(([, d]) => d <= ET.t), valor = hechos.reduce((s, x) => s + x[2], 0);
        const sem = M.programado_semanal.filter(x => x.dia <= ET.t).pop() || {programado: 0};
        const etapa = Math.round(ET.t) < M.dia_corte ? "antes del vuelo" : Math.round(ET.t) === M.dia_corte ? "📍 corte: aquí vuela el dron" : "proyección del cronograma";
        $q("#iaEtTxt").innerHTML = `<div class="ia-kpi ${Math.round(ET.t) === M.dia_corte ? "ok" : ""}"><small>Fecha</small><b>${fechaDe(ET.t)}</b><span>día ${Math.round(ET.t)} · ${etapa}</span></div>
          <div class="ia-kpi"><small>Elementos construidos</small><b>${hechos.length}</b><span>de ${M.elementos.length} del modelo</span></div>
          <div class="ia-kpi ok"><small>Valor de lo construido (CD)</small><b>${sol(valor)}</b><span>con GG, UT e IGV ${sol(bruta(valor))}</span></div>
          <div class="ia-kpi"><small>Programado a la fecha (CD)</small><b>${sol(sem.programado)}</b><span>todo el cronograma, incluye partidas sin elementos</span></div>`; };
      sl.oninput = () => { pararEtapas(); ET.t = +sl.value; pintarT(); };
      $q("#iaEtVel").value = String(ET.vel); $q("#iaEtVel").onchange = ev => ET.vel = +ev.target.value;
      $q("#iaEtPlay").onclick = () => { if (ET.timer) return pararEtapas();
        if (ET.t >= M.dia_fin) ET.t = 0;
        ET.paroCorte = ET.t >= M.dia_corte;                      // se detiene una vez en el corte (el vuelo del dron)
        $q("#iaEtPlay").textContent = "⏸ Pausa";
        ET.timer = setInterval(() => { if (!$q("#iaEtLienzo")) return pararEtapas();
          let t = Math.min(M.dia_fin, ET.t + ET.vel / 20);
          if (!ET.paroCorte && t >= M.dia_corte) { t = M.dia_corte; ET.paroCorte = true; ET.t = t; sl.value = t; pintarT(); pararEtapas(); $q("#iaEtPlay").textContent = "▶ Seguir (proyección)"; aviso("Corte: aquí vuela el dron"); return; }
          ET.t = t; sl.value = t; pintarT(); if (ET.t >= M.dia_fin) pararEtapas(); }, 50); };
      $q("#iaSimC").querySelectorAll("#iaEtModo button").forEach(b => b.onclick = () => { $q("#iaSimC").querySelectorAll("#iaEtModo button").forEach(x => x.classList.toggle("on", x === b)); V.cfg.modo = b.dataset.m; ley(); V.dibujar(); });
      $q("#iaEtMalla").onchange = ev => { V.cfg.malla = ev.target.checked; V.dibujar(); };
      $q("#iaEtEnt").onchange = ev => { V.cfg.entorno = ev.target.checked; V.dibujar(); };
      pintarT();
      if (ET.autoPlay && !matchMedia("(prefers-reduced-motion: reduce)").matches) { ET.autoPlay = false; ET.t = 0; sl.value = 0; $q("#iaEtPlay").click(); }
      ET.autoPlay = false;
    } catch (err) { ET.autoPlay = false; lienzo.innerHTML = `<div class="vacio">${e_(err.message)}</div>`; }
  }

  /* ================================================================ TRAZABILIDAD (Configuración) */
  async function pintarTraza() {
    const box = slot("config", "iaTraza", `<h3>Trazabilidad de la IA <span class="ia-badge">✦ IA</span></h3><div id="iaTrazaC"></div>`);
    if (!box) return;
    try {
      const [st, b] = await Promise.all([pide("/api/ia/estado"), pide("/api/ia/bitacora?n=15")]);
      IA.estado = st;
      $q("#iaTrazaC").innerHTML = `<div class="ia-kv"><div>Modelo</div><div>${e_(st.modelo.id)} · versión ${e_(st.modelo.version)} · ${e_(st.modelo.origen)}</div>
        <div>LLM</div><div>${e_(st.llm.proveedor)} · ${e_(st.llm.modelo)}${st.llm_activo ? "" : " (sin modelo: plantillas)"}</div>
        <div>Versión de datos</div><div>${e_(st.huellas.version_datos)} (${Object.entries(st.huellas).filter(([k]) => k !== "version_datos").map(([k, v]) => e_(k) + " " + e_(v)).join(" · ")})</div>
        <div>Permiso</div><div>${st.puede_escribir ? `ingeniero${st.nombre ? " · " + e_(st.nombre) : ""}: puedes registrar, subir nubes, decidir y compartir` : "lector: solo lectura"}</div>
        <div>Hacia Revit</div><div><a href="/api/registros.json">descargar registros (formato del complemento)</a></div>
        <div>Power BI</div><div><a href="/api/ia/export/powerbi.zip" download>descargar datos (CSV en esquema estrella + medidas DAX)</a></div></div>
        <div class="lbl" style="margin-top:10px">Últimos eventos · <a href="/api/ia/bitacora.jsonl" download="bitacora_ia.jsonl">descargar bitácora completa</a></div>
        <table><tbody>${b.eventos.reverse().map(ev => `<tr><td class="nota">${e_(ev.ts.replace("T", " "))}</td><td>${e_(ev.tarea)}</td><td>${e_(ev.hallazgo || ev.texto || ev.decision || "")}</td><td class="nota">${e_(ev.origen || ev.usuario || "")}</td></tr>`).join("")}</tbody></table>`;
    } catch (err) { $q("#iaTrazaC").innerHTML = e_(err.message); }
  }

  /* ================================================================ AVANCE POR DRON (nube de puntos vs. modelo) */
  const EST = {construido: ["Construido (medido)", "ok"], inferido: ["Inferido por secuencia", ""], dudoso: ["Dudoso · revisar", "warn"],
    no_construido: ["No construido", "bad"], no_observable: ["No observable", ""]};
  function pintarDron() {
    const box = slot("dron", "iaDron", `<div class="fila" style="margin:0 0 8px;justify-content:space-between;flex-wrap:wrap;gap:8px">
        <h3 style="margin:0">Avance por dron · nube de puntos vs. modelo <span class="ia-badge">✦ IA</span></h3>
        <span class="nota" id="iaDronMeta" style="margin:0"></span></div>
      <div class="fila" style="margin:0;gap:8px;flex-wrap:wrap;align-items:center">
        <label class="nota" style="margin:0">Fecha del vuelo <input type="date" class="inp" id="iaDronFecha"></label>
        <input type="file" id="iaDronArchivo" aria-label="Archivo de nube de puntos o IFC" accept=".ply,.las,.laz,.xyz,.pts,.txt,.csv,.ifc" class="inp" style="max-width:260px">
        <button class="btn sm pri" id="iaDronSubir">✦ Procesar archivo</button>
        <button class="btn sm" id="iaDronDemo" title="Genera una nube desde el modelo con verdad conocida (avance según cronograma, atrasos y 2 registros falsos sembrados)">Probar con nube sintética</button>
        <button class="btn sm" id="iaDronPasos" title="Recorre vuelo → elementos → partidas → metrado → S/ → alertas → valorización sin guardar nada">▶ Simular paso a paso</button></div>
      <div id="iaDronHist" class="nota" style="margin:6px 0 0"></div>
      <div class="nota" style="margin:6px 0 0">Nube de WebODM (.laz/.ply) o de ReCap (.pts/.ply). Sube primero el <b>.ifc</b> del proyecto (exportado de Revit en coordenadas compartidas): con él la nube en UTM se convierte sola al modelo. Luego el sistema la alinea (ICP), mide cada elemento y propone el metrado; nada se registra sin tu confirmación.</div>
      <div id="iaIfc" class="nota" style="margin:6px 0 0"></div>
      <div class="fila" style="margin:8px 0 0"><button class="btn sm pri" id="iaDronVer" hidden>🛸 Ver la nube de puntos en 3D</button></div>
      <div id="iaNube"></div>
      <div id="iaDronRes"></div>`, ".grid");
    if (!box) return;
    if (!box.dataset.listo) {
      box.dataset.listo = 1;
      $q("#iaDronFecha").value = (typeof S !== "undefined" && S.diaSel) || corte();
      $q("#iaDronSubir").onclick = subirNube;
      $q("#iaDronDemo").onclick = demoNube;
      $q("#iaDronVer").onclick = abrirVisorNube;
      $q("#iaDronPasos").onclick = abrirSimulacion;
      aplicarRol();
      if (!IA.dron) pide("/api/ia/escaneo").then(r => { if (!r.vacio) { IA.dron = r; pintarResultadoDron(); } }).catch(() => {});
      pide("/api/ia/escaneo/ifc").then(g => { IA.ifc = g.vacio ? null : g; pintarIfc(); }).catch(() => {});
    }
    if (IA.dron) pintarResultadoDron();
    pide("/api/ia/escaneo/historial").then(r => { const h = r.escaneos.slice(-6), el = $q("#iaDronHist"); if (!el || !h.length) return;
      el.innerHTML = "Historial: " + h.map(x => `${e_(fmtD(x.fecha))} <b>${num(x.avance.total.avance_pct, 1)} %</b> · ${sol(x.monto_propuesto)} propuesto${x.alertas.length ? ` · <span class="ia-mal">${x.alertas.length} alertas</span>` : ""}`).join(" │ "); }).catch(() => {});
  }

  function pintarIfc() {
    const g = IA.ifc, box = $q("#iaIfc"); if (!box) return;
    box.innerHTML = g ? `<span class="tag ok">IFC</span> <b>${e_(g.archivo)}</b> · ${g.elementos_comunes}/${g.elementos_panel} elementos cruzados por ElementId · giro ${num(g.giro_grados, 3)}° · residuo ${num(g.residuo_mediano_m * 1000, 1)} mm${g.n_no_calzan ? ` · ${g.n_no_calzan} no calzan` : ""} · ${Object.entries(g.solo_en_ifc || {}).map(([k, v]) => `${v} ${k.replace("Ifc", "")}`).join(", ")} solo en el IFC
      <label style="margin-left:10px"><input type="checkbox" id="iaDronDesdeIfc" ${IA.desdeIfc !== false ? "checked" : ""}> simular desde el IFC (nube en UTM, como WebODM)</label>`
      : "Sin IFC: la nube debe venir en coordenadas del modelo.";
    if (g && g.aviso) box.innerHTML += `<div class="ia-mal">⚠ ${e_(g.aviso)}</div>`;
    const c = $q("#iaDronDesdeIfc"); if (c) c.onchange = ev => IA.desdeIfc = ev.target.checked;
  }
  async function subirIfc(f) {
    $q("#iaDronRes").innerHTML = `<div class="vacio">Leyendo ${e_(f.name)} (${num(f.size / 1048576, 1)} MB), cruzando elementos y calculando la georreferencia (≈1 min)…</div>`;
    try {
      const r = await fetch(`/api/ia/escaneo/ifc?nombre=${encodeURIComponent(f.name)}`, {method: "POST", body: f});
      const j = await r.json(); if (!r.ok || j.ok === false) throw new Error(j.error || "HTTP " + r.status);
      IA.ifc = j; pintarIfc();
      $q("#iaDronRes").innerHTML = `<div class="ia-caja"><b>IFC cargado.</b> ${j.elementos_comunes} de ${j.elementos_panel} elementos del panel encontrados en el IFC; coordenadas compartidas → modelo con giro ${num(j.giro_grados, 3)}° y residuo mediano ${num(j.residuo_mediano_m * 1000, 1)} mm. Ahora prueba «Probar con nube sintética» o sube la nube del vuelo.</div>`;
      if (IA.dron) setTimeout(pintarResultadoDron, 4000);
    } catch (err) { $q("#iaDronRes").innerHTML = `<div class="vacio">${e_(err.message)}</div>`; }
  }
  async function subirNube() {
    const f = $q("#iaDronArchivo").files[0]; if (!f) { alert("Elige un archivo: nube de puntos o .ifc"); return; }
    if (/\.ifc$/i.test(f.name)) return subirIfc(f);
    $q("#iaDronRes").innerHTML = `<div class="vacio">Subiendo ${e_(f.name)} (${num(f.size / 1048576, 1)} MB) y comparando con el modelo…</div>`;
    try {
      const r = await fetch(`/api/ia/escaneo/subir?fecha=${encodeURIComponent($q("#iaDronFecha").value)}&nombre=${encodeURIComponent(f.name)}`, {method: "POST", body: f});
      const j = await r.json(); if (!r.ok || j.ok === false) throw new Error(j.error || "HTTP " + r.status);
      cerrarNube(); IA.dron = j; IA.dronSim = null; IA.aud = null; IA.costos = null; pintarResultadoDron();
    } catch (err) { $q("#iaDronRes").innerHTML = `<div class="vacio">${e_(err.message)}</div>`; }
  }
  async function demoNube() {
    $q("#iaDronRes").innerHTML = '<div class="vacio">Generando la nube sintética desde el modelo y comparándola (≈20 s)…</div>';
    try { cerrarNube(); IA.dron = await pide("/api/ia/escaneo/demo", {fecha: $q("#iaDronFecha").value, desde_ifc: !!IA.ifc && IA.desdeIfc !== false}); IA.dronSim = null; IA.aud = null; IA.costos = null; pintarResultadoDron(); }
    catch (err) { $q("#iaDronRes").innerHTML = `<div class="vacio">${e_(err.message)}</div>`; }
  }

  function pintarResultadoDron() {
    const d = IA.dron, sim = IA.dronSim; if (!d || !$q("#iaDronRes")) return;
    $q("#iaDronVer").hidden = !d.vista;
    const a = d.avance, al = d.alineacion || {}, inc = !!IA.dronInf;
    $q("#iaDronMeta").innerHTML = `${e_(d.nombre)} · ${num(d.parametros.puntos_nube, 0)} puntos · ${num(d.segundos, 1)} s · datos v.${e_(d.version_datos)}`;
    let h = `<div class="ia-chips"><div class="ia-chip on"><b>${num(a.total.avance_pct, 1)} %</b><span>avance físico (${num(a.total.construido_m3, 1)} de ${num(a.total.total_m3, 1)} m³ de concreto)</span></div>` +
      Object.entries(EST).map(([k, [t]]) => `<button type="button" class="ia-chip" data-est="${k}" title="Ver en 3D"><b>${a.conteo[k]}</b><span>${t}</span></button>`).join("") + `</div>`;
    h += `<div class="ia-kv"><div>Alineación ICP</div><div>${al.aplicada ? `desplazamiento ${al.traslacion_m.map(x => num(x, 3)).join(" / ")} m · giro ${num(al.giro_z_grados, 2)}° · residuo ${num(al.rmse_m * 100, 1)} cm · ${num(al.fraccion_emparejada * 100, 0)} % de puntos emparejados${al.georreferencia ? ` · <span class="tag ok">convertida desde coordenadas UTM/compartidas con el IFC (estaba a ${num(al.georreferencia.distancia_original_km, 0)} km del origen del modelo)</span>` : ""}${al.aviso ? ` <span class="ia-mal">⚠ ${e_(al.aviso)}</span>` : ""}` : "sin alinear"}</div>
      <div>Criterio</div><div>construido si ≥ ${num(d.parametros.cobertura_construido * 100, 0)} % de su parte visible tiene puntos a &lt; ${num(d.parametros.tolerancia_m * 100, 0)} cm; no se juzga lo que el dron no puede ver (&lt; ${num(d.parametros.min_fraccion_visible * 100, 0)} % visible)</div></div>`;
    if (d.metricas) {
      const m = d.metricas, x = m.alertas_valorizacion || {}, ea = m.error_alineacion || {};
      h += `<div class="ia-caja"><b>Validación contra la verdad conocida</b> <span class="ia-met det">nube sintética</span>
        <div class="ia-kv"><div>Exactitud</div><div><b>${num(m.exactitud * 100, 1)} %</b> en ${m.decididos} elementos decididos · precisión ${num(m.precision_construido * 100, 1)} % · exhaustividad ${num(m.exhaustividad_construido * 100, 1)} %</div>
        <div>Sin decidir</div><div>${m.sin_decidir.construido + m.sin_decidir.no_construido} (el sistema los marca para revisión en vez de adivinar)</div>
        <div>Alertas sembradas</div><div>${x.detectadas ?? "—"} de ${x.sembradas ?? "—"} detectadas · ${x.falsas_alarmas ?? 0} falsas alarmas</div>
        <div>Error de alineación</div><div>${ea.traslacion_m != null ? `${num(ea.traslacion_m * 100, 2)} cm · ${num(ea.giro_grados, 3)}°` : "—"}</div></div></div>`;
    }
    if (d.alertas_valorizacion.length) h += `<div class="ia-caja"><div class="lbl" style="margin-top:0">Registrado pero el dron no lo confirma (${d.alertas_valorizacion.length})</div>` +
      d.alertas_valorizacion.map((x, i) => `<div class="ia-fila" style="margin-top:6px"><span class="tag ${x.severidad === "alta" ? "bad" : "warn"}">${x.severidad}</span><div class="t">${e_(x.texto)}</div>
        <b style="white-space:nowrap">${sol(x.monto_registrado)}</b><button class="btn sm" data-alerta="${i}">Ver en 3D</button></div>`).join("") + `</div>`;
    h += `<table style="margin-top:10px"><thead><tr><th>Nivel</th><th class="n">Medido</th><th class="n">Inferido</th><th class="n">Dudoso</th><th class="n">No constr.</th><th class="n">No observ.</th><th class="n">Avance</th></tr></thead><tbody>` +
      a.por_nivel.map(n => `<tr><td>${e_(n.nivel)}</td><td class="n">${n.construido}</td><td class="n">${n.inferido}</td><td class="n">${n.dudoso}</td><td class="n">${n.no_construido}</td><td class="n">${n.no_observable}</td><td class="n">${num(n.avance_pct, 1)} %</td></tr>`).join("") + `</tbody></table>`;
    const res = d.resumen.concat(inc ? d.resumen_inferidos : []), regs = d.registros.concat(inc ? d.registros_inferidos : []);
    if(d.limite_evidencia) h += `<div class="ia-caja">${e_(d.limite_evidencia)}<br>Observado: ${num(a.total.observado_pct || 0,1)} % · inferido: ${num(a.total.inferido_pct || 0,1)} % (no aprobado).</div>`;
    if(d.problemas?.length) h += `<div class="ia-caja ia-mal">${d.problemas.map(e_).join("<br>")}</div>`;
    const total = d.monto_total + (inc ? d.monto_inferidos : 0);
    h += `<div class="lbl" style="margin-top:12px">Propuesta de registro: lo que el dron ve construido y aún no está registrado</div>`;
    if (!res.length) h += '<div class="vacio">Nada nuevo por registrar.</div>';
    h += res.map((r, i) => `<div class="ia-caja"><div class="ia-fila"><div class="t"><b>${e_(r.nivel)} · ${e_(r.nombre_grupo)}</b>
        <div class="nota" style="margin:2px 0 0">${r.n_elementos} elementos · ${e_(r.origen)}</div></div><button class="btn sm" data-res="${i}">Ver en 3D</button></div>
        <table style="margin-top:6px"><tbody>${r.partidas.map(x => `<tr><td>${e_(x.item)} <span class="nota">${e_(x.desc)}</span></td><td class="n">${num(x.cantidad, 3)} ${e_(x.und)}</td><td class="n">${sol(x.monto)}</td></tr>`).join("")}</tbody></table></div>`).join("");
    if (sim) h += `<div class="ia-caja"><div class="lbl" style="margin-top:0">Validación del sistema (simulación, no se guardó)</div>
        <div>${sim.aplicados.length} valores aceptados · ${sim.rechazados.length} rechazados</div>
        ${sim.alertas.length ? `<div class="ia-mal">${sim.alertas.slice(0, 8).map(e_).join("<br>")}</div>` : '<div class="ia-ok">✔ sin alertas de mayor metrado</div>'}</div>`;
    h += `<div class="fila" style="margin-top:10px;gap:8px;justify-content:flex-end;flex-wrap:wrap">
        <label class="nota" style="margin:0;flex:1"><input type="checkbox" id="iaDronInf" ${inc ? "checked" : ""}> incluir inferidos (${d.registros_inferidos.length} valores, ${sol(d.monto_inferidos)}): ocultos por lo construido encima</label>
        <b>${sol(total)} de costo directo (${sol(bruta(total))} con GG, UT e IGV) · ${regs.length} valores</b>${regs.length ? `<button class="btn sm" id="iaDronSim">Validar con el sistema</button>${escribe() ? `<button class="btn sm pri" id="iaDronReg">Registrar ${e_(fmtD(d.fecha))}</button>` : ""}` : ""}</div>`;
    $q("#iaDronRes").innerHTML = h;
    const R = $q("#iaDronRes");
    $q("#iaDron").querySelectorAll("[data-est]").forEach(c => c.onclick = () => { const ids = d.ids_por_estado[c.dataset.est]; if (!ids.length) return aviso("Ningún elemento en ese estado"); ir("visor"); resaltar(ids, "Dron · " + EST[c.dataset.est][0]); });
    R.querySelectorAll("[data-alerta]").forEach(b => b.onclick = () => { const x = d.alertas_valorizacion[+b.dataset.alerta]; ir("visor"); resaltar([x.id], "Dron · registrado y no visto"); });
    R.querySelectorAll("[data-res]").forEach(b => b.onclick = () => { const r = res[+b.dataset.res]; ir("visor"); resaltar(r.elementos, `Dron · ${r.nivel} ${r.nombre_grupo}`); });
    $q("#iaDronInf").onchange = ev => { IA.dronInf = ev.target.checked; IA.dronSim = null; pintarResultadoDron(); };
    if ($q("#iaDronSim")) $q("#iaDronSim").onclick = async () => { try { IA.dronSim = await pide("/api/metrado", {fecha: d.fecha, simular: true, registros: regs}); pintarResultadoDron(); } catch (err) { alert(err.message); } };
    if ($q("#iaDronReg")) $q("#iaDronReg").onclick = async () => {
      let v; try { v = IA.dronSim || await pide("/api/metrado", {fecha: d.fecha, simular: true, registros: regs}); } catch (err) { return alert(err.message); }
      if (v.rechazados.length) { IA.dronSim = v; pintarResultadoDron(); return alert(`No se puede registrar: ${v.rechazados.length} valor(es) no pasan la validación (detalle en la tarjeta).`); }
      if (!confirm(`Registrar ${regs.length} valores (${sol(total)}) con fecha ${fmtD(d.fecha)} a partir del vuelo del dron?${v.alertas.length ? `\n\n⚠ ${v.alertas.length} alerta(s) de mayor metrado.` : ""}`)) return;
      try { const r = await pide("/api/metrado", {fecha: d.fecha, simular: false, registros: regs, origen: "ia-dron"});
        IA.dronSim = null; IA.aud = null; IA.costos = null; d.registros = []; d.registros_inferidos = []; d.resumen = []; d.resumen_inferidos = []; d.monto_total = d.monto_inferidos = 0;
        pintarResultadoDron(); aviso(`Registrado: ${r.aplicados.length} valores desde el vuelo`); S.diaSel = d.fecha; await cargarDatos(); }
      catch (err) { alert("No se pudo registrar: " + err.message); } };
  }

  /* ================================================================ VISOR DE LA NUBE (puntos del dron sobre el modelo) */
  const COL_EST = [[0.09, 0.64, 0.29], [0.13, 0.62, 0.72], [0.96, 0.62, 0.04], [0.86, 0.15, 0.15], [0.55, 0.6, 0.7], [0.85, 0.2, 0.85]];
  /* Fábrica de visores: el del dron y el de la simulación (la obra construyéndose) tienen cada uno su lienzo. */
  function crearVisor() {
    let cv, gl, pP, pM, bufs = {}, n = 0, nEdif = 0, rangos = [], cam = {th: -0.9, ph: 0.5, d: 60, t: [0, 0, 0]}, radio = 30, cfg = {modo: "rgb", malla: true, nube: true, entorno: false, tam: 2, zmax: 1e9, tmax: 1e9, colorEl: null}, colEl = {}, zr = [0, 1];
    // t = día en que se construye el punto (nube por etapas); los puntos con t > tmax no se dibujan
    const VS_P = `attribute vec3 p; attribute vec3 c; attribute float t; uniform mat4 mvp; uniform float sz; uniform float zmax; uniform float tmax; varying vec3 vc;
      void main(){ vc = c; gl_PointSize = sz; gl_Position = (p.z > zmax || t > tmax) ? vec4(2.0,2.0,2.0,1.0) : mvp * vec4(p,1.0); }`;
    const FS_P = `precision mediump float; varying vec3 vc; void main(){ gl_FragColor = vec4(vc,1.0); }`;
    const VS_M = `attribute vec3 p; attribute vec3 n; uniform mat4 mvp; uniform vec3 luz; varying float l; varying float z;
      void main(){ gl_Position = mvp * vec4(p,1.0); l = 0.5 + 0.5*abs(dot(normalize(n), luz)); z = p.z; }`;
    const FS_M = `precision mediump float; uniform vec4 col; uniform float zmax; varying float l; varying float z;
      void main(){ if(z > zmax) discard; gl_FragColor = vec4(col.rgb*l, col.a); }`;
    function prog(v, f) { const sh = (t, s) => { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); return x; };
      const p = gl.createProgram(); gl.attachShader(p, sh(gl.VERTEX_SHADER, v)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, f)); gl.linkProgram(p); return p; }
    function persp(f, a, nn, l) { const t = 1 / Math.tan(f / 2); return [t / a, 0, 0, 0, 0, t, 0, 0, 0, 0, (l + nn) / (nn - l), -1, 0, 0, 2 * l * nn / (nn - l), 0]; }
    function mul(a, b) { const r = new Array(16); for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) { let s = 0; for (let k = 0; k < 4; k++) s += a[k * 4 + j] * b[i * 4 + k]; r[i * 4 + j] = s; } return r; }
    function mira(e, t) { let z = [e[0] - t[0], e[1] - t[1], e[2] - t[2]]; let L = Math.hypot(...z); z = z.map(x => x / L); let x = [-z[1], z[0], 0]; L = Math.hypot(...x) || 1; x = x.map(v => v / L);
      const y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]];
      return [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -(x[0] * e[0] + x[1] * e[1] + x[2] * e[2]), -(y[0] * e[0] + y[1] * e[1] + y[2] * e[2]), -(z[0] * e[0] + z[1] * e[1] + z[2] * e[2]), 1]; }
    const ojo = () => [cam.t[0] + cam.d * Math.cos(cam.ph) * Math.cos(cam.th), cam.t[1] + cam.d * Math.cos(cam.ph) * Math.sin(cam.th), cam.t[2] + cam.d * Math.sin(cam.ph)];
    function buf(datos) { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, datos, gl.STATIC_DRAW); return b; }
    function montar(contenedor) {
      if (!cv) {
        cv = document.createElement("canvas"); cv.style.cssText = "width:100%;height:100%;display:block;touch-action:none;cursor:grab";
        gl = cv.getContext("webgl", {antialias: true}); if (!gl) return false;
        pP = prog(VS_P, FS_P); pM = prog(VS_M, FS_M);
        let arr = null;
        cv.addEventListener("contextmenu", e => e.preventDefault());
        cv.addEventListener("pointerdown", e => { arr = {x: e.clientX, y: e.clientY, b: e.button, sh: e.shiftKey}; cv.setPointerCapture(e.pointerId); });
        cv.addEventListener("pointermove", e => { if (!arr) return; const dx = e.clientX - arr.x, dy = e.clientY - arr.y; arr.x = e.clientX; arr.y = e.clientY;
          if (arr.b === 2 || arr.sh) { const s = cam.d * 0.0016, ct = Math.cos(cam.th), st = Math.sin(cam.th), cp = Math.cos(cam.ph), sp = Math.sin(cam.ph), der = [-st, ct, 0], up = [-sp * ct, -sp * st, cp];
            for (let i = 0; i < 3; i++) cam.t[i] += (-der[i] * dx + up[i] * dy) * s; }
          else { cam.th -= dx * 0.008; cam.ph = Math.max(-1.5, Math.min(1.5, cam.ph + dy * 0.008)); } dibujar(); });
        cv.addEventListener("pointerup", () => { arr = null; });
        cv.addEventListener("wheel", e => { e.preventDefault(); cam.d = Math.max(radio * 0.03, Math.min(radio * 8, cam.d * (e.deltaY > 0 ? 1.12 : 0.89))); dibujar(); }, {passive: false});
        addEventListener("resize", () => dibujar());
      }
      if (!gl) return false;
      if (cv.parentNode !== contenedor) contenedor.prepend(cv);
      return true;
    }
    function cargarMalla(geo) {
      let tot = 0; geo.elementos.forEach(e => tot += e.v.length);
      const P = new Float32Array(tot), N = new Float32Array(tot); let o = 0; rangos = [];
      geo.elementos.forEach(e => { const v = e.v, ini = o / 3;
        for (let i = 0; i < v.length; i += 9) { const ax = v[i + 3] - v[i], ay = v[i + 4] - v[i + 1], az = v[i + 5] - v[i + 2], bx = v[i + 6] - v[i], by = v[i + 7] - v[i + 1], bz = v[i + 8] - v[i + 2];
          let nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx; const L = Math.hypot(nx, ny, nz) || 1;
          for (let k = 0; k < 9; k += 3) { P[o] = v[i + k]; P[o + 1] = v[i + k + 1]; P[o + 2] = v[i + k + 2]; N[o] = nx / L; N[o + 1] = ny / L; N[o + 2] = nz / L; o += 3; } }
        rangos.push({id: e.id, ini, n: o / 3 - ini}); });
      bufs.mP = buf(P); bufs.mN = buf(N);
    }
    function cargarNube(ab) {
      n = new Uint32Array(ab, 0, 1)[0];
      const xyz0 = new Float32Array(ab, 4, n * 3), rgb0 = new Uint8Array(ab, 4 + 12 * n, n * 3), dist0 = new Uint8Array(ab, 4 + 15 * n, n), cod0 = new Uint8Array(ab, 4 + 16 * n, n);
      // los puntos que caen sobre el modelo van primero; el entorno (terreno, grúa, vecinos…) al final: así se puede ocultar
      const orden = new Uint32Array(n); let a = 0, z = n - 1;
      for (let i = 0; i < n; i++) { if (cod0[i] < 5) orden[a++] = i; else orden[z--] = i; }
      nEdif = a;
      const xyz = new Float32Array(n * 3), rgb = new Uint8Array(n * 3), dist = new Uint8Array(n), cod = new Uint8Array(n);
      for (let k = 0; k < n; k++) { const i = orden[k]; xyz[k * 3] = xyz0[i * 3]; xyz[k * 3 + 1] = xyz0[i * 3 + 1]; xyz[k * 3 + 2] = xyz0[i * 3 + 2];
        rgb[k * 3] = rgb0[i * 3]; rgb[k * 3 + 1] = rgb0[i * 3 + 1]; rgb[k * 3 + 2] = rgb0[i * 3 + 2]; dist[k] = dist0[i]; cod[k] = cod0[i]; }
      const cd = new Uint8Array(n * 3), ce = new Uint8Array(n * 3);
      const mn = [1e9, 1e9, 1e9], mx = [-1e9, -1e9, -1e9];
      for (let i = 0; i < n; i++) {
        if (i < nEdif) for (let c = 0; c < 3; c++) { const v = xyz[i * 3 + c]; if (v < mn[c]) mn[c] = v; if (v > mx[c]) mx[c] = v; }
        const d = dist[i]; let r, g, b;
        if (d === 255) { r = 217; g = 50; b = 217; } else if (d <= 4) { r = 22; g = 163; b = 74; } else if (d <= 10) { const t = (d - 4) / 6; r = 22 + t * 223; g = 163 + t * 15; b = 74 - t * 62; } else { const t = Math.min(1, (d - 10) / 40); r = 245 - t * 25; g = 158 - t * 120; b = 11 + t * 27; }
        cd[i * 3] = r; cd[i * 3 + 1] = g; cd[i * 3 + 2] = b;
        const k = COL_EST[cod[i]] || COL_EST[5]; ce[i * 3] = k[0] * 255; ce[i * 3 + 1] = k[1] * 255; ce[i * 3 + 2] = k[2] * 255;
      }
      bufs.p = buf(xyz); bufs.rgb = buf(rgb); bufs.dist = buf(cd); bufs.est = buf(ce);
      cam.t = mn.map((a, i) => (a + mx[i]) / 2); radio = Math.hypot(mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2]) / 2; cam.d = radio * 1.9; zr = [mn[2], mx[2]];
      return {n, nEdif, zmin: mn[2], zmax: mx[2]};
    }
    function cargarEtapas(ab) {
      /* [u32 n][f32 xyz·3n][u8 rgb·3n][u16 día·n][u8 tipo·n]  tipo: 0 elemento, 1 terreno/vecinos (entorno), 2 obra provisional */
      n = new Uint32Array(ab, 0, 1)[0];
      const xyz0 = new Float32Array(ab, 4, n * 3), rgb0 = new Uint8Array(ab, 4 + 12 * n, n * 3), dia0 = new Uint16Array(ab.slice(4 + 15 * n, 4 + 17 * n)), tipo0 = new Uint8Array(ab, 4 + 17 * n, n);
      const orden = new Uint32Array(n); let a = 0, z = n - 1, dmax = 1;
      for (let i = 0; i < n; i++) { if (tipo0[i] !== 1) orden[a++] = i; else orden[z--] = i; if (dia0[i] > dmax) dmax = dia0[i]; }
      nEdif = a;
      const xyz = new Float32Array(n * 3), rgb = new Uint8Array(n * 3), cf = new Uint8Array(n * 3), t = new Float32Array(n);
      const mn = [1e9, 1e9, 1e9], mx = [-1e9, -1e9, -1e9];
      for (let k = 0; k < n; k++) { const i = orden[k];
        for (let c = 0; c < 3; c++) { const v = xyz0[i * 3 + c]; xyz[k * 3 + c] = v; rgb[k * 3 + c] = rgb0[i * 3 + c]; if (k < nEdif) { if (v < mn[c]) mn[c] = v; if (v > mx[c]) mx[c] = v; } }
        t[k] = dia0[i];
        // color por fecha: azul (inicio) → verde → amarillo (corte); el entorno en gris
        if (tipo0[i] === 1) { cf[k * 3] = cf[k * 3 + 1] = cf[k * 3 + 2] = 90; continue; }
        const f = dia0[i] / dmax, r = f < 0.5 ? 30 + f * 2 * 10 : 40 + (f - 0.5) * 2 * 210, g = f < 0.5 ? 90 + f * 2 * 110 : 200 - (f - 0.5) * 2 * 10, b = f < 0.5 ? 200 - f * 2 * 130 : 70 - (f - 0.5) * 2 * 50;
        cf[k * 3] = r; cf[k * 3 + 1] = g; cf[k * 3 + 2] = b; }
      bufs.p = buf(xyz); bufs.rgb = buf(rgb); bufs.fecha = buf(cf); bufs.t = buf(t);
      cam.t = mn.map((v, i) => (v + mx[i]) / 2); radio = Math.hypot(mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2]) / 2; cam.d = radio * 2.1; zr = [mn[2], mx[2]];
      return {n, nEdif, dmax};
    }
    function colores(dron) { colEl = {}; (dron.elementos || []).forEach(f => colEl[f.id] = COL_EST[ESTADOS_ORDEN.indexOf(f.estado)] || COL_EST[4]); }
    function dibujar() {
      if (!cv || !gl) return; const w = cv.clientWidth, h = cv.clientHeight; if (!w || !h) return; const dpr = Math.min(2, devicePixelRatio || 1);
      if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
      gl.viewport(0, 0, cv.width, cv.height); gl.clearColor(0.03, 0.05, 0.09, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST);
      const e = ojo(), mvp = mul(persp(0.8, cv.width / Math.max(1, cv.height), Math.max(0.05, cam.d - radio * 3), cam.d + radio * 4), mira(e, cam.t));
      if (cfg.nube && n) {
        gl.useProgram(pP); gl.disable(gl.BLEND); gl.depthMask(true);
        gl.uniformMatrix4fv(gl.getUniformLocation(pP, "mvp"), false, mvp); gl.uniform1f(gl.getUniformLocation(pP, "sz"), cfg.tam * dpr); gl.uniform1f(gl.getUniformLocation(pP, "zmax"), cfg.zmax);
        gl.uniform1f(gl.getUniformLocation(pP, "tmax"), cfg.tmax);
        const aP = gl.getAttribLocation(pP, "p"), aC = gl.getAttribLocation(pP, "c"), aT = gl.getAttribLocation(pP, "t");
        gl.bindBuffer(gl.ARRAY_BUFFER, bufs.p); gl.enableVertexAttribArray(aP); gl.vertexAttribPointer(aP, 3, gl.FLOAT, false, 0, 0);
        if (bufs.t) { gl.bindBuffer(gl.ARRAY_BUFFER, bufs.t); gl.enableVertexAttribArray(aT); gl.vertexAttribPointer(aT, 1, gl.FLOAT, false, 0, 0); }
        else { gl.disableVertexAttribArray(aT); gl.vertexAttrib1f(aT, 0); }
        gl.bindBuffer(gl.ARRAY_BUFFER, bufs[cfg.modo]); gl.enableVertexAttribArray(aC); gl.vertexAttribPointer(aC, 3, gl.UNSIGNED_BYTE, true, 0, 0);
        gl.drawArrays(gl.POINTS, 0, cfg.entorno ? n : nEdif); gl.disableVertexAttribArray(aC); if (bufs.t) gl.disableVertexAttribArray(aT);
      }
      if (cfg.malla && rangos.length) {
        gl.useProgram(pM); gl.uniformMatrix4fv(gl.getUniformLocation(pM, "mvp"), false, mvp); gl.uniform1f(gl.getUniformLocation(pM, "zmax"), cfg.zmax);
        const lz = [e[0] - cam.t[0] + radio, e[1] - cam.t[1] - radio, e[2] - cam.t[2] + radio * 2], L = Math.hypot(...lz); gl.uniform3f(gl.getUniformLocation(pM, "luz"), lz[0] / L, lz[1] / L, lz[2] / L);
        const aP = gl.getAttribLocation(pM, "p"), aN = gl.getAttribLocation(pM, "n");
        gl.bindBuffer(gl.ARRAY_BUFFER, bufs.mP); gl.enableVertexAttribArray(aP); gl.vertexAttribPointer(aP, 3, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, bufs.mN); gl.enableVertexAttribArray(aN); gl.vertexAttribPointer(aN, 3, gl.FLOAT, false, 0, 0);
        gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(!cfg.nube || !n);
        const conPts = cfg.nube && n, uc = gl.getUniformLocation(pM, "col");
        if (cfg.colorEl) rangos.forEach(r => { const c = cfg.colorEl(r.id); if (c) { gl.uniform4f(uc, c[0], c[1], c[2], c[3]); gl.drawArrays(gl.TRIANGLES, r.ini, r.n); } });
        else rangos.forEach(r => { const c = colEl[r.id] || COL_EST[4], hecho = c === COL_EST[0] || c === COL_EST[1];
          gl.uniform4f(uc, c[0], c[1], c[2], conPts ? (hecho ? 0.10 : c === COL_EST[3] ? 0.30 : 0.14) : 0.9); gl.drawArrays(gl.TRIANGLES, r.ini, r.n); });
        gl.disableVertexAttribArray(aN); gl.depthMask(true);
      }
    }
    return {montar, cargarMalla, cargarNube, cargarEtapas, colores, dibujar, cfg, zr: () => zr, listo: () => n > 0, tieneMalla: () => rangos.length > 0};
  }
  const NUBE = crearVisor();
  const ESTADOS_ORDEN = ["construido", "inferido", "dudoso", "no_construido", "no_observable"];
  const LEY = {
    rgb: [["Color real de las fotos", "linear-gradient(90deg,#b8b8b4,#c9a77a,#f2c21a)"]],
    dist: [["≤ 4 cm del modelo", "#16A34A"], ["4–10 cm", "#F5B00B"], ["> 10 cm", "#DC2626"], ["fuera del modelo (> 1 m)", "#D932D9"]],
    est: [["Construido", "#16A34A"], ["Inferido", "#219EB8"], ["Dudoso", "#F59E0B"], ["No construido", "#DC2626"], ["No observable", "#8C99B2"], ["Fuera del modelo", "#D932D9"]]};

  function cerrarNube() { const v = $q("#bbVenNube"); if (v && !v.hidden) v._cerrar(); const c = $q("#iaNube"); if (c && c.dataset.abierto) { c.dataset.abierto = ""; c.innerHTML = ""; if ($q("#iaDronVer")) $q("#iaDronVer").textContent = "🛸 Ver la nube de puntos en 3D"; } }
  async function abrirVisorNube() {
    const caja = $q("#iaNube"); if (!caja) return;
    if (caja.dataset.abierto) return cerrarNube();
    caja.dataset.abierto = 1; $q("#iaDronVer").textContent = "✕ Cerrar la ventana de la nube";
    const vn = ventana("bbVenNube", "Nube de puntos del dron · " + (IA.dron ? IA.dron.nombre : ""), caja, {ancho: Math.min(1180, innerWidth - 60), alto: innerHeight - 60, icono: "🛸",
      alCerrar: () => { caja.dataset.abierto = ""; caja.innerHTML = ""; if ($q("#iaDronVer")) $q("#iaDronVer").textContent = "🛸 Ver la nube de puntos en 3D"; }});
    vn.style.left = "30px"; vn.style.top = "30px";
    caja.innerHTML = `<div class="fila" style="margin:10px 0 6px;gap:8px;flex-wrap:wrap;align-items:center">
        <div class="seg" id="iaNubeModo"><button class="on" data-m="rgb">Color real</button><button data-m="dist">Distancia al modelo</button><button data-m="est">Estado del elemento</button></div>
        <label class="nota" style="margin:0"><input type="checkbox" id="iaNubeMalla" checked> modelo BIM</label>
        <label class="nota" style="margin:0"><input type="checkbox" id="iaNubePts" checked> nube</label>
        <label class="nota" style="margin:0" title="Puntos que no caen sobre ningún elemento del modelo: terreno, excavación, grúa, andamio, vecinos, material"><input type="checkbox" id="iaNubeEnt"> entorno (terreno, grúa, vecinos)</label>
        <label class="nota" style="margin:0">tamaño <input type="range" id="iaNubeTam" min="1" max="6" step="0.5" value="2" style="width:70px"></label>
        <label class="nota" style="margin:0">cortar en altura <input type="range" id="iaNubeZ" min="0" max="1000" value="1000" style="width:120px"> <span id="iaNubeZt"></span></label>
        <span style="flex:1"></span><a class="btn sm" href="/api/ia/escaneo/nube.ply" download>Descargar nube alineada (.ply)</a>${/^sintética/.test(IA.dron.nombre) ? '<a class="btn sm" href="/api/ia/escaneo/simulada.ply" download title="Tal cual saldría de WebODM: sin alinear y, si viene del IFC, en coordenadas UTM">Descargar nube simulada (.ply)</a>' : ""}</div>
      <div id="iaNubeLienzo" style="position:relative;height:560px;border-radius:10px;overflow:hidden;border:1px solid var(--bd)"><div class="vacio" style="position:absolute;inset:0;display:grid;place-items:center">Cargando puntos…</div></div>
      <div class="ia-sem" id="iaNubeLey" style="margin-top:6px;font-size:11.5px"></div>
      <div class="nota">Arrastra para girar · rueda para acercar · clic derecho o Shift para desplazar · el modelo se colorea por el estado que decidió el sistema.</div>`;
    const lienzo = $q("#iaNubeLienzo");
    if (window.ResizeObserver && !lienzo._ro) { lienzo._ro = new ResizeObserver(() => NUBE.dibujar()); lienzo._ro.observe(lienzo); }
    if (!NUBE.montar(lienzo)) { lienzo.innerHTML = '<div class="vacio">Este navegador no tiene WebGL</div>'; return; }
    try {
      if (!NUBE.tieneMalla()) NUBE.cargarMalla(S.geo || await (await fetch("/api/geometria")).json());
      const r = await fetch("/api/ia/escaneo/nube.bin"); if (!r.ok) throw new Error((await r.json()).error);
      const info = NUBE.cargarNube(await r.arrayBuffer());
      NUBE.colores(IA.dron); lienzo.querySelector(".vacio")?.remove();
      $q("#iaNubeZt").textContent = "todo";
      const ley = () => { $q("#iaNubeLey").innerHTML = LEY[NUBE.cfg.modo === "rgb" ? "rgb" : NUBE.cfg.modo].map(([t, c]) => `<span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;background:${c}"></i>${t}</span>`).join("") +
        `<span class="nota">${num(NUBE.cfg.entorno ? info.n : info.nEdif, 0)} puntos mostrados${NUBE.cfg.entorno ? "" : ` (sobre el modelo; ${num(info.n - info.nEdif, 0)} de entorno ocultos)`}</span>` +
        `<span class="nota">Modelo: <b style="color:#DC2626">rojo = aún no construido</b> (por eso ahí no hay puntos) · verde = construido · gris = el dron no lo ve</span>`; };
      ley();
      caja.querySelectorAll("#iaNubeModo button").forEach(b => b.onclick = () => { caja.querySelectorAll("#iaNubeModo button").forEach(x => x.classList.toggle("on", x === b)); NUBE.cfg.modo = b.dataset.m; ley(); NUBE.dibujar(); });
      $q("#iaNubeMalla").onchange = ev => { NUBE.cfg.malla = ev.target.checked; NUBE.dibujar(); };
      $q("#iaNubePts").onchange = ev => { NUBE.cfg.nube = ev.target.checked; NUBE.dibujar(); };
      $q("#iaNubeEnt").onchange = ev => { NUBE.cfg.entorno = ev.target.checked; ley(); NUBE.dibujar(); };
      $q("#iaNubeTam").oninput = ev => { NUBE.cfg.tam = +ev.target.value; NUBE.dibujar(); };
      $q("#iaNubeZ").oninput = ev => { const [a, b] = NUBE.zr(), v = +ev.target.value; NUBE.cfg.zmax = v >= 1000 ? 1e9 : a + (b - a) * v / 1000;
        $q("#iaNubeZt").textContent = v >= 1000 ? "todo" : `z ≤ ${num(NUBE.cfg.zmax, 1)} m`; NUBE.dibujar(); };
      NUBE.dibujar();
    } catch (err) { lienzo.innerHTML = `<div class="vacio">${e_(err.message)}</div>`; }
  }

  /* ================================================================ VERSIONES DE AVANCE · roles · «Compartir cambios» */
  const fh = ts => ts ? `${ts.slice(8, 10)}/${ts.slice(5, 7)}/${ts.slice(0, 4)} ${ts.slice(11, 16)}` : "";
  function aplicarRol() {                                   // el lector no ve botones que escriben (el servidor igual los rechaza)
    if (escribe()) return;
    ["#iaDronSubir", "#iaDronDemo", "#iaDronArchivo"].forEach(sel => { const x = $q(sel); if (x) x.hidden = true; });
  }
  function barraVersiones() {
    const st = IA.estado; if (!st) return;
    const v = st.version_vista;
    if (v && !$q("#iaVistaCinta")) {
      const c = document.createElement("div"); c.id = "iaVistaCinta"; c.className = "ia-vista-cinta";
      c.innerHTML = `👁 Versión <b>${v.n}</b> compartida por <b>${e_(v.autor)}</b> el ${e_(fh(v.fecha))}${v.nota ? ` · «${e_(v.nota)}»` : ""} · solo lectura`
        + (st.rol === "ingeniero" ? `<a href="/salir">Volver al borrador</a>` : st.por_enlace ? `<a href="/salir">Ver la última versión</a>` : "");
      document.body.prepend(c);
    }
    aplicarRol();
    const hdr = document.querySelector("header"); if (!hdr || $q("#iaRol")) return;
    const el = document.createElement("span"); el.id = "iaRol"; el.className = "ia-rol";
    if (st.rol === "ingeniero" && !v)
      el.innerHTML = `<span title="${st.roles_activos ? "Ingeniero" : "Modo local: todos pueden registrar"}">🛠 <b>${e_(st.roles_activos ? st.nombre || "equipo" : "local")}</b></span> <span id="iaPend" class="nota" style="margin:0"></span>
        <button class="btn sm pri" id="iaCompartir" title="Crea una versión del avance (registros, dron, hallazgos) y un enlace para que el equipo la vea">⇪ Compartir cambios</button>`;
    else
      el.innerHTML = `👁 Lectura${v ? ` · versión ${v.n} del ${e_(fh(v.fecha).slice(0, 10))}` : " · aún no hay versiones compartidas"}`;
    hdr.appendChild(el);
    const b = $q("#iaCompartir"); if (b) { b.onclick = abrirCompartir; contarPendiente(); }
  }
  async function contarPendiente() {
    try {
      const p = await pide("/api/avance/pendiente"), el = $q("#iaPend"); if (!el) return;
      const n = p.elementos.nuevos.length + p.elementos.cambiados.length + p.elementos.quitados.length + (p.dron ? 1 : 0) + p.hallazgos_revisados.length;
      el.textContent = p.hay_cambios ? `● ${n || p.partidas.length || 1} sin compartir` : "✔ compartido";
      el.title = p.hay_cambios ? p.texto.join(" ") : "No hay cambios pendientes de compartir";
    } catch (_) {}
  }
  async function abrirCompartir() {
    let o = $q("#iaCompO");
    if (!o) { o = document.createElement("div"); o.id = "iaCompO"; o.className = "ia-sim-o"; document.body.appendChild(o); }
    o.innerHTML = `<div class="ia-sim" style="width:min(640px,100%);padding-top:14px"><h3 style="margin:0 0 8px">⇪ Compartir cambios</h3>
      <div id="iaCompC"><div class="vacio">Calculando qué cambió…</div></div></div>`;
    o.hidden = false;
    const cerrarComp = dialogo(o, () => { o.hidden = true; }, "Compartir cambios");
    o.onclick = ev => { if (ev.target === o) cerrarComp(); };
    const C = $q("#iaCompC");
    try {
      const p = await pide("/api/avance/pendiente"), dv = p.valorizado_cd, sig = (p.desde_version || 0) + 1;
      C.innerHTML = `<div class="nota" style="margin:0 0 8px">${p.desde_version ? `Respecto de la versión ${p.desde_version}` : "Primera versión compartida"} · corte ${e_(fmtD(p.corte))}</div>
        ${p.hay_cambios ? `<ul style="margin:0 0 10px;padding-left:18px">${p.texto.map(t => `<li>${e_(t)}</li>`).join("")}</ul>` : `<div class="vacio">No hay cambios desde la última versión compartida.</div>`}
        <div class="ia-kv"><div>Valorizado (CD)</div><div>${sol(dv.antes)} → <b>${sol(dv.despues)}</b></div></div>
        <label class="nota" style="display:block;margin:10px 0 0">Nota para el equipo <input class="inp" id="iaCompNota" maxlength="500" style="width:100%" placeholder="p. ej. Losa del piso 3 y vuelo del lunes"></label>
        <div class="fila" style="justify-content:flex-end;gap:6px;margin:10px 0 0"><button class="btn sm" id="iaCompX">Cancelar</button>
          <button class="btn sm pri" id="iaCompOk" ${p.hay_cambios ? "" : "disabled"}>Compartir versión ${sig}</button></div>`;
      $q("#iaCompX").onclick = cerrarComp; $q("#iaCompNota").focus();
      $q("#iaCompOk").onclick = async () => {
        $q("#iaCompOk").disabled = true;
        try {
          const r = await pide("/api/avance/compartir", {nota: $q("#iaCompNota").value, autor: localStorage.getItem("nexoIA_usuario") || ""});
          C.innerHTML = `<div class="ia-ok" style="margin:0 0 8px">✔ Versión ${r.n} compartida por ${e_(r.autor)}</div>
            <div class="nota" style="margin:0 0 6px">Cualquiera con este enlace ve esta versión (solo lectura): panel, costos, auditoría, dron y visor.</div>
            <div class="fila" style="gap:6px;margin:0"><input class="inp" id="iaCompUrl" aria-label="Enlace de la versión compartida" readonly value="${e_(r.enlace_url)}" style="flex:1">
              <button class="btn sm pri" id="iaCompCopiar">Copiar</button><button class="btn sm" id="iaCompX2">Cerrar</button></div>`;
          $q("#iaCompCopiar").onclick = () => { const i = $q("#iaCompUrl"); i.select();
            (navigator.clipboard ? navigator.clipboard.writeText(i.value) : Promise.reject()).then(() => aviso("Enlace copiado"), () => document.execCommand("copy")); };
          $q("#iaCompX2").onclick = cerrarComp; $q("#iaCompCopiar").focus();
          contarPendiente(); if ($q("#iaVers")) pintarVersiones();
        } catch (err) { C.insertAdjacentHTML("beforeend", `<div class="ia-mal">${e_(err.message)}</div>`); $q("#iaCompOk").disabled = false; }
      };
    } catch (err) { C.innerHTML = `<div class="ia-mal">${e_(err.message)}</div>`; }
  }
  async function pintarVersiones() {
    const box = slot("config", "iaVers", `<h3>Versiones de avance compartidas</h3><div id="iaVersC"></div>
      <div class="fila" id="iaImpRevit" style="margin:8px 0 0;gap:8px;align-items:center" hidden><span class="nota" style="margin:0">Traer el avance registrado en Revit (registros_&lt;modelo&gt;.json):</span>
        <input type="file" accept=".json" class="inp" id="iaImpRevitF" aria-label="Archivo registros de Revit" style="max-width:260px"></div>`);
    if (!box) return;
    if (escribe() && $q("#iaImpRevit")) { $q("#iaImpRevit").hidden = false; $q("#iaImpRevitF").onchange = ev => ev.target.files[0] && importarAvanceRevit(ev.target.files[0]); }
    try {
      const r = await pide("/api/avance/versiones");
      $q("#iaVersC").innerHTML = !r.versiones.length ? `<div class="vacio">Aún no hay versiones. Un ingeniero las crea con «⇪ Compartir cambios».</div>` :
        `<div class="nota" style="margin:0 0 6px">${r.cadena.integra ? `<span class="ia-ok">✔ Cadena íntegra</span>: ninguna versión fue modificada`
          : `<span class="ia-mal">✖ ${e_(r.cadena.problemas.map(x => `v${x.n}: ${x.motivo}`).join("; "))}</span>`} · ${r.versiones.length} versión(es)</div>
        <table><thead><tr><th>N</th><th>Fecha</th><th>Autor</th><th>Nota y cambios</th><th>Valorizado</th><th>Δ CD</th><th></th></tr></thead>
        <tbody>${r.versiones.map(v => `<tr><td><b>${v.n}</b></td><td class="nota">${e_(fh(v.fecha))}</td><td>${e_(v.autor)}</td>
          <td>${e_(v.nota)}<div class="nota" style="margin:0">${e_((v.texto || []).join(" "))}</div></td><td>${sol(v.valorizado)}</td>
          <td>${v.delta_cd >= 0 ? "+" : ""}${sol(v.delta_cd)}</td>
          <td style="white-space:nowrap"><a href="/v/${e_(v.enlace)}" title="Abrir esta versión (solo lectura)">Ver</a> · <a href="/api/registros.json?avance=${v.n}" title="Registros de esta versión para colorear el modelo en Revit">⬇ Revit</a></td></tr>`).join("")}</tbody></table>`;
    } catch (err) { $q("#iaVersC").innerHTML = e_(err.message); }
  }

  /* ================================================================ PRECIOS UNITARIOS VIGENTES · puente con Revit */
  async function pintarPrecios() {
    const box = slot("valorizaciones", "iaPrecios", `<h3>Precios unitarios vigentes · dashboard y Revit</h3><div id="iaPreciosC"></div>`);
    if (!box) return;
    try {
      const [r, rv] = await Promise.all([pide("/api/precios"), pide("/api/revit/resumen")]);
      const v = r.vigente, pend = r.revisiones.filter(x => !x.aprobada);
      $q("#iaPreciosC").innerHTML = `<div class="nota" style="margin:0 0 8px">${v.n ? `Versión de precios <b>${v.n}</b> aprobada por ${e_(v.autor)} el ${e_(fh(v.fecha))}` : "Rigen los P.U. del contrato (sin aprobaciones)"}
          · ${r.cadena.integra ? `<span class="ia-ok">✔ historial íntegro</span>` : `<span class="ia-mal">✖ historial alterado</span>`}.
          Una cotización guardada abajo («Cotizaciones y variaciones») no cambia nada hasta que un ingeniero la aprueba.</div>
        ${pend.length ? `<table><thead><tr><th>Cotización por aprobar</th><th>Precio</th><th>Partidas</th><th>Δ presupuesto CD</th><th></th></tr></thead><tbody>
          ${pend.map(x => `<tr><td>${e_(x.recurso)}<div class="nota" style="margin:0">${e_(x.fuente || "")}</div></td><td>${e_(x.precio)} / ${e_(x.unidad)}</td>
            <td>${e_(x.partidas.join(", "))}</td><td>${x.delta_cd >= 0 ? "+" : ""}${sol(x.delta_cd)}</td>
            <td>${escribe() ? `<button class="btn sm pri" data-aprobar="${e_(x.id)}">Aprobar</button>` : ""}</td></tr>`).join("")}</tbody></table>` : ""}
        ${r.versiones.length ? `<div class="lbl" style="margin-top:8px">Historial de precios</div><table><tbody>${r.versiones.map(x => `<tr><td><b>v${x.n}</b></td>
          <td class="nota">${e_(fh(x.fecha))}</td><td>${e_(x.autor)}</td><td>${e_(x.partidas.join(", "))}<div class="nota" style="margin:0">${e_(x.nota)}</div></td>
          <td>${x.delta_cd_presupuesto >= 0 ? "+" : ""}${sol(x.delta_cd_presupuesto)}</td></tr>`).join("")}</tbody></table>` : ""}
        <div class="fila" style="margin:10px 0 0;gap:8px;flex-wrap:wrap;align-items:center">
          <a class="btn sm" href="/api/revit/paquete.zip" download>⬇ Paquete para Revit</a>
          <span class="nota" style="margin:0">${rv.partidas_cambiadas ? `${rv.partidas_cambiadas} partida(s) y ${rv.elementos_cambiados} elemento(s) con VZ_Monto_Contractual nuevo (Δ ${sol(rv.delta_monto)})` : "Revit ya tiene estos precios (sin cambios respecto del contrato)"}</span></div>
        ${rv.huerfanos.length ? `<div class="ia-mal" style="margin-top:6px">⚠ ${rv.huerfanos.length} elemento(s) con avance ya no existen en este modelo (${sol(rv.monto_cd)} no se cuentan): ${e_(rv.huerfanos.slice(0, 8).map(h => h.id).join(", "))}</div>` : ""}`;
      $q("#iaPreciosC").querySelectorAll("[data-aprobar]").forEach(b => b.onclick = async () => {
        const nota = prompt("Nota de la aprobación (queda en el historial):", "Cotización aprobada"); if (nota === null) return;
        try { const a = await pide("/api/precios/aprobar", {revision: b.dataset.aprobar, nota});
          aviso(`Precios v${a.n} vigentes: ${a.cambios.length} partida(s)`); IA.costos = null; if (typeof cargarDatos === "function") await cargarDatos(); pintarPrecios(); contarPendiente();
        } catch (err) { alert(err.message); }
      });
    } catch (err) { $q("#iaPreciosC").innerHTML = e_(err.message); }
  }
  async function importarAvanceRevit(archivo) {
    try {
      const registros = JSON.parse(await archivo.text());
      const r = await pide("/api/revit/importar-avance", {registros});
      const t = r.cambios.hay_cambios ? r.cambios.texto.join(" ") : "Es igual al borrador actual.";
      if (!r.cambios.hay_cambios) return alert(t);
      if (!confirm(`Avance desde Revit:\n${t}${r.elementos_fuera_del_modelo.length ? `\n⚠ ${r.elementos_fuera_del_modelo.length} elemento(s) no existen en este modelo.` : ""}\n\n¿Reemplazar el borrador con este avance? (lo compartido no cambia)`)) return;
      await pide("/api/revit/importar-avance", {registros, aplicar: true});
      aviso("Avance de Revit importado al borrador"); if (typeof cargarDatos === "function") await cargarDatos(); contarPendiente();
    } catch (err) { alert(err.message); }
  }

  function ordenarValorizaciones() {               // cotizaciones (propuestas) debajo de lo vigente, junto a los precios que alimentan
    const cot = $q("#apuRevision"), pre = $q("#iaPrecios");
    if (cot && pre && pre.nextElementSibling !== cot) pre.after(cot);
  }

  /* ================================================================ MARCA · BIMbo (antes NEXO OBRA) */
  const MARCA = "BIMbo";
  function aplicarMarca() {
    const cambia = el => { if (el && /NEXO OBRA \(NO\)|NEXO OBRA/.test(el.textContent)) el.textContent = el.textContent.replace(/NEXO OBRA \(NO\)|NEXO OBRA/g, MARCA); };
    if (/NEXO/.test(document.title)) document.title = MARCA + " · obra y costos";
    const mk = document.querySelector(".logo .mk"); if (mk && mk.textContent !== "B") mk.textContent = "B";
    cambia(document.querySelector(".logo .nm")); cambia($q("#crumbObra"));
  }
  aplicarMarca();
  const crumb = $q("#crumbObra");
  if (crumb && window.MutationObserver) new MutationObserver(aplicarMarca).observe(crumb, {childList: true, characterData: true, subtree: true});

  window.BIMbo = Object.assign(window.BIMbo || {}, {abrirChat});

  /* ================================================================ PESTAÑA «Avance por dron» en el menú lateral
     El panel no se modifica: se agrega la página al registro de navegación (TITULOS), un enlace en el riel, la sección
     #pag-dron y un pintar() que sabe dibujarla. ir("dron"), el historial (#dron) y el riel funcionan como las demás. */
  function paginaDron() {
    try { if (typeof TITULOS === "object" && !TITULOS.dron) TITULOS.dron = "Avance por dron"; } catch (_) { return; }
    const main = document.querySelector("main");
    if (main && !$q("#pag-dron")) { const sec = document.createElement("section"); sec.className = "pag"; sec.id = "pag-dron"; sec.hidden = true; main.appendChild(sec); }
    const parte = document.querySelector('#rail a[data-pag="parte"]');
    if (parte && !document.querySelector('#rail a[data-pag="dron"]')) {
      const a = document.createElement("a"); a.dataset.pag = "dron"; a.innerHTML = "<i>🛸</i><span>Avance por dron</span>"; a.title = "Avance por dron · nube de puntos vs. modelo";
      a.addEventListener("click", () => ir("dron")); parte.after(a);
    }
    try {
      const orig = pintar;
      const nuevo = function () { if (typeof S !== "undefined" && S.pag === "dron") { if (!S.datos) return; pintarDron(); try { V.colorear(); } catch (_) {} return; } return orig.apply(this, arguments); };
      eval("pintar = nuevo");
    } catch (err) { console.error("[IA] pestaña del dron", err); }
    if (location.hash === "#dron") ir("dron");
  }
  paginaDron();
  window.BIMbo = Object.assign(window.BIMbo || {}, {irDron: () => ir("dron")});

  /* ================================================================ enganche con el panel */
  function envolver(nombre, extra) {
    const orig = window[nombre] || eval(nombre);            // las funciones del panel son globales
    const nueva = function () { const r = orig.apply(this, arguments); try { extra(); } catch (err) { console.error("[IA]", err); } return r; };
    try { eval(nombre + " = nueva"); } catch (err) { console.error("[IA] no se pudo enganchar " + nombre, err); }
  }
  envolver("pControl", pintarAuditoria);
  envolver("pParte", pintarParte);
  envolver("pValorizaciones", () => { pintarSemaforo(); pintarCostos(); pintarPrecios(); setTimeout(ordenarValorizaciones, 0); });
  envolver("pConfig", () => { pintarTraza(); pintarVersiones(); });
  /* ================================================================ SELECTOR DE MODELO Y VERSIÓN (cabecera) */
  async function selectorModelo() {
    let r; try { r = await pide("/api/modelos"); } catch (_) { return; }
    const hdr = document.querySelector("header"), sp = hdr && hdr.querySelector(".sp"); if (!hdr) return;
    const actual = r.actual, m = r.modelos.find(x => x.id === actual.id);
    if (r.modelos.length === 1 && (!m || m.versiones.length <= 1)) return;   // nada que elegir: no ocupar la cabecera
    const el = document.createElement("label"); el.className = "campo"; el.style.marginLeft = "10px";
    el.innerHTML = `Modelo <select class="inp" id="iaModelo">${r.modelos.map(x => `<option value="${e_(x.id)}" ${x.id === actual.id ? "selected" : ""}>${e_(x.nombre)}</option>`).join("")}</select>
      <select class="inp" id="iaVersion" title="Versión publicada desde Revit">${(m ? m.versiones : []).map((v, i) => `<option value="${e_(v.version)}" ${v.version === actual.version ? "selected" : ""}>${e_(v.version)}${i === 0 ? " · vigente" : ""}</option>`).join("")}</select>`;
    hdr.insertBefore(el, sp ? sp.nextSibling : null);
    const cambiar = (mid, ver) => {
      document.cookie = `nexo_modelo=${encodeURIComponent(mid)}; path=/; max-age=2592000; samesite=lax`;
      document.cookie = ver ? `nexo_version=${encodeURIComponent(ver)}; path=/; max-age=2592000; samesite=lax` : "nexo_version=; path=/; max-age=0";
      location.reload();
    };
    $q("#iaModelo").onchange = ev => cambiar(ev.target.value, "");
    $q("#iaVersion").onchange = ev => cambiar(actual.id, ev.target.selectedIndex === 0 ? "" : ev.target.value);
    if (m && m.versiones[0].version !== actual.version) aviso(`Estás viendo la versión ${actual.version}; la vigente es ${m.versiones[0].version}`);
  }
  selectorModelo();
  pide("/api/ia/estado").then(st => { IA.estado = st; barraVersiones(); }).catch(() => {});
  if (typeof S !== "undefined" && S.datos) pintar();
})();
