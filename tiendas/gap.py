"""GAP (Magento): ofertas de hombre. El listado trae precios e imagen; las tallas con stock
salen de la ficha (jsonConfig), que solo se abre para lo que pasa el mínimo."""
import asyncio
import json
import logging
import re

from bs4 import BeautifulSoup

import config
from avisos import Oferta
from red import Bloqueado, Cliente
from tallas import talla_sirve, tipo_producto
from tiendas.cache import CacheFichas

log = logging.getLogger("gap")
BASE = "https://www.gap.com.pe"
LISTADO = "/sale"
FILTRO_HOMBRE = "25351"


def _monto(card, tipo: str) -> float:
    el = card.select_one(f'[data-price-type="{tipo}"]')
    try:
        return float(el.get("data-price-amount")) if el else 0.0
    except (TypeError, ValueError):
        return 0.0


def leer_listado(html: str):
    """Devuelve ([dict producto], hay_pagina_siguiente)."""
    soup = BeautifulSoup(html, "lxml")
    out, vistos = [], set()
    for card in soup.select("li.product-item"):
        a = card.select_one("a.product-item-link")
        caja = card.select_one("[data-product-id]")
        if not a or not a.get("href") or not caja:
            continue
        pid = caja.get("data-product-id")
        if pid in vistos:
            continue
        vistos.add(pid)
        precio, antes = _monto(card, "finalPrice"), _monto(card, "oldPrice")
        d = (1 - precio / antes) * 100 if precio and antes > precio else 0.0
        img = card.select_one("img.product-image-photo")
        out.append({"id": pid, "url": a["href"], "nombre": a.get_text(" ", strip=True),
                    "precio": precio, "antes": antes, "descuento": d,
                    "imagen": (img.get("src") or "") if img else ""})
    return out, bool(soup.select_one(".pages-item-next"))


def _talla(codigo: str, etiqueta: str) -> str:
    # Pantalones: '30-32' es cintura-largo; se escribe '30W X 32L' para que se entienda la cintura
    m = re.fullmatch(r"(\d{2})-(\d{2})", etiqueta.strip())
    if "pant" in codigo and m:
        return f"{m.group(1)}W X {m.group(2)}L"
    return etiqueta.strip()


def tallas_de_ficha(html: str, pid: str):
    """Tallas con stock del producto pid, o None si la ficha no trae su configuración.
    Magento solo lista los productos con stock de cada opción."""
    dec = json.JSONDecoder()
    for m in re.finditer(r'"jsonConfig"\s*:\s*', html):
        try:
            cfg = dec.raw_decode(html, m.end())[0]
        except ValueError:
            continue
        if str(cfg.get("productId")) != str(pid):
            continue                  # la ficha también trae productos relacionados
        tallas = []
        for a in (cfg.get("attributes") or {}).values():
            if "size" not in (a.get("code") or "") and "talla" not in (a.get("label") or "").lower():
                continue
            for o in a.get("options") or []:
                t = _talla(a.get("code") or "", o.get("label") or "")
                if o.get("products") and t and t not in tallas:
                    tallas.append(t)
        return tallas
    return None


class Gap:
    clave = "gap"
    nombre = "GAP"

    def __init__(self):
        self.cli = Cliente(self.nombre, BASE)
        self.cache = CacheFichas()

    async def _revisar(self, p, tipo, sem, notificar):
        if self.cache.fresca(p["url"], p["precio"]):
            return
        async with sem:
            r = await self.cli.get(p["url"])
        self.cache.guardar(p["url"], p["precio"])
        tallas = tallas_de_ficha(r.text, p["id"])
        if tallas:
            mias = [t for t in tallas if talla_sirve(t, tipo)]
            if not mias:
                return
        elif tipo == "otro":
            mias = []                 # accesorio sin tallas
        else:
            return
        await notificar(Oferta(tienda=self.nombre, nombre=p["nombre"], url=p["url"],
                               precio=p["precio"], precio_antes=p["antes"],
                               descuento=p["descuento"], tallas=mias, id=str(p["id"]),
                               imagen=p["imagen"]))

    async def buscar(self, notificar):
        candidatos = []
        for pag in range(1, config.MAX_PAGINAS[self.clave] + 1):
            r = await self.cli.get(LISTADO, params={"genero": FILTRO_HOMBRE, "p": pag})
            productos, siguiente = leer_listado(r.text)
            for p in productos:
                if p["descuento"] < config.MIN_DESCUENTO:
                    continue
                tipo = tipo_producto("", p["nombre"])
                if tipo != "excluir":
                    candidatos.append((p, tipo))
            if not siguiente or not productos:
                break                 # no viene ordenado por descuento: se leen todas
            await asyncio.sleep(0.5)
        candidatos.sort(key=lambda c: -c[0]["descuento"])
        sem = asyncio.Semaphore(config.DETALLES_EN_PARALELO)
        res = await asyncio.gather(*(self._revisar(p, t, sem, notificar) for p, t in candidatos),
                                   return_exceptions=True)
        for e in res:
            if isinstance(e, Bloqueado):
                raise e
            if isinstance(e, Exception):
                log.warning("ficha con error: %s", e)
