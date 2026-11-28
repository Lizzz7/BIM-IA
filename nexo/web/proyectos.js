/* Selector compartido: cambia los datos, no la aplicación ni su navegación. */
(() => {
  "use strict";
  const esc = x => String(x ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  // Misma protección de reintentos para el registro manual de todos los proyectos.
  const apiPanel=window.api, pendientes=new Map();
  if(apiPanel)window.api=async function(ruta,opciones){
    let clave,op=opciones;
    if(ruta==="/api/metrado" && opciones?.body){
      const body=JSON.parse(opciones.body);
      if(!body.simular){
        clave=opciones.body;if(!pendientes.has(clave))pendientes.set(clave,crypto.randomUUID());
        op={...opciones,body:JSON.stringify({...body,request_id:pendientes.get(clave)})};
      }
    }
    const r=await apiPanel(ruta,op);if(clave)pendientes.delete(clave);return r;
  };
  async function montar() {
    const r = await fetch("/api/modelos").then(x => x.json());
    if (!r.ok || document.querySelector("#iaModelo")) return;
    const hdr = document.querySelector("header"), sp = hdr?.querySelector(".sp");
    if (!hdr) return;
    const actual = r.actual, m = r.modelos.find(x => x.id === actual.id);
    const el = document.createElement("label"); el.className = "campo"; el.style.marginLeft = "10px";
    el.innerHTML = `Modelo <select class="inp" id="iaModelo">${r.modelos.map(x =>
      `<option value="${esc(x.id)}" ${x.id===actual.id?"selected":""}>${esc(x.nombre)}</option>`).join("")}</select>
      <select class="inp" id="iaVersion" title="Versión del proyecto">${(m?.versiones||[]).map((v,i) =>
      `<option value="${esc(v.version)}" ${v.version===actual.version?"selected":""}>${esc(v.version)}${i===0?" · vigente":""}</option>`).join("")}</select>`;
    hdr.insertBefore(el, sp ? sp.nextSibling : null);
    const cambiar = (id, version) => {
      document.cookie = `nexo_modelo=${encodeURIComponent(id)}; path=/; max-age=2592000; samesite=lax`;
      document.cookie = version ? `nexo_version=${encodeURIComponent(version)}; path=/; max-age=2592000; samesite=lax` : "nexo_version=; path=/; max-age=0";
      document.cookie = "nexo_vista=; path=/; max-age=0";
      const url = new URL(location.href); url.searchParams.delete("modelo"); url.searchParams.delete("version");
      if(url.pathname+url.search===location.pathname+location.search)location.reload();
      else location.href = url.pathname + url.search + url.hash;
    };
    document.querySelector("#iaModelo").onchange = e => cambiar(e.target.value, "");
    document.querySelector("#iaVersion").onchange = e => cambiar(actual.id, e.target.value);
  }
  montar().catch(() => {});
})();
