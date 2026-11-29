Unicode True
Name "SiteOracle"
OutFile "SiteOracle-Windows-x64.exe"
InstallDir "$LOCALAPPDATA\SiteOracle"
RequestExecutionLevel user
Section
  SetOutPath "$INSTDIR"
  File /r "..\..\dist\SiteOracle\*"
  CreateShortcut "$SMPROGRAMS\SiteOracle.lnk" "$INSTDIR\SiteOracle.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
SectionEnd
Section "Uninstall"
  Delete "$SMPROGRAMS\SiteOracle.lnk"
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\SiteOracle.exe"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
