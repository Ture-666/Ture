@echo off
chcp 65001 >nul
echo ================================
echo   桌面应用构建脚本
echo ================================
echo.

echo [1/3] 安装前端依赖...
call npm install

echo [2/3] 安装 Python 依赖...
cd /d "%~dp0python"
pip install -r requirements.txt -q

echo [3/3] 构建完成！
echo.
echo 运行方式:
echo   开发模式: 双击 start.bat
echo   桌面模式: npm run electron:dev
echo.
pause
