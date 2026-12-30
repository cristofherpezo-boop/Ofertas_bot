# Bot de ofertas

Te avisa por Telegram cuando algo tiene **70 % de descuento o más** y hay **stock en tu talla**.

| Tienda | Qué vigila | Cada cuánto |
|---|---|---|
| Platanitos | Todos los productos | ~75 s |
| Levi's | Ropa de hombre | ~75 s |
| H&M | Ropa de hombre | ~75 s |
| Marathon | Zapatillas, sandalias y ropa de hombre en oferta | ~3 min |
| Ripley | Toda la tienda, **solo vendido por Ripley** | ~4 min |
| Falabella | Moda de hombre + tecnología, deportes, muebles y otras (sin deco, dormitorio ni belleza), **solo vendido por Falabella** | ~10 min |
| Tottus | Productos vendidos por Tottus dentro de falabella.com.pe | ~30 min |
| Tottus Ropa Hombre | Ropa de hombre de tottus.com.pe | ~5 min |
| Columbia | Colección sale, solo productos con etiqueta Hombre | ~3 min |
| Renzo Costa | Outlet de hombre | ~3 min |
| GAP | Sale de hombre (tallas desde la ficha) | ~3 min |
| Tommy Hilfiger | Todo lo de hombre; accesorios sin filtro de talla | ~5 min (completa en ~1 h) |
| Plaza Vea | Moda de hombre + tecnología, electro, deportes, juguetes y otras, **solo vendido por Plaza Vea** | ~5 min |
| Promart | Solo tecnología, electrodomésticos, muebles y colchones, iluminación y smart home (`PROMART_CATEGORIAS` en `config.py`), con precio original desde S/ 50 (`PRECIO_ANTES_MINIMO`), **solo vendido por Promart** | ~2 min (completa en ~45 min) |
| Coolbox | Toda la tienda sin filtro de talla, **solo vendido por Coolbox** | ~2 min |
| Nike | Ofertas de hombre: calzado y ropa | ~5 min (completa en ~15 min) |

| Descuento | Aviso |
|---|---|
| 90 % o más | 🚨🚨 URGENTE, con sonido, se revisa antes que todo |
| 80–89 % | 🔥 con sonido |
| 70–79 % | 🏷️ silencioso |

Cada aviso trae el **link directo** al producto. Un producto ya avisado **no se repite**
(aunque reinicies el bot), salvo que su precio baje todavía más.

Tallas: ropa S/M · pantalón 30 · calzado 40 o US 7.5/8. Lo que no es ropa ni calzado se avisa sin filtro de talla.
La ropa de niños y de mujer queda fuera. Todo se cambia en `config.py`.

## 1. Instalar (Windows, PowerShell)

```powershell
cd bot-ofertas
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 2. Probar

```powershell
python test_bot.py                                   # pruebas de la lógica
python main.py --una-vez --simular                   # una vuelta real, avisos en consola
python main.py --una-vez --simular --tiendas ripley  # una sola tienda
```

## 3. Telegram

1. En Telegram, abre **@BotFather** → `/newbot`. Te da un **token**.
2. Escríbele cualquier mensaje a tu bot.
3. Abre `https://api.telegram.org/bot<TOKEN>/getUpdates` y copia el número de `"chat":{"id": ...}`.
4. Guarda ambos como variables de entorno y arranca:

```powershell
$env:TELEGRAM_TOKEN = "tu_token"
$env:TELEGRAM_CHAT_ID = "tu_chat_id"
python main.py
```

## Notas por tienda

- **Ripley** tiene filtro propio de "70 % o más", así que recorre toda la tienda rápido.
- **Marathon** usa sus filtros de género y talla; abre solo las fichas de lo que pasa el 70 %.
- **Falabella** no permite ordenar por descuento. Cada vuelta lee la página 1 de cada búsqueda
  (ordenada de menor a mayor precio, donde suelen caer los errores de precio) y avanza 6 páginas
  más en rotación para ir cubriendo todo el catálogo. Sus páginas pesan ~2–3 MB, por eso va cada 10 min.
- **Tottus**: su web no tiene buscador público; se cubre por el vendedor "TOTTUS" dentro de Falabella.
- El descuento de Falabella se calcula **sin** el precio con tarjeta CMR.

## Cómo evita bloqueos

- Pocas consultas por vuelta y esperas con variación al azar.
- Las fichas solo se abren para productos ≥ 70 %, de a 4 en paralelo, y no se reabren en 15 min si el precio no cambió.
- Si una tienda responde 403/429/503, se pausa sola (1, 2, 4… hasta 30 min) y queda anotado en el log.
