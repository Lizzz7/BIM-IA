/* Asistente dentro del panel existente. Solo confirma una vista previa válida. */
(() => {
  "use strict";
  const esc = x => String(x ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  const campos = {presupuesto:["item","desc","und","metrado","pu"], elementos:["id","tipo","nivel","grupo"], vinculos:["elemento_id","item","metrado","und"]};
  const etiquetas = {item:"Código de partida",desc:"Descripción",und:"Unidad",metrado:"Cantidad",pu:"Precio unitario",id:"ID externo",tipo:"Nombre / tipo",nivel:"Nivel",grupo:"Grupo",elemento_id:"ID externo del elemento"};
  const $ = s => document.querySelector(s);
  async function pedir(accion, datos) {
    const r = await fetch("/api/importaciones/"+accion, datos === undefined ? {} : {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(datos)
    });
    const j = await r.json(); if (!r.ok || !j.ok) throw Error(j.error || "No se pudo completar la operación.");
    return j;
  }
  const css=document.createElement("style");
  css.textContent=`
    .nx-import{width:min(850px,94vw);max-height:88vh;overflow:auto;background:var(--card,#142033);color:var(--tx,#f8fafc);border:1px solid var(--bd2,#64748b);border-radius:14px;padding:22px}
    .nx-import::backdrop{background:#0009}.nx-import label{display:block;margin:10px 0}
    .nx-import input,.nx-import select{max-width:100%;padding:8px;border:1px solid #64748b;border-radius:6px;background:var(--bg,#fff);color:var(--tx,#111)}
    .nx-import .nx-fila{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
    .nx-import .nx-mapas{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px}
    .nx-import .nx-error{color:#fb7185}.nx-import button{padding:8px 12px;cursor:pointer}
    .nx-import button:disabled{opacity:.5;cursor:default}.nx-import pre{white-space:pre-wrap;overflow-wrap:anywhere}
    .nx-import fieldset{border:1px solid #64748b;margin:12px 0;border-radius:8px}
  `;
  document.head.append(css);
  let dialogo, proyecto, archivos=[], token=null, ocupado=false, proyectos=[];
  function cambiar(id, version) {
    document.cookie=`nexo_modelo=${encodeURIComponent(id)}; path=/; max-age=2592000; samesite=lax`;
    document.cookie=`nexo_version=${encodeURIComponent(version)}; path=/; max-age=2592000; samesite=lax`;
    document.cookie="nexo_vista=; path=/; max-age=0";
    location.href="/";
  }
  function invalidar() { token=null; if($("#nxConfirmar"))$("#nxConfirmar").disabled=true; }
  async function ejecutar(fn) {
    if(ocupado)return;
    ocupado=true; dialogo.querySelectorAll("button,input,select").forEach(b=>b.disabled=true);
    if($("#nxImportar"))$("#nxImportar").disabled=true;
    $("#nxEstado").textContent="Procesando…";
    try { await fn(); } catch(e) { $("#nxEstado").textContent=e.message; }
    finally { ocupado=false; dialogo.querySelectorAll("button,input,select").forEach(b=>b.disabled=false); $("#nxConfirmar").disabled=!token; if($("#nxImportar"))$("#nxImportar").disabled=false; }
  }
  function plantilla(tipo) {
    const texto=tipo==="csv" ? "codigo,descripcion,unidad,cantidad,precio_unitario\n01.01,Excavación,m3,100,25.50\n" :
      JSON.stringify({esquema:"nexo-proyecto/1",inicio:"2026-11-01",pie:{gg:0.1,ut:0.05,igv:0.18},
        partidas:[{item:"01.01",desc:"Excavación",und:"m3",metrado:100,pu:25.5}],elementos:[],vinculos:[],geometria:[]},null,2);
    const url=URL.createObjectURL(new Blob([texto],{type:tipo==="csv"?"text/csv;charset=utf-8":"application/json"}));
    const a=document.createElement("a");a.href=url;a.download="plantilla_nexo."+tipo;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function pintarArchivos(detalles=[]) {
    $("#nxArchivos").innerHTML=archivos.map((a,i)=>{
      const d=detalles.find(x=>x.archivo===a.nombre), csv=a.nombre.toLowerCase().endsWith(".csv");
      return `<fieldset><legend>${esc(a.nombre)}</legend>${csv?`<label>Contenido <select data-tipo="${i}">${Object.keys(campos).map(t=>`<option value="${t}" ${a.tipo===t?"selected":""}>${t}</option>`).join("")}</select></label>`:""}
        ${csv&&d?.columnas?`<div class="nx-mapas">${campos[a.tipo].map(c=>`<label>${esc(etiquetas[c])}<select data-archivo="${i}" data-campo="${c}"><option value="">Sin asignar</option>${d.columnas.map(col=>`<option value="${esc(col)}" ${(a.mapeo?.[c]??d.mapeo[c])===col?"selected":""}>${esc(col)}</option>`).join("")}</select></label>`).join("")}</div>`:""}</fieldset>`;
    }).join("");
    dialogo.querySelectorAll("[data-tipo]").forEach(s=>s.onchange=()=>{
      archivos[Number(s.dataset.tipo)].tipo=s.value;archivos[Number(s.dataset.tipo)].mapeo={};invalidar();pintarArchivos();
    });
    dialogo.querySelectorAll("[data-campo]").forEach(s=>s.onchange=()=>{
      const a=archivos[Number(s.dataset.archivo)]; a.mapeo={...(detalles.find(d=>d.archivo===a.nombre)?.mapeo||{}),...a.mapeo,[s.dataset.campo]:s.value};invalidar();
      $("#nxEstado").textContent="Mapeo modificado. Vuelva a validar.";
    });
  }
  async function abrir() {
    if(ocupado)return;
    proyectos=(await pedir("proyectos")).proyectos;
    proyecto=null;archivos=[];token=null;
    if(dialogo)dialogo.remove();
    dialogo=document.createElement("dialog");dialogo.className="nx-import";
    dialogo.innerHTML=`<div class="nx-fila"><h2 style="flex:1">Importar proyecto</h2><button id="nxCerrar" aria-label="Cerrar">Cerrar</button></div>
      <p>1. Proyecto → 2. Archivos y mapeo → 3. Validar → 4. Confirmar</p>
      <p>No se modifican las obras existentes. Cada confirmación crea una versión de datos inmutable.</p>
      <label>Proyecto <select id="nxProyecto"><option value="">Crear un proyecto…</option>${proyectos.map(p=>`<option value="${esc(p.id)}">${esc(p.nombre)}</option>`).join("")}</select></label>
      <div class="nx-fila" id="nxCrearFila"><label>Nombre <input id="nxNombre" maxlength="100" placeholder="Nombre de la obra"></label><button id="nxCrear">Crear proyecto</button></div>
      <label>Fecha de inicio <input type="date" id="nxInicio"></label>
      <label>Archivos IFC, CSV o JSON <input id="nxFicheros" type="file" accept=".ifc,.csv,.json" multiple></label>
      <p>CSV de presupuesto: código, descripción, unidad, cantidad y precio. Para vincular IFC y presupuesto, añada un CSV de vínculos con elemento_id (GUID), item y metrado. No se deducen vínculos por nombre.</p>
      <div class="nx-fila"><button id="nxCsv">Plantilla CSV</button><button id="nxJson">Plantilla JSON</button></div>
      <div id="nxArchivos"></div><div class="nx-fila"><button id="nxValidar">Validar y previsualizar</button><button id="nxConfirmar" disabled>Confirmar importación</button></div>
      <p id="nxEstado" role="status" aria-live="polite">Seleccione o cree un proyecto para comenzar.</p><div id="nxResultado"></div>`;
    document.body.append(dialogo);dialogo.showModal();
    dialogo.addEventListener("cancel",e=>{if(ocupado)e.preventDefault();});
    $("#nxCerrar").onclick=()=>dialogo.close();
    $("#nxCsv").onclick=()=>plantilla("csv");$("#nxJson").onclick=()=>plantilla("json");
    $("#nxProyecto").onchange=e=>{proyecto=e.target.value||null;invalidar();$("#nxCrearFila").hidden=!!proyecto;};
    $("#nxInicio").onchange=invalidar;
    $("#nxCrear").onclick=()=>ejecutar(async()=>{
      const r=await pedir("proyectos",{nombre:$("#nxNombre").value});proyecto=r.proyecto.id;
      const op=new Option(r.proyecto.nombre,proyecto,true,true);$("#nxProyecto").add(op);
      $("#nxCrearFila").hidden=true;invalidar();$("#nxEstado").textContent="Proyecto creado. Cargue sus archivos.";
    });
    $("#nxFicheros").onchange=()=>ejecutar(async()=>{
      invalidar(); archivos=[];
      const seleccion=[...$("#nxFicheros").files];
      if(!seleccion.length||seleccion.length>10)throw Error("Seleccione entre 1 y 10 archivos.");
      if(seleccion.reduce((n,f)=>n+f.size,0)>22*1024*1024)throw Error("La selección supera 22 MB. Simplifique o divida los archivos.");
      for(const f of seleccion){
        const b64=await new Promise((res,rej)=>{const r=new FileReader();r.onload=()=>res(r.result.split(",")[1]);r.onerror=()=>rej(Error("No se pudo leer "+f.name));r.readAsDataURL(f);});
        archivos.push({nombre:f.name,base64:b64,tipo:"presupuesto"});
      }
      pintarArchivos();$("#nxResultado").textContent="";$("#nxEstado").textContent="Archivos listos para validar.";
    });
    $("#nxValidar").onclick=()=>ejecutar(async()=>{
      invalidar();
      if(!proyecto)throw Error("Seleccione o cree un proyecto.");
      const r=await pedir("previsualizar",{proyecto_id:proyecto,inicio:$("#nxInicio").value||null,archivos});
      token=r.importacion_id||null;pintarArchivos(r.archivos);
      $("#nxResultado").innerHTML=`<h3>Vista previa</h3><p>${Object.entries(r.resumen).map(([k,v])=>`${esc(k)}: ${v}`).join(" · ")}</p>
        ${r.errores.map(e=>`<p class="nx-error">${esc(e)}</p>`).join("")}
        <ul>${r.advertencias.map(a=>`<li>${esc(a)}</li>`).join("")}</ul>
        <details><summary>Muestra de datos y fuentes</summary><pre>${esc(JSON.stringify({muestra:r.muestra,fuentes:r.fuentes},null,2))}</pre></details>`;
      $("#nxEstado").textContent=r.confirmable?"Validación correcta. Revise las advertencias antes de confirmar.":"Corrija los errores o el mapeo y vuelva a validar.";
    });
    $("#nxConfirmar").onclick=()=>ejecutar(async()=>{
      if(!token)throw Error("Valide los archivos antes de confirmar.");
      const r=await pedir("confirmar",{proyecto_id:proyecto,importacion_id:token});
      cambiar(r.proyecto.id,r.proyecto.version);
    });
  }
  function capacidades() {
    if(!window.NEXO_PROYECTO_IMPORTADO || typeof S==="undefined" || !S.datos?.importado)return;
    let el=$("#nxCapacidades");
    if(!el){el=document.createElement("section");el.id="nxCapacidades";el.className="card";$("#pag-inicio")?.prepend(el);}
    if(el)el.innerHTML=`<h3>Proyecto importado</h3><ul>${S.datos.advertencias.map(a=>`<li>${esc(a)}</li>`).join("")}</ul>`;
    const ks=$("#kpis")?.children;
    for(const [i,t] of [[2,"Programado"],[3,"SPI"],[4,"Plazo"]])if(ks?.[i])ks[i].innerHTML=`<small>${t}</small><b>—</b><span>Sin cronograma suministrado</span>`;
    if(!S.datos.capacidades.presupuesto && ks?.[0])ks[0].innerHTML="<small>Presupuesto</small><b>—</b><span>No suministrado</span>";
    if($("#gantt"))$("#gantt").innerHTML='<div class="vacio">Este proyecto no tiene cronograma importado.</div>';
    if(!S.datos.capacidades.geometria){
      if($("#tlInfo"))$("#tlInfo").textContent="Sin geometría suministrada.";
    }
    if($("#iaAudMeta"))$("#iaAudMeta").append(" · Cobertura: mayor metrado. Sin reglas Revit ni clasificación ML.");
  }
  async function montar(){
    const estado=await pedir("proyectos");
    if(estado.puede_importar){
      const b=document.createElement("button");b.className="btn";b.id="nxImportar";b.textContent="＋ Importar proyecto";
      b.onclick=()=>abrir().catch(e=>alert(e.message));$("header")?.append(b);
    }
    if(window.NEXO_PROYECTO_IMPORTADO){
      // Un elemento neutral no tiene una "partida principal de concreto".
      // Se completa cuando todas sus cantidades vinculadas positivas están cubiertas.
      window.estadoReal=(e,hasta)=>{
        const refs=e.partidas.filter(p=>p.metrado>0);
        const ejecutado=hasta?sumar(e.regs,hasta):e.ejec;
        if(refs.length && refs.every(p=>(ejecutado[p.item]||0)>=p.metrado*0.999))return 2;
        return Object.values(ejecutado).some(q=>q>1e-9)?1:0;
      };
      const estilo=document.createElement("style");
      estilo.textContent="#iaDron,#iaSimular,#iaEtapas,#iaDronPasos{display:none!important}";
      document.head.append(estilo);
      for(const n of ["pInicio","pCronograma","pConfig","pParte","pValorizaciones"]){
        const original=window[n];if(original)window[n]=function(...args){const r=original.apply(this,args);capacidades();return r;};
      }
      capacidades();
    }
  }
  montar().catch(e=>console.error("Importaciones:",e.message));
})();
