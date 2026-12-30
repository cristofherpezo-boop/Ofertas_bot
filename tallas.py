"""Clasifica productos y decide si una talla es la tuya."""
import re
import unicodedata

import config


def _norm(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return texto.lower()


def _patron(palabras):
    # palabra completa, admite plural (s/es): 'bota' -> bota/botas, no 'botella'
    return re.compile(r"\b(" + "|".join(re.escape(p) for p in palabras) + r")(s|es)?\b")


def es_electro(clave_tienda: str, codigo: str) -> bool:
    """¿El código de categoría que devuelve la tienda es de electrodomésticos?"""
    return (codigo or "").startswith(tuple(config.ELECTRO_CATEGORIAS.get(clave_tienda, ())))


EXCLUIR = _patron(["nino", "nina", "infantil", "bebe", "kids", "junior", "mujer", "dama",
                   "girl", "boy"])
CALZADO = _patron(["zapato", "zapatilla", "sandalia", "calzado", "pantufla", "bota", "botin",
                   "chancla", "slide", "mocasin", "oxford", "zueco", "chimpun", "mula"])
PANTALON = _patron(["pantalon", "jean", "jogger", "cargo", "chino", "bermuda", "short"])
ROPA = _patron(["ropa", "polo", "camisa", "camiseta", "polera", "casaca", "chompa", "hoodie",
                "sudadera", "boxer", "calzoncillo", "media", "pijama", "buzo", "chaleco",
                "abrigo", "tops", "t-shirt", "sweater", "bivid", "natacion", "ropa interior",
                "sueter", "cardigan", "overol", "traje de bano", "chaqueta", "parka"])


def tipo_producto(categoria: str, nombre: str = "") -> str:
    """Devuelve 'excluir', 'calzado', 'pantalon', 'ropa' u 'otro'."""
    cat = _norm(categoria)
    txt = cat + " | " + _norm(nombre)
    if CALZADO.search(txt):
        tipo = "calzado"
    elif PANTALON.search(txt):
        tipo = "pantalon"
    elif ROPA.search(txt):
        tipo = "ropa"
    else:
        return "otro"
    # Ropa/calzado de niños o mujer no te sirve. (Un globo o una laptop sí pasa como 'otro'.)
    if EXCLUIR.search(cat) or EXCLUIR.search(_norm(nombre)):
        return "excluir"
    return tipo


def _nums(t: str):
    out = []
    for x in re.findall(r"\d+(?:[.,]\d+)?", t):
        try:
            out.append(float(x.replace(",", ".")))
        except ValueError:
            pass
    return out


def talla_sirve(talla: str, tipo: str) -> bool:
    if tipo == "otro":
        return True
    t = (talla or "").upper().strip()
    letras = set(p for p in re.split(r"[\s/\-]+", t) if p)
    if tipo == "ropa":
        return bool(letras & config.TALLAS_ROPA) or t in config.TALLAS_ROPA
    if tipo == "pantalon":
        # 30, 30W, 30/32, 30X32, '... 30W X 30L'; también S/M en joggers y shorts
        if re.search(r"(^|[^\d.])30(\s*W|\s*/|\s*X|\s*$|\s)", t):
            return True
        return bool(letras & config.TALLAS_ROPA)
    if tipo == "calzado":
        nums = _nums(t)
        if not nums:
            return False
        if "US" in t:
            return any(f"{n:g}" in config.TALLAS_CALZADO_US for n in nums)
        objetivo = [float(x) for x in config.TALLAS_CALZADO_PE]
        if len(nums) >= 2 and re.search(r"\d\s*[/\-]\s*\d", t):  # rango 39/40, 40-41
            lo, hi = min(nums[:2]), max(nums[:2])
            return any(lo <= o <= hi for o in objetivo)
        return any(n in objetivo for n in nums)
    return False


def nivel(descuento: float) -> str:
    if descuento >= config.URGENTE:
        return "urgente"
    if descuento >= config.ALTO:
        return "alto"
    return "normal"
