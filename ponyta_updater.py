"""Actualizacion automatica de Ponyta Media Player desde GitHub Releases.

- UpdateChecker consulta la ultima version publicada (sin cuenta ni servidor propio).
- UpdateDownloader descarga el instalador y comprueba su tamano y su huella SHA-256.
- launch_installer lo ejecuta en modo silencioso; el instalador cierra Ponyta,
  lo actualiza en su sitio y lo vuelve a abrir.
"""
import hashlib
import json
import os
import re
import sys

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest


def version_tuple(text):
    nums = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in nums[:4])


def is_newer(remote, local):
    a, b = version_tuple(remote), version_tuple(local)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def install_dir():
    """Carpeta del programa si es una instalacion hecha con el instalador, si no None."""
    if not getattr(sys, "frozen", False):
        return None
    folder = os.path.dirname(sys.executable)
    return folder if os.path.exists(os.path.join(folder, "unins000.exe")) else None


def _request(url, user_agent, timeout_ms):
    req = QNetworkRequest(QUrl(url))
    req.setRawHeader(b"User-Agent", user_agent.encode())
    req.setTransferTimeout(timeout_ms)
    req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                     QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
    return req


class UpdateChecker(QObject):
    available = Signal(dict)   # informacion de la version nueva
    upToDate = Signal(str)     # etiqueta de la ultima version publicada
    failed = Signal(str)

    def __init__(self, repo, current_version, user_agent, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.current = current_version
        self.user_agent = user_agent
        self.nam = QNetworkAccessManager(self)

    def check(self):
        req = _request(f"https://api.github.com/repos/{self.repo}/releases/latest", self.user_agent, 15000)
        req.setRawHeader(b"Accept", b"application/vnd.github+json")
        reply = self.nam.get(req)
        reply.finished.connect(lambda: self._done(reply))

    def _done(self, reply):
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.failed.emit(reply.errorString())
            return
        try:
            data = json.loads(bytes(reply.readAll()).decode("utf-8"))
        except ValueError as e:
            self.failed.emit(f"Respuesta no valida: {e}")
            return
        tag = data.get("tag_name", "")
        if not is_newer(tag, self.current):
            self.upToDate.emit(tag)
            return
        info = {
            "version": ".".join(str(n) for n in version_tuple(tag)),
            "tag": tag,
            "page": data.get("html_url") or f"https://github.com/{self.repo}/releases/latest",
            "notes": data.get("body") or "",
            "installer": None,
            "portable": None,
        }
        for asset in data.get("assets", []):
            name = asset.get("name", "")
            digest = asset.get("digest") or ""
            entry = {
                "name": name,
                "url": asset.get("browser_download_url"),
                "size": int(asset.get("size") or 0),
                "sha256": digest[7:].lower() if digest.startswith("sha256:") else "",
            }
            low = name.lower()
            if low.endswith("_installer.exe"):
                info["installer"] = entry
            elif low.endswith("_portable.zip"):
                info["portable"] = entry
        self.available.emit(info)


class UpdateDownloader(QObject):
    progress = Signal(int, int)   # recibido, total
    finished = Signal(str)        # ruta del archivo descargado y verificado
    failed = Signal(str)

    def __init__(self, user_agent, parent=None):
        super().__init__(parent)
        self.user_agent = user_agent
        self.nam = QNetworkAccessManager(self)
        self.reply = None
        self.fh = None

    def start(self, asset, dest_dir):
        os.makedirs(dest_dir, exist_ok=True)
        self.asset = asset
        self.final_path = os.path.join(dest_dir, asset["name"])
        self.part_path = self.final_path + ".part"
        self.hasher = hashlib.sha256()
        self.received = 0
        self.fh = open(self.part_path, "wb")
        self.reply = self.nam.get(_request(asset["url"], self.user_agent, 60000))
        self.reply.readyRead.connect(self._read)
        self.reply.downloadProgress.connect(lambda r, t: self.progress.emit(int(r), int(t)))
        self.reply.finished.connect(self._done)

    def cancel(self):
        if self.reply is not None:
            self.reply.abort()

    def _read(self):
        data = bytes(self.reply.readAll())
        if data:
            self.fh.write(data)
            self.hasher.update(data)
            self.received += len(data)

    def _fail(self, msg):
        try:
            os.remove(self.part_path)
        except OSError:
            pass
        self.failed.emit(msg)

    def _done(self):
        reply, self.reply = self.reply, None
        self._read_from(reply)
        self.fh.close()
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self._fail(reply.errorString())
            return
        expected = self.asset.get("size") or 0
        if expected and self.received != expected:
            self._fail(f"Descarga incompleta ({self.received} de {expected} bytes).")
            return
        sha = self.asset.get("sha256")
        if sha and self.hasher.hexdigest() != sha:
            self._fail("El archivo descargado no coincide con el publicado (SHA-256).")
            return
        try:
            os.replace(self.part_path, self.final_path)
        except OSError as e:
            self._fail(str(e))
            return
        self.finished.emit(self.final_path)

    def _read_from(self, reply):
        data = bytes(reply.readAll())
        if data:
            self.fh.write(data)
            self.hasher.update(data)
            self.received += len(data)


def launch_installer(path, current_install_dir=None):
    """Ejecuta el instalador en modo silencioso (pide permiso de administrador si hace falta).

    Lanza OSError si el usuario cancela el aviso de Windows.
    """
    args = "/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS"
    program_files = [os.environ.get(k, "").lower() for k in ("ProgramFiles", "ProgramFiles(x86)")]
    if current_install_dir and not any(pf and current_install_dir.lower().startswith(pf) for pf in program_files):
        args += " /CURRENTUSER"
    os.startfile(path, "open", args)
