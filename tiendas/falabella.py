"""Falabella (y Tottus dentro de falabella.com.pe).
Solo productos vendidos por la propia tienda (filtro 'Vendido por').
Falabella no permite ordenar por descuento, así que:
  - cada vuelta lee la página 1 de cada búsqueda ordenada por precio (ahí caen los errores de precio)
  - y además avanza unas páginas más en rotación, para ir cubriendo todo el catálogo.
El listado ya trae precio y tallas disponibles: no hace falta abrir fichas."""
import asyncio
import json
import logging
import re

import config
from avisos import Oferta
from red import Cliente
from tallas import es_electro, talla_sirve, tipo_producto

log = logging.getLogger("falabella")
BASE = "https://www.falabella.com.pe"
ORDEN = "derived.price.search,asc"


def busqueda(etiqueta, texto, **extra):
    return {"etiqueta": etiqueta, "ruta": "/falabella-pe/search", "params": {"Ntt": texto, **extra}}


def categoria(etiqueta, cat_id, nombre):
    return {"etiqueta": etiqueta, "ruta": f"/falabella-pe/category/{cat_id}/{nombre}", "params": {}}


HOMBRE = {"f.product.attribute.Género": "hombre"}

CONSULTAS_FALABELLA = [
    # Moda de hombre (las tallas se revisan en cada producto)
    busqueda("Ropa hombre", "ropa hombre", **HOMBRE),
    busqueda("Polos hombre", "polo hombre", **HOMBRE),
    busqueda("Pantalones hombre", "pantalon hombre", **HOMBRE),
    busqueda("Ropa interior hombre", "boxer hombre", **HOMBRE),
    busqueda("Zapatillas hombre", "zapatillas hombre", **HOMBRE),
    busqueda("Sandalias hombre", "sandalias hombre", **HOMBRE),
    # Cualquier otra categoría
    categoria("Tecnología", "cat40793", "Tecnologia"),
    categoria("Deportes", "cat40571", "Deportes-y-aire-libre"),
    categoria("Muebles", "CATG11951", "Muebles-y-Organizacion"),
    categoria("Automotriz", "CATG11944", "Automotriz"),
    categoria("Ferretería", "CATG46212", "Ferreteria"),
    categoria("Electricidad", "CATG46589", "Electricidad"),
    categoria("Mascotas", "cat8050466", "Mascotas"),
    categoria("Libros y papelería", "CATG11949", "Libros-papeleria-y-celebraciones"),
]

CONSULTAS_TOTTUS = [
    busqueda("Ofertas Tottus", "oferta"),
    busqueda("Tottus", "tottus"),
]

# Web propia de Tottus: mismo formato; no se filtra por vendedor en la URL
CONSULTAS_TOTTUS_ROPA = [
    {"etiqueta": "Ropa hombre Tottus", "filtrar_vendedor": False, "params": {},
     "ruta": "https://www.tottus.com.pe/tottus-pe/lista/CATG47884/Ropa-Hombre"},
]


def _num(s) -> float:
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return 0.0


def precios(r: dict):
    """(precio final sin tarjeta CMR, precio normal tachado, %)."""
    finales, antes = [], []
    for p in r.get("prices") or []:
        valor = _num((p.get("price") or ["0"])[0])
        if not valor:
            continue
        if p.get("crossed"):
            antes.append(valor)
        elif "cmr" not in (p.get("type") or "").lower():   # sin depender de la tarjeta CMR
            finales.append(valor)
    if not finales or not antes:
        return 0.0, 0.0, 0.0
    final, normal = min(finales), max(antes)
    if final >= normal:
        return final, normal, 0.0
    return final, normal, (1 - final / normal) * 100


def tallas_disponibles(r: dict):
    out, hay_tallas = [], False
    for v in r.get("variants") or []:
        for opt in v.get("options") or []:
            for s in opt.get("sizes") or []:
                hay_tallas = True
                if s.get("available") and s.get("value") and s["value"] not in out:
                    out.append(s["value"])
            if v.get("type", "").upper() == "SIZE" and opt.get("value"):
                hay_tallas = True
                if opt.get("available", True) and opt["value"] not in out:
                    out.append(opt["value"])
    return out, hay_tallas


def imagen_de(r: dict) -> str:
    return (r.get("mediaUrls") or [""])[0] or ""


def leer_pagina(html: str):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return [], 0
    pp = json.loads(m.group(1)).get("props", {}).get("pageProps", {})
    pag = pp.get("pagination") or {}
    total = pag.get("count") or 0
    por_pag = pag.get("perPage") or 48
    return pp.get("results") or [], -(-total // por_pag)


class TiendaFalabella:
    def __init__(self, clave, nombre, vendedor, consultas, base=BASE):
        self.clave, self.nombre, self.vendedor = clave, nombre, vendedor
        self.consultas = consultas
        self.cli = Cliente(nombre, base)
        self.cursores = {c["etiqueta"]: 2 for c in consultas}   # próxima página en rotación
        self.paginas = {c["etiqueta"]: 1 for c in consultas}
        self.turno = 0

    def _es_del_vendedor(self, r: dict) -> bool:
        texto = f"{r.get('sellerId', '')} {r.get('sellerName', '')}".upper()
        return self.vendedor in texto

    async def _pagina(self, consulta, pagina, notificar):
        params = {**consulta["params"], "sortBy": ORDEN, "page": pagina}
        if consulta.get("filtrar_vendedor", True):
            params["f.derived.variant.sellerId"] = self.vendedor
        r = await self.cli.get(consulta["ruta"], params=params)
        resultados, total_pag = leer_pagina(r.text)
        self.paginas[consulta["etiqueta"]] = max(total_pag, 1)
        ofertas = []
        for x in resultados:
            if not self._es_del_vendedor(x):
                continue
            final, antes, d = precios(x)
            if d < config.MIN_DESCUENTO:
                continue
            tipo = tipo_producto(consulta["etiqueta"] if "hombre" in consulta["etiqueta"].lower() else "",
                                 x.get("displayName", ""))
            if tipo == "excluir":
                continue
            mias = []
            if tipo != "otro":
                tallas, hay = tallas_disponibles(x)
                mias = [t for t in tallas if talla_sirve(t, tipo)]
                if not mias:
                    continue
            ofertas.append(Oferta(tienda=self.nombre, nombre=f"{x.get('brand', '')} {x.get('displayName', '')}".strip(),
                                  url=x.get("url", ""), precio=final, precio_antes=antes,
                                  descuento=d, tallas=mias, id=str(x.get("productId", "")),
                                  imagen=imagen_de(x),
                                  electro=es_electro(self.clave, x.get("GSCCategoryId"))))
        for o in sorted(ofertas, key=lambda o: -o.descuento):
            await notificar(o)

    async def buscar(self, notificar):
        # 1) página 1 (las más baratas) de cada búsqueda, siempre
        for c in self.consultas:
            await self._pagina(c, 1, notificar)
            await asyncio.sleep(0.8)
        # 2) unas cuantas páginas más en rotación
        for _ in range(config.MAX_PAGINAS[self.clave]):
            c = self.consultas[self.turno % len(self.consultas)]
            self.turno += 1
            et = c["etiqueta"]
            pag = self.cursores[et]
            if pag > self.paginas[et]:
                pag = 2
            if self.paginas[et] < 2:
                continue
            await self._pagina(c, pag, notificar)
            self.cursores[et] = pag + 1
            await asyncio.sleep(0.8)


def falabella():
    return TiendaFalabella("falabella", "Falabella", "FALABELLA", CONSULTAS_FALABELLA)


def tottus():
    return TiendaFalabella("tottus", "Tottus", "TOTTUS", CONSULTAS_TOTTUS)


def tottus_ropa():
    # Se llama "Tottus" en los avisos, pero va aparte para revisarse más seguido
    return TiendaFalabella("tottusropa", "Tottus", "TOTTUS", CONSULTAS_TOTTUS_ROPA)
