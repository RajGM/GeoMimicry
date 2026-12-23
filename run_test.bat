@echo off
cd /d "%~dp0"
if not exist .env if exist .env.example ren .env.example .env
where node >nul 2>&1 || (echo Node.js is not installed or not on PATH. > test_run_output.txt & type test_run_output.txt & pause & exit /b 1)
node runner\run.mjs --requests build/pilot_wvs/requests/WVS_W7.jsonl --model gpt-4o-mini --concurrency 45 --limit 200 > test_run_output.txt 2>&1
type test_run_output.txt
echo.
echo Finished. You can close this window.
pause
