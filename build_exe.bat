@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在用 Nuitka 打包单文件无控制台程序...
python -m nuitka ^
  --standalone ^
  --onefile ^
  --enable-plugin=pyside6 ^
  --include-package=zoo_ai ^
  --include-package-data=zoo_ai ^
  --windows-console-mode=disable ^
  --assume-yes-for-downloads ^
  --output-dir=dist ^
  --output-filename=NightWatch.exe ^
  gui\zoo_app.py
echo.
echo 产物：dist\NightWatch.exe
pause
