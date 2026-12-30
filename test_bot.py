"""Pruebas con datos reales copiados de las tiendas (13 dic 2026). Ejecutar: python test_bot.py"""
import asyncio
import json

import httpx

from tallas import talla_sirve, tipo_producto, nivel
from tiendas.platanitos import leer_listado, leer_ficha
from tiendas import vtex

ok = fail = 0


def check(cond, msg):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("FALLA:", msg)


# --- tipos de producto ---
casos_tipo = [
    ("Hombres > Zapatos > Pantuflas", "Pantufla Caballero P Miky", "calzado"),
    ("Hombres > Ropa > Ropa interior", "Boxer pack x3", "ropa"),
    ("/HOMBRE/JEANS/REGULAR/", "Straight Regular Jeans", "pantalon"),
    ("/HOMBRE/POLERAS/ESTAMPADAS/", "Polera con estampado", "ropa"),
    ("/NIÑOS/NIÑO 2-8A/ROPA/POLOS Y CAMISAS/POLOS/", "Polo oversize", "excluir"),
    ("/MUJER/ROPA DE MATERNIDAD/", "MAMA Leggings", "excluir"),
    ("Mujeres > Zapatos > Zapatillas de moda", "Zapatilla urbana", "excluir"),
    ("Arte, artesanía y costura > Decoraciones y fuentes del partido > Globos",
     "Globo Metálico Letra T 35cm", "otro"),
    ("Tecnología > Computación", "Laptop 15 pulgadas", "otro"),
    ("Hogar > Cocina", "Botella térmica 1L", "otro"),
    ("Hombres > Zapatos > Sandalias", "Sandalia Hombre", "calzado"),
]
for cat, nom, esperado in casos_tipo:
    check(tipo_producto(cat, nom) == esperado, f"tipo {nom!r}: {tipo_producto(cat, nom)} != {esperado}")

# --- tallas ---
casos_talla = [
    ("S", "ropa", True), ("M", "ropa", True), ("L", "ropa", False), ("XS", "ropa", False),
    ("S/M", "ropa", True), ("XL", "ropa", False),
    ("30/32", "pantalon", True), ("29/32", "pantalon", False), ("32/32", "pantalon", False),
    ("Jeans Hombre Levi's 505 00505-2922 30W X 30L", "pantalon", True),
    ("Jeans Hombre Levi's 505 00505-2922 31W X 30L", "pantalon", False),
    ("Pantalón Hombre Levi's XX Chino Slim III 85227-0047 33W X 32L", "pantalon", False),
    ("30", "pantalon", True), ("M", "pantalon", True),
    ("40", "calzado", True), ("41", "calzado", False), ("40/41", "calzado", True),
    ("38/39", "calzado", False), ("39/40", "calzado", True), ("US 8", "calzado", True),
    ("US 7.5", "calzado", True), ("US 9", "calzado", False), ("40.5", "calzado", False),
    ("", "otro", True),
]
for t, tipo, esperado in casos_talla:
    check(talla_sirve(t, tipo) == esperado, f"talla {t!r} ({tipo}) -> {talla_sirve(t, tipo)}")

check(nivel(92) == "urgente" and nivel(85) == "alto" and nivel(72) == "normal", "niveles")

# --- Platanitos: tarjeta real del listado ---
CARD = '''<div class="nd-ct__item"><a href="/pe/producto/just4u-pantufla-caballero-p-miky-marron-fdvujao4rkiw" data-object-id="2025090121454904488"><section><div class="nd-ct__footer">
<div class="nd-ct__label-porc">-80%</div><p class="nd-ct__item-title"><label>JUST4U</label> Pantufla Caballero P Miky</p>
<div class="nd-ct__item-prices"><span class="price-current discount">S/ 9.90</span><span class="price-off">80%OFF</span><span class="price-old">S/ 49.90</span></div>
<span class="nd-ct__item-cart-btn js-add-cart-card" data-gtm_item_name="Pantufla Caballero P Miky" data-gtm_item_brand="JUST4U" data-gtm_item_category="Hombres &gt; Zapatos &gt; Pantuflas"></span></div></section></a></div>'''
listado, menor = leer_listado("<html><body>" + CARD + CARD + "</body></html>")
check(len(listado) == 1, "dedupe tarjetas repetidas")
p = listado[0]
check(p["descuento"] == 80 and p["precio"] == 9.90 and p["antes"] == 49.90, f"precios {p}")
check(p["categoria"] == "Hombres > Zapatos > Pantuflas", "categoría")

# --- Platanitos: ficha real ---
FICHA = '''<script type="application/ld+json">{"@type":"Product","offers":{"availability":"https://schema.org/InStock"}}</script>
<select class="form-control" id="sizes_product"><option value="0"></option>
<option value="1" data-stock="9" data-talla="38/39">38/39</option>
<option value="2" data-stock="7" data-talla="40/41">40/41</option>
<option value="3" data-stock="0" data-talla="42/43">42/43</option></select>'''
tallas, hay_sel, stock = leer_ficha(FICHA)
check(tallas == ["38/39", "40/41"] and hay_sel and stock, f"ficha {tallas}")
check([t for t in tallas if talla_sirve(t, "calzado")] == ["40/41"], "talla 40 en 40/41")

# --- VTEX (H&M) con respuesta simulada, datos reales ---
def sku(talla, lp, pr, q):
    return {"variations": ["Talla Hombre"], "Talla Hombre": [talla], "name": talla,
            "sellers": [{"commertialOffer": {"ListPrice": lp, "Price": pr, "AvailableQuantity": q}}]}


PRODUCTOS = [
    {"productId": "1", "productName": "Polera Loose Fit", "link": "https://pe.hm.com/x/p",
     "categories": ["/HOMBRE/POLERAS/SIN CAPUCHA/"],
     "items": [sku("S", 109, 10.9, 10), sku("M", 109, 10.9, 0), sku("L", 109, 10.9, 5)]},
    {"productId": "2", "productName": "Straight Regular Jeans", "link": "https://pe.hm.com/y/p",
     "categories": ["/HOMBRE/JEANS/REGULAR/"],
     "items": [sku("30/32", 99.95, 25, 3), sku("32/32", 99.95, 25, 9)]},
    {"productId": "3", "productName": "Polo niño", "link": "https://pe.hm.com/z/p",
     "categories": ["/NIÑOS/NIÑO 2-8A/ROPA/"], "items": [sku("S", 50, 5, 9)]},
    {"productId": "4", "productName": "Pantalón cargo", "link": "https://pe.hm.com/w/p",
     "categories": ["/HOMBRE/PANTALONES/CARGO/"], "items": [sku("S", 159, 109, 99)]},
]


def manejador(req: httpx.Request):
    desde = int(req.url.params.get("_from", 0))
    return httpx.Response(200, json=PRODUCTOS if desde == 0 else [])


async def probar_vtex():
    t = vtex.hm()
    t.cli.http = httpx.AsyncClient(base_url=t.base, transport=httpx.MockTransport(manejador))
    recibidas = []

    async def notificar(o):
        recibidas.append(o)

    await t.buscar(notificar)
    return recibidas


rec = asyncio.run(probar_vtex())
nombres = [(o.nombre, o.tallas, round(o.descuento)) for o in rec]
check(("Polera Loose Fit", ["S"], 90) in nombres, f"polera S 90% {nombres}")
check(("Straight Regular Jeans", ["30/32"], 75) in nombres, f"jean 30 75% {nombres}")
check(len(rec) == 2, f"solo 2 ofertas válidas (niño y 31% fuera): {nombres}")
check(rec[0].descuento >= rec[1].descuento, "la más alta primero")

# --- No repetir avisos + link visible ---
import os, tempfile
from avisos import Oferta, Vistos, texto

ruta = os.path.join(tempfile.mkdtemp(), "v.json")
v = Vistos(ruta)
o1 = Oferta("Platanitos", "Globo Letra T", "https://x/a", 5.0, 45.0, 89, [], id="A")
v.marcar(o1)
check(not Vistos(ruta).es_nueva(o1), "no repetir en la siguiente búsqueda (aunque se reinicie)")
o2 = Oferta("Platanitos", "Globo  letra t", "https://x/b", 5.0, 45.0, 89, [], id="B")
check(not v.es_nueva(o2), "mismo producto con otro link no se repite")
o3 = Oferta("Platanitos", "Globo Letra T", "https://x/a", 3.0, 45.0, 93, [], id="A")
check(v.es_nueva(o3), "sí avisa si el precio baja más")
check("👉 https://x/a" in texto(o1), "link visible en el mensaje")

# --- Filtro de maquillaje (pasa por notificar() de main.py) ---
import main
from tallas import _norm


class TiendaFalsa:
    nombre, clave = "Falsa", "falsa"

    async def buscar(self, notificar):
        for n in ["SYBILLA Brocha de Maquillaje", "Máscara de Pestañas Negra", "Set 3 Labiales",
                  "Zapatillas Urbanas Hombre"]:
            await notificar(Oferta("Falsa", n, f"https://x/{n}", 10.0, 100.0, 90, ["40"], id=n))


class TelegramFalso:
    def __init__(self):
        self.enviadas = []

    async def oferta(self, o):
        self.enviadas.append(o.nombre)


async def probar_filtro():
    tg = TelegramFalso()
    vf = Vistos(os.path.join(tempfile.mkdtemp(), "v.json"))
    await main.vigilar(TiendaFalsa(), tg, vf, asyncio.Lock(), True)
    return tg.enviadas


enviadas = asyncio.run(probar_filtro())
check("SYBILLA Brocha de Maquillaje" not in enviadas, f"brocha SYBILLA no pasa: {enviadas}")
check(enviadas == ["Zapatillas Urbanas Hombre"], f"solo pasan las zapatillas: {enviadas}")

for nombre, bloquea in [("CRATE & BARREL Cuchillo Caesna De Mesa", True), ("MICA Bola Árbol Navidad Clásica 9cm", True),
                       ("BASEMENT HOME Cojín De Sala Lumbar", True), ("Fuente de servir de vidrio", True),
                       ("Fuente de Poder 650W 80 Plus", False), ("Bandeja de papel para impresora", False),
                       ("Polo Manga Corta Hombre", False), ("Polo Navidad Hombre", False),
                       ("Camiseta Copa América Hombre", False), ("Set 4 Copas de Vino Cristal", True),
                       ("Luces Navidad 100 Led", True), ("Árbol de Navidad 1.8m", True),
                       ("MICA Luces para Árbol Navidad 100 Led 5m", True)]:
    check(bool(main.EXCLUIR.search(_norm(nombre))) == bloquea, f"filtro de palabras: {nombre}")

# --- Marathon ---
from tiendas.marathon import descuento_de, leer_tallas
pm = {"price": {"value": 229}, "marketingPromotion": {"enabledPromotion": {
    "discount": 70, "priceWithDiscount": {"value": 68.7}}}}
f, a, d = descuento_de(pm)
check(round(d) == 70 and f == 68.7 and a == 229, "marathon descuento")
SEL = '''<ul class="hidden"><li data-url="/pe/x/p/11080633011" data-selected="false">6</li>
<li data-url="/pe/x/p/11080633015" data-selected="false">8</li><li data-url="/pe/x/p/1" data-selected="false">9</li></ul>'''
tl = leer_tallas(SEL)
check(tl == ["6", "8", "9"], f"marathon tallas {tl}")
check([t for t in tl if talla_sirve(f"US {t}", "calzado")] == ["8"], "marathon US 8")

# --- Ripley ---
from tiendas.ripley import tallas_de_ficha, url_producto
nd = {"props": {"pageProps": {"detailProps": {"data": {"product": {"variants": [
    {"statusUI": "Sin stock", "notSelectable": True, "definingAttribute": [{"identifier": "talla_ropa", "value": "28"}]},
    {"statusUI": "Disponible", "notSelectable": False, "definingAttribute": [{"identifier": "talla_ropa", "value": "30"}, {"identifier": "color_80", "value": "Negro"}]},
    {"statusUI": "Disponible", "notSelectable": False, "definingAttribute": [{"identifier": "talla_ropa", "value": "32"}]},
]}}}}}}
html_r = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(nd)}</script>'
tr = tallas_de_ficha(html_r)
check(tr == ["30", "32"], f"ripley tallas {tr}")
check([t for t in tr if talla_sirve(t, "pantalon")] == ["30"], "ripley pantalón 30")
check(url_producto({"name": "JEANS HOMBRE INDEX WIDE", "parentProductID": "2016367948549"})
      == "https://simple.ripley.com.pe/jeans-hombre-index-wide-2016367948549", "ripley url")

# --- Falabella ---
from tiendas.falabella import precios, tallas_disponibles
fr = {"prices": [{"crossed": False, "price": ["29.93"], "type": "internetPrice"},
                 {"crossed": False, "price": ["9.90"], "type": "cmrPrice"},
                 {"crossed": True, "price": ["119.90"], "type": "normalPrice"}],
      "variants": [{"type": "COLOR", "options": [{"sizes": [
          {"value": "S", "available": True}, {"value": "M", "available": False},
          {"value": "L", "available": True}]}]}]}
f, a, d = precios(fr)
check(f == 29.93 and a == 119.90 and round(d) == 75, f"falabella precio sin CMR {f} {a} {d}")
tf, hay = tallas_disponibles(fr)
check(tf == ["S", "L"] and hay, f"falabella tallas {tf}")
check([t for t in tf if talla_sirve(t, "ropa")] == ["S"], "falabella S")

# --- Imagen del producto en cada tienda ---
from tiendas.falabella import imagen_de as img_falabella
from tiendas.marathon import imagen_de as img_marathon
from tiendas.ripley import imagen_de as img_ripley

IMG_VTEX = "https://hmperu.vteximg.com.br/arquivos/ids/6986611/x.jpg?v=639318101081870000"
check(vtex.imagen_de({"items": [{"images": [{"imageUrl": IMG_VTEX}, {"imageUrl": "otra"}]}]})
      == IMG_VTEX, "imagen vtex")
PRODUCTOS[0]["items"][0]["images"] = [{"imageUrl": IMG_VTEX}]
check([o.imagen for o in asyncio.run(probar_vtex())] == [IMG_VTEX, ""], "imagen vtex llega a la oferta")

IMG_PLAT = "https://d3fvqmu2193zmz.cloudfront.net/ProductCatalog/500x500/C27XKTBZELPWM.webp"
CARD_IMG = CARD.replace("<section>", f'''<section><img class="nd-ct__img-event" src="https://x/evento.webp"/>
<img class="swiper-lazy nd-ct__img" src="{IMG_PLAT}"/>''')
check(leer_listado(CARD_IMG)[0][0]["imagen"] == IMG_PLAT, "imagen platanitos")
check(p["imagen"] == "", "platanitos sin imagen")

check(img_marathon({"images": [{"format": "thumbnail", "url": "//media.marathon.store/t.jpg"},
                               {"format": "product", "url": "//media.marathon.store/p.jpg"}]})
      == "https://media.marathon.store/p.jpg", "imagen marathon")
IMG_FAL = "https://media.falabella.com.pe/falabellaPE/882393781_1/public"
check(img_falabella({"mediaUrls": [IMG_FAL, "otra"]}) == IMG_FAL, "imagen falabella/tottus")
check(img_ripley({"primaryImage": "//home.ripley.com.pe/a.jpg"}) == "https://home.ripley.com.pe/a.jpg",
      "imagen ripley")
check([f({}) for f in (vtex.imagen_de, img_marathon, img_falabella, img_ripley)] == [""] * 4,
      "sin imagen no falla")

# --- sendPhoto y respaldo a sendMessage ---
import contextlib, io, logging, re
import config
import avisos
from PIL import Image
from avisos import Telegram, _largo, a_jpg, pie_de_foto


def imagen_prueba(formato="WEBP", modo="RGBA", tam=(2000, 1000)):
    b = io.BytesIO()
    Image.new(modo, tam).save(b, formato)       # RGBA vacío = todo transparente
    return b.getvalue()


def enviar_prueba(oferta, estado_foto=200, simular=False, web=None):
    """Devuelve ([(método, datos)], salida de consola) sin llamar a Telegram ni a las tiendas."""
    llamadas = []
    web = web or (lambda req: httpx.Response(200, content=imagen_prueba()))

    def telegram_falso(req):
        metodo = req.url.path.split("/")[-1]
        llamadas.append((metodo, req.content if metodo == "sendPhoto" else json.loads(req.content)))
        return httpx.Response(estado_foto if metodo == "sendPhoto" else 200, json={})

    previo = config.TELEGRAM_TOKEN, config.TELEGRAM_CHAT_ID
    config.TELEGRAM_TOKEN, config.TELEGRAM_CHAT_ID = "123:FALSO", "1"
    logging.disable(logging.CRITICAL)
    salida = io.StringIO()
    try:
        tg = Telegram(simular=simular)
        tg.http = httpx.AsyncClient(transport=httpx.MockTransport(telegram_falso))
        tg.web = httpx.AsyncClient(transport=httpx.MockTransport(web))
        with contextlib.redirect_stdout(salida):
            asyncio.run(tg.oferta(oferta))
    finally:
        logging.disable(logging.NOTSET)
        config.TELEGRAM_TOKEN, config.TELEGRAM_CHAT_ID = previo
    return llamadas, salida.getvalue()


of = Oferta("H&M", "Polera <Loose>", "https://x/p", 10.0, 40.0, 75, ["S"], id="1", imagen=IMG_VTEX)
ll, _ = enviar_prueba(of)
check([m for m, _ in ll] == ["sendPhoto"], f"con imagen usa solo sendPhoto: {ll}")
cuerpo = ll[0][1]


def campo(nombre):
    m = re.search(rb'name="' + nombre + rb'"\r\n\r\n(.*?)\r\n--', cuerpo, re.S)
    return m.group(1).decode() if m else None


check(campo(b"caption") == texto(of) and campo(b"parse_mode") == "HTML"
      and campo(b"disable_notification") == "true", "datos de sendPhoto")
check(b'name="photo"; filename="foto.jpg"' in cuerpo and b"\xff\xd8\xff" in cuerpo, "la foto va como archivo JPG")
ll, _ = enviar_prueba(of, estado_foto=400)
check([m for m, _ in ll] == ["sendPhoto", "sendMessage"], f"si la foto falla, va el texto: {ll}")
check(ll[-1][1]["text"] == texto(of) and ll[-1][1]["disable_notification"] is True, "texto de respaldo")
for caso, web in [
    ("403 al descargar", lambda req: httpx.Response(403)),
    ("no es una imagen", lambda req: httpx.Response(200, content=b"<html>bloqueado</html>")),
    ("más de 5 MB", lambda req: httpx.Response(200, content=b"x" * (avisos.MAX_BYTES_IMAGEN + 1))),
]:
    ll, _ = enviar_prueba(of, web=web)
    check([m for m, _ in ll] == ["sendMessage"] and ll[0][1]["text"] == texto(of), f"respaldo a texto: {caso}")


async def web_lenta(req):
    await asyncio.sleep(5)
    return httpx.Response(200, content=imagen_prueba())


avisos.ESPERA_IMAGEN = 0.05
ll, _ = enviar_prueba(of, web=web_lenta)
avisos.ESPERA_IMAGEN = 10
check([m for m, _ in ll] == ["sendMessage"], "respaldo a texto: descarga lenta")

for formato, modo in [("WEBP", "RGBA"), ("PNG", "P"), ("PNG", "LA"), ("JPEG", "CMYK"), ("JPEG", "RGB")]:
    with Image.open(io.BytesIO(a_jpg(imagen_prueba(formato, modo)))) as j:
        check((j.format, j.mode, j.size) == ("JPEG", "RGB", (1280, 640)), f"a_jpg {formato} {modo}: {j}")
with Image.open(io.BytesIO(a_jpg(imagen_prueba()))) as j:
    check(min(j.getpixel((5, 5))) > 250, "lo transparente queda blanco")
with Image.open(io.BytesIO(a_jpg(imagen_prueba(tam=(300, 200))))) as j:
    check(j.size == (300, 200), "no agranda imágenes chicas")

ll, _ = enviar_prueba(o1)
check([m for m, _ in ll] == ["sendMessage"], "sin imagen usa sendMessage")
ll, salida = enviar_prueba(of, simular=True)
check(not ll and IMG_VTEX in salida, "simular muestra la imagen en consola")
larga = Oferta("H&M", "Polera & <b> 🔥 " * 200, "https://x/p", 10.0, 40.0, 75, ["S"], imagen=IMG_VTEX)
pie = pie_de_foto(larga)
check(_largo(pie) <= 1024 and "👉 https://x/p" in pie and "…" in pie, f"pie recortado: {_largo(pie)}")

# --- Columbia (Shopify) ---
import config
from tiendas.columbia import ofertas_de


def variante(talla, precio, antes, hay=True):
    return {"option1": talla, "price": f"{precio:.2f}", "compare_at_price": antes and f"{antes:.2f}",
            "available": hay}


col_ropa = {"id": 1, "title": "Polar Hombre Basin Trail III", "handle": "polar-basin", "product_type": "Polares",
            "tags": ["Hombre", "Vestuario"], "images": [{"src": "https://cdn.shopify.com/a.jpg"}],
            "variants": [variante("S", 60, 200), variante("M", 60, 200, hay=False), variante("L", 60, 200),
                         variante("XS", 150, 200)]}
oc = ofertas_de(col_ropa)
check([(o.tallas, round(o.descuento), o.url, o.imagen) for o in oc]
      == [(["S"], 70, "https://columbia.pe/products/polar-basin", "https://cdn.shopify.com/a.jpg")],
      f"columbia ropa: talla S con stock, sin L ni M agotada: {oc}")
col_zap = {**col_ropa, "title": "Zapatillas Hombre Peakfreak", "product_type": "Zapatillas", "tags": ["Hombre", "Calzado"],
           "variants": [variante("8", 50, 200), variante("9", 50, 200), variante("7.5", 50, None)]}
check([o.tallas for o in ofertas_de(col_zap)] == [["8"]], "columbia calzado en talla US")
check(ofertas_de({**col_ropa, "tags": ["Mujer", "Vestuario"]}) == [], "columbia sin etiqueta Hombre")
col_mochila = {**col_ropa, "title": "Mochila Atlas", "product_type": "Mochilas", "tags": ["Hombre", "Accesorios"],
               "variants": [variante("O/S", 30, 120)]}
check([o.tallas for o in ofertas_de(col_mochila)] == [[]], "columbia accesorio sin talla")

# --- Renzo Costa (VTEX sin orden exacto: recorre todas las páginas) ---
PAGINAS_RC = [
    [{"productId": "10", "productName": "Casaca de cuero", "link": "https://rc/a/p", "categories": ["/OUTLET/Hombre/Casacas/"],
      "items": [sku("M", 100, 80, 5)]}],
    [{"productId": "11", "productName": "Casaca bomber", "link": "https://rc/b/p", "categories": ["/OUTLET/Hombre/Casacas/"],
      "items": [sku("M", 100, 25, 5)]}],
]


async def probar_renzo():
    t = vtex.renzocosta()
    pedidos = []

    def manejador_rc(req):
        pedidos.append(str(req.url))
        n = int(req.url.params["_from"]) // vtex.POR_PAGINA
        return httpx.Response(200, json=PAGINAS_RC[n] if n < len(PAGINAS_RC) else [])

    t.cli.http = httpx.AsyncClient(base_url=t.base, transport=httpx.MockTransport(manejador_rc))
    rec = []

    async def notificar(o):
        rec.append(o)

    await t.buscar(notificar)
    return rec, pedidos


rec_rc, ped_rc = asyncio.run(probar_renzo())
check([o.nombre for o in rec_rc] == ["Casaca bomber"], f"renzo: sigue tras una página sin ofertas: {rec_rc}")
check("/outlet/hombre?" in ped_rc[0] and "map=c%2Cc" in ped_rc[0], f"renzo ruta {ped_rc[0]}")

# --- Tottus Ropa Hombre (web propia, mismo formato que Falabella) ---
from tiendas.falabella import tottus as tienda_tottus, tottus_ropa
prod_tottus = {"productId": "153542022", "displayName": "Polo Manga Corta Hombre", "brand": "REDWOOD",
               "url": "https://www.tottus.com.pe/tottus-pe/articulo/153542022/polo", "sellerId": "TOTTUS_PERU",
               "sellerName": "Tottus", "mediaUrls": ["https://media.tottus.com.pe/tottusPE/43675048_1/public"],
               "prices": [{"type": "internetPrice", "crossed": False, "price": ["14.90"]},
                          {"type": "normalPrice", "crossed": True, "price": ["49.90"]}],
               "variants": [{"type": "COLOR", "options": [{"sizes": [{"value": "M", "available": True},
                                                                   {"value": "L", "available": True}]}]}]}


async def probar_tottus(fabrica):
    t = fabrica()
    pedidos = []

    def manejador_t(req):
        pedidos.append(req.url)
        res = [prod_tottus] if req.url.host == "www.tottus.com.pe" else []
        nd = {"props": {"pageProps": {"results": res, "pagination": {"count": len(res), "perPage": 48}}}}
        return httpx.Response(200, text=f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(nd)}</script>')

    t.cli.http = httpx.AsyncClient(base_url="https://www.falabella.com.pe", transport=httpx.MockTransport(manejador_t))
    rec = []

    async def notificar(o):
        rec.append(o)

    await t.buscar(notificar)
    return rec, pedidos


rec_t, ped_t = asyncio.run(probar_tottus(tottus_ropa))
check([(o.tienda, o.nombre, o.tallas, round(o.descuento), o.imagen) for o in rec_t]
      == [("Tottus", "REDWOOD Polo Manga Corta Hombre", ["M"], 70, prod_tottus["mediaUrls"][0])], f"tottus ropa hombre {rec_t}")
web_t = [u for u in ped_t if u.host == "www.tottus.com.pe"]
check(len(web_t) == 1 and "f.derived.variant.sellerId" not in web_t[0].params, f"tottus.com.pe sin filtro de vendedor: {web_t}")
_, ped_t2 = asyncio.run(probar_tottus(tienda_tottus))
check(ped_t2 and all(u.host != "www.tottus.com.pe" and "f.derived.variant.sellerId" in u.params for u in ped_t2),
      "Tottus en falabella.com.pe sigue aparte y filtrando por vendedor")
check(config.INTERVALOS["tottusropa"] == 300 and config.INTERVALOS["tottus"] == 1800, "intervalos de Tottus")

# --- GAP (Magento) ---
from tiendas.gap import leer_listado as gap_listado, tallas_de_ficha as gap_tallas
TARJETA_GAP = """<li class="item product product-item"><div class="product-item-info">
<img class="product-image-photo" src="https://www.gap.com.pe/media/catalog/product/8/7/873693_gp00_1_1.jpg?width=348"/>
<a class="product-item-link" href="https://www.gap.com.pe/jean-slim-soft-hombre-873693-gp00"> Jean Slim Soft Hombre </a>
<div class="price-box price-final_price" data-product-id="3078203"><span class="normal-price special">
<span class="price-wrapper" data-price-amount="69.9" data-price-type="finalPrice"><span class="price">S/ 69.90</span></span></span>
<span class="old-price"><span class="price-wrapper" data-price-amount="279" data-price-type="oldPrice"><span class="price">S/ 279.00</span></span></span>
</div></div></li>"""
lg, sig_g = gap_listado(f"<ul>{TARJETA_GAP}{TARJETA_GAP}</ul><li class='pages-item-next'></li>")
check(len(lg) == 1 and sig_g, "gap dedupe y página siguiente")
check((lg[0]["nombre"], lg[0]["precio"], lg[0]["antes"], round(lg[0]["descuento"]), lg[0]["id"])
      == ("Jean Slim Soft Hombre", 69.9, 279.0, 75, "3078203") and lg[0]["imagen"].endswith("width=348"), f"gap tarjeta {lg}")


def cfg_gap(pid, codigo, opciones):
    return {"attributes": {"666": {"code": codigo, "label": "Tallas", "options": [
        {"label": e, "products": ["1"] if hay else []} for e, hay in opciones]}}, "productId": pid}


principal = json.dumps(cfg_gap("3078203", "size_pants", [("29-30", True), ("30-30", True), ("30-32", False)]))
relacionado = json.dumps(cfg_gap("999", "size_pants", [("30-32", True)]))
FICHA_GAP = ('<script type="text/x-magento-init">{"[data-role=swatch-options]": '
             '{"Magento_Swatches/js/swatch-renderer": {"jsonConfig": ' + principal + '}}}</script>'
             '<script>{"jsonConfig": ' + relacionado + '}</script>')
tg = gap_tallas(FICHA_GAP, "3078203")
check(tg == ["29W X 30L", "30W X 30L"], f"gap tallas con stock del producto (no de los relacionados): {tg}")
check([t for t in tg if talla_sirve(t, "pantalon")] == ["30W X 30L"], "gap cintura 30")
check(gap_tallas(FICHA_GAP, "1") is None, "gap ficha sin configuración")
check(gap_tallas('{"jsonConfig": ' + json.dumps(cfg_gap("5", "size_clothes", [("S", True), ("M", False)])) + '}', "5") == ["S"],
      "gap tallas de ropa")

# --- Tommy, Plaza Vea, Promart y Coolbox (VTEX, solo vendedor propio) ---
from tiendas import vtex_propia as vp
from tiendas import nike as nk

for cat, nom, esperado in [
    ("/Hombre/Ropa/Camisas/", "CAMISA M/L M TOMMY STRETCH OG OXFORD LS R TH", "ropa"),
    ("/Hombre/Calzado/Zapatillas/", "ZAPATILLAS IM TUSCAN 14 TH", "calzado"),
    ("/Hombre/Ropa/Jeans/", "JEAN ARLO SLIM BI0152 TH", "pantalon"),
    ("/Hombre/Accesorios/Medias/", "MEDIAS TH", "otro"),
    ("/Vestuario/Ropa Bebé Niño/Polos y Camisas Bebé Niño/", "Polo Manga Larga de Rayas", "excluir"),
    ("/Deportes/Accesorios deportivos/", "Polo Deportivo Mujer", "excluir"),
    ("/Ferretería/Accesorios de fijación/Tornillos para madera/", "Tornillo Cabeza Phillips", "otro"),
    ("/Tecnología/Audio/Parlantes/", "Soporte slide para parlante", "otro"),
    ("/Organización/Organizadores de zapatos/", "Caja organizadora de tela Grande 31x31", "otro"),
    ("/Ferretería/Seguridad/", "Zapato de seguridad T40", "calzado"),
]:
    check(vp.tipo_de(cat, nom) == esperado, f"tipo_de {nom!r}: {vp.tipo_de(cat, nom)} != {esperado}")


def vprod(pid, nombre, cat, *skus):
    items = []
    for talla, antes, precio, stock, vendedor in skus:
        it = {"name": nombre, "images": [{"imageUrl": f"https://img/{pid}.jpg"}], "sellers": [
            {"sellerId": vendedor, "sellerName": vendedor,
             "commertialOffer": {"ListPrice": antes, "Price": precio, "AvailableQuantity": stock}}]}
        if talla:
            it.update({"variations": ["Talla", "Color"], "Talla": [talla], "Color": ["S"]})
        items.append(it)
    return {"productId": pid, "productName": nombre, "categories": [cat], "link": f"https://t/{pid}/p", "items": items}


PARLANTE = vprod("1", "Parlante RED BULL SK400", "/Tecnología/Audio/Parlantes/", ("", 1399.0, 299.0, 3, "1"))
vea = vp.plazavea()
o = vea.ofertas_de(PARLANTE)
check([(x.precio, x.precio_antes, round(x.descuento), x.tallas, x.imagen) for x in o]
      == [(299.0, 1399.0, 79, [], "https://img/1.jpg")], f"plazavea parlante {o}")
ZAP = "Zapatillas Deportivas arcos SINGULAR Hombre"
o = vea.ofertas_de(vprod("2", ZAP, "/Calzado/Hombre/Zapatillas Deportivas Hombre/", ("41", 100, 20, 5, "1"),
                         ("40", 100, 20, 5, "1"), ("39", 100, 20, 5, "1")))
check([x.tallas for x in o] == [["40"]], f"plazavea calzado 40 {o}")
CAT_POLO = "/Vestuario/Ropa Hombre/Polos Hombre/"
for motivo, p in [
    ("otro vendedor", vprod("3", "Parlante", "/Tecnología/Audio/", ("", 100, 10, 5, "Tecnodrome"))),
    ("sin stock", vprod("4", "Parlante", "/Tecnología/Audio/", ("", 100, 10, 0, "1"))),
    ("precio 0", vprod("5", "Cortador", "/Tecnología/Audio/", ("", 0.0, 0.0, 15, "1"))),
    ("menos de 70 %", vprod("6", "Vinera", "/Electrohogar/", ("", 100, 32, 5, "1"))),
    ("talla L (color 'S' no cuenta)", vprod("7", "Polo Manga Corta", CAT_POLO, ("L", 100, 10, 5, "1"))),
    ("mujer", vprod("8", "Zapatillas kitty Mujer", "/Calzado/Mujer/", ("40", 100, 10, 5, "1"))),
    ("cuidado personal", vprod("9", "Secadora", "/Electrohogar/Cuidado Personal/", ("", 100, 10, 5, "1"))),
]:
    check(vea.ofertas_de(p) == [], f"plazavea debe descartar: {motivo}")
o = vp.tommy().ofertas_de(vprod("10", "JEAN RYAN SLIM", "/Hombre/Ropa/Jeans/", ("30/32", 400, 100, 5, "1"), ("32/32", 400, 100, 5, "1")))
check([x.tallas for x in o] == [["30/32"]], "tommy cintura 30")
o = vp.tommy().ofertas_de(vprod("11", "CORREA TH", "/Hombre/Accesorios/Correas/", ("95", 200, 50, 5, "1")))
check([x.tallas for x in o] == [["95"]], "tommy accesorio sin filtro de talla")
check(len(vp.coolbox().ofertas_de(vprod("12", "Zapatilla smart", "/Moda/", ("", 100, 10, 5, "1")))) == 1, "coolbox sin filtro de talla")


async def probar_propia(tienda, vueltas, pagina):
    pedidas = []

    def manejar(req):
        n = int(req.url.params["_from"]) // (int(req.url.params["_to"]) - int(req.url.params["_from"]) + 1)
        pedidas.append((tuple(req.url.params.get_list("fq")), n))
        return pagina(req, n)
    tienda.cli.http = httpx.AsyncClient(base_url="https://t", transport=httpx.MockTransport(manejar))
    enviadas = []

    async def notificar(of):
        enviadas.append(of)
    real, vp.asyncio.sleep = asyncio.sleep, (lambda s: real(0))
    try:
        for _ in range(vueltas):
            await tienda.buscar(notificar)
    finally:
        vp.asyncio.sleep = real
    return pedidas, enviadas


def pmprod(pid, nombre, ruta, vendedor="1"):
    return {**vprod(pid, nombre, "/x/", ("", 100, 10, 5, vendedor)), "categoriesIds": [ruta, "/x/"]}


pm = vp.promart()
for nom, ruta, pasa in [
    ("Televisor 55", "/804/806/1149/", True), ("Laptop", "/804/837/844/", True),
    ("Refrigeradora", "/599/603/814/", True), ("Aspiradora", "/599/602/611/", True),
    ("Silla Gamer", "/890/391/1255/", True), ("Colchón Queen", "/1075/1078/1085/", True),
    ("Foco LED", "/18/300/307/", True), ("Cámara de seguridad", "/653/982/984/", True),
    ("Enchufe Inteligente", "/653/655/993/", True), ("Timbre Wifi", "/653/982/671/", True),
    ("Enchufe Schuko", "/653/655/993/", False), ("Detector de humo", "/653/982/1031/", False),
    ("Tornillo", "/16/1/575/", False), ("Cerradura Inteligente", "/16/456/566/", False),
    ("Tubo", "/629/634/650/", False), ("Cemento", "/15/180/", False), ("Látex", "/19/353/", False),
    ("Toallero Smart", "/687/1555/1558/", False), ("Porcelanato", "/21/156/", False),
    ("Secadora de cabello", "/599/1171/1174/", False), ("Edredón", "/1075/1067/1071/", False),
    ("Televisor sin categoría", "", False), ("Código parecido", "/180/1/", False),
]:
    check(bool(pm.ofertas_de(pmprod("p", nom, ruta))) == pasa, f"promart {nom} {ruta}: debe {'pasar' if pasa else 'descartarse'}")
check(pm.ofertas_de(pmprod("p", "Televisor", "/804/806/1149/", "otro")) == [], "promart sin marketplace")
check(len(vp.coolbox().ofertas_de(pmprod("c", "Tornillo", "/16/1/575/"))) == 1, "coolbox sigue con toda la tienda")


def paginas_promart(req, n):
    return httpx.Response(206, headers={"resources": "0-49/200"}, json=[pmprod(f"t{n}", "Tornillo", "/16/1/575/"),
                                                                        pmprod(f"v{n}", "Televisor", "/804/806/1149/")])


ped, env = asyncio.run(probar_propia(vp.promart(), 1, paginas_promart))
RUTAS_PM = ["/804/", "/599/", "/890/", "/1075/1077/", "/1075/1078/", "/1075/1823/", "/1075/1830/", "/18/",
            "/653/655/", "/653/982/", "/653/998/"]
check(ped == [((f"C:{r}", "sellerId:1"), n) for r in RUTAS_PM for n in (0, 1)], f"promart una consulta por ruta, página 1 y rotación: {ped}")
check({o.id for o in env} == {"v0", "v1"}, f"promart solo categorías permitidas {[o.id for o in env]}")

ped, _ = asyncio.run(probar_propia(vp.tommy(), 2, lambda req, n: httpx.Response(
    206, headers={"resources": "0-19/150"}, json=[vprod("a", "POLO", "/Hombre/Ropa/Polos/", ("M", 100, 70, 5, "1"))])))
check([n for _, n in ped] == [0, 1, 2, 3, 4, 5, 0, 6, 7, 1, 2, 3], f"tommy página 1 y rotación: {[n for _, n in ped]}")

ped, env = asyncio.run(probar_propia(vp.plazavea(), 1, lambda req, n: httpx.Response(500) if "C:679" in req.url.params.get_list("fq")
    else httpx.Response(206, headers={"resources": "0-0/1"}, json=[PARLANTE] if "C:678" in req.url.params.get_list("fq") else [])))
check([o.id for o in env] == ["1"] and ped[-1][0][0] == "C:620", "plazavea: una categoría caída no frena al resto")

# --- Palabras de vajilla: no se aplican a electrodomésticos ---
async def pasa_filtro(oferta, clave_tienda="x"):
    class T:
        clave = nombre = clave_tienda

        async def buscar(self, notificar):
            await notificar(oferta)

    class V:
        def es_nueva(self, o): return True
        def marcar(self, o): pass

    class G:
        n = 0
        async def oferta(self, o): self.n += 1
    g = G()
    await main.vigilar(T(), g, V(), asyncio.Lock(), True)
    return g.n == 1

for tienda, nom, ruta, pasa in [
    (vp.promart(), "Olla Arrocera Thomas", "/599/602/616/", True),
    (vp.promart(), "Licuadora Taurus - Vasos de 600ml", "/599/602/615/", True),
    (vp.promart(), "Cafetera de 12 Tazas", "/599/602/800/", True),
    (vp.promart(), "Rack con platos", "/804/806/398/", False),
    (vp.promart(), "Cafetera con cuchara", "/599/602/800/", False),
    (vp.plazavea(), "Olla Arrocera", "/679/694/1/", True), (vp.plazavea(), "Olla", "/681/699/1/", False),
    (vp.coolbox(), "Olla Arrocera", "/76/409/139/", True), (vp.coolbox(), "Olla", "/76/465/", False),
]:
    ofs = tienda.ofertas_de(pmprod("e", nom, ruta))
    check(len(ofs) == 1 and asyncio.run(pasa_filtro(ofs[0])) == pasa, f"vajilla {tienda.nombre} {nom} {ruta}: esperado {pasa}")
from tallas import es_electro
check([es_electro(*x) for x in [("falabella", "G14030617"), ("falabella", "G21010703"), ("falabella", None), ("hm", "G14")]]
      == [True, False, False, False], "es_electro Falabella y tiendas sin lista")

# --- Precio original mínimo: solo Promart ---
for tienda, nom, antes, precio, pasa in [
    (vp.promart(), "Lapiz Limpiador Audifonos", 9.9, 1.0, False),
    (vp.promart(), "Soporte para Celular", 9.9, 1.5, False),
    (vp.promart(), "Rack para TV", 199.0, 49.75, True),
    (vp.promart(), "Justo en el mínimo", 50.0, 10.0, True),
    (vp.promart(), "Casi en el mínimo", 49.9, 4.9, False),
    (vp.coolbox(), "Case para iPhone", 9.9, 1.98, True),
]:
    p = {**vprod("m", nom, "/x/", ("", antes, precio, 5, "1")), "categoriesIds": ["/804/837/1/"]}
    ofs = tienda.ofertas_de(p)
    check(len(ofs) == 1 and asyncio.run(pasa_filtro(ofs[0], tienda.clave)) == pasa,
          f"precio mínimo {tienda.nombre} {nom} {antes}: esperado {pasa}")

# --- Nike: tarjeta y ficha reales ---
TARJETA_NIKE = """<span class="result-count">(220)</span><div class="product-tile"><div class="image-container">
<a class="js-product-tile-link" href="/nike-killshot2-prm-zapatilla-para-hombre/IM4842-099.html"><img class="tile-image"
src="https://www.nike.com.pe/dw/image/v2/x.jpg?sw=360&amp;sh=360"></a></div><h2 class="product-title">Nike Killshot 2 PRM</h2>
<h3 class="product-subtitle">Zapatilla para hombre</h3><div class="price"><span><span class="sales"><span class="value" content="195.96">
S/ 195.96 </span></span><del><span class="strike-through list salesWithOut"><span class="value" content="195.96"> S/ 1,489.90 </span>
</span></del></span></div></div>"""
ln, tot = nk.leer_listado(TARJETA_NIKE)
check(tot == 220 and [(p["id"], p["precio"], p["antes"], round(p["descuento"]), p["nombre"]) for p in ln]
      == [("IM4842-099", 195.96, 1489.9, 87, "Nike Killshot 2 PRM - Zapatilla para hombre")], f"nike tarjeta {ln}")
check(ln[0]["imagen"].endswith("sw=800&sh=800") and ln[0]["url"].startswith("https://www.nike.com.pe/nike-kill"), "nike imagen y url")


def boton(t, hay=True):
    return f'<button class="size-attribute swatchable {"selectable" if hay else "unselectable"}"><span class="size-value">{t}</span></button>'


tn = nk.tallas_de_ficha(boton("H 6 / M 7.5", False) + boton("H 6.5 / M 8") + boton("H 7.5 / M 9"), "calzado")
check(tn == ["US 6.5", "US 7.5"], f"nike tallas de hombre con stock {tn}")
check([t for t in tn if talla_sirve(t, "calzado")] == ["US 7.5"], "nike: 'M 8' es talla de mujer, no cuenta")
check(nk.tallas_de_ficha(boton("S") + boton("M", False) + boton("2XL"), "ropa") == ["S", "2XL"], "nike tallas de ropa")
check([nk.tipo_de("ropa", "Nike - Shorts tejidos para hombre"), nk.tipo_de("ropa", "Nike - Conjunto para hombre"),
       nk.tipo_de("calzado", "Nike Total 90 - Tacos"), nk.tipo_de("calzado", "Nike - Zapatillas para mujer")]
      == ["pantalon", "ropa", "calzado", "excluir"], "nike tipos")

print(f"\n{ok} pruebas OK, {fail} fallas")
