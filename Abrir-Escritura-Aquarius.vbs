' Abrir-Escritura-Aquarius.vbs
' Wrapper silencioso (sin consola) del lanzador AQUARIUS. Toda la logica vive en
' mejoras\lanzador_aquarius.py (verify-before-repair, guarda A38 en caliente,
' arranque con cmd /c start). Este .vbs solo localiza un Python y lo invoca
' oculto, reenviando los archivos recibidos (arrastrados o por argumento).
' Deja constancia en datos\launcher.log (lo escribe el propio lanzador).
Option Explicit

Dim fso, sh, base, q
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
base = fso.GetParentFolderName(WScript.ScriptFullName)
q = Chr(34)

Function PythonParaLanzador()
    ' Bootstrap de interprete (no es logica del lanzador): solo localiza SOME python
    ' para arrancar el lanzador. Una vez corriendo, buscar_python() usa sys.executable
    ' (ese mismo interprete) como primer candidato para ui_guard (DEUDA B9); el orden
    ' de abajo es solo la red de arranque, heredada de buscar_python().
    Dim la, cands, i
    la = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%")
    cands = Array("D:\LibreOffice\program\python.exe", _
                  la & "\Python\pythoncore-3.14-64\python.exe", _
                  la & "\Python\pythoncore-3.13-64\python.exe", _
                  la & "\Programs\Python\Python314\python.exe", _
                  la & "\Programs\Python\Python313\python.exe")
    PythonParaLanzador = ""
    For i = 0 To UBound(cands)
        If fso.FileExists(cands(i)) Then
            PythonParaLanzador = cands(i)
            Exit Function
        End If
    Next
End Function

Dim args, i, extra, py, cmd
Set args = WScript.Arguments
extra = ""
For i = 0 To args.Count - 1
    extra = extra & " " & q & Replace(args(i), q, q & q) & q
Next

py = PythonParaLanzador()
If py <> "" Then
    cmd = q & py & q & " " & q & base & "\mejoras\lanzador_aquarius.py" & q & extra
    ' Ventana oculta (0) y espera: el lanzador escribe datos\launcher.log.
    sh.Run cmd, 0, True
Else
    sh.Run "cmd /c python " & q & base & "\mejoras\lanzador_aquarius.py" & q & extra, 0, True
End If
