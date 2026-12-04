@echo off
rem Choose the shared folder (e.g. a Teams folder synced with OneDrive) with the Excel files.
title IPMS-SEP - shared Excel folder
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0desktop\launch.ps1" -SetSharedFolder
