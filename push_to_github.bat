@echo off
cd /d "%~dp0"
echo Pushing Rased project to https://github.com/mgmal7027-cloud/mo.git ...
git push -u origin main
echo.
if %ERRORLEVEL% EQU 0 (
  echo Done! Now go to Render and deploy from your GitHub repo "mo".
) else (
  echo Push did not complete. Make sure you sign in when Git Credential Manager prompts.
)
pause
