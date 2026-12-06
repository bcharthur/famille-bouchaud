param(
    [ValidateRange(1,30)][int]$Rounds = 20,
    [ValidateRange(1,120)][int]$Budget = 120,
    [switch]$Offline,
    [switch]$RetryBlocked
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path $python)) {
    & py -3 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Impossible de creer le venv Python.' }
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Installation des dependances impossible.' }
}
& $python -c "import requests, bs4, defusedxml, pymupdf, PIL, pytesseract, reportlab"
if ($LASTEXITCODE -ne 0) {
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Installation des dependances impossible.' }
}
$tess = Get-Command tesseract.exe -ErrorAction SilentlyContinue
if (!$tess) {
    $known = Join-Path $env:ProgramFiles 'Tesseract-OCR\tesseract.exe'
    if (!(Test-Path $known)) {
        & winget install --id UB-Mannheim.TesseractOCR -e --accept-package-agreements --accept-source-agreements
        if (!(Test-Path $known)) { throw 'Tesseract introuvable apres installation.' }
    }
    $env:Path = "$(Split-Path $known);$env:Path"
    $tess = Get-Command tesseract.exe
}
$langs = & $tess.Source --list-langs
if ($LASTEXITCODE -ne 0 -or !($langs -contains 'fra')) {
    $data = Join-Path $env:LOCALAPPDATA 'Genealogie\tessdata'
    New-Item -ItemType Directory -Force $data | Out-Null
    $installed = Join-Path (Split-Path $tess.Source) 'tessdata'
    if (Test-Path $installed) {
        Get-ChildItem $installed -Filter '*.traineddata' | Copy-Item -Destination $data
    }
    $target = Join-Path $data 'fra.traineddata'
    if (!(Test-Path $target)) {
        $tmp = "$target.download"
        Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/fra.traineddata' -OutFile $tmp
        Move-Item $tmp $target -Force
    }
    $env:TESSDATA_PREFIX = $data
}
& $python -m genealogie doctor
if ($LASTEXITCODE -ne 0) { throw 'Le diagnostic OCR a echoue.' }
$arguments = @('-m','genealogie.auto','--rounds',"$Rounds",'--budget',"$Budget")
if ($Offline) { $arguments += '--offline' }
if ($RetryBlocked) { $arguments += '--retry-blocked' }
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'Campagne interrompue ; consulter la console et les rapports.' }
Start-Process (Join-Path $PSScriptRoot 'preuves\moteur\auto.html')
