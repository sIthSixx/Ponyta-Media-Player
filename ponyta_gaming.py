# Ponyta Media Player - puente con el motor nativo del Gaming Mode (ponyta_gaming.dll)
# Kimera Studio - Licencia GPL-3.0
#
# Lo rapido (captura, color, presentacion en la GPU, audio) va en C++; aqui solo se
# arranca, se para, se cambian opciones y se leen estadisticas.

import ctypes
import json
import logging
import os
import sys

DLL_NAME = "ponyta_gaming.dll"
NO_DEVICE = -1


def _candidates():
    here = os.path.dirname(os.path.abspath(__file__))
    yield os.path.join(here, DLL_NAME)
    if getattr(sys, "frozen", False):
        yield os.path.join(getattr(sys, "_MEIPASS", here), DLL_NAME)
        yield os.path.join(os.path.dirname(sys.executable), DLL_NAME)
    for cfg in ("Release", "RelWithDebInfo", "Debug"):
        yield os.path.join(here, "native", "build", cfg, DLL_NAME)


class Engine:
    """Envoltorio de la DLL. `available` es False si no se encuentra (p. ej. sin compilar)."""

    def __init__(self):
        self.lib = None
        self.path = None
        self.error = ""
        if sys.platform != "win32":
            self.error = "El Gaming Mode solo funciona en Windows."
            return
        for path in _candidates():
            if os.path.exists(path):
                try:
                    self.lib = ctypes.CDLL(path)
                    self.path = path
                    break
                except OSError as e:
                    self.error = f"No se pudo cargar {path}: {e}"
        if not self.lib:
            self.error = self.error or "No se encontró el motor del Gaming Mode (ponyta_gaming.dll)."
            logging.warning(self.error)
            return
        L = self.lib
        L.pg_version.restype = ctypes.c_int
        L.pg_enumerate.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        L.pg_score.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_double, ctypes.c_int]
        L.pg_start.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        L.pg_resize.argtypes = [ctypes.c_int, ctypes.c_int]
        L.pg_set_option.argtypes = [ctypes.c_char_p, ctypes.c_double]
        self.has_perf = hasattr(L, "pg_perf")
        texts = [L.pg_stats, L.pg_last_error, L.pg_log_text] + ([L.pg_perf] if self.has_perf else [])
        for fn in texts:
            fn.argtypes = [ctypes.c_char_p, ctypes.c_int]
        logging.info(f"Motor del Gaming Mode v{L.pg_version()} cargado: {path}")

    @property
    def available(self):
        return self.lib is not None

    def _text(self, fn, *args, size=16384):
        buf = ctypes.create_string_buffer(size)
        need = fn(*args, buf, size) if args else fn(buf, size)
        if need > size:
            buf = ctypes.create_string_buffer(need)
            fn(*args, buf, need) if args else fn(buf, need)
        return buf.value.decode("utf-8", errors="replace")

    def devices(self, probe=True):
        buf = ctypes.create_string_buffer(65536)
        need = self.lib.pg_enumerate(buf, len(buf), int(probe))
        if need > len(buf):
            buf = ctypes.create_string_buffer(need)
            self.lib.pg_enumerate(buf, need, int(probe))
        return json.loads(buf.value.decode("utf-8", errors="replace") or "[]")

    def score(self, name, symlink, height=1080, fps=60.0, has_audio=False):
        return self.lib.pg_score(name.encode(), symlink.encode(), height, fps, int(has_audio))

    def start(self, hwnd, device="", max_height=2160, audio=True):
        """0 = en marcha, -1 = no hay capturadora, otro = error (ver last_error())."""
        return self.lib.pg_start(ctypes.c_void_p(int(hwnd)), device.encode(), max_height, int(audio))

    def stop(self):
        if self.lib:
            self.lib.pg_stop()

    def resize(self, w, h):
        if self.lib:
            self.lib.pg_resize(int(w), int(h))

    def set_option(self, key, value):
        if self.lib:
            self.lib.pg_set_option(key.encode(), float(value))

    def stats(self):
        try:
            return json.loads(self._text(self.lib.pg_stats))
        except ValueError:
            return {"running": False}

    def perf(self):
        """Rendimiento y temperaturas (solo se mide mientras se llama; -1 = no disponible)."""
        if not self.lib or not getattr(self, "has_perf", False):
            return {}
        try:
            return json.loads(self._text(self.lib.pg_perf, size=2048))
        except ValueError:
            return {}

    def perf_stop(self):
        if self.lib and getattr(self, "has_perf", False):
            self.lib.pg_perf_stop()

    def last_error(self):
        return self._text(self.lib.pg_last_error)

    def log_text(self):
        return self._text(self.lib.pg_log_text, size=65536)
