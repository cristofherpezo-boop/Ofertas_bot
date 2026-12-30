"""Nike Perú: sección pública de ofertas de hombre (sin cuenta).
El listado trae precio, precio anterior e imagen; las tallas con stock salen de la ficha, que
solo se abre para lo que pasa el mínimo. No se puede ordenar por descuento, así que cada vuelta
lee unas páginas en rotación."""
import asyncio
import logging
import re

from bs4 import BeautifulSoup

import config
from avisos import Oferta
from red import Bloqueado, Cliente
from tallas import talla_sirve, tipo_producto
from tiendas.cache import CacheFichas

log = logging.getLogger("nike")
BASE = "https://www.nike.com.pe"
SECCIONES = ("calzado", "ropa")
POR_PAGINA = 48


def _precio(el) -> float:
    # Se lee el texto: en el precio tachado, el atributo 'content' trae el precio rebajado
    m = re.search(r"\d[\d,]*(?:\.\d+)?", el.get_text()) if el else None
    return float(m.group(0).replace(",", "")) if m else 0.0


def leer_listado(html: str):
    """Devuelve ([dict producto], total de productos de la sección)."""
    soup = BeautifulSoup(html, "lxml")
    out = []
    for t in soup.select(".product-tile"):
        a = t.select_one("a.js-product-tile-link")
        if not a or not a.get("href"):
            continue
        precio = _precio(t.select_one(".sales .value"))
        antes = _precio(t.select_one("del .value"))
        partes = [e.get_text(" ", strip=True) for e in t.select(".product-title, .product-subtitle")]
        img = t.select_one("img.tile-image")
        out.append({"id": a["href"].rsplit("/", 1)[-1].removesuffix(".html"),
                    "url": BASE + a["href"] if a["href"].startswith("/") else a["href"],
                    "nombre": " - ".join(partes), "precio": precio, "antes": antes,
                    "descuento": (1 - precio / antes) * 100 if 0 < precio < antes else 0.0,
                    "imagen": re.sub(r"\b(s[wh])=\d+", r"\1=800", img.get("src") or "") if img else ""})
    total = soup.select_one("[class*=result-count], [class*=results-count]")
    m = re.search(r"\d+", total.get_text().replace(",", "")) if total else None
    return out, int(m.group(0)) if m else len(out)


def tipo_de(seccion: str, nombre: str) -> str:
    tipo = tipo_producto(seccion, nombre)
    if tipo == "excluir" or seccion == "calzado":
        return tipo
    return tipo if tipo == "pantalon" else "ropa"


def tallas_de_ficha(html: str, tipo: str):
    """Tallas con stock. En calzado, 'H 7.5 / M 9' (hombre / mujer) se convierte en 'US 7.5'."""
    tallas = []
    for b in BeautifulSoup(html, "lxml").select("button.size-attribute"):
        clases = b.get("class") or []
        et = b.select_one(".size-value")
        if "selectable" not in clases or "unselectable" in clases or not et:
            continue
        t = et.get_text(" ", strip=True)
        if tipo == "calzado":
            m = re.search(r"\bH\s*(\d+(?:\.\d+)?)", t) or re.fullmatch(r"(\d+(?:\.\d+)?)", t)
            if not m:
                continue
            t = f"US {m.group(1)}"
        if t not in tallas:
            tallas.append(t)
    return tallas


class Nike:
    clave = "nike"
    nombre = "Nike"

    def __init__(self):
        self.cli = Cliente(self.nombre, BASE)
        self.cache = CacheFichas()
        self.cursores = {s: 0 for s in SECCIONES}

    async def _revisar(self, p, tipo, sem, notificar):
        if self.cache.fresca(p["url"], p["precio"]):
            return
        async with sem:
            r = await self.cli.get(p["url"])
        self.cache.guardar(p["url"], p["precio"])
        tallas = tallas_de_ficha(r.text, tipo)
        mias = [t for t in tallas if talla_sirve(t, tipo)]
        if not mias:
            log.debug("DESCARTADA Nike | %s | talla %s (%s)", p["nombre"], ", ".join(tallas) or "?", tipo)
            return
        await notificar(Oferta(tienda=self.nombre, nombre=p["nombre"], url=p["url"],
                               precio=p["precio"], precio_antes=p["antes"],
                               descuento=p["descuento"], tallas=mias, id=p["id"],
                               imagen=p["imagen"]))

    async def buscar(self, notificar):
        candidatos = []
        for sec in SECCIONES:
            for _ in range(config.MAX_PAGINAS[self.clave]):
                pag = self.cursores[sec]
                self.cursores[sec] = pag + 1        # antes de pedirla: si falla, no se atasca
                r = await self.cli.get(f"/productos/descuentos/hombre_unisex/{sec}",
                                       params={"start": pag * POR_PAGINA, "sz": POR_PAGINA})
                productos, total = leer_listado(r.text)
                for p in productos:
                    tipo = tipo_de(sec, p["nombre"])
                    if p["descuento"] >= config.MIN_DESCUENTO and tipo != "excluir":
                        candidatos.append((p, tipo))
                await asyncio.sleep(0.8)
                if not productos or (pag + 1) * POR_PAGINA >= total:
                    self.cursores[sec] = 0
                    break
        candidatos.sort(key=lambda c: -c[0]["descuento"])
        sem = asyncio.Semaphore(config.DETALLES_EN_PARALELO)
        res = await asyncio.gather(*(self._revisar(p, t, sem, notificar) for p, t in candidatos),
                                   return_exceptions=True)
        for e in res:
            if isinstance(e, Bloqueado):
                raise e
            if isinstance(e, Exception):
                log.warning("ficha con error: %s", e)
