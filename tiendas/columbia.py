"""Columbia (Shopify): colección 'sale' en JSON. Solo productos con la etiqueta 'Hombre'.
El precio, el precio anterior y el stock vienen por talla: no hace falta abrir fichas."""
import logging

import config
from avisos import Oferta
from red import Cliente
from tallas import talla_sirve, tipo_producto

log = logging.getLogger("columbia")
BASE = "https://columbia.pe"
RUTA = "/collections/sale/products.json"
POR_PAGINA = 250


def _num(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def ofertas_de(p: dict) -> list:
    """Ofertas de un producto, agrupando sus tallas con stock por precio."""
    if "Hombre" not in (p.get("tags") or []):
        return []
    tipo = tipo_producto(p.get("product_type") or "", p.get("title", ""))
    if tipo == "excluir":
        return []
    if tipo == "otro":            # polares, polerones...: las etiquetas de la tienda dicen qué es
        tags = p.get("tags") or []
        tipo = "calzado" if "Calzado" in tags else "ropa" if "Vestuario" in tags else "otro"
    grupos = {}
    for v in p.get("variants") or []:
        precio, antes = _num(v.get("price")), _num(v.get("compare_at_price"))
        if not v.get("available") or precio <= 0 or antes <= precio:
            continue
        if (1 - precio / antes) * 100 < config.MIN_DESCUENTO:
            continue
        talla = str(v.get("option1") or "")
        # el calzado de Columbia viene en tallas US (7, 7.5, 8...)
        if talla_sirve(f"US {talla}" if tipo == "calzado" else talla, tipo):
            g = grupos.setdefault((precio, antes), [])
            if tipo != "otro" and talla not in g:
                g.append(talla)
    imagen = ((p.get("images") or [{}])[0].get("src") or "")
    return [Oferta(tienda="Columbia", nombre=p.get("title", ""),
                   url=f"{BASE}/products/{p.get('handle', '')}", precio=precio, precio_antes=antes,
                   descuento=(1 - precio / antes) * 100, tallas=tallas, id=str(p.get("id", "")),
                   imagen=imagen)
            for (precio, antes), tallas in grupos.items()]


class Columbia:
    clave = "columbia"
    nombre = "Columbia"

    def __init__(self):
        self.cli = Cliente(self.nombre, BASE)

    async def buscar(self, notificar):
        ofertas = []
        for pag in range(1, config.MAX_PAGINAS[self.clave] + 1):
            r = await self.cli.get(RUTA, params={"limit": POR_PAGINA, "page": pag})
            productos = r.json().get("products") or []
            for p in productos:
                ofertas.extend(ofertas_de(p))
            if len(productos) < POR_PAGINA:
                break
        for o in sorted(ofertas, key=lambda o: -o.descuento):
            await notificar(o)
