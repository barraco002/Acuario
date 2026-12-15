# -*- coding: utf-8 -*-
"""Fase 3: Pruebas unitarias offline de respaldos persistentes, rollback nativo y detección de versión LO."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
MEJORAS = os.path.join(PROYECTO, "mejoras")
FIXTURES = os.path.join(PROYECTO, "tests", "fixtures")
sys.path.insert(0, MEJORAS)
sys.path.insert(0, AQUI)

import lanzador_aquarius as lz  # noqa: E402
import probar_idempotencia as pidemp  # noqa: E402
import respaldos_aquarius as ra  # noqa: E402
import ui_guard  # noqa: E402

fallos = 0


def res(ok, tid, desc, det=""):
    global fallos
    if not ok:
        fallos += 1
    print("%-5s %-6s %s%s" % ("PASS" if ok else "FAIL", tid, desc, ("  -> " + str(det)) if det else ""))


def _crear_perfil_limpio(base_tmp):
    user = os.path.join(base_tmp, "user")
    os.makedirs(user, exist_ok=True)
    shutil.copy2(os.path.join(FIXTURES, "registrymodifications_min.xcu"), os.path.join(user, "registrymodifications.xcu"))
    man = ui_guard.cargar_manifest()
    pidemp._crear_menubar_sintetico(user, man)
    ws = ui_guard.estado_workspace_defecto()
    ws["workspace"] = "word"
    ws["theme"] = "word_gris_oscuro"
    ui_guard.escribir_estado_workspace(user, ws)
    orig_usa, orig_bk = ui_guard.soffice_usa_perfil, ui_guard.dir_respaldos
    try:
        ui_guard.soffice_usa_perfil = lambda ud: (False, [])
        ui_guard.dir_respaldos = lambda ud: os.path.join(base_tmp, "respaldos_ui")
        ui_guard.reparar(user)
    finally:
        ui_guard.soffice_usa_perfil, ui_guard.dir_respaldos = orig_usa, orig_bk
    return user


def main():
    tmp = tempfile.mkdtemp(prefix="aquarius-rs-")
    try:
        user = _crear_perfil_limpio(tmp)
        bk_dir = os.path.join(tmp, "backups")
        st_path = os.path.join(tmp, "state.json")
        xcu_path = os.path.join(user, "registrymodifications.xcu")

        # RS01: Creacion de respaldo con manifest.json completo, SHA-256 y XML valido
        m1 = ra.crear_respaldo(user, backups_dir=bk_dir, max_retencion=5, etiqueta="inicial")
        man_file = os.path.join(bk_dir, m1["id"], "manifest.json")
        ok1 = (
            os.path.isfile(man_file)
            and m1.get("xml_valido") is True
            and len(m1.get("sha256", "")) == 64
            and m1.get("workspace") == "word"
            and m1.get("theme") == "word_gris_oscuro"
            and bool(m1.get("timestamp_iso"))
            and bool(m1.get("soffice_version"))
        )
        res(ok1, "RS01",
            "crear_respaldo escribe XCU + manifest.json (ISO, SHA-256, version LO, workspace/theme, XML valido)",
            "id=%s lo=%s sha=%s" % (m1["id"], m1["soffice_version"], m1["sha256"][:12]))

        # RS02: Retencion automatica de las ultimas 5 instantaneas validas
        ids_creados = [m1["id"]]
        for i in range(6):
            time.sleep(0.01)
            mi = ra.crear_respaldo(user, backups_dir=bk_dir, max_retencion=5, etiqueta="rot-%d" % i)
            ids_creados.append(mi["id"])
        lista = ra.listar_respaldos(backups_dir=bk_dir)
        ids_ret = [e["id"] for e in lista]
        esperados = list(reversed(ids_creados[-5:]))
        res(len(lista) == 5 and ids_ret == esperados, "RS02",
            "Retencion automatica conserva exactamente las ultimas 5 instantaneas validas (7 creadas -> 5)",
            "count=%d eq=%s" % (len(lista), ids_ret == esperados))

        # RS03: CLI --listar-respaldos funciona offline con Python del sistema
        r_ls = subprocess.run(
            [sys.executable, os.path.join(MEJORAS, "instalar_escritura.py"),
             "--listar-respaldos", "--backups-dir", bk_dir],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
        res(r_ls.returncode == 0 and ids_creados[-1] in r_ls.stdout and "OK" in r_ls.stdout, "RS03",
            "instalar_escritura.py --listar-respaldos muestra los respaldos validados",
            "exit=%d" % r_ls.returncode)

        # RS04: Rollback atomico (--restaurar ultimo y --restaurar <id>) repara XCU dañado/modificado
        with open(xcu_path, "w", encoding="utf-8") as f:
            f.write("<corrupto>no-cerrado")
        _, derivas_mal = ui_guard.verificar(user)
        r_ult = ra.restaurar_respaldo(
            user, objetivo="ultimo", backups_dir=bk_dir,
            verificar_cerrado_fn=lambda: (True, "cerrado"),
        )
        # Probar tambien CLI --restaurar <id especifico> sobre el penultimo respaldo
        with open(xcu_path, "w", encoding="utf-8") as f:
            f.write("<corrupto2")
        id_obj = ids_creados[-2]
        r_cli = subprocess.run(
            [sys.executable, os.path.join(MEJORAS, "instalar_escritura.py"),
             "--perfil", tmp, "--restaurar", id_obj, "--backups-dir", bk_dir],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
        _, derivas_post = ui_guard.verificar(user)
        ok4 = (derivas_mal > 0 and r_ult["derivas"] == 0 and r_cli.returncode == 0
               and derivas_post == 0 and id_obj in r_cli.stdout)
        res(ok4, "RS04",
            "Rollback atomico (ultimo y CLI --restaurar <id>) recupera XCU corrupto a 0 derivas",
            "derivas_mal=%d ult=%d cli_exit=%d post=%d" % (derivas_mal, r_ult["derivas"], r_cli.returncode, derivas_post))

        # RS05: Guardas de seguridad: rechaza restaurar si SOFFICE_CLOSED=False o si respaldo fue alterado
        bloqueo_abierto = False
        try:
            ra.restaurar_respaldo(
                user, objetivo="ultimo", backups_dir=bk_dir,
                verificar_cerrado_fn=lambda: (False, "soffice simulado abierto"),
            )
        except RuntimeError as e:
            bloqueo_abierto = "SOFFICE_CLOSED=False" in str(e)

        # Corromper el respaldo especifico mas antiguo y verificar rechazo por SHA-256
        id_corr = ids_creados[-5]
        with open(os.path.join(bk_dir, id_corr, "registrymodifications.xcu"), "ab") as f:
            f.write(b"\n<!-- tampered -->\n")
        bloqueo_sha = False
        try:
            ra.restaurar_respaldo(
                user, objetivo=id_corr, backups_dir=bk_dir,
                verificar_cerrado_fn=lambda: (True, "cerrado"),
            )
        except ValueError as e:
            bloqueo_sha = "corrupto" in str(e).lower() or "sha-256" in str(e).lower()
        res(bloqueo_abierto and bloqueo_sha, "RS05",
            "Fail-closed: rechaza restaurar con soffice abierto o respaldo con SHA-256 alterado",
            "abierto=%s sha=%s" % (bloqueo_abierto, bloqueo_sha))

        # RS06: Deteccion inteligente de cambio de version de soffice.bin y hash critico en Lanzador
        st0 = ra.guardar_estado_local(user, soffice_version="26.8.3.1", estado_path=st_path)
        det_igual = ra.detectar_cambio_entorno(user, soffice_version="26.8.3.1", estado_path=st_path)
        det_ver = ra.detectar_cambio_entorno(user, soffice_version="26.8.4.0", estado_path=st_path)

        logs_ver = []
        ver_calls = [0]
        rep_calls = [0]

        def _fake_ver(_cmd):
            ver_calls[0] += 1
            return 2, "DRIFT simulado tras update"

        def _fake_rep(_cmd):
            rep_calls[0] += 1
            return 0, "reparado"

        lanz = lz.Lanzador(
            base=PROYECTO,
            detectar_fn=lambda: "cerrado",
            buscar_python_fn=lambda: sys.executable,
            ruta_soffice_fn=lambda: r"D:\LibreOffice\program\soffice.bin",
            correr_verificar=_fake_ver,
            correr_reparar=_fake_rep,
            lanzar_fn=lambda cmd: None,
            registrar_fn=logs_ver.append,
            detectar_cambio_fn=lambda: det_ver,
            estado_path=st_path,
        )
        dec = lanz.ejecutar()
        ok6 = (
            st0["soffice_version"] == "26.8.3.1"
            and det_igual["cambio"] is False
            and det_ver["cambio"] is True
            and any("version_soffice:26.8.3.1->26.8.4.0" in m for m in det_ver["motivos"])
            and ver_calls[0] == 1 and rep_calls[0] == 1
            and any("actualizacion/cambio detectado" in ln for ln in logs_ver)
            and dec.get("arranque") is True
        )
        res(ok6, "RS06",
            "Lanzador detecta cambio de version de soffice.bin (26.8.3.1->26.8.4.0) y dispara ui_guard",
            "igual=%s cambio=%s motivos=%s ver=%d rep=%d" % (
                det_igual["cambio"], det_ver["cambio"], det_ver["motivos"], ver_calls[0], rep_calls[0]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("Resumen respaldos: %d FAIL" % fallos)
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
