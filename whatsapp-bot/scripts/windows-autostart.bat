@echo off
REM Starts the bot's saved PM2 process list. Registered as a logon task by DEPLOY.md, step W5.
REM (pm2 lives in %APPDATA%\npm when installed with "npm i -g pm2")
set PATH=%APPDATA%\npm;%PATH%
pm2 resurrect
