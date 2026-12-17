param([string]$PreviousInstaller = '')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    py -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 é necessário para compilar.' }
}
& .venv\Scripts\python.exe -m pip install -r requirements.txt -c requirements-windows.lock
if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar dependências de compilação.' }
& .venv\Scripts\python.exe -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Falha nos testes.' }
& .venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --onedir --name Dorinha --collect-submodules numpy --collect-all noisereduce --collect-all scipy --collect-all faster_whisper --collect-all ctranslate2 --collect-all tokenizers --collect-all imageio_ffmpeg --icon dorinha_ui\assets\app-icon.ico --add-data 'dorinha_ui\assets;dorinha_ui\assets' --add-data 'dorinha_ui\styles;dorinha_ui\styles' --exclude-module tkinter app.py
if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar a aplicação.' }
$testResult = Join-Path $PWD 'build\self-test.txt'
Remove-Item -LiteralPath $testResult -ErrorAction SilentlyContinue
$test = Start-Process -WindowStyle Hidden -FilePath (Join-Path $PWD 'dist\Dorinha\Dorinha.exe') -ArgumentList @('--self-test', ('"' + $testResult + '"')) -Wait -PassThru
if (Test-Path -LiteralPath $testResult) { Get-Content -LiteralPath $testResult }
if ($test.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $testResult) -or (Get-Content -Raw -LiteralPath $testResult).Trim() -ne 'OK') { throw 'O aplicativo empacotado falhou no teste de inicialização.' }
$uiResult = Join-Path $PWD 'build\ui-test.txt'
Remove-Item -LiteralPath $uiResult -ErrorAction SilentlyContinue
$ui = Start-Process -WindowStyle Hidden -FilePath (Join-Path $PWD 'dist\Dorinha\Dorinha.exe') -ArgumentList @('--ui-test', ('"' + $uiResult + '"')) -Wait -PassThru
if (Test-Path -LiteralPath $uiResult) { Get-Content -LiteralPath $uiResult }
if ($ui.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $uiResult) -or (Get-Content -Raw -LiteralPath $uiResult).Trim() -ne 'OK') { throw 'O aplicativo empacotado falhou no teste da interface.' }
$compiler = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'
if (-not (Test-Path $compiler)) { throw 'Instale Inno Setup 6 para gerar o instalador.' }
$version = (& .venv\Scripts\python.exe -c "from dorinha_ui import __version__; print(__version__)").Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'Versão inválida.' }
if ($env:GITHUB_REF_TYPE -eq 'tag' -and $env:GITHUB_REF_NAME -ne "v$version") { throw 'Tag e versão divergentes.' }
& $compiler "/DMyAppVersion=$version" installer.iss
if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar o instalador.' }
# Instalação silenciosa, como na atualização pelo botão: atualiza a versão anterior ou reinstala, valida e desinstala.
$setup = Join-Path $PWD 'installer-output\Dorinha-Instalador.exe'
$target = Join-Path $PWD 'build\instalacao-teste'
foreach ($round in 1, 2) {
    $package = if ($round -eq 1 -and $PreviousInstaller) { $PreviousInstaller } else { $setup }
    $install = Start-Process -WindowStyle Hidden -FilePath $package -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/NORUN=1', ('/DIR="' + $target + '"')) -Wait -PassThru
    if ($install.ExitCode -ne 0) { throw "A instalação silenciosa falhou (rodada $round, código $($install.ExitCode))." }
    $installedResult = Join-Path $PWD 'build\self-test-instalado.txt'
    Remove-Item -LiteralPath $installedResult -ErrorAction SilentlyContinue
    $check = Start-Process -WindowStyle Hidden -FilePath (Join-Path $target 'Dorinha.exe') -ArgumentList @('--self-test', ('"' + $installedResult + '"')) -Wait -PassThru
    if ($check.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $installedResult) -or (Get-Content -Raw -LiteralPath $installedResult).Trim() -ne 'OK') { throw "O aplicativo instalado em modo silencioso falhou (rodada $round)." }
}
$uninstall = Start-Process -WindowStyle Hidden -FilePath (Join-Path $target 'unins000.exe') -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') -Wait -PassThru
if ($uninstall.ExitCode -ne 0) { throw 'A desinstalação silenciosa falhou.' }

