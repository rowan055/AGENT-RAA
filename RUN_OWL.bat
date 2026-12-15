@echo off
setlocal
cd /d "%~dp0"
java -version >nul 2>&1
if errorlevel 1 goto nojava
python --version >nul 2>&1
if errorlevel 1 goto failed
set "PYTHONPATH=%~dp0.owl-libs;%PYTHONPATH%"
python -c "import owlready2" >nul 2>&1
if errorlevel 1 (
    echo Installing Owlready2 in the game folder...
    python -m pip install --target ".owl-libs" --upgrade owlready2==0.51
    if errorlevel 1 goto failed
)
set "AGENTRAA_ONTOLOGY_BACKEND=hermit"
call RUN.bat --owl %*
if errorlevel 1 goto failed
exit /b 0
:nojava
echo Java is required for HermiT. This release was tested with Java 17.
:failed
echo To play with the built-in ontology rules, open RUN.bat.
if "%~1"=="" pause
exit /b 1
