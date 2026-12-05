@echo off
rem cua-driver 的 Windows 包装器：把 `cua-driver` 这个名字映射到 cua_driver_win.py
rem 用法与 macOS 完全一致：  cua-driver call click --json "{\"pid\":123,...}"
rem 放到 PATH 里的任意目录（或 scripts\win 本身）即可。
setlocal
set "PY=python"
where python >nul 2>nul || set "PY=py -3"
%PY% "%~dp0cua_driver_win.py" %*
exit /b %ERRORLEVEL%
