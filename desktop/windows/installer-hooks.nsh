; Runs before the installer copies files and before the uninstaller deletes them.
; The backend ends by itself shortly after the app, but until then its files are locked. The old files are removed,
; so that no Python module of an earlier version stays behind. Settings are in %APPDATA% and not touched.
!macro REMOVE_BACKEND
  ; Only in a folder that has the app: the user can choose any folder
  ${If} ${FileExists} "$INSTDIR\${MAINBINARYNAME}.exe"
    !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
    StrCpy $R0 0
    ${Do}
      RMDir /r "$INSTDIR\python"
      RMDir /r "$INSTDIR\backend"
      ${IfNot} ${FileExists} "$INSTDIR\python\*.*"
      ${AndIfNot} ${FileExists} "$INSTDIR\backend\*.*"
        ${ExitDo}
      ${EndIf}
      Sleep 500
      IntOp $R0 $R0 + 1
    ${LoopUntil} $R0 >= 20
    ClearErrors
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro REMOVE_BACKEND
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro REMOVE_BACKEND
!macroend
