@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist "frontend\dist\index.html" (
  echo Frontend build missing. Run npm ci and npm run build inside frontend.
  pause
  exit /b 1
)
if exist "runtime\python.exe" goto portable
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import fastapi,uvicorn,psutil,cv2,numpy,websockets" >nul 2>&1
if errorlevel 1 (
  if exist "wheelhouse" (
    ".venv\Scripts\python.exe" -m pip install --no-index --find-links wheelhouse -r requirements-lock.txt
  ) else (
    ".venv\Scripts\python.exe" -m pip install -r requirements-lock.txt
  )
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" launch.py %*
if errorlevel 1 goto failed
goto done
:portable
"runtime\python.exe" -X utf8 launch.py %*
if errorlevel 1 goto portable_failed
:done
popd
exit /b 0
:portable_failed
echo CARLAB could not start. Make sure you extracted the entire ZIP into a writable folder.
pause
popd
exit /b 1
:failed
echo CARLAB could not start. Check the messages above and confirm Python 3.12 is installed.
pause
popd
exit /b 1
