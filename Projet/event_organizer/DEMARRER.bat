@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
title Event Organizer - Demarrage
where docker >nul 2>nul || goto no_docker
docker info >nul 2>nul || goto docker_stopped
REM Arreter uniquement les conteneurs de CE projet. Ne jamais supprimer les volumes.
echo Arret de l'ancienne version Event Organizer (donnees conservees)...
docker compose down --remove-orphans
if errorlevel 1 goto failure
REM Demander a Windows de choisir un port TCP disponible automatiquement.
REM La reservation est relachee immediatement : Docker peut rarement rencontrer une course.
set "EVENT_ORGANIZER_PORT="
for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "$listener=[System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback,0); try { $listener.Start(); $listener.LocalEndpoint.Port } finally { $listener.Stop() }"`) do set "EVENT_ORGANIZER_PORT=%%P"
if not defined EVENT_ORGANIZER_PORT goto ports_busy
>.env echo EVENT_ORGANIZER_PORT=!EVENT_ORGANIZER_PORT!
echo Reconstruction et demarrage sur http://localhost:!EVENT_ORGANIZER_PORT!
docker compose config >nul
if errorlevel 1 goto failure
docker compose up --build -d
if errorlevel 1 goto failure
echo Attente de l'interface ET de l'API (maximum 180 secondes)...
for /L %%I in (1,1,60) do (
  powershell -NoProfile -Command "try { $u='http://localhost:!EVENT_ORGANIZER_PORT!'; $a=Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 ($u+'/api/users/health'); $b=Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 ($u+'/'); $r=Invoke-RestMethod -TimeoutSec 3 ($u+'/api/registrations/health'); if($a.StatusCode -eq 200 -and $r.status -eq 'ok' -and $b.Content -match 'Supprimer definitivement mon compte|Supprimer mon compte'){exit 0}; exit 1 } catch { exit 1 }" >nul 2>nul
  if !errorlevel! EQU 0 goto ready
  timeout /t 3 /nobreak >nul
)
goto failure
:ready
echo APPLICATION PRETE - Utilisateurs et Inscriptions operationnels : http://localhost:!EVENT_ORGANIZER_PORT!/
start "" "http://localhost:!EVENT_ORGANIZER_PORT!/?version=6"
pause
exit /b 0
:no_docker
echo ERREUR : Docker introuvable.
goto failure
:docker_stopped
echo ERREUR : demarrez Docker Desktop.
goto failure
:ports_busy
echo ERREUR : Windows n'a pas pu attribuer un port libre. Consultez DIAGNOSTIC.bat.
goto failure
:failure
echo.
echo ECHEC - etat des conteneurs :
docker compose ps
echo.
echo JOURNAUX DES ERREURS :
docker compose logs --tail=100
pause
exit /b 1
