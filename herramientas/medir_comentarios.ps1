# T6.3: mide en una captura el contraste REAL de cada linea de texto de los comentarios contra su fondo.
# Recorre la columna de texto de los comentarios fila por fila. El fondo de cada fila se toma a la derecha del texto,
# porque el fondo es un degradado. Las filas con texto se agrupan en lineas, y cada linea se mide en su pixel de
# mayor contraste (el centro del trazo; los bordes suavizados dan menos).
#   powershell -NoProfile -File herramientas\medir_comentarios.ps1 evidencias\visual\w6-comentarios-9-autores-tema.png
param([Parameter(Mandatory)][string]$Png, [int]$X0 = 826, [int]$X1 = 965, [int]$XFondo = 1050, [double]$Minimo = 4.5)
Add-Type -AssemblyName System.Drawing
$lin = foreach ($v in 0..255) { $s = $v / 255; if ($s -le 0.03928) { $s / 12.92 } else { [Math]::Pow(($s + 0.055) / 1.055, 2.4) } }
$bmp = New-Object System.Drawing.Bitmap (Resolve-Path $Png).Path
$filas = New-Object System.Collections.ArrayList
for ($y = 120; $y -lt $bmp.Height - 20; $y++) {
    $f = $bmp.GetPixel($XFondo, $y)
    $lf = 0.2126 * $lin[$f.R] + 0.7152 * $lin[$f.G] + 0.0722 * $lin[$f.B]
    if ($lf -lt 0.004) { continue }  # negro o casi: fuera de los comentarios
    $mr = 0; $mc = $null
    for ($x = $X0; $x -le $X1; $x++) {
        $c = $bmp.GetPixel($x, $y)
        $lc = 0.2126 * $lin[$c.R] + 0.7152 * $lin[$c.G] + 0.0722 * $lin[$c.B]
        $r = ([Math]::Max($lc, $lf) + 0.05) / ([Math]::Min($lc, $lf) + 0.05)
        if ($r -gt $mr) { $mr = $r; $mc = $c }
    }
    if ($mr -ge 2) { [void]$filas.Add([pscustomobject]@{ Y = $y; Fondo = $f; Texto = $mc; Ratio = $mr }) }
}
$bmp.Dispose()
$lineas = @(); $actual = @()
foreach ($f in $filas) {
    if ($actual.Count -and $f.Y - $actual[-1].Y -gt 2) { $lineas += , $actual; $actual = @() }
    $actual += $f
}
if ($actual.Count) { $lineas += , $actual }
$bajas = 0
foreach ($l in $lineas) {
    if ($l.Count -lt 4) { continue }  # bordes y separadores, no texto
    $m = $l | Sort-Object Ratio -Descending | Select-Object -First 1
    $estado = if ($m.Ratio -ge $Minimo) { "OK" } else { $bajas++; "Bajo" }
    "y={0,4}  fondo #{1:X2}{2:X2}{3:X2}  texto #{4:X2}{5:X2}{6:X2}  {7,5:N2}  {8}" -f $m.Y, $m.Fondo.R, $m.Fondo.G, $m.Fondo.B, $m.Texto.R, $m.Texto.G, $m.Texto.B, $m.Ratio, $estado
}
"Lineas bajas: $bajas"
exit $bajas
