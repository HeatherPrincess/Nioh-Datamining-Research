@echo off
rem Builds readlog.dll (x64) with the Visual Studio Build Tools.
call "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
cd /d "%~dp0"
cl /nologo /O2 /W4 /LD /MT readlog.c /Fe:readlog.dll /link /NOLOGO || exit /b 1
del /q *.obj *.exp *.lib 2>nul
echo built %~dp0readlog.dll
