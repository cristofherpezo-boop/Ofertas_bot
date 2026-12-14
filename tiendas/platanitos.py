"""Platanitos: listado de TODOS los productos ordenado por mayor descuento.
La lista no trae tallas, así que se abre la ficha solo de los que pasan el mínimo."""
import asyncio
import json
import logging
import re
import time

from bs4 import BeautifulSoup

import config
from avisos import Oferta
from red import Bloqueado, Cliente
from tallas import talla_sirve, tipo_producto

log = logging.getLogger("platanitos")
BASE = "https://platanitos.com"
POR_PAGINA = 48
CACHE_FICHA_SEG = 15 * 60     # no reabrir la misma ficha (mismo precio) en 15 min


def _precio(txt: str) -> float:
    m = re.search(r"[\d.,]+", txt or "")
    if not m:
        return 0.0
    s = m.group(0)
    if "," in s and "." in s:
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def _texto_precio(card, selector: str) -> float:
    el = card.select_one(selector)
    return _precio(el.get_text()) if el else 0.0


def leer_listado(html: str):
    """Devuelve [(dict producto)], y el menor descuento visto en la página."""
    soup = BeautifulSoup(html, "lxml")
    vistos, out, menor = set(), [], 100
    for card in soup.select(".nd-ct__item"):
        a = card.select_one("a[href]")
        btn = card.select_one(".js-add-cart-card")
        off = card.select_one(".price-off")
        img = card.select_one("img.nd-ct__img")
        if not a or not btn:
            continue
        href = a["href"]
        if href in vistos:
            continue
        vistos.add(href)
        d = int(re.search(r"\d+", off.text).group(0)) if off and re.search(r"\d+", off.text) else 0
        menor = min(menor, d)
        out.append({
            "url": BASE + href,
            "id": a.get("data-object-id", href),
            "nombre": f"{btn.get('data-gtm_item_brand', '')} {btn.get('data-gtm_item_name', '')}".strip(),
            "categoria": btn.get("data-gtm_item_category", ""),
            "precio": _texto_precio(card, ".price-current"),
            "antes": _texto_precio(card, ".price-old"),
            "descuento": d,
            "imagen": (img.get("src") or "") if img else "",
        })
    return out, (menor if out else 0)


def leer_ficha(html: str):
    """Devuelve (tallas_con_stock, en_stock). tallas = [] si el producto no tiene tallas."""
    soup = BeautifulSoup(html, "lxml")
    tallas = [o.get("data-talla", "").strip() for o in soup.select("#sizes_product option[data-talla]")
              if int(re.sub(r"\D", "", o.get("data-stock", "0")) or 0) > 0]
    hay_selector = bool(soup.select("#sizes_product option[data-talla]"))
    en_stock = False
    for s in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(s.string or "")
        except json.JSONDecodeError:
            continue
        offers = data.get("offers", {}) if isinstance(data, dict) else {}
        if isinstance(offers, dict) and "InStock" in str(offers.get("availability", "")):
            en_stock = True
    return tallas, hay_selector, en_stock


class Platanitos:
    clave = "platanitos"
    nombre = "Platanitos"

    def __init__(self):
        self.cli = Cliente(self.nombre, BASE)
        self.cache = {}   # url -> (precio, momento)

    async def _revisar(self, p, tipo, sem, notificar):
        cache = self.cache.get(p["url"])
        if cache and cache[0] == p["precio"] and time.time() - cache[1] < CACHE_FICHA_SEG:
            return
        async with sem:
            r = await self.cli.get(p["url"])
        self.cache[p["url"]] = (p["precio"], time.time())
        tallas, hay_selector, en_stock = leer_ficha(r.text)
        if hay_selector:
            mias = [t for t in tallas if talla_sirve(t, tipo)]
            if not mias:
                return
        else:
            if tipo != "otro" or not en_stock:
                return
            mias = []
        await notificar(Oferta(tienda=self.nombre, nombre=p["nombre"], url=p["url"],
                               precio=p["precio"], precio_antes=p["antes"] or p["precio"],
                               descuento=p["descuento"], tallas=mias, id=str(p["id"]),
                               imagen=p["imagen"]))

    async def buscar(self, notificar):
        candidatos = []
        for pag in range(config.MAX_PAGINAS[self.clave]):
            r = await self.cli.get("/pe/productos", params={
                "sort": "discount_percentage desc", "start": pag * POR_PAGINA})
            productos, menor = leer_listado(r.text)
            for p in productos:
                if p["descuento"] < config.MIN_DESCUENTO:
                    continue
                tipo = tipo_producto(p["categoria"], p["nombre"])
                if tipo != "excluir":
                    candidatos.append((p, tipo))
            if not productos or menor < config.MIN_DESCUENTO:
                break
        # los de mayor descuento se revisan primero
        candidatos.sort(key=lambda x: -x[0]["descuento"])
        sem = asyncio.Semaphore(config.DETALLES_EN_PARALELO)
        urgentes = [c for c in candidatos if c[0]["descuento"] >= config.URGENTE]
        resto = [c for c in candidatos if c[0]["descuento"] < config.URGENTE]
        for grupo in (urgentes, resto):
            res = await asyncio.gather(*(self._revisar(p, t, sem, notificar) for p, t in grupo),
                                       return_exceptions=True)
            for e in res:
                if isinstance(e, Bloqueado):
                    raise e
                if isinstance(e, Exception):
                    log.warning("ficha con error: %s", e)
        # limpiar caché vieja
        limite = time.time() - 6 * 3600
        self.cache = {k: v for k, v in self.cache.items() if v[1] > limite}
