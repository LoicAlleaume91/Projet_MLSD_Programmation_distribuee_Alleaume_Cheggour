@echo off
setlocal
cd /d "%~dp0"
set "EVENT_ORGANIZER_PORT=8080"
for /f "tokens=2 delims==" %%A in ('findstr /B "EVENT_ORGANIZER_PORT=" .env 2^>nul') do set "EVENT_ORGANIZER_PORT=%%A"
echo Verification de l'interface...
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $u='http://localhost:%EVENT_ORGANIZER_PORT%'; $h=(Invoke-WebRequest -UseBasicParsing ($u+'/')).Content; if($h -notmatch 'Mot de passe oubli'){throw 'Bouton absent'}; $r=Invoke-WebRequest -UseBasicParsing ($u+'/api/users/health'); if($r.StatusCode -ne 200){throw 'API inaccessible'}; Write-Host 'OK : bouton et API accessibles'"
pause
