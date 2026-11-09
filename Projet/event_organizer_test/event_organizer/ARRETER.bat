@echo off
cd /d "%~dp0"
title Agenda Evenements - Arret
docker compose down
if errorlevel 1 (echo Echec de l'arret. Verifie Docker Desktop.) else (echo Services arretes. Les donnees PostgreSQL sont conservees.)
pause
