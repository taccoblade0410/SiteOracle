Unicode True
Target amd64-unicode
ManifestDPIAware true
RequestExecutionLevel user
Name "SiteOracle"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\SiteOracle"
SetCompressor zlib
Page instfiles
Section
  SetOutPath "$INSTDIR"
  File /r "${PAYLOAD}\*"
  CreateShortcut "$SMPROGRAMS\SiteOracle.lnk" "$INSTDIR\runtime\pythonw.exe" "-m siteoracle"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
SectionEnd
Section "Uninstall"
  Delete "$SMPROGRAMS\SiteOracle.lnk"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\sample"
  Delete "$INSTDIR\README.md"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\SiteOracle.cmd"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
