# -*- coding: utf-8 -*-
"""Fase 3: Gestión resiliente de respaldos persistentes, rollback atómico y detección de versión LO.

Almacén por defecto:
  %LOCALAPPDATA%\\Aquarius\\backups\\<YYYYMMDD-HHMMSS-ffffff>\\
    ├── registrymodifications.xcu
    └── manifest.json
  %LOCALAPPDATA%\\Aquarius\\state.json

Configurable mediante argumentos o variables de entorno:
  AQUARIUS_BACKUPS_DIR, AQUARIUS_STATE_PATH
"""
import ctypes
from ctypes import wintypes
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

import ui_guard  # noqa: E402

NS = "{http://openoffice.org/2001/registry}"
MAX_RETENCION_DEFECTO = 5

RUTAS_CRITICAS_AQUARIUS = (
    "/org.openoffice.Office.UI/ColorScheme",
    "/org.openoffice.Office.UI.ToolbarMode",
    "/org.openoffice.Office.Common/Misc",
    "/org.openoffice.Office.Common/View",
    "/org.openoffice.Office.Writer/Layout/Window",
    "/org.openoffice.Office.UI.WriterWindowState/UIElements/States",
    "/org.openoffice.Office.Accelerators",
    "/org.openoffice.Office.Events/ApplicationEvents",
)


def dir_base_aquarius():
    la = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(la, "Aquarius")


def dir_respaldos_persistentes(override=None):
    if override:
        return os.path.abspath(override)
    env_dir = os.environ.get("AQUARIUS_BACKUPS_DIR", "").strip()
    if env_dir:
        return os.path.abspath(env_dir)
    return os.path.join(dir_base_aquarius(), "backups")


def ruta_estado_local(override=None):
    if override:
        return os.path.abspath(override)
    env_st = os.environ.get("AQUARIUS_STATE_PATH", "").strip()
    if env_st:
        return os.path.abspath(env_st)
    return os.path.join(dir_base_aquarius(), "state.json")


def _sha256_bytes(datos):
    return hashlib.sha256(datos).hexdigest()


def _sha256_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        while True:
            b = f.read(65536)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def validar_xml_xcu(ruta_xcu):
    """Devuelve (True, root) si el archivo existe y es XML bien formado con raiz items; sino (False, err)."""
    if not os.path.isfile(ruta_xcu):
        return False, "archivo ausente: %s" % ruta_xcu
    try:
        tree = ET.parse(ruta_xcu)
        root = tree.getroot()
        if not root.tag.endswith("items"):
            return False, "raiz XML inesperada: %s" % root.tag
        return True, root
    except Exception as exc:
        return False, "XML invalido: %s" % exc


def obtener_version_soffice(soffice_path=None):
    """Lee la versión exacta de soffice.bin vía Win32 GetFileVersionInfoW (0 subprocesos),
    con fallback a version.ini. Devuelve cadena p. ej. '26.8.3.1' o 'desconocida'."""
    ruta = soffice_path or r"D:\LibreOffice\program\soffice.bin"
    if not os.path.isfile(ruta):
        alt = r"C:\Program Files\LibreOffice\program\soffice.bin"
        if os.path.isfile(alt):
            ruta = alt
    if os.path.isfile(ruta) and os.name == "nt":
        try:
            ver = ctypes.windll.version
            ver.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
            ver.GetFileVersionInfoSizeW.restype = wintypes.DWORD
            ver.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
            ver.GetFileVersionInfoW.restype = wintypes.BOOL
            ver.VerQueryValueW.argtypes = [
                ctypes.c_void_p, wintypes.LPCWSTR,
                ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT),
            ]
            ver.VerQueryValueW.restype = wintypes.BOOL

            handle = wintypes.DWORD(0)
            sz = ver.GetFileVersionInfoSizeW(ruta, ctypes.byref(handle))
            if sz:
                buf = ctypes.create_string_buffer(sz)
                if ver.GetFileVersionInfoW(ruta, 0, sz, buf):
                    ptr = ctypes.c_void_p()
                    ln = wintypes.UINT(0)
                    if ver.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(ln)) and ln.value >= 16:
                        # VS_FIXEDFILEINFO: dwSignature (0), dwStrucVersion (4), dwFileVersionMS (8), dwFileVersionLS (12)
                        arr = (ctypes.c_uint32 * 4).from_address(ptr.value)
                        ms, ls = arr[2], arr[3]
                        return "%d.%d.%d.%d" % (ms >> 16, ms & 0xFFFF, ls >> 16, ls & 0xFFFF)
        except Exception:
            pass
    # Fallback: version.ini junto a soffice.bin
    if ruta:
        ini = os.path.join(os.path.dirname(ruta), "version.ini")
        if os.path.isfile(ini):
            try:
                txt = open(ini, encoding="utf-8", errors="replace").read()
                m = re.search(r"(?m)^buildid=([0-9a-fA-F]+)", txt)
                if m:
                    return "build:" + m.group(1)[:12]
            except Exception:
                pass
    return "desconocida"


def hash_claves_criticas_xcu(user_dir):
    """SHA-256 canónico de las claves críticas gestionadas por Aquarius en registrymodifications.xcu."""
    xcu = os.path.join(user_dir, "registrymodifications.xcu")
    ok, root = validar_xml_xcu(xcu)
    if not ok:
        return None
    nodos = []
    for it in root.findall("item"):
        path = it.get(NS + "path") or ""
        if any(path.startswith(pref) for pref in RUTAS_CRITICAS_AQUARIUS):
            nodos.append(ET.canonicalize(ET.tostring(it, encoding="unicode"), strip_text=True))
    nodos.sort()
    return _sha256_bytes("\n".join(nodos).encode("utf-8"))


def _escribir_json_atomico(ruta, datos):
    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, ruta)


def crear_respaldo(user_dir, backups_dir=None, max_retencion=MAX_RETENCION_DEFECTO,
                   soffice_path=None, etiqueta=""):
    """Crea una instantánea validada (XML + SHA-256 + manifest.json) y aplica retención de N válidas."""
    xcu_src = os.path.join(user_dir, "registrymodifications.xcu")
    ok_xml, err_o_root = validar_xml_xcu(xcu_src)
    if not ok_xml:
        raise ValueError("No se puede respaldar XCU invalido: %s" % err_o_root)

    crudo = open(xcu_src, "rb").read()
    sha = _sha256_bytes(crudo)
    crit_hash = hash_claves_criticas_xcu(user_dir)
    ws = ui_guard.cargar_estado_workspace(user_dir)
    lo_ver = obtener_version_soffice(soffice_path)

    base = dir_respaldos_persistentes(backups_dir)
    os.makedirs(base, exist_ok=True)
    ahora = datetime.datetime.now().astimezone()
    bid = ahora.strftime("%Y%m%d-%H%M%S-%f")
    dest_dir = os.path.join(base, bid)
    os.makedirs(dest_dir, exist_ok=True)

    xcu_dst = os.path.join(dest_dir, "registrymodifications.xcu")
    tmp_dst = xcu_dst + ".tmp"
    with open(tmp_dst, "wb") as f:
        f.write(crudo)
    os.replace(tmp_dst, xcu_dst)

    # Validar copia escrita antes de emitir manifest.json
    ok_copia, det_copia = validar_xml_xcu(xcu_dst)
    sha_copia = _sha256_archivo(xcu_dst)
    if not ok_copia or sha_copia != sha:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise RuntimeError("Validacion post-copia fallo: xml=%s sha_eq=%s (%s)" % (ok_copia, sha_copia == sha, det_copia))

    manifest = {
        "id": bid,
        "timestamp_iso": ahora.isoformat(timespec="seconds"),
        "sha256": sha,
        "bytes": len(crudo),
        "soffice_version": lo_ver,
        "workspace": ws.get("workspace", ui_guard.DEFAULT_WORKSPACE),
        "theme": ws.get("theme", ui_guard.DEFAULT_THEME),
        "xml_valido": True,
        "xcu_critical_hash": crit_hash,
        "perfil": os.path.abspath(user_dir),
        "etiqueta": etiqueta,
    }
    _escribir_json_atomico(os.path.join(dest_dir, "manifest.json"), manifest)
    rotar_respaldos(backups_dir=base, max_retencion=max_retencion)
    return manifest


def _validar_entrada_respaldo(carpeta):
    man_ruta = os.path.join(carpeta, "manifest.json")
    xcu_ruta = os.path.join(carpeta, "registrymodifications.xcu")
    if not os.path.isfile(man_ruta) or not os.path.isfile(xcu_ruta):
        return False, None, "faltan manifest.json o registrymodifications.xcu"
    try:
        man = json.load(open(man_ruta, encoding="utf-8"))
    except Exception as exc:
        return False, None, "manifest.json ilegible: %s" % exc
    sha_real = _sha256_archivo(xcu_ruta)
    if sha_real != man.get("sha256"):
        return False, man, "SHA-256 no coincide (esperado %s, real %s)" % (man.get("sha256"), sha_real)
    ok_xml, det = validar_xml_xcu(xcu_ruta)
    if not ok_xml:
        return False, man, str(det)
    return True, man, "OK"


def listar_respaldos(backups_dir=None):
    """Lista los respaldos en orden descendente (más reciente primero) con verificación de integridad."""
    base = dir_respaldos_persistentes(backups_dir)
    if not os.path.isdir(base):
        return []
    entradas = []
    for nom in sorted(os.listdir(base), reverse=True):
        carp = os.path.join(base, nom)
        if not os.path.isdir(carp):
            continue
        ok, man, det = _validar_entrada_respaldo(carp)
        item = dict(man) if isinstance(man, dict) else {"id": nom}
        item["id"] = item.get("id") or nom
        item["ruta"] = carp
        item["valido"] = ok
        item["estado"] = det
        entradas.append(item)
    return entradas


def rotar_respaldos(backups_dir=None, max_retencion=MAX_RETENCION_DEFECTO):
    """Conserva las últimas `max_retencion` instantáneas válidas y purga las más antiguas."""
    if max_retencion <= 0:
        return []
    lista = listar_respaldos(backups_dir=backups_dir)
    validos = [e for e in lista if e.get("valido")]
    eliminados = []
    for sobrante in validos[max_retencion:]:
        try:
            shutil.rmtree(sobrante["ruta"], ignore_errors=True)
            eliminados.append(sobrante["id"])
        except Exception:
            pass
    return eliminados


def _soffice_cerrado_por_defecto(user_dir):
    try:
        import lanzador_aquarius as lz
        if lz.detectar_soffice() != "cerrado":
            return False, "soffice.bin abierto o indeterminado (Win32)"
    except Exception:
        pass
    en_uso, _procs = ui_guard.soffice_usa_perfil(user_dir)
    if en_uso:
        return False, "soffice.bin esta usando el perfil %s" % user_dir
    return True, "cerrado"


def restaurar_respaldo(user_dir, objetivo="ultimo", backups_dir=None, verificar_cerrado_fn=None):
    """Restaura atómicamente un respaldo validado (SHA-256 + XML) exigiendo SOFFICE_CLOSED=True."""
    check_fn = verificar_cerrado_fn or (lambda: _soffice_cerrado_por_defecto(user_dir))
    cerrado, motivo = check_fn()
    if not cerrado:
        raise RuntimeError("ABORTADO: SOFFICE_CLOSED=False (%s). Cierra LibreOffice antes de restaurar." % motivo)

    lista = listar_respaldos(backups_dir=backups_dir)
    if not lista:
        raise FileNotFoundError("No hay respaldos en %s" % dir_respaldos_persistentes(backups_dir))

    elegido = None
    if objetivo == "ultimo":
        for e in lista:
            if e.get("valido"):
                elegido = e
                break
        if elegido is None:
            raise ValueError("No existe ningun respaldo valido para restaurar.")
    else:
        for e in lista:
            if e.get("id") == objetivo:
                elegido = e
                break
        if elegido is None:
            raise FileNotFoundError("Respaldo no encontrado: %s" % objetivo)
        if not elegido.get("valido"):
            raise ValueError("Respaldo %s corrupto o invalido: %s" % (objetivo, elegido.get("estado")))

    xcu_src = os.path.join(elegido["ruta"], "registrymodifications.xcu")
    # Doble comprobacion justo antes de escribir
    ok_fin, _man_fin, det_fin = _validar_entrada_respaldo(elegido["ruta"])
    if not ok_fin:
        raise ValueError("Respaldo %s fallo validacion final: %s" % (elegido["id"], det_fin))

    os.makedirs(user_dir, exist_ok=True)
    xcu_dst = os.path.join(user_dir, "registrymodifications.xcu")
    tmp_dst = xcu_dst + ".restore-tmp"
    with open(xcu_src, "rb") as f_in:
        datos = f_in.read()
    with open(tmp_dst, "wb") as f_out:
        f_out.write(datos)
    os.replace(tmp_dst, xcu_dst)

    filas, derivas = ui_guard.verificar(user_dir)
    return {
        "id": elegido["id"],
        "sha256": elegido["sha256"],
        "bytes": len(datos),
        "soffice_version": elegido.get("soffice_version"),
        "workspace": elegido.get("workspace"),
        "theme": elegido.get("theme"),
        "derivas": derivas,
        "filas": filas,
    }


# ------------------------------------------------------------------ Estado local y detección de actualizaciones

def leer_estado_local(estado_path=None):
    ruta = ruta_estado_local(estado_path)
    if not os.path.isfile(ruta):
        return None
    try:
        return json.load(open(ruta, encoding="utf-8"))
    except Exception:
        return None


def guardar_estado_local(user_dir, soffice_path=None, estado_path=None, soffice_version=None, xcu_critical_hash=None):
    ver = soffice_version if soffice_version is not None else obtener_version_soffice(soffice_path)
    h_crit = xcu_critical_hash if xcu_critical_hash is not None else hash_claves_criticas_xcu(user_dir)
    ws = ui_guard.cargar_estado_workspace(user_dir)
    estado = {
        "version_esquema": 1,
        "actualizado_iso": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "soffice_version": ver,
        "xcu_critical_hash": h_crit,
        "workspace": ws.get("workspace", ui_guard.DEFAULT_WORKSPACE),
        "theme": ws.get("theme", ui_guard.DEFAULT_THEME),
        "perfil": os.path.abspath(user_dir),
    }
    ruta = ruta_estado_local(estado_path)
    _escribir_json_atomico(ruta, estado)
    return estado


def detectar_cambio_entorno(user_dir, soffice_path=None, estado_path=None, soffice_version=None):
    """Compara la versión actual de soffice.bin y el hash de claves críticas del XCU contra state.json."""
    prev = leer_estado_local(estado_path)
    ver_act = soffice_version if soffice_version is not None else obtener_version_soffice(soffice_path)
    hash_act = hash_claves_criticas_xcu(user_dir)
    if not prev:
        return {
            "cambio": False,
            "motivos": [],
            "sin_estado_previo": True,
            "version_actual": ver_act,
            "version_previa": None,
            "hash_actual": hash_act,
            "hash_previo": None,
        }
    motivos = []
    ver_prev = prev.get("soffice_version")
    hash_prev = prev.get("xcu_critical_hash")
    if ver_prev and ver_act and ver_prev != ver_act:
        motivos.append("version_soffice:%s->%s" % (ver_prev, ver_act))
    if hash_prev and hash_act and hash_prev != hash_act:
        motivos.append("xcu_critical_hash_modificado")
    return {
        "cambio": bool(motivos),
        "motivos": motivos,
        "sin_estado_previo": False,
        "version_actual": ver_act,
        "version_previa": ver_prev,
        "hash_actual": hash_act,
        "hash_previo": hash_prev,
    }
