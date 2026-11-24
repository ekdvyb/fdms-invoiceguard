@echo off
rem Builds FDMS InvoiceGuard for Windows. Run from anywhere. Needs Python 3.10+ (64-bit) on PATH.
rem Optional: Inno Setup 6 (iscc.exe on PATH) to also produce a one-file installer.
setlocal
cd /d "%~dp0\..\.."
echo [1/3] Installing build requirements...
python -m pip install --upgrade pip pyinstaller pyodbc xlsxwriter requests || goto :err
echo [2/3] Building application...
rmdir /s /q build 2>nul & rmdir /s /q dist\FDMS_InvoiceGuard 2>nul
python -m PyInstaller packaging\windows\FDMS_InvoiceGuard.spec --noconfirm || goto :err
echo [3/3] Building installer (optional)...
where iscc >nul 2>nul && iscc packaging\windows\installer.iss || echo     Inno Setup not found - skipping installer. The app is in dist\FDMS_InvoiceGuard\
echo.
echo Done.  dist\FDMS_InvoiceGuard\FDMS_InvoiceGuard.exe   and   dist\FDMS_InvoiceGuard_Setup_4.2.2.exe
pause & exit /b 0
:err
echo BUILD FAILED & pause & exit /b 1
