/* BIMbo · panorama visual del Inicio + robot que saluda. Lo inyecta nexo/api/http.py (después de nexo_ia.js).
   No modifica el panel: agrega secciones en #pag-inicio y un asistente flotante. Datos: GET /api/ia/panorama.
   Gráficos en SVG/HTML sin librerías. Paletas validadas (dataviz/validate_palette.js, modo oscuro, superficie #0E1524).
   Movimiento: solo la primera vez y nunca si el sistema pide reducirlo. Cada gráfico tiene «Ver datos» (tabla). */
(function () {
  "use strict";
  const $ = s => document.querySelector(s);
  const e_ = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const sol = x => x == null ? "—" : "S/ " + Number(x).toLocaleString("es-PE", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const solC = x => x == null ? "—" : Math.abs(x) >= 1e6 ? "S/ " + (x / 1e6).toLocaleString("es-PE", {maximumFractionDigits: 2}) + " M"
    : Math.abs(x) >= 1e3 ? "S/ " + (x / 1e3).toLocaleString("es-PE", {maximumFractionDigits: 1}) + " mil" : sol(x);
  const pct = (x, d = 1) => x == null ? "—" : Number(x).toLocaleString("es-PE", {maximumFractionDigits: d}) + " %";
  const MOV = !matchMedia("(prefers-reduced-motion: reduce)").matches;
  const MES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "set", "oct", "nov", "dic"];
  const mesDe = f => MES[+f.slice(5, 7) - 1] + " " + f.slice(2, 4);
  // paletas validadas para la superficie oscura (todas PASS)
  const CAT = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23"];
  const SERIE = {pv: "#d28e05", ev: "#338ced"};
  const DRON = [["construido", "Construido", "#0aac23"], ["inferido", "Inferido", "#338ced"], ["dudoso", "Dudoso", "#d28e05"],
                ["no_observable", "No observable", "#9887ef"], ["no_construido", "No construido", "#e76624"]];
  const V = {firma: null, animado: false, datos: null};

  /* ---------------------------------------------------------------- tooltip compartido */
  const tip = document.createElement("div"); tip.className = "bv-tip"; tip.setAttribute("role", "tooltip"); tip.hidden = true; document.body.appendChild(tip);
  const ocultar = () => { tip.hidden = true; };
  addEventListener("scroll", ocultar, true); document.addEventListener("pointerleave", ocultar); addEventListener("blur", ocultar);
  document.addEventListener("pointermove", ev => {
    const t = ev.target.closest && ev.target.closest("[data-tip]");
    if (!t) { tip.hidden = true; return; }
    // Los atributos se decodifican al leer dataset: no volver a interpretarlos como HTML.
    tip.replaceChildren();
    let destino = tip;
    for (const fragmento of t.dataset.tip.split(/(<\/?b>|<br\s*\/?>)/i)) {
      if (/^<b>$/i.test(fragmento)) { const b = document.createElement("b"); tip.append(b); destino = b; }
      else if (/^<\/b>$/i.test(fragmento)) destino = tip;
      else if (/^<br\s*\/?>$/i.test(fragmento)) { tip.append(document.createElement("br")); destino = tip; }
      else destino.append(document.createTextNode(fragmento));
    }
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = Math.min(innerWidth - w - 8, ev.clientX + 14) + "px"; tip.style.top = Math.max(8, ev.clientY - h - 12) + "px";
  });

  function contar(el, fin, fmt) {                    // número que sube hasta su valor (una vez)
    if (!el) return;
    if (!MOV || V.animado) { el.textContent = fmt(fin); return; }
    const t0 = performance.now(), dur = 900;
    const paso = t => { const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3); el.textContent = fmt(fin * e); if (k < 1) requestAnimationFrame(paso); };
    requestAnimationFrame(paso);
  }
  const tabla = (cab, filas) => `<details class="bv-datos"><summary>Ver datos</summary><table><thead><tr>${cab.map(c => `<th>${e_(c)}</th>`).join("")}</tr></thead>
    <tbody>${filas.map(f => `<tr>${f.map((c, i) => `<td${i ? ' class="n"' : ""}>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></details>`;
  const leyenda = items => `<div class="bv-ley">${items.map(([t, c, v]) => `<span><i style="background:${c}"></i><em title="${e_(t)}">${e_(t)}</em>${v != null ? ` <b>${v}</b>` : ""}</span>`).join("")}</div>`;

  /* ---------------------------------------------------------------- donut */
  function donut(datos, centro, sub, titulo, fmt = sol) {
    const R = 78, C = 2 * Math.PI * R, tot = datos.reduce((s, d) => s + d.valor, 0) || 1, GAP = 2.5;
    let acc = 0;
    const arcos = datos.map((d, i) => {
      const len = Math.max(0, d.valor / tot * C - GAP), off = -acc; acc += d.valor / tot * C;
      return `<circle class="bv-arco" r="${R}" cx="110" cy="110" fill="none" stroke="${d.color}" stroke-width="26" stroke-dasharray="${len} ${C - len}"
        stroke-dashoffset="${off}" style="--i:${i};--c:${C}" data-tip="<b>${e_(d.etiqueta)}</b><br>${fmt(d.valor)} · ${pct(d.valor / tot * 100)}"></circle>`;
    }).join("");
    return `<div class="bv-donut"><svg viewBox="0 0 220 220" role="img" aria-label="${e_(titulo + ": " + datos.map(d => `${d.etiqueta} ${pct(d.valor / tot * 100)}`).join(", "))}">
        <circle r="${R}" cx="110" cy="110" fill="none" stroke="#1A2540" stroke-width="26"/><g transform="rotate(-90 110 110)">${arcos}</g>
        <text x="110" y="106" text-anchor="middle" class="bv-c1">${e_(centro)}</text><text x="110" y="128" text-anchor="middle" class="bv-c2">${e_(sub)}</text></svg>
      ${leyenda(datos.map(d => [d.etiqueta, d.color, pct(d.valor / tot * 100, 0)]))}</div>`;
  }

  /* ---------------------------------------------------------------- barras horizontales (alternativa a la dona) */
  function barrasH(datos, fmt = sol) {
    const max = Math.max(1e-9, ...datos.map(d => d.valor)), tot = datos.reduce((s, d) => s + d.valor, 0) || 1;
    return `<div class="bv-hbars">${datos.map((d, i) => `<div class="bv-hfila" data-tip="<b>${e_(d.etiqueta)}</b><br>${fmt(d.valor)} · ${pct(d.valor / tot * 100)}">
        <span class="bv-hlbl">${e_(d.etiqueta)}</span><span class="bv-htrack"><i style="--w:${(d.valor / max * 100).toFixed(1)}%;--i:${i};background:${d.color}"></i></span>
        <span class="bv-hval bv-hval-l">${fmt === sol ? solC(d.valor) : fmt(d.valor)}</span></div>`).join("")}</div>`;
  }
  const tablaAbierta = (cab, filas) => `<div class="bv-tablaw"><table><thead><tr>${cab.map(c => `<th>${e_(c)}</th>`).join("")}</tr></thead>
    <tbody>${filas.map(f => `<tr>${f.map((c, i) => `<td${i ? ' class="n"' : ""}>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;

  /* ---------------------------------------------------------------- curva acumulada (programado vs valorizado) */
  function lineaAcum(meses, corte) {
    const W = 680, H = 250, m = {l: 66, r: 26, t: 14, b: 34}, n = meses.length;
    let a = 0, b = 0; const pv = meses.map(x => (a += x.pv)), ev = meses.map(x => x.ev == null ? null : (b += x.ev));
    const tope = Math.max(1, a) * 1.05, X = i => m.l + (W - m.l - m.r) * (n > 1 ? i / (n - 1) : .5), Y = v => m.t + (H - m.t - m.b) * (1 - v / tope);
    let g = "";
    for (let k = 0; k <= 4; k++) { const v = tope / 4 * k; g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" class="bv-grid"/><text x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end" class="bv-ax">${solC(v).replace("S/ ", "")}</text>`; }
    const traza = (arr, col, dash) => { const pts = arr.map((v, i) => v == null ? null : `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).filter(Boolean);
      return `<polyline class="bv-linea${dash ? " bv-dash" : ""}" fill="none" stroke="${col}" stroke-width="2.5" stroke-linejoin="round" points="${pts.join(" ")}"/>` +
        arr.map((v, i) => v == null ? "" : `<circle cx="${X(i)}" cy="${Y(v)}" r="5" fill="${col}" stroke="#0E1524" stroke-width="2" data-tip="<b>${mesDe(meses[i].desde)}</b><br>Programado acum. ${sol(pv[i])}<br>Valorizado acum. ${ev[i] == null ? "—" : sol(ev[i])}"/>`).join(""); };
    meses.forEach((x, i) => { g += `<text x="${X(i)}" y="${H - 12}" text-anchor="middle" class="bv-ax${x.desde <= corte && corte <= x.hasta ? " bv-axhoy" : ""}">${mesDe(x.desde)}</text>`; });
    g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(0)}" y2="${Y(0)}" class="bv-base"/>` + traza(pv, SERIE.pv, true) + traza(ev, SERIE.ev, false);
    return `${leyenda([["Programado acumulado", SERIE.pv], ["Valorizado acumulado", SERIE.ev]])}<svg viewBox="0 0 ${W} ${H}" class="bv-svg" role="img" aria-label="Curva acumulada: programado ${sol(a)}, valorizado ${sol(b)}">${g}</svg>`;
  }

  /* ---------------------------------------------------------------- medidor SPI */
  function medidor(spi, estado) {
    if (spi == null) return '<div class="bv-vacio"><b>SPI no disponible</b><span>Falta cronograma o un monto programado calculable.</span></div>';
    const max = 1.5, v = Math.max(0, Math.min(max, spi ?? 0)), ang = -90 + v / max * 180;
    const arco = (a, b, col) => { const p = t => { const r = (-180 + t / max * 180) * Math.PI / 180; return [110 + 84 * Math.cos(r), 110 + 84 * Math.sin(r)]; };
      const [x1, y1] = p(a), [x2, y2] = p(b); return `<path d="M${x1.toFixed(1)} ${y1.toFixed(1)} A84 84 0 0 1 ${x2.toFixed(1)} ${y2.toFixed(1)}" stroke="${col}" stroke-width="14" fill="none" stroke-linecap="butt"/>`; };
    const cls = spi == null ? "" : spi >= 1 ? "ok" : spi >= 0.9 ? "warn" : "bad";
    const ico = {ok: "✔", warn: "▲", bad: "✖", "": "•"}[cls];
    return `<div class="bv-gauge"><svg viewBox="0 0 220 132" role="img" aria-label="SPI ${spi ?? "sin dato"}: ${e_(estado || "")}">
        ${arco(0, 0.885, "#B91C1C")}${arco(0.9, 0.985, "#B45309")}${arco(1.0, 1.5, "#15803D")}
        <text x="22" y="128" class="bv-c2">0</text><text x="198" y="128" text-anchor="end" class="bv-c2">1.5</text><text x="110" y="20" text-anchor="middle" class="bv-c2">1.0 = a tiempo</text>
        <g class="bv-aguja" style="--ang:${ang}deg"><line x1="110" y1="110" x2="110" y2="36" stroke="#F4F6FB" stroke-width="3" stroke-linecap="round"/><circle cx="110" cy="110" r="7" fill="#F4F6FB"/></g></svg>
      <div class="bv-gnum"><b data-cuenta="${spi ?? 0}">${spi == null ? "—" : spi.toFixed(2)}</b><span class="bv-est ${cls}">${ico} ${e_(estado || "sin programado aún")}</span></div></div>`;
  }

  /* ---------------------------------------------------------------- barras por mes (programado vs valorizado) */
  function barrasMeses(meses, corte) {
    const W = 680, H = 250, m = {l: 66, r: 12, t: 14, b: 34}, n = meses.length || 1;
    const max = Math.max(1, ...meses.map(x => Math.max(x.pv, x.ev || 0)));
    const escala = (() => { const p = Math.pow(10, Math.floor(Math.log10(max))), s = [1, 2, 2.5, 5, 10].map(k => k * p).find(k => max / k <= 4); return s; })();
    const tope = Math.ceil(max / escala) * escala, Y = v => m.t + (H - m.t - m.b) * (1 - v / tope), bw = (W - m.l - m.r) / n;
    let g = "";
    for (let v = 0; v <= tope + 1e-6; v += escala) g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" class="bv-grid"/><text x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end" class="bv-ax">${solC(v).replace("S/ ", "")}</text>`;
    const barra = (x, w, v, col, i, t) => { const y = Y(v), h = Y(0) - y, r = Math.min(4, w / 2, h);
      return `<path class="bv-barra" style="--i:${i}" fill="${col}" data-tip="${t}" d="M${x} ${Y(0)}V${y + r}Q${x} ${y} ${x + r} ${y}H${x + w - r}Q${x + w} ${y} ${x + w} ${y + r}V${Y(0)}Z"/>`; };
    meses.forEach((x, i) => {
      const x0 = m.l + i * bw, w = Math.max(4, bw * 0.34), hoy = x.desde <= corte && corte <= x.hasta;
      if (hoy) g += `<rect x="${x0 + 2}" y="${m.t}" width="${bw - 4}" height="${H - m.t - m.b}" rx="6" class="bv-hoy"/>`;
      const tt = `<b>${mesDe(x.desde)}</b><br>Programado ${sol(x.pv)}<br>Valorizado ${x.ev == null ? "aún no llega" : sol(x.ev)}${x.ev != null && x.pv ? `<br>Cumplimiento ${pct(x.ev / x.pv * 100, 0)}` : ""}`;
      g += barra(x0 + bw * 0.14, w, x.pv, SERIE.pv, i, tt);
      if (x.ev != null && x.ev > 0) g += barra(x0 + bw * 0.14 + w + 2, w, x.ev, SERIE.ev, i, tt);
      g += `<text x="${x0 + bw / 2}" y="${H - 12}" text-anchor="middle" class="bv-ax${hoy ? " bv-axhoy" : ""}">${mesDe(x.desde)}</text>`;
    });
    g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(0)}" y2="${Y(0)}" class="bv-base"/>`;
    return `${leyenda([["Programado (cronograma)", SERIE.pv], ["Valorizado (metrado × P.U.)", SERIE.ev]])}
      <svg viewBox="0 0 ${W} ${H}" class="bv-svg" role="img" aria-label="Programado y valorizado por mes">${g}</svg>
      ${tabla(["Mes", "Programado", "Valorizado", "Cumplimiento"], meses.map(x => [mesDe(x.desde), sol(x.pv), x.ev == null ? "—" : sol(x.ev), x.ev != null && x.pv ? pct(x.ev / x.pv * 100, 0) : "—"]))}`;
  }

  /* ---------------------------------------------------------------- estados del dron (barra apilada) */
  function dron(d) {
    if (!d) return `<div class="bv-vacio"><div class="bv-emoji" aria-hidden="true">🛸</div><b>Aún no hay vuelo del dron</b><span>Sube una nube de puntos o prueba con una sintética en Avance por dron.</span>
      <button class="btn sm pri" type="button" onclick="ir('dron')">Ir a Avance por dron</button></div>`;
    const tot = DRON.reduce((s, [k]) => s + (d.conteo[k] || 0), 0) || 1;
    return `<div class="bv-dronnum"><b data-cuenta="${d.avance_pct}">${pct(d.avance_pct)}</b><span>avance físico visto el ${e_(d.fecha.split("-").reverse().join("/"))}</span></div>
      <div class="bv-apilada" role="img" aria-label="Elementos por estado: ${DRON.map(([k, t]) => `${t} ${d.conteo[k] || 0}`).join(", ")}">${DRON.filter(([k]) => d.conteo[k]).map(([k, t, c], i) =>
        `<i class="bv-seg" style="--w:${(d.conteo[k] / tot * 100).toFixed(2)}%;--i:${i};background:${c}" data-tip="<b>${t}</b><br>${d.conteo[k]} elementos · ${pct(d.conteo[k] / tot * 100)}"></i>`).join("")}</div>
      ${leyenda(DRON.map(([k, t, c]) => [t, c, d.conteo[k] || 0]))}
      ${tabla(["Estado", "Elementos", "%"], DRON.map(([k, t]) => [t, d.conteo[k] || 0, pct((d.conteo[k] || 0) / tot * 100)]))}`;
  }

  /* ---------------------------------------------------------------- hallazgos por regla (barras horizontales) */
  function hallazgos(hs) {
    if (!hs.length) return `<div class="bv-vacio"><div class="bv-emoji" aria-hidden="true">✅</div><b>Sin hallazgos</b><span>La auditoría no encontró nada que revisar.</span></div>`;
    const max = Math.max(...hs.map(h => h.n)), top = hs.slice(0, 7);
    return `<div class="bv-hbars">${top.map((h, i) => `<div class="bv-hfila" data-tip="<b>${e_(h.regla)} · ${e_(h.nombre)}</b><br>${h.n} hallazgos · ${h.pendientes} sin revisar<br>${sol(h.soles)} de impacto">
        <span class="bv-hlbl"><b>${e_(h.regla)}</b> ${e_(h.nombre)}</span><span class="bv-htrack"><i style="--w:${(h.n / max * 100).toFixed(1)}%;--i:${i}"></i></span><span class="bv-hval">${h.n}</span></div>`).join("")}</div>
      <div class="bv-pie"><button class="btn sm" type="button" onclick="ir('control')">Revisar en Control</button></div>
      ${tabla(["Regla", "Hallazgos", "Sin revisar", "Impacto"], hs.map(h => [`${e_(h.regla)} ${e_(h.nombre)}`, h.n, h.pendientes, sol(h.soles)]))}`;
  }

  /* ---------------------------------------------------------------- banner: saludo + edificio que se llena con el avance */
  function edificio(avance, pisos) {
    pisos = Math.max(6, Math.min(14, pisos || 10));
    const H = 18, base = 210, lleno = Math.round(pisos * avance / 100);
    let p = "";
    for (let i = 0; i < pisos; i++) {
      const y = base - (i + 1) * H, ok = i < lleno;
      p += `<g class="bv-piso ${ok ? "ok" : ""}" style="--i:${i}"><rect x="70" y="${y}" width="112" height="${H - 3}" rx="2"/>${[0, 1, 2, 3, 4].map(k => `<rect class="vent" x="${78 + k * 21}" y="${y + 4}" width="12" height="${H - 11}" rx="1.5"/>`).join("")}</g>`;
    }
    return `<svg viewBox="0 0 260 230" class="bv-edif" aria-hidden="true">
      <defs><linearGradient id="bvCielo" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1E3A8A" stop-opacity=".55"/><stop offset="1" stop-color="#0E1524" stop-opacity="0"/></linearGradient></defs>
      <circle cx="200" cy="44" r="26" fill="url(#bvCielo)"/>
      <g class="bv-grua"><line x1="214" y1="${base}" x2="214" y2="${base - pisos * H - 34}" stroke="#E8BC6E" stroke-width="4"/>
        <line x1="150" y1="${base - pisos * H - 30}" x2="250" y2="${base - pisos * H - 30}" stroke="#E8BC6E" stroke-width="4"/>
        <g class="bv-gancho"><line x1="168" y1="${base - pisos * H - 30}" x2="168" y2="${base - pisos * H + 6}" stroke="#A3B0C4" stroke-width="1.5"/><rect x="161" y="${base - pisos * H + 6}" width="14" height="9" rx="2" fill="#E8BC6E"/></g></g>
      ${p}<rect x="40" y="${base}" width="200" height="4" rx="2" fill="#2C3D5E"/></svg>`;
  }

  /* ---------------------------------------------------------------- tipos de gráfico por tarjeta (el usuario elige) */
  const TIPOS = {
    comp: [["dona", "◔ Dona"], ["barras", "▤ Barras"], ["tabla", "▦ Tabla"]],
    caps: [["dona", "◔ Dona"], ["barras", "▤ Barras"], ["tabla", "▦ Tabla"]],
    meses: [["barras", "▥ Barras"], ["linea", "📈 Acumulado"], ["tabla", "▦ Tabla"]],
    dron: [["apilada", "▬ Barra"], ["dona", "◔ Dona"], ["tabla", "▦ Tabla"]],
    hall: [["barras", "▤ Barras"], ["dona", "◔ Dona"], ["tabla", "▦ Tabla"]],
  };
  const tipoDe = k => { const t = localStorage.getItem("bimbo_graf_" + k); return TIPOS[k].some(([x]) => x === t) ? t : TIPOS[k][0][0]; };
  const tarjeta = (k, titulo, cls = "") => `<div class="card bv-c ${cls}"><div class="bv-cab"><h3>${e_(titulo)}</h3>
      <div class="seg bv-tipo" role="group" aria-label="Tipo de gráfico: ${e_(titulo)}" data-g="${k}">${TIPOS[k].map(([t, l]) =>
        `<button type="button" data-t="${t}" class="${tipoDe(k) === t ? "on" : ""}" aria-pressed="${tipoDe(k) === t}">${l}</button>`).join("")}</div></div>
      <div class="bv-cuerpo" id="bvG_${k}"></div></div>`;

  function construir(d) {                          // los datos de cada tarjeta, una vez
    const b = d.presupuesto, caps = d.capitulos.slice().sort((x, y) => y.presupuesto - x.presupuesto);
    const nom = c => `${c.capitulo} ${c.nombre.charAt(0)}${c.nombre.slice(1).toLowerCase()}`;
    const capsD = caps.slice(0, 5).map((c, i) => ({etiqueta: nom(c), valor: c.presupuesto, color: CAT[i]}));
    if (caps.length > 5) capsD.push({etiqueta: "Otros capítulos", valor: caps.slice(5).reduce((s, c) => s + c.presupuesto, 0), color: CAT[5]});
    const hs = d.hallazgos, hD = hs.slice(0, 5).map((h, i) => ({etiqueta: `${h.regla} ${h.nombre}`, valor: h.n, color: CAT[i]}));
    if (hs.length > 5) hD.push({etiqueta: "Otras reglas", valor: hs.slice(5).reduce((s, h) => s + h.n, 0), color: CAT[5]});
    return {d, b, caps, nom, capsD, hD,
      comp: [{etiqueta: "Costo directo", valor: b.cd, color: CAT[0]}, {etiqueta: `Gastos generales ${b.pct.gg * 100}%`, valor: b.gg, color: CAT[1]},
             {etiqueta: `Utilidad ${b.pct.ut * 100}%`, valor: b.ut, color: CAT[2]}, {etiqueta: `IGV ${b.pct.igv * 100}%`, valor: b.igv, color: CAT[3]}]};
  }
  const cuenta = n => Number(n).toLocaleString("es-PE") + (n === 1 ? "" : "");
  function dibujar(k, animar) {
    const C = V.C, d = C.d, el = $("#bvG_" + k); if (!el) return;
    const t = tipoDe(k);
    const caps = d.capacidades || {};
    if ((["comp","caps"].includes(k) && caps.presupuesto === false) ||
        (k === "meses" && caps.cronograma === false) || (k === "dron" && caps.dron === false) ||
        d.publicacion_pendiente) {
      const razon = d.publicacion_pendiente ? "El ingeniero aún no compartió una versión." :
        k === "meses" ? "No se suministró cronograma." : k === "dron" ? "No hay evidencia y reglas de dron compatibles." : "No se suministró presupuesto.";
      el.innerHTML = `<div class="bv-vacio"><b>No disponible</b><span>${e_(razon)}</span></div>`;
      return;
    }
    const F = {
      comp: {dona: () => donut(C.comp, solC(C.b.bruta), "total con IGV", "Composición del presupuesto") + tabla(["Concepto", "Monto"], C.comp.map(x => [e_(x.etiqueta), sol(x.valor)])),
             barras: () => barrasH(C.comp), tabla: () => tablaAbierta(["Concepto", "Monto", "%"], C.comp.map(x => [e_(x.etiqueta), sol(x.valor), pct(x.valor / C.b.bruta * 100)]).concat([["<b>Total con IGV</b>", `<b>${sol(C.b.bruta)}</b>`, "100 %"]]))},
      caps: {dona: () => donut(C.capsD, String(d.capitulos.length), "capítulos", "Presupuesto por capítulo"),
             barras: () => barrasH(C.caps.map((c, i) => ({etiqueta: C.nom(c), valor: c.presupuesto, color: CAT[Math.min(i, 5)]}))),
             tabla: () => tablaAbierta(["Capítulo", "Presupuesto", "Valorizado", "Avance"], C.caps.map(c => [e_(C.nom(c)), sol(c.presupuesto), sol(c.valorizado), pct(c.avance_pct)]))},
      meses: {barras: () => barrasMeses(d.meses, d.corte), linea: () => lineaAcum(d.meses, d.corte),
              tabla: () => tablaAbierta(["Mes", "Programado", "Valorizado", "Cumplimiento"], d.meses.map(x => [mesDe(x.desde), sol(x.pv), x.ev == null ? "—" : sol(x.ev), x.ev != null && x.pv ? pct(x.ev / x.pv * 100, 0) : "—"]))},
      dron: {apilada: () => dron(d.dron),
             dona: () => d.dron ? donut(DRON.filter(([k2]) => d.dron.conteo[k2]).map(([k2, tt, c]) => ({etiqueta: tt, valor: d.dron.conteo[k2], color: c})), pct(d.dron.avance_pct, 0), "avance físico", "Elementos por estado", cuenta) : dron(null),
             tabla: () => d.dron ? tablaAbierta(["Estado", "Elementos"], DRON.map(([k2, tt]) => [tt, d.dron.conteo[k2] || 0])) : dron(null)},
      hall: {barras: () => hallazgos(d.hallazgos), dona: () => d.hallazgos.length ? donut(C.hD, String(d.hallazgos.reduce((s, h) => s + h.n, 0)), "hallazgos", "Hallazgos por regla", cuenta) : hallazgos([]),
             tabla: () => tablaAbierta(["Regla", "Hallazgos", "Sin revisar", "Impacto"], d.hallazgos.map(h => [`${e_(h.regla)} ${e_(h.nombre)}`, h.n, h.pendientes, sol(h.soles)]))},
    };
    el.innerHTML = F[k][t]();
    if (animar && MOV) { el.classList.remove("bv-listo"); el.classList.add("bv-anim"); requestAnimationFrame(() => requestAnimationFrame(() => el.classList.add("bv-listo"))); }
  }

  /* ---------------------------------------------------------------- pintar el inicio */
  async function pintarInicio() {
    const pag = $("#pag-inicio"); if (!pag) return;
    const corte = (typeof window.corte === "function" && window.corte()) || "";
    let d;
    try { const r = await fetch("/api/ia/panorama" + (corte ? "?corte=" + corte : "")); d = await r.json(); if (!r.ok || d.ok === false) throw new Error(d.error); }
    catch (err) { return; }
    const firma = JSON.stringify([d.modelo,d.corte,d.presupuesto,d.valorizado,d.programado,d.dron,d.hallazgos,d.publicacion_pendiente]);
    if (firma === V.firma && $("#bvHero")) return;
    V.firma = firma; V.datos = d;
    const b = d.presupuesto, pisos = (typeof S !== "undefined" && S.datos && S.datos.niveles && S.datos.niveles.length) || 10;
    const crono = d.capacidades?.cronograma !== false;
    const hora = new Date().getHours(), saludo = hora < 12 ? "Buenos días" : hora < 19 ? "Buenas tardes" : "Buenas noches";
    let hero = $("#bvHero");
    if (!hero) { hero = document.createElement("section"); hero.id = "bvHero"; hero.className = "bv-hero"; pag.insertBefore(hero, pag.firstChild); }
    hero.innerHTML = `<div class="bv-hero-txt"><span class="bv-kicker">✦ ${saludo} · panorama al ${e_(d.corte.split("-").reverse().join("/"))}</span>
        <h1>Tu obra en un vistazo</h1>
        <p>${d.publicacion_pendiente ? "El ingeniero aún no compartió una versión." : d.capacidades?.presupuesto === false ? "Sin presupuesto suministrado." :
          `Llevas <b>${pct(d.avance_pct)}</b> del presupuesto valorizado; ${crono ? `el cronograma pedía <b>${pct(d.programado_pct)}</b>.` : "no se suministró cronograma."}`}
          ${d.spi == null ? "" : d.spi >= 1 ? "Vas a tiempo. 💪" : d.spi >= 0.9 ? "Hay que acelerar un poco." : "Estás atrasado: revisa los frentes en Control."}</p>
        <div class="bv-heronums">
          <div><small>Valorizado (CD)</small><b data-cuenta="${d.valorizado}" data-fmt="solC">${solC(d.valorizado)}</b></div>
          <div><small>Programado (CD)</small><b data-cuenta="${d.programado}" data-fmt="solC">${solC(d.programado)}</b></div>
          <div><small>Por ejecutar</small><b data-cuenta="${d.saldo}" data-fmt="solC">${solC(d.saldo)}</b></div></div>
        <div class="bv-progreso" role="img" aria-label="Avance ${pct(d.avance_pct)} de 100 %, programado ${pct(d.programado_pct)}">
          <i style="--w:${Math.min(100, d.avance_pct)}%"></i><em style="left:${Math.min(100, d.programado_pct)}%" title="Programado"></em></div></div>
      <div class="bv-hero-img">${edificio(d.avance_pct, pisos)}<span class="bv-edif-lbl">Ilustración del avance valorizado, no niveles construidos</span></div>`;

    let sec = $("#bvPanorama");
    if (!sec) { sec = document.createElement("section"); sec.id = "bvPanorama"; sec.className = "bv-panorama"; const g = pag.querySelector(".grid"); pag.insertBefore(sec, g || null); }
    const C = construir(d);
    sec.innerHTML = `
      ${tarjeta("comp", "¿Cómo se forma el precio?")}
      <div class="card bv-c"><h3>Ritmo de la obra (SPI)</h3>${medidor(d.spi, d.estado_plazo)}
        <p class="bv-nota">SPI = valorizado ÷ programado al corte. 1.0 significa que vas exactamente según el cronograma.</p></div>
      ${tarjeta("caps", "¿Dónde está la plata?")}
      ${tarjeta("meses", "Mes a mes · programado vs valorizado", "bv-ancho")}
      ${tarjeta("dron", "Lo que vio el dron")}
      ${tarjeta("hall", "Hallazgos de la auditoría por regla", "bv-doble")}`;
    V.C = C;
    Object.keys(TIPOS).forEach(k => dibujar(k));
    sec.querySelectorAll(".bv-tipo button").forEach(bt => bt.onclick = () => {
      const k = bt.closest(".bv-tipo").dataset.g; localStorage.setItem("bimbo_graf_" + k, bt.dataset.t);
      bt.closest(".bv-tipo").querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === bt)));
      bt.closest(".bv-tipo").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === bt));
      dibujar(k, true);
    });
    const anima = MOV && !V.animado;
    [hero, sec].forEach(x => x.classList.toggle("bv-anim", anima));
    document.querySelectorAll("#bvHero [data-cuenta][data-fmt]").forEach(el => contar(el, +el.dataset.cuenta, solC));
    if (anima) requestAnimationFrame(() => requestAnimationFrame(() => sec.classList.add("bv-listo")));
    else sec.classList.add("bv-listo");
    V.animado = true;
    robot.insight(d);
  }

  /* ---------------------------------------------------------------- robot BIMbo */
  const robot = (() => {
    const w = document.createElement("div"); w.className = "bv-robot"; w.id = "bvRobot";
    w.innerHTML = `<div class="bv-globo" id="bvGlobo" role="status" hidden><button class="bv-x" type="button" aria-label="Cerrar el saludo de BIMbo">✕</button>
        <div id="bvGloboTxt"></div><div class="bv-globo-acc"><button class="btn sm pri" type="button" id="bvHablar">💬 Abrir chat con BIMbo</button>
        <button class="btn sm" type="button" id="bvVerInicio">📊 Ver panorama</button></div></div>
      <button class="bv-bot" type="button" id="bvBot" aria-label="BIMbo, tu asistente de obra: abrir saludo" aria-expanded="false">
        <svg viewBox="0 0 120 132" aria-hidden="true">
          <defs><linearGradient id="bvOro" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#F6D594"/><stop offset="1" stop-color="#C8964A"/></linearGradient>
            <linearGradient id="bvCuerpo" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2A3B5E"/><stop offset="1" stop-color="#152038"/></linearGradient></defs>
          <ellipse cx="60" cy="126" rx="30" ry="4" fill="#000" opacity=".35"/>
          <line x1="60" y1="10" x2="60" y2="24" stroke="#A3B0C4" stroke-width="3"/><circle class="bv-ant" cx="60" cy="9" r="6" fill="#E8BC6E"/>
          <rect x="22" y="22" width="76" height="56" rx="20" fill="url(#bvOro)"/>
          <rect x="31" y="33" width="58" height="34" rx="13" fill="#0B1222"/>
          <g class="bv-ojos"><ellipse cx="48" cy="49" rx="6" ry="7" fill="#7DD3FC"/><ellipse cx="72" cy="49" rx="6" ry="7" fill="#7DD3FC"/>
            <circle cx="50" cy="46" r="2" fill="#fff"/><circle cx="74" cy="46" r="2" fill="#fff"/></g>
          <path d="M50 60 Q60 66 70 60" stroke="#7DD3FC" stroke-width="3" fill="none" stroke-linecap="round"/>
          <rect x="32" y="80" width="56" height="38" rx="14" fill="url(#bvCuerpo)" stroke="#3A4E75"/>
          <rect x="47" y="90" width="26" height="12" rx="4" fill="#0B1222"/><text x="60" y="99.5" text-anchor="middle" font-size="9" font-weight="800" fill="#E8BC6E">BIM</text>
          <g class="bv-brazo-i"><rect x="16" y="84" width="14" height="28" rx="7" fill="url(#bvOro)"/></g>
          <g class="bv-brazo"><rect x="90" y="62" width="14" height="30" rx="7" fill="url(#bvOro)"/><circle cx="97" cy="60" r="8" fill="url(#bvOro)"/></g>
        </svg></button>`;
    document.body.appendChild(w);
    const globo = $("#bvGlobo"), bot = $("#bvBot"), txt = $("#bvGloboTxt");
    let mensaje = "";
    const nombre = () => { const n = (localStorage.getItem("nexoIA_usuario") || "").trim(); return n && n !== "anónimo" ? ", " + n.split(" ")[0] : ""; };
    const abrir = auto => {
      const h = new Date().getHours(), s = h < 12 ? "¡Buenos días" : h < 19 ? "¡Buenas tardes" : "¡Buenas noches";
      txt.innerHTML = `<b>${s}${e_(nombre())}! 👋 Soy BIMbo.</b><p>${mensaje || "Te ayudo con el parte diario, los costos y el avance de la obra."}</p>`;
      globo.hidden = false; bot.setAttribute("aria-expanded", "true"); w.classList.add("saluda");
      setTimeout(() => w.classList.remove("saluda"), 2200);
      if (!auto) $("#bvHablar").focus();
    };
    const cerrar = () => { globo.hidden = true; bot.setAttribute("aria-expanded", "false"); sessionStorage.setItem("bimbo_saludo", "1"); };
    bot.onclick = () => globo.hidden ? abrir(false) : cerrar();
    globo.querySelector(".bv-x").onclick = () => { cerrar(); bot.focus(); };
    globo.onkeydown = ev => { if (ev.key === "Escape") { cerrar(); bot.focus(); } };
    $("#bvHablar").onclick = () => { cerrar(); if (window.BIMbo && window.BIMbo.abrirChat) window.BIMbo.abrirChat(); else if (typeof ir === "function") ir("parte"); };
    $("#bvVerInicio").onclick = () => { cerrar(); if (typeof ir === "function") ir("inicio"); };
    setTimeout(() => { if (!sessionStorage.getItem("bimbo_saludo")) abrir(true); }, 1200);
    return {
      insight(d) {
        const p = [];
        if (d.spi != null) p.push(d.spi >= 1 ? `Vas a tiempo: SPI ${d.spi.toFixed(2)}.` : `Ojo: el SPI está en ${d.spi.toFixed(2)} (${d.estado_plazo}).`);
        p.push(`Llevas ${pct(d.avance_pct)} valorizado (${solC(d.valorizado)}).`);
        const pend = d.hallazgos.reduce((s, h) => s + h.pendientes, 0); if (pend) p.push(`Hay ${pend} hallazgos por revisar.`);
        mensaje = d.publicacion_pendiente ? "El ingeniero aún no compartió una versión de este proyecto." :
          d.capacidades?.presupuesto === false ? "Este proyecto aún no tiene presupuesto suministrado." : p.join(" ");
        if (!globo.hidden) txt.querySelector("p").textContent = mensaje;
      }
    };
  })();

  /* ---------------------------------------------------------------- enganche con el panel */
  try {
    const orig = window.pInicio || eval("pInicio");
    const nueva = function () { const r = orig.apply(this, arguments); try { pintarInicio(); } catch (err) { console.error("[BIMbo]", err); } return r; };
    eval("pInicio = nueva");
  } catch (err) { console.error("[BIMbo] no se pudo enganchar pInicio", err); }
  if (typeof S !== "undefined" && S.datos && S.pag === "inicio") pintarInicio();
})();
