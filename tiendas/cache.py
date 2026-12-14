"""Caché simple para no reabrir la misma ficha si el precio no cambió."""
import time

CACHE_FICHA_SEG = 15 * 60


class CacheFichas:
    def __init__(self, segundos: int = CACHE_FICHA_SEG):
        self.seg = segundos
        self.datos = {}

    def fresca(self, clave: str, precio: float) -> bool:
        v = self.datos.get(clave)
        return bool(v and v[0] == precio and time.time() - v[1] < self.seg)

    def guardar(self, clave: str, precio: float):
        self.datos[clave] = (precio, time.time())
        if len(self.datos) > 5000:
            limite = time.time() - 6 * 3600
            self.datos = {k: v for k, v in self.datos.items() if v[1] > limite}
