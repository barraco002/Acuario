# -*- coding: utf-8 -*-
"""Sincronización automática con Google Docs (OAuth 2.0 Loopback PKCE + Drive REST v3).

100% biblioteca estándar de Python (urllib, http.server, webbrowser, hashlib, json, tkinter),
compatible tanto con el Python de LibreOffice como con el Python del sistema, y verificable
offline mediante inyección de transporte HTTP.

Almacén por defecto (fuera del repositorio):
  %LOCALAPPDATA%\\Aquarius\\gdocs\\
    ├── client_config.json   (credenciales OAuth Desktop del usuario)
    ├── token.json           (access_token + refresh_token)
    ├── links.json           (mapeo documento local <-> Google Doc ID + estado sync)
    └── backups\\            (respaldos automáticos antes de sobrescribir por pull)
"""
import argparse
import base64
import datetime
import hashlib
import html
import http.server
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser

AQUI = os.path.dirname(os.path.abspath(__file__))

GOOGLE_AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URI = "https://www.googleapis.com/oauth2/v2/userinfo"
DRIVE_FILES_URI = "https://www.googleapis.com/drive/v3/files"
DRIVE_UPLOAD_URI = "https://www.googleapis.com/upload/drive/v3/files"

MIME_GDOC = "application/vnd.google-apps.document"
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MIME_ODT = "application/vnd.oasis.opendocument.text"

# F0.3: alcance mínimo. drive.file ("Recommended / Non-sensitive" en la tabla oficial de
# alcances) solo da acceso a los Google Docs creados o abiertos por Aquarius; con él la
# app puede publicarse «In production» sin verificación de alcances restringidos.
SCOPES_DEFECTO = (
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/userinfo.email",
)

MENSAJE_RECONECTAR = (
    "Google ya no acepta el acceso guardado (revocado o caducado). "
    "Abre Google Docs Sync y pulsa «Reconectar»."
)


class ReconexionRequerida(RuntimeError):
    """El refresh token fue rechazado (invalid_grant): hace falta volver a autorizar."""


def dir_gdocs(base_dir=None):
    if base_dir:
        return os.path.abspath(base_dir)
    env = os.environ.get("AQUARIUS_GDOCS_DIR", "").strip()
    if env:
        return os.path.abspath(env)
    la = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(la, "Aquarius", "gdocs")


def _atomico_escribir_json(ruta, datos):
    carp = os.path.dirname(os.path.abspath(ruta))
    os.makedirs(carp, exist_ok=True)
    tmp = "%s.%d.tmp" % (ruta, os.getpid())
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, ruta)


def _leer_json(ruta, defecto=None):
    if not ruta or not os.path.isfile(ruta):
        return {} if defecto is None else defecto
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {} if defecto is None else defecto


def sha256_bytes(datos):
    if isinstance(datos, str):
        datos = datos.encode("utf-8")
    return hashlib.sha256(datos or b"").hexdigest()


def _carpeta_docs_defecto():
    return os.path.join(os.path.expanduser("~"), "Documents", "Google Docs")


# ------------------------------------------------------------------ HTTP / Multipart

def _http_urllib(method, url, headers=None, body=None, timeout=25):
    req = urllib.request.Request(url, data=body, method=method.upper())
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status), dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        raw = b""
        try:
            raw = e.read()
        except Exception:
            pass
        return int(e.code), dict(e.headers or {}), raw


def _construir_multipart_related(metadata, media_bytes, media_mime=MIME_DOCX):
    boundary = "aquarius_sync_" + uuid.uuid4().hex
    meta_bytes = json.dumps(metadata, ensure_ascii=False).encode("utf-8")
    partes = [
        ("--" + boundary + "\r\n").encode("ascii"),
        b"Content-Type: application/json; charset=UTF-8\r\n\r\n",
        meta_bytes,
        b"\r\n",
        ("--" + boundary + "\r\n").encode("ascii"),
        ("Content-Type: %s\r\n\r\n" % media_mime).encode("ascii"),
        media_bytes,
        ("\r\n--" + boundary + "--\r\n").encode("ascii"),
    ]
    return b"".join(partes), "multipart/related; boundary=" + boundary


def _codigo_error_oauth(raw):
    """Código `error` de una respuesta OAuth (p. ej. 'invalid_grant'); '' si no aplica."""
    try:
        obj = json.loads((raw or b"").decode("utf-8", "replace"))
    except Exception:
        return ""
    if not isinstance(obj, dict):
        return ""
    err = obj.get("error")
    return err if isinstance(err, str) else ""


def mensaje_error_amigable(exc):
    """Texto en español llano para mostrar en el HUD o el gestor."""
    if isinstance(exc, ReconexionRequerida):
        return MENSAJE_RECONECTAR
    txt = str(exc or "")
    if txt.startswith("HTTP 404"):
        return ("Ese Google Doc no está disponible para Aquarius: con el permiso limitado "
                "(drive.file) solo puedo abrir documentos creados o abiertos desde Aquarius.")
    return txt


def extraer_id_google_doc(texto):
    """ID de un Google Doc a partir de su enlace (…/document/d/<ID>/…) o del ID suelto."""
    s = str(texto or "").strip()
    if not s:
        return ""
    m = re.search(r"/document/(?:u/\d+/)?d/([A-Za-z0-9_-]{10,})", s)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{25,}", s):
        return s
    return ""


def _extraer_error_api(status, raw):
    try:
        obj = json.loads(raw.decode("utf-8", "replace"))
        if isinstance(obj, dict):
            err = obj.get("error")
            if isinstance(err, dict):
                return "HTTP %s: %s" % (status, err.get("message") or err.get("status") or str(err))
            if err:
                return "HTTP %s: %s" % (status, obj.get("error_description") or err)
    except Exception:
        pass
    txt = (raw or b"").decode("utf-8", "replace").strip()
    return "HTTP %s: %s" % (status, txt[:220] if txt else "Error desconocido")


# ------------------------------------------------------------------ Credenciales y Token OAuth 2.0

def parsear_credenciales_google(fuente):
    """Acepta ruta a client_secret*.json, string JSON o dict (formato Google Cloud 'installed'/'web' o plano)."""
    if isinstance(fuente, (str, os.PathLike)):
        s = str(fuente).strip()
        if os.path.isfile(s):
            with open(s, encoding="utf-8-sig") as f:
                data = json.load(f)
        else:
            data = json.loads(s)
    elif isinstance(fuente, dict):
        data = dict(fuente)
    else:
        raise ValueError("Credenciales inválidas.")

    if "installed" in data and isinstance(data["installed"], dict):
        cfg = dict(data["installed"])
    elif "web" in data and isinstance(data["web"], dict):
        cfg = dict(data["web"])
    else:
        cfg = dict(data)

    cid = str(cfg.get("client_id") or "").strip()
    csec = str(cfg.get("client_secret") or "").strip()
    if not cid:
        raise ValueError("El archivo de credenciales no contiene 'client_id'.")
    return {
        "client_id": cid,
        "client_secret": csec,
        "auth_uri": str(cfg.get("auth_uri") or GOOGLE_AUTH_URI),
        "token_uri": str(cfg.get("token_uri") or GOOGLE_TOKEN_URI),
        "actualizado_iso": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def guardar_client_config(fuente, base_dir=None):
    cfg = parsear_credenciales_google(fuente)
    ruta = os.path.join(dir_gdocs(base_dir), "client_config.json")
    _atomico_escribir_json(ruta, cfg)
    return cfg


def buscar_credenciales_en_descargas(carpetas=None):
    """Busca el client_secret*.json más reciente y válido en Descargas/Escritorio (o carpetas dadas)."""
    if carpetas is None:
        home = os.path.expanduser("~")
        carpetas = [
            os.path.join(home, "Downloads"),
            os.path.join(home, "Descargas"),
            os.path.join(home, "Desktop"),
            os.path.join(home, "Escritorio"),
        ]
    candidatos = []
    for d in carpetas:
        if not d or not os.path.isdir(d):
            continue
        try:
            for nom in os.listdir(d):
                nl = nom.lower()
                if nl.endswith(".json") and ("client_secret" in nl or "credentials" in nl or "oauth" in nl):
                    full = os.path.join(d, nom)
                    if os.path.isfile(full):
                        candidatos.append((os.path.getmtime(full), full))
        except Exception:
            continue
    candidatos.sort(key=lambda par: par[0], reverse=True)
    for _mt, ruta in candidatos:
        try:
            parsear_credenciales_google(ruta)
            return ruta
        except Exception:
            continue
    return None


def cargar_client_config(base_dir=None):
    ruta = os.path.join(dir_gdocs(base_dir), "client_config.json")
    data = _leer_json(ruta)
    return data if isinstance(data, dict) and data.get("client_id") else None


def cargar_token(base_dir=None):
    ruta = os.path.join(dir_gdocs(base_dir), "token.json")
    data = _leer_json(ruta)
    return data if isinstance(data, dict) and (data.get("access_token") or data.get("refresh_token")) else None


def requiere_reconexion(base_dir=None):
    """True si Google rechazó el refresh token guardado (hay que pulsar «Reconectar»)."""
    return bool((cargar_token(base_dir) or {}).get("requiere_reconexion"))


def guardar_token(token_dict, base_dir=None):
    ruta = os.path.join(dir_gdocs(base_dir), "token.json")
    _atomico_escribir_json(ruta, token_dict)
    return ruta


def desconectar_cuenta(base_dir=None):
    ruta = os.path.join(dir_gdocs(base_dir), "token.json")
    if os.path.isfile(ruta):
        try:
            os.remove(ruta)
            return True
        except OSError:
            return False
    return False


def generar_pkce():
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def construir_url_autorizacion(client_id, redirect_uri, state, code_challenge,
                               scopes=SCOPES_DEFECTO, auth_uri=GOOGLE_AUTH_URI):
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return auth_uri + "?" + urllib.parse.urlencode(params)


def intercambiar_codigo_oauth(code, code_verifier, redirect_uri, client_cfg, _http_fn=None):
    http_fn = _http_fn or _http_urllib
    payload = {
        "code": code,
        "client_id": client_cfg["client_id"],
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    }
    if client_cfg.get("client_secret"):
        payload["client_secret"] = client_cfg["client_secret"]
    body = urllib.parse.urlencode(payload).encode("utf-8")
    status, _hdrs, raw = http_fn(
        "POST",
        client_cfg.get("token_uri") or GOOGLE_TOKEN_URI,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        body=body,
    )
    if status < 200 or status >= 300:
        raise RuntimeError(_extraer_error_api(status, raw))
    tok = json.loads(raw.decode("utf-8"))
    ahora = time.time()
    return {
        "access_token": tok.get("access_token", ""),
        "refresh_token": tok.get("refresh_token", ""),
        "expires_at": ahora + int(tok.get("expires_in") or 3600),
        "token_type": tok.get("token_type", "Bearer"),
        "scope": tok.get("scope", ""),
    }


def refrescar_token_oauth(token_actual, client_cfg, _http_fn=None):
    http_fn = _http_fn or _http_urllib
    rt = (token_actual or {}).get("refresh_token")
    if not rt:
        raise RuntimeError("No hay refresh_token; vuelve a conectar tu cuenta de Google.")
    payload = {
        "refresh_token": rt,
        "client_id": client_cfg["client_id"],
        "grant_type": "refresh_token",
    }
    if client_cfg.get("client_secret"):
        payload["client_secret"] = client_cfg["client_secret"]
    body = urllib.parse.urlencode(payload).encode("utf-8")
    status, _hdrs, raw = http_fn(
        "POST",
        client_cfg.get("token_uri") or GOOGLE_TOKEN_URI,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        body=body,
    )
    if status < 200 or status >= 300:
        if status in (400, 401) and _codigo_error_oauth(raw) == "invalid_grant":
            raise ReconexionRequerida(MENSAJE_RECONECTAR)
        raise RuntimeError(_extraer_error_api(status, raw))
    tok = json.loads(raw.decode("utf-8"))
    nuevo = dict(token_actual)
    nuevo["access_token"] = tok.get("access_token", "")
    if tok.get("refresh_token"):
        nuevo["refresh_token"] = tok["refresh_token"]
    nuevo["expires_at"] = time.time() + int(tok.get("expires_in") or 3600)
    return nuevo


def obtener_email_usuario(access_token, _http_fn=None):
    http_fn = _http_fn or _http_urllib
    try:
        status, _hdrs, raw = http_fn(
            "GET",
            GOOGLE_USERINFO_URI,
            headers={"Authorization": "Bearer " + access_token},
        )
        if 200 <= status < 300:
            data = json.loads(raw.decode("utf-8"))
            return str(data.get("email") or "")
    except Exception:
        pass
    return ""


def asegurar_token_valido(base_dir=None, _http_fn=None):
    cfg = cargar_client_config(base_dir)
    if not cfg:
        raise RuntimeError("Falta configurar client_secret.json de Google Cloud.")
    tok = cargar_token(base_dir)
    if not tok:
        raise RuntimeError("No hay cuenta de Google conectada.")
    if tok.get("requiere_reconexion"):
        # Sin red: un token ya rechazado no se vuelve a intentar (evita el bucle de HTTP 400).
        raise ReconexionRequerida(MENSAJE_RECONECTAR)
    if tok.get("access_token") and float(tok.get("expires_at") or 0) > (time.time() + 60):
        return tok
    try:
        nuevo = refrescar_token_oauth(tok, cfg, _http_fn=_http_fn)
    except ReconexionRequerida:
        marcado = dict(tok)
        marcado["requiere_reconexion"] = True
        marcado["access_token"] = ""
        guardar_token(marcado, base_dir=base_dir)
        raise
    if not nuevo.get("email"):
        em = obtener_email_usuario(nuevo["access_token"], _http_fn=_http_fn)
        if em:
            nuevo["email"] = em
    guardar_token(nuevo, base_dir=base_dir)
    return nuevo


def conectar_oauth_navegador(base_dir=None, timeout=180, scopes=SCOPES_DEFECTO,
                             _http_fn=None, _open_url_fn=None):
    """Flujo completo OAuth 2.0 loopback (127.0.0.1) con PKCE para conectar Google Drive/Docs."""
    cfg = cargar_client_config(base_dir)
    if not cfg:
        raise RuntimeError("Primero importa tu archivo client_secret.json de Google Cloud.")

    verifier, challenge = generar_pkce()
    state = secrets.token_urlsafe(24)
    resultado = {"code": None, "error": None}
    ev = threading.Event()

    class _Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, _fmt, *_args):
            return

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            qs = urllib.parse.parse_qs(parsed.query)
            st = (qs.get("state") or [""])[0]
            err = (qs.get("error") or [""])[0]
            code = (qs.get("code") or [""])[0]
            if err:
                resultado["error"] = "Autorización rechazada: " + err
                cuerpo = "<h2>Autorización cancelada</h2><p>Puedes cerrar esta pestaña y volver a LibreOffice.</p>"
            elif st != state or not code:
                resultado["error"] = "Respuesta OAuth inválida (state/code)."
                cuerpo = "<h2>Error de verificación</h2><p>Vuelve a intentarlo desde Aquarius.</p>"
            else:
                resultado["code"] = code
                cuerpo = (
                    "<h2>¡Conectado con Google Docs!</h2>"
                    "<p>Ya puedes cerrar esta pestaña y volver a LibreOffice Writer.</p>"
                )
            html_doc = (
                "<!doctype html><html><head><meta charset='utf-8'>"
                "<title>Aquarius — Google Docs</title>"
                "<style>body{font-family:Segoe UI,sans-serif;background:#16191D;color:#E6E9EF;"
                "display:flex;align-items:center;justify-content:center;height:100vh;margin:0}"
                ".card{background:#1E2228;border:1px solid #313742;padding:28px 34px;max-width:440px;text-align:center}"
                "h2{color:#9FE3D6;margin-top:0}</style></head>"
                f"<body><div class='card'>{cuerpo}</div></body></html>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_doc)))
            self.end_headers()
            self.wfile.write(html_doc)
            ev.set()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = srv.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}/callback"
    srv_thread = threading.Thread(target=srv.serve_forever, daemon=True)
    srv_thread.start()
    try:
        auth_url = construir_url_autorizacion(
            cfg["client_id"], redirect_uri, state, challenge,
            scopes=scopes, auth_uri=cfg.get("auth_uri") or GOOGLE_AUTH_URI,
        )
        opener = _open_url_fn or webbrowser.open
        opener(auth_url)
        if not ev.wait(timeout=timeout):
            raise RuntimeError("Tiempo de espera agotado esperando la autorización en el navegador.")
        if resultado["error"]:
            raise RuntimeError(resultado["error"])
        tok = intercambiar_codigo_oauth(
            resultado["code"], verifier, redirect_uri, cfg, _http_fn=_http_fn
        )
        em = obtener_email_usuario(tok["access_token"], _http_fn=_http_fn)
        if em:
            tok["email"] = em
        guardar_token(tok, base_dir=base_dir)
        return tok
    finally:
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:
            pass


# ------------------------------------------------------------------ Google Drive v3 API

def obtener_metadatos_doc(doc_id, base_dir=None, _http_fn=None):
    http_fn = _http_fn or _http_urllib
    tok = asegurar_token_valido(base_dir=base_dir, _http_fn=http_fn)
    url = f"{DRIVE_FILES_URI}/{urllib.parse.quote(str(doc_id))}?fields=id,name,modifiedTime,webViewLink,trashed"
    status, _hdrs, raw = http_fn(
        "GET", url, headers={"Authorization": "Bearer " + tok["access_token"]}
    )
    if status < 200 or status >= 300:
        raise RuntimeError(_extraer_error_api(status, raw))
    return json.loads(raw.decode("utf-8"))


def crear_google_doc_desde_docx(titulo, docx_bytes, base_dir=None, _http_fn=None):
    http_fn = _http_fn or _http_urllib
    tok = asegurar_token_valido(base_dir=base_dir, _http_fn=http_fn)
    meta = {"name": str(titulo or "Sin título").strip() or "Sin título", "mimeType": MIME_GDOC}
    body, ctype = _construir_multipart_related(meta, docx_bytes, MIME_DOCX)
    url = DRIVE_UPLOAD_URI + "?uploadType=multipart&fields=id,name,modifiedTime,webViewLink"
    status, _hdrs, raw = http_fn(
        "POST", url,
        headers={"Authorization": "Bearer " + tok["access_token"], "Content-Type": ctype},
        body=body,
    )
    if status < 200 or status >= 300:
        raise RuntimeError(_extraer_error_api(status, raw))
    return json.loads(raw.decode("utf-8"))


def actualizar_google_doc_con_docx(doc_id, docx_bytes, titulo=None, base_dir=None, _http_fn=None):
    http_fn = _http_fn or _http_urllib
    tok = asegurar_token_valido(base_dir=base_dir, _http_fn=http_fn)
    meta = {"name": str(titulo).strip()} if titulo else {}
    body, ctype = _construir_multipart_related(meta, docx_bytes, MIME_DOCX)
    url = (
        f"{DRIVE_UPLOAD_URI}/{urllib.parse.quote(str(doc_id))}"
        "?uploadType=multipart&fields=id,name,modifiedTime,webViewLink"
    )
    status, _hdrs, raw = http_fn(
        "PATCH", url,
        headers={"Authorization": "Bearer " + tok["access_token"], "Content-Type": ctype},
        body=body,
    )
    if status < 200 or status >= 300:
        raise RuntimeError(_extraer_error_api(status, raw))
    return json.loads(raw.decode("utf-8"))


def descargar_google_doc_como(doc_id, formato="docx", base_dir=None, _http_fn=None):
    http_fn = _http_fn or _http_urllib
    tok = asegurar_token_valido(base_dir=base_dir, _http_fn=http_fn)
    fmt = (formato or "docx").strip().lower()
    mime = MIME_ODT if fmt == "odt" else MIME_DOCX
    url = (
        f"{DRIVE_FILES_URI}/{urllib.parse.quote(str(doc_id))}/export"
        f"?mimeType={urllib.parse.quote(mime, safe='')}"
    )
    status, _hdrs, raw = http_fn(
        "GET", url, headers={"Authorization": "Bearer " + tok["access_token"]}
    )
    if status < 200 or status >= 300:
        raise RuntimeError(_extraer_error_api(status, raw))
    return raw


# ------------------------------------------------------------------ Registro de vínculos y máquina de sync

def _estado_links_defecto():
    return {
        "version": 1,
        "settings": {
            "auto_sync_on_save": True,
            "auto_sync_interval_sec": 60,
            "local_docs_dir": _carpeta_docs_defecto(),
        },
        "links": {},
    }


def normalizar_clave_local(clave):
    s = str(clave or "").strip()
    if not s:
        return ""
    if s.lower().startswith("untitled:"):
        return s.lower()
    try:
        return os.path.normcase(os.path.normpath(os.path.abspath(s)))
    except Exception:
        return s.lower()


def cargar_links(base_dir=None):
    ruta = os.path.join(dir_gdocs(base_dir), "links.json")
    data = _leer_json(ruta)
    base = _estado_links_defecto()
    if isinstance(data, dict):
        if isinstance(data.get("settings"), dict):
            base["settings"].update(data["settings"])
        if isinstance(data.get("links"), dict):
            base["links"] = dict(data["links"])
    return base


def guardar_links(data, base_dir=None):
    ruta = os.path.join(dir_gdocs(base_dir), "links.json")
    _atomico_escribir_json(ruta, data)
    return ruta


def obtener_vinculo(clave_local, base_dir=None):
    data = cargar_links(base_dir)
    k = normalizar_clave_local(clave_local)
    if not k:
        return None
    v = data["links"].get(k)
    return dict(v) if isinstance(v, dict) else None


def guardar_vinculo(clave_local, entrada, base_dir=None):
    k = normalizar_clave_local(clave_local)
    if not k:
        raise ValueError("Clave local vacía para vínculo Google Docs.")
    data = cargar_links(base_dir)
    item = dict(entrada)
    item["local_key"] = k
    data["links"][k] = item
    guardar_links(data, base_dir)
    return item


def eliminar_vinculo(clave_local, base_dir=None):
    k = normalizar_clave_local(clave_local)
    data = cargar_links(base_dir)
    if k in data["links"]:
        del data["links"][k]
        guardar_links(data, base_dir)
        return True
    return False


def migrar_vinculo(clave_origen, clave_destino, base_dir=None):
    """Mueve un vínculo (p. ej. de 'untitled:Sin título 1' a la ruta guardada en disco)."""
    k_old = normalizar_clave_local(clave_origen)
    k_new = normalizar_clave_local(clave_destino)
    if not k_old or not k_new or k_old == k_new:
        return None
    data = cargar_links(base_dir)
    if k_old not in data["links"]:
        return None
    if k_new in data["links"] and data["links"][k_new].get("doc_id"):
        return dict(data["links"][k_new])
    entrada = dict(data["links"].pop(k_old))
    entrada["local_key"] = k_new
    if not k_new.startswith("untitled:"):
        entrada["local_path"] = clave_destino
    data["links"][k_new] = entrada
    guardar_links(data, base_dir)
    return entrada


def actualizar_config_sync(prefs, base_dir=None):
    data = cargar_links(base_dir)
    for k in ("auto_sync_on_save", "auto_sync_interval_sec", "local_docs_dir"):
        if k in prefs and prefs[k] is not None:
            data["settings"][k] = prefs[k]
    guardar_links(data, base_dir)
    return data["settings"]


def respaldar_archivo_local(ruta_local, base_dir=None, max_copias=20):
    if not ruta_local or not os.path.isfile(ruta_local):
        return ""
    bk_dir = os.path.join(dir_gdocs(base_dir), "backups")
    os.makedirs(bk_dir, exist_ok=True)
    nom = os.path.basename(ruta_local)
    raiz, ext = os.path.splitext(nom)
    sello = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = os.path.join(bk_dir, f"{raiz}-{sello}{ext}")
    shutil.copy2(ruta_local, dst)
    try:
        pref = raiz + "-"
        viejos = sorted(
            [os.path.join(bk_dir, f) for f in os.listdir(bk_dir) if f.startswith(pref)],
            reverse=True,
        )
        for sob in viejos[max_copias:]:
            os.remove(sob)
    except Exception:
        pass
    return dst


def decidir_accion_sync(link_entry, local_sha256, remote_mtime, forzar_direccion=""):
    """Determina la acción segura de sincronización sin sobrescribir cambios en conflicto."""
    dir_f = (forzar_direccion or "").strip().lower()
    if dir_f in ("push", "pull"):
        return dir_f
    last_sha = str((link_entry or {}).get("last_local_sha256") or "")
    last_rmt = str((link_entry or {}).get("last_remote_mtime") or "")
    local_changed = (not last_sha) or (local_sha256 != last_sha)
    remote_changed = bool(last_rmt) and bool(remote_mtime) and (str(remote_mtime) != last_rmt)
    if not local_changed and not remote_changed:
        return "in_sync"
    if local_changed and not remote_changed:
        return "push"
    if remote_changed and not local_changed:
        return "pull"
    return "conflict"


def clasificar_bajada(clave_local, motivo):
    """Cómo aplicar una bajada desde Google Docs (F0.5).

    - 'aplicar': documento sin guardar; la bajada abre una ventana nueva y no pisa nada.
    - 'confirmar': archivo en disco y el usuario la pidió (sincronizar ahora / resolver):
      se pregunta antes de reemplazar el archivo.
    - 'pendiente': archivo en disco y la detectó el sondeo o el guardado automático:
      no se descarga ni se toca nada; queda a la espera de que el usuario la dispare.
    """
    clave = str(clave_local or "").strip()
    if not clave or clave.lower().startswith("untitled:"):
        return "aplicar"
    return "confirmar" if str(motivo or "") == "manual" else "pendiente"


def marcar_bajada_pendiente(clave_local, base_dir=None):
    """Deja el vínculo en «pendiente» sin avanzar la marca remota (se volverá a ofrecer)."""
    link = obtener_vinculo(clave_local, base_dir=base_dir)
    if not link:
        return None
    link["last_status"] = "pendiente"
    link["last_error"] = ""
    return guardar_vinculo(clave_local, link, base_dir=base_dir)


def _resultado_reconectar(clave_local, link, doc_id, base_dir):
    link["last_status"] = "reconectar"
    link["last_error"] = MENSAJE_RECONECTAR
    guardar_vinculo(clave_local, link, base_dir=base_dir)
    return {"ok": False, "estado": "reconectar", "mensaje": MENSAJE_RECONECTAR,
            "doc_id": doc_id, "link": link}


def sincronizar_documento_datos(
    clave_local,
    titulo,
    local_docx_bytes,
    local_content_sha256="",
    forzar_direccion="",
    base_dir=None,
    _http_fn=None,
    bajada_permitida=True,
):
    """Ejecuta la máquina de estados de sincronización para un documento ya vinculado.

    Devuelve dict con keys:
      ok, estado ('sincronizado'|'sin_cambios'|'pull'|'pendiente'|'conflicto'|'reconectar'|
      'sin_vincular'|'error'), mensaje, doc_id, doc_url, remote_bytes (si estado=='pull'),
      remote_mtime, link.

    Con `bajada_permitida=False` una bajada no se descarga: el vínculo queda «pendiente».
    """
    link = obtener_vinculo(clave_local, base_dir=base_dir)
    if not link or not link.get("doc_id"):
        return {"ok": False, "estado": "sin_vincular", "mensaje": "Documento sin vincular a Google Docs."}

    doc_id = link["doc_id"]
    sha_local = local_content_sha256 or sha256_bytes(local_docx_bytes)

    try:
        meta = obtener_metadatos_doc(doc_id, base_dir=base_dir, _http_fn=_http_fn)
    except ReconexionRequerida:
        return _resultado_reconectar(clave_local, link, doc_id, base_dir)
    except Exception as e:
        link["last_status"] = "error"
        link["last_error"] = str(e)
        guardar_vinculo(clave_local, link, base_dir=base_dir)
        return {"ok": False, "estado": "error", "mensaje": str(e), "doc_id": doc_id, "link": link}

    if meta.get("trashed"):
        msg = "El Google Doc vinculado está en la papelera."
        link["last_status"] = "error"
        link["last_error"] = msg
        guardar_vinculo(clave_local, link, base_dir=base_dir)
        return {"ok": False, "estado": "error", "mensaje": msg, "doc_id": doc_id, "link": link}

    remote_mtime = str(meta.get("modifiedTime") or "")
    accion = decidir_accion_sync(link, sha_local, remote_mtime, forzar_direccion=forzar_direccion)

    if accion == "in_sync":
        link["last_status"] = "sincronizado"
        link["last_error"] = ""
        guardar_vinculo(clave_local, link, base_dir=base_dir)
        return {
            "ok": True,
            "estado": "sin_cambios",
            "mensaje": "Google Docs ya está al día.",
            "doc_id": doc_id,
            "doc_url": link.get("doc_url") or meta.get("webViewLink", ""),
            "remote_mtime": remote_mtime,
            "link": link,
        }

    if accion == "conflict":
        link["last_status"] = "conflicto"
        link["last_error"] = "Cambios locales y en Google Docs desde la última sincronización."
        guardar_vinculo(clave_local, link, base_dir=base_dir)
        return {
            "ok": False,
            "estado": "conflicto",
            "mensaje": "Hay cambios tanto en Writer como en Google Docs.",
            "doc_id": doc_id,
            "doc_title": meta.get("name") or link.get("doc_title", ""),
            "doc_url": meta.get("webViewLink") or link.get("doc_url", ""),
            "remote_mtime": remote_mtime,
            "link": link,
        }

    if accion == "push":
        try:
            upd = actualizar_google_doc_con_docx(
                doc_id, local_docx_bytes, titulo=titulo, base_dir=base_dir, _http_fn=_http_fn
            )
            ahora_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            link["doc_title"] = upd.get("name") or titulo or link.get("doc_title", "")
            link["doc_url"] = upd.get("webViewLink") or link.get("doc_url", f"https://docs.google.com/document/d/{doc_id}/edit")
            link["last_remote_mtime"] = str(upd.get("modifiedTime") or remote_mtime)
            link["last_local_sha256"] = sha_local
            link["last_sync_iso"] = ahora_iso
            link["last_status"] = "sincronizado"
            link["last_error"] = ""
            guardar_vinculo(clave_local, link, base_dir=base_dir)
            return {
                "ok": True,
                "estado": "sincronizado",
                "mensaje": f"Sincronizado con Google Docs ({link['doc_title']}).",
                "doc_id": doc_id,
                "doc_url": link["doc_url"],
                "remote_mtime": link["last_remote_mtime"],
                "link": link,
            }
        except ReconexionRequerida:
            return _resultado_reconectar(clave_local, link, doc_id, base_dir)
        except Exception as e:
            link["last_status"] = "error"
            link["last_error"] = str(e)
            guardar_vinculo(clave_local, link, base_dir=base_dir)
            return {"ok": False, "estado": "error", "mensaje": str(e), "doc_id": doc_id, "link": link}

    # accion == "pull"
    if not bajada_permitida:
        # F0.5: el sondeo/guardado automático no reemplaza un archivo en disco por su cuenta.
        # Se avisa sin descargar y sin avanzar last_remote_mtime, para volver a ofrecerla.
        link["last_status"] = "pendiente"
        link["last_error"] = ""
        guardar_vinculo(clave_local, link, base_dir=base_dir)
        return {
            "ok": True,
            "estado": "pendiente",
            "mensaje": "Hay cambios en Google Docs. Pulsa «Sincronizar ahora» para revisarlos y aplicarlos.",
            "doc_id": doc_id,
            "doc_title": meta.get("name") or link.get("doc_title", ""),
            "doc_url": meta.get("webViewLink") or link.get("doc_url", ""),
            "remote_mtime": remote_mtime,
            "link": link,
        }
    try:
        raw_doc = descargar_google_doc_como(doc_id, formato="docx", base_dir=base_dir, _http_fn=_http_fn)
        return {
            "ok": True,
            "estado": "pull",
            "mensaje": f"Nueva versión descargada desde Google Docs ({meta.get('name', doc_id)}).",
            "doc_id": doc_id,
            "doc_title": meta.get("name") or link.get("doc_title", ""),
            "doc_url": meta.get("webViewLink") or link.get("doc_url", ""),
            "remote_mtime": remote_mtime,
            "remote_bytes": raw_doc,
            "link": link,
        }
    except ReconexionRequerida:
        return _resultado_reconectar(clave_local, link, doc_id, base_dir)
    except Exception as e:
        link["last_status"] = "error"
        link["last_error"] = str(e)
        guardar_vinculo(clave_local, link, base_dir=base_dir)
        return {"ok": False, "estado": "error", "mensaje": str(e), "doc_id": doc_id, "link": link}


def resumen_estado_para_hud(clave_local, base_dir=None):
    """Resumen compacto para el JSON del HUD Aquarius sin red."""
    cfg = cargar_client_config(base_dir)
    tok = cargar_token(base_dir)
    links_data = cargar_links(base_dir)
    vin = obtener_vinculo(clave_local, base_dir=base_dir) if clave_local else None
    settings = links_data.get("settings") or {}
    reconectar = bool((tok or {}).get("requiere_reconexion"))
    estado = (vin or {}).get("last_status", "sin_vincular" if not vin else "vinculado")
    error = (vin or {}).get("last_error", "")
    if reconectar:
        estado, error = "reconectar", MENSAJE_RECONECTAR
    return {
        "configurado": bool(cfg),
        "conectado": bool(tok),
        "reconectar": reconectar,
        "email": (tok or {}).get("email", ""),
        "vinculado": bool(vin and vin.get("doc_id")),
        "doc_id": (vin or {}).get("doc_id", ""),
        "doc_title": (vin or {}).get("doc_title", ""),
        "doc_url": (vin or {}).get("doc_url", ""),
        "auto_sync": bool((vin or {}).get("auto_sync", settings.get("auto_sync_on_save", True))),
        "auto_sync_on_save": bool(settings.get("auto_sync_on_save", True)),
        "last_sync_iso": (vin or {}).get("last_sync_iso", ""),
        "estado": estado,
        "error": error,
    }


# ------------------------------------------------------------------ Interfaz Tkinter (Win10 nativo)

class RastreadorOperaciones:
    """Una sola operación de Google Docs activa por ventana gestora."""

    def __init__(self):
        self._siguiente = 0
        self.activa = False
        self.accion = ""
        self.id_actual = None
        self.inicio_ts = 0.0

    def iniciar(self, accion):
        if self.activa:
            return None
        self._siguiente += 1
        self.activa = True
        self.accion = str(accion or "")
        self.id_actual = self._siguiente
        self.inicio_ts = time.time()
        return self.id_actual

    def terminar(self, op_id):
        if not self.activa or op_id is None or str(op_id) != str(self.id_actual):
            return False
        self.activa = False
        self.accion = ""
        self.id_actual = None
        self.inicio_ts = 0.0
        return True


def es_respuesta_final(respuesta, op_id):
    """True solo para la respuesta final correlacionada con la operación activa."""
    if not isinstance(respuesta, dict) or op_id is None:
        return False
    if str(respuesta.get("op_id")) != str(op_id):
        return False
    if respuesta.get("pendiente"):
        return False
    mensaje = str(respuesta.get("mensaje") or "")
    if mensaje.startswith("Sincronizando") or mensaje.startswith("Creando Google Doc"):
        return False
    return True


def leer_respuesta_si_final(ruta_resp, op_id):
    if not ruta_resp:
        return None
    try:
        with open(ruta_resp, encoding="utf-8") as f:
            datos = json.load(f)
    except Exception:
        return None
    return datos if es_respuesta_final(datos, op_id) else None


def _enviar_cmd(ruta_cmd, payload):
    if not ruta_cmd:
        return
    p = dict(payload)
    p["nonce"] = str(int(time.time() * 1000))
    _atomico_escribir_json(ruta_cmd, p)


class GoogleDocsSyncUI:
    """Gestor de cuenta OAuth, vínculos y sincronización con Google Docs (Windows 10 nativo)."""

    def __init__(self, root, doc_key="", doc_titulo="Sin título", ruta_cmd=None, base_dir=None,
                 modo="gestor", oscuro=True, _http_fn=None, ruta_resp=None):
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk

        self.tk = tk
        self.ttk = ttk
        self.filedialog = filedialog
        self.messagebox = messagebox

        self.root = root
        self.doc_key = doc_key
        self.doc_titulo = doc_titulo or "Sin título"
        self.ruta_cmd = ruta_cmd
        if ruta_resp:
            self.ruta_resp = ruta_resp
        elif ruta_cmd:
            self.ruta_resp = os.path.join(os.path.dirname(os.path.abspath(ruta_cmd)), "aquarius-resp.json")
        else:
            self.ruta_resp = None
        self._vivo = True
        self._tracker = RastreadorOperaciones()
        self._op_actual = None
        self._poll_job = None
        self._botones_mutables = []
        self.base_dir = base_dir
        self.modo = modo
        self.oscuro = bool(oscuro)
        self._http_fn = _http_fn

        if self.oscuro:
            self.c = {
                "bg": "#15181D", "panel": "#1E2228", "surface": "#262C36", "borde": "#353C49",
                "fg": "#EEF1F6", "muted": "#9AA4B4", "hover": "#2F3847",
                "accent": "#3B82F6", "ok": "#34D399", "ok_soft": "#17342C",
                "warn": "#FBBF24", "warn_soft": "#3A2C16", "err": "#F87171",
            }
        else:
            self.c = {
                "bg": "#F3F4F6", "panel": "#FFFFFF", "surface": "#E5E7EB", "borde": "#D0D7DE",
                "fg": "#1F2328", "muted": "#57606A", "hover": "#DCE4EF",
                "accent": "#185ABD", "ok": "#059669", "ok_soft": "#DDF4EA",
                "warn": "#D97706", "warn_soft": "#FEF3C7", "err": "#DC2626",
            }

        self._construir()
        self._refrescar_estado()
        try:
            self.root.protocol("WM_DELETE_WINDOW", self._al_cerrar)
        except Exception:
            pass
        self._programar_poll_resp()

    def _btn(self, parent, texto, cmd, fg=None, font_size=9, padx=10, pady=4):
        c = self.c
        bg0 = c["surface"]
        b = self.tk.Button(
            parent, text=texto, bg=bg0, fg=fg or c["fg"], relief="flat",
            highlightbackground=c["borde"], highlightthickness=1,
            activebackground=c["hover"], activeforeground=fg or c["fg"],
            padx=padx, pady=pady, cursor="hand2", font=("Segoe UI", font_size),
            command=cmd,
        )
        b.bind("<Enter>", lambda _e, w=b: w.configure(bg=c["hover"]))
        b.bind("<Leave>", lambda _e, w=b, bg_base=bg0: w.configure(bg=bg_base))
        self._botones_mutables.append(b)
        return b

    def _ventana_viva(self):
        if not getattr(self, "_vivo", True):
            return False
        try:
            return bool(self.root.winfo_exists())
        except Exception:
            return False

    def _al_cerrar(self):
        self._vivo = False
        if getattr(self, "_poll_job", None):
            try:
                self.root.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        try:
            self.root.destroy()
        except Exception:
            pass

    def _despachar_ui(self, fn):
        if not self._ventana_viva():
            return
        try:
            self.root.after(0, fn)
        except Exception:
            pass

    def _set_ocupado(self, ocupado):
        for b in getattr(self, "_botones_mutables", []):
            try:
                b.configure(state="disabled" if ocupado else "normal")
            except Exception:
                pass

    def _iniciar_operacion(self, accion, mensaje):
        op_id = self._tracker.iniciar(accion)
        if op_id is None:
            if self._ventana_viva() and hasattr(self, "lbl_pie"):
                self.lbl_pie.configure(text="Ya hay una operación de Google Docs en curso; espera a que termine.")
            return None
        self._op_actual = op_id
        self._set_ocupado(True)
        if mensaje and self._ventana_viva() and hasattr(self, "lbl_pie"):
            self.lbl_pie.configure(text=mensaje)
        return op_id

    def _terminar_operacion(self, op_id, mensaje=None, refrescar=False):
        if op_id is None:
            return False
        if not self._tracker.terminar(op_id):
            return False
        if self._op_actual == op_id:
            self._op_actual = None
        self._set_ocupado(False)
        if self._ventana_viva():
            if refrescar:
                self._refrescar_estado()
            if mensaje and hasattr(self, "lbl_pie"):
                self.lbl_pie.configure(text=mensaje)
        return True

    def _enviar_cmd_op(self, op_id, payload):
        p = dict(payload)
        if op_id is not None:
            p["op_id"] = op_id
        _enviar_cmd(self.ruta_cmd, p)

    def _programar_poll_resp(self):
        if not getattr(self, "ruta_resp", None) or not self._vivo:
            return
        try:
            self._poll_job = self.root.after(300, self._poll_resp)
        except Exception:
            self._poll_job = None

    def _poll_resp(self):
        self._poll_job = None
        if not self._ventana_viva():
            return
        op_id = self._op_actual
        accion = self._tracker.accion if self._tracker.activa else ""
        if op_id is not None and accion in ("crear", "sincronizar", "vincular", "abrir", "resolver"):
            res = leer_respuesta_si_final(self.ruta_resp, op_id)
            if res is not None:
                self._al_recibir_respuesta_bridge(res)
            elif time.time() - self._tracker.inicio_ts > 120:
                self._terminar_operacion(
                    op_id,
                    mensaje="Writer no respondió a tiempo. Revisa el HUD y vuelve a intentarlo.",
                    refrescar=True)
        self._programar_poll_resp()

    def _al_recibir_respuesta_bridge(self, res):
        if not self._ventana_viva():
            return
        op_id = self._op_actual
        accion = self._tracker.accion if self._tracker.activa else ""
        ok = bool(res.get("ok"))
        mensaje = str(res.get("mensaje") or ("Listo." if ok else "Error de sincronización."))
        self._terminar_operacion(op_id, mensaje=mensaje, refrescar=True)
        if accion == "resolver" and ok:
            self._al_cerrar()

    def _construir(self):
        tk = self.tk
        c = self.c
        self.root.title("Aquarius — Sincronización automática con Google Docs")
        self.root.configure(bg=c["bg"])
        self.root.geometry("768x470" if self.modo == "gestor" else "540x320")
        self.root.minsize(640 if self.modo == "gestor" else 480, 430 if self.modo == "gestor" else 260)

        marco = tk.Frame(self.root, bg=c["bg"], highlightbackground=c["borde"], highlightthickness=1)
        marco.pack(fill="both", expand=True, padx=8, pady=8)

        hdr = tk.Frame(marco, bg=c["panel"], highlightbackground=c["borde"], highlightthickness=1, padx=14, pady=10)
        hdr.pack(fill="x", padx=6, pady=(6, 4))
        tk.Label(hdr, text="Google Docs Sync", bg=c["panel"], fg=c["fg"],
                 font=("Segoe UI", 13, "bold")).pack(side="left")
        self.lbl_cuenta = tk.Label(hdr, text="…", bg=c["surface"], fg=c["muted"],
                                   font=("Segoe UI", 8, "bold"), padx=8, pady=3)
        self.lbl_cuenta.pack(side="right")

        if self.modo == "conflicto":
            self._construir_conflicto(marco)
            return

        # Panel 1: Cuenta Google (OAuth 2.0)
        p_auth = tk.Frame(marco, bg=c["panel"], highlightbackground=c["borde"], highlightthickness=1, padx=12, pady=10)
        p_auth.pack(fill="x", padx=6, pady=4)
        tk.Label(p_auth, text="1. CUENTA DE GOOGLE (OAUTH 2.0 LOCAL)", bg=c["panel"], fg=c["muted"],
                 font=("Segoe UI", 8, "bold"), anchor="w").pack(fill="x")
        self.lbl_auth_info = tk.Label(p_auth, text="", bg=c["panel"], fg=c["fg"],
                                      font=("Segoe UI", 9), anchor="w", justify="left")
        self.lbl_auth_info.pack(fill="x", pady=(4, 6))
        f_ab = tk.Frame(p_auth, bg=c["panel"])
        f_ab.pack(fill="x")
        self._btn(f_ab, "Importar JSON…", self._importar_credenciales, padx=9).pack(side="left", padx=(0, 5))
        self._btn(f_ab, "Auto-detectar en Descargas", self._autodetectar_credenciales, padx=9).pack(side="left", padx=(0, 5))
        self._btn(f_ab, "Pegar JSON", self._pegar_credenciales, padx=9).pack(side="left", padx=(0, 5))
        self.btn_conectar = tk.Button(f_ab, text="Conectar cuenta", bg=c["accent"], fg="#FFFFFF",
                                      relief="flat", padx=11, pady=4, cursor="hand2", font=("Segoe UI", 9, "bold"),
                                      command=self._conectar_google)
        self.btn_conectar.pack(side="left", padx=(0, 5))
        self._botones_mutables.append(self.btn_conectar)
        self._btn(f_ab, "Guía OAuth", self._mostrar_guia_oauth, padx=9).pack(side="left", padx=(0, 5))
        self.btn_desconectar = self._btn(f_ab, "Desconectar", self._desconectar, fg=c["err"], padx=10)
        self.btn_desconectar.pack(side="right")

        # Panel 2: Documento actual en Writer
        p_doc = tk.Frame(marco, bg=c["panel"], highlightbackground=c["borde"], highlightthickness=1, padx=12, pady=10)
        p_doc.pack(fill="x", padx=6, pady=4)
        tk.Label(p_doc, text=f"2. DOCUMENTO ACTUAL: {self.doc_titulo}", bg=c["panel"], fg=c["muted"],
                 font=("Segoe UI", 8, "bold"), anchor="w").pack(fill="x")
        self.lbl_doc_estado = tk.Label(p_doc, text="", bg=c["panel"], fg=c["fg"],
                                       font=("Segoe UI", 9), anchor="w", justify="left")
        self.lbl_doc_estado.pack(fill="x", pady=(4, 6))

        self.var_autosave = tk.BooleanVar(value=True)
        tk.Checkbutton(
            p_doc, text="Sincronizar automáticamente al guardar (Ctrl+G) y revisar cambios cada 60 s",
            variable=self.var_autosave, bg=c["panel"], fg=c["fg"],
            selectcolor="#121519" if self.oscuro else "#FFFFFF",
            activebackground=c["panel"], activeforeground=c["fg"],
            font=("Segoe UI", 9), command=self._toggle_autosync,
        ).pack(anchor="w", pady=(0, 6))

        f_db = tk.Frame(p_doc, bg=c["panel"])
        f_db.pack(fill="x")
        self.btn_crear = tk.Button(f_db, text="Crear nuevo Google Doc y vincular", bg=c["accent"], fg="#FFFFFF",
                                   relief="flat", padx=10, pady=4, cursor="hand2", font=("Segoe UI", 9, "bold"),
                                   command=self._crear_y_vincular)
        self.btn_crear.pack(side="left", padx=(0, 6))
        self._botones_mutables.append(self.btn_crear)
        self._btn(f_db, "Sincronizar ahora", self._sincronizar_ahora).pack(side="left", padx=(0, 6))
        self._btn(f_db, "Abrir en navegador", self._abrir_web).pack(side="left", padx=(0, 6))
        self._btn(f_db, "Desvincular", self._desvincular, fg=c["muted"]).pack(side="right")

        # Panel 3: Abrir un Google Doc por enlace (con drive.file no hay lista de todo tu Drive)
        p_lib = tk.Frame(marco, bg=c["panel"], highlightbackground=c["borde"], highlightthickness=1, padx=12, pady=10)
        p_lib.pack(fill="x", padx=6, pady=4)
        tk.Label(p_lib, text="3. ABRIR UN GOOGLE DOC POR ENLACE", bg=c["panel"], fg=c["muted"],
                 font=("Segoe UI", 8, "bold"), anchor="w").pack(fill="x")
        tk.Label(p_lib, text="Pega el enlace de un Google Doc creado con Aquarius para abrirlo en Writer "
                             "ya vinculado. Por seguridad, Aquarius no ve el resto de tu Google Drive.",
                 bg=c["panel"], fg=c["fg"], font=("Segoe UI", 9), anchor="w", justify="left",
                 wraplength=680).pack(fill="x", pady=(4, 6))
        f_bus = tk.Frame(p_lib, bg=c["panel"])
        f_bus.pack(fill="x")
        self.var_enlace = tk.StringVar()
        ent = tk.Entry(f_bus, textvariable=self.var_enlace, bg="#121519" if self.oscuro else "#FFFFFF",
                       fg=c["fg"], insertbackground=c["fg"], relief="flat",
                       highlightbackground=c["borde"], highlightthickness=1, font=("Segoe UI", 9))
        ent.pack(side="left", fill="x", expand=True, ipady=3)
        ent.bind("<Return>", lambda _e: self._abrir_por_enlace())
        self.btn_abrir_enlace = tk.Button(f_bus, text="Abrir en Writer", bg=c["accent"], fg="#FFFFFF",
                                          relief="flat", padx=12, pady=4, cursor="hand2",
                                          font=("Segoe UI", 9, "bold"), command=self._abrir_por_enlace)
        self.btn_abrir_enlace.pack(side="left", padx=(6, 0))
        self._botones_mutables.append(self.btn_abrir_enlace)

        self.lbl_pie = tk.Label(marco, text="Listo.", bg=c["bg"], fg=c["muted"], font=("Segoe UI", 8), anchor="w")
        self.lbl_pie.pack(fill="x", padx=8, pady=(0, 4))

    def _construir_conflicto(self, marco):
        tk = self.tk
        c = self.c
        vin = obtener_vinculo(self.doc_key, self.base_dir) or {}
        p = tk.Frame(marco, bg=c["panel"], highlightbackground=c["borde"], highlightthickness=1, padx=14, pady=12)
        p.pack(fill="both", expand=True, padx=6, pady=6)
        tk.Label(p, text="Conflicto de sincronización detectado", bg=c["panel"], fg=c["warn"],
                 font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
        tk.Label(
            p,
            text=(
                f"Tanto tu documento en LibreOffice Writer («{self.doc_titulo}») como Google Docs "
                f"(«{vin.get('doc_title', '')}») cambiaron desde la última sincronización.\n\n"
                "Elige qué versión conservar (si bajas desde Google Docs se guarda primero una copia local de respaldo):"
            ),
            bg=c["panel"], fg=c["fg"], font=("Segoe UI", 9), anchor="w", justify="left", wraplength=480,
        ).pack(fill="x", pady=(8, 12))
        fb = tk.Frame(p, bg=c["panel"])
        fb.pack(fill="x")
        self.btn_resolver_push = tk.Button(fb, text="Subir versión de Writer → Google Docs", bg=c["accent"], fg="#FFFFFF",
                                           relief="flat", padx=10, pady=5, cursor="hand2", font=("Segoe UI", 9, "bold"),
                                           command=lambda: self._resolver("push"))
        self.btn_resolver_push.pack(fill="x", pady=3)
        self._botones_mutables.append(self.btn_resolver_push)
        self.btn_resolver_pull = tk.Button(fb, text="Bajar versión de Google Docs → Writer (con respaldo)", bg="#262C36" if self.oscuro else "#E5E7EB",
                                           fg=c["fg"], relief="flat", highlightbackground=c["borde"], highlightthickness=1,
                                           padx=10, pady=5, cursor="hand2", font=("Segoe UI", 9),
                                           command=lambda: self._resolver("pull"))
        self.btn_resolver_pull.pack(fill="x", pady=3)
        self._botones_mutables.append(self.btn_resolver_pull)
        tk.Button(fb, text="Abrir Google Doc en el navegador", bg="#262C36" if self.oscuro else "#E5E7EB",
                  fg=c["muted"], relief="flat", highlightbackground=c["borde"], highlightthickness=1,
                  padx=10, pady=4, cursor="hand2", font=("Segoe UI", 9),
                  command=self._abrir_web).pack(fill="x", pady=3)
        self.lbl_pie = tk.Label(marco, text="Elige una versión para resolver el conflicto.", bg=c["bg"],
                                fg=c["muted"], font=("Segoe UI", 8), anchor="w")
        self.lbl_pie.pack(fill="x", padx=8, pady=(0, 4))

    def _resolver(self, direccion):
        if not self.ruta_cmd:
            if hasattr(self, "lbl_pie"):
                self.lbl_pie.configure(text="Sin puente con Writer: abre el conflicto desde Writer para resolverlo.")
            return
        op_id = self._iniciar_operacion("resolver", "Resolviendo conflicto con Google Docs…")
        if op_id is None:
            return
        self._enviar_cmd_op(op_id, {"accion": "gdocs_resolver_conflicto", "direccion": direccion})

    def _refrescar_estado(self):
        if not self._ventana_viva():
            return
        est = resumen_estado_para_hud(self.doc_key, self.base_dir)
        if hasattr(self, "btn_conectar"):
            self.btn_conectar.configure(text="Reconectar" if est.get("reconectar") else "Conectar cuenta")
        if est.get("reconectar"):
            self.lbl_cuenta.configure(text="⚠ Reconectar", fg=self.c["warn"], bg=self.c["warn_soft"])
            if hasattr(self, "lbl_auth_info"):
                self.lbl_auth_info.configure(
                    text="Google ya no acepta el acceso guardado (revocado o caducado). "
                         "Pulsa «Reconectar» para autorizar de nuevo; la sincronización está en pausa.")
        elif est["conectado"]:
            em = est["email"] or "Cuenta conectada"
            self.lbl_cuenta.configure(text=f"● {em}", fg=self.c["ok"], bg=self.c["ok_soft"])
            if hasattr(self, "lbl_auth_info"):
                self.lbl_auth_info.configure(text=f"Conectado como {em}. Listo para sincronizar en vivo.")
        elif est["configurado"]:
            self.lbl_cuenta.configure(text="○ Falta iniciar sesión", fg=self.c["warn"], bg=self.c["warn_soft"])
            if hasattr(self, "lbl_auth_info"):
                self.lbl_auth_info.configure(text="Credenciales importadas. Haz clic en «Conectar cuenta de Google».")
        else:
            self.lbl_cuenta.configure(text="○ Sin configurar", fg=self.c["muted"], bg=self.c["surface"])
            if hasattr(self, "lbl_auth_info"):
                self.lbl_auth_info.configure(
                    text="Paso único: descarga tu OAuth Desktop 'client_secret_*.json' en Google Cloud Console e impórtalo aquí."
                )

        if hasattr(self, "lbl_doc_estado"):
            if est["vinculado"]:
                ult = est["last_sync_iso"] or "pendiente"
                self.lbl_doc_estado.configure(
                    text=f"Vinculado a «{est['doc_title']}» · Estado: {est['estado']} · Último sync: {ult}"
                    + (f"\nError: {est['error']}" if est["error"] else "")
                )
            else:
                self.lbl_doc_estado.configure(text="Este documento aún no está vinculado a ningún Google Doc.")
            self.var_autosave.set(bool(est["auto_sync"]))

    def _mostrar_guia_oauth(self):
        abrir = self.messagebox.askyesno(
            "Configurar OAuth Desktop en Google Cloud",
            "Pasos (una sola vez, gratis con tu cuenta Google):\n\n"
            "1. Abre Google Cloud Console y crea un proyecto.\n"
            "2. En 'APIs y servicios > Biblioteca', habilita 'Google Drive API'.\n"
            "3. En 'Pantalla de consentimiento OAuth': tipo de usuario 'Externo' y pulsa "
            "'Publicar app' para dejarla 'En producción' (si queda 'En prueba', Google corta "
            "el acceso cada 7 días). Aquarius solo pide el permiso limitado 'drive.file'.\n"
            "4. En 'Credenciales > Crear credenciales > ID de cliente OAuth', elige 'App de escritorio', "
            "descarga el JSON e impórtalo con «Importar JSON…».\n"
            "5. Al conectar, Google avisará de que la app no está verificada: es tu propia app; "
            "pulsa 'Configuración avanzada' > 'Ir a … (no seguro)' para continuar.\n\n"
            "¿Abrir Google Cloud Console en el navegador ahora?",
            parent=self.root,
        )
        if abrir:
            webbrowser.open("https://console.cloud.google.com/apis/credentials")

    def _importar_credenciales(self):
        ruta = self.filedialog.askopenfilename(
            parent=self.root,
            title="Seleccionar client_secret_*.json de Google Cloud",
            filetypes=[("Credenciales JSON", "*.json"), ("Todos", "*.*")],
        )
        if not ruta:
            return
        try:
            guardar_client_config(ruta, self.base_dir)
            self._refrescar_estado()
            self.lbl_pie.configure(text="Credenciales guardadas. Ahora haz clic en «Conectar cuenta».")
        except Exception as e:
            self.messagebox.showerror("Credenciales inválidas", str(e), parent=self.root)

    def _autodetectar_credenciales(self):
        ruta = buscar_credenciales_en_descargas()
        if not ruta:
            self.messagebox.showinfo(
                "No encontrado en Descargas",
                "No encontré ningún client_secret_*.json válido en tu carpeta Descargas ni en Escritorio.\n\n"
                "Descárgalo desde Google Cloud Console o usa «Importar JSON…».",
                parent=self.root,
            )
            return
        try:
            guardar_client_config(ruta, self.base_dir)
            self._refrescar_estado()
            self.lbl_pie.configure(text=f"Importado automáticamente: {os.path.basename(ruta)}. Haz clic en «Conectar cuenta».")
        except Exception as e:
            self.messagebox.showerror("Credenciales inválidas", str(e), parent=self.root)

    def _pegar_credenciales(self):
        try:
            txt = self.root.clipboard_get()
        except Exception:
            txt = ""
        if not txt or "{" not in txt:
            self.messagebox.showinfo(
                "Portapapeles sin JSON",
                "Copia primero el contenido JSON de tu credencial OAuth al portapapeles.",
                parent=self.root,
            )
            return
        try:
            guardar_client_config(txt, self.base_dir)
            self._refrescar_estado()
            self.lbl_pie.configure(text="Credenciales pegadas y validadas. Haz clic en «Conectar cuenta».")
        except Exception as e:
            self.messagebox.showerror("JSON inválido", str(e), parent=self.root)

    def _conectar_google(self):
        if self._tracker.activa:
            self.lbl_pie.configure(text="Ya hay una operación de Google Docs en curso; espera a que termine.")
            return
        if not cargar_client_config(self.base_dir):
            self.messagebox.showwarning("Falta client_secret.json",
                                        "Primero importa tu archivo client_secret.json de Google Cloud.",
                                        parent=self.root)
            return
        op_id = self._iniciar_operacion("conectar", "Abriendo navegador para autorizar acceso a Google Docs…")
        if op_id is None:
            return

        def _hilo():
            try:
                tok = conectar_oauth_navegador(base_dir=self.base_dir, _http_fn=self._http_fn)
                self._despachar_ui(lambda: self._tras_oauth(True, tok.get("email") or "conectado", op_id))
            except Exception as exc:
                self._despachar_ui(lambda m=str(exc): self._tras_oauth(False, m, op_id))

        threading.Thread(target=_hilo, daemon=True).start()

    def _tras_oauth(self, ok, info, op_id=None):
        if not self._ventana_viva():
            return
        if op_id is not None:
            self._terminar_operacion(op_id)
        else:
            self._set_ocupado(False)
        self._refrescar_estado()
        if ok:
            self.lbl_pie.configure(text=f"Conectado con Google: {info}")
            _enviar_cmd(self.ruta_cmd, {"accion": "gdocs_refrescar_estado"})
        else:
            self.lbl_pie.configure(text="Error de conexión: " + info)
            self.messagebox.showerror("Error OAuth", info, parent=self.root)

    def _desconectar(self):
        if self._tracker.activa:
            self.lbl_pie.configure(text="Espera a que termine la operación en curso.")
            return
        desconectar_cuenta(self.base_dir)
        self._refrescar_estado()
        _enviar_cmd(self.ruta_cmd, {"accion": "gdocs_refrescar_estado"})
        self.lbl_pie.configure(text="Cuenta de Google desconectada.")

    def _toggle_autosync(self):
        if self._tracker.activa:
            self._refrescar_estado()
            return
        val = bool(self.var_autosave.get())
        actualizar_config_sync({"auto_sync_on_save": val}, self.base_dir)
        _enviar_cmd(self.ruta_cmd, {"accion": "gdocs_toggle_autosync", "valor": val})
        self.lbl_pie.configure(text="Auto-sync al guardar " + ("activado." if val else "desactivado."))

    def _crear_y_vincular(self):
        if not self.ruta_cmd:
            self.lbl_pie.configure(text="Sin puente con Writer: abre este gestor desde Writer para crear el documento.")
            return
        op_id = self._iniciar_operacion("crear", "Creando y vinculando Google Doc desde Writer…")
        if op_id is None:
            return
        self._enviar_cmd_op(op_id, {"accion": "gdocs_vincular_nuevo"})

    def _sincronizar_ahora(self):
        if not self.ruta_cmd:
            self.lbl_pie.configure(text="Sin puente con Writer: abre este gestor desde Writer para sincronizar.")
            return
        op_id = self._iniciar_operacion("sincronizar", "Sincronizando documento con Google Docs…")
        if op_id is None:
            return
        self._enviar_cmd_op(op_id, {"accion": "gdocs_sincronizar_ahora"})

    def _abrir_web(self):
        vin = obtener_vinculo(self.doc_key, self.base_dir)
        url = (vin or {}).get("doc_url")
        if not url and (vin or {}).get("doc_id"):
            url = f"https://docs.google.com/document/d/{vin['doc_id']}/edit"
        if url:
            webbrowser.open(url)
        else:
            webbrowser.open("https://docs.google.com")

    def _desvincular(self):
        if self._tracker.activa:
            self.lbl_pie.configure(text="Espera a que termine la operación en curso.")
            return
        if eliminar_vinculo(self.doc_key, self.base_dir):
            self._refrescar_estado()
            _enviar_cmd(self.ruta_cmd, {"accion": "gdocs_refrescar_estado"})
            self.lbl_pie.configure(text="Vínculo eliminado (el archivo en Google Docs no se borra).")

    def _abrir_por_enlace(self):
        doc_id = extraer_id_google_doc(self.var_enlace.get() if hasattr(self, "var_enlace") else "")
        if not doc_id:
            self.lbl_pie.configure(text="Pega un enlace de Google Docs válido (…/document/d/…/edit).")
            return
        if not self.ruta_cmd:
            self.lbl_pie.configure(text="Sin puente con Writer: abre este gestor desde Writer para abrir el documento.")
            return
        op_id = self._iniciar_operacion("abrir", "Descargando y abriendo el Google Doc en Writer…")
        if op_id is None:
            return
        self._enviar_cmd_op(op_id, {
            "accion": "gdocs_abrir_en_writer",
            "doc_id": doc_id,
            "doc_title": "",
            "doc_url": f"https://docs.google.com/document/d/{doc_id}/edit",
        })


def main(argv=None):
    ap = argparse.ArgumentParser(description="Gestor de Sincronización con Google Docs — Aquarius")
    ap.add_argument("--modo", default="gestor", choices=("gestor", "conflicto"))
    ap.add_argument("--doc-key", default="")
    ap.add_argument("--doc-titulo", default="Sin título")
    ap.add_argument("--cmd", default="")
    ap.add_argument("--resp", default="")
    ap.add_argument("--base-dir", default="")
    ap.add_argument("--oscuro", default="1")
    a = ap.parse_args(argv)

    try:
        import ctypes
        ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

    import tkinter as tk
    root = tk.Tk()
    GoogleDocsSyncUI(
        root,
        doc_key=a.doc_key,
        doc_titulo=a.doc_titulo,
        ruta_cmd=a.cmd or None,
        ruta_resp=a.resp or None,
        base_dir=a.base_dir or None,
        modo=a.modo,
        oscuro=str(a.oscuro) != "0",
    )
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
