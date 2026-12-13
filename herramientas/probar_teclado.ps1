# T4.9 / R13: prueba EN VIVO del teclado latinoamericano (AltGr = Ctrl+Alt) y de los atajos de Escritura, en un clon.
# Trae LibreOffice al frente: corre solo si el usuario lleva 5 minutos sin usar la PC (trampa 20), y Send-LOKeys
# se niega a teclear si la ventana activa deja de ser de soffice.
#   powershell -NoProfile -ExecutionPolicy Bypass -File herramientas\probar_teclado.ps1
param([string]$Perfil = "file:///D:/temp/lo-pruebas/perfil-escritura")
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\ventana.ps1"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -Namespace PT -Name Inactivo -MemberDefinition @'
[StructLayout(LayoutKind.Sequential)] public struct LII { public uint cbSize; public uint dwTime; }
[DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LII p);
public static double Segundos() { var i = new LII(); i.cbSize = 8; GetLastInputInfo(ref i); return ((uint)System.Environment.TickCount - i.dwTime) / 1000.0; }
'@
if (-not ("PTK.CerrarVentana" -as [type])) {
Add-Type -Namespace PTK -Name CerrarVentana -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
'@
}
function Find-Ventana([string]$t) { try { Get-LOWindow $t } catch { $null } }
function Test-LOWriterForeground {
    # F2.3 fix-r1: Test-LOForeground solo mira el PID y tambien pasa con el Start Center al frente (las teclas
    # se perderian ahi: corrida 2026-12-12 con texto vacio). GetWindowText NO es publico en ventana.ps1
    # (sin `public`: inaccesible desde PowerShell, la linea anterior lanzaba siempre), asi que se compara
    # el handle activo con el del Writer que ya publica Get-LOWindow (Listar). Sin Writer: $false, sin lanzar.
    try {
        $ventana = Get-LOWindow "LibreOffice Writer"
        [LOVentanas2]::GetForegroundWindow() -eq $ventana.Handle
    } catch { $false }
}
function Send-WriterKeys([string]$teclas) {
    # Revalida el Writer (no solo el PID, que el Start Center comparte) antes de CADA lote de teclas.
    if (-not (Test-LOWriterForeground)) { throw "la ventana activa dejo de ser el Writer del clon antes de [$teclas]: no tecleo" }
    Send-LOKeys $teclas
}
function Invoke-CierreVentanaPropia {
    # F2.3 fix-r1: terminate() por UNO no cerro la GUI visible de prueba (probado 3 veces en F2.3).
    # Fallback SOLO para la instancia que este script lanzo: al arrancar se nego si habia cualquier
    # soffice abierto, asi que un soffice.bin cuya linea de comando (CIM) trae la pipe lovisual y
    # $Perfil es esta instancia. WM_CLOSE solo a sus ventanas. Jamas Stop-Process.
    # Si CIM no confirma ninguna instancia propia pero quedan soffice.bin, no cierro nada y lanzo en voz alta.
    if (-not (Get-LOPids)) { return }
    $candidatos = @(Get-CimInstance Win32_Process -Filter "Name='soffice.bin'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*pipe,name=lovisual;*" -and $_.CommandLine -like "*$Perfil*" } |
        ForEach-Object { [uint32]$_.ProcessId })
    $restantes = @(Get-LOPids)
    if ($candidatos.Count -eq 0) {
        throw "ERROR F2.3: quedan soffice.bin ($($restantes -join ',')) pero CIM no confirma ninguna instancia lovisual+${Perfil}: no cierro nada"
    }
    $ajenos = @($restantes | Where-Object { $candidatos -notcontains $_ })
    $pidArr = New-Object 'uint32[]' $candidatos.Count
    for ($i = 0; $i -lt $candidatos.Count; $i++) { $pidArr[$i] = [uint32]$candidatos[$i] }
    foreach ($v in [LOVentanas2]::Listar($pidArr)) {
        [PTK.CerrarVentana]::PostMessage($v.Key, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero) | Out-Null
    }
    $t = 0; while (($candidatos | Where-Object { Get-Process -Id $_ -ErrorAction SilentlyContinue }) -and $t -lt 30) { Start-Sleep 1; $t++ }
    $siguen = @($candidatos | Where-Object { Get-Process -Id $_ -ErrorAction SilentlyContinue })
    if ($siguen.Count -gt 0) { throw "ERROR F2.3: WM_CLOSE enviado a la instancia de prueba ($($candidatos -join ',')) y sigue viva tras 30 s; nunca Stop-Process, cierrala a mano" }
    if ($ajenos.Count -gt 0) { [Console]::Error.WriteLine("AVISO F2.3: la instancia de prueba cerro, pero quedan otros soffice.bin ($($ajenos -join ',')) que no toque") }
}
$py = "D:\LibreOffice\program\python.exe"
$env:LO_PERFIL_VISUAL = $Perfil
if (Get-LOPids) { throw "ya hay un soffice abierto: no abro otro" }
$idle = [PT.Inactivo]::Segundos()
if ($idle -lt 300) { "PENDIENTE (F3.4): idle=$([math]::Round($idle, 1))s < 300s: el usuario uso la PC hace menos de 5 minutos, no robo el foco y NO abro ventana. Sin prueba de teclado en vivo."; exit 3 }
& $py "$PSScriptRoot\lo.py" preparar $Perfil | Out-Null
Start-Process "D:\LibreOffice\program\soffice.exe" -ArgumentList @("-env:UserInstallation=$Perfil", "--norestore",
    "--accept=pipe,name=lovisual;urp;", "private:factory/swriter")
$t = 0; while (-not (Find-Ventana "LibreOffice Writer") -and $t -lt 90) { Start-Sleep 1; $t++ }
Start-Sleep 4
[void](Show-LOWindow "LibreOffice Writer")
Start-Sleep 1
$resultado = @()
try {
    $t = 0; while (-not (Test-LOWriterForeground) -and $t -lt 5) { [void](Show-LOWindow "LibreOffice Writer"); Start-Sleep 1; $t++ }
    if (-not (Test-LOWriterForeground)) { throw "la ventana activa no es el Writer del clon (puede ser el Start Center): no tecleo" }
    if (-not (Test-LOForeground)) { throw "no pude traer LibreOffice al frente" }
    # AltGr en el teclado latinoamericano, los SEIS caracteres (F2.3/R13): Q = @, + = ~, ' = \, la tecla
    # junto al 1 da ¬, } da la muerta ` y { da la muerta ^ (ambas con espacio final para cerrar la muerta).
    # Luego Ctrl+Alt+- (raya de Escritura). Esperado con probar_visual.py texto:
    #   @ ~ \ ¬ ` ^ <espacio> <espacio> —  =  U+0040 U+007E U+005C U+00AC U+0060 U+005E U+0020 U+0020 U+2014
    # Para ~ va "{~}", no "^%{+}": SendKeys traduce {+} a la tecla + del teclado numerico (VK_ADD), que con AltGr
    # no escribe nada. Con {~} SendKeys busca la tecla con VkKeyScan y manda Ctrl+Alt + la tecla + de la fila principal.
    # Las muertas: "^%{}} " = AltGr+} + espacio; "^%{{} " = AltGr+{ + espacio (tabla de T4.9 en el plan).
    foreach ($k in "^%q", "{~}", "^%'", "^%|", "^%{}} ", "^%{{} ", "^%-") { Send-WriterKeys $k; Start-Sleep -Milliseconds 800 }
    Start-Sleep 2
    $resultado += & $py "$PSScriptRoot\probar_visual.py" texto
    $resultado += & $py "$PSScriptRoot\probar_visual.py" barras
    Send-WriterKeys "^%+f"; Start-Sleep 3      # Ctrl+Alt+Shift+F: modo concentracion (ida)
    $resultado += "tras Ctrl+Alt+Shift+F (ida): " + (& $py "$PSScriptRoot\probar_visual.py" barras)
    Send-WriterKeys "^%+f"; Start-Sleep 3      # otra vez: lo devuelve (vuelta)
    $resultado += "tras otro Ctrl+Alt+Shift+F (vuelta): " + (& $py "$PSScriptRoot\probar_visual.py" barras)
    # Contador (V49, Ctrl+Alt+Shift+C) ida y vuelta, solo observable con seguridad via barras/texto:
    # el overlay es una ventana aparte; aqui basta que Writer siga respondiendo y sin cambios de barras.
    Send-WriterKeys "^%+c"; Start-Sleep 3      # AlternarContador: enciende el overlay (ida)
    $resultado += "tras Ctrl+Alt+Shift+C (ida): " + (& $py "$PSScriptRoot\probar_visual.py" barras)
    Send-WriterKeys "^%+c"; Start-Sleep 3      # otra vez: apaga el overlay (vuelta)
    $resultado += "tras otro Ctrl+Alt+Shift+C (vuelta): " + (& $py "$PSScriptRoot\probar_visual.py" barras)
    # Los 12 atajos (V37-V44/V46-V49) quedan validados por configuracion en verificar.py; esta prueba
    # en vivo cubre los AltGr, la raya, F y C sin tocar documentos del usuario (documento del clon).
} finally {
    & $py "$PSScriptRoot\probar_visual.py" cerrar | Out-Null
    $t = 0; while ((Get-LOPids) -and $t -lt 60) { Start-Sleep 1; $t++ }
    Invoke-CierreVentanaPropia   # si UNO no cerro: WM_CLOSE solo a la instancia lovisual+clon verificada por CIM
}
$resultado
