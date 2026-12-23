@echo off
cd /d "%~dp0"
title Agenda Evenements - Journaux
docker compose logs --tail=100
pause
