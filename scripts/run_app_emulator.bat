@echo off
rem ============================================================================
rem  Langya Vision - Android app launcher (runs the APK on the local AVD)
rem  1) boot AVD "langya_ui" if not running
rem  2) wait for sys.boot_completed
rem  3) install newest dist\*.apk if the package is missing
rem  4) start MainActivity (the landscape console)
rem ============================================================================
setlocal enabledelayedexpansion
set "SDK=%LOCALAPPDATA%\Android\Sdk"
set "ADB=%SDK%\platform-tools\adb.exe"
set "EMU=%SDK%\emulator\emulator.exe"

if not exist "%ADB%" (
  echo [app] adb not found: %ADB%
  pause & exit /b 1
)

"%ADB%" devices | findstr /C:"emulator-5554" >nul
if errorlevel 1 (
  echo [app] booting AVD langya_ui ...
  start "" "%EMU%" -avd langya_ui -no-audio -no-snapshot -camera-back virtualscene -camera-front emulated -gpu auto
)

echo [app] waiting for adb device ...
"%ADB%" wait-for-device

:wait
set "BOOT="
for /f "delims=" %%s in ('"%ADB%" shell getprop sys.boot_completed 2^>nul') do set "BOOT=%%s"
if not "%BOOT%"=="1" (
  timeout /t 2 >nul
  goto wait
)

rem Always reinstall the newest APK so version bumps (0.8.1 -> 0.8.2) take effect.
set "APK=%~dp0..\dist\langya-vision-0.8.2-release.apk"
if not exist "%APK%" (
  set "APK="
  for %%f in ("%~dp0..\dist\*.apk") do set "APK=%%f"
)
if defined APK (
  echo [app] installing !APK!
  "%ADB%" install -r -g "!APK!"
) else (
  echo [app] no apk in dist\
)

echo [app] starting MainActivity ...
"%ADB%" shell am start -n com.robomaster.control/.ui.MainActivity
exit /b 0
