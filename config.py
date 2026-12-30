"""Configuración del bot de ofertas. Cambia aquí tallas, umbrales e intervalos."""
import os

# --- Telegram (se leen de variables de entorno, nunca escritos en el código) ---
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# --- Descuentos ---
MIN_DESCUENTO = 70          # % mínimo para avisar
URGENTE = 90                # desde aquí: 🚨 prioridad máxima, con sonido
ALTO = 80                   # desde aquí: 🔥 con sonido. Debajo: aviso silencioso

# --- Tus tallas ---
TALLAS_ROPA = {"S", "M", "S/M"}
TALLAS_PANTALON = {"30"}            # cintura 30 (30W, 30/32, 30x30...)
TALLAS_CALZADO_PE = {"40"}          # también vale un rango que la incluya: 39/40, 40/41
TALLAS_CALZADO_US = {"7.5", "8"}

# --- Productos que no quieres recibir (en minúsculas y sin tildes; admite plural) ---
EXCLUIR_PALABRAS = [
    "maquillaje", "labial", "rimel", "mascara de pestanas", "delineador", "sombra de ojos",
    "sombras", "brocha", "corrector", "rubor", "iluminador", "polvo compacto", "base liquida",
    "esmalte", "lima de unas", "pestanas postizas", "gloss", "primer facial",
    "cosmetics", "cosmetico", "cosmeticos", "perfume",
    "rizador", "pestana", "pestanas", "tenedor", "cuchara", "cucharita", "cuchillo", "cubierto",
    "cubiertos", "plato", "platos", "vaso", "vasos", "taza", "mug", "bowl", "ensaladera",
    "copa de vino", "copas de vino", "copa de cristal",
    # 'fuente' y 'bandeja' solas bloquearían 'fuente de poder' o 'bandeja de impresora'
    "fuente de servir", "fuente de vidrio", "fuente refractaria", "fuente para horno",
    "bandeja de servir", "bandeja decorativa", "bandeja circular", "bandeja para horno",
    "olla", "sarten", "almohada", "cojin", "funda de almohada", "sabana", "edredon", "cubrecama", "frazada", "adorno", "bola arbol", "vela", "florero",
    "arbol de navidad", "arbol navidad", "luces navidad", "adorno navidad", "decoracion navidad",
    "cortina", "toalla",
]

# --- Intervalos en segundos (se les suma una variación al azar) ---
INTERVALOS = {
    "platanitos": 75,
    "levis": 75,
    "hm": 75,
    "marathon": 180,
    "ripley": 240,
    "falabella": 600,     # páginas pesadas: cada 10 min
    "tottus": 1800,
    "tottusropa": 300,     # Ropa Hombre de tottus.com.pe: solo 2 páginas
    "columbia": 180,
    "renzocosta": 180,
    "gap": 180,
    "promart": 120,
    "coolbox": 120,
    "tommy": 300,
    "plazavea": 300,
    "nike": 300,
}
JITTER = 0.25               # ±25 % de variación al azar en cada espera

# Páginas máximas por vuelta.
# Platanitos, Levi's, H&M: listas ordenadas por descuento, se corta al bajar del mínimo.
# Marathon: por cada búsqueda (ya filtradas por talla). Ripley: por categoría.
# Nike: por sección (calzado y ropa), en rotación. Tommy: ver 'rotar' en tiendas/vtex_propia.py.
# Falabella/Tottus: páginas extra en rotación además de la página 1 de cada búsqueda.
MAX_PAGINAS = {"platanitos": 6, "levis": 6, "hm": 6, "marathon": 12, "ripley": 3,
               "falabella": 6, "tottus": 2, "tottusropa": 1, "columbia": 6, "renzocosta": 3, "gap": 8,
               "promart": 6, "coolbox": 6, "plazavea": 3, "nike": 2}

# Detalle de producto en paralelo (para revisar tallas)
DETALLES_EN_PARALELO = 4

# Archivo donde se guardan los avisos ya enviados (para no repetir).
# Va junto al script, desde donde sea que lo ejecutes.
ARCHIVO_VISTOS = os.getenv(
    "ARCHIVO_VISTOS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "vistos.json"))

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
