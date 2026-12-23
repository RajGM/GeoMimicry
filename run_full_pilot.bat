@echo off
cd /d "%~dp0"
node runner\run.mjs --requests build/pilot_wvs/requests/WVS_W7.jsonl --model gpt-4o-mini --concurrency 45 > full_pilot_output.txt 2>&1
type full_pilot_output.txt
echo.
echo Finished. You can close this window.
pause
