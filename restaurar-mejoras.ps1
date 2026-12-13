<#
  restaurar-mejoras.ps1 - deshace las mejoras del plan en el perfil de LibreOffice.
  Cierra LibreOffice antes de usarlo: este script nunca lo cierra por ti.

  Uso (en PowerShell):
    powershell -ExecutionPolicy Bypass -File "D:\Claude\libreoffice-dark-castle\restaurar-mejoras.ps1" -Parcial
      Quita solo lo que agregaron las mejoras y deja el tema Dark Castle como estaba antes de ellas: biblioteca
      Escritura (menú, atajos y barra), ajustes de la Fase 1, plantillas nuevas, tildes, diccionario personal,
      autotextos y los colores que la Fase 6 cambió en el esquema (los de los autores).
    powershell -ExecutionPolicy Bypass -File "D:\Claude\libreoffice-dark-castle\restaurar-mejoras.ps1" -Total
      Devuelve TODO el perfil al respaldo del 05/12/2026 03:21, de antes de las mejoras. No toca user\backup,
      donde están las copias .bak de tus documentos y los datos de recuperación.

  Antes de cambiar nada guarda una copia del perfil actual en respaldos\perfil-<fecha>-antes-de-restaurar.
  Para pruebas: -Perfil <carpeta que contiene user> (por defecto el perfil real), -Respaldo <carpeta> (con la
  carpeta user dentro o con su contenido), -Respaldos <carpeta>, -RegistroIdioma <json> y -Si (no pregunta en -Total).
#>
param(
    [switch]$Parcial,
    [switch]$Total,
    [string]$Perfil = (Join-Path $env:APPDATA 'LibreOffice\4'),
    [string]$Respaldo = (Join-Path $PSScriptRoot 'respaldos\perfil-20261205-0321'),
    [string]$Respaldos = (Join-Path $PSScriptRoot 'respaldos'),
    [string]$RegistroIdioma = (Join-Path $PSScriptRoot 'datos\aplicado-idioma-real.json'),
    [switch]$Si
)
$ErrorActionPreference = 'Stop'
$py = 'D:\LibreOffice\program\python.exe'
$mejoras = Join-Path $PSScriptRoot 'mejoras'

if ($Parcial -eq $Total) { Write-Host 'Indica -Parcial (recomendado) o -Total.'; exit 2 }
if (-not (Test-Path -LiteralPath (Join-Path $Perfil 'user\registrymodifications.xcu'))) {
    Write-Host "No encuentro un perfil de LibreOffice en $Perfil\user"; exit 2
}
$Perfil = (Resolve-Path -LiteralPath $Perfil).Path.TrimEnd('\')
$user = Join-Path $Perfil 'user'
$real = $Perfil -ieq (Join-Path $env:APPDATA 'LibreOffice\4')
$url = ([Uri]$Perfil).AbsoluteUri
$perfilPy = if ($real) { 'real' } else { $url }
# El respaldo puede traer la carpeta user dentro (el de T0.2) o ser ya su contenido (los de las 04:43 en adelante).
$origen = if (Test-Path -LiteralPath (Join-Path $Respaldo 'user\registrymodifications.xcu')) { Join-Path $Respaldo 'user' } else { $Respaldo }
if (-not (Test-Path -LiteralPath (Join-Path $origen 'registrymodifications.xcu'))) {
    Write-Host "No encuentro el respaldo en $Respaldo. No cambié nada."; exit 1
}

# Nunca con LibreOffice usando este perfil, y nunca se cierra LibreOffice desde aquí.
# El LibreOffice normal no dice qué perfil usa: con el perfil real basta con que haya uno abierto.
function Test-LOEnPerfil {
    $procesos = @(Get-CimInstance Win32_Process -Filter "name='soffice.bin'")
    if (-not $real) {
        $patron = '(?i)(' + [regex]::Escape($url) + '|' + [regex]::Escape($Perfil) + ')(?![-\w.])'
        $procesos = @($procesos | Where-Object { $_.CommandLine -match $patron })
    }
    return [bool]$procesos.Count
}
if (Test-LOEnPerfil) {
    Write-Host 'LibreOffice está abierto. Ciérralo (también el inicio rápido, si lo usas) y vuelve a ejecutar esto. No cambié nada.'
    exit 1
}

function Copy-Carpeta($de, $a, [string[]]$opciones) {
    robocopy $de $a @opciones /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
    return ($LASTEXITCODE -lt 8)
}

if ($Total) {
    $cuando = if ($Respaldo -eq (Join-Path $PSScriptRoot 'respaldos\perfil-20261205-0321')) {
        'como estaba el 05/12/2026 a las 03:21, antes de las mejoras (con el tema Dark Castle)'
    } else { "como está en el respaldo $Respaldo" }
    Write-Host "Esto devuelve TODO el perfil de LibreOffice a $cuando."
    Write-Host 'Se pierde lo que cambió después: la lista de documentos recientes, los ajustes que hayas tocado, las palabras que agregaste al diccionario y las plantillas o macros nuevas.'
    Write-Host 'No se tocan las copias de seguridad de tus documentos ni los datos de recuperación (carpeta user\backup).'
    Write-Host 'Antes se guarda una copia del perfil actual, por si quieres volver atrás.'
    if (-not $Si) {
        $respuesta = Read-Host 'Escribe SI para seguir'
        if ($respuesta -notin 'si', 'sí') { Write-Host 'Cancelado. No cambié nada.'; exit 0 }
    }
}

$copia = Join-Path $Respaldos ('perfil-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-antes-de-restaurar')
if (-not (Copy-Carpeta $user (Join-Path $copia 'user') @('/E'))) { Write-Host "No pude guardar la copia en $copia. No cambié nada."; exit 1 }
Write-Host "Copia del perfil actual: $copia"

if ($Total) {
    # /XD deja fuera user\backup en los dos lados: ni se copia ni se purga.
    if (-not (Copy-Carpeta $origen $user @('/MIR', '/XD', (Join-Path $origen 'backup'), (Join-Path $user 'backup')))) {
        Write-Host "Falló la copia del respaldo. Tu perfil de antes está en $copia"; exit 1
    }
    Write-Host 'Listo: el perfil volvió al respaldo.'
    exit 0
}

# -Parcial. La lista de lo agregado (tildes, palabras y autotextos) se guarda junto a la copia.
if (Test-Path -LiteralPath $RegistroIdioma) { Copy-Item -LiteralPath $RegistroIdioma $copia }
$fallos = 0
function Invoke-Paso($titulo, $archivo, $extra) {
    Write-Host $titulo
    & $py (Join-Path $mejoras $archivo) --perfil $perfilPy --pipe lorestaurar @extra
    if ($LASTEXITCODE) { $script:fallos++; Write-Host "   Falló ($archivo, código $LASTEXITCODE)." }
}
Invoke-Paso '1/5 Biblioteca Escritura: menú, atajos y barra...' 'instalar_escritura.py' @('--desinstalar')
Invoke-Paso '2/5 Ajustes de la Fase 1...' 'revertir_ajustes.py' @()
if (Test-Path -LiteralPath $RegistroIdioma) {
    Invoke-Paso '3/5 Tildes, diccionario personal y autotextos...' 'aplicar_idioma.py' @('--quitar', '--registro', $RegistroIdioma)
} else {
    Write-Host '3/5 Tildes, diccionario personal y autotextos: no se habían aplicado.'
}
Write-Host '4/5 Plantillas...'
foreach ($nombre in 'Trabajo académico APA 7.ott', 'Manuscrito literario.ott', 'Escrito judicial.ott') {
    $f = Join-Path $user "template\$nombre"
    if (Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f; Write-Host "   Borrada: $nombre" }
}
$dc = Join-Path $user 'template\Dark Castle.ott'
$dcAntes = Join-Path $origen 'template\Dark Castle.ott'
if (Test-Path -LiteralPath $dcAntes) {
    $distinta = (-not (Test-Path -LiteralPath $dc)) -or ((Get-FileHash -LiteralPath $dc).Hash -ne (Get-FileHash -LiteralPath $dcAntes).Hash)
    if ($distinta) { Copy-Item -LiteralPath $dcAntes $dc -Force; Write-Host '   Dark Castle.ott vuelve a su versión de antes de las mejoras.' }
}

# 5/5. La Fase 6 (T6.3) solo cambia la línea del esquema Dark Castle en registrymodifications.xcu (comprobado
# contra el respaldo de las 04:53): se vuelve a poner la del respaldo. Se edita con LibreOffice cerrado.
Write-Host '5/5 Colores del tema Dark Castle...'
function Test-LineaEsquema([string]$linea) {
    $linea.Contains('Dark Castle') -and $linea.Contains('ColorScheme') -and -not $linea.Contains('CurrentColorScheme')
}
for ($i = 0; $i -lt 30 -and (Test-LOEnPerfil); $i++) { Start-Sleep -Seconds 1 }
if (Test-LOEnPerfil) {
    $fallos++; Write-Host '   Falló: LibreOffice sigue usando el perfil.'
} else {
    $xcu = Join-Path $user 'registrymodifications.xcu'
    $texto = [IO.File]::ReadAllText($xcu, [Text.Encoding]::UTF8)
    $nl = if ($texto.Contains("`r`n")) { "`r`n" } else { "`n" }
    $lineas = $texto -split "`r?`n"
    $deAntes = [IO.File]::ReadAllText((Join-Path $origen 'registrymodifications.xcu'), [Text.Encoding]::UTF8) -split "`r?`n"
    $esquemaAntes = @($deAntes | Where-Object { Test-LineaEsquema $_ })
    $esquemaAhora = @($lineas | Where-Object { Test-LineaEsquema $_ })
    if ($esquemaAntes.Count -and (($esquemaAntes -join "`n") -cne ($esquemaAhora -join "`n"))) {
        $nuevas = New-Object System.Collections.Generic.List[string]
        $pendiente = $true
        foreach ($l in $lineas) {
            if (Test-LineaEsquema $l) {
                if ($pendiente) { $nuevas.AddRange([string[]]$esquemaAntes); $pendiente = $false }
            } elseif ($pendiente -and $l -match '^\s*</oor:items>') {
                $nuevas.AddRange([string[]]$esquemaAntes); $pendiente = $false; $nuevas.Add($l)
            } else {
                $nuevas.Add($l)
            }
        }
        [IO.File]::WriteAllText($xcu, ($nuevas -join $nl), (New-Object Text.UTF8Encoding $false))
        Write-Host '   El esquema vuelve a sus colores de antes de las mejoras (también los de los autores).'
    }
}

if ($fallos) {
    Write-Host "Terminó con $fallos paso(s) fallido(s): lee los mensajes de arriba. Tu perfil de antes está en $copia; si algo quedó raro, usa -Total."
    exit 1
}
Write-Host 'Listo: se quitaron las mejoras y el tema Dark Castle quedó como antes de ellas.'
exit 0
