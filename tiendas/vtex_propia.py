"""Tommy Hilfiger, Plaza Vea, Promart y Coolbox (VTEX): solo lo que vende la propia tienda.
A diferencia de Levi's/H&M, aquí también pasan productos que no son ropa (sin filtro de talla)
y se ignoran los demás vendedores (marketplace)."""
import asyncio
import logging
import re

import httpx

import config
from avisos import Oferta
from red import Cliente
from tallas import EXCLUIR, _norm, _patron, es_electro, talla_sirve, tipo_producto
from tiendas.vtex import _talla_de, imagen_de

log = logging.getLogger("vtex")
API = "/api/catalog_system/pub/products/search"
MODA = re.compile(r"^/(hombre|vestuario|calzado|moda)/")   # secciones de ropa y calzado
VENDEDOR_PROPIO = "1"          # en VTEX el vendedor "1" es la propia tienda


def consulta(etiqueta, *fq, por_pagina=50, rotar=0):
    """rotar=0: lista ordenada por descuento, se corta al bajar del mínimo.
    rotar=N: el orden no es fiable; cada vuelta lee la página 1 y N páginas más en rotación."""
    return {"etiqueta": etiqueta, "fq": list(fq), "por_pagina": por_pagina, "rotar": rotar}


def tipo_de(cat: str, nombre: str) -> str:
    """En las secciones de moda manda la categoría: 'CAMISA ... OXFORD' es ropa, no calzado.
    En el resto solo cuenta la primera palabra del nombre: ni un 'Soporte slide' ni una caja de
    '/Organización/Organizadores de zapatos/' son calzado, pero 'Zapato de seguridad' sí."""
    if "/accesorios/" in _norm(cat):
        return "excluir" if EXCLUIR.search(_norm(f"{cat} {nombre}")) else "otro"
    tipo = tipo_producto(cat) if MODA.search(_norm(cat)) else "otro"
    if tipo == "otro":
        tipo = tipo_producto("", (nombre.split() or [""])[0])
    if tipo != "otro" and EXCLUIR.search(_norm(nombre)):
        return "excluir"
    return tipo


def talla_de(item: dict) -> str:
    """Solo la talla, sin el color ni otros datos internos. '' si el producto no tiene."""
    for v in item.get("variations") or []:
        if re.search(r"talla|size", _norm(v)):
            x = item.get(v)
            return " ".join(str(t) for t in (x if isinstance(x, list) else [x]) if t)
    return ""


INTELIGENTE = _patron(config.PALABRAS_INTELIGENTE)


def permitida_promart(p: dict) -> bool:
    """Decide por la ruta de códigos de categoría que devuelve la tienda. Sin categoría, no pasa."""
    ruta = (p.get("categoriesIds") or [""])[0]
    if any(ruta.startswith(c) for c in config.PROMART_EXCLUIDAS):
        return False
    if any(ruta.startswith(c) for cs in config.PROMART_CATEGORIAS.values() for c in cs):
        return True
    return (any(ruta.startswith(c) for c in config.PROMART_SOLO_INTELIGENTE)
            and bool(INTELIGENTE.search(_norm(p.get("productName", "")))))


class TiendaVTEXPropia:
    def __init__(self, clave, nombre, base, consultas, sin_tallas=False, excluir_categorias=(),
                 permitida=None):
        self.clave, self.nombre = clave, nombre
        self.consultas = consultas
        self.sin_tallas = sin_tallas
        self.excluir_categorias = excluir_categorias
        self.permitida = permitida      # función producto -> bool; None: se aceptan todas
        self.cli = Cliente(nombre, base)
        self.cursores = {c["etiqueta"]: 1 for c in consultas}

    def ofertas_de(self, p: dict) -> list:
        cat = (p.get("categories") or [""])[0]
        nombre = p.get("productName", "")
        tipo = tipo_de(cat, nombre)
        if self.sin_tallas and tipo != "excluir":
            tipo = "otro"
        grupos, motivo = {}, ""
        for it in p.get("items", []):
            for s in it.get("sellers", []):
                co = s.get("commertialOffer", {})
                lp, pr = co.get("ListPrice") or 0, co.get("Price") or 0
                if pr <= 0 or pr >= lp or (1 - pr / lp) * 100 < config.MIN_DESCUENTO:
                    continue
                if str(s.get("sellerId")) != VENDEDOR_PROPIO:
                    motivo = motivo or f"vendedor {s.get('sellerName')}"
                    continue
                if (co.get("AvailableQuantity") or 0) <= 0:
                    motivo = motivo or "sin stock"
                    continue
                if (tipo == "excluir" or any(x in _norm(cat) for x in self.excluir_categorias)
                        or (self.permitida and not self.permitida(p))):
                    motivo = f"categoría {cat}"
                    continue
                talla = talla_de(it)
                if not talla_sirve(talla or _talla_de(it), tipo):
                    motivo = f"talla {talla or '?'} ({tipo})"
                    continue
                g = grupos.setdefault((pr, lp), [])
                if talla and talla not in g:
                    g.append(talla)
        if motivo and not grupos:
            log.debug("DESCARTADA %s | %s | %s", self.nombre, nombre, motivo)
        return [Oferta(tienda=self.nombre, nombre=nombre, url=p.get("link", ""), precio=pr,
                       precio_antes=lp, descuento=(1 - pr / lp) * 100, tallas=tallas,
                       id=str(p.get("productId", "")), imagen=imagen_de(p),
                       electro=es_electro(self.clave, (p.get("categoriesIds") or [""])[0]))
                for (pr, lp), tallas in grupos.items()]

    @staticmethod
    def _mejor(productos) -> float:
        """Mayor descuento de la página, sea del vendedor que sea (sirve para saber si seguir)."""
        d = [0.0]
        for p in productos:
            for it in p.get("items", []):
                for s in it.get("sellers", []):
                    co = s.get("commertialOffer", {})
                    lp, pr = co.get("ListPrice") or 0, co.get("Price") or 0
                    if 0 < pr < lp:
                        d.append((1 - pr / lp) * 100)
        return max(d)

    async def _pagina(self, c, pag, notificar):
        """Devuelve (mejor descuento, total de páginas)."""
        n = c["por_pagina"]
        r = await self.cli.get(API, params={"fq": c["fq"], "_from": pag * n, "_to": pag * n + n - 1,
                                            "O": "OrderByBestDiscountDESC"})
        productos = r.json() if r.status_code in (200, 206) else []
        m = re.search(r"/(\d+)$", r.headers.get("resources", ""))
        total = -(-int(m.group(1)) // n) if m else 1
        ofertas = [o for p in productos for o in self.ofertas_de(p)]
        for o in sorted(ofertas, key=lambda o: -o.descuento):
            await notificar(o)
        await asyncio.sleep(0.5)
        return self._mejor(productos), total

    async def _consulta(self, c, notificar):
        mejor, total = await self._pagina(c, 0, notificar)
        if not c["rotar"]:
            pag = 1
            while mejor >= config.MIN_DESCUENTO and pag < min(total, config.MAX_PAGINAS[self.clave]):
                mejor, _ = await self._pagina(c, pag, notificar)
                pag += 1
            return
        for _ in range(min(c["rotar"], total - 1)):
            pag = self.cursores[c["etiqueta"]]
            if pag >= total:
                pag = 1
            self.cursores[c["etiqueta"]] = pag + 1   # antes de pedirla: si falla, no se atasca
            await self._pagina(c, pag, notificar)

    async def buscar(self, notificar):
        fallas = 0
        for c in self.consultas:
            try:
                await self._consulta(c, notificar)
            except (httpx.HTTPError, ValueError) as e:   # una categoría caída no frena al resto
                fallas += 1
                log.warning("%s (%s): %s", self.nombre, c["etiqueta"], e)
                if fallas >= 3:
                    raise


def tommy():
    # Todo hombre (~1290 productos). El orden por descuento no es exacto: página 1 y rotación.
    return TiendaVTEXPropia("tommy", "Tommy Hilfiger", "https://pe.tommy.com",
                            [consulta("Hombre", "C:3", por_pagina=20, rotar=5)])


def plazavea():
    propio = f"sellerId:{VENDEDOR_PROPIO}"
    return TiendaVTEXPropia(
        "plazavea", "Plaza Vea", "https://www.plazavea.com.pe",
        [consulta("Ropa hombre", "C:/5022/5025/", propio, por_pagina=20, rotar=1),
         consulta("Calzado hombre", "C:/5226/5174/", propio, por_pagina=20, rotar=1)]
        + [consulta(nombre, f"C:{cat}", propio, por_pagina=30) for nombre, cat in (
            ("Tecnología", 678), ("Electrohogar", 679), ("Deportes", 1105), ("Juguetes", 922),
            ("Automotriz", 3253), ("Mejoramiento del hogar", 898), ("Librería", 666),
            ("Mascotas", 620))],
        excluir_categorias=("cuidado personal", "belleza", "menaje", "decohogar", "dormitorio"))


def promart():
    # Una consulta por ruta: si se juntan varias en un mismo fq, la API solo usa la última.
    # El orden por descuento no es exacto: página 1 y rotación.
    rutas = [r for rs in config.PROMART_CATEGORIAS.values() for r in rs] + config.PROMART_SOLO_INTELIGENTE
    rutas = [r for r in rutas if not any(r != x and r.startswith(x) for x in rutas)]   # sin repetir subcategorías
    return TiendaVTEXPropia(
        "promart", "Promart", "https://www.promart.pe",
        [consulta(r, f"C:{r}", f"sellerId:{VENDEDOR_PROPIO}", rotar=1) for r in rutas],
        permitida=permitida_promart)


def coolbox():
    return TiendaVTEXPropia("coolbox", "Coolbox", "https://www.coolbox.pe",
                            [consulta("Todo", f"sellerId:{VENDEDOR_PROPIO}")], sin_tallas=True)
