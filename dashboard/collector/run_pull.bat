@echo off
rem Optional: schedule this with Windows Task Scheduler for off-hours pulls (the dashboard button does the same on demand)
cd /d "%~dp0"
python collector.py %*
