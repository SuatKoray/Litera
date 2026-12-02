<#
  Litera - first run setup (Windows)

  Downloads everything Litera needs into this folder only:
    runtime\micromamba.exe   package manager (single file)
    runtime\env\             Python 3.12 + Tesseract 5 from conda-forge
    runtime\tessdata\        every Tesseract language and script model
  Nothing is installed system-wide and no administrator rights are needed.
  Deleting the Litera folder removes everything.

  Litera.exe runs this automatically. To run it by hand:
    powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Root <Litera folder>
#>
param([Parameter(Mandatory = $true)][string]$Root)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
try { $Host.UI.RawUI.WindowTitle = 'Litera - Kurulum / Setup' } catch { }

$Root      = (Resolve-Path $Root).Path
$Runtime   = Join-Path $Root 'runtime'
$EnvDir    = Join-Path $Runtime 'env'
$Tessdata  = Join-Path $Runtime 'tessdata'
$Downloads = Join-Path $Runtime 'downloads'
$Logs      = Join-Path $Root 'data\logs'
$Mamba     = Join-Path $Runtime 'micromamba.exe'
$Python    = Join-Path $EnvDir 'python.exe'
$Tesseract = Join-Path $EnvDir 'Library\bin\tesseract.exe'
$Reqs      = Join-Path $Root 'requirements.txt'

New-Item -ItemType Directory -Force -Path $Runtime, $Tessdata, (Join-Path $Tessdata 'script'), $Downloads, $Logs | Out-Null
Start-Transcript -Path (Join-Path $Logs 'setup.log') -Append | Out-Null

function Write-Step([int]$n, [string]$tr, [string]$en) {
    Write-Host ''
    Write-Host ("[{0}/5] {1}" -f $n, $tr) -ForegroundColor Yellow
    Write-Host ("      {0}" -f $en) -ForegroundColor DarkGray
}

function Get-File([string]$Url, [string]$OutFile) {
    $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
    if ($curl) {
        & $curl.Source -L --fail --retry 4 --retry-delay 3 --connect-timeout 30 --progress-bar -o $OutFile $Url
        if ($LASTEXITCODE -ne 0) { throw "Download failed ($LASTEXITCODE): $Url" }
    } else {
        Invoke-WebRequest -Uri $Url -OutFile $OutFile -UseBasicParsing
    }
}

function Assert-Exit([string]$what) {
    if ($LASTEXITCODE -ne 0) { throw "$what failed with exit code $LASTEXITCODE" }
}

try {
    Write-Host ''
    Write-Host '  Litera' -ForegroundColor White
    Write-Host '  İlk açılış kurulumu. İnternet hızına göre 3-10 dakika sürer, yalnızca bir kez yapılır.'
    Write-Host '  First-run setup. Takes 3-10 minutes depending on your connection, only once.' -ForegroundColor DarkGray
    Write-Host "  $Root" -ForegroundColor DarkGray

    # 1. Package manager --------------------------------------------------------
    Write-Step 1 'Paket yöneticisi indiriliyor (micromamba)' 'Downloading the package manager'
    if (-not (Test-Path $Mamba)) {
        try {
            Get-File 'https://github.com/mamba-org/micromamba-releases/releases/latest/download/micromamba-win-64' $Mamba
        } catch {
            Write-Host '      GitHub olmadı, yedek adres deneniyor...' -ForegroundColor DarkGray
            $archive = Join-Path $Downloads 'micromamba.tar.bz2'
            Get-File 'https://micro.mamba.pm/api/micromamba/win-64/latest' $archive
            & tar.exe -xjf $archive -C $Downloads 'Library/bin/micromamba.exe'; Assert-Exit 'Extracting micromamba'
            Move-Item -Force (Join-Path $Downloads 'Library\bin\micromamba.exe') $Mamba
        }
    } else { Write-Host '      Zaten var / already present' -ForegroundColor DarkGray }

    # 2. Python + Tesseract ---------------------------------------------------
    Write-Step 2 'Python 3.12 ve Tesseract OCR kuruluyor (klasör içine)' 'Installing Python 3.12 and Tesseract OCR into this folder'
    $env:MAMBA_ROOT_PREFIX = Join-Path $Runtime 'mamba'
    if (-not ((Test-Path $Python) -and (Test-Path $Tesseract))) {
        & $Mamba create --yes --prefix $EnvDir --override-channels --channel conda-forge python=3.12 tesseract pip
        Assert-Exit 'Creating the Python/Tesseract environment'
        & $Mamba clean --all --yes | Out-Null
    } else { Write-Host '      Zaten var / already present' -ForegroundColor DarkGray }
    if (-not (Test-Path $Tesseract)) {
        $found = Get-ChildItem -Path $EnvDir -Recurse -Filter tesseract.exe -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $found) { throw 'tesseract.exe was not found after installation' }
        $Tesseract = $found.FullName
    }

    # 3. Python packages --------------------------------------------------------
    Write-Step 3 'Görüntü işleme kütüphaneleri kuruluyor (OpenCV, NumPy, ...)' 'Installing image processing libraries'
    $env:PYTHONUTF8 = '1'
    & $Python -m pip install --disable-pip-version-check --no-warn-script-location --upgrade -r $Reqs
    Assert-Exit 'Installing Python packages'

    # 4. Languages --------------------------------------------------------------
    Write-Step 4 'Tüm diller indiriliyor (120+ dil, 35+ yazı sistemi)' 'Downloading every language (120+ languages, 35+ scripts)'
    $have = @(Get-ChildItem -Path $Tessdata -Filter *.traineddata -ErrorAction SilentlyContinue).Count
    if ($have -lt 100) {
        $zip = Join-Path $Downloads 'tessdata_fast.zip'
        try {
            Get-File 'https://github.com/tesseract-ocr/tessdata_fast/archive/refs/heads/main.zip' $zip
            Write-Host '      Arşiv açılıyor / extracting...' -ForegroundColor DarkGray
            & tar.exe -xf $zip -C $Downloads; Assert-Exit 'Extracting language data'
            $src = Join-Path $Downloads 'tessdata_fast-main'
            Copy-Item -Force (Join-Path $src '*.traineddata') $Tessdata
            Copy-Item -Force (Join-Path $src 'script\*.traineddata') (Join-Path $Tessdata 'script')
        } catch {
            if (Test-Path (Join-Path $Tessdata 'osd.traineddata')) {
                Write-Host "      Tüm diller indirilemedi, klasördeki diller kullanılacak: $($_.Exception.Message)" -ForegroundColor Red
            } else { throw }
        }
    } else { Write-Host "      Zaten var / already present ($have)" -ForegroundColor DarkGray }

    # Tesseract output formats (tsv, hocr...) live in tessdata\configs.
    if (-not (Test-Path (Join-Path $Tessdata 'configs\tsv'))) {
        $cfg = Get-ChildItem -Path $EnvDir -Recurse -Directory -Filter configs -ErrorAction SilentlyContinue |
               Where-Object { Test-Path (Join-Path $_.FullName 'tsv') } | Select-Object -First 1
        if ($cfg) { Copy-Item -Recurse -Force $cfg.FullName $Tessdata }
    }

    # 5. Verify -----------------------------------------------------------------
    Write-Step 5 'Kurulum doğrulanıyor' 'Verifying the installation'
    $env:TESSDATA_PREFIX = $Tessdata
    & $Tesseract --version | Select-Object -First 1; Assert-Exit 'Tesseract'
    & $Python -c "import cv2, numpy, PIL, pytesseract, starlette, uvicorn, pypdfium2; print('      Python', __import__('sys').version.split()[0], '| OpenCV', cv2.__version__, '| NumPy', numpy.__version__)"
    Assert-Exit 'Python packages'
    $langs = @(Get-ChildItem -Path $Tessdata -Filter *.traineddata).Count + @(Get-ChildItem -Path (Join-Path $Tessdata 'script') -Filter *.traineddata).Count
    Write-Host "      $langs dil modeli hazır / language models ready"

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
