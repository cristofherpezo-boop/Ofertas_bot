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

print(f"\n{ok} pruebas OK, {fail} fallas")
