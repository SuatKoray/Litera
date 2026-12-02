<#
  Litera - first run setup (Windows)

  Downloads what Litera needs into this folder:
    runtime\python\      Python 3.13 (official python.org NuGet package, portable)
    runtime\tesseract\   Tesseract 5 (UB Mannheim build; an existing installation is reused)
    runtime\tessdata\    every Tesseract language and script model
  No administrator rights are needed unless Windows asks for them while
  installing Tesseract. Deleting the Litera folder removes Litera.

  Litera.exe runs this automatically. To run it by hand:
    powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Root <Litera folder>
#>
param([Parameter(Mandatory = $true)][string]$Root)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { $Host.UI.RawUI.WindowTitle = 'Litera - Kurulum / Setup' } catch { }

$PythonSeries   = '3.13'
$PythonFallback = '3.13.14'
$TesseractUrl   = 'https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/tesseract-ocr-w64-setup-5.4.0.20240606.exe'
$TessdataUrl    = 'https://github.com/tesseract-ocr/tessdata_fast/archive/refs/heads/main.zip'

$Root      = (Resolve-Path $Root).Path
$Runtime   = Join-Path $Root 'runtime'
$PyDir     = Join-Path $Runtime 'python'
$TessDir   = Join-Path $Runtime 'tesseract'
$Tessdata  = Join-Path $Runtime 'tessdata'
$Downloads = Join-Path $Runtime 'downloads'
$Logs      = Join-Path $Root 'data\logs'
$Python    = Join-Path $PyDir 'python.exe'
$Tesseract = Join-Path $TessDir 'tesseract.exe'
$Reqs      = Join-Path $Root 'requirements.txt'

New-Item -ItemType Directory -Force -Path $Runtime, $Tessdata, (Join-Path $Tessdata 'script'), $Downloads, $Logs | Out-Null
Start-Transcript -Path (Join-Path $Logs 'setup.log') -Append | Out-Null

function Write-Step([int]$n, [string]$tr, [string]$en) {
    Write-Host ''
    Write-Host ("[{0}/5] {1}" -f $n, $tr) -ForegroundColor Yellow
    Write-Host ("      {0}" -f $en) -ForegroundColor DarkGray
}

function Write-Note([string]$text) { Write-Host "      $text" -ForegroundColor DarkGray }

function Get-File([string]$Url, [string]$OutFile) {
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (Test-Path $curl) {
        & $curl -L --fail --retry 4 --retry-delay 3 --connect-timeout 30 --progress-bar -o $OutFile $Url
        if ($LASTEXITCODE -ne 0) { throw "Download failed ($LASTEXITCODE): $Url" }
    } else {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $Url -OutFile $OutFile -UseBasicParsing
    }
}

function Expand-Zip([string]$Zip, [string]$Dest) {
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    $tar = Join-Path $env:SystemRoot 'System32\tar.exe'
    if (Test-Path $tar) {
        & $tar -xf $Zip -C $Dest
        if ($LASTEXITCODE -eq 0) { return }
    }
    Expand-Archive -Path $Zip -DestinationPath $Dest -Force
}

function Find-SystemTesseract {
    foreach ($dir in @((Join-Path $env:ProgramFiles 'Tesseract-OCR'),
                       (Join-Path ${env:ProgramFiles(x86)} 'Tesseract-OCR'),
                       (Join-Path $env:LOCALAPPDATA 'Programs\Tesseract-OCR'))) {
        if ($dir -and (Test-Path (Join-Path $dir 'tesseract.exe'))) { return $dir }
    }
    return $null
}

function Assert-Exit([string]$what) {
    if ($LASTEXITCODE -ne 0) { throw "$what failed with exit code $LASTEXITCODE" }
}

try {
    Write-Host ''
    Write-Host '  Litera' -ForegroundColor White
    Write-Host '  İlk açılış kurulumu. İnternet hızına göre 3-10 dakika sürer, yalnızca bir kez yapılır.'
    Write-Host '  First-run setup. Takes 3-10 minutes depending on your connection, only once.' -ForegroundColor DarkGray
    Write-Note $Root

    # 1. Python -------------------------------------------------------------------
    Write-Step 1 'Python indiriliyor (taşınabilir, klasör içine)' 'Downloading portable Python into this folder'
    if (-not (Test-Path $Python)) {
        $version = $PythonFallback
        try {
            $index = Invoke-RestMethod -UseBasicParsing 'https://api.nuget.org/v3-flatcontainer/python/index.json'
            $candidates = $index.versions | Where-Object { $_ -match "^$([regex]::Escape($PythonSeries))\.\d+$" } |
                          Sort-Object { [version]$_ }
            if ($candidates) { $version = @($candidates)[-1] }
        } catch { Write-Note "Sürüm listesi alınamadı, $version kullanılıyor" }
        Write-Note "Python $version"
        $pkg = Join-Path $Downloads 'python.zip'
        Get-File "https://api.nuget.org/v3-flatcontainer/python/$version/python.$version.nupkg" $pkg
        $tmp = Join-Path $Downloads 'python'
        Expand-Zip $pkg $tmp
        if (Test-Path $PyDir) { Remove-Item -Recurse -Force $PyDir }
        Move-Item (Join-Path $tmp 'tools') $PyDir
        & $Python -m ensurepip --upgrade --default-pip | Out-Null; Assert-Exit 'Installing pip'
    } else { Write-Note 'Zaten var / already present' }

    # 2. Tesseract ----------------------------------------------------------------
    Write-Step 2 'Tesseract OCR kuruluyor (klasör içine)' 'Installing Tesseract OCR into this folder'
    if (-not (Test-Path $Tesseract)) {
        # The installer ignores /D and always uses its default folder, so Litera
        # takes the (self-contained) Tesseract folder from there and keeps its own copy.
        $system = Find-SystemTesseract
        if (-not $system) {
            $setup = Join-Path $Downloads 'tesseract-setup.exe'
            Get-File $TesseractUrl $setup
            Write-Note 'Windows izin isterse "Evet"e bas / if Windows asks for permission, choose Yes'
            $proc = Start-Process -FilePath $setup -ArgumentList '/S' -Wait -PassThru
            $system = Find-SystemTesseract
            if (-not $system) { throw "Tesseract installer finished (code $($proc.ExitCode)) but tesseract.exe was not found" }
        } else { Write-Note "Bilgisayarda kurulu Tesseract bulundu / found: $system" }
        New-Item -ItemType Directory -Force -Path $TessDir | Out-Null
        Copy-Item -Path (Join-Path $system '*') -Destination $TessDir -Recurse -Force
        if (-not (Test-Path $Tesseract)) { throw 'Copying Tesseract into the Litera folder failed' }
    } else { Write-Note 'Zaten var / already present' }

    # 3. Python packages ------------------------------------------------------------
    Write-Step 3 'Görüntü işleme kütüphaneleri kuruluyor (OpenCV, NumPy, ...)' 'Installing image processing libraries'
    $env:PYTHONUTF8 = '1'
    $env:PYTHONNOUSERSITE = '1'
    & $Python -m pip install --disable-pip-version-check --no-warn-script-location --upgrade -r $Reqs
    Assert-Exit 'Installing Python packages'

    # The neural engine (handwriting, camera photos) downloads its models once.
    Write-Note 'Yapay zekâ modelleri hazırlanıyor / preparing the neural OCR models...'
    Push-Location $Root
    & $Python -c "from litera.core import neural; s = neural.status(); print('      neural:', s.detail, ', '.join(s.models))"
    if ($LASTEXITCODE -ne 0) { Write-Note 'Yapay zekâ motoru hazırlanamadı; Litera Tesseract ile çalışmaya devam eder.' }
    Pop-Location

    # 4. Languages -----------------------------------------------------------------
    Write-Step 4 'Tüm diller indiriliyor (120+ dil, 35+ yazı sistemi)' 'Downloading every language (120+ languages, 35+ scripts)'
    $have = @(Get-ChildItem -Path $Tessdata -Filter *.traineddata -ErrorAction SilentlyContinue).Count
    if ($have -lt 100) {
        try {
            $zip = Join-Path $Downloads 'tessdata_fast.zip'
            Get-File $TessdataUrl $zip
            Write-Note 'Arşiv açılıyor / extracting...'
            Expand-Zip $zip $Downloads
            $src = Join-Path $Downloads 'tessdata_fast-main'
            Copy-Item -Force (Join-Path $src '*.traineddata') $Tessdata
            Copy-Item -Force (Join-Path $src 'script\*.traineddata') (Join-Path $Tessdata 'script')
        } catch {
            if (Test-Path (Join-Path $Tessdata 'osd.traineddata')) {
                Write-Host "      Tüm diller indirilemedi, klasördeki diller kullanılacak: $($_.Exception.Message)" -ForegroundColor Red
            } else { throw }
        }
    } else { Write-Note "Zaten var / already present ($have)" }
    # A few models in the archive are symbolic links (frk -> deu_latf). Windows
    # extracts them as tiny text files naming the target; replace them with a copy.
    Get-ChildItem -Path $Tessdata -Recurse -Filter *.traineddata | Where-Object { $_.Length -lt 1024 } | ForEach-Object {
        $target = Join-Path $_.DirectoryName ((Get-Content -Raw $_.FullName).Trim())
        if (Test-Path $target) { Copy-Item -Force $target $_.FullName; Write-Note "link: $($_.Name) -> $(Split-Path -Leaf $target)" }
    }
    # Output formats (tsv, hocr, ...) used by Litera live in tessdata\configs.
    if (-not (Test-Path (Join-Path $Tessdata 'configs\tsv'))) {
        $cfg = Join-Path $TessDir 'tessdata\configs'
        if (Test-Path $cfg) { Copy-Item -Recurse -Force $cfg $Tessdata }
    }

    # 5. Verify --------------------------------------------------------------------
    Write-Step 5 'Kurulum doğrulanıyor' 'Verifying the installation'
    $env:TESSDATA_PREFIX = $Tessdata
    & $Tesseract --version 2>&1 | Select-Object -First 1 | ForEach-Object { Write-Note $_ }
    & $Python -c "import sys, cv2, numpy, PIL, pytesseract, starlette, uvicorn, pypdfium2; print('      Python', sys.version.split()[0], '| OpenCV', cv2.__version__, '| NumPy', numpy.__version__)"
    Assert-Exit 'Python packages'
    $langs = @(Get-ChildItem -Path $Tessdata -Filter *.traineddata).Count + @(Get-ChildItem -Path (Join-Path $Tessdata 'script') -Filter *.traineddata).Count
    Write-Note "$langs dil modeli hazır / language models ready"

    Remove-Item -Recurse -Force $Downloads -ErrorAction SilentlyContinue
    $hash = (Get-FileHash -Algorithm SHA256 $Reqs).Hash
    Set-Content -Path (Join-Path $Runtime '.ready') -Value $hash -Encoding ASCII

    Write-Host ''
    Write-Host '  Kurulum tamamlandı. Litera açılıyor...' -ForegroundColor Green
    Write-Host '  Setup complete. Opening Litera...' -ForegroundColor DarkGray
    Stop-Transcript | Out-Null
    Start-Sleep -Seconds 2
    exit 0
}
catch {
    Write-Host ''
    Write-Host "  Kurulum tamamlanamadı: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host '  Setup could not finish. Check your internet connection and open Litera.exe again;' -ForegroundColor DarkGray
    Write-Host '  completed steps are not repeated.' -ForegroundColor DarkGray
    Write-Host "  Log: $(Join-Path $Logs 'setup.log')" -ForegroundColor DarkGray
    Stop-Transcript | Out-Null
    Read-Host '  Kapatmak için Enter / Press Enter to close'
    exit 1
}
