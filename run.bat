@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Estado local separado, para nao conflitar com o estado que a nuvem grava.
set "DATA_FILE=data\local_state.json"

set "PY=python"
where py >nul 2>nul && set "PY=py -3"

if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente virtual...
    %PY% -m venv .venv || goto erro
)
set "VPY=.venv\Scripts\python.exe"
"%VPY%" -m pip install -q --disable-pip-version-check -r requirements-dev.txt || goto erro

if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo Arquivo .env criado. Preencha o DISCORD_WEBHOOK_URL, salve e feche o Bloco de Notas.
    notepad ".env"
)

:menu
echo.
echo ===== ROBLOX PROFILE MONITOR =====
echo 1. Testar conexao com o Roblox
echo 2. Enviar mensagem de teste ao Discord
echo 3. Simulacao (DRY RUN)
echo 4. Verificar perfil agora (grava e notifica)
echo 5. Monitorar continuamente neste PC
echo 6. Rodar testes automatizados
echo 0. Sair
set "OP="
set /p "OP=Escolha: "
if "%OP%"=="1" "%VPY%" main.py --check-connection
if "%OP%"=="2" "%VPY%" main.py --test-discord
if "%OP%"=="3" "%VPY%" main.py --dry-run --simulate followers=+1 friends=-1 display_name=NathanOfficial
if "%OP%"=="4" "%VPY%" main.py
if "%OP%"=="5" "%VPY%" main.py --loop
if "%OP%"=="6" "%VPY%" -m pytest -q
if "%OP%"=="0" exit /b 0
goto menu

:erro
echo.
echo Erro na preparacao. Instale o Python 3.10 ou superior (marque "Add Python to PATH").
pause
exit /b 1
