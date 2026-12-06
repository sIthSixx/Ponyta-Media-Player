# Ponyta Media Player - reproductor predeterminado en Windows
# Kimera Studio - Licencia GPL-3.0
#
# Windows no deja que un programa se ponga solo como predeterminado: la eleccion del
# usuario (UserChoice) va firmada y solo se cambia desde Configuracion. Lo que si se
# puede es actualizar a donde apunta una eleccion que YA es de Ponyta:
#
# - Si el predeterminado es una version anterior de Ponyta (por ejemplo la v1.0
#   portable "PPMP v1.exe"), se redirige esa entrada a esta version, sin preguntar.
# - Si es otro programa, la app lo pregunta y abre la pagina de Windows para elegirla.

import logging
import os
import re

try:
    import winreg
except ImportError:  # fuera de Windows no hay nada que hacer
    winreg = None

APP_LABEL = "Ponyta Media Player"
OUR_PROGIDS = ("PonytaMediaPlayer.Video", "PonytaMediaPlayer.Audio", "PonytaMediaPlayer.Image")
PONYTA_NAME = re.compile(r"ponyta|ppmp", re.IGNORECASE)

# Rutas dentro de HKEY_CURRENT_USER (las pruebas las cambian por claves de prueba)
CLASSES = r"Software\Classes"
FILEEXTS = r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts"
CHECK_HKLM = True

OURS, OLD_PONYTA, OTHER, NONE = "ours", "old_ponyta", "other", "none"


def _read(root, path, name=""):
    try:
        with winreg.OpenKey(root, path) as k:
            value, _ = winreg.QueryValueEx(k, name)
            return value if isinstance(value, str) else None
    except OSError:
        return None


def _write(path, name, value):
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)


def current_progid(ext):
    """ProgId con el que el usuario abre `ext`. Windows 11 reciente usa UserChoiceLatest."""
    base = f"{FILEEXTS}\\{ext}"
    return (_read(winreg.HKEY_CURRENT_USER, base + r"\UserChoiceLatest\ProgId", "ProgId")
            or _read(winreg.HKEY_CURRENT_USER, base + r"\UserChoice", "ProgId")
            or class_default(ext))


def class_default(ext):
    """Sin eleccion del usuario, Windows usa el ProgId por defecto de la extension."""
    value = _read(winreg.HKEY_CURRENT_USER, f"{CLASSES}\\{ext}")
    if value is None and CHECK_HKLM:
        value = _read(winreg.HKEY_LOCAL_MACHINE, f"Software\\Classes\\{ext}")
    return value or None


def progid_command(progid):
    path = f"{progid}\\shell\\open\\command"
    cmd = _read(winreg.HKEY_CURRENT_USER, f"{CLASSES}\\{path}")
    if cmd is None and CHECK_HKLM:
        cmd = _read(winreg.HKEY_LOCAL_MACHINE, f"Software\\Classes\\{path}")
    return cmd


def command_exe(cmd):
    if not cmd:
        return ""
    cmd = cmd.strip()
    if cmd.startswith('"'):
        return cmd[1:].split('"', 1)[0]
    m = re.match(r"(.+?\.exe)\b", cmd, re.IGNORECASE)
    return m.group(1) if m else cmd.split(" ", 1)[0]


def _same_file(a, b):
    return bool(a and b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def classify(progid, exe_path):
    """De quien es este ProgId: de esta version, de un Ponyta anterior, de otro programa."""
    if not progid:
        return NONE
    if progid in OUR_PROGIDS:
        return OURS
    if progid.lower().startswith("appx"):
        return OTHER  # aplicacion de la Tienda (Reproductor multimedia, Fotos...)
    target = command_exe(progid_command(progid))
    if _same_file(target, exe_path):
        return OURS
    if PONYTA_NAME.search(progid) or PONYTA_NAME.search(os.path.basename(target)):
        return OLD_PONYTA
    return OTHER


def redirect_progid(progid, exe_path):
    """Hace que una entrada de un Ponyta anterior abra esta version (solo en HKCU)."""
    base = f"{CLASSES}\\{progid}"
    _write(base + r"\shell\open\command", "", f'"{exe_path}" "%1"')
    _write(base + r"\DefaultIcon", "", f'"{exe_path}",0')
    if progid.lower().startswith("applications\\"):
        _write(base, "FriendlyAppName", APP_LABEL)


def notify_shell():
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # SHCNE_ASSOCCHANGED
    except Exception:
        pass


def check_defaults(exts, exe_path):
    """Revisa cada extension y pasa a esta version las que abria un Ponyta anterior.

    Devuelve {"redirected": [...], "other": [...], "ours": [...]} con las extensiones."""
    result = {"redirected": [], "other": [], "ours": []}
    if winreg is None or not exe_path:
        return result
    fixed = {}
    for ext in sorted(exts):
        progid = current_progid(ext)
        kind = classify(progid, exe_path)
        if kind == OLD_PONYTA:
            if progid not in fixed:
                try:
                    redirect_progid(progid, exe_path)
                    fixed[progid] = True
                    logging.info(f"Predeterminado: '{progid}' (Ponyta anterior) ahora abre esta versión.")
                except OSError as e:
                    fixed[progid] = False
                    logging.warning(f"Predeterminado: no se pudo actualizar '{progid}': {e}")
            (result["redirected"] if fixed[progid] else result["other"]).append(ext)
        elif kind == OURS:
            result["ours"].append(ext)
        elif kind == OTHER:
            result["other"].append(ext)
    if fixed:
        notify_shell()
    return result
