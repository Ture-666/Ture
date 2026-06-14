@echo off
chcp 65001 >nul
echo ================================
echo   AI 视频剪辑工具 - 启动脚本
echo ================================
echo.

echo [1/2] 检查 Python 依赖...
cd /d "%~dp0python"
pip install -r requirements.txt -q
if %errorlevel% neq 0 (
    echo 依赖安装失败，请手动运行: pip install -r python\requirements.txt
    pause
    exit /b 1
)

echo [2/2] 启动 Python 后端服务...
start "AI视频剪辑后端" cmd /c "python server.py"

echo 后端服务已启动 (http://localhost:8765)
echo.
echo 启动前端开发服务器...
cd /d "%~dp0"
call npm run dev
pause
