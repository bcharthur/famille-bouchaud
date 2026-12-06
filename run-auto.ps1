param(
    [ValidateRange(1,30)][int]$Rounds = 20,
    [ValidateRange(1,120)][int]$Budget = 120,
    [switch]$Offline,
    [switch]$RetryBlocked,
    [switch]$Vision,
    [switch]$Legacy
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
& $python -m compileall -q genealogie tests
if ($LASTEXITCODE -ne 0) { throw 'Erreur de syntaxe Python : campagne non lancee.' }
Write-Host '=== TESTS AUTOMATIQUES (donnees fictives, aucun acte reel) ==='
& $python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Tests unitaires en echec : campagne non lancee.' }
& $python -m genealogie doctor
if ($LASTEXITCODE -ne 0) { throw 'Le diagnostic OCR a echoue.' }
$module = 'genealogie.investigate'
if ($Legacy) { $module = 'genealogie.auto' }
if (!$Legacy -and !$Offline -and !$env:TAVILY_API_KEY) {
    $secretDir = Join-Path $env:LOCALAPPDATA 'Genealogie'
    New-Item -ItemType Directory -Force $secretDir | Out-Null
    $secretFile = Join-Path $secretDir 'tavily-key.clixml'
    if (Test-Path $secretFile) {
        try { $secret = Import-Clixml $secretFile } catch { $secret = $null }
    }
    if (!$secret) {
        Write-Host 'Connecter le moteur de recherche Web : https://app.tavily.com/'
        Write-Host 'Compte gratuit, aucune carte bancaire necessaire selon la documentation.'
        $secret = Read-Host 'Cle API Tavily (saisie masquee, conservee avec DPAPI Windows)' -AsSecureString
        if (!$secret.Length) { throw 'Cle API absente : recherche Web non lancee.' }
        $secret | Export-Clixml $secretFile
    }
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    try { $env:TAVILY_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
$arguments = @('-m',$module,'--rounds',"$Rounds",'--budget',"$Budget")
if ($Offline) { $arguments += '--offline' }
if ($RetryBlocked) { $arguments += '--retry-blocked' }
if ($Vision) {
    $env:OLLAMA_NO_CLOUD = '1'
    $env:OLLAMA_HOST = '127.0.0.1:11434'
    $ollama = Get-Command ollama.exe -ErrorAction SilentlyContinue
    if (!$ollama) {
        $path = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
        if (!(Test-Path $path) -and !$Offline) {
            & winget install --id Ollama.Ollama -e --accept-package-agreements --accept-source-agreements
        }
        if (!(Test-Path $path)) { throw 'Ollama introuvable.' }
        $env:Path = "$(Split-Path $path);$env:Path"
        $ollama = Get-Command ollama.exe
    }
    try { Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 | Out-Null }
    catch {
        Start-Process -FilePath $ollama.Source -ArgumentList 'serve' -WindowStyle Hidden
        $ready = $false
        for ($i=0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            try { Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 | Out-Null; $ready=$true; break } catch {}
        }
        if (!$ready) { throw 'Serveur Ollama local inaccessible.' }
    }
    $models = (Invoke-RestMethod 'http://127.0.0.1:11434/api/tags').models
    if (!($models.name -contains 'qwen3-vl:8b-instruct')) {
        if ($Offline) { throw 'Mode hors ligne : modele Ollama absent.' }
        & $ollama.Source pull qwen3-vl:8b-instruct
        if ($LASTEXITCODE -ne 0) { throw 'Telechargement du modele impossible.' }
    }
    $arguments += '--vision'
}
Write-Host '=== CAMPAGNE REELLE (seuls les resultats suivants comptent) ==='
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'Campagne interrompue ; consulter la console et les rapports.' }
if ($Legacy) { Start-Process (Join-Path $PSScriptRoot 'preuves\moteur\auto.html') }
else { Start-Process (Join-Path $PSScriptRoot 'preuves\investigation\index.html') }
