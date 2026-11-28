/* Datos oficiales dentro del MISMO panel. Sin otra app, navegación, visor ni tema. */
(() => {
  "use strict";
  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  const sol = n => "S/ " + Number(n).toLocaleString("es-PE",{minimumFractionDigits:2,maximumFractionDigits:2});
  const num = n => Number(n).toLocaleString("es-PE",{maximumFractionDigits:6});
  const API = "/api/proyectos/desafio-3";
  let estadoProyecto = null, pendiente = null;
  async function pedir(accion="", datos) {
    const r = await fetch(API+accion, datos===undefined ? {} : {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(datos)
    });
    const j=await r.json(); if(!r.ok)throw Error(j.error||"No se pudo completar");return j;
  }
  function cargar(forzar=false) {
    if(forzar)pendiente=null;
    if(!pendiente)pendiente=pedir().then(r=>{estadoProyecto=r;barra();pintar();return r;}).catch(e=>{
      toast(e.message);pendiente=null;return null;
    });
    return pendiente;
  }
  const resultado = () => estadoProyecto?.resultado;
  const escribe = () => !!estadoProyecto?.puede_editar && !LECTURA;
  function envolver(nombre, despues) {
    const original=window[nombre];
    window[nombre]=function(...args){const r=original.apply(this,args);despues(...args);return r;};
  }
  function tarjeta(pagina,id,titulo) {
    let el=document.getElementById(id);
    if(!el){el=document.createElement("section");el.id=id;el.className="card";el.style.marginBottom="14px";$("#pag-"+pagina).prepend(el);}
    el.innerHTML=`<h3>${esc(titulo)}</h3>`;return el;
  }
  function boton(id,txt="Ver elemento") {return `<button class="btn sm" data-d3-el="${esc(id)}">${esc(txt)}</button>`;}
  function descargar() {
    const url=URL.createObjectURL(new Blob([JSON.stringify(estadoProyecto,null,2)],{type:"application/json"}));
    const a=document.createElement("a");a.href=url;a.download="NEXO_desafio_3_evidencia.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function barra() {
    let el=$("#iaRol");
    if(!el){el=document.createElement("span");el.id="iaRol";el.className="ia-rol";$("header").append(el);}
    const p=estadoProyecto?.publicacion;
    el.innerHTML=escribe()?'<span>Ingeniero · borrador</span><button class="btn sm pri" id="iaCompartir">⇪ Compartir cambios</button>':
      `<span>👁 Lectura${p?` · versión ${p.n}`:" · aún no hay versiones compartidas"}</span>`;
    if($("#iaCompartir"))$("#iaCompartir").onclick=async()=>{
      const ok=await dialogo("<h2>Compartir cambios</h2><p>Se conserva una fotografía del proyecto, sus registros manuales y decisiones. No aprueba ejecución ni pagos.</p>",[["Cancelar",false],["Compartir",true,"pri"]]);
      if(!ok)return;
      try{await pedir("/publicar",{});toast("Versión compartida con el cliente.");await cargar(true);}catch(e){toast(e.message);}
    };
  }
  function resumen() {
    const box=tarjeta("inicio","d3Resumen","Proyecto del Desafío 3");
    const r=resultado();
    if(!r){box.innerHTML+='<div class="vacio">El ingeniero aún no publicó este proyecto.</div>';$("#kpis").innerHTML="";return;}
    const p=r.presupuestos[window.NEXO_PROYECTO_DESAFIO.version];
    box.innerHTML+=`<p class="nota">${r.proyecto.limites.map(esc).join(" ")}</p><div class="fila"><span class="tag">${esc(p.version)} · ${p.elementos} elementos</span><span class="tag">${p.completo?"Datos calculables":"Resultado parcial"}</span><button class="btn sm" id="d3Exportar">Descargar sustento</button><button class="btn sm" id="d3IrControl">Revisar nueve registros</button></div>`;
    $("#d3Exportar").onclick=descargar;$("#d3IrControl").onclick=()=>ir("control");
    // Conservar las tarjetas originales; no presentar programa o plazo inexistentes.
    const tarjetas=$("#kpis").children;
    for(const [i,titulo] of [[2,"Programado al corte"],[3,"SPI"],[4,"Plazo"]]){
      if(tarjetas[i])tarjetas[i].innerHTML=`<small>${titulo}</small><b>—</b><span>No suministrado en el paquete</span>`;
    }
    $("#salud").innerHTML='<div class="ind"><small>Programación y costo real</small><b>No disponibles</b><span>Sin cronograma no se concluye atraso, SPI ni proyección de plazo.</span></div>';
    $("#curvaInicio").innerHTML='<div class="vacio">Curva S no disponible: falta cronograma. Los registros manuales siguen el mismo flujo del panel.</div>';
    $("#resMes").insertAdjacentHTML("afterbegin",'<div class="nota">Sin ejecución suministrada. Los importes registrados aquí proceden de partes ingresados por el ingeniero, no de los nueve registros de auditoría.</div>');
  }
  function control() {
    const box=tarjeta("control","d3Auditoria","Auditoría del presupuesto · referencia V01");
    const r=resultado();if(!r){box.innerHTML+='<div class="vacio">Sin publicación disponible.</div>';return;}
    box.innerHTML+=`<div class="nota">Observaciones razonadas, no clave oficial. Los controles válidos permanecen sin alertas. No se corrigen los originales ni se acredita ahorro.</div>`+
      r.auditoria.registros.map(f=>`<div class="ia-h"><div class="ia-fila"><span class="tag ${f.hallazgos.length?"warn":"ok"}">${f.hallazgos.length?"Revisar":"Sin hallazgos"}</span><b>Fila ${f.fila} · ${esc(f.elemento)}</b></div>${f.hallazgos.map(h=>`<p>${esc(h.tipo)}: ${esc(h.motivo)}${h.esperado!==undefined?" Esperado: "+esc(h.esperado):""}${h.candidatas?" Candidatas: "+esc(h.candidatas.join(", ")):""}</p>`).join("")}
      <div class="ia-acc">${boton(f.elemento)}<button class="btn sm" data-d3-evidencia="${f.fila}">Evidencia</button>${escribe()?`<button class="btn sm" data-d3-decidir="${f.fila}">Revisar decisión</button>`:""}</div><div id="d3Fila${f.fila}" hidden><pre style="white-space:pre-wrap;overflow:auto">${esc(JSON.stringify(f,null,2))}</pre></div></div>`).join("")+
      `<h3 style="margin-top:12px">Decisiones conservadas</h3><div id="d3Decisiones">${(estadoProyecto.decisiones||[]).map(d=>`<p>Fila ${d.fila} · ${esc(d.decision)} · ${esc(d.motivo)} · ${esc(d.autor)}</p>`).join("")||"Sin decisiones."}</div>`;
  }
  function variaciones() {
    const box=tarjeta("valorizaciones","d3Comparacion","Variaciones del presupuesto · V01 → V02");
    const r=resultado();if(!r){box.innerHTML+='<div class="vacio">Sin publicación disponible.</div>';return;}
    const c=r.comparacion;
    box.innerHTML+=`<div class="ia-kpis"><div class="ia-kpi"><small>CD V01</small><b>${sol(r.presupuestos.V01.economia.cd)}</b></div><div class="ia-kpi"><small>CD V02</small><b>${sol(r.presupuestos.V02.economia.cd)}</b></div><div class="ia-kpi"><small>Diferencia CD</small><b>${sol(c.delta_cd)}</b></div></div><p>${c.reconciliado?"Comparación reconciliada al céntimo":"Revisar reconciliación"}. ${esc(c.metodo)}</p><div class="nota">Son versiones de diseño, no ejecución ni ahorro. La valorización de partes manuales permanece debajo.</div>`+
      `<div class="chart" id="d3Grafico"></div><details><summary>Elementos que explican los cambios</summary><div style="max-height:400px;overflow:auto"><table><thead><tr><th>Elemento</th><th>Partida antes → después</th><th>Regla</th><th>Δ CD</th></tr></thead><tbody>${c.filas.map(f=>`<tr><td>${boton(f.elemento,f.elemento)}</td><td>${esc(f.antes?.partida||"—")} → ${esc(f.despues?.partida||"—")}</td><td>${esc(f.regla)}</td><td>${sol(f.delta)}</td></tr>`).join("")}</tbody></table></div></details>`;
    const efectos=Object.entries(c.efectos), max=Math.max(1,...efectos.map(([,v])=>Math.abs(Number(v))));
    $("#d3Grafico").innerHTML=`<svg viewBox="0 0 700 ${efectos.length*32}" role="img" aria-label="Efectos del cambio presupuestal">${efectos.map(([k,v],i)=>`<text x="0" y="${i*32+20}" fill="#94A3B8" font-size="12">${esc(k)}</text><rect x="135" y="${i*32+5}" width="${Math.abs(Number(v))/max*390}" height="18" fill="${Number(v)<0?"#2563EB":"#E5B869"}"/><text x="535" y="${i*32+20}" fill="#F8FAFC" font-size="12">${esc(sol(v))}</text>`).join("")}</svg>`;
  }
  function configuracion() {
    const box=tarjeta("config","d3Fuentes","Fuentes, reglas e indicadores del proyecto");
    const r=resultado();if(!r){box.innerHTML+='<div class="vacio">Sin publicación disponible.</div>';return;}
    box.innerHTML+=`<p>Contraste ${esc(r.proyecto.contraste.estado)} · ${r.proyecto.contraste.celdas_comparadas} campos comparados.</p><p class="nota">El visor reconstruye las estructuras a partir de geometría académica. La muestra ARQ/MEP no tiene ubicación suministrada: se consulta en Partidas, sin inventar coordenadas.</p>`+
      r.proyecto.fuentes.map(f=>`<details><summary>${esc(f.archivo)}</summary><div class="nota" style="overflow-wrap:anywhere">SHA-256 ${esc(f.sha256)}</div></details>`).join("")+
      '<h3 style="margin-top:14px">APU oficiales</h3>'+r.apu.map(a=>`<details><summary>${esc(a.codigo)} · ${esc(a.descripcion)} · ${sol(a.calculado)}</summary><p>${esc(a.origen)}</p><pre style="white-space:pre-wrap">${esc(JSON.stringify(a.recursos,null,2))}</pre></details>`).join("")+
      `<h3 style="margin-top:14px">Cinco indicadores</h3><p>Precisión: contraste independiente en pruebas. Trazabilidad: detalle del elemento. Auditoría: nueve registros y decisiones. Actualización: componentes reconciliados. Productividad: pendiente de ensayo humano equivalente.</p><p class="nota">${esc(r.metricas.productividad)}</p><button class="btn sm" id="d3Descarga">Descargar informe completo</button>`+
      (escribe()?`<form id="d3Ensayo"><h3 style="margin-top:14px">Medición declarada: auditar los nueve registros V01</h3><div class="fila"><label>Manual (s) <input class="inp" type="number" min=".01" step="any" name="manual_segundos" required></label><label>Asistido (s) <input class="inp" type="number" min=".01" step="any" name="asistido_segundos" required></label></div><label>Procedimiento equivalente, revisión humana y condiciones<textarea class="ia-txt" name="procedimiento" required></textarea></label><button class="btn sm">Conservar ensayo</button></form>`:"")+
      `<div class="nota">${esc(JSON.stringify(estadoProyecto.ensayos||[]))}</div>`;
    $("#d3Descarga").onclick=descargar;
    if($("#d3Ensayo"))$("#d3Ensayo").onsubmit=async e=>{
      e.preventDefault();const d=Object.fromEntries(new FormData(e.target));d.alcance="auditoria-9-registros-v01";
      try{await pedir("/ensayos",d);toast("Ensayo declarado conservado");await cargar(true);}catch(err){toast(err.message);}
    };
  }
  function parte() {
    const box=tarjeta("parte","d3Parte","Parte diario · proyecto del desafío");
    box.innerHTML+='<p class="nota">No se entregó avance real. Usa Partidas o el elemento del visor para registrar metrado con fecha, igual que en el proyecto anterior. El calendario muestra únicamente esos registros.</p>';
    const dron=tarjeta("parte","iaDron","Avance por dron · evidencia no suministrada");
    dron.innerHTML+='<div class="nota">El paquete no contiene nube ni IFC. Se conserva este paso del recorrido, pero no se ejecuta la simulación calibrada para el edificio anterior.</div><div class="fila"><button class="btn sm" disabled>Cargar nube</button><button class="btn sm" disabled>Probar con nube sintética</button></div>';
  }
  function detalle(box,e) {
    if(!e?.id_original||!resultado())return;
    const filas=resultado().presupuestos[window.NEXO_PROYECTO_DESAFIO.version].filas.filter(f=>f.elemento===e.id_original);
    box.insertAdjacentHTML("beforeend",`<section id="d3Evidencia" class="ia-caja"><h3>Reglas y fuentes del elemento</h3><p class="nota">ID original ${esc(e.id_original)}. Alias ${e.id} solo para compatibilidad del visor; no es un ElementId de Revit.${S.geo?.elementos.some(g=>g.id===e.id)?"":" Sin geometría localizada en el paquete."}</p>${filas.map(f=>`<details><summary>${esc(f.partida)} · ${num(f.cantidad)} ${esc(f.unidad)}</summary><p>${esc(f.formula)} · regla v${esc(f.regla_version)}</p><pre style="white-space:pre-wrap;overflow:auto">${esc(JSON.stringify({fuente:f.fuente,variables:f.variables,relacionados:f.relacionados,precio_fuente:f.precio_fuente,parametros:f.parametros},null,2))}</pre></details>`).join("")}${escribe()?`<button class="btn sm" id="d3Asistente">✦ Explicar con evidencia</button><p id="d3Explicacion"></p>`:""}</section>`);
    if($("#d3Asistente"))$("#d3Asistente").onclick=async()=>{
      $("#d3Asistente").disabled=true;
      try{const r=await pedir("/asistente",{elemento:e.id_original});$("#d3Explicacion").textContent=`[${r.resultado.modo}] ${r.resultado.texto}`;}catch(err){$("#d3Explicacion").textContent=err.message;}finally{if($("#d3Asistente"))$("#d3Asistente").disabled=false;}
    };
  }
  function visor() {
    $("#tlOn").disabled=true;
    $("#tlInfo").textContent="Cronograma no suministrado";
    document.querySelectorAll('#modo3d [data-m="programado"],#modo3d [data-m="atraso"]').forEach(b=>b.disabled=true);
  }
  envolver("pInicio",resumen);envolver("pControl",control);envolver("pValorizaciones",variaciones);
  envolver("pConfig",configuracion);envolver("pParte",parte);envolver("pVisor",visor);envolver("detalleElemento",detalle);
  envolver("pCronograma",()=>{
    $("#gantt").innerHTML='<div class="vacio">No disponible: el paquete oficial no suministra cronograma. No se utiliza el del proyecto anterior.</div>';
    $("#hitos").innerHTML="";
  });
  document.addEventListener("click",async e=>{
    const el=e.target.closest("[data-d3-el]");
    if(el){const dato=S.els.find(x=>x.id_original===el.dataset.d3El);if(dato){ir("visor");S.selEl=dato.id;pintar();V.encuadrar([dato]);if(!S.geo?.elementos.some(g=>g.id===dato.id))toast("Elemento sin coordenadas: consulta su detalle y evidencia.");}}
    const evidencia=e.target.closest("[data-d3-evidencia]");if(evidencia){const b=$("#d3Fila"+evidencia.dataset.d3Evidencia);b.hidden=!b.hidden;}
    const decision=e.target.closest("[data-d3-decidir]");
    if(decision){
      const d=await dialogo('<h2>Revisar observación</h2><label>Decisión <select class="inp" id="d3Decision"><option value="confirmar">Confirmar</option><option value="descartar">Descartar</option><option value="consultar">Consultar</option></select></label><p>Justificación</p><textarea class="ia-txt" id="d3Motivo"></textarea>',[["Cancelar",false],["Conservar",true,"pri"]]);
      if(d)try{await pedir("/decisiones",{fila:Number(decision.dataset.d3Decidir),decision:$("#d3Decision").value,motivo:$("#d3Motivo").value});toast("Decisión conservada");await cargar(true);}catch(err){toast(err.message);}
    }
  });
  cargar();
})();
