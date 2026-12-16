REM Biblioteca "Escritura" v3.2 para LibreOffice Writer (Mis macros > Escritura > Escritura).
REM El instalador (mejoras\instalar_escritura.py) cambia {{BOVEDA}} y {{DATOS}} por las carpetas reales
REM e instala mejoras\motor_escritura.py en user\Scripts\python\motor_escritura.py.
REM Atajos: Ctrl+Alt+Shift+F concentracion · S sprint · M exportar a Obsidian · O abrir nota de Obsidian
REM         P PDF para imprimir · T tema claro u oscuro · H ayuda · Ctrl+Alt+- raya de dialogo
REM         D normalizar dialogos/tipografia RAE · A radiografia de prosa · E separador de escena (* * *)
REM Reglas del plan: sin Option VBASupport, sin InStrRev ni Format(...,"nn"). Las funciones de logica
REM reciben el documento como parametro (se prueban desde Python); los Sub de interfaz usan ThisComponent.
Option Explicit

Const BOVEDA = "{{BOVEDA}}"
Const DATOS = "{{DATOS}}"
Const AVISO_SOBREESCRIBIR_BOVEDA = "Esta nota provino de tu bóveda de Obsidian. El puente de alta fidelidad conserva propiedades YAML, [[wikienlaces]], ![[incrustados]], #etiquetas, callouts, citas, notas al pie, separadores --- y saltos simples, y además guarda un respaldo automático antes de reemplazar."

Global gMarcos As Variant      ' ventanas (marcos) en modo concentracion
Global gEstados As Variant     ' por marco: Array(elementos ocultos, reglas, barra horizontal, panel lateral, HideWhitespace)
Global gSprintActivo As Boolean
Global gSprintInicio As Date
Global gSprintPalabras As Long
Global gSprintMeta As Long
Global gSprintMetaPal As Long       ' meta de palabras del sprint (0 = modo por minutos)
Global gSprintDoc As String
Global gSprintDocObj As Object
Global gContadorOculto As Boolean   ' el usuario oculto el contador flotante: el inmersivo no lo reabre
Global gUltimoExportoPlano As Boolean   ' ultima exportacion cayo al filtro Markdown plano (sin puente)
Global gUltimoRespaldoNota As String    ' ruta del respaldo creado por la ultima ExportarAObsidian

Function EsWriter() As Boolean
	EsWriter = False
	If IsNull(ThisComponent) Then Exit Function
	On Error Resume Next
	If ThisComponent.supportsService("com.sun.star.text.TextDocument") Then EsWriter = True
	On Error GoTo 0
End Function

REM ================= Puente en proceso con motor_escritura.py =================
Function MotorPy(sFuncion As String, aArgs As Variant) As Variant
	On Error GoTo SinMotor
	Dim oSPF As Object, oProv As Object, oScript As Object, sUri As String
	Dim aOutIdx() As Integer, aOut() As Variant
	oSPF = CreateUnoService("com.sun.star.script.provider.MasterScriptProviderFactory")
	oProv = oSPF.createScriptProvider("")
	sUri = "vnd.sun.star.script:motor_escritura.py$" & sFuncion & "?language=Python&location=user"
	oScript = oProv.getScript(sUri)
	MotorPy = oScript.invoke(aArgs, aOutIdx, aOut)
	On Error GoTo 0
	Exit Function
SinMotor:
	Dim sErrMotor As String
	sErrMotor = "__SIN_MOTOR__: " & Err & ": " & Error$
	On Error GoTo 0
	MotorPy = sErrMotor
End Function

Function MotorFallido(v As Variant) As Boolean
	MotorFallido = False
	If VarType(v) = 8 Then
		If Left(CStr(v), 14) = "__SIN_MOTOR__:" Then MotorFallido = True
	End If
End Function

REM ================= Utilidades (logica, sin interfaz) =================
Function DosCifras(n As Integer) As String
	DosCifras = Right("0" & n, 2)
End Function

Function MarcaDeTiempo() As String
	Dim t As Date
	t = Now()
	MarcaDeTiempo = Year(t) & DosCifras(Month(t)) & DosCifras(Day(t)) & "-" & _
		DosCifras(Hour(t)) & DosCifras(Minute(t)) & DosCifras(Second(t))
End Function

Function SoloDigitos(s As String) As Boolean
	' True solo si s (sin espacios extremos) son 1+ digitos 0-9. IsNumeric acepta decimales y
	' notacion cientifica («2.5», «1e1») y CLng desborda con valores enormes: validar antes de CLng.
	Dim i As Long, c As String
	s = Trim(s)
	SoloDigitos = False
	If s = "" Then Exit Function
	For i = 1 To Len(s)
		c = Mid(s, i, 1)
		If c < "0" Or c > "9" Then Exit Function
	Next i
	SoloDigitos = True
End Function

Function SinExtension(s As String) As String
	' Quita la ultima extension; no corta en una carpeta con punto. Bucle con Mid: InStrRev no existe sin VBASupport.
	Dim i As Long, c As String
	SinExtension = s
	For i = Len(s) To 1 Step -1
		c = Mid(s, i, 1)
		If c = "\" Or c = "/" Then Exit Function
		If c = "." Then
			If i > 1 Then SinExtension = Left(s, i - 1)
			Exit Function
		End If
	Next i
End Function

Function NombreArchivo(sRuta As String) As String
	Dim i As Long, c As String
	NombreArchivo = sRuta
	For i = Len(sRuta) To 1 Step -1
		c = Mid(sRuta, i, 1)
		If c = "\" Or c = "/" Then
			NombreArchivo = Mid(sRuta, i + 1)
			Exit Function
		End If
	Next i
End Function

Function SanearNombre(s As String) As String
	' Nombre de archivo valido en Windows: \ / : * ? " < > | -> "-", sin espacios ni puntos finales, maximo 150.
	Dim r As String, c As String, i As Long
	For i = 1 To Len(s)
		c = Mid(s, i, 1)
		If InStr("\/:*?""<>|", c) > 0 Or Asc(c) < 32 Then c = "-"
		r = r & c
	Next i
	r = Trim(r)
	If Len(r) > 150 Then r = Left(r, 150)
	Do While Len(r) > 0 And (Right(r, 1) = "." Or Right(r, 1) = " ")
		r = Left(r, Len(r) - 1)
	Loop
	If r = "" Then r = "Sin título"
	Select Case UCase(r)
		Case "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9", _
			"LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"
			r = r & "-"
	End Select
	SanearNombre = r
End Function

Function UrlDe(sRuta As String) As String
	If LCase(Left(sRuta, 5)) = "file:" Then UrlDe = sRuta Else UrlDe = ConvertToURL(sRuta)
End Function

Function PalabrasDe(oDoc As Object) As Long
	PalabrasDe = oDoc.WordCount
End Function

Function NodoConfig(sRuta As String) As Object
	Dim oProv As Object
	Dim a(0) As New com.sun.star.beans.PropertyValue
	oProv = CreateUnoService("com.sun.star.configuration.ConfigurationProvider")
	a(0).Name = "nodepath" : a(0).Value = sRuta
	NodoConfig = oProv.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", a())
End Function

REM ================= Modo concentracion y lienzo continuo =================
Sub RegistrarErrorBasico(sDonde As String)
	' Log de errores de estado (nunca popup modal: ver manejadores de QuitarMarco/AgregarMarco/ConcentracionEn).
	' DEUDA C20: el Err se captura AL ENTRAR (en el momento de la llamada, antes de
	' FreeFile/Open: esas operaciones lo reseteaban a 0 y el log mentia "Err=0 falso").
	' Sin Optional: esta build no acepta defaults de Optional de forma fiable (sonda DEUDA).
	RegistrarErrorBasicoErr(sDonde, Err, Error$)
End Sub

Sub RegistrarErrorBasicoErr(sDonde As String, nErr As Long, sErrTxt As String)
	' Como RegistrarErrorBasico pero con el error YA capturado por el llamante tras su
	' operacion (EscribirEstadoConc): aqui el Print usa esos valores, no el Err vivo.
	Dim nArchivo As Integer
	On Error Resume Next
	nArchivo = FreeFile
	Open DATOS & "\escritura-error.log" For Append As #nArchivo
	Print #nArchivo, MarcaDeTiempo() & " " & sDonde & " Err=" & nErr & " " & sErrTxt
	Close #nArchivo
	On Error GoTo 0
End Sub

Function CuantosMarcos() As Long
	CuantosMarcos = 0
	If IsArray(gMarcos) Then
		If UBound(gMarcos) >= LBound(gMarcos) Then CuantosMarcos = UBound(gMarcos) - LBound(gMarcos) + 1
	End If
End Function

Function IndiceMarco(oMarco As Object) As Long
	Dim i As Long, n As Long, m As Long, bVivo As Boolean
	Dim aM2() As Variant, aE2() As Variant
	' Poda marcos de ventanas ya cerradas: compararse con un marco muerto puede lanzar error y
	' dejar el modo concentracion atascado; ademas el arreglo creceria sin limite entre sesiones.
	' Red de seguridad: cualquier error en la poda vacia los marcos y devuelve -1 (sin concentracion
	' activa conocida), para que ConcentracionEn siga por la recuperacion desde el snapshot JSON.
	On Error GoTo IndiceFallo
	n = CuantosMarcos()
	If n > 0 Then
		ReDim aM2(0 To n - 1)
		ReDim aE2(0 To n - 1)
		m = -1
		For i = 0 To n - 1
			bVivo = False
			On Error Resume Next
			bVivo = Not IsNull(gMarcos(i).getContainerWindow())
			On Error GoTo IndiceFallo
			If bVivo Then
				m = m + 1
				aM2(m) = gMarcos(i)
				aE2(m) = gEstados(i)
			End If
		Next i
		If m >= 0 Then
			ReDim Preserve aM2(0 To m)
			ReDim Preserve aE2(0 To m)
			gMarcos = aM2
			gEstados = aE2
		Else
			gMarcos = Array()
			gEstados = Array()
		End If
	End If
	IndiceMarco = -1
	For i = 0 To CuantosMarcos() - 1
		On Error Resume Next
		If EqualUnoObjects(gMarcos(i), oMarco) Then
			On Error GoTo IndiceFallo
			IndiceMarco = i
			Exit Function
		End If
		On Error GoTo IndiceFallo
	Next i
	Exit Function
IndiceFallo:
	RegistrarErrorBasico("IndiceMarco")
	On Error Resume Next
	gMarcos = Array()
	gEstados = Array()
	IndiceMarco = -1
End Function

Sub AgregarMarco(oMarco As Object, aEstado As Variant)
	On Local Error GoTo AgregarFallo
	Dim aM(), aE(), i As Long, n As Long
	n = CuantosMarcos()
	ReDim aM(0 To n)
	ReDim aE(0 To n)
	For i = 0 To n - 1
		aM(i) = gMarcos(i)
		aE(i) = gEstados(i)
	Next i
	aM(n) = oMarco
	aE(n) = aEstado
	gMarcos = aM
	gEstados = aE
	Exit Sub
AgregarFallo:
	RegistrarErrorBasico("AgregarMarco")
	On Error Resume Next
	gMarcos = Array()
	gEstados = Array()
End Sub

Sub QuitarMarco(k As Long)
	On Local Error GoTo QuitarFallo
	Dim aM(), aE(), i As Long, j As Long, n As Long
	n = CuantosMarcos()
	If n <= 1 Then
		gMarcos = Array()
		gEstados = Array()
		Exit Sub
	End If
	ReDim aM(0 To n - 2)
	ReDim aE(0 To n - 2)
	For i = 0 To n - 1
		If i <> k Then
			aM(j) = gMarcos(i)
			aE(j) = gEstados(i)
			j = j + 1
		End If
	Next i
	gMarcos = aM
	gEstados = aE
	Exit Sub
QuitarFallo:
	RegistrarErrorBasico("QuitarMarco")
	On Error Resume Next
	gMarcos = Array()
	gEstados = Array()
End Sub

Function RutaEstadoConc() As String
	RutaEstadoConc = DATOS & "\concentracion_state.json"
End Function

Function LeerConfigBool(sRuta As String, sProp As String, bDefecto As Boolean) As Boolean
	Dim oNodo As Object
	On Error Resume Next
	oNodo = NodoConfig(sRuta)
	LeerConfigBool = CBool(oNodo.getByName(sProp))
	If Err <> 0 Then LeerConfigBool = bDefecto
	On Error GoTo 0
End Function

Sub FijarConfigBool(sRuta As String, sProp As String, bValor As Boolean)
	Dim oNodo As Object
	On Error Resume Next
	oNodo = NodoConfig(sRuta)
	oNodo.replaceByName(sProp, bValor)
	oNodo.commitChanges()
	If Err <> 0 Then RegistrarFalloConc("FijarConfigBool " & sRuta & "/" & sProp & "=" & bValor)
	On Error GoTo 0
End Sub

Function EscribirEstadoConc(bActiva As Boolean, bStatus As Boolean, bSidebar As Boolean, bRulers As Boolean, bSpell As Boolean, bScroll As Boolean, bHideWs As Boolean, sElementos As String) As Boolean
	' Snapshot v2: version, corrector, lateral, reglas, scroll, HideWhitespace y elementos
	' visibles al entrar (separados por ";"). Un fallo de escritura se registra (con el Err
	' capturado tras CADA operacion, DEUDA C20) y devuelve False: el llamante decide.
	Dim sRuta As String, nArchivo As Integer, lAttr As Long, lErr As Long, sErr As String
	EscribirEstadoConc = False
	sRuta = RutaEstadoConc()
	On Error Resume Next
	lAttr = GetAttr(DATOS)
	If Err <> 0 Then MkDir DATOS
	Err = 0
	nArchivo = FreeFile
	Open sRuta For Output As #nArchivo
	If Err <> 0 Then
		lErr = Err : sErr = Error$
		RegistrarErrorBasicoErr("EscribirEstadoConc abrir snapshot", lErr, sErr)
		On Error GoTo 0
		Exit Function
	End If
	Dim sJson As String
	sJson = "{" & Chr(34) & "version" & Chr(34) & ":2," & Chr(34) & "activa" & Chr(34) & ":" & IIf(bActiva, 1, 0) & "," & Chr(34) & "statusbar" & Chr(34) & ":" & IIf(bStatus, 1, 0) & _
		"," & Chr(34) & "sidebar" & Chr(34) & ":" & IIf(bSidebar, 1, 0) & "," & Chr(34) & "rulers" & Chr(34) & ":" & IIf(bRulers, 1, 0) & _
		"," & Chr(34) & "spell" & Chr(34) & ":" & IIf(bSpell, 1, 0) & "," & Chr(34) & "scroll" & Chr(34) & ":" & IIf(bScroll, 1, 0) & _
		"," & Chr(34) & "hidews" & Chr(34) & ":" & IIf(bHideWs, 1, 0) & "," & Chr(34) & "elementos" & Chr(34) & ":" & Chr(34) & sElementos & Chr(34) & "}"
	Print #nArchivo, sJson
	lErr = Err : sErr = Error$
	Close #nArchivo
	If lErr = 0 And Err <> 0 Then lErr = Err : sErr = Error$
	If lErr <> 0 Then
		RegistrarErrorBasicoErr("EscribirEstadoConc escribir snapshot", lErr, sErr)
		On Error GoTo 0
		Exit Function
	End If
	' DEUDA C20 (verificacion de relectura): en esta build un Open/Print sobre una ruta
	' no escribible (directorio, read-only) puede NO dar Err y descartar en silencio —
	' comprobado por sonda DEUDA. Sin relectura no hay snapshot de vuelta creible.
	' Fix round 1: la relectura exige la linea EXACTA recien escrita (sJson), no solo
	' "version":2 en la releida: un snapshot v2 previo valido (huerfano o no borrado
	' porque Kill sobre read-only falla en silencio) contenia version:2 y pasaba la
	' comprobacion laxa, entrando en concentracion con la foto obsoleta (A49c).
	Dim sVer As String, nVer As Integer
	sVer = ""
	On Error Resume Next
	nVer = FreeFile
	Open sRuta For Input As #nVer
	If Err = 0 Then Line Input #nVer, sVer
	Close #nVer
	On Error GoTo 0
	If sVer <> sJson Then
		RegistrarErrorBasicoErr("EscribirEstadoConc verificar snapshot (relectura != linea escrita)", lErr, sErr)
		Exit Function
	End If
	EscribirEstadoConc = True
End Function

Function ValorEstadoConc(sClave As String) As Long
	Dim sRuta As String, sTxt As String, sLinea As String, iPos As Long, nArchivo As Integer
	ValorEstadoConc = -1
	sRuta = RutaEstadoConc()
	If Dir(sRuta) = "" Then Exit Function
	On Error Resume Next
	nArchivo = FreeFile
	Open sRuta For Input As #nArchivo
	Do While Not EOF(nArchivo)
		Line Input #nArchivo, sLinea
		sTxt = sTxt & sLinea
	Loop
	Close #nArchivo
	On Error GoTo 0
	iPos = InStr(sTxt, Chr(34) & sClave & Chr(34) & ":")
	If iPos = 0 Then Exit Function
	ValorEstadoConc = Val(Mid(sTxt, iPos + Len(sClave) + 3))
End Function

Function ValorTextoEstadoConc(sClave As String) As String
	Dim sRuta As String, sTxt As String, sLinea As String, iPos As Long, nArchivo As Integer
	ValorTextoEstadoConc = ""
	sRuta = RutaEstadoConc()
	If Dir(sRuta) = "" Then Exit Function
	On Error Resume Next
	nArchivo = FreeFile
	Open sRuta For Input As #nArchivo
	Do While Not EOF(nArchivo)
		Line Input #nArchivo, sLinea
		sTxt = sTxt & sLinea
	Loop
	Close #nArchivo
	On Error GoTo 0
	iPos = InStr(sTxt, Chr(34) & sClave & Chr(34) & ":" & Chr(34))
	If iPos = 0 Then Exit Function
	' El patron lleva una comilla de apertura mas que el numerico de ValorEstadoConc: +4.
	iPos = iPos + Len(sClave) + 4
	' Sin InStr de 3 argumentos (en LibreOffice Basic InStr no acepta "start"): bucle con Mid.
	Dim i As Long, c As String
	For i = iPos To Len(sTxt)
		c = Mid(sTxt, i, 1)
		If c = Chr(34) Then Exit For
		ValorTextoEstadoConc = ValorTextoEstadoConc & c
	Next i
End Function

Sub RegistrarFalloConc(sContexto As String)
	' Log acotado con contexto para fallos de concentracion/snapshot (nunca popup modal).
	Dim nArchivo As Integer
	On Error Resume Next
	nArchivo = FreeFile
	Open DATOS & "\escritura-error.log" For Append As #nArchivo
	Print #nArchivo, MarcaDeTiempo() & " " & sContexto & " Err=" & Err & " " & Error$
	Close #nArchivo
	On Error GoTo 0
End Sub

Function StdBarConfigVisible() As Boolean
	' Estado persistido de la barra estandar (WriterWindowState). En un marco SIN ventana
	' visible el LayoutManager no puede mostrar las barras de herramientas (showElement
	' devuelve False siempre: verificado por sonda en clon), asi que la barra estandar se
	' comprueba tambien por este estado; en ventana visible manda la visibilidad por LM.
	Dim oNodo As Object
	StdBarConfigVisible = False
	On Error Resume Next
	oNodo = NodoConfig("/org.openoffice.Office.UI.WriterWindowState/UIElements/States").getByName("private:resource/toolbar/standardbar")
	StdBarConfigVisible = CBool(oNodo.getByName("Visible"))
	On Error GoTo 0
End Function

Function ElementoCreado(oLM As Object, sURL As String) As Boolean
	' True solo si el elemento existe en el marco: VisibleLM sin crear devuelve True por
	' defecto, asi que la comprobacion posterior necesita ambas cosas (creado y visible).
	Dim aEls As Variant, i As Long
	ElementoCreado = False
	On Error Resume Next
	aEls = oLM.getElements()
	If IsArray(aEls) Then
		For i = LBound(aEls) To UBound(aEls)
			If aEls(i).ResourceURL = sURL Then
				ElementoCreado = True
				Exit Function
			End If
		Next i
	End If
	On Error GoTo 0
End Function

Function VisibleLM(oLM As Object, sURL As String) As Boolean
	' isElementVisible lanza error si el elemento aun no fue creado en el marco
	' (ventana recien abierta u oculta): sin crear = visible por defecto.
	VisibleLM = True
	On Error Resume Next
	VisibleLM = oLM.isElementVisible(sURL)
	On Error GoTo 0
End Function

Sub BorrarEstadoConc()
	On Error Resume Next
	If Dir(RutaEstadoConc()) <> "" Then Kill RutaEstadoConc()
	On Error GoTo 0
End Sub

Function ModoRibbonActivo() As Boolean
	Dim sModo As String
	On Error Resume Next
	sModo = CStr(NodoConfig("/org.openoffice.Office.UI.ToolbarMode/Applications/Writer").Active)
	On Error GoTo 0
	ModoRibbonActivo = (InStr(LCase(sModo), "notebookbar") > 0 Or sModo = "Tabbed" Or sModo = "TabbedCompact" Or sModo = "GroupedbarCompact" Or sModo = "GroupedbarFull" Or sModo = "ContextualSingle" Or sModo = "ContextualGroups")
End Function

Function RestaurarDesdeEstadoConc(oDoc As Object, oLM As Object, oVS As Object) As Boolean
	' Restauracion comprobable desde el snapshot persistido. Acepta v2 y v1 heredado (sin
	' "version": scroll visible, lienzo con espacios y sin lista de elementos por defecto);
	' una version futura se rechaza y el snapshot se CONSERVA. Devuelve True SOLO si la
	' comprobacion posterior coincide (menu/standardbar/status creados y visibles, vista y
	' corrector como en el snapshot); borra el JSON unicamente en ese caso.
	Dim nVer As Long, bSpellE As Boolean, bSidebarE As Boolean, bRulersE As Boolean, bScrollE As Boolean, bHideE As Boolean
	Dim sElems As String, aElems As Variant, r As Variant
	Dim bMenuOk As Boolean, bStdOk As Boolean, bStatusOk As Boolean, bSpellOk As Boolean, bRibbon As Boolean
	On Error Resume Next
	RestaurarDesdeEstadoConc = False
	bRibbon = ModoRibbonActivo()
	nVer = ValorEstadoConc("version")
	If nVer > 2 Then
		RegistrarFalloConc("RestaurarDesdeEstadoConc snapshot version=" & nVer & " no soportada (maximo 2); snapshot conservado")
		Exit Function
	End If
	If ValorEstadoConc("activa") <> 1 Then
		RegistrarFalloConc("RestaurarDesdeEstadoConc snapshot sin activa=1; snapshot conservado")
		Exit Function
	End If
	bSpellE = (ValorEstadoConc("spell") <> 0)
	bSidebarE = (ValorEstadoConc("sidebar") = 1)
	bRulersE = (ValorEstadoConc("rulers") <> 0)
	If ValorEstadoConc("scroll") = -1 Then bScrollE = True Else bScrollE = (ValorEstadoConc("scroll") = 1)
	If ValorEstadoConc("hidews") = -1 Then bHideE = False Else bHideE = (ValorEstadoConc("hidews") = 1)
	sElems = ValorTextoEstadoConc("elementos")
	FijarConfigBool("/org.openoffice.Office.Linguistic/SpellChecking", "IsSpellAuto", bSpellE)
	' Modo Normal = barra de estado siempre visible; en modo clasico/Aquarius tambien menu y standardbar.
	If Not bRibbon Then
		oLM.createElement("private:resource/menubar/menubar")
		oLM.showElement("private:resource/menubar/menubar")
		oLM.createElement("private:resource/toolbar/standardbar")
		oLM.showElement("private:resource/toolbar/standardbar")
	End If
	oLM.createElement("private:resource/statusbar/statusbar")
	oLM.showElement("private:resource/statusbar/statusbar")
	If sElems <> "" Then
		aElems = Split(sElems, ";")
		For Each r In aElems
			If r <> "" Then oLM.showElement(r)
		Next r
	End If
	oDoc.getCurrentController().getSidebar().setVisible(bSidebarE)
	oVS.ShowRulers = bRulersE
	oVS.ShowHoriScrollBar = bScrollE
	oVS.HideWhitespace = bHideE
	On Error GoTo 0
	If bRibbon Then
		bMenuOk = True
		bStdOk = True
	Else
		bMenuOk = ElementoCreado(oLM, "private:resource/menubar/menubar") And VisibleLM(oLM, "private:resource/menubar/menubar")
		bStdOk = ElementoCreado(oLM, "private:resource/toolbar/standardbar") And _
			(VisibleLM(oLM, "private:resource/toolbar/standardbar") Or StdBarConfigVisible())
	End If
	bStatusOk = ElementoCreado(oLM, "private:resource/statusbar/statusbar") And VisibleLM(oLM, "private:resource/statusbar/statusbar")
	bSpellOk = (LeerConfigBool("/org.openoffice.Office.Linguistic/SpellChecking", "IsSpellAuto", Not bSpellE) = bSpellE)
	If bMenuOk And bStdOk And bStatusOk And bSpellOk And oVS.ShowRulers = bRulersE _
		And oVS.ShowHoriScrollBar = bScrollE And oVS.HideWhitespace = bHideE Then
		BorrarEstadoConc()
		RestaurarDesdeEstadoConc = True
	Else
		RegistrarFalloConc("RestaurarDesdeEstadoConc postcheck fallo: menu=" & bMenuOk & " std=" & bStdOk & _
			" status=" & bStatusOk & " spellOk=" & bSpellOk & " rulers=" & oVS.ShowRulers & "/" & bRulersE & _
			" scroll=" & oVS.ShowHoriScrollBar & "/" & bScrollE & " hidews=" & oVS.HideWhitespace & "/" & bHideE & _
			"; snapshot conservado")
		RestaurarDesdeEstadoConc = False
	End If
End Function

Function ConcentracionEn(oDoc As Object) As Boolean
	' Alterna el modo concentracion en la ventana de oDoc. Devuelve True si quedo activo.
	' Bugfix v3: si LibreOffice se cerro en modo concentracion y al reabrir gMarcos esta vacio pero menubar
	' y statusbar siguen ocultos, recupera las barras estandar en vez de dejar al usuario atrapado sin menu.
	Dim oCtrl As Object, oMarco As Object, oLM As Object, oVS As Object, k As Long, bLateral As Boolean
	Dim bSinEspacios As Boolean, bRibbon As Boolean
	On Local Error GoTo ConcFallo
	oCtrl = oDoc.getCurrentController()
	oMarco = oCtrl.getFrame()
	oLM = oMarco.LayoutManager
	oVS = oCtrl.getViewSettings()
	bRibbon = ModoRibbonActivo()
	k = IndiceMarco(oMarco)
	If k = -1 Then
		' El snapshot JSON es de la PRIMERA ventana que entro y se conserva mientras quede alguna en
		' concentracion: solo es una sesion anterior huerfana si ya no hay marcos vivos registrados
		' (antes, entrar en una 2.a ventana con otra activa lo tomaba por huerfano y no entraba).
		If ValorEstadoConc("activa") = 1 And CuantosMarcos() = 0 Then
			' Sesion anterior cerrada en concentracion: restaurar y NO entrar (la siguiente pulsacion entra limpia).
			' Si la restauracion no se verifica, el snapshot se conserva para reintentar en la siguiente.
			If Not RestaurarDesdeEstadoConc(oDoc, oLM, oVS) Then _
				RegistrarFalloConc("ConcentracionEn recuperacion huerfana no verificada; snapshot conservado")
			ConcentracionEn = False
			Exit Function
		End If
		' El recuperador heredado solo debe dispararse si el elemento YA EXISTE y esta oculto.
		' OJO: isElementVisible devuelve False para elementos aun NO creados (barra de estado
		' perezosa en ventanas recien abiertas); tratarlo como "oculto" hacia que la macro
		' recuperara barras y ni siquiera entrara en concentracion (bug intermitente).
		Dim aPre As Variant, iPre As Long, bMenuCreado As Boolean, bStatusCreado As Boolean
		bMenuCreado = False
		bStatusCreado = False
		aPre = oLM.getElements()
		For iPre = 0 To UBound(aPre)
			If aPre(iPre).ResourceURL = "private:resource/menubar/menubar" Then bMenuCreado = True
			If aPre(iPre).ResourceURL = "private:resource/statusbar/statusbar" Then bStatusCreado = True
		Next iPre
		If ((Not bRibbon) And bMenuCreado And Not VisibleLM(oLM, "private:resource/menubar/menubar")) Or _
		   (bStatusCreado And Not VisibleLM(oLM, "private:resource/statusbar/statusbar")) Then
			Dim aRec As Variant, r As Variant
			aRec = Array("private:resource/menubar/menubar", "private:resource/toolbar/standardbar", _
				"private:resource/toolbar/formattingobjectbar", "private:resource/toolbar/custom_toolbar_escritura", _
				"private:resource/statusbar/statusbar")
			On Error Resume Next
			For Each r In aRec
				oLM.createElement(r)
				oLM.showElement(r)
			Next r
			oVS.ShowRulers = True
			oVS.ShowHoriScrollBar = True
			oVS.HideWhitespace = False
			oCtrl.getSidebar().setVisible(True)
			If Err <> 0 Then RegistrarFalloConc("ConcentracionEn recuperador heredado con error")
			On Local Error GoTo ConcFallo
			ConcentracionEn = False
			Exit Function
		End If

		' Foto previa persistida + pill: sin pill operativa la barra de estado NO se oculta (fallback)
		Dim bStatus0 As Boolean, bSidebar0 As Boolean, bRulers0 As Boolean, bSpell0 As Boolean, bPillOk As Boolean, vPill As Variant
		bStatus0 = VisibleLM(oLM, "private:resource/statusbar/statusbar")
		bRulers0 = oVS.ShowRulers
		bSpell0 = LeerConfigBool("/org.openoffice.Office.Linguistic/SpellChecking", "IsSpellAuto", True)
		' El corrector automatico es global: con otra ventana ya en concentracion ahora esta apagado por
		' ella, asi que el valor original es el que guardo la primera (si no, al salir quedaba apagado).
		Dim bOtras As Boolean, aPrimera As Variant
		bOtras = (CuantosMarcos() > 0)
		If bOtras Then
			aPrimera = gEstados(0)
			If UBound(aPrimera) >= 5 Then bSpell0 = CBool(aPrimera(5))
		End If
		On Error Resume Next
		bSidebar0 = oCtrl.getSidebar().isVisible()
		On Local Error GoTo ConcFallo
		If Not bOtras Then
			' Snapshot v2 de la PRIMERA ventana: foto completa (elementos visibles, scroll y lienzo)
			' para que una recuperacion huerfana pueda rehacer el modo Normal entero.
			Dim aCap0 As Variant, iCap0 As Long, sElems0 As String
			aCap0 = oLM.getElements()
			For iCap0 = LBound(aCap0) To UBound(aCap0)
				If VisibleLM(oLM, aCap0(iCap0).ResourceURL) Then
					If sElems0 <> "" Then sElems0 = sElems0 & ";"
					sElems0 = sElems0 & aCap0(iCap0).ResourceURL
				End If
			Next iCap0
			Dim bSnapOk As Boolean
			bSnapOk = EscribirEstadoConc(True, bStatus0, bSidebar0, bRulers0, bSpell0, _
				oVS.ShowHoriScrollBar, oVS.HideWhitespace, sElems0)
			If Not bSnapOk Then
				' DEUDA C20 (decision documentada): sin snapshot escrito NO se oculta
				' chrome a ciegas —la salida de concentracion depende de esa foto—:
				' se aborta la entrada dejando la UI visible tal cual estaba.
				RegistrarFalloConc("ConcentracionEn entrada abortada: snapshot no escrito; UI visible")
				ConcentracionEn = False
				Exit Function
			End If
		End If
		bPillOk = False
		If Not gContadorOculto Then
			vPill = MotorPy("iniciar_contador", Array(oDoc, DATOS & "\contador-metricas.json", DATOS & "\contador-metrica.txt", True, DATOS & "\contador-overlay.log"))
			bPillOk = Not MotorFallido(vPill) And Left(CStr(vPill), 5) <> "Error"
		End If

		Dim aEls As Variant, aLista() As String, i As Long, n As Long, sURL As String, aOcultos As Variant
		aEls = oLM.getElements()
		n = -1
		ReDim aLista(0 To UBound(aEls) + 1)
		For i = 0 To UBound(aEls)
			sURL = aEls(i).ResourceURL
			If VisibleLM(oLM, sURL) Then
				If sURL = "private:resource/statusbar/statusbar" And Not bPillOk Then
					' Sin pill operativa: la barra de estado queda visible (fallback, nunca a ciegas)
				Else
					n = n + 1
					aLista(n) = sURL
					oLM.hideElement(sURL)
				End If
			End If
		Next i
		If n >= 0 Then
			ReDim Preserve aLista(0 To n)
			aOcultos = aLista
		Else
			aOcultos = Array()
		End If
		bLateral = False
		bSinEspacios = False
		On Error Resume Next
		bLateral = oCtrl.getSidebar().isVisible()
		oCtrl.getSidebar().setVisible(False)
		bSinEspacios = oVS.HideWhitespace
		On Local Error GoTo ConcFallo
		AgregarMarco(oMarco, Array(aOcultos, oVS.ShowRulers, oVS.ShowHoriScrollBar, bLateral, bSinEspacios, bSpell0))
		oVS.ShowRulers = False
		oVS.ShowHoriScrollBar = False
		On Error Resume Next
		oVS.ShowHoriRuler = False
		oVS.ShowVertRuler = False
		oVS.HideWhitespace = True
		On Local Error GoTo ConcFallo
		FijarConfigBool("/org.openoffice.Office.Linguistic/SpellChecking", "IsSpellAuto", False)
		' La barra de estado se crea de forma perezosa y los cambios de vista anteriores pueden
		' re-mostrarla: con la pildora viva se oculta AL FINAL y se reintenta tras una pausa breve.
		If bPillOk Then
			On Error Resume Next
			oLM.createElement("private:resource/statusbar/statusbar")
			oLM.hideElement("private:resource/statusbar/statusbar")
			Wait 40
			oLM.hideElement("private:resource/statusbar/statusbar")
			On Error GoTo 0
		End If
		ConcentracionEn = True
	Else
		MotorPy("detener_contador", Array())
		' Cada ventana se restaura con SU foto en memoria (gEstados). El JSON es solo para recuperar
		' tras un cierre anomalo: se borra, y el corrector global se repone, al salir la ULTIMA ventana.
		Dim bUltima As Boolean
		bUltima = (CuantosMarcos() <= 1)
		Dim aEstado As Variant, aVolver As Variant, j As Long
		aEstado = gEstados(k)
		aVolver = aEstado(0)
		On Error Resume Next
		For j = LBound(aVolver) To UBound(aVolver)
			oLM.showElement(aVolver(j))
		Next j
		On Local Error GoTo ConcFallo
		oVS.ShowRulers = aEstado(1)
		oVS.ShowHoriScrollBar = aEstado(2)
		If aEstado(3) Then
			On Error Resume Next
			oCtrl.getSidebar().setVisible(True)
			On Local Error GoTo ConcFallo
		End If
		If UBound(aEstado) >= 4 Then
			On Error Resume Next
			oVS.HideWhitespace = aEstado(4)
			On Local Error GoTo ConcFallo
		End If
		' Modo Normal = barra de estado siempre visible; en clasico/Aquarius tambien menu y standardbar.
		On Error Resume Next
		If Not bRibbon Then
			oLM.createElement("private:resource/menubar/menubar")
			oLM.showElement("private:resource/menubar/menubar")
			oLM.createElement("private:resource/toolbar/standardbar")
			oLM.showElement("private:resource/toolbar/standardbar")
		End If
		oLM.createElement("private:resource/statusbar/statusbar")
		oLM.showElement("private:resource/statusbar/statusbar")
		On Local Error GoTo ConcFallo
		If bUltima Then
			If UBound(aEstado) >= 5 Then _
				FijarConfigBool("/org.openoffice.Office.Linguistic/SpellChecking", "IsSpellAuto", CBool(aEstado(5)))
			' El JSON solo se borra si esta ventana quedo verificada en Normal; si no,
			' se conserva y la siguiente pulsacion lo recupera como huerfano.
			Dim bSalOk As Boolean
			If bRibbon Then
				bSalOk = ElementoCreado(oLM, "private:resource/statusbar/statusbar") And VisibleLM(oLM, "private:resource/statusbar/statusbar") _
					And oVS.ShowRulers = aEstado(1) And oVS.ShowHoriScrollBar = aEstado(2)
			Else
				bSalOk = ElementoCreado(oLM, "private:resource/menubar/menubar") And VisibleLM(oLM, "private:resource/menubar/menubar") _
					And ElementoCreado(oLM, "private:resource/toolbar/standardbar") And _
					(VisibleLM(oLM, "private:resource/toolbar/standardbar") Or StdBarConfigVisible()) _
					And ElementoCreado(oLM, "private:resource/statusbar/statusbar") And VisibleLM(oLM, "private:resource/statusbar/statusbar") _
					And oVS.ShowRulers = aEstado(1) And oVS.ShowHoriScrollBar = aEstado(2)
			End If
			If UBound(aEstado) >= 4 Then bSalOk = bSalOk And (oVS.HideWhitespace = aEstado(4))
			If UBound(aEstado) >= 5 Then bSalOk = bSalOk And _
				(LeerConfigBool("/org.openoffice.Office.Linguistic/SpellChecking", "IsSpellAuto", Not CBool(aEstado(5))) = CBool(aEstado(5)))
			If bSalOk Then
				BorrarEstadoConc()
			Else
				RegistrarFalloConc("ConcentracionEn salida de la ultima ventana: postcheck fallo; snapshot conservado")
			End If
		End If
		QuitarMarco(k)
		If Not bUltima And Not gContadorOculto Then
			' La pildora sigue con la ventana que aun esta en concentracion.
			On Error Resume Next
			Dim oOtroDoc As Object
			oOtroDoc = gMarcos(CuantosMarcos() - 1).getController().getModel()
			MotorPy("iniciar_contador", Array(oOtroDoc, DATOS & "\contador-metricas.json", DATOS & "\contador-metrica.txt", True, DATOS & "\contador-overlay.log"))
			On Local Error GoTo ConcFallo
		End If
		ConcentracionEn = False
	End If
	Exit Function
ConcFallo:
	' Cero popups: registrar y devolver ESTA ventana al modo Normal completo (menu, barras, reglas,
	' barra de estado), sacarla del registro y, si ya no queda ninguna en concentracion, reponer el
	' corrector y el lateral desde el snapshot y parar la pildora.
	RegistrarErrorBasico("ConcentracionEn")
	On Error Resume Next
	Dim aRecF As Variant, rF As Variant, kF As Long
	aRecF = Array("private:resource/menubar/menubar", "private:resource/toolbar/standardbar", _
		"private:resource/statusbar/statusbar")
	For Each rF In aRecF
		oLM.createElement(rF)
		oLM.showElement(rF)
	Next rF
	oVS.ShowRulers = True
	oVS.ShowHoriScrollBar = True
	oVS.HideWhitespace = False
	kF = IndiceMarco(oMarco)
	If kF >= 0 Then QuitarMarco(kF)
	If CuantosMarcos() = 0 Then
		MotorPy("detener_contador", Array())
		If ValorEstadoConc("activa") = 1 Then RestaurarDesdeEstadoConc(oDoc, oLM, oVS)
	End If
	ConcentracionEn = False
End Function

Sub ModoConcentracion
	If Not EsWriter() Then Exit Sub
	ConcentracionEn(ThisComponent)
End Sub

Function AlternarLienzoEn(oDoc As Object) As Boolean
	Dim oVS As Object
	oVS = oDoc.getCurrentController().getViewSettings()
	oVS.HideWhitespace = Not oVS.HideWhitespace
	AlternarLienzoEn = oVS.HideWhitespace
End Function

Sub AlternarLienzoContinuo
	If Not EsWriter() Then Exit Sub
	AlternarLienzoEn(ThisComponent)
End Sub

Function InmersivoEn(oDoc As Object) As Boolean
	' Foco total en una pulsacion: concentracion (si no estaba) + lienzo continuo.
	' Segunda pulsacion: deshace en orden inverso. Devuelve True si quedo activo.
	' Sin dispatch de pantalla completa: sobre marcos invisibles ese dispatch tumbo la sesion
	' de pruebas en clon (crash intermitente del puente URP); la pantalla completa nativa
	' (Ctrl+Shift+J en la UI en espanol) sigue disponible a mano.
	' Estado POR VENTANA: el inmersivo de esta ventana es su concentracion (que ya trae el lienzo
	' continuo). Antes una bandera global hacia que pulsar en una 2.a ventana "saliera" sin entrar.
	Dim oCtrl As Object, oVS As Object, oMarco As Object
	oCtrl = oDoc.getCurrentController()
	oMarco = oCtrl.getFrame()
	If IndiceMarco(oMarco) >= 0 Then
		' Salir: la concentracion repone el lienzo que habia antes de entrar.
		ConcentracionEn(oDoc)
		InmersivoEn = False
		Exit Function
	End If
	If Not ConcentracionEn(oDoc) Then
		' No entro (p. ej. recupero una sesion huerfana): no fingir que esta activo.
		InmersivoEn = False
		Exit Function
	End If
	oVS = oCtrl.getViewSettings()
	If Not oVS.HideWhitespace Then AlternarLienzoEn(oDoc)
	InmersivoEn = True
End Function

Sub Inmersivo
	If Not EsWriter() Then Exit Sub
	InmersivoEn(ThisComponent)
End Sub

REM ================= Sprint de escritura, progreso en vivo (S2) y estadisticas (S3) =================
Function RegistrarSprint(sCarpeta As String, dInicio As Date, nMin As Double, nPal As Long, sDoc As String) As String
	' Agrega una linea UTF-8 a <sCarpeta>\registro-sprints.csv (con encabezado si el archivo es nuevo).
	' Devuelve "" si salio bien o el mensaje de error.
	On Error GoTo Fallo
	Dim oSFA As Object, oFlujo As Object, oTexto As Object, sUrl As String, bNuevo As Boolean
	Dim sLinea As String, nRitmo As Long, sFin As String
	sFin = Chr(13) & Chr(10)
	oSFA = CreateUnoService("com.sun.star.ucb.SimpleFileAccess")
	If Not oSFA.exists(UrlDe(sCarpeta)) Then oSFA.createFolder(UrlDe(sCarpeta))
	sUrl = ConvertToURL(sCarpeta & "\registro-sprints.csv")
	bNuevo = Not oSFA.exists(sUrl)
	If nMin > 0.05 Then nRitmo = CLng(nPal / nMin) Else nRitmo = 0
	sLinea = Year(dInicio) & "-" & DosCifras(Month(dInicio)) & "-" & DosCifras(Day(dInicio)) & ";" & _
		DosCifras(Hour(dInicio)) & ":" & DosCifras(Minute(dInicio)) & ";" & _
		Replace(Format(nMin, "0.0"), ",", ".") & ";" & nPal & ";" & nRitmo & ";" & Replace(sDoc, ";", ",")
	oFlujo = oSFA.openFileReadWrite(sUrl)
	oFlujo.seek(oFlujo.getLength())
	oTexto = CreateUnoService("com.sun.star.io.TextOutputStream")
	oTexto.setOutputStream(oFlujo.getOutputStream())
	oTexto.setEncoding("UTF-8")
	If bNuevo Then oTexto.writeString("fecha;hora_inicio;minutos;palabras;palabras_por_minuto;documento" & sFin)
	oTexto.writeString(sLinea & sFin)
	oTexto.closeOutput()
	RegistrarSprint = ""
	Exit Function
Fallo:
	RegistrarSprint = "Error " & Err & ": " & Error$
End Function

Function DocSprintValido() As Object
	DocSprintValido = Nothing
	If IsNull(gSprintDocObj) Then Exit Function
	On Error GoTo Invalido
	Dim nTmp As Long
	nTmp = gSprintDocObj.WordCount
	DocSprintValido = gSprintDocObj
	Exit Function
Invalido:
	DocSprintValido = Nothing
End Function

Sub SprintDeEscritura
	If Not EsWriter() Then Exit Sub
	Dim vPyAct As Variant, bPyAct As Boolean
	vPyAct = MotorPy("monitor_sprint_activo", Array())
	bPyAct = False
	If Not MotorFallido(vPyAct) Then
		bPyAct = CBool(vPyAct)
		If Not bPyAct And gSprintActivo Then
			' El sprint termino automaticamente desde Python/HUD o se cancelo desde la pildora.
			gSprintActivo = False
			gSprintDocObj = Nothing
		ElseIf bPyAct And Not gSprintActivo Then
			Dim vFinHud As Variant, vEstHud As Variant, sMsgHud As String
			vFinHud = MotorPy("finalizar_sprint_completo", Array(False, DATOS))
			sMsgHud = CStr(vFinHud)
			vEstHud = MotorPy("resumen_estadisticas_sprints", Array(DATOS))
			If Not MotorFallido(vEstHud) Then sMsgHud = sMsgHud & Chr(10) & Chr(10) & CStr(vEstHud)
			MsgBox sMsgHud, 64, "Sprint terminado"
			Exit Sub
		End If
	End If
	If Not gSprintActivo Then
		Dim sMin As String
		sMin = InputBox("¿Cuánto dura el sprint? Minutos (25) o palabras con w (1500w):" & Chr(10) & _
			"Verás la cuenta regresiva en vivo en la píldora inferior mientras escribes. Vuelve a pulsar Ctrl+Alt+Shift+S para cerrarlo.", _
			"Sprint de escritura", "25")
		If Trim(sMin) = "" Then Exit Sub
		Dim sEntrada As String, bModoPal As Boolean
		sEntrada = Trim(sMin)
		bModoPal = False
		If Right(sEntrada, 1) = "w" Or Right(sEntrada, 1) = "W" Then
			bModoPal = True
			sEntrada = Trim(Left(sEntrada, Len(sEntrada) - 1))
		End If
		If bModoPal Then
			If Not SoloDigitos(sEntrada) Or Len(sEntrada) > 6 Then
				MsgBox "Escribe la meta en palabras como un entero entre 50 y 100000, con w al final (por ejemplo, 1500w).", 48, "Sprint de escritura"
				Exit Sub
			End If
			gSprintMetaPal = CLng(sEntrada)
			If gSprintMetaPal < 50 Or gSprintMetaPal > 100000 Then
				MsgBox "La meta del sprint debe estar entre 50 y 100000 palabras.", 48, "Sprint de escritura"
				Exit Sub
			End If
			gSprintMeta = 0
		Else
			If Not SoloDigitos(sEntrada) Or Len(sEntrada) > 3 Then
				MsgBox "Escribe los minutos del sprint como un entero entre 1 y 480, o una meta de palabras con w (por ejemplo, 25 o 1500w).", 48, "Sprint de escritura"
				Exit Sub
			End If
			gSprintMetaPal = 0
			gSprintMeta = CLng(sEntrada)
			If gSprintMeta < 1 Or gSprintMeta > 480 Then
				MsgBox "El sprint debe durar entre 1 y 480 minutos.", 48, "Sprint de escritura"
				Exit Sub
			End If
		End If
		gSprintInicio = Now()
		gSprintPalabras = PalabrasDe(ThisComponent)
		gSprintDoc = ThisComponent.Title
		gSprintDocObj = ThisComponent
		gSprintActivo = True
		Dim vMon As Variant
		vMon = MotorPy("iniciar_monitor_sprint", Array(ThisComponent, gSprintPalabras, gSprintMeta, gSprintMetaPal, True, DATOS))
		If MotorFallido(vMon) Then
			vMon = "sin respuesta del motor"
		End If
		If CStr(vMon) <> "OK" Then
			' El sprint sigue valiendo (el conteo final lo hace Basic), pero sin avance en vivo ni cierre
			' automatico por meta: se avisa en vez de dejar al usuario esperando un progreso que no llega.
			MsgBox "El sprint empezó, pero no pude activar el avance en vivo (" & CStr(vMon) & ")." & Chr(10) & _
				"Pulsa Ctrl+Alt+Shift+S al terminar para anotarlo igual.", 48, "Sprint de escritura"
		ElseIf Not gContadorOculto Then
			Dim vCnt As Variant
			vCnt = MotorPy("contador_activo", Array())
			If Not MotorFallido(vCnt) Then
				If Not CBool(vCnt) Then
					MotorPy("iniciar_contador", Array(ThisComponent, DATOS & "\contador-metricas.json", DATOS & "\contador-metrica.txt", True, DATOS & "\contador-overlay.log"))
				End If
			End If
		End If
	Else
		Dim oFuente As Object, nResp As Integer
		oFuente = DocSprintValido()
		If Not IsNull(oFuente) Then
			If Not EqualUnoObjects(oFuente, ThisComponent) Then
				nResp = MsgBox("Empezaste el sprint en «" & gSprintDoc & "», no en esta ventana." & Chr(10) & Chr(10) & _
					"• Sí: terminar y guardar el sprint midiendo «" & gSprintDoc & "»." & Chr(10) & _
					"• No: cancelar el sprint sin anotarlo en el registro." & Chr(10) & _
					"• Cancelar: seguir con el sprint activo.", 3 + 32, "Sprint en otro documento")
				If nResp = 2 Then Exit Sub
				If nResp = 7 Then
					MotorPy("detener_monitor_sprint", Array())
					gSprintActivo = False
					gSprintDocObj = Nothing
					MsgBox "Sprint cancelado sin modificar registro-sprints.csv.", 64, "Sprint cancelado"
					Exit Sub
				End If
			End If
		Else
			' El documento de origen se cerro: sin el no hay conteo valido. Se cancela sin registrar
			' (medir ThisComponent aqui anotaria una diferencia contra otro documento, incluso negativa).
			MotorPy("detener_monitor_sprint", Array())
			gSprintActivo = False
			gSprintDocObj = Nothing
			MsgBox "El documento donde empezaste el sprint ya no está abierto." & Chr(10) & _
				"Cancelé el sprint sin anotarlo en registro-sprints.csv.", 48, "Sprint cancelado"
			Exit Sub
		End If

		Dim bUsarMotorFin As Boolean, vEst As Variant, sMsg As String
		bUsarMotorFin = False
		vPyAct = MotorPy("monitor_sprint_activo", Array())
		If Not MotorFallido(vPyAct) Then bUsarMotorFin = CBool(vPyAct)
		If bUsarMotorFin Then
			Dim vFin As Variant
			vFin = MotorPy("finalizar_sprint_completo", Array(False, DATOS))
			sMsg = CStr(vFin)
			vEst = MotorPy("resumen_estadisticas_sprints", Array(DATOS))
			If Not MotorFallido(vEst) Then sMsg = sMsg & Chr(10) & Chr(10) & CStr(vEst)
			gSprintActivo = False
			gSprintDocObj = Nothing
			MsgBox sMsg, 64, "Sprint terminado"
			Exit Sub
		End If

		MotorPy("detener_monitor_sprint", Array())
		Dim nMin As Double, nPal As Long, nRitmo As Long, sError As String
		nMin = (Now() - gSprintInicio) * 24 * 60
		nPal = PalabrasDe(oFuente) - gSprintPalabras
		If nMin > 0.05 Then nRitmo = CLng(nPal / nMin) Else nRitmo = 0
		sMsg = "Escribiste " & nPal & " palabras en " & Format(nMin, "0.0") & " min" & _
			" (" & nRitmo & " por minuto)." & Chr(10)
		If gSprintMetaPal > 0 Then
			If nPal >= gSprintMetaPal Then
				sMsg = sMsg & "Cumpliste la meta de " & gSprintMetaPal & " palabras."
			Else
				sMsg = sMsg & "Te faltaban " & (gSprintMetaPal - nPal) & " palabras para la meta de " & gSprintMetaPal & "."
			End If
		ElseIf nMin >= gSprintMeta Then
			sMsg = sMsg & "Cumpliste los " & gSprintMeta & " minutos."
		Else
			sMsg = sMsg & "Te faltaban " & Format(gSprintMeta - nMin, "0.0") & " min de los " & gSprintMeta & "."
		End If
		sError = RegistrarSprint(DATOS, gSprintInicio, nMin, nPal, gSprintDoc)
		If sError = "" Then
			sMsg = sMsg & Chr(10) & "Quedó anotado en registro-sprints.csv."
			MotorPy("registrar_cierre_sprint", Array(oFuente, DATOS, nMin, nPal))
			vEst = MotorPy("resumen_estadisticas_sprints", Array(DATOS))
			If Not MotorFallido(vEst) Then sMsg = sMsg & Chr(10) & Chr(10) & CStr(vEst)
		Else
			sMsg = sMsg & Chr(10) & "No pude anotarlo en registro-sprints.csv: " & sError
		End If
		gSprintActivo = False
		gSprintDocObj = Nothing
		MsgBox sMsg, 64, "Sprint terminado"
	End If
End Sub

Sub EstadisticasSprints
	Dim v As Variant
	v = MotorPy("resumen_estadisticas_sprints", Array(DATOS))
	If MotorFallido(v) Then
		MsgBox "No pude leer las estadísticas: " & CStr(v), 48, "Estadísticas de escritura"
	Else
		MsgBox CStr(v), 64, "Estadísticas y meta diaria"
	End If
End Sub

Sub ConfigurarMetaDiaria
	Dim sMeta As String, v As Variant
	sMeta = InputBox("¿Cuántas palabras quieres escribir por día como meta diaria?", "Meta diaria de palabras", "1000")
	If Trim(sMeta) = "" Then Exit Sub
	If Not SoloDigitos(sMeta) Or Len(Trim(sMeta)) > 6 Then
		MsgBox "Escribe un número entero de palabras entre 50 y 100000 (por ejemplo, 1000).", 48, "Meta diaria"
		Exit Sub
	End If
	If CLng(sMeta) < 50 Or CLng(sMeta) > 100000 Then
		MsgBox "La meta diaria debe estar entre 50 y 100000 palabras.", 48, "Meta diaria"
		Exit Sub
	End If
	v = MotorPy("fijar_meta_diaria", Array(DATOS, CLng(sMeta)))
	If MotorFallido(v) Then
		MsgBox "No pude guardar la meta: " & CStr(v), 48, "Meta diaria"
	Else
		EstadisticasSprints
	End If
End Sub

Sub AbrirPanelEstadisticasCalc
	Dim v As Variant
	v = MotorPy("generar_panel_calc_sprints", Array(DATOS, True))
	If MotorFallido(v) Then
		MsgBox "No pude abrir el panel de Calc: " & CStr(v), 48, "Panel de estadísticas"
	End If
End Sub

REM ================= Puente con Obsidian de alta fidelidad =================
Function ExportarMarkdown(oDoc As Object, sRuta As String) As String
	' Guarda una copia en Markdown conservando rasgos de Obsidian; el documento sigue con su ruta y formato.
	Dim v As Variant
	gUltimoExportoPlano = False
	v = MotorPy("exportar_markdown_obsidian", Array(oDoc, sRuta))
	If Not MotorFallido(v) Then
		ExportarMarkdown = CStr(v)
		Exit Function
	End If
	gUltimoExportoPlano = True
	On Error GoTo Fallo
	Dim a(1) As New com.sun.star.beans.PropertyValue
	a(0).Name = "FilterName" : a(0).Value = "Markdown"
	a(1).Name = "Overwrite" : a(1).Value = True
	oDoc.storeToURL(UrlDe(sRuta), a())
	ExportarMarkdown = ""
	Exit Function
Fallo:
	ExportarMarkdown = "Error " & Err & ": " & Error$
End Function

Function RespaldarNota(sRutaNota As String, sCarpeta As String) As String
	' Copia la nota a <sCarpeta>\<nombre>-<AAAAMMDD-HHMMSS>.md. "" si salio bien.
	On Error GoTo Fallo
	Dim oSFA As Object, sDestino As String
	oSFA = CreateUnoService("com.sun.star.ucb.SimpleFileAccess")
	If Not oSFA.exists(UrlDe(sCarpeta)) Then oSFA.createFolder(UrlDe(sCarpeta))
	sDestino = sCarpeta & "\" & NombreArchivo(SinExtension(sRutaNota)) & "-" & MarcaDeTiempo() & ".md"
	oSFA.copy(UrlDe(sRutaNota), ConvertToURL(sDestino))
	gUltimoRespaldoNota = sDestino
	' Rotacion: maximo 50 respaldos (los nombres llevan marca de tiempo y ordenan solos).
	' Nunca bloquea la exportacion: el respaldo recien creado ya existe aunque esto falle.
	On Error Resume Next
	Dim aTodos As Variant, aNombres() As String, i2 As Long, j2 As Long, sTmpN As String
	aTodos = oSFA.getFolderContents(UrlDe(sCarpeta), False)
	If IsArray(aTodos) And UBound(aTodos) >= 50 Then
		ReDim aNombres(0 To UBound(aTodos))
		For i2 = 0 To UBound(aTodos)
			aNombres(i2) = NombreArchivo(ConvertFromURL(aTodos(i2)))
		Next i2
		For i2 = 0 To UBound(aNombres) - 1
			For j2 = i2 + 1 To UBound(aNombres)
				If aNombres(j2) < aNombres(i2) Then
					sTmpN = aNombres(i2)
					aNombres(i2) = aNombres(j2)
					aNombres(j2) = sTmpN
				End If
			Next j2
		Next i2
		For i2 = 0 To UBound(aNombres) - 50
			Kill UrlDe(sCarpeta & "\" & aNombres(i2))
		Next i2
	End If
	On Error GoTo Fallo
	RespaldarNota = ""
	Exit Function
Fallo:
	RespaldarNota = "Error " & Err & ": " & Error$
End Function

Function RutaOrigenEnBoveda(oDoc As Object) As String
	Dim sBovSis As String, sOrig As String, v As Variant
	RutaOrigenEnBoveda = ""
	sBovSis = LCase(BOVEDA & "\")
	If oDoc.getURL() <> "" Then
		sOrig = ConvertFromURL(oDoc.getURL())
		If LCase(Left(sOrig, Len(sBovSis))) = sBovSis Then
			RutaOrigenEnBoveda = sOrig
			Exit Function
		End If
	End If
	v = MotorPy("origen_obsidian_de", Array(oDoc))
	If Not MotorFallido(v) And CStr(v) <> "" Then
		sOrig = CStr(v)
		If LCase(Left(sOrig, Len(sBovSis))) = sBovSis Then RutaOrigenEnBoveda = sOrig
	End If
End Function

Function VieneDeLaBoveda(oDoc As Object) As Boolean
	VieneDeLaBoveda = (RutaOrigenEnBoveda(oDoc) <> "")
End Function

Sub ExportarAObsidian
	If Not EsWriter() Then Exit Sub
	Dim oDoc As Object, sNombre As String, sSugerido As String, sCarpetaDest As String
	Dim sRuta As String, sError As String, sOrig As String
	oDoc = ThisComponent
	gUltimoRespaldoNota = ""
	sCarpetaDest = BOVEDA
	sOrig = RutaOrigenEnBoveda(oDoc)
	sSugerido = SanearNombre(SinExtension(oDoc.Title))
	If sOrig <> "" Then
		sCarpetaDest = Left(sOrig, Len(sOrig) - Len(NombreArchivo(sOrig)) - 1)
		If sCarpetaDest = "" Then sCarpetaDest = BOVEDA
		If MsgBox(AVISO_SOBREESCRIBIR_BOVEDA & Chr(10) & Chr(10) & "¿Continuar con la exportación a Obsidian?", _
			4 + 32, "Exportar a Obsidian") <> 6 Then Exit Sub
	End If
	sNombre = InputBox("Nombre de la nota en tu bóveda de Obsidian:", "Exportar a Obsidian", sSugerido)
	If Trim(sNombre) = "" Then Exit Sub
	sNombre = SanearNombre(sNombre)
	sRuta = sCarpetaDest & "\" & sNombre & ".md"
	If FileExists(ConvertToURL(sRuta)) Then
		If MsgBox("Ya existe «" & sNombre & ".md» en la bóveda." & Chr(10) & _
			"Antes de reemplazarla guardaré una copia en " & DATOS & "\respaldos-notas." & Chr(10) & Chr(10) & _
			"¿Reemplazarla?", 4 + 48, "Exportar a Obsidian") <> 6 Then Exit Sub
		sError = RespaldarNota(sRuta, DATOS & "\respaldos-notas")
		If sError <> "" Then
			MsgBox "No pude guardar la copia de seguridad, así que no reemplacé la nota." & Chr(10) & sError, 16, "Exportar a Obsidian"
			Exit Sub
		End If
	End If
	sError = ExportarMarkdown(oDoc, sRuta)
	If sError <> "" Then
		MsgBox "No pude exportar la nota." & Chr(10) & sError, 16, "Exportar a Obsidian"
	Else
		If gUltimoExportoPlano Then
			MsgBox "Nota guardada en Obsidian con el filtro Markdown PLANO (el puente de alta fidelidad no respondió): pueden haberse perdido [[wikienlaces]], YAML, incrustados y notas al pie." & Chr(10) & sNombre & ".md" & Chr(10) & "Tu documento sigue abierto con su formato original.", 48, "Exportar a Obsidian"
		Else
			MsgBox "Nota guardada en Obsidian con fidelidad completa: " & sNombre & ".md" & Chr(10) & _
				"Tu documento sigue abierto con su formato original." & IIf(gUltimoRespaldoNota <> "", Chr(10) & "Respaldo previo: " & gUltimoRespaldoNota, ""), 64, "Exportar a Obsidian"
		End If
	End If
End Sub

Sub AbrirNotaDeObsidian
	Dim oFP As Object, aFiles As Variant, v As Variant
	oFP = CreateUnoService("com.sun.star.ui.dialogs.FilePicker")
	On Error Resume Next
	oFP.setDisplayDirectory(ConvertToURL(BOVEDA))
	On Error GoTo 0
	oFP.appendFilter("Notas de Obsidian (*.md)", "*.md")
	oFP.setCurrentFilter("Notas de Obsidian (*.md)")
	oFP.setTitle("Abrir nota de Obsidian")
	If oFP.execute() <> 1 Then Exit Sub
	aFiles = oFP.getSelectedFiles()
	v = MotorPy("abrir_markdown_obsidian", Array(aFiles(0), False, BOVEDA))
	If MotorFallido(v) Then
		Dim aArgs(0) As New com.sun.star.beans.PropertyValue
		aArgs(0).Name = "FilterName" : aArgs(0).Value = "Markdown"
		On Error GoTo NoAbrio
		StarDesktop.loadComponentFromURL(aFiles(0), "_blank", 0, aArgs())
		On Error GoTo 0
		MsgBox "El puente de alta fidelidad no respondió: abrí la nota con el filtro Markdown plano (pueden perderse [[wikienlaces]], YAML, incrustados, callouts y notas al pie). Evita exportarla de vuelta hasta revisar.", 48, "Abrir nota de Obsidian"
	End If
	Exit Sub
NoAbrio:
	MsgBox "No pude abrir la nota: " & Error$, 16, "Abrir nota de Obsidian"
End Sub

REM ================= Normalizacion tipografica RAE, auditoria de prosa y escenas =================
Function NormalizarTipografiaEn(oDoc As Object) As String
	Dim v As Variant
	v = MotorPy("normalizar_tipografia_doc", Array(oDoc))
	If MotorFallido(v) Then
		NormalizarTipografiaEn = "Error: " & CStr(v)
	Else
		NormalizarTipografiaEn = CStr(v)
	End If
End Function

Sub NormalizarTipografia
	If Not EsWriter() Then Exit Sub
	Dim sRes As String
	sRes = NormalizarTipografiaEn(ThisComponent)
	MsgBox sRes, 64, "Normalizar diálogos y tipografía RAE"
End Sub

Function LeerEnVozEn(oDoc As Object) As String
	Dim v As Variant
	v = MotorPy("leer_en_voz", Array(oDoc, False))
	If MotorFallido(v) Then LeerEnVozEn = "Error: " & CStr(v) Else LeerEnVozEn = CStr(v)
End Function

Sub LeerEnVoz
	If Not EsWriter() Then Exit Sub
	Dim v As Variant
	v = MotorPy("leer_en_voz_toggle", Array(ThisComponent))
	If MotorFallido(v) Or Left(CStr(v), 5) = "Error" Then
		MsgBox CStr(v), 48, "Leer en voz alta"
	End If
End Sub

Sub AbrirPaletaComandos
	If Not EsWriter() Then Exit Sub
	MotorPy("abrir_paleta_comandos", Array(ThisComponent))
End Sub

Sub AbrirEstudioVisual
	If Not EsWriter() Then Exit Sub
	Dim v As Variant
	v = MotorPy("abrir_estudio_visual", Array(ThisComponent, DATOS))
	If MotorFallido(v) Or Left(CStr(v), 5) = "Error" Then
		MsgBox CStr(v), 48, "Estudio visual"
	End If
End Sub

Sub AbrirAuditorProsa
	If Not EsWriter() Then Exit Sub
	Dim v As Variant
	v = MotorPy("abrir_auditor_prosa", Array(ThisComponent, DATOS))
	If MotorFallido(v) Or Left(CStr(v), 5) = "Error" Then
		MsgBox CStr(v), 48, "Auditor de prosa"
	End If
End Sub

Sub PulirDialogosConfigurable
	If Not EsWriter() Then Exit Sub
	Dim v As Variant
	v = MotorPy("pulir_dialogos_doc", Array(ThisComponent, ""))
	If MotorFallido(v) Or Left(CStr(v), 5) = "Error" Then
		MsgBox CStr(v), 48, "Pulir diálogos"
	Else
		MsgBox CStr(v), 64, "Pulir diálogos"
	End If
End Sub

Sub GuardarSnapshotDoc
	If Not EsWriter() Then Exit Sub
	Dim sNota As String, v As Variant
	sNota = InputBox("Nota opcional para este snapshot (deja vacío para omitir):", "Guardar snapshot", "")
	v = MotorPy("guardar_snapshot_doc", Array(ThisComponent, DATOS, sNota, True))
	If MotorFallido(v) Or Left(CStr(v), 5) = "Error" Then
		MsgBox CStr(v), 48, "Snapshot"
	Else
		MsgBox CStr(v), 64, "Snapshot"
	End If
End Sub

Sub ExportarLimpioEditorial
	If Not EsWriter() Then Exit Sub
	Dim sFmt As String, v As Variant
	sFmt = Trim(LCase(InputBox("Formato limpio: ao3_portapapeles, ao3_html, markdown, docx o pdf", "Exportar limpio", "ao3_html")))
	If sFmt = "" Then Exit Sub
	v = MotorPy("exportar_editorial_doc", Array(ThisComponent, sFmt, ""))
	If MotorFallido(v) Or Left(CStr(v), 5) = "Error" Then
		MsgBox CStr(v), 48, "Exportar limpio"
	Else
		MsgBox CStr(v), 64, "Exportar limpio"
	End If
End Sub

Function AlternarColumnaEn(oDoc As Object) As String
	Dim v As Variant
	v = MotorPy("alternar_columna_centrada", Array(oDoc))
	If MotorFallido(v) Then AlternarColumnaEn = "Error: " & CStr(v) Else AlternarColumnaEn = CStr(v)
End Function

Sub AlternarColumna
	If Not EsWriter() Then Exit Sub
	Dim sRes As String
	sRes = AlternarColumnaEn(ThisComponent)
	If Left(sRes, 5) = "Error" Then
		MsgBox sRes, 48, "Columna centrada"
	ElseIf sRes = "activada" Then
		MsgBox "Columna centrada activada (ancho útil 15 cm)." & Chr(10) & _
			"Ojo: el PDF saldrá con estos márgenes mientras esté activa; desactívala para tesis e impresos.", 64, "Columna centrada"
	End If
End Sub

Function CortarADescartesEn(oDoc As Object) As String
	Dim v As Variant
	v = MotorPy("cortar_a_descartes", Array(oDoc, DATOS))
	If MotorFallido(v) Then CortarADescartesEn = "Error: " & CStr(v) Else CortarADescartesEn = CStr(v)
End Function

Sub CortarADescartes
	If Not EsWriter() Then Exit Sub
	Dim sRes As String
	sRes = CortarADescartesEn(ThisComponent)
	If Left(sRes, 5) = "Error" Then
		MsgBox sRes, 48, "Cortar a descartes"
	Else
		MsgBox sRes, 64, "Cortar a descartes"
	End If
End Sub

Sub AlternarContador
	' Ctrl+Alt+Shift+C y menu Escritura: muestra/oculta la pildora flotante de conteo.
	If Not EsWriter() Then Exit Sub
	Dim v As Variant, r As Variant
	v = MotorPy("contador_activo", Array())
	Dim bActivo As Boolean
	bActivo = False
	If Not MotorFallido(v) Then bActivo = CBool(v)
	If bActivo Then
		MotorPy("detener_contador", Array(True))
		gContadorOculto = True
	Else
		r = MotorPy("iniciar_contador", Array(ThisComponent, DATOS & "\contador-metricas.json", DATOS & "\contador-metrica.txt", True, DATOS & "\contador-overlay.log"))
		If MotorFallido(r) Or Left(CStr(r), 5) = "Error" Then
			MsgBox "No pude mostrar el contador flotante: " & CStr(r), 48, "Contador de palabras"
		Else
			gContadorOculto = False
		End If
	End If
End Sub

Sub SincronizarGoogleDocs
	' Ctrl+Alt+Shift+G y menu Escritura > Exportar: sincroniza el documento con Google Docs.
	If Not EsWriter() Then Exit Sub
	Dim v As Variant
	v = MotorPy("gdocs_sincronizar_doc", Array(ThisComponent, "", "manual"))
	If MotorFallido(v) Or Left(CStr(v), 5) = "Error" Then
		MsgBox "No pude sincronizar con Google Docs: " & CStr(v), 48, "Google Docs Sync"
	End If
End Sub

Sub AbrirGoogleDocsGestor
	' Menu Escritura > Exportar: abre el gestor / selector de cuenta y documentos Google Docs.
	Dim v As Variant
	If EsWriter() Then
		v = MotorPy("gdocs_abrir_gestor", Array(ThisComponent, "gestor"))
	Else
		v = MotorPy("gdocs_abrir_gestor", Array())
	End If
	If MotorFallido(v) Or Left(CStr(v), 5) = "Error" Then
		MsgBox "No pude abrir el gestor de Google Docs: " & CStr(v), 48, "Google Docs Sync"
	End If
End Sub

Function AnalizarProsaEn(oDoc As Object, sRutaInforme As String) As String
	Dim v As Variant
	v = MotorPy("analizar_prosa_doc", Array(oDoc, sRutaInforme))
	If MotorFallido(v) Then
		AnalizarProsaEn = "Error: " & CStr(v)
	Else
		AnalizarProsaEn = CStr(v)
	End If
End Function

Sub AnalizarProsa
	If Not EsWriter() Then Exit Sub
	Dim sRes As String, sHtml As String
	sRes = AnalizarProsaEn(ThisComponent, DATOS & "\ultimo-analisis-prosa.md")
	' «Error:» o «Error al…» es fallo del motor; un informe que empiece por «Errores…» no.
	If Left(sRes, 6) = "Error:" Or Left(sRes, 6) = "Error " Then
		MsgBox sRes, 48, "Radiografía y auditoría de prosa"
		Exit Sub
	End If
	MsgBox sRes, 64, "Radiografía y auditoría de prosa"
	sHtml = DATOS & "\ultimo-analisis-prosa.html"
	If FileExists(ConvertToURL(sHtml)) Then
		On Error Resume Next
		CreateUnoService("com.sun.star.system.SystemShellExecute").execute(ConvertToURL(sHtml), "", _
			com.sun.star.system.SystemShellExecuteFlags.URIS_ONLY)
		On Error GoTo 0
	End If
End Sub

Function InsertarSeparadorEscenaEn(oDoc As Object) As String
	Dim v As Variant
	v = MotorPy("insertar_separador_escena", Array(oDoc))
	If MotorFallido(v) Then
		InsertarSeparadorEscenaEn = "Error: " & CStr(v)
	Else
		InsertarSeparadorEscenaEn = CStr(v)
	End If
End Function

Sub InsertarSeparadorEscena
	If Not EsWriter() Then Exit Sub
	InsertarSeparadorEscenaEn(ThisComponent)
End Sub

REM ================= Tipografia literaria (fuente del cuerpo del documento) =================
Function CambiarFuenteCuerpoEn(oDoc As Object, sFuente As String) As Long
	Dim v As Variant
	v = MotorPy("cambiar_fuente_cuerpo", Array(oDoc, sFuente, 0))
	If MotorFallido(v) Then CambiarFuenteCuerpoEn = -1 Else CambiarFuenteCuerpoEn = CLng(v)
End Function

Function NombresTipografiasEn() As Variant
	' Nombres de las fuentes literarias REALMENTE instaladas (segun el motor); Variant vacio si falla.
	Dim v As Variant, aLin() As String
	v = MotorPy("lista_tipografias", Array())
	If MotorFallido(v) Then
		NombresTipografiasEn = ""
		Exit Function
	End If
	aLin = Split(CStr(v), Chr(10))
	If UBound(aLin) < 1 Then
		NombresTipografiasEn = ""
		Exit Function
	End If
	NombresTipografiasEn = Split(aLin(0), "|")
End Function

Sub ElegirTipografia
	If Not EsWriter() Then Exit Sub
	Dim aFuentes As Variant, sLista As String, i As Long, sResp As String, nIdx As Long, nCamb As Long
	Dim v As Variant, aLin() As String
	aFuentes = NombresTipografiasEn()
	If VarType(aFuentes) <> 8204 And Not IsArray(aFuentes) Then
		MsgBox "No pude cargar la lista de tipografías instaladas (el motor no respondió).", 48, "Tipografía literaria"
		Exit Sub
	End If
	v = MotorPy("lista_tipografias", Array())
	aLin = Split(CStr(v), Chr(10))
	sLista = "Elige el número de la fuente para el TEXTO de este documento (solo cambia los estilos, no tu formato directo):" & Chr(10) & Chr(10)
	For i = 1 To UBound(aLin)
		sLista = sLista & aLin(i) & Chr(10)
	Next i
	sResp = InputBox(sLista, "Tipografía literaria", "1")
	If Trim(sResp) = "" Then Exit Sub
	If Not SoloDigitos(sResp) Or Len(Trim(sResp)) > 2 Then
		MsgBox "Escribe el número de la lista (por ejemplo, 1).", 48, "Tipografía literaria"
		Exit Sub
	End If
	nIdx = CLng(sResp) - 1
	If nIdx < 0 Or nIdx > UBound(aFuentes) Then
		MsgBox "Ese número no está en la lista (1 a " & (UBound(aFuentes) + 1) & ").", 48, "Tipografía literaria"
		Exit Sub
	End If
	nCamb = CambiarFuenteCuerpoEn(ThisComponent, CStr(aFuentes(nIdx)))
	If nCamb < 0 Then
		MsgBox "No pude cambiar la fuente.", 48, "Tipografía literaria"
	Else
		MsgBox "Listo: el texto ahora usa «" & CStr(aFuentes(nIdx)) & "» (estilos ajustados: " & nCamb & "). Guarda con Ctrl+G para conservar el cambio.", 64, "Tipografía literaria"
	End If
End Sub

REM ================= Saneo de tinta invisible y diagnostico de UI =================
Function RestablecerTintaEn(oDoc As Object) As String
	' Devuelve CharColor/tema directos a Automatico (motor, un solo paso de Deshacer). Nunca pinta color literal.
	Dim v As Variant
	v = MotorPy("restablecer_tinta_automatica", Array(oDoc))
	If MotorFallido(v) Then
		RestablecerTintaEn = "Error: el motor no respondio (" & CStr(v) & ")"
	Else
		RestablecerTintaEn = CStr(v)
	End If
End Function

Sub RestablecerTintaAutomatica
	If Not EsWriter() Then Exit Sub
	Dim sRes As String
	sRes = RestablecerTintaEn(ThisComponent)
	MsgBox sRes, 64, "Restablecer tinta automática"
End Sub

Sub VerificarRepararUI
	' Solo diagnostico (Writer esta abierto: JAMAS se escribe el perfil desde aqui).
	' La reparacion real se hace con LibreOffice cerrado: reparar-aquarius.cmd (reparar-ui).
	If Not EsWriter() Then Exit Sub
	Dim v As Variant
	v = MotorPy("verificar_ui_texto", Array(DATOS & "\ui-verificar.txt"))
	If MotorFallido(v) Then
		MsgBox "No pude verificar la UI (el motor no respondio). Cierra LibreOffice y ejecuta reparar-aquarius.cmd para reparar y verificar.", 48, "Verificar / Reparar UI AQUARIUS"
	Else
		MsgBox CStr(v) & Chr(10) & Chr(10) & "Para reparar tras una actualización: cierra LibreOffice y ejecuta reparar-aquarius.cmd.", 64, "Verificar / Reparar UI AQUARIUS"
	End If
End Sub

REM ================= PDF para imprimir, EPUB (S4) y Revisor de Tesis UNFV (S5) =================
Function QuitarColoresTema(oDoc As Object) As Long
	' Estilos y formato directo con colores de AQUARIUS o Dark Castle legacy -> color automatico (negro al imprimir).
	' Respaldo sin motor (decimales = hex): legacy BAE67E/FF000F/4DBCED/FF8040/FFD580/9C9C9C y sus claros
	' 2D6A1E/A8000A/0B5E8A/AD4800/7A4D00/595959; AQUARIUS 7DD3C7/8FB8D8/79C7E3/8FD8B4/D8E6E8/A8BEC4 y sus
	' equivalentes claros del JSON 0F766E/35618E/0E6E8C/137547/2E4A54/4A5F68.
	Dim v As Variant
	v = MotorPy("limpiar_colores_tema_doc", Array(oDoc))
	If Not MotorFallido(v) Then
		QuitarColoresTema = CLng(v)
		Exit Function
	End If
	Dim aFamilias As Variant, f As Variant, oFam As Object, aNombres As Variant, n As Variant
	Dim oEstilo As Object, nColor As Long, nCambios As Long
	aFamilias = Array("ParagraphStyles", "CharacterStyles")
	On Error Resume Next
	For Each f In aFamilias
		oFam = oDoc.StyleFamilies.getByName(f)
		aNombres = oFam.getElementNames()
		For Each n In aNombres
			oEstilo = oFam.getByName(n)
			nColor = -2
			nColor = oEstilo.CharColor
			If nColor = 12248702 Or nColor = 16711695 Or nColor = 5094637 Or nColor = 16744512 Or nColor = 16766336 Or nColor = 10263708 Or nColor = 2976286 Or nColor = 11010058 Or nColor = 745098 Or nColor = 11356160 Or nColor = 8015104 Or nColor = 5855577 Or nColor = 8246215 Or nColor = 9418968 Or nColor = 7981027 Or nColor = 9427124 Or nColor = 14214888 Or nColor = 11058884 Or nColor = 1013358 Or nColor = 3498382 Or nColor = 945804 Or nColor = 1275207 Or nColor = 3033684 Or nColor = 4874088 Then
				oEstilo.CharColor = -1
				nCambios = nCambios + 1
			End If
		Next n
	Next f
	QuitarColoresTema = nCambios
End Function

Function ExportarPDFImpresion(oDoc As Object, sPdf As String) As String
	' Copia oDoc a TEMP, quita los colores del tema en la copia y la exporta a PDF. El original no cambia.
	Dim sTmp As String, oCopia As Object
	On Error GoTo Fallo
	sTmp = ConvertToURL(Environ("TEMP") & "\lo-impresion-" & MarcaDeTiempo() & ".odt")
	Dim a1(0) As New com.sun.star.beans.PropertyValue
	a1(0).Name = "FilterName" : a1(0).Value = "writer8"
	oDoc.storeToURL(sTmp, a1())
	Dim a2(0) As New com.sun.star.beans.PropertyValue
	a2(0).Name = "Hidden" : a2(0).Value = True
	oCopia = StarDesktop.loadComponentFromURL(sTmp, "_blank", 0, a2())
	QuitarColoresTema(oCopia)
	Dim aFiltro(0) As New com.sun.star.beans.PropertyValue
	aFiltro(0).Name = "ViewPDFAfterExport" : aFiltro(0).Value = False
	Dim a3(1) As New com.sun.star.beans.PropertyValue
	a3(0).Name = "FilterName" : a3(0).Value = "writer_pdf_Export"
	a3(1).Name = "FilterData" : a3(1).Value = aFiltro()
	oCopia.storeToURL(UrlDe(sPdf), a3())
	oCopia.close(True)
	Kill sTmp
	ExportarPDFImpresion = ""
	Exit Function
Fallo:
	ExportarPDFImpresion = "Error " & Err & ": " & Error$
	On Error Resume Next
	If Not IsNull(oCopia) Then oCopia.close(True)
	Kill sTmp
End Function

Sub ExportarPDFParaImprimir
	If Not EsWriter() Then Exit Sub
	Dim oDoc As Object, sPdf As String, sError As String
	oDoc = ThisComponent
	If Not oDoc.hasLocation() Then
		MsgBox "Guarda el documento primero (Ctrl+G) para saber dónde dejar el PDF.", 48, "PDF para imprimir"
		Exit Sub
	End If
	sPdf = SinExtension(ConvertFromURL(oDoc.getURL())) & " (para imprimir).pdf"
	sError = ExportarPDFImpresion(oDoc, sPdf)
	If sError <> "" Then
		MsgBox "No pude crear el PDF." & Chr(10) & sError, 16, "PDF para imprimir"
		Exit Sub
	End If
	On Error GoTo NoAbrio
	CreateUnoService("com.sun.star.system.SystemShellExecute").execute(ConvertToURL(sPdf), "", _
		com.sun.star.system.SystemShellExecuteFlags.URIS_ONLY)
	Exit Sub
NoAbrio:
	MsgBox "El PDF quedó listo, pero no pude abrirlo:" & Chr(10) & sPdf, 48, "PDF para imprimir"
End Sub

Function ExportarManuscritoEn(oDoc As Object, sPdf As String) As String
	' PDF de envio junto al documento («... (manuscrito).pdf»), con la misma limpieza que el de imprimir.
	ExportarManuscritoEn = ExportarPDFImpresion(oDoc, sPdf)
End Function

Sub ExportarManuscrito
	If Not EsWriter() Then Exit Sub
	Dim oDoc As Object, sPdf As String, sError As String
	oDoc = ThisComponent
	If Not oDoc.hasLocation() Then
		MsgBox "Guarda el documento primero (Ctrl+G) para saber dónde dejar el PDF del manuscrito.", 48, "PDF manuscrito"
		Exit Sub
	End If
	sPdf = SinExtension(ConvertFromURL(oDoc.getURL())) & " (manuscrito).pdf"
	If FileExists(ConvertToURL(sPdf)) Then
		If MsgBox("Ya existe «" & NombreArchivo(ConvertFromURL(sPdf)) & "»." & Chr(10) & Chr(10) & "¿Reemplazarlo?", 4 + 32, "PDF manuscrito") <> 6 Then Exit Sub
	End If
	sError = ExportarManuscritoEn(oDoc, sPdf)
	If sError <> "" Then
		MsgBox "No pude crear el PDF del manuscrito." & Chr(10) & sError, 16, "PDF manuscrito"
	Else
		MsgBox "PDF del manuscrito creado en:" & Chr(10) & sPdf, 64, "PDF manuscrito"
	End If
End Sub

Function ExportarEPUBEn(oDoc As Object, sEpub As String) As String
	Dim v As Variant
	v = MotorPy("exportar_epub_limpio", Array(oDoc, sEpub))
	If MotorFallido(v) Then
		ExportarEPUBEn = "Error: " & CStr(v)
	Else
		ExportarEPUBEn = CStr(v)
	End If
End Function

Sub ExportarAEPUB
	If Not EsWriter() Then Exit Sub
	Dim oDoc As Object, sNombre As String, sRuta As String, sErr As String
	oDoc = ThisComponent
	sNombre = SanearNombre(SinExtension(oDoc.Title))
	sNombre = InputBox("Nombre del archivo EPUB (se guardará en datos\exportaciones\):", "Exportar a EPUB (Lunaria / Calibre)", sNombre)
	If Trim(sNombre) = "" Then Exit Sub
	sNombre = SanearNombre(sNombre)
	sRuta = DATOS & "\exportaciones\" & sNombre & ".epub"
	If FileExists(ConvertToURL(sRuta)) Then
		If MsgBox("Ya existe «" & sNombre & ".epub» en datos\exportaciones." & Chr(10) & Chr(10) & "¿Reemplazarlo?", 4 + 32, "Exportar a EPUB") <> 6 Then Exit Sub
	End If
	sErr = ExportarEPUBEn(oDoc, sRuta)
	If sErr <> "" Then
		MsgBox "No pude exportar el EPUB." & Chr(10) & sErr, 16, "Exportar a EPUB"
	Else
		MsgBox "EPUB limpio creado en:" & Chr(10) & sRuta & Chr(10) & Chr(10) & _
			"Sin colores forzados del tema oscuro: listo para leer en Lunaria o Calibre.", 64, "Exportar a EPUB"
	End If
End Sub

Function RevisarTesisEn(oDoc As Object) As String
	Dim v As Variant
	v = MotorPy("revisar_tesis_unfv", Array(oDoc))
	If MotorFallido(v) Then
		RevisarTesisEn = "Error: " & CStr(v)
	Else
		RevisarTesisEn = CStr(v)
	End If
End Function

Sub RevisarTesisUNFV
	If Not EsWriter() Then Exit Sub
	Dim sRes As String
	sRes = RevisarTesisEn(ThisComponent)
	MsgBox sRes, 64, "Revisor de Tesis UNFV (Gate)"
End Sub

REM ================= Tema claro u oscuro (con adaptacion de contraste en documentos abiertos) =================
Function TemaOscuroActivo() As Boolean
	TemaOscuroActivo = (NodoConfig("/org.openoffice.Office.UI/ColorScheme").CurrentColorScheme = "AQUARIUS")
End Function

Function CambiarTema(bOscuro As Boolean) As Boolean
	Dim oEsquema As Object, oApariencia As Object, oMisc As Object
	oEsquema = NodoConfig("/org.openoffice.Office.UI/ColorScheme")
	oApariencia = NodoConfig("/org.openoffice.Office.Common/Appearance")
	oMisc = NodoConfig("/org.openoffice.Office.Common/Misc")
	If bOscuro Then
		oEsquema.CurrentColorScheme = "AQUARIUS"
		oApariencia.ApplicationAppearance = 2
		oApariencia.UseOnlyWhiteDocBackground = False
		oMisc.SymbolStyle = "sifr_dark_svg"
	Else
		oEsquema.CurrentColorScheme = "COLOR_SCHEME_LIBREOFFICE_LIGHT"
		oApariencia.ApplicationAppearance = 1
		oApariencia.UseOnlyWhiteDocBackground = True
		oMisc.SymbolStyle = "sifr"
	End If
	oEsquema.commitChanges()
	oApariencia.commitChanges()
	oMisc.commitChanges()
	CambiarTema = Not MotorFallido(MotorPy("adaptar_estilos_abiertos_a_tema", Array(bOscuro)))
End Function

Sub AlternarTema
	Dim bOscuro As Boolean, bAdapto As Boolean
	bOscuro = Not TemaOscuroActivo()
	bAdapto = CambiarTema(bOscuro)
	If bAdapto Then
		MsgBox "Listo: tema " & IIf(bOscuro, "AQUARIUS", "claro") & " (estilos del documento adaptados al fondo)." & Chr(10) & _
			"Si alguna barra lateral sigue con el fondo anterior, reinicia LibreOffice.", 64, "Tema claro u oscuro"
	Else
		MsgBox "Listo: tema " & IIf(bOscuro, "AQUARIUS", "claro") & "." & Chr(10) & _
			"Pero no pude adaptar los colores de estilos de los documentos abiertos: revísalos antes de seguir escribiendo.", 48, "Tema claro u oscuro"
	End If
End Sub

REM ================= Plantillas =================
Function RutaPlantilla(sArchivo As String) As String
	Dim sUser As String
	sUser = CreateUnoService("com.sun.star.util.PathSubstitution").substituteVariables("$(user)", True)
	RutaPlantilla = ConvertToURL(ConvertFromURL(sUser) & "\template\" & sArchivo)
End Function

Sub NuevoDesdePlantilla(sArchivo As String, sTitulo As String)
	Dim sUrl As String
	sUrl = RutaPlantilla(sArchivo)
	If Not FileExists(sUrl) Then
		MsgBox "No encuentro la plantilla «" & sArchivo & "» en Mis plantillas.", 48, sTitulo
		Exit Sub
	End If
	Dim a(0) As New com.sun.star.beans.PropertyValue
	a(0).Name = "AsTemplate" : a(0).Value = True
	On Error GoTo NoAbrio
	StarDesktop.loadComponentFromURL(sUrl, "_blank", 0, a())
	Exit Sub
NoAbrio:
	MsgBox "No pude abrir la plantilla «" & sArchivo & "»: " & Error$, 16, sTitulo
End Sub

Sub NuevoTrabajoAPA
	NuevoDesdePlantilla("Trabajo académico APA 7.ott", "Nuevo trabajo APA 7")
End Sub

Sub NuevoManuscrito
	NuevoDesdePlantilla("Manuscrito literario.ott", "Nuevo manuscrito")
End Sub

Sub NuevoEscritoJudicial
	NuevoDesdePlantilla("Escrito judicial.ott", "Nuevo escrito judicial")
End Sub

REM ================= Raya y ayuda =================
Sub InsertarRayaEn(oDoc As Object)
	Dim oDisp As Object
	Dim a(0) As New com.sun.star.beans.PropertyValue
	oDisp = CreateUnoService("com.sun.star.frame.DispatchHelper")
	a(0).Name = "Symbols" : a(0).Value = "—"
	oDisp.executeDispatch(oDoc.getCurrentController().getFrame(), ".uno:InsertSymbol", "", 0, a())
End Sub

Sub InsertarRaya
	If Not EsWriter() Then Exit Sub
	InsertarRayaEn(ThisComponent)
End Sub

Function TextoAyudaEscritura() As String
	Dim n As String
	n = Chr(10)
	TextoAyudaEscritura = "ATAJOS DE ESCRITURA (también en el menú Escritura y Aquarius ▾)" & n & _
		"Ctrl+Alt+A        —  Paleta de comandos Aquarius (buscador fuzzy)" & n & _
		"Ctrl+Alt+Shift+F  —  Modo concentración (y lienzo continuo)" & n & _
		"Ctrl+Alt+Shift+S  —  Sprint con avance en vivo y meta diaria" & n & _
		"Ctrl+Alt+Shift+D  —  Normalizar diálogos y tipografía RAE (1 Ctrl+Z)" & n & _
		"Ctrl+Alt+Shift+A  —  Radiografía de prosa, ritmo, repeticiones e INFLESZ" & n & _
		"Ctrl+Alt+Shift+E  —  Insertar separador de escena (* * *)" & n & _
		"Ctrl+Alt+Shift+M  —  Exportar a Obsidian (fidelidad completa)" & n & _
		"Ctrl+Alt+Shift+O  —  Abrir nota de Obsidian (fidelidad completa)" & n & _
		"Ctrl+Alt+Shift+G  —  Sincronizar documento con Google Docs" & n & _
		"Ctrl+Alt+Shift+P  —  PDF limpio para imprimir (negro sobre blanco)" & n & _
		"Ctrl+Alt+Shift+T  —  Tema claro u oscuro (adapta colores)" & n & _
		"Ctrl+Alt+Shift+H  —  Esta ayuda" & n & _
		"Ctrl+Alt+-        —  Raya de diálogo (—)" & n & _
		"Menú Escritura > Elegir tipografía…  —  Fuente del cuerpo y los títulos" & n & _
		"Menú Escritura > Leer en voz alta / Columna centrada / Inmersivo — oído, ancho de lectura y foco total" & n & _
		"Ctrl+Alt+Shift+C  —  Contador flotante de palabras (píldora, en el menú Escritura)" & n & _
		"Menú Escritura > Cortar a descartes  —  Guarda la selección en descartes.md y la borra (Ctrl+Z la devuelve)"
End Function

Function TextoAyudaNativos() As String
	Dim n As String
	n = Chr(10)
	TextoAyudaNativos = "ATAJOS QUE YA TRAE TU LIBREOFFICE EN ESPAÑOL" & n & _
		"Ctrl+N / Ctrl+K / Ctrl+S  —  Negrita / cursiva / subrayado" & n & _
		"Ctrl+G  —  Guardar   |   Ctrl+B  —  Buscar" & n & _
		"F5  —  Navegador (esquema)   |   F3  —  Expandir autotexto legal" & n & _
		"Ctrl+F7  —  Sinónimos   |   Ctrl+F10  —  Marcas de formato" & n & _
		"Ctrl+Shift+J  —  Pantalla completa   |   Shift+Esc  —  Buscar comandos" & n & _
		"Ctrl+Alt+Shift+V  —  Pegar sin formato   |   Ctrl+M  —  Quitar formato directo"
End Function

Function TextoAyuda() As String
	' Texto completo en una pieza (pruebas); la ayuda visible se muestra en dos mensajes
	' para que no se corte en pantallas bajas o con escala alta.
	TextoAyuda = TextoAyudaEscritura() & Chr(10) & Chr(10) & TextoAyudaNativos()
End Function

Sub AyudaEscritura
	MsgBox TextoAyudaEscritura(), 64, "Ayuda de Escritura (Aquarius Powerhouse)"
	MsgBox TextoAyudaNativos(), 64, "Atajos nativos de LibreOffice en español"
End Sub
