# Hoparlor Ses Ayari - SES SORUN GIDERME / ONARIM (Windows 10/11, PowerShell)
#
# Ses gelmiyorsa PowerShell'e yapistir, Enter:
#   irm "https://raw.githubusercontent.com/bdenizkarakoc/Heloo/claude/dazzling-fermi-49dzwq/hoparlor-app/tamir.ps1?v=$(Get-Random)" | iex
#
# Yaptiklari: Windows ses hizmetlerini calistirir, ses cikislarini ve Equalizer APO'nun hangi cikista acik
# oldugunu gosterir, config.txt'yi onarir, gerekirse ekolayzir kapali (duz ses) deneme yapar, sonunda
# raporu panoya kopyalar (Claude'a yapistirman icin).
param([switch]$Duz, [switch]$Geri)

$ErrorActionPreference = "Continue"
$Branch = if ($env:HOPARLOR_BRANCH) { $env:HOPARLOR_BRANCH } else { "claude/dazzling-fermi-49dzwq" }
$Raw = "https://raw.githubusercontent.com/bdenizkarakoc/Heloo/$Branch/hoparlor-app"
$ApoClsid = "{EACD2258-FCAC-4FF4-B36D-419E924A6D79}"
$Include = "Include: heloo-hoparlor.txt"
$Off = "# KAPALI (tamir) Include: heloo-hoparlor.txt"
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

# --- yonetici olarak yeniden ac (servis ve kayit defteri icin gerekli)
$IsAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $IsAdmin) {
  $f = Join-Path $env:TEMP "hoparlor-tamir.ps1"
  try {
    Invoke-WebRequest -UseBasicParsing -Uri "$Raw/tamir.ps1?v=$(Get-Random)" -OutFile $f
    $a = "-NoProfile -ExecutionPolicy Bypass -NoExit -File `"$f`""
    if ($Duz) { $a += " -Duz" }; if ($Geri) { $a += " -Geri" }
    Write-Host "Yonetici izni isteniyor - acilan soruya Evet de. Onarim yeni pencerede devam eder." -ForegroundColor Yellow
    Start-Process powershell -Verb RunAs -ArgumentList $a
    return
  } catch {
    Write-Host "Yonetici olarak acilamadi ($($_.Exception.Message)); izinsiz devam ediliyor (bazi onarimlar atlanir)." -ForegroundColor DarkYellow
  }
}

$Rep = New-Object System.Collections.ArrayList
function Say([string]$t, [string]$c = "Gray") { Write-Host $t -ForegroundColor $c; [void]$Rep.Add($t) }
function Step([string]$t) { Write-Host ""; Say "==> $t" "Yellow" }
function Ok([string]$t) { Say "    OK  $t" "Green" }
function Bad([string]$t) { Say "    !!  $t" "Red" }
function Info([string]$t) { Say "        $t" "Gray" }
function Ask([string]$q) { $r = Read-Host "    $q (E/H)"; [void]$Rep.Add("    ? $q -> $r"); return ($r -match '^\s*[eEyY]') }

Say "Hoparlor Ses Ayari - onarim  $(Get-Date -Format s)  Windows $([Environment]::OSVersion.Version)  yonetici=$IsAdmin" "Cyan"

# --- 1. Windows ses hizmetleri
Step "Windows ses hizmetleri"
foreach ($n in "AudioEndpointBuilder", "Audiosrv") {
  $s = Get-Service -Name $n -ErrorAction SilentlyContinue
  if (-not $s) { Bad "$n bulunamadi"; continue }
  if ($s.StartType -eq "Disabled" -and $IsAdmin) { Set-Service -Name $n -StartupType Automatic; Info "$n otomatik baslatmaya alindi" }
  if ($s.Status -ne "Running") {
    try { Start-Service -Name $n -ErrorAction Stop; Ok "$n baslatildi" } catch { Bad "$n baslatilamadi: $($_.Exception.Message)" }
  } else { Ok "$n calisiyor" }
}

# --- 2. ses cikislari ve Equalizer APO durumu
Step "Ses cikislari (hoparlorler)"
$Mm = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"
$Outs = @()
foreach ($k in (Get-ChildItem $Mm -ErrorAction SilentlyContinue)) {
  try {
    $state = (Get-ItemProperty $k.PSPath -Name DeviceState -ErrorAction Stop).DeviceState
    if ($state -ne 1) { continue }   # 1 = etkin
    $p = Get-ItemProperty (Join-Path $k.PSPath "Properties") -ErrorAction Stop
    $name = "$($p.'{a45c254e-df1c-4efd-8020-67d146a850e0},2') ($($p.'{b3f8fa53-0004-438e-9003-51a46e139bfc},6'))"
    $apo = $false
    $fx = Get-ItemProperty (Join-Path $k.PSPath "FxProperties") -ErrorAction SilentlyContinue
    # Windows 11'de degerler cok satirli (REG_MULTI_SZ) olabilir: icinde geciyor mu diye bak
    if ($fx) { foreach ($v in $fx.PSObject.Properties) { if ((@($v.Value) -join ' ') -match [regex]::Escape($ApoClsid)) { $apo = $true } } }
    if (Test-Path "HKLM:\SOFTWARE\EqualizerAPO\Child APOs\$($k.PSChildName)") { $apo = $true }
    $Outs += [pscustomobject]@{ Ad = $name; Guid = $k.PSChildName; Apo = $apo }
  } catch { }
}
if (-not $Outs.Count) { Bad "Etkin ses cikisi bulunamadi: hoparlor takili/acik mi? Bluetooth ise eslesmis ve bagli mi?" }
foreach ($o in $Outs) {
  Info ("{0}  APO={1}  {2}" -f $o.Ad, $(if ($o.Apo) { "ACIK" } else { "yok" }), $o.Guid)
  if ($o.Ad -match "Hands-Free|Handsfree|Headset|Kulaklik Seti") {
    Bad "'$($o.Ad)' telefon gorusmesi cikisi: ses kotu/kisik olur. Windows ses ayarlarinda 'Stereo' olan cikisi sec."
  }
}

# --- 3. Equalizer APO
Step "Equalizer APO"
$Cfg = $null
foreach ($k in "HKLM:\SOFTWARE\EqualizerAPO", "HKLM:\SOFTWARE\WOW6432Node\EqualizerAPO") {
  try { $c = (Get-ItemProperty -Path $k -Name ConfigPath -ErrorAction Stop).ConfigPath; if ($c -and (Test-Path $c)) { $Cfg = $c; break } } catch { }
}
if (-not $Cfg -and (Test-Path (Join-Path $env:ProgramFiles "EqualizerAPO\config"))) { $Cfg = Join-Path $env:ProgramFiles "EqualizerAPO\config" }
$Configurator = $null
if ($Cfg) {
  Ok "kurulu: $Cfg"
  $Configurator = Join-Path (Split-Path $Cfg) "Configurator.exe"
  if (-not @($Outs | Where-Object { $_.Apo }).Count) {
    Bad "Equalizer APO hicbir cikista ACIK degil - bu yuzden ayarlar sese uygulanmaz."
    Info "Acilacak Configurator penceresinde hoparlorunun cikisini ISARETLE -> OK -> bilgisayari YENIDEN BASLAT."
    if ((Test-Path $Configurator) -and (Ask "Configurator simdi acilsin mi?")) { Start-Process $Configurator }
  }
} else {
  Bad "Equalizer APO kurulu degil. Once kurulumu calistir:"
  Info 'irm "https://raw.githubusercontent.com/bdenizkarakoc/Heloo/claude/dazzling-fermi-49dzwq/hoparlor-app/kur.ps1?v=$(Get-Random)" | iex'
}

# --- 4. ayar dosyalari
if ($Cfg) {
  Step "Ayar dosyalari"
  $Main = Join-Path $Cfg "config.txt"
  $Mine = Join-Path $Cfg "heloo-hoparlor.txt"
  $text = if (Test-Path $Main) { [IO.File]::ReadAllText($Main) } else { "" }
  Info "config.txt:"; foreach ($l in ($text -split "`r?`n" | Where-Object { $_.Trim() } | Select-Object -First 15)) { Info "  | $l" }
  if (Test-Path $Mine) {
    $mt = [IO.File]::ReadAllText($Mine)
    Ok "heloo-hoparlor.txt var ($((Get-Item $Mine).LastWriteTime))"
    foreach ($l in ($mt -split "`r?`n" | Where-Object { $_ -match '^(Device|Preamp|Filter: ON HP)' } | Select-Object -First 12)) { Info "  | $l" }
    foreach ($m in [regex]::Matches($mt, 'Preamp:\s*(-?[\d.]+)')) {
      if ([double]::Parse($m.Groups[1].Value, [Globalization.CultureInfo]::InvariantCulture) -le -15) { Bad "Preamp $($m.Groups[1].Value) dB cok dusuk: programda 'Ses seviyesi'ni yukselt ya da 'Ses gucu: Yuksek' sec." }
    }
    $devs = [regex]::Matches($mt, 'Device:\s*(\{[0-9a-fA-F-]+\})') | ForEach-Object { $_.Groups[1].Value }
    foreach ($g in $devs) {
      if (-not @($Outs | Where-Object { $_.Guid -eq $g }).Count) { Bad "Ayar $g cikisi icin yazilmis ama bu cikis su an etkin degil (eski bilgisayarin/baska cikisin). Programda 'Windows cikisi'ni yeniden sec." }
    }
  } else { Info "heloo-hoparlor.txt yok (program henuz ayar yazmamis - ses duz calar)." }

  if ($Geri -and $text.Contains($Off)) {
    [IO.File]::WriteAllText($Main, $text.Replace($Off, $Include), (New-Object Text.UTF8Encoding $false)); $text = [IO.File]::ReadAllText($Main)
    Ok "Ekolayzir yeniden acildi."
  }
  if (-not $text.Contains($Include) -and -not $text.Contains($Off) -and (Test-Path $Mine)) {
    [IO.File]::AppendAllText($Main, "`r`n$Include`r`n", (New-Object Text.UTF8Encoding $false)); $text = [IO.File]::ReadAllText($Main)
    Ok "config.txt'ye '$Include' eklendi (ayarlar artik uygulanir)."
  }

  # --- 5. duz ses denemesi: ses hic yoksa sorun ekolayzirda mi?
  Step "Duz ses denemesi"
  if ($Duz -or (Ask "Hoparlorden HIC ses gelmiyor mu?")) {
    if ($text.Contains($Include)) {
      [IO.File]::WriteAllText($Main, $text.Replace($Include, $Off), (New-Object Text.UTF8Encoding $false))
      Info "Ekolayzir gecici olarak kapatildi; bir sarki/video cal."
      if (Ask "Simdi ses geliyor mu?") {
        if (-not @($Outs | Where-Object { $_.Apo }).Count) { Info "(APO hicbir cikista gorunmuyor; ses baska nedenle de gelmis olabilir.)" }
        Bad "Sorun ayarlarda: programi ac, 'Sifirla'ya bas, 'Ses seviyesi'ni 0 yap. Ekolayzir kapali birakildi."
        Info "Tekrar acmak icin: bu komutu -Geri ile calistir ya da programda bir ayara dokun."
      } else {
        [IO.File]::WriteAllText($Main, $text, (New-Object Text.UTF8Encoding $false))
        Info "Ekolayzir geri acildi; sorun ayarlarda degil."
        if (@($Outs | Where-Object { $_.Apo }).Count -and $Configurator -and (Test-Path $Configurator)) {
          Info "Bazi ses kartlarinda APO sesi keser. Configurator -> cikisi sec -> 'Troubleshooting options' ->"
          Info "'Install as SFX/EFX (experimental)' isaretle -> OK -> yeniden baslat. Olmazsa o cikista APO isaretini kaldir."
          if (Ask "Configurator acilsin mi?") { Start-Process $Configurator }
        }
      }
    } else { Info "Ekolayzir zaten kapali; sorun ayarlarda degil." }
  }
}

# --- 6. ses hizmetini yeniden baslat (yeni ayarlar ve APO hemen devreye girsin)
if ($IsAdmin) {
  Step "Ses hizmeti yeniden baslatiliyor"
  try { Restart-Service -Name Audiosrv -Force -ErrorAction Stop; Ok "Windows Audio yeniden baslatildi" } catch { Bad "yeniden baslatilamadi: $($_.Exception.Message)" }
}

Step "Kontrol listesi"
Info "1) Gorev cubugundaki hoparlor simgesi: dogru cikis secili mi, ses kapali (sessiz) degil mi?"
Info "2) Z607: on paneldeki kaynak BT/AUX/RCA dogru mu, ses dugmesi acik mi? Kablo PC'nin yesil (hoparlor) girisinde mi?"
Info "3) Equalizer APO'yu yeni kurduysan bilgisayari YENIDEN BASLAT."
Info "4) Programi ac: 'Windows cikisi' listesinden sesin ciktigi cikisi sec."

try { ($Rep -join "`r`n") | Set-Clipboard; Write-Host ""; Write-Host "Rapor panoya kopyalandi - Claude'a yapistirabilirsin (Ctrl+V)." -ForegroundColor Cyan } catch { }
