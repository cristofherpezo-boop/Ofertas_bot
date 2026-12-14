"""Marathon: solo productos en oferta, de hombre y ya filtrados por tus tallas
(filtros propios de la tienda). Las tallas disponibles salen de un componente liviano."""
import asyncio
import logging

from bs4 import BeautifulSoup

import config
from avisos import Oferta
from red import Bloqueado, Cliente
from tallas import talla_sirve, tipo_producto
from tiendas.cache import CacheFichas

log = logging.getLogger("marathon")
BASE = "https://www.marathon.store"
RESULTADOS = "/pe/productos/c/marathonProducts/results"
SELECTOR = "/pe/view/ProductVariantAlternativeSelectorComponentController"

# (consulta de la tienda, tipo por defecto)
CONSULTAS = [
    (":relevance:offered:true:gender:H:sizeFootwear:H|7.5:sizeFootwear:H|8", "calzado"),
    (":relevance:offered:true:gender:H:sizeClothes:S:sizeClothes:M:sizeClothes:30", "ropa"),
]


def descuento_de(p: dict):
    """Devuelve (precio_final, precio_antes, %)."""
    antes = (p.get("price") or {}).get("value") or 0
    promo = (p.get("marketingPromotion") or {}).get("enabledPromotion") or {}
    final = (promo.get("priceWithDiscount") or {}).get("value") or antes
    if not antes or not final or final >= antes:
        return final, antes, 0.0
    return final, antes, (1 - final / antes) * 100


def imagen_de(p: dict) -> str:
    for i in p.get("images") or []:
        if i.get("format") == "product" and i.get("url"):
            return "https:" + i["url"] if i["url"].startswith("//") else i["url"]
    return ""


def leer_tallas(html: str):
    soup = BeautifulSoup(html, "lxml")
    return [li.get_text(strip=True) for li in soup.select("li[data-url]") if li.get_text(strip=True)]


class Marathon:
    clave = "marathon"
    nombre = "Marathon"

    def __init__(self):
        self.cli = Cliente(self.nombre, BASE)
        self.cache = CacheFichas()

    async def _revisar(self, p, tipo, final, antes, d, sem, notificar):
        url = BASE + "/pe" + p["url"]
        if self.cache.fresca(url, final):
            return
        async with sem:
            r = await self.cli.get(SELECTOR, params={
                "componentUid": "VariantAlternativeSelector", "currentProductCode": p["code"]})
        self.cache.guardar(url, final)
        tallas = leer_tallas(r.text)
        if tipo == "calzado":
            mias = [t for t in tallas if talla_sirve(f"US {t}", "calzado")]
        else:
            mias = [t for t in tallas if talla_sirve(t, tipo)]
        if not mias:
            return
        await notificar(Oferta(tienda=self.nombre, nombre=p.get("name", ""), url=url,
                               precio=final, precio_antes=antes, descuento=d,
                               tallas=mias, id=p["code"], imagen=imagen_de(p)))

    async def buscar(self, notificar):
        candidatos, vistos = [], set()
        for consulta, tipo_def in CONSULTAS:
            pagina, total_paginas = 0, 1
            while pagina < min(total_paginas, config.MAX_PAGINAS[self.clave]):
                r = await self.cli.get(RESULTADOS, params={"q": consulta, "page": pagina},
                                       headers={"Accept": "application/json"})
                j = r.json()
                total_paginas = (j.get("pagination") or {}).get("numberOfPages", 1)
                for p in j.get("results") or []:
                    if p.get("code") in vistos:
                        continue
                    vistos.add(p.get("code"))
                    final, antes, d = descuento_de(p)
                    if d < config.MIN_DESCUENTO:
                        continue
                    tipo = tipo_producto(p.get("summary") or "", p.get("name", ""))
                    if tipo == "excluir":
                        continue
                    if tipo == "otro":
                        tipo = tipo_def
                    candidatos.append((p, tipo, final, antes, d))
                pagina += 1
                await asyncio.sleep(0.5)
        candidatos.sort(key=lambda c: -c[4])
        sem = asyncio.Semaphore(config.DETALLES_EN_PARALELO)
        res = await asyncio.gather(*(self._revisar(*c, sem, notificar) for c in candidatos),
                                   return_exceptions=True)
        for e in res:
            if isinstance(e, Bloqueado):
                raise e
            if isinstance(e, Exception):
                log.warning("ficha con error: %s", e)
