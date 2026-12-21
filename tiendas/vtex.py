"""Levi's y H&M (plataforma VTEX): API pública de catálogo ordenada por mayor descuento.
El stock y el precio vienen por talla, así que no hace falta abrir cada ficha."""
import logging

import config
from avisos import Oferta
from red import Cliente
from tallas import talla_sirve, tipo_producto, _norm

log = logging.getLogger("vtex")
POR_PAGINA = 50


def _talla_de(item: dict) -> str:
    valores = []
    for v in item.get("variations") or []:
        x = item.get(v)
        valores.extend(x if isinstance(x, list) else [x])
    valores = [str(v) for v in valores if v]
    return " ".join(valores) if valores else item.get("name", "")


def imagen_de(p: dict) -> str:
    item = (p.get("items") or [{}])[0]
    return (item.get("images") or [{}])[0].get("imageUrl") or ""


class TiendaVTEX:
    def __init__(self, clave: str, nombre: str, base: str, ruta: str, params_extra: dict,
                 solo_hombre: bool, orden_exacto: bool = True):
        self.clave = clave
        self.nombre = nombre
        self.base = base
        self.ruta = ruta
        self.params_extra = params_extra
        self.solo_hombre = solo_hombre
        self.orden_exacto = orden_exacto    # False: recorrer todas las páginas
        self.cli = Cliente(nombre, base)

    def _sirve_categoria(self, cat: str, tipo: str) -> bool:
        if tipo in ("excluir", "otro"):          # aquí solo ropa y calzado de hombre
            return False
        return (not self.solo_hombre) or _norm(cat).startswith("/hombre")

    async def buscar(self, notificar):
        for pag in range(config.MAX_PAGINAS[self.clave]):
            params = {"_from": pag * POR_PAGINA, "_to": pag * POR_PAGINA + POR_PAGINA - 1,
                      "O": "OrderByBestDiscountDESC", **self.params_extra}
            r = await self.cli.get(f"/api/catalog_system/pub/products/search{self.ruta}",
                                   params=params)
            productos = r.json() if r.content else []
            if not productos:
                break
            mejor_de_la_pagina = 0.0
            ofertas = []
            for p in productos:
                cat = (p.get("categories") or [""])[0]
                tipo = tipo_producto(cat, p.get("productName", ""))
                # agrupar tallas por precio
                grupos = {}
                for it in p.get("items", []):
                    for s in it.get("sellers", []):
                        co = s.get("commertialOffer", {})
                        lp, pr = co.get("ListPrice") or 0, co.get("Price") or 0
                        if lp <= 0 or pr <= 0 or pr >= lp:
                            continue
                        d = (1 - pr / lp) * 100
                        mejor_de_la_pagina = max(mejor_de_la_pagina, d)
                        if d < config.MIN_DESCUENTO or (co.get("AvailableQuantity") or 0) <= 0:
                            continue
                        if not self._sirve_categoria(cat, tipo):
                            continue
                        talla = _talla_de(it)
                        if talla_sirve(talla, tipo):
                            g = grupos.setdefault((pr, lp), [])
                            if talla not in g:
                                g.append(talla)
                for (pr, lp), tallas in grupos.items():
                    ofertas.append(Oferta(
                        tienda=self.nombre, nombre=p.get("productName", ""),
                        url=p.get("link", ""), precio=pr, precio_antes=lp,
                        descuento=(1 - pr / lp) * 100, tallas=tallas,
                        id=str(p.get("productId", "")), imagen=imagen_de(p)))
            # primero las más altas (las de 90 % salen antes)
            for o in sorted(ofertas, key=lambda o: -o.descuento):
                await notificar(o)
            if self.orden_exacto and mejor_de_la_pagina < config.MIN_DESCUENTO:
                break   # la lista está ordenada: lo que sigue tiene menos descuento


def levis():
    # Toda la tienda y se filtra /Hombre/ por categoría (son ~600 productos)
    return TiendaVTEX("levis", "Levi's", "https://www.levi.pe", "", {}, solo_hombre=True)


def hm():
    # Solo la categoría Hombre
    return TiendaVTEX("hm", "H&M", "https://pe.hm.com", "/hombre", {"map": "c"},
                      solo_hombre=True)


def renzocosta():
    # Outlet de hombre (~43 productos). La ruta ya filtra hombre; el orden por descuento
    # de esta tienda no es exacto, así que se leen todas las páginas.
    return TiendaVTEX("renzocosta", "Renzo Costa", "https://www.renzocosta.com", "/outlet/hombre",
                      {"map": "c,c"}, solo_hombre=False, orden_exacto=False)
