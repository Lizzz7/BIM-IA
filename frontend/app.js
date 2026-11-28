/* Presentación exclusivamente. Las cantidades y decisiones se validan en el backend. */
"use strict";
const API = "/api/proyectos/desafio-3";
const $ = id => document.getElementById(id);
const escapar = valor => String(valor ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const dinero = n => Number(n).toLocaleString("es-PE", {minimumFractionDigits:2,maximumFractionDigits:2});
const numero = n => Number(n).toLocaleString("es-PE", {maximumFractionDigits:6});
let respuesta, resultado, pagina = 0, editable = false;
async function solicitar(ruta = "", datos) {
  const r = await fetch(API + ruta, datos === undefined ? {} : {
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(datos)
  });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || "No se pudo completar la operación");
  return j;
}
function informar(texto, error = false) { $("estado").textContent = texto; $("estado").className = error ? "error" : ""; }
function tarjeta(titulo, valor) { return `<div class="tarjeta">${escapar(titulo)}<strong>${escapar(valor)}</strong></div>`; }
function botonElemento(id, texto = "Comprobar") { return `<button type="button" data-elemento="${escapar(id)}">${escapar(texto)}</button>`; }
function actual() { return resultado.presupuestos[$("version").value]; }
function render() {
  const p = actual(), c = resultado.comparacion;
  const ingeniero = editable && $("vista").value === "ingeniero";
  $("indicadores").innerHTML = tarjeta("Costo directo del alcance", `S/ ${dinero(p.economia.cd)}`) +
    tarjeta("Total con indirectos e IGV", `S/ ${dinero(p.economia.total)}`) +
    tarjeta("Variación CD V01 → V02", `S/ ${dinero(c.delta_cd)}`) +
    tarjeta("Registros por revisar", `${resultado.auditoria.con_hallazgos} de 9`);
  $("partidas").innerHTML = p.partidas.map(f => `<tr><td>${escapar(f.partida)}</td><td>${escapar(f.descripcion)}</td><td>${numero(f.cantidad)}</td><td>${escapar(f.unidad)}</td><td>${dinero(f.pu)}</td><td>${dinero(f.importe)}</td></tr>`).join("");
  $("economia").textContent = `GG: S/ ${dinero(p.economia.gg)} · Utilidad presupuestal: S/ ${dinero(p.economia.utilidad)} · IGV: S/ ${dinero(p.economia.igv)}. No equivale a rentabilidad neta. ${p.redondeo}`;
  $("efectos").innerHTML = Object.entries(c.efectos).map(([k,v]) => tarjeta(k,`S/ ${dinero(v)}`)).join("");
  $("reconciliacion").textContent = `${c.reconciliado ? "Diferencia reconciliada" : "Revisar reconciliación"}. ${c.metodo}${c.parcial ? " Comparación parcial: hay bloqueos." : ""}`;
  const a = Object.fromEntries(resultado.presupuestos.V01.partidas.map(f => [f.partida,Number(f.importe)]));
  const b = Object.fromEntries(resultado.presupuestos.V02.partidas.map(f => [f.partida,Number(f.importe)]));
  const barras = [...new Set([...Object.keys(a),...Object.keys(b)])].map(k => [k,(b[k]||0)-(a[k]||0)]).filter(x => x[1]).sort((x,y) => Math.abs(y[1])-Math.abs(x[1]));
  const max = Math.max(1,...barras.map(x => Math.abs(x[1])));
  $("grafico").innerHTML = barras.map(([k,v]) => `<div class="barra"><a href="#metrado" data-partida="${escapar(k)}">${escapar(k)}</a><span class="${v<0?"negativa":""}" style="width:${Math.max(1,Math.abs(v)/max*100)}%"></span><b>${dinero(v)}</b></div>`).join("");
  $("cambios").innerHTML = c.filas.map(f => `<tr><td>${botonElemento(f.elemento,f.elemento)}</td><td>${escapar(f.regla)}</td><td>${escapar(f.antes?.partida || "—")} → ${escapar(f.despues?.partida || "—")}</td><td>${dinero(f.delta)}</td></tr>`).join("");
  $("hallazgos").innerHTML = resultado.auditoria.registros.map(r => `<article class="hallazgo ${r.hallazgos.length?"":"control"}"><h3>Fila ${r.fila} · ${escapar(r.elemento)}</h3>${r.hallazgos.length ? r.hallazgos.map(h => `<p><b>${escapar(h.tipo)}:</b> ${escapar(h.motivo)} ${h.esperado!==undefined?`Esperado: ${escapar(h.esperado)}.`:""} ${h.candidatas?`Candidatas: ${escapar(h.candidatas.join(", "))}.`:""}</p>`).join("") : "<p>Sin hallazgos bajo las comprobaciones implementadas en V01.</p>"}<p>Fuente: ${escapar(r.fuente.archivo)} · ${escapar(r.fuente.hoja)} · fila ${r.fila}</p>${botonElemento(r.elemento)}<details><summary>Registro y referencia</summary><pre>${escapar(JSON.stringify(r,null,2))}</pre></details>${ingeniero?`<form data-fila="${r.fila}"><label>Decisión <select name="decision"><option value="confirmar">Confirmar observación</option><option value="descartar">Descartar con motivo</option><option value="consultar">Solicitar información</option></select></label><label>Justificación <textarea name="motivo" required maxlength="2000"></textarea></label><button>Guardar revisión</button></form>`:""}</article>`).join("");
  $("decisiones").textContent = respuesta.decisiones?.length ? respuesta.decisiones.map(x=>`Fila ${x.fila}: ${x.decision} — ${x.motivo} (${x.autor})`).join("\n") : "Sin decisiones registradas.";
  $("limites").innerHTML = resultado.proyecto.limites.map(l=>`<li>${escapar(l)}</li>`).join("");
  $("fuentes").innerHTML = resultado.proyecto.fuentes.map(f=>`<details class="fuente"><summary>${escapar(f.archivo)} · ${f.bytes} bytes</summary>SHA-256: ${escapar(f.sha256)}</details>`).join("");
  $("apu").innerHTML = resultado.apu.map(a=>`<details><summary>${escapar(a.codigo)} · ${escapar(a.descripcion)} · S/ ${dinero(a.calculado)}</summary><p>${escapar(a.origen)}</p><pre>${escapar(JSON.stringify(a.recursos,null,2))}</pre></details>`).join("");
  $("metricas").textContent = resultado.metricas.productividad + ` Contraste de fuentes: ${resultado.proyecto.contraste.estado}, ${resultado.proyecto.contraste.celdas_comparadas} campos comparados.` + (resultado.metricas.procesamiento_ms !== undefined ? ` Procesamiento actual: ${resultado.metricas.procesamiento_ms} ms (no es tiempo de trabajo humano).` : "") + (p.bloqueos.length ? ` Bloqueos: ${JSON.stringify(p.bloqueos)}` : "");
  $("ensayo").hidden = !ingeniero;
  $("ensayos").textContent = respuesta.ensayos?.length ? JSON.stringify(respuesta.ensayos,null,2) : "Productividad: todavía no hay mediciones declaradas.";
  renderFilas();
}
function renderFilas() {
  const texto = $("buscar").value.toLowerCase();
  const filas = actual().filas.filter(f => `${f.elemento} ${f.partida} ${f.regla}`.toLowerCase().includes(texto));
  pagina = Math.min(pagina,Math.max(0,Math.ceil(filas.length/40)-1));
  $("filas").innerHTML = filas.slice(pagina*40,(pagina+1)*40).map(f=>`<tr><td>${escapar(f.elemento)}</td><td>${escapar(f.partida)}</td><td>${escapar(f.regla)}</td><td>${numero(f.cantidad)}</td><td>${escapar(f.unidad)}</td><td>${botonElemento(f.elemento)}</td></tr>`).join("");
  $("pagina").textContent = `${filas.length} mediciones · página ${pagina+1} de ${Math.max(1,Math.ceil(filas.length/40))}`;
  $("anterior").disabled = !pagina; $("siguiente").disabled = (pagina+1)*40 >= filas.length;
}
function mostrarElemento(id) {
  const evidencia = Object.fromEntries(Object.entries(resultado.presupuestos).map(([v,p])=>[v,p.filas.filter(f=>f.elemento===id)]));
  $("elemento").hidden = false;
  $("elemento").innerHTML = `<h3>${escapar(id)}</h3><p>Identidad conservada entre versiones. Relaciones y variables provienen de los archivos; no es una captura de ejecución.</p>${editable?`<button id="asistir">Explicar con el asistente</button><p id="explicacion" role="status"></p>`:""}${Object.entries(evidencia).map(([v,fs])=>`<h4>${escapar(v)}</h4>${fs.map((f,i)=>`<details open><summary>${escapar(f.partida)} · ${numero(f.cantidad)} ${escapar(f.unidad)} · PU S/ ${dinero(f.pu)}</summary><p>Referencia: ${escapar(v)}:${i} · ${escapar(f.formula)}</p><p>Regla ${escapar(f.regla)} v${escapar(f.regla_version)}. Importe individual orientativo: S/ ${dinero(f.importe)}.</p><pre>${escapar(JSON.stringify({fuente:f.fuente,precio_fuente:f.precio_fuente,variables:f.variables,parametros:f.parametros,relacionados:f.relacionados},null,2))}</pre></details>`).join("")}`).join("")}`;
  if ($("asistir")) $("asistir").onclick = async () => {
    $("asistir").disabled = true; $("explicacion").textContent = "Consultando evidencia…";
    try { const r = await solicitar("/asistente",{elemento:id}); $("explicacion").textContent = `[${r.resultado.modo}] ${r.resultado.texto} Referencias: ${(r.resultado.referencias||[]).join(", ")}`; }
    catch(e) { $("explicacion").textContent = e.message; }
    finally { $("asistir").disabled = false; }
  };
  location.hash = `elemento=${encodeURIComponent(id)}`;
  $("elemento").scrollIntoView({behavior:"smooth",block:"start"}); $("elemento").focus({preventScroll:true});
}
async function cargar() {
  try {
    respuesta = await solicitar(); resultado = respuesta.resultado;
    editable = respuesta.puede_editar;
    $("rol").textContent = editable ? "Ingeniero · borrador" : "Cliente · solo lectura";
    if (!resultado) { informar(respuesta.mensaje); $("contenido").hidden=true; return; }
    $("contenido").hidden=false; $("publicar").hidden=!editable; $("vista-label").hidden=!editable;
    $("publicacion").textContent = respuesta.publicacion ? `Publicación ${respuesta.publicacion.n} · ${respuesta.publicacion.fecha} · ${respuesta.publicacion.autor}` : "Borrador del ingeniero. El cliente solo verá una versión publicada.";
    render(); informar(!editable ? "Versión publicada · solo lectura. Consulte el alcance y sus observaciones." : actual().completo ? "Proyecto procesado. Revise observaciones y fuentes antes de publicar." : "Existen bloqueos: resultado parcial. No se permite publicar.");
    const hash = location.hash.slice(1);
    if(hash.startsWith("elemento=")) mostrarElemento(decodeURIComponent(hash.slice(9)));
  } catch(e) { informar(e.message,true); }
}
$("version").onchange = () => {pagina=0;render();};
$("vista").onchange = render;
$("buscar").oninput = () => {pagina=0;renderFilas();};
$("anterior").onclick = () => {pagina--;renderFilas();};
$("siguiente").onclick = () => {pagina++;renderFilas();};
document.addEventListener("click", e => {
  const boton = e.target.closest("[data-elemento]"); if(boton) mostrarElemento(boton.dataset.elemento);
  const partida = e.target.closest("[data-partida]"); if(partida) {$("buscar").value=partida.dataset.partida;pagina=0;renderFilas();}
});
$("hallazgos").addEventListener("submit",async e=>{
  e.preventDefault(); const form=e.target;const datos=Object.fromEntries(new FormData(form));datos.fila=Number(form.dataset.fila);
  try {await solicitar("/decisiones",datos);await cargar();informar("Decisión conservada. Los originales no se modificaron.");} catch(err){informar(err.message,true);}
});
$("publicar").onclick=async()=>{
  if(!confirm("¿Publicar una fotografía del resultado y las decisiones para el cliente? No aprueba pagos ni ejecución.")) return;
  $("publicar").disabled=true;
  try {const r=await solicitar("/publicar",{});informar(`Publicación ${r.resultado.n} creada. El cliente puede abrir esta misma dirección sin acceso de ingeniero.`);} catch(e){informar(e.message,true);}
  finally{$("publicar").disabled=false;}
};
$("descargar").onclick=()=>{
  const url=URL.createObjectURL(new Blob([JSON.stringify(respuesta,null,2)],{type:"application/json"}));
  const a=document.createElement("a");a.href=url;a.download="nexo-desafio-3-informe.json";a.click();URL.revokeObjectURL(url);
};
$("ensayo").onsubmit=async e=>{
  e.preventDefault();const datos=Object.fromEntries(new FormData(e.target));datos.alcance="auditoria-9-registros-v01";
  try {await solicitar("/ensayos",datos);await cargar();informar("Medición declarada conservada.");} catch(err){informar(err.message,true);}
};
cargar();
