@echo off
cd /d "%~dp0"
if exist out\dev\running.lock type nul >out\dev\save
