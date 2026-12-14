"""Ripley: API de la tienda con filtro de 70 % o más, recorriendo todas las categorías.
Solo productos vendidos por Ripley (no marketplace). Las tallas salen de la ficha."""
import asyncio
import json
import logging
import re
import time
import unicodedata

import config
from avisos import Oferta
from red import Bloqueado, Cliente
from tallas import talla_sirve, tipo_producto
from tiendas.cache import CacheFichas

log = logging.getLogger("ripley")
BASE = "https://simple.ripley.com.pe"
API = "/findabilitycomponent/api/findability"
MENU = "/navbarcomponent/api/menu"
POR_PAGINA = 48
LOCALIDAD = "150101"          # Lima
EXCLUIR_CATALOGOS = {"moda_mujer_ic", "mod_inf", "bebes"}   # mujer, niños, bebés
CATALOGOS_RESPALDO = [
    ("tv_video_ic", "Tecnología"), ("NO*celulares_ic", "Celulares"), ("electroh_ic", "Electrohogar"),
    ("calzado_accesorios_ic", "Calzado"), ("deporte_ic", "Deporte"), ("acc_bell_ic", "Belleza"),
    ("moda_hombre_ic", "Hombre"), ("n1_cocinamenaje", "Cocina y Menaje"),
    ("n1_decoracion", "Decoración e Iluminación"), ("muebles", "Muebles"),
    ("dormitorio_ic", "Dormitorio"), ("n1_jugueteria", "Juguetería"),
    ("carteras_acc", "Carteras y Accesorios"), ("mascotas_top", "Mascotas"),
    ("mejoramiento_del_hogar", "Mejoramiento del Hogar"), ("CAT_Automotriz", "Automotriz"),
    ("salud_bienestar", "Salud y bienestar"), ("supermercado", "Supermercado"),
    ("otras_categorias", "Otras Categorías"),
]


def _slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "producto"


def url_producto(p: dict) -> str:
    return f"{BASE}/{_slug(p.get('name', ''))}-{p.get('parentProductID') or p.get('sku')}"


def imagen_de(p: dict) -> str:
    url = p.get("primaryImage") or ""
    return "https:" + url if url.startswith("//") else url


def tallas_de_ficha(html: str):
    """Devuelve las tallas con stock (lista vacía si no hay o el producto no tiene tallas)."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None
    try:
        prod = json.loads(m.group(1))["props"]["pageProps"]["detailProps"]["data"]["product"]
    except (KeyError, TypeError, json.JSONDecodeError):
        return None
    tallas = []
    for v in prod.get("variants") or []:
        disponible = (v.get("statusUI") == "Disponible") or (v.get("notSelectable") is False)
        if not disponible:
            continue
        for a in v.get("definingAttribute") or []:
            if "talla" in (a.get("identifier") or "").lower() and a.get("value"):
                if a["value"] not in tallas:
                    tallas.append(a["value"])
    return tallas


class Ripley:
    clave = "ripley"
    nombre = "Ripley"

    def __init__(self):
        self.cli = Cliente(self.nombre, BASE)
        self.cache = CacheFichas()
        self.catalogos = list(CATALOGOS_RESPALDO)
        self.menu_t = 0.0

    async def _actualizar_catalogos(self):
        if time.time() - self.menu_t < 6 * 3600:
            return
        try:
            r = await self.cli.get(MENU, params={"displayable_only": "true"})
            data = r.json()
            items = data if isinstance(data, list) else list(data.values())
            cats = [(x.get("code"), x.get("name", "")) for x in items
                    if isinstance(x, dict) and x.get("code")]
            cats = [c for c in cats if c[0] not in EXCLUIR_CATALOGOS]
            if cats:
                self.catalogos = cats
        except Exception as e:      # si falla, se usa la lista de respaldo
            log.debug("menú no disponible: %s", e)
        self.menu_t = time.time()

    async def _revisar(self, p, tipo, sem, notificar):
        url = url_producto(p)
        precio = p.get("priceNumber") or 0
        antes = p.get("masterPriceNumber") or precio
        d = float(p.get("discount") or 0)
        if tipo == "otro":
            mias = []
        else:
            if self.cache.fresca(url, precio):
                return
            async with sem:
                r = await self.cli.get(url)
            self.cache.guardar(url, precio)
            tallas = tallas_de_ficha(r.text) or []
            mias = [t for t in tallas if talla_sirve(t, tipo)]
            if not mias:
                return
        await notificar(Oferta(tienda=self.nombre, nombre=p.get("name", ""), url=url,
                               precio=precio, precio_antes=antes, descuento=d, tallas=mias,
                               id=str(p.get("parentProductID") or p.get("sku")),
                               imagen=imagen_de(p)))

    async def buscar(self, notificar):
        await self._actualizar_catalogos()
        candidatos, vistos = [], set()
        for codigo, nombre_cat in self.catalogos:
            offset = 0
            for _ in range(config.MAX_PAGINAS[self.clave]):
                r = await self.cli.get(API, params={
                    "locality": LOCALIDAD, "limit": POR_PAGINA, "offset": offset,
                    "catalog": codigo, "min_discount": config.MIN_DESCUENTO, "max_discount": 100})
                if r.status_code != 200:
                    break
                j = r.json()
                productos = j.get("products") or []
                for p in productos:
                    pid = p.get("parentProductID") or p.get("sku")
                    if pid in vistos:
                        continue
                    vistos.add(pid)
                    if (p.get("seller") or "").upper() != "RIPLEY":   # fuera marketplace
                        continue
                    if not p.get("inStock", True):
                        continue
                    if float(p.get("discount") or 0) < config.MIN_DESCUENTO:
                        continue
                    tipo = tipo_producto(nombre_cat, p.get("name", ""))
                    if tipo != "excluir":
                        candidatos.append((p, tipo))
                offset += POR_PAGINA
                if offset >= (j.get("total") or 0) or not productos:
                    break
            await asyncio.sleep(0.4)
        candidatos.sort(key=lambda c: -float(c[0].get("discount") or 0))
        sem = asyncio.Semaphore(config.DETALLES_EN_PARALELO)
        res = await asyncio.gather(*(self._revisar(p, t, sem, notificar) for p, t in candidatos),
                                   return_exceptions=True)
        for e in res:
            if isinstance(e, Bloqueado):
                raise e
            if isinstance(e, Exception):
                log.warning("ficha con error: %s", e)
