@echo off
cd /d "%~dp0"
docker compose ps
docker compose logs --tail=100
pause
