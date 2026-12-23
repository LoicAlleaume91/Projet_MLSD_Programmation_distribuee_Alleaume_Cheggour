@echo off
setlocal
cd /d "%~dp0"
echo Verification des conteneurs :
docker compose ps
echo.
echo Verification du routage des invitations (404 JSON attendu pour un identifiant absent) :
for /f "tokens=2 delims==" %%P in ('findstr /b EVENT_ORGANIZER_PORT .env') do set "PORT=%%P"
if not defined PORT set "PORT=8080"
powershell -NoProfile -Command "try {$r=Invoke-WebRequest -UseBasicParsing -Uri 'http://localhost:%PORT%/api/registrations/invitations/999999' -Method POST -ContentType 'application/json' -Body '{"invitee_id":1}' -TimeoutSec 10; Write-Host $r.StatusCode $r.Content} catch { if($_.Exception.Response){Write-Host ('HTTP '+[int]$_.Exception.Response.StatusCode)}; Write-Host $_.Exception.Message }"
echo.
echo Journaux du microservice inscriptions :
docker compose logs --tail=70 registrations gateway
pause
