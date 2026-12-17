$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    py -3.11 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 é necessário para compilar.' }
}
& .venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar dependências de compilação.' }
& .venv\Scripts\python.exe -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Falha nos testes.' }
& .venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --onedir --name Dorinha --collect-submodules numpy --collect-all noisereduce --collect-all scipy --collect-all faster_whisper --collect-all ctranslate2 --collect-all tokenizers --collect-all imageio_ffmpeg --icon dorinha_ui\assets\app-icon.ico --add-data 'dorinha_ui\assets;dorinha_ui\assets' --add-data 'dorinha_ui\styles;dorinha_ui\styles' --exclude-module tkinter ui_main.py
if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar a aplicação.' }
$testResult = Join-Path $PWD 'build\self-test.txt'
Remove-Item -LiteralPath $testResult -ErrorAction SilentlyContinue
$test = Start-Process -FilePath (Join-Path $PWD 'dist\Dorinha\Dorinha.exe') -ArgumentList @('--self-test', ('"' + $testResult + '"')) -Wait -PassThru
if (Test-Path -LiteralPath $testResult) { Get-Content -LiteralPath $testResult }
if ($test.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $testResult) -or (Get-Content -Raw -LiteralPath $testResult).Trim() -ne 'OK') { throw 'O aplicativo empacotado falhou no teste de inicialização.' }
$uiResult = Join-Path $PWD 'build\ui-test.txt'
Remove-Item -LiteralPath $uiResult -ErrorAction SilentlyContinue
$ui = Start-Process -FilePath (Join-Path $PWD 'dist\Dorinha\Dorinha.exe') -ArgumentList @('--ui-test', ('"' + $uiResult + '"')) -Wait -PassThru
if (Test-Path -LiteralPath $uiResult) { Get-Content -LiteralPath $uiResult }
if ($ui.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $uiResult) -or (Get-Content -Raw -LiteralPath $uiResult).Trim() -ne 'OK') { throw 'O aplicativo empacotado falhou no teste da interface.' }
$compiler = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'
if (-not (Test-Path $compiler)) { throw 'Instale Inno Setup 6 para gerar o instalador.' }
& $compiler installer.iss
if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar o instalador.' }

