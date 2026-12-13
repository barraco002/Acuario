# Devuelve LibreOffice a como estaba antes del tema Dark Castle (perfil respaldado el 2026-12-05).
# Cierra LibreOffice antes de ejecutarlo.
if (Get-Process soffice.bin -ErrorAction SilentlyContinue) { Write-Host "Cierra LibreOffice primero."; exit 1 }
$perfil = "$env:APPDATA\LibreOffice\4\user"
Copy-Item "$PSScriptRoot\respaldo-perfil-2026-12-05\user\registrymodifications.xcu" "$perfil\registrymodifications.xcu" -Force
Remove-Item "$perfil\template\Dark Castle.ott" -ErrorAction SilentlyContinue
Write-Host "Listo: LibreOffice vuelve a su apariencia original."
