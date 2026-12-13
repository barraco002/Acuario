# Funciones para probar la GUI de LibreOffice sin control del escritorio (receta B12 del plan).
# Uso:  . D:\Claude\libreoffice-dark-castle\herramientas\ventana.ps1
#       Set-LOWindowSize "muestra" 1440 900     # tamano fijo SIN activar la ventana (no roba el foco)
#       Save-LOScreenshot D:\ruta\captura.png -titulo "muestra"   # solo la ventana de LibreOffice (PrintWindow)
#       Show-LOWindow "Sin título"              # enfoca y maximiza: SOLO si el usuario no esta usando la PC
#       Send-LOKeys "^%+f"                      # Ctrl+Alt+Shift+F; se niega si la ventana activa no es LibreOffice
#
# Trampa 20 (2026-12-05): el usuario puede estar usando la PC mientras corre el plan. SetForegroundWindow
# falla en silencio cuando otra app tiene el foco: una captura de la pantalla tomo su navegador y unas teclas
# habrian ido a su ventana. Por eso: las capturas usan PrintWindow (solo la ventana de LibreOffice, aunque este
# tapada) y Send-LOKeys comprueba antes que la ventana activa sea de soffice.
# Ojo: LibreOffice en espanol tiene atajos propios (Ctrl+N = negrita, Ctrl+U = documento nuevo). Trampa 16.
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
if (-not ("LOVentanas2" -as [type])) {
Add-Type @"
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public struct LORect2 { public int Left, Top, Right, Bottom; }
public class LOVentanas2 {
  delegate bool EnumProc(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc f, IntPtr p);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out LORect2 r);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  public static uint PidDe(IntPtr h) { uint pid; GetWindowThreadProcessId(h, out pid); return pid; }
  public static List<KeyValuePair<IntPtr, string>> Listar(uint[] pids) {
    var r = new List<KeyValuePair<IntPtr, string>>();
    var set = new HashSet<uint>(pids);
    EnumWindows((h, p) => {
      uint pid; GetWindowThreadProcessId(h, out pid);
      if (set.Contains(pid) && IsWindowVisible(h)) {
        var sb = new StringBuilder(512); GetWindowText(h, sb, 512);
        if (sb.Length > 0) r.Add(new KeyValuePair<IntPtr, string>(h, sb.ToString()));
      }
      return true;
    }, IntPtr.Zero);
    return r;
  }
}
"@
}

function Get-LOPids { @(Get-Process soffice.bin -ErrorAction SilentlyContinue | ForEach-Object { [uint32]$_.Id }) }

function Get-LOWindows {
  $pids = Get-LOPids
  if ($pids.Count -eq 0) { return @() }
  [LOVentanas2]::Listar($pids) | ForEach-Object { [pscustomobject]@{ Handle = $_.Key; Titulo = $_.Value } }
}

function Get-LOWindow([string]$titulo = "LibreOffice") {
  $v = Get-LOWindows | Where-Object { $_.Titulo -like "*$titulo*" } | Select-Object -First 1
  if (-not $v) { throw "No hay ventana de LibreOffice con '$titulo' en el titulo" }
  $v
}

function Test-LOForeground {
  $pid_activa = [LOVentanas2]::PidDe([LOVentanas2]::GetForegroundWindow())
  (Get-LOPids) -contains $pid_activa
}

function Show-LOWindow([string]$titulo = "LibreOffice") {
  # Roba el foco: usalo solo cuando el usuario no esta usando la PC.
  $v = Get-LOWindow $titulo
  [LOVentanas2]::ShowWindow($v.Handle, 3) | Out-Null      # 3 = maximizar
  [LOVentanas2]::SetForegroundWindow($v.Handle) | Out-Null
  Start-Sleep -Milliseconds 400
  $v
}

function Set-LOWindowSize([string]$titulo = "LibreOffice", [int]$ancho = 1440, [int]$alto = 900) {
  # Restaura si esta minimizada y fija el tamano, sin activar la ventana ni cambiar su orden.
  $v = Get-LOWindow $titulo
  if ([LOVentanas2]::IsIconic($v.Handle)) { [LOVentanas2]::ShowWindow($v.Handle, 4) | Out-Null }   # 4 = SW_SHOWNOACTIVATE
  [LOVentanas2]::SetWindowPos($v.Handle, [IntPtr]::Zero, 0, 0, $ancho, $alto, 0x0014) | Out-Null  # SWP_NOZORDER | SWP_NOACTIVATE
  Start-Sleep -Milliseconds 600
  $v
}

function Send-LOKeys([string]$teclas) {
  if (-not (Test-LOForeground)) { throw "La ventana activa no es LibreOffice: no envio teclas (el usuario puede estar usando la PC). Trampa 20." }
  [System.Windows.Forms.SendKeys]::SendWait($teclas)
}

function Save-LOScreenshot([string]$archivo, [string]$titulo = "LibreOffice") {
  # Solo la ventana de LibreOffice, aunque otra la tape. Nunca copia la pantalla.
  $v = Get-LOWindow $titulo
  if ([LOVentanas2]::IsIconic($v.Handle)) { throw "La ventana esta minimizada: usa Set-LOWindowSize antes" }
  $r = New-Object LORect2; [LOVentanas2]::GetWindowRect($v.Handle, [ref]$r) | Out-Null
  $bmp = New-Object System.Drawing.Bitmap ($r.Right - $r.Left), ($r.Bottom - $r.Top)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $hdc = $g.GetHdc()
  $ok = [LOVentanas2]::PrintWindow($v.Handle, $hdc, 2)      # 2 = PW_RENDERFULLCONTENT
  $g.ReleaseHdc($hdc)
  if (-not $ok) { $g.Dispose(); $bmp.Dispose(); throw "PrintWindow fallo" }
  $bmp.Save($archivo, [System.Drawing.Imaging.ImageFormat]::Png)
  $g.Dispose(); $bmp.Dispose()
  $archivo
}
