@echo off
cd /d "%~dp0"
if not exist out\dev mkdir out\dev
out\iso-builder\python\python.exe dev\prepare.py || (pause & exit /b 1)
start "" /min cmd /c "out\iso-builder\python\python.exe dev\host.py >>out\dev\sync.log 2>>out\dev\errors.log"
