@echo off
rem ============================================================================
rem  Langya Vision - real device USB joint debug
rem  USB cable = adb only (install app + grab logcat).
rem  Video stream = UDP over IP: phone and PC MUST see each other on a LAN.
rem    Option A: both on same WiFi / phone hotspot  -> use PC's WiFi IP
rem    Option B: phone USB tethering enabled        -> use PC's RNDIS IP
rem ============================================================================
setlocal enabledelayedexpansion
set "SDK=%LOCALAPPDATA%\Android\Sdk"
set "ADB=%SDK%\platform-tools\adb.exe"
set "ROOT=%~dp0.."
set "APK=%ROOT%\dist\langya-vision-0.8.4-release.apk"

if not exist "%ADB%" (
  echo [ERROR] adb not found: %ADB%
  pause ^& exit /b 1
)

echo.
echo [1/5] Checking adb device ...
for /f "delims=" %%s in ('"%ADB%" get-state 2^>nul') do set "ST=%%s"
if /i not "%ST%"=="device" (
  echo   NO DEVICE CONNECTED.
  echo   On phone: Settings - Developer options - USB debugging = ON.
  echo   Then reconnect USB and choose "File transfer / MTP".
  pause ^& exit /b 1
)
echo   Device: %ST%  OK

echo.
echo [2/5] PC IPv4 addresses - the phone must use one of these:
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /C:"IPv4"') do echo    %%a
echo   (If phone is on same WiFi, use the WiFi IP. If USB tethering on,
echo    use the RNDIS / Local Area Connection IP.)

echo.
echo [3/5] Installing APK 0.8.4 ...
"%ADB%" install -r -g "%APK%"
if errorlevel 1 (
  echo   Install failed - check USB connection and phone confirmation dialog.
  pause ^& exit /b 1
)

echo.
echo [4/5] Granting camera permission ...
"%ADB%" shell pm grant com.robomaster.control android.permission.CAMERA 2>nul
"%ADB%" shell pm grant com.robomaster.control android.permission.WRITE_EXTERNAL_STORAGE 2>nul

echo.
echo [5/5] Starting app and opening logcat window ...
"%ADB%" shell am start -n com.robomaster.control/.ui.MainActivity
start "Langya logcat" cmd /k ""%ADB%" logcat -s LangyaConsole:I"

echo.
echo ============================================================
echo  NEXT STEPS ON PC:
echo    Double-click "Langya GUI.bat" to start the ground station.
echo    Press 0 to show QR - pick the SAME IP the phone will use.
echo  ON PHONE:
echo    Settings - enter that PC IP, port 47000, resolution 1280x720.
echo    Tap "Start Stream". Watch the logcat window for:
echo      [图传] 推流中 -^> IP:47000
echo    On PC you should see: [video] first packet / live picture.
echo ============================================================
pause
