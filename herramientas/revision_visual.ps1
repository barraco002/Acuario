# T6.2: revision visual del clon perfil-escritura, con una instancia de soffice por aplicacion (trampas 20 y 23).
# Corre solo si el usuario lleva 2 minutos sin usar la PC. Captura con PrintWindow: sin teclado, sin foco y sin
# copiar la pantalla. Antes de cada arranque, lo.py preparar apaga el actualizador del clon y revisa el modo seguro.
#   powershell -NoProfile -ExecutionPolicy Bypass -File herramientas\revision_visual.ps1 -Apps draw,math,inicio,comentarios
# (las aplicaciones van separadas por comas: separadas por espacios solo corre la primera)
param([string[]]$Apps = @("draw", "math", "inicio"), [string]$Perfil = "file:///D:/temp/lo-pruebas/perfil-escritura",
      [string]$Sufijo = "")
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\ventana.ps1"
Add-Type -Namespace RV -Name Inactivo -MemberDefinition @'
[StructLayout(LayoutKind.Sequential)] public struct LII { public uint cbSize; public uint dwTime; }
[DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LII p);
public static double Segundos() { var i = new LII(); i.cbSize = 8; GetLastInputInfo(ref i); return ((uint)System.Environment.TickCount - i.dwTime) / 1000.0; }
'@
function Find-Ventana([string]$titulo) { try { Get-LOWindow $titulo } catch { $null } }  # Get-LOWindow lanza si no hay
$py = "D:\LibreOffice\program\python.exe"
$perfil = $Perfil
$env:LO_PERFIL_VISUAL = $Perfil  # probar_visual.py comprueba que la pipe la atiende este perfil
$carpetaPerfil = $Perfil -replace '^file:///', '' -replace '/', '\'
$salida = Join-Path (Split-Path $PSScriptRoot) "evidencias\visual"
$datos = @{
    draw        = @{ fabrica = "private:factory/sdraw"; titulo = "LibreOffice Draw"; png = "d1-draw.png"; pasos = @("draw") }
    math        = @{ fabrica = "private:factory/smath"; titulo = "LibreOffice Math"; png = "m1-math.png"; pasos = @("math") }
    inicio      = @{ fabrica = ""; titulo = "LibreOffice"; png = "s1-centro-de-inicio.png"; pasos = @() }
    # T6.3: 9 comentarios de 9 autores sobre la muestra (no se guarda); ventana alta para ver los 9
    comentarios = @{ fabrica = "D:\temp\lo-pruebas\docs-escritura\muestra-visual.odt"; titulo = "muestra-visual";
                     png = "w6-comentarios-9-autores-tema.png"; pasos = @("autores"); alto = 1150 }
    # Dialogos modales (evidencia para G10): se abren por UNO, se capturan y se cierran con WM_CLOSE (= Cancelar)
    dialogos    = @{ fabrica = "D:\temp\lo-pruebas\docs-escritura\muestra-visual.odt"; titulo = "muestra-visual"; pasos = @()
                     dialogos = @(@(".uno:OptionsTreeDialog", "g1-opciones.png"), @(".uno:NewDoc", "g3-plantillas.png"),
                                  @(".uno:AutoCorrectDlg", "g4-autocorreccion.png")) }
    # Personalizar va aparte: al cerrarlo, soffice 26.2.7.2 se cae en cualquier perfil, incluido el original (trampa 24).
    # La captura g2-personalizar.png se tomo antes de la caida. -Perfil y -Sufijo permiten comparar perfiles.
    personalizar = @{ fabrica = "D:\temp\lo-pruebas\docs-escritura\muestra-visual.odt"; titulo = "muestra-visual"; pasos = @()
                      dialogos = @(, @(".uno:ConfigureDialog", "p1-personalizar$Sufijo.png")) }
}
Add-Type -Namespace RV -Name Win -MemberDefinition '[DllImport("user32.dll")] public static extern bool PostMessage(System.IntPtr h, uint m, System.IntPtr w, System.IntPtr l);'
foreach ($app in $Apps) {
    $a = $datos[$app]
    if (Get-LOPids) { throw "ya hay un soffice abierto: no abro otro (trampa 23)" }
    if ([RV.Inactivo]::Segundos() -lt 120) { "${app}: el usuario esta usando la PC, lo salto"; continue }
    & $py "$PSScriptRoot\lo.py" preparar $perfil | Out-Null
    if ($LASTEXITCODE) { throw "lo.py preparar fallo" }
    $argumentos = @("-env:UserInstallation=$perfil", "--norestore", "--minimized", "--accept=pipe,name=lovisual;urp;")
    if ($a.fabrica) { $argumentos += $a.fabrica }
    # Sin soffice abierto, un bloqueo de la muestra es de una prueba que se cayo: si queda, sale «Documento en uso»
    if ($a.fabrica -like "*.odt") { Remove-Item (Join-Path (Split-Path $a.fabrica) (".~lock." + (Split-Path $a.fabrica -Leaf) + "#")) -Force -ErrorAction SilentlyContinue }
    Start-Process "D:\LibreOffice\program\soffice.exe" -ArgumentList $argumentos
    $t = 0; while (-not (Find-Ventana $a.titulo) -and $t -lt 90) { Start-Sleep 1; $t++ }
    if (-not (Find-Ventana $a.titulo)) { throw "${app}: no aparecio la ventana" }
    Start-Sleep 3
    foreach ($paso in $a.pasos) { & $py "$PSScriptRoot\probar_visual.py" $paso }
    Set-LOWindowSize $a.titulo 1440 $(if ($a.alto) { $a.alto } else { 900 })
    Start-Sleep 3
    if ($a.dialogos) {
        foreach ($d in $a.dialogos) {
            $antes = @(Get-LOWindows | ForEach-Object { $_.Handle })
            $p = Start-Process $py -ArgumentList @("$PSScriptRoot\probar_visual.py", "dialogo", $d[0]) -WindowStyle Hidden -PassThru
            $t = 0; $nueva = $null
            while (-not $nueva -and $t -lt 30) {
                Start-Sleep 1; $t++
                $nueva = Get-LOWindows | Where-Object { $antes -notcontains $_.Handle -and $_.Titulo } | Select-Object -First 1
            }
            if ($nueva) {
                Start-Sleep 2
                Save-LOScreenshot (Join-Path $salida $d[1]) $nueva.Titulo
                "${app}: '$($nueva.Titulo)' -> $($d[1])"
                [void][RV.Win]::PostMessage([IntPtr]$nueva.Handle, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)
            } else { "${app}: no aparecio el dialogo de $($d[0])" }
            if (-not $p.WaitForExit(30000)) { "${app}: el dialogo de $($d[0]) no se cerro en 30 s" }
        }
    } else {
        Save-LOScreenshot (Join-Path $salida $a.png) $a.titulo
        "${app}: '" + (Get-LOWindow $a.titulo).Titulo + "' -> " + $a.png
    }
    Start-Sleep 2
    if (-not (Get-LOPids)) { "${app}: SOFFICE SE CAYO (ya no hay proceso)" }
    else { & $py "$PSScriptRoot\probar_visual.py" cerrar }
    $t = 0; while ((Get-LOPids) -and $t -lt 60) { Start-Sleep 1; $t++ }
    if (Get-LOPids) { throw "${app}: soffice no se cerro en 60 s" }
    $volcados = @(Get-ChildItem "$carpetaPerfil\crash" -Filter *.dmp -ErrorAction SilentlyContinue | ForEach-Object { $_.LastWriteTime.ToString("HH:mm:ss") })
    "${app}: cerrado en $t s; volcados de fallo en el perfil: " + ($volcados -join ", ")
}
