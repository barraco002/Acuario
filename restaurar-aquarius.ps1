<#
  restaurar-aquarius.ps1 - vuelve del tema AQUARIUS (F3.1+) al respaldo pre-F3.

  Restaura SOLO estos archivos del perfil destino, desde el respaldo pre-F3:
    - registrymodifications.xcu          (esquema y plantilla por defecto vuelven a Dark Castle)
    - Scripts\python\ui_guard.py + ui_manifest.json
                                         (el guardian INSTALADO vuelve a esperar Dark Castle;
                                          sin esto, reparar con el guardian instalado
                                          volteaba el esquema otra vez a AQUARIUS)
    - config\...\menubar\menubar.xml + toolbar\standardbar.xml, y sus .pack
                                         (el menu agrupado de F3.3 y la barra vuelven a pre-F3;
                                          el .pack es su cache compilada: si quedara el de
                                          AQUARIUS, el menu agrupado seguiria visible)
    - template\AQUARIUS.ott              se retira (salvo -ConservarAQUARIUS), con su cache .pack
    - template\Dark Castle.ott           se repone desde el respaldo si falta o difiere
    - Scripts\python\aquarius_theme.json se retira (la copia instalada; el fuente del repo no se toca)
  Nunca toca user\backup (ni copia ni borra nada de ahi), ni documentos, ni la instalacion.
  OJO: reparar-aquarius.cmd del repo usa el guardian del REPO (AQUARIUS): no lo ejecutes
  despues de restaurar si quieres quedarte en Dark Castle; el guardian instalado ya es el pre-F3.

  Uso (LibreOffice CERRADO; este script nunca lo cierra ni lo mata):
    powershell -ExecutionPolicy Bypass -File restaurar-aquarius.ps1                      perfil real
    powershell -ExecutionPolicy Bypass -File restaurar-aquarius.ps1 -Perfil clon
    powershell -ExecutionPolicy Bypass -File restaurar-aquarius.ps1 -Perfil D:\temp\lo-pruebas\sandbox
    powershell -ExecutionPolicy Bypass -File restaurar-aquarius.ps1 -Respaldo <carpeta con user o su contenido>
  -Perfil acepta: real (defecto), clon (D:\temp\lo-pruebas\perfil) o una ruta (carpeta user, o su padre).
  -Respaldo por defecto: el respaldo pre-F3 D:\Claude\libreoffice-dark-castle\respaldos\perfil-20261212-205058-antes-aquarius-f3
  -Respaldos: carpeta donde guardar la copia previa del perfil actual.
  Antes de cambiar nada guarda esa copia en respaldos\perfil-<fecha>-antes-de-restaurar-aquarius.
  Salida: lineas PASS/FAIL R-AQUARIUS y codigo de salida = numero de FAIL.
#>
param(
    [string]$Perfil = 'real',
    [string]$Respaldo = 'D:\Claude\libreoffice-dark-castle\respaldos\perfil-20261212-205058-antes-aquarius-f3',
    [string]$Respaldos = (Join-Path $PSScriptRoot 'respaldos'),
    [switch]$ConservarAQUARIUS
)
$ErrorActionPreference = 'Stop'
$fallos = 0
function Reporte([bool]$ok, [string]$texto) {
    if ($ok) { Write-Host "PASS R-AQUARIUS $texto" } else { Write-Host "FAIL R-AQUARIUS $texto"; $script:fallos++ }
}

# --- resolver perfil destino (carpeta user) ---
if ($Perfil -eq 'real') {
    $user = Join-Path $env:APPDATA 'LibreOffice\4\user'
    $esReal = $true
} elseif ($Perfil -eq 'clon') {
    $user = 'D:\temp\lo-pruebas\perfil\user'
    $esReal = $false
} else {
    $p = (Resolve-Path -LiteralPath $Perfil).Path.TrimEnd('\')
    if ((Split-Path -Leaf $p) -eq 'user') { $user = $p }
    elseif (Test-Path -LiteralPath (Join-Path $p 'user')) { $user = Join-Path $p 'user' }
    else { $user = $p }
    $esReal = ($user -ieq (Join-Path $env:APPDATA 'LibreOffice\4\user'))
}
if (-not (Test-Path -LiteralPath (Join-Path $user 'registrymodifications.xcu'))) {
    Write-Host "No encuentro un perfil de LibreOffice en $user. No cambie nada."
    exit 2
}

# --- respaldo origen: trae user dentro o es su contenido ---
$origen = if (Test-Path -LiteralPath (Join-Path $Respaldo 'user\registrymodifications.xcu')) { Join-Path $Respaldo 'user' } else { $Respaldo }
if (-not (Test-Path -LiteralPath (Join-Path $origen 'registrymodifications.xcu'))) {
    Write-Host "No encuentro el respaldo pre-F3 en $Respaldo. No cambie nada."
    exit 1
}

# --- preflight: el origen pre-F3 tiene que traer el guardian y el menu/barra a reponer ---
# Si faltara alguno, abortar SIN tocar nada: restaurar solo el XCU dejaria el guardian
# AQUARIUS instalado contra el esquema Dark Castle (reparar lo voltearia otra vez).
$archivosGuardiaMenu = @(
    'Scripts\python\ui_guard.py',
    'Scripts\python\ui_manifest.json',
    'config\soffice.cfg\modules\swriter\menubar\menubar.xml',
    'config\soffice.cfg\modules\swriter\toolbar\standardbar.xml'
)
$archivosPack = @(
    'pack\config\soffice.cfg\modules\swriter\menubar\menubar.pack',
    'pack\config\soffice.cfg\modules\swriter\toolbar\standardbar.pack'
)
$faltantes = @($archivosGuardiaMenu | Where-Object { -not (Test-Path -LiteralPath (Join-Path $origen $_)) })
if ($faltantes.Count) {
    Write-Host "El respaldo pre-F3 no trae: $($faltantes -join ', '). No cambie nada (restaurar a medias dejaria el guardian nuevo contra Dark Castle)."
    exit 1
}

# --- guarda de proceso: nunca con soffice.bin usando el perfil; nunca se mata nada ---
# Espejo de ui_guard.soffice_usa_perfil (F3.1 fix1): normaliza la linea de comando
# (\ -> /, minusculas) y compara contra la ruta del perfil en forma ruta Y en forma URL
# file:/// (asi caza el -env:UserInstallation=file:///… del arnes); una linea de comando
# vacia/ilegible (otro usuario, elevado) cuenta como EN USO (fail-closed), igual que si
# la consulta CIM falla.
function Test-LOEnPerfil {
    try {
        $procesos = @(Get-CimInstance Win32_Process -Filter "name='soffice.bin'" -ErrorAction Stop)
    } catch {
        return $true  # sin poder consultar, se asume abierto (fail-closed)
    }
    $padreRuta = (Split-Path -Parent $user).Replace('\', '/').ToLowerInvariant()
    $padreUrl = ([Uri](Split-Path -Parent $user)).AbsoluteUri.TrimEnd('/').ToLowerInvariant().Replace('\', '/')
    $userUrl = ([Uri]$user).AbsoluteUri.TrimEnd('/').ToLowerInvariant().Replace('\', '/')
    foreach ($p in $procesos) {
        $cmd = $p.CommandLine
        if ([string]::IsNullOrWhiteSpace($cmd)) { return $true }
        $c = $cmd.Replace('\', '/').ToLowerInvariant()
        if (($padreRuta -and $c.Contains($padreRuta)) -or $c.Contains($padreUrl) -or $c.Contains($userUrl)) { return $true }
        if ($esReal -and -not $c.Contains('userinstallation')) { return $true }
    }
    return $false
}
if (Test-LOEnPerfil) {
    Write-Host 'LibreOffice esta abierto (o no se pudo comprobar). Cierralo y vuelve a ejecutar esto. No cambie nada.'
    exit 1
}

# --- instantanea de user\backup ANTES de tocar nada (se compara al final; F3.1 fix1) ---
function Get-InstantaneaBackup {
    $dirB = Join-Path $user 'backup'
    $mapa = @{}
    if (Test-Path -LiteralPath $dirB) {
        foreach ($f in (Get-ChildItem -LiteralPath $dirB -Recurse -File)) {
            $mapa[$f.FullName.Substring($dirB.Length)] = (Get-FileHash -LiteralPath $f.FullName).Hash
        }
    }
    return $mapa
}
$backupAntes = Get-InstantaneaBackup

# --- copia previa del perfil actual (sin user\backup) ---
$copia = Join-Path $Respaldos ('perfil-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-antes-de-restaurar-aquarius')
New-Item -ItemType Directory -Force -Path (Join-Path $copia 'user') | Out-Null
robocopy $user (Join-Path $copia 'user') /E /XD (Join-Path $user 'backup') /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Write-Host "No pude guardar la copia previa en $copia. No cambie nada."; exit 1 }
Write-Host "Copia previa: $copia"

# --- restauraciones puntuales ---
$xcuDestino = Join-Path $user 'registrymodifications.xcu'
Copy-Item -LiteralPath (Join-Path $origen 'registrymodifications.xcu') $xcuDestino -Force
Reporte $true 'registrymodifications.xcu restaurado desde el respaldo pre-F3'

# --- guardian instalado (ui_guard + manifiesto) y menu/barra: vuelven a pre-F3 ---
foreach ($rel in $archivosGuardiaMenu) {
    $destino = Join-Path $user $rel
    $dirDestino = Split-Path -Parent $destino
    if (-not (Test-Path -LiteralPath $dirDestino)) { New-Item -ItemType Directory -Force -Path $dirDestino | Out-Null }
    Copy-Item -LiteralPath (Join-Path $origen $rel) $destino -Force
    Write-Host "   Restaurado: $rel"
}
# Cache compilada de menubar/standardbar: se repone desde el origen si lo trae; si el
# origen no trae .pack, se retira el del destino para que no sobreviva el menu agrupado.
foreach ($rel in $archivosPack) {
    $origenPack = Join-Path $origen $rel
    $destinoPack = Join-Path $user $rel
    if (Test-Path -LiteralPath $origenPack) {
        $dirPack = Split-Path -Parent $destinoPack
        if (-not (Test-Path -LiteralPath $dirPack)) { New-Item -ItemType Directory -Force -Path $dirPack | Out-Null }
        Copy-Item -LiteralPath $origenPack $destinoPack -Force
        Write-Host "   Restaurado: $rel"
    } elseif (Test-Path -LiteralPath $destinoPack) {
        Remove-Item -LiteralPath $destinoPack -Force
        Write-Host "   Retirado (el respaldo no trae .pack): $rel"
    }
}

if (-not $ConservarAQUARIUS) {
    foreach ($rel in 'template\AQUARIUS.ott', 'pack\template\AQUARIUS.pack', 'Scripts\python\aquarius_theme.json') {
        $f = Join-Path $user $rel
        if (Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f -Force; Write-Host "   Retirado: $rel" }
    }
}
$dcAntes = Join-Path $origen 'template\Dark Castle.ott'
$dc = Join-Path $user 'template\Dark Castle.ott'
if (Test-Path -LiteralPath $dcAntes) {
    $distinta = (-not (Test-Path -LiteralPath $dc)) -or ((Get-FileHash -LiteralPath $dc).Hash -ne (Get-FileHash -LiteralPath $dcAntes).Hash)
    if ($distinta) { Copy-Item -LiteralPath $dcAntes $dc -Force }
    Reporte (Test-Path -LiteralPath $dc) 'template\Dark Castle.ott presente (reversion)'
} else {
    Reporte $false 'el respaldo no trae Dark Castle.ott'
}

# --- verificacion final (solo lectura) ---
$textoxcu = [IO.File]::ReadAllText($xcuDestino, [Text.Encoding]::UTF8)
$cur = [regex]::Matches($textoxcu, 'CurrentColorScheme[^>]*><value>([^<]+)</value>')
Reporte ($cur.Count -ge 1 -and $cur[$cur.Count - 1].Groups[1].Value -eq 'Dark Castle') ('CurrentColorScheme vuelve a Dark Castle' + $(if ($cur.Count) { ' (actual: ' + $cur[$cur.Count - 1].Groups[1].Value + ')' } else { '' }))
$guardiaIgual = $true
foreach ($rel in $archivosGuardiaMenu) {
    $hDest = (Get-FileHash -LiteralPath (Join-Path $user $rel)).Hash
    $hOrig = (Get-FileHash -LiteralPath (Join-Path $origen $rel)).Hash
    if ($hDest -ne $hOrig) { $guardiaIgual = $false }
}
Reporte $guardiaIgual 'guardian instalado (ui_guard.py + ui_manifest.json) y menubar/standardbar identicos al respaldo pre-F3'
$packIgual = $true
foreach ($rel in $archivosPack) {
    $origenPack = Join-Path $origen $rel
    $destinoPack = Join-Path $user $rel
    if (Test-Path -LiteralPath $origenPack) {
        if (-not (Test-Path -LiteralPath $destinoPack) -or (Get-FileHash -LiteralPath $destinoPack).Hash -ne (Get-FileHash -LiteralPath $origenPack).Hash) { $packIgual = $false }
    } elseif (Test-Path -LiteralPath $destinoPack) { $packIgual = $false }
}
Reporte $packIgual 'cache .pack de menubar/standardbar identica al respaldo pre-F3 (sin resto AQUARIUS)'
if (-not $ConservarAQUARIUS) {
    Reporte (-not (Test-Path -LiteralPath (Join-Path $user 'template\AQUARIUS.ott'))) 'AQUARIUS.ott retirado del perfil'
    Reporte (-not (Test-Path -LiteralPath (Join-Path $user 'Scripts\python\aquarius_theme.json'))) 'aquarius_theme.json retirado de Scripts\python'
}
$backupDespues = Get-InstantaneaBackup
$backupIgual = ($backupAntes.Count -eq $backupDespues.Count)
if ($backupIgual) {
    foreach ($clave in $backupAntes.Keys) {
        if (-not $backupDespues.ContainsKey($clave) -or $backupDespues[$clave] -ne $backupAntes[$clave]) { $backupIgual = $false; break }
    }
}
Reporte $backupIgual ("user\backup sin cambios (instantanea previa de $($backupAntes.Count) archivo(s), hashes comparados)" + $(if ($backupIgual) { '' } else { ': la instantanea final difiere de la previa' }))

if ($fallos) { Write-Host "R-AQUARIUS termino con $fallos FAIL. Tu perfil de antes esta en $copia"; exit $fallos }
Write-Host 'R-AQUARIUS listo: el perfil volvio al respaldo pre-F3 (Dark Castle, con el guardian instalado pre-F3).'
exit 0
