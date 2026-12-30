@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "rc=1"
set "nopause="
if /i "%~1"=="--no-pause" set "nopause=1"
echo DeepTelecom Studio - rebuild local UI
echo Close Studio and its MCP clients before rebuilding. Experiments are preserved.
pushd "%~dp0studio" || goto :missing
if not exist "src\main.tsx" goto :incomplete
if not exist "build_core.mjs" goto :incomplete
if not exist "package.json" goto :incomplete
if not exist "package-lock.json" goto :incomplete
if not exist "vite.config.ts" goto :incomplete
where.exe node.exe >nul 2>&1 || goto :node
node.exe -e "const [m,n]=process.versions.node.split('.').map(Number); if(m<22||(m===22&&n<12)) process.exit(1)" || goto :node

rem A fresh same-volume directory. Never point Vite or npm ci at user files.
set "work=build\ui-%RANDOM%-%RANDOM%"
node.exe -e "const fs=require('node:fs'); if(!fs.existsSync('build')) fs.mkdirSync('build'); if(fs.lstatSync('build').isSymbolicLink()) throw Error('Linked build directory'); fs.mkdirSync(process.env.work)" || goto :failed
if exist "node_modules\typescript\bin\tsc" if exist "node_modules\vite\bin\vite.js" goto :build
if exist "node_modules" goto :partial
where.exe npm.cmd >nul 2>&1 || goto :node
echo.
echo First build needs front-end dependencies. npm ci may download packages.
echo To decline, press N. The existing UI will remain available.
choice /C YN /N /M "Install dependencies from package-lock.json now? [Y/N] "
if errorlevel 2 goto :declined
if not errorlevel 1 goto :declined
copy /b "package.json" "%work%\package.json" >nul || goto :failed
copy /b "package-lock.json" "%work%\package-lock.json" >nul || goto :failed
call npm.cmd --prefix "%work%" ci --no-audit --no-fund
if errorlevel 1 goto :failed
node.exe -e "const fs=require('node:fs'); if(fs.existsSync('node_modules')) throw Error('Existing dependencies'); fs.renameSync(process.env.work+'/node_modules','node_modules')" || goto :failed

:build
echo [1/4] Checking TypeScript...
node.exe "node_modules\typescript\bin\tsc" --noEmit || goto :failed
echo [2/4] Building the local UI...
node.exe "node_modules\vite\bin\vite.js" build --mode production --outDir "%work%\dist" || goto :failed
if not exist "%work%\dist\index.html" goto :failed
if not exist "%work%\dist\assets\*.js" goto :failed
if not exist "%work%\dist\preset-geometry.json" goto :failed
echo [3/4] Building the shared project core...
node.exe "build_core.mjs" "%work%\core.cjs" || goto :failed
if not exist "%work%\core.cjs" goto :failed
echo [4/4] Switching to the new build...
node.exe -e "const fs=require('node:fs'), work=process.env.work, old=work+'/previous', undo=[]; fs.mkdirSync(old); function move(a,b){fs.renameSync(a,b); undo.push([b,a])} try{for(const name of ['dist','core.cjs']){if(fs.existsSync(name)){const s=fs.lstatSync(name); if(s.isSymbolicLink()||(name==='dist'?!s.isDirectory():!s.isFile())) throw Error('Unexpected build path'); move(name,old+'/'+name)} move(work+'/'+name,name)}}catch(e){for(const [a,b] of undo.reverse()) fs.renameSync(a,b); throw e}" || goto :failed
if exist "%work%\previous" echo Previous UI saved in studio\%work%\previous
echo Done. Start DeepTelecom-Studio.exe to use the updated UI.
set "rc=0"
goto :return

:incomplete
echo ERROR: Missing Studio sources or package files. Check the project folder.
goto :return
:node
echo ERROR: Install Node.js 22.12 or later with npm, then reopen this script.
goto :return
:partial
echo ERROR: Incomplete studio\node_modules. Rename that folder first and retry.
goto :return
:declined
echo Cancelled. No installation was started.
goto :return
:failed
echo ERROR: Rebuild failed. Check the messages above and studio\%work%.
if exist "%work%\previous" echo The previous UI is in studio\%work%\previous.
echo See README.md for recovery instructions.
:return
popd
goto :finish
:missing
echo ERROR: Place this script next to the studio folder in your project.
:finish
if not defined nopause pause
exit /b %rc%
