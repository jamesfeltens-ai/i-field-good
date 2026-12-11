'#Language "WWB-COM"
'
' i_field_good_sweep.mcr  -  CST Studio Suite macro (i-field-good)
'
' Runs a sweep over one or two model parameters and exports, for every run:
'   - S-parameters as Touchstone           runs\r0000\sparams.s2p
'   - every solid as its own STL file       runs\r0000\geometry\<solid>.stl
'   - E- and/or H-field monitors as ASCII   runs\r0000\efield_f75_1.txt, hfield_...
' plus manifest.json describing the whole sweep. Format: docs/exchange-format.md
'
' The dataset folder is created next to the .cst file:  <project>_<dataset name>\
' Dialog settings are remembered in <project>_i-field-good.ini next to the .cst file.
'
' Resume: run the macro again with the same settings and dataset name; finished
'         runs are skipped.
' Stop:   create an empty file named STOP (or STOP.txt) in the dataset folder; the
'         macro stops after the current run.
'
Option Explicit

Const FORMAT_VERSION As Integer = 1
Const MACRO_VERSION As String = "0.1.4"

' ---- dialog settings as text (persisted in the .ini file) ----
Dim sPar1 As String, sStart1 As String, sStop1 As String, sPts1 As String
Dim sPar2 As String, sStart2 As String, sStop2 As String, sPts2 As String
Dim sSolver As String
Dim sExpE As String, sExpH As String, sFreqs As String
Dim sNx As String, sNy As String, sNz As String
Dim sUseSub As String
Dim sXmin As String, sXmax As String, sYmin As String
Dim sYmax As String, sZmin As String, sZmax As String
Dim sDataset As String, sTestOnly As String

' ---- lists for the dialog ----
Dim gParList1() As String
Dim gParList2() As String
Dim gSolverList(1) As String

' ---- parsed sweep ----
Dim gNAxes As Integer
Dim gAxisName(1) As String
Dim gAxisN(1) As Integer
Dim gVals0() As Double
Dim gVals1() As Double
Dim gOrig(1) As Double
Dim gNRuns As Long
Dim gRunI0() As Integer
Dim gRunI1() As Integer
Dim gRunStatus() As String

' ---- field export ----
Dim gNMon As Integer
Dim gMonQty() As String
Dim gMonName() As String
Dim gMonFreq() As Double
Dim gNx As Long, gNy As Long, gNz As Long
Dim gUseSub As Boolean
Dim gBox(5) As Double

' ---- paths and units ----
Dim gProjDir As String, gProjName As String, gOutDir As String
Dim gLenUnit As String, gFreqUnit As String

' ---- state of the current run (JSON fragments) ----
Dim rSpar As String, rGeom As String, rFields As String, rWarn As String


Sub Main
	Dim i As Long, nDone As Long, nFailed As Long, nRun As Long, stopped As Boolean

	gOutDir = ""
	If Not InitProject() Then Exit Sub
	If Not CollectParameters() Then Exit Sub
	LoadSettings
	Do
		If Not ShowDialog() Then Exit Sub
	Loop Until ValidateSettings()
	SaveSettings

	gOutDir = gProjDir & "\" & gProjName & "_" & SafeName(Trim(sDataset))
	If Not PrepareOutput() Then Exit Sub

	LogLine "i-field-good sweep macro " & MACRO_VERSION
	LogLine "project path (GetProjectPath): " & gProjDir & "\" & gProjName
	LogLine "units: length=" & gLenUnit & ", frequency=" & gFreqUnit
	LogLine "runs: " & gNRuns & ", field monitors: " & gNMon

	EnsureSolver
	EnsureMonitors
	SaveOriginalParams
	WriteManifest

	nRun = 0
	stopped = False
	For i = 0 To gNRuns - 1
		If Dir(gOutDir & "\STOP") <> "" Or Dir(gOutDir & "\STOP.txt") <> "" Then
			LogLine "STOP file found, stopping before " & RunId(i)
			stopped = True
			Exit For
		End If
		If gRunStatus(i) = "done" Then
			LogLine RunId(i) & ": already done, skipped"
		Else
			If RunOne(i) Then
				gRunStatus(i) = "done"
			Else
				gRunStatus(i) = "failed"
			End If
			WriteManifest
			nRun = nRun + 1
			If Val(sTestOnly) <> 0 Then Exit For
		End If
	Next

	RestoreOriginalParams

	nDone = 0
	nFailed = 0
	For i = 0 To gNRuns - 1
		If gRunStatus(i) = "done" Then nDone = nDone + 1
		If gRunStatus(i) = "failed" Then nFailed = nFailed + 1
	Next
	LogLine "finished: " & nRun & " run(s) this time; " & nDone & " done, " & nFailed & " failed, " & gNRuns & " total"
	MsgBox "Sweep export finished." & vbCrLf & vbCrLf & _
		"This time: " & nRun & " run(s)" & IIf(stopped, " (stopped by STOP file)", "") & vbCrLf & _
		"Done: " & nDone & " of " & gNRuns & vbCrLf & _
		"Failed: " & nFailed & vbCrLf & vbCrLf & _
		"Output: " & gOutDir & vbCrLf & _
		"Details: sweep.log in that folder", vbInformation, "i-field-good"
End Sub


' =====================================================================
'  Project, parameters, settings
' =====================================================================

Function InitProject() As Boolean
	Dim p As String, k As Long
	p = ""
	On Error Resume Next
	p = GetProjectPath("Project")
	On Error GoTo 0
	If p = "" Then
		MsgBox "Please save the project first.", vbExclamation, "i-field-good"
		Exit Function
	End If
	If Right(p, 1) = "\" Then p = Left(p, Len(p) - 1)
	If LCase(Right(p, 4)) = ".cst" Then p = Left(p, Len(p) - 4)
	k = InStrRev(p, "\")
	If k = 0 Then
		MsgBox "Unexpected project path: " & p, vbExclamation, "i-field-good"
		Exit Function
	End If
	gProjDir = Left(p, k - 1)
	gProjName = Mid(p, k + 1)
	gLenUnit = GetUnitText("Length")
	gFreqUnit = GetUnitText("Frequency")
	InitProject = True
End Function

Function GetUnitText(kind As String) As String
	Dim u As String
	u = ""
	On Error Resume Next
	If kind = "Length" Then
		u = Units.GetGeometryUnit
	Else
		u = Units.GetFrequencyUnit
	End If
	If Err.Number <> 0 Or u = "" Then
		Err.Clear
		u = Units.GetUnit(kind)
	End If
	Err.Clear
	On Error GoTo 0
	If u = "" Then u = "unknown"
	GetUnitText = u
End Function

Function CollectParameters() As Boolean
	Dim n As Long, i As Long, j As Long, cnt As Long, nm As String, dup As Boolean
	n = GetNumberOfParameters
	If n <= 0 Then
		MsgBox "The project has no parameters to sweep.", vbExclamation, "i-field-good"
		Exit Function
	End If
	ReDim gParList1(n)
	cnt = 0
	' Index base of GetParameterName is not documented consistently: try 0..n.
	On Error Resume Next
	For i = 0 To n
		nm = ""
		nm = GetParameterName(i)
		If Err.Number <> 0 Then
			Err.Clear
			nm = ""
		End If
		If nm <> "" Then
			dup = False
			For j = 0 To cnt - 1
				If gParList1(j) = nm Then dup = True
			Next
			If Not dup Then
				gParList1(cnt) = nm
				cnt = cnt + 1
			End If
		End If
	Next
	On Error GoTo 0
	If cnt = 0 Then
		MsgBox "Could not read the parameter names.", vbExclamation, "i-field-good"
		Exit Function
	End If
	ReDim Preserve gParList1(cnt - 1)
	ReDim gParList2(cnt)
	gParList2(0) = "(none)"
	For i = 0 To cnt - 1
		gParList2(i + 1) = gParList1(i)
	Next
	gSolverList(0) = "Time domain"
	gSolverList(1) = "Frequency domain"
	CollectParameters = True
End Function

Function IniPath() As String
	IniPath = gProjDir & "\" & gProjName & "_i-field-good.ini"
End Function

Sub LoadSettings
	Dim txt As String, lines() As String, i As Long, k As Long, key As String, v As String, st As String

	sPar1 = gParList1(0): sStart1 = "": sStop1 = "": sPts1 = "1"
	sPar2 = "": sStart2 = "": sStop2 = "": sPts2 = "1"
	st = ""
	On Error Resume Next
	st = GetSolverType
	On Error GoTo 0
	If InStr(LCase(st), "frequency") > 0 Then sSolver = "frequency_domain" Else sSolver = "time_domain"
	sExpE = "1": sExpH = "0": sFreqs = ""
	sNx = "60": sNy = "30": sNz = "120"
	sUseSub = "0"
	sXmin = "0": sXmax = "0": sYmin = "0": sYmax = "0": sZmin = "0": sZmax = "0"
	sDataset = "sweep": sTestOnly = "1"

	txt = ReadAll(IniPath())
	' settings saved before the rename (macro <= 0.1.3)
	If txt = "" Then txt = ReadAll(gProjDir & "\" & gProjName & "_blendwave.ini")
	If txt <> "" Then
		lines = Split(txt, vbLf)
		For i = 0 To UBound(lines)
			k = InStr(lines(i), "=")
			If k > 0 Then
				key = Trim(Left(lines(i), k - 1))
				v = Trim(Replace(Mid(lines(i), k + 1), vbCr, ""))
				Select Case key
					Case "par1": sPar1 = v
					Case "start1": sStart1 = v
					Case "stop1": sStop1 = v
					Case "points1": sPts1 = v
					Case "par2": sPar2 = v
					Case "start2": sStart2 = v
					Case "stop2": sStop2 = v
					Case "points2": sPts2 = v
					Case "solver": sSolver = v
					Case "export_e": sExpE = v
					Case "export_h": sExpH = v
					Case "frequencies": sFreqs = v
					Case "nx": sNx = v
					Case "ny": sNy = v
					Case "nz": sNz = v
					Case "use_box": sUseSub = v
					Case "xmin": sXmin = v
					Case "xmax": sXmax = v
					Case "ymin": sYmin = v
					Case "ymax": sYmax = v
					Case "zmin": sZmin = v
					Case "zmax": sZmax = v
					Case "dataset": sDataset = v
					Case "test_only": sTestOnly = v
				End Select
			End If
		Next
	End If

	' Fall back to the current parameter value as start/stop.
	If sStart1 = "" Then sStart1 = Num(CurrentValue(sPar1))
	If sStop1 = "" Then sStop1 = sStart1
	If sPar2 <> "" Then
		If sStart2 = "" Then sStart2 = Num(CurrentValue(sPar2))
		If sStop2 = "" Then sStop2 = sStart2
	End If
End Sub

Sub SaveSettings
	Dim s As String
	s = "; i-field-good sweep macro settings" & vbCrLf & _
		"par1=" & sPar1 & vbCrLf & "start1=" & sStart1 & vbCrLf & _
		"stop1=" & sStop1 & vbCrLf & "points1=" & sPts1 & vbCrLf & _
		"par2=" & sPar2 & vbCrLf & "start2=" & sStart2 & vbCrLf & _
		"stop2=" & sStop2 & vbCrLf & "points2=" & sPts2 & vbCrLf & _
		"solver=" & sSolver & vbCrLf & _
		"export_e=" & sExpE & vbCrLf & "export_h=" & sExpH & vbCrLf & _
		"frequencies=" & sFreqs & vbCrLf & _
		"nx=" & sNx & vbCrLf & "ny=" & sNy & vbCrLf & "nz=" & sNz & vbCrLf & _
		"use_box=" & sUseSub & vbCrLf & _
		"xmin=" & sXmin & vbCrLf & "xmax=" & sXmax & vbCrLf & _
		"ymin=" & sYmin & vbCrLf & "ymax=" & sYmax & vbCrLf & _
		"zmin=" & sZmin & vbCrLf & "zmax=" & sZmax & vbCrLf & _
		"dataset=" & sDataset & vbCrLf & "test_only=" & sTestOnly
	WriteText IniPath(), s
End Sub

Function CurrentValue(nm As String) As Double
	Dim v As Double
	v = 0
	On Error Resume Next
	v = RestoreDoubleParameter(nm)
	On Error GoTo 0
	CurrentValue = v
End Function

Function ListIndex(arr() As String, s As String, dflt As Integer) As Integer
	Dim i As Integer
	ListIndex = dflt
	For i = LBound(arr) To UBound(arr)
		If arr(i) = s Then
			ListIndex = i
			Exit Function
		End If
	Next
End Function


' =====================================================================
'  Dialog
' =====================================================================

Function ShowDialog() As Boolean
	Begin Dialog UserDialog 640,448,"i-field-good: CST sweep export"
		GroupBox 10,7,620,98,"Sweep parameters (values in project units)",.gbSweep
		Text 40,28,200,14,"Parameter",.tPar
		Text 250,28,90,14,"Start",.tStart
		Text 350,28,90,14,"Stop",.tStop
		Text 450,28,90,14,"Points",.tPts
		Text 20,49,20,14,"1",.tAx1
		DropListBox 40,45,200,120,gParList1(),.Par1
		TextBox 250,45,90,21,.Start1
		TextBox 350,45,90,21,.Stop1
		TextBox 450,45,90,21,.Pts1
		Text 20,77,20,14,"2",.tAx2
		DropListBox 40,73,200,120,gParList2(),.Par2
		TextBox 250,73,90,21,.Start2
		TextBox 350,73,90,21,.Stop2
		TextBox 450,73,90,21,.Pts2
		GroupBox 10,112,620,49,"Solver",.gbSolver
		DropListBox 40,129,200,60,gSolverList(),.Solver
		GroupBox 10,168,620,182,"Field export (frequencies and lengths in project units)",.gbField
		CheckBox 40,189,130,14,"E-field",.ExpE
		CheckBox 180,189,130,14,"H-field",.ExpH
		Text 40,213,200,14,"Frequencies (separate with ;)",.tFreq
		TextBox 250,210,290,21,.Freqs
		Text 40,241,200,14,"Grid points nx / ny / nz",.tGrid
		TextBox 250,238,90,21,.Nx
		TextBox 350,238,90,21,.Ny
		TextBox 450,238,90,21,.Nz
		CheckBox 40,269,400,14,"Export only a box (otherwise the whole domain)",.UseSub
		Text 40,294,200,14,"Box min x / y / z",.tMin
		TextBox 250,291,90,21,.Xmin
		TextBox 350,291,90,21,.Ymin
		TextBox 450,291,90,21,.Zmin
		Text 40,322,200,14,"Box max x / y / z",.tMax
		TextBox 250,319,90,21,.Xmax
		TextBox 350,319,90,21,.Ymax
		TextBox 450,319,90,21,.Zmax
		GroupBox 10,357,620,56,"Output (folder next to the .cst file)",.gbOut
		Text 40,378,200,14,"Dataset name",.tData
		TextBox 250,375,190,21,.Dataset
		CheckBox 460,378,160,14,"Test: one run only",.TestOnly
		OKButton 430,420,90,21
		CancelButton 530,420,90,21
	End Dialog
	Dim dlg As UserDialog

	dlg.Par1 = ListIndex(gParList1, sPar1, 0)
	dlg.Start1 = sStart1
	dlg.Stop1 = sStop1
	dlg.Pts1 = sPts1
	dlg.Par2 = ListIndex(gParList2, sPar2, 0)
	dlg.Start2 = sStart2
	dlg.Stop2 = sStop2
	dlg.Pts2 = sPts2
	If sSolver = "frequency_domain" Then dlg.Solver = 1 Else dlg.Solver = 0
	dlg.ExpE = CInt(Val(sExpE))
	dlg.ExpH = CInt(Val(sExpH))
	dlg.Freqs = sFreqs
	dlg.Nx = sNx
	dlg.Ny = sNy
	dlg.Nz = sNz
	dlg.UseSub = CInt(Val(sUseSub))
	dlg.Xmin = sXmin
	dlg.Ymin = sYmin
	dlg.Zmin = sZmin
	dlg.Xmax = sXmax
	dlg.Ymax = sYmax
	dlg.Zmax = sZmax
	dlg.Dataset = sDataset
	dlg.TestOnly = CInt(Val(sTestOnly))

	If Dialog(dlg) = 0 Then Exit Function

	sPar1 = gParList1(dlg.Par1)
	sStart1 = Trim(dlg.Start1)
	sStop1 = Trim(dlg.Stop1)
	sPts1 = Trim(dlg.Pts1)
	If dlg.Par2 = 0 Then sPar2 = "" Else sPar2 = gParList2(dlg.Par2)
	sStart2 = Trim(dlg.Start2)
	sStop2 = Trim(dlg.Stop2)
	sPts2 = Trim(dlg.Pts2)
	If dlg.Solver = 1 Then sSolver = "frequency_domain" Else sSolver = "time_domain"
	sExpE = CStr(dlg.ExpE)
	sExpH = CStr(dlg.ExpH)
	sFreqs = Trim(dlg.Freqs)
	sNx = Trim(dlg.Nx)
	sNy = Trim(dlg.Ny)
	sNz = Trim(dlg.Nz)
	sUseSub = CStr(dlg.UseSub)
	sXmin = Trim(dlg.Xmin)
	sYmin = Trim(dlg.Ymin)
	sZmin = Trim(dlg.Zmin)
	sXmax = Trim(dlg.Xmax)
	sYmax = Trim(dlg.Ymax)
	sZmax = Trim(dlg.Zmax)
	sDataset = Trim(dlg.Dataset)
	sTestOnly = CStr(dlg.TestOnly)
	ShowDialog = True
End Function

Function ValidateSettings() As Boolean
	Dim msg As String, parts() As String, i As Long, f As Double
	Dim freqs() As Double, nF As Integer, q As Integer

	msg = ""
	gNAxes = 1
	gAxisName(0) = sPar1
	gAxisN(0) = CInt(Val(sPts1))
	If gAxisN(0) < 1 Then msg = msg & "Parameter 1: points must be at least 1." & vbCrLf
	msg = msg & CheckRange("Parameter 1", sStart1, sStop1, gAxisN(0))
	If sPar2 <> "" Then
		gNAxes = 2
		gAxisName(1) = sPar2
		gAxisN(1) = CInt(Val(sPts2))
		If gAxisN(1) < 1 Then msg = msg & "Parameter 2: points must be at least 1." & vbCrLf
		msg = msg & CheckRange("Parameter 2", sStart2, sStop2, gAxisN(1))
		If sPar2 = sPar1 Then msg = msg & "Parameter 1 and 2 must be different." & vbCrLf
	End If

	gNMon = 0
	If Val(sExpE) <> 0 Or Val(sExpH) <> 0 Then
		parts = Split(sFreqs, ";")
		ReDim freqs(UBound(parts) + 1)
		nF = 0
		For i = 0 To UBound(parts)
			If Trim(parts(i)) <> "" Then
				f = ParseNum(parts(i))
				If f <= 0 Then
					msg = msg & "Not a valid frequency: '" & Trim(parts(i)) & "'" & vbCrLf
				Else
					freqs(nF) = f
					nF = nF + 1
				End If
			End If
		Next
		If nF = 0 Then msg = msg & "Enter at least one field monitor frequency." & vbCrLf
		gNx = CLng(Val(sNx))
		gNy = CLng(Val(sNy))
		gNz = CLng(Val(sNz))
		If gNx < 2 Or gNy < 2 Or gNz < 2 Then msg = msg & "Grid points must be at least 2 per axis." & vbCrLf
		gUseSub = (Val(sUseSub) <> 0)
		If gUseSub Then
			gBox(0) = ParseNum(sXmin): gBox(1) = ParseNum(sXmax)
			gBox(2) = ParseNum(sYmin): gBox(3) = ParseNum(sYmax)
			gBox(4) = ParseNum(sZmin): gBox(5) = ParseNum(sZmax)
			If gBox(0) >= gBox(1) Or gBox(2) >= gBox(3) Or gBox(4) >= gBox(5) Then
				msg = msg & "Box: each min must be smaller than its max." & vbCrLf
			End If
		End If
		If nF > 0 Then
			ReDim gMonQty(2 * nF - 1)
			ReDim gMonName(2 * nF - 1)
			ReDim gMonFreq(2 * nF - 1)
			For i = 0 To nF - 1
				For q = 0 To 1
					If (q = 0 And Val(sExpE) <> 0) Or (q = 1 And Val(sExpH) <> 0) Then
						gMonQty(gNMon) = IIf(q = 0, "E", "H")
						gMonFreq(gNMon) = freqs(i)
						gMonName(gNMon) = MonitorName(gMonQty(gNMon), freqs(i))
						gNMon = gNMon + 1
					End If
				Next
			Next
		End If
	End If

	If Trim(sDataset) = "" Then msg = msg & "Enter a dataset name." & vbCrLf

	If msg <> "" Then
		MsgBox msg, vbExclamation, "i-field-good: please check"
		Exit Function
	End If
	BuildRuns
	ValidateSettings = True
End Function

' Checks start / stop / points of one sweep axis; returns "" or error lines.
Function CheckRange(label As String, sA As String, sB As String, n As Integer) As String
	Dim m As String
	m = ""
	If Not IsNumText(sA) Then m = m & label & ": start is not a number." & vbCrLf
	If Not IsNumText(sB) Then m = m & label & ": stop is not a number." & vbCrLf
	If m = "" Then
		If n = 1 And ParseNum(sA) <> ParseNum(sB) Then m = m & label & ": with 1 point, start and stop must be equal." & vbCrLf
		If n > 1 And ParseNum(sA) = ParseNum(sB) Then m = m & label & ": start and stop are equal, so all " & n & " points would be the same. Change stop, or set points to 1." & vbCrLf
	End If
	CheckRange = m
End Function

' True if s is a plain number ("2.8", "2,8", "-1e-3"); Val() alone would turn "" or "abc" into 0.
Function IsNumText(s As String) As Boolean
	Dim t As String, i As Long, c As String, digits As Boolean
	t = Replace(Trim(s), ",", ".")
	If t = "" Then Exit Function
	digits = False
	For i = 1 To Len(t)
		c = Mid(t, i, 1)
		If c >= "0" And c <= "9" Then
			digits = True
		ElseIf InStr("+-.eE", c) = 0 Then
			Exit Function
		End If
	Next
	IsNumText = digits
End Function

Function MonitorName(q As String, f As Double) As String
	' CST's default naming, e.g. "e-field (f=75)"
	MonitorName = IIf(q = "E", "e-field", "h-field") & " (f=" & Num(f) & ")"
End Function

Sub BuildRuns
	Dim i0 As Integer, i1 As Integer, n1 As Integer, k As Long
	ReDim gVals0(gAxisN(0) - 1)
	FillLinear gVals0, ParseNum(sStart1), ParseNum(sStop1), gAxisN(0)
	n1 = 1
	If gNAxes = 2 Then
		n1 = gAxisN(1)
		ReDim gVals1(n1 - 1)
		FillLinear gVals1, ParseNum(sStart2), ParseNum(sStop2), n1
	End If
	gNRuns = CLng(gAxisN(0)) * n1
	ReDim gRunI0(gNRuns - 1)
	ReDim gRunI1(gNRuns - 1)
	ReDim gRunStatus(gNRuns - 1)
	k = 0
	For i0 = 0 To gAxisN(0) - 1
		For i1 = 0 To n1 - 1
			gRunI0(k) = i0
			gRunI1(k) = i1
			gRunStatus(k) = "pending"
			k = k + 1
		Next
	Next
End Sub

Sub FillLinear(arr() As Double, a As Double, b As Double, n As Integer)
	Dim i As Integer
	If n = 1 Then
		arr(0) = a
		Exit Sub
	End If
	For i = 0 To n - 1
		' round-trip through text to drop float noise like 3.0000000000000004
		arr(i) = Val(Num(a + (b - a) * i / (n - 1)))
	Next
End Sub


' =====================================================================
'  Output folder, resume
' =====================================================================

Function Signature() As String
	Dim s As String, i As Long
	s = "format_version=" & FORMAT_VERSION & vbLf
	s = s & "axis0=" & gAxisName(0) & ":" & ValuesList(gVals0) & vbLf
	If gNAxes = 2 Then s = s & "axis1=" & gAxisName(1) & ":" & ValuesList(gVals1) & vbLf
	s = s & "solver=" & sSolver & vbLf
	s = s & "monitors="
	For i = 0 To gNMon - 1
		s = s & gMonName(i) & ";"
	Next
	s = s & vbLf
	If gNMon > 0 Then
		s = s & "grid=" & gNx & "x" & gNy & "x" & gNz & vbLf
		If gUseSub Then
			s = s & "box=" & Num(gBox(0)) & "," & Num(gBox(1)) & "," & Num(gBox(2)) & "," & _
				Num(gBox(3)) & "," & Num(gBox(4)) & "," & Num(gBox(5)) & vbLf
		End If
	End If
	Signature = s
End Function

Function PrepareOutput() As Boolean
	Dim sig As String, i As Long, nDone As Long, msg As String, resuming As Boolean

	sig = Signature()
	resuming = (Dir(gOutDir & "\manifest.json") <> "")
	If resuming Then
		If NormText(ReadAll(gOutDir & "\sweep_signature.txt")) <> NormText(sig) Then
			MsgBox "The folder" & vbCrLf & gOutDir & vbCrLf & _
				"already holds a sweep with different settings." & vbCrLf & _
				"Choose another dataset name, or move that folder away.", vbExclamation, "i-field-good"
			Exit Function
		End If
		For i = 0 To gNRuns - 1
			If InStr(ReadAll(RunDir(i) & "\run.json"), """status"": ""done""") > 0 Then gRunStatus(i) = "done"
		Next
	End If

	nDone = 0
	For i = 0 To gNRuns - 1
		If gRunStatus(i) = "done" Then nDone = nDone + 1
	Next
	msg = "Runs in sweep: " & gNRuns & vbCrLf
	If resuming Then msg = msg & "Already done: " & nDone & " (will be skipped)" & vbCrLf
	If Val(sTestOnly) <> 0 Then msg = msg & "Test mode: only one run this time." & vbCrLf
	msg = msg & "Field monitors: " & gNMon & vbCrLf & _
		"Units: " & gLenUnit & ", " & gFreqUnit & vbCrLf & vbCrLf & _
		"Output folder:" & vbCrLf & gOutDir & vbCrLf & vbCrLf & "Start?"
	If MsgBox(msg, vbOKCancel + vbQuestion, "i-field-good") <> vbOK Then Exit Function

	EnsureDir gOutDir
	EnsureDir gOutDir & "\runs"
	If Not resuming Then WriteText gOutDir & "\sweep_signature.txt", sig
	PrepareOutput = True
End Function

Function RunId(k As Long) As String
	RunId = "r" & Format(k, "0000")
End Function

Function RunDir(k As Long) As String
	RunDir = gOutDir & "\runs\" & RunId(k)
End Function


' =====================================================================
'  Project setup: solver, monitors, parameters
' =====================================================================

Sub EnsureSolver
	Dim want As String, cur As String
	If sSolver = "frequency_domain" Then want = "HF Frequency Domain" Else want = "HF Time Domain"
	cur = ""
	On Error Resume Next
	cur = GetSolverType
	On Error GoTo 0
	If LCase(cur) <> LCase(want) Then
		LogLine "changing solver type from '" & cur & "' to '" & want & "'"
		AddToHistory "change solver type", "ChangeSolverType """ & want & """"
	End If
End Sub

Sub EnsureMonitors
	Dim m As Integer, cmd As String
	For m = 0 To gNMon - 1
		If TreeItemExists("Monitors\" & gMonName(m)) Then
			LogLine "monitor exists: " & gMonName(m)
		Else
			LogLine "creating monitor: " & gMonName(m)
			cmd = "With Monitor" & vbCrLf & _
				"     .Reset" & vbCrLf & _
				"     .Name """ & gMonName(m) & """" & vbCrLf & _
				"     .Dimension ""Volume""" & vbCrLf & _
				"     .Domain ""Frequency""" & vbCrLf & _
				"     .FieldType """ & IIf(gMonQty(m) = "E", "Efield", "Hfield") & """" & vbCrLf & _
				"     .MonitorValue """ & Num(gMonFreq(m)) & """" & vbCrLf & _
				"     .Create" & vbCrLf & _
				"End With"
			AddToHistory "define monitor: " & gMonName(m), cmd
		End If
	Next
End Sub

Function TreeItemExists(path As String) As Boolean
	Dim ok As Boolean
	ok = False
	On Error Resume Next
	ok = SelectTreeItem(path)
	If Err.Number <> 0 Then
		Err.Clear
		ok = False
	End If
	On Error GoTo 0
	TreeItemExists = ok
End Function

Sub SaveOriginalParams
	Dim a As Integer
	For a = 0 To gNAxes - 1
		gOrig(a) = CurrentValue(gAxisName(a))
	Next
End Sub

Sub RestoreOriginalParams
	Dim a As Integer
	On Error Resume Next
	For a = 0 To gNAxes - 1
		StoreDoubleParameter gAxisName(a), gOrig(a)
	Next
	RebuildOnParametricChange False, False
	If Err.Number <> 0 Then LogLine "WARNING could not restore parameters: " & Err.Description
	Err.Clear
	On Error GoTo 0
	LogLine "parameters restored to their original values"
End Sub


' =====================================================================
'  One run
' =====================================================================

Function RunOne(k As Long) As Boolean
	Dim d As String, started As String, t0 As Date, ok As Boolean

	d = RunDir(k)
	EnsureDir d
	rSpar = "": rGeom = "": rFields = "": rWarn = ""
	started = IsoNow()
	t0 = Now
	LogLine RunId(k) & ": " & ValuesText(k)
	WriteRunJson k, "running", started, "", -1

	ok = SetParamsAndRebuild(k)
	If ok Then ok = RunSolver()
	If ok Then ok = ExportSparams(d)
	If ok Then
		If Not ExportGeometry(d) Then ok = False
		If gNMon > 0 Then
			If Not ExportFields(d) Then ok = False
		End If
	End If

	WriteRunJson k, IIf(ok, "done", "failed"), started, IsoNow(), DateDiff("s", t0, Now)
	LogLine RunId(k) & ": " & IIf(ok, "done", "FAILED") & " after " & DateDiff("s", t0, Now) & " s"
	RunOne = ok
End Function

Function SetParamsAndRebuild(k As Long) As Boolean
	On Error Resume Next
	StoreDoubleParameter gAxisName(0), gVals0(gRunI0(k))
	If gNAxes = 2 Then StoreDoubleParameter gAxisName(1), gVals1(gRunI1(k))
	RebuildOnParametricChange False, False
	If Err.Number <> 0 Then
		AddWarn "parameter change / rebuild failed: " & Err.Description
		Err.Clear
		On Error GoTo 0
		Exit Function
	End If
	On Error GoTo 0
	SetParamsAndRebuild = True
End Function

Function RunSolver() As Boolean
	LogLine "  solver start (" & sSolver & ")"
	On Error Resume Next
	If sSolver = "frequency_domain" Then
		FDSolver.Start
	Else
		Solver.Start
	End If
	If Err.Number <> 0 Then
		AddWarn "solver failed: " & Err.Description
		Err.Clear
		On Error GoTo 0
		Exit Function
	End If
	On Error GoTo 0
	LogLine "  solver finished"
	RunSolver = True
End Function

Function ExportSparams(d As String) As Boolean
	Dim f As String, e As String
	e = ""
	On Error Resume Next
	With TOUCHSTONE
		.Reset
		.FileName d & "\sparams"
		.Impedance 50
		.FrequencyRange "Full"
		.Renormalize False
		.UseARResults False
		.SetNSamples 1001
		.Write
	End With
	If Err.Number <> 0 Then e = Err.Description
	Err.Clear
	On Error GoTo 0
	f = Dir(d & "\sparams*")
	If f = "" Then
		AddWarn "no Touchstone file written" & IIf(e <> "", ": " & e, "")
		Exit Function
	End If
	If e <> "" Then AddWarn "Touchstone export reported: " & e
	rSpar = f
	LogLine "  S-parameters: " & f
	ExportSparams = True
End Function

Function ExportGeometry(d As String) As Boolean
	Dim n As Long, i As Long, nm As String, mat As String, fn As String, ok As Boolean, e As String

	EnsureDir d & "\geometry"
	n = -1
	On Error Resume Next
	n = Solid.GetNumberOfShapes
	If Err.Number <> 0 Then
		AddWarn "cannot list solids: " & Err.Description
		Err.Clear
		On Error GoTo 0
		Exit Function
	End If
	ok = True
	For i = 0 To n - 1
		nm = Solid.GetNameOfShapeFromIndex(i)
		If Err.Number <> 0 Then
			AddWarn "cannot read solid #" & i & ": " & Err.Description
			Err.Clear
			ok = False
		Else
			mat = ""
			mat = Solid.GetMaterialNameForShape(nm)
			Err.Clear
			fn = SafeName(nm) & ".stl"
			e = ExportStl(nm, d & "\geometry\" & fn)
			If Dir(d & "\geometry\" & fn) = "" Then
				AddWarn "STL export failed for " & nm & IIf(e <> "", ": " & e, "")
				ok = False
			Else
				rGeom = rGeom & IIf(rGeom = "", "", "," & vbCrLf) & "      {""solid"": " & JsonStr(nm) & _
					", ""material"": " & JsonStr(mat) & ", ""file"": " & JsonStr("geometry/" & fn) & "}"
			End If
		End If
	Next
	On Error GoTo 0
	If n = 0 Then
		AddWarn "model has no solids"
		ok = False
	End If
	LogLine "  geometry: " & n & " solid(s)"
	ExportGeometry = ok
End Function

Function ExportFields(d As String) As Boolean
	Dim m As Integer, folder As String, items() As String, j As Long, it As String
	Dim leaf As String, exc As String, fn As String, ok As Boolean, e As String, a As Long, b As Long

	ok = True
	For m = 0 To gNMon - 1
		If gMonQty(m) = "E" Then folder = "2D/3D Results\E-Field" Else folder = "2D/3D Results\H-Field"
		items = Split(FindResultItems(folder, gMonName(m)), vbLf)
		If UBound(items) < 1 Then
			AddWarn "no results found for monitor " & gMonName(m) & " under " & folder
			ok = False
		End If
		For j = 0 To UBound(items)
			it = items(j)
			If it <> "" Then
				leaf = Mid(it, InStrRev(it, "\") + 1)
				' excitation from the trailing "[...]", e.g. "e-field (f=75) [1]" -> "1"
				exc = "0"
				a = InStrRev(leaf, "[")
				b = InStrRev(leaf, "]")
				If a > 0 And b > a Then exc = Mid(leaf, a + 1, b - a - 1)
				fn = LCase(gMonQty(m)) & "field_f" & SafeName(Num(gMonFreq(m))) & "_" & SafeName(exc) & ".txt"

				e = ""
				On Error Resume Next
				SelectTreeItem it
				With ASCIIExport
					.Reset
					.FileName d & "\" & fn
					.Mode "FixedNumber"
					.StepX gNx
					.StepY gNy
					.StepZ gNz
					If gUseSub Then
						.UseSubvolume True
						.SetSubvolume gBox(0), gBox(1), gBox(2), gBox(3), gBox(4), gBox(5)
					End If
					.Execute
				End With
				If Err.Number <> 0 Then e = Err.Description
				Err.Clear
				On Error GoTo 0

				If Dir(d & "\" & fn) = "" Then
					AddWarn "field export failed for " & it & IIf(e <> "", ": " & e, "")
					ok = False
				Else
					rFields = rFields & IIf(rFields = "", "", "," & vbCrLf) & "      {""quantity"": " & JsonStr(gMonQty(m)) & _
						", ""monitor"": " & JsonStr(gMonName(m)) & ", ""frequency"": " & Num(gMonFreq(m)) & _
						", ""excitation"": " & JsonStr(exc) & ", ""tree_item"": " & JsonStr(it) & _
						", ""file"": " & JsonStr(fn) & "}"
					LogLine "  field: " & it & " -> " & fn
				End If
			End If
		Next
	Next
	ExportFields = ok
End Function

' Exports one solid ("component:solid", component may contain "/") as STL.
' CST wants component and solid name separately (confirmed with CST 2026:
' .Name "comp:solid" gives "Invalid shape name"). Fallback: select the solid in
' the navigation tree and export the selection. Returns the last error text.
Function ExportStl(fullName As String, target As String) As String
	Dim k As Long, comp As String, sol As String, e As String
	k = InStrRev(fullName, ":")
	If k > 0 Then
		comp = Left(fullName, k - 1)
		sol = Mid(fullName, k + 1)
	Else
		comp = ""
		sol = fullName
	End If
	e = ""
	On Error Resume Next
	With STL
		.Reset
		.FileName target
		.Component comp
		.Name sol
		.ScaleToUnit True
		.Write
	End With
	If Err.Number <> 0 Then e = Err.Description
	Err.Clear
	If Dir(target) = "" Then
		LogLine "  STL via component/name failed (" & e & "), trying tree selection"
		SelectTreeItem "Components\" & Replace(comp, "/", "\") & "\" & sol
		With STL
			.Reset
			.FileName target
			.ScaleToUnit True   ' confirmed CST 2026: STL is then written in metres
			.Write
		End With
		If Err.Number <> 0 Then e = e & " / " & Err.Description
		Err.Clear
	End If
	On Error GoTo 0
	ExportStl = e
End Function

' Returns the result-tree items of one monitor (one per excitation), separated by vbLf.
Function FindResultItems(folder As String, mon As String) As String
	Dim it As String, leaf As String, res As String, cand As Variant
	res = ""
	it = ""
	On Error Resume Next
	it = Resulttree.GetFirstChildName(folder)
	If Err.Number <> 0 Then
		Err.Clear
		it = ""
	End If
	Do While it <> ""
		leaf = Mid(it, InStrRev(it, "\") + 1)
		If leaf = mon Or Left(leaf, Len(mon) + 2) = mon & " [" Then res = res & it & vbLf
		it = Resulttree.GetNextItemName(it)
		If Err.Number <> 0 Then
			Err.Clear
			it = ""
		End If
	Loop
	On Error GoTo 0
	If res = "" Then
		' fallback: try the usual names directly
		For Each cand In Array(folder & "\" & mon & " [1]", folder & "\" & mon & " [2]", folder & "\" & mon)
			If TreeItemExists(CStr(cand)) Then res = res & CStr(cand) & vbLf
		Next
	End If
	FindResultItems = res
End Function

Sub AddWarn(s As String)
	rWarn = rWarn & IIf(rWarn = "", "", ", ") & JsonStr(s)
	LogLine "  WARNING " & s
End Sub


' =====================================================================
'  JSON output
' =====================================================================

Sub WriteRunJson(k As Long, status As String, started As String, finished As String, dur As Long)
	Dim s As String
	s = "{" & vbCrLf & _
		"  ""id"": " & JsonStr(RunId(k)) & "," & vbCrLf & _
		"  ""index"": " & IndexJson(k) & "," & vbCrLf & _
		"  ""values"": " & ValuesJson(k) & "," & vbCrLf & _
		"  ""status"": " & JsonStr(status) & "," & vbCrLf & _
		"  ""started"": " & JsonStr(started) & "," & vbCrLf & _
		"  ""finished"": " & IIf(finished = "", "null", JsonStr(finished)) & "," & vbCrLf & _
		"  ""duration_s"": " & IIf(dur < 0, "null", CStr(dur)) & "," & vbCrLf & _
		"  ""files"": {" & vbCrLf & _
		"    ""sparams"": " & IIf(rSpar = "", "null", JsonStr(rSpar)) & "," & vbCrLf & _
		"    ""geometry"": [" & IIf(rGeom = "", "", vbCrLf & rGeom & vbCrLf & "    ") & "]," & vbCrLf & _
		"    ""fields"": [" & IIf(rFields = "", "", vbCrLf & rFields & vbCrLf & "    ") & "]" & vbCrLf & _
		"  }," & vbCrLf & _
		"  ""warnings"": [" & rWarn & "]" & vbCrLf & _
		"}"
	WriteText RunDir(k) & "\run.json", s
End Sub

Sub WriteManifest
	Dim s As String, i As Long
	s = "{" & vbCrLf & _
		"  ""format"": ""i-field-good-sweep""," & vbCrLf & _
		"  ""format_version"": " & FORMAT_VERSION & "," & vbCrLf & _
		"  ""macro_version"": " & JsonStr(MACRO_VERSION) & "," & vbCrLf & _
		"  ""updated"": " & JsonStr(IsoNow()) & "," & vbCrLf & _
		"  ""project"": " & JsonStr(gProjName & ".cst") & "," & vbCrLf & _
		"  ""units"": {""length"": " & JsonStr(gLenUnit) & ", ""frequency"": " & JsonStr(gFreqUnit) & ", ""stl_length"": ""m""}," & vbCrLf & _
		"  ""solver"": " & JsonStr(sSolver) & "," & vbCrLf & _
		"  ""parameters"": [" & vbCrLf & _
		"    {""name"": " & JsonStr(gAxisName(0)) & ", ""values"": [" & ValuesList(gVals0) & "]}"
	If gNAxes = 2 Then
		s = s & "," & vbCrLf & "    {""name"": " & JsonStr(gAxisName(1)) & ", ""values"": [" & ValuesList(gVals1) & "]}"
	End If
	s = s & vbCrLf & "  ]," & vbCrLf & "  ""field_monitors"": ["
	For i = 0 To gNMon - 1
		s = s & IIf(i = 0, "", ",") & vbCrLf & "    {""quantity"": " & JsonStr(gMonQty(i)) & _
			", ""name"": " & JsonStr(gMonName(i)) & ", ""frequency"": " & Num(gMonFreq(i)) & "}"
	Next
	s = s & IIf(gNMon > 0, vbCrLf & "  ", "") & "]," & vbCrLf
	If gNMon > 0 Then
		s = s & "  ""field_grid"": {""mode"": ""fixed_number"", ""nx"": " & gNx & ", ""ny"": " & gNy & ", ""nz"": " & gNz & _
			", ""box"": "
		If gUseSub Then
			s = s & "[" & Num(gBox(0)) & ", " & Num(gBox(1)) & ", " & Num(gBox(2)) & ", " & _
				Num(gBox(3)) & ", " & Num(gBox(4)) & ", " & Num(gBox(5)) & "]"
		Else
			s = s & "null"
		End If
		s = s & "}," & vbCrLf
	Else
		s = s & "  ""field_grid"": null," & vbCrLf
	End If
	s = s & "  ""runs"": ["
	For i = 0 To gNRuns - 1
		s = s & IIf(i = 0, "", ",") & vbCrLf & "    {""id"": " & JsonStr(RunId(i)) & ", ""index"": " & IndexJson(i) & _
			", ""values"": " & ValuesJson(i) & ", ""status"": " & JsonStr(gRunStatus(i)) & "}"
	Next
	s = s & vbCrLf & "  ]" & vbCrLf & "}"
	WriteText gOutDir & "\manifest.json", s
End Sub

Function IndexJson(k As Long) As String
	If gNAxes = 2 Then
		IndexJson = "[" & gRunI0(k) & ", " & gRunI1(k) & "]"
	Else
		IndexJson = "[" & gRunI0(k) & "]"
	End If
End Function

Function ValuesJson(k As Long) As String
	Dim s As String
	s = "{" & JsonStr(gAxisName(0)) & ": " & Num(gVals0(gRunI0(k)))
	If gNAxes = 2 Then s = s & ", " & JsonStr(gAxisName(1)) & ": " & Num(gVals1(gRunI1(k)))
	ValuesJson = s & "}"
End Function

Function ValuesText(k As Long) As String
	Dim s As String
	s = gAxisName(0) & "=" & Num(gVals0(gRunI0(k)))
	If gNAxes = 2 Then s = s & ", " & gAxisName(1) & "=" & Num(gVals1(gRunI1(k)))
	ValuesText = s
End Function

Function ValuesList(arr() As Double) As String
	Dim i As Long, s As String
	s = ""
	For i = LBound(arr) To UBound(arr)
		s = s & IIf(i = LBound(arr), "", ", ") & Num(arr(i))
	Next
	ValuesList = s
End Function


' =====================================================================
'  Small helpers
' =====================================================================

' Number -> text with "." as decimal separator, whatever the Windows locale.
Function Num(x As Double) As String
	Num = Trim(Str(x))
End Function

' Text -> number; accepts "2.8" and "2,8" whatever the Windows locale.
Function ParseNum(s As String) As Double
	ParseNum = Val(Replace(Trim(s), ",", "."))
End Function

Function JsonStr(s As String) As String
	Dim t As String
	t = Replace(s, "\", "\\")
	t = Replace(t, """", "\""")
	t = Replace(t, vbCr, "\r")
	t = Replace(t, vbLf, "\n")
	t = Replace(t, vbTab, "\t")
	JsonStr = """" & t & """"
End Function

Function SafeName(s As String) As String
	Dim i As Long, c As String, r As String
	r = ""
	For i = 1 To Len(s)
		c = Mid(s, i, 1)
		If (c >= "a" And c <= "z") Or (c >= "A" And c <= "Z") Or (c >= "0" And c <= "9") Or c = "." Or c = "-" Then
			r = r & c
		Else
			r = r & "_"
		End If
	Next
	SafeName = r
End Function

Function IsoNow() As String
	Dim t As Date
	t = Now
	IsoNow = Year(t) & "-" & Right("0" & Month(t), 2) & "-" & Right("0" & Day(t), 2) & "T" & _
		Right("0" & Hour(t), 2) & ":" & Right("0" & Minute(t), 2) & ":" & Right("0" & Second(t), 2)
End Function

Function NormText(s As String) As String
	NormText = Replace(Replace(s, vbCr, ""), vbLf, "")
End Function

Sub EnsureDir(p As String)
	If Dir(p, vbDirectory) = "" Then MkDir p
End Sub

Function ReadAll(p As String) As String
	Dim f As Integer, s As String, ln As String
	s = ""
	If Dir(p) = "" Then
		ReadAll = ""
		Exit Function
	End If
	f = FreeFile
	Open p For Input As #f
	While Not EOF(f)
		Line Input #f, ln
		s = s & ln & vbLf
	Wend
	Close #f
	ReadAll = s
End Function

Sub WriteText(p As String, s As String)
	Dim f As Integer
	f = FreeFile
	Open p For Output As #f
	Print #f, s
	Close #f
End Sub

Sub LogLine(s As String)
	Dim f As Integer
	If gOutDir = "" Then Exit Sub
	If Dir(gOutDir, vbDirectory) = "" Then Exit Sub
	f = FreeFile
	Open gOutDir & "\sweep.log" For Append As #f
	Print #f, IsoNow() & "  " & s
	Close #f
	On Error Resume Next
	ReportInformationToWindow "i-field-good: " & s
	Err.Clear
	On Error GoTo 0
End Sub
