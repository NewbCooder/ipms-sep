@echo off
rem IPMS-SEP (test version): double-click to start. No admin rights needed.
rem The execution-policy bypass applies to this one script only; no system setting changes.
title IPMS-SEP
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0desktop\launch.ps1"
