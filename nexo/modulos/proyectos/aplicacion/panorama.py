"""Proyección de una fotografía autorizada al contrato visual común de BIMbo."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
from nexo.modulos.presupuestos.dominio.objetos_valor import moneda as centimo


def resumir(datos, corte=None, hallazgos=()):
    corte = corte or date.today().isoformat()
    date.fromisoformat(corte)
    partidas = {p["item"]: p for p in datos["partidas"]}
    cd = sum((centimo(Decimal(str(p["metrado"]))*Decimal(str(p["pu"]))) for p in partidas.values()), Decimal(0))
    pie = datos.get("pie") or {}
    gg, ut = (centimo(cd*Decimal(str(pie.get(k, 0)))) for k in ("gg", "ut"))
    subtotal = cd + gg + ut
    igv = centimo(subtotal*Decimal(str(pie.get("igv", 0))))
    ejecutado = defaultdict(Decimal)
    for cadena in [datos.get("registroGlobal", "")] + [e.get("registro", "") for e in datos["elementos"]]:
        for linea in cadena.split(";"):
            if not linea:
                continue
            fecha, item, cantidad = linea.split("|")
            if fecha <= corte and item in partidas:
                ejecutado[item] += Decimal(cantidad)
    ev = centimo(sum((q*Decimal(str(partidas[it]["pu"])) for it, q in ejecutado.items()), Decimal(0)))
    caps = {}
    for item, p in partidas.items():
        k = item.split(".")[0]
        c = caps.setdefault(k, {"capitulo":k, "nombre":datos.get("capitulos", {}).get(k, k),
                               "presupuesto":0.0, "valorizado":0.0})
        c["presupuesto"] += float(centimo(Decimal(str(p["metrado"]))*Decimal(str(p["pu"]))))
        c["valorizado"] += float(centimo(ejecutado[item]*Decimal(str(p["pu"]))))
    for c in caps.values():
        c.update(saldo=round(c["presupuesto"]-c["valorizado"], 2),
                 avance_pct=round(100*c["valorizado"]/c["presupuesto"], 1) if c["presupuesto"] else 0)
    capacidades = {**datos.get("capacidades", {}), "presupuesto": bool(partidas), "cronograma":False, "dron":False}
    return {"corte":corte, "modelo":datos.get("nexo", {}), "capacidades":capacidades,
            "presupuesto":{"cd":float(cd),"gg":float(gg),"ut":float(ut),"subtotal":float(subtotal),
                           "igv":float(igv),"bruta":float(subtotal+igv),
                           "pct":{k:float(pie.get(k, 0)) for k in ("gg","ut","igv")}},
            "valorizado":float(ev), "saldo":float(cd-ev), "avance_pct":round(float(ev/cd*100), 1) if cd else 0,
            "programado":None,"programado_pct":None,"spi":None,"estado_plazo":None,
            "meses":[],"dron":None,"capitulos":list(caps.values()),"hallazgos":list(hallazgos),
            "elementos":len(datos["elementos"]), "publicacion_pendiente":datos.get("publicacion_pendiente", False)}
