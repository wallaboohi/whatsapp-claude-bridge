@echo off
rem uvr.cmd - runs uv with the real python path (no junction): fixes os error 448 over ssh. Usage: tools\uvr.cmd run -q --no-project python -I -X utf8 script.py
set UV_PYTHON=%USERPROFILE%\AppData\Roaming\uv\python\cpython-3.11.16-windows-x86_64-none\python.exe
uv %*
