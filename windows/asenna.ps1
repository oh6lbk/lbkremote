# LBKREMOTE Windowsiin yhdellä komennolla / LBKREMOTE on Windows with one command. Avaa PowerShell (ei järjestelmänvalvojana) / open PowerShell:
#   irm https://raw.githubusercontent.com/oh6lbk/lbkremote/main/windows/asenna.ps1 | iex
# Asentaa kansioon %USERPROFILE%\LBKREMOTE. Saman voi ajaa uudelleen: se päivittää. / Safe to run again: it updates.
& {
  $ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
  [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
  $D = if ($env:LBK_DIR) { $env:LBK_DIR } else { Join-Path $env:USERPROFILE 'LBKREMOTE' }
  $T = Join-Path ([IO.Path]::GetTempPath()) ('lbkremote-' + [guid]::NewGuid().ToString('N'))
  function Step($t) { Write-Host "`n== $t" -ForegroundColor Cyan }
  function Get-Checked($url, $file, $sum) {
    Invoke-WebRequest -UseBasicParsing $url -OutFile $file
    if ((Get-FileHash $file -Algorithm SHA256).Hash -ne $sum) { throw "Lataus on viallinen, yritä uudelleen / damaged download, try again: $url" }
  }
  function Test-Port { $c = New-Object Net.Sockets.TcpClient; try { $c.Connect('127.0.0.1', 8720); $true } catch { $false } finally { $c.Close() } }
  try {
    if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -or [Environment]::OSVersion.Version.Major -lt 10) { throw 'Tarvitaan 64-bittinen Windows 10 tai 11 (Intel tai AMD) / 64-bit Windows 10 or 11 (Intel or AMD) is needed' }
    if (Test-Port) { throw 'LBKREMOTE on käynnissä. Sulje sen ikkuna ja aja komento uudelleen. / LBKREMOTE is running. Close its window and run the command again.' }
    New-Item -ItemType Directory -Force $T, $D | Out-Null

    Step '1/3 LBKREMOTE'
    if ($env:LBK_SOURCE) { Copy-Item $env:LBK_SOURCE "$T\ohjelma.zip" } else { Invoke-WebRequest -UseBasicParsing 'https://github.com/oh6lbk/lbkremote/archive/refs/heads/main.zip' -OutFile "$T\ohjelma.zip" }
    Expand-Archive "$T\ohjelma.zip" "$T\lahde"
    $S = (Get-ChildItem "$T\lahde" -Directory | Select-Object -First 1).FullName

    Step '2/3 Python'
    $need = '3.13.12 ' + (Get-FileHash "$S\windows\paketit.txt" -Algorithm SHA256).Hash
    $mark = "$D\python\lbkremote.txt"
    if ((Test-Path $mark) -and (Get-Content $mark -TotalCount 1) -eq $need) { Write-Host 'Valmiina / ready' }
    else {
      Write-Host 'Ladataan, kestää hetken / downloading, takes a moment'
      Get-Checked 'https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip' "$T\python.zip" '76f238f606250c87c6beac75dccd35ee99070a13490555936abb6cb64ecce3d0'
      Expand-Archive "$T\python.zip" "$T\python"
      New-Item -ItemType Directory -Force "$T\python\Lib\site-packages" | Out-Null
      [IO.File]::WriteAllText("$T\python\python313._pth", "python313.zip`r`n.`r`nLib\site-packages`r`n..\ohjelma`r`n")
      $pip = "$T\pip-26.3.1-py3-none-any.whl"
      Get-Checked 'https://files.pythonhosted.org/packages/py3/p/pip/pip-26.3.1-py3-none-any.whl' $pip '5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb'
      & "$T\python\python.exe" "$pip\pip" install --quiet --no-cache-dir --disable-pip-version-check --only-binary ':all:' --no-deps --require-hashes --target "$T\python\Lib\site-packages" -r "$S\windows\paketit.txt"
      if ($LASTEXITCODE) { throw 'Kirjastojen lataus ei onnistunut, yritä uudelleen / could not download the libraries, try again' }
      [IO.File]::WriteAllText("$T\python\lbkremote.txt", $need)
      if (Test-Path "$D\python") { Remove-Item -Recurse -Force "$D\python" }
      Move-Item "$T\python" "$D\python"
    }
    New-Item -ItemType Directory -Force "$T\uusi" | Out-Null
    Copy-Item -Recurse "$S\lbk", "$S\web", "$S\LICENSE", "$S\docs\icon.svg" "$T\uusi"
    if (Test-Path "$D\ohjelma") { Remove-Item -Recurse -Force "$D\ohjelma" }
    Move-Item "$T\uusi" "$D\ohjelma"
    & "$D\python\python.exe" -c 'import aiortc, aiohttp, sounddevice, serial, lbk.server'
    if ($LASTEXITCODE) { throw 'Ohjelma ei käynnisty tällä koneella / the program does not start on this computer' }
    [IO.File]::WriteAllText("$D\LBKREMOTE.cmd", "@echo off`r`ntitle LBKREMOTE`r`nchcp 65001 >nul`r`ncd /d `"%~dp0`"`r`npython\python.exe -m lbk.winrun %*`r`nif errorlevel 1 pause`r`n")
    if (-not $env:LBK_DIR) {
      $l = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'LBKREMOTE.lnk'))
      $l.TargetPath = "$D\LBKREMOTE.cmd"; $l.WorkingDirectory = $D; $l.Save()
    }

    Step '3/3 Tailscale'
    $ts = @((Get-Command tailscale -ErrorAction SilentlyContinue).Source, "$env:ProgramFiles\Tailscale\tailscale.exe") | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    $me = $null
    if ($ts) { try { $st = (& $ts status --json | Out-String) | ConvertFrom-Json; if ($st.BackendState -eq 'Running') { $me = $st.Self.DNSName.TrimEnd('.') } } catch { } }
    if (-not $me) {
      Write-Host 'Etäkäyttöön tarvitaan Tailscale: asenna se osoitteesta https://tailscale.com/download, kirjaudu ja aja tämä komento uudelleen.'
      Write-Host 'For remote use, install Tailscale from https://tailscale.com/download, log in and run this command again.'
    } else {
      $serve = (& $ts serve status --json | Out-String)
      $old = $null; try { $old = (($serve | ConvertFrom-Json).Web.PSObject.Properties | Where-Object { $_.Name -like '*:8443' }).Value.Handlers.'/'.Proxy } catch { }
      if ($old -and $old -ne 'http://127.0.0.1:8720') { Write-Host "Osoite https://${me}:8443 on jo toisen ohjelman käytössä, joten sitä ei muutettu. / Already used by another program, not changed." }
      else {
        Write-Host 'Jos alle tulee linkki, avaa se ja salli https. / If a link appears below, open it and allow https.'
        & $ts serve --bg --https=8443 http://127.0.0.1:8720 | Out-Host
        if ($LASTEXITCODE) { Write-Host 'Etäosoite ei tullut käyttöön. Aja komento uudelleen. / The remote address is not ready. Run the command again.' }
        else { Write-Host "`nOsoite puhelimelle, kun ohjelma on käynnissä / address for the phone while the program runs:`n`n    https://${me}:8443`n" }
      }
    }
    Write-Host "`nVALMIS. Käynnistä LBKREMOTE työpöydän kuvakkeesta ja valitse PIN heti. / DONE. Start LBKREMOTE from the desktop icon and choose a PIN right away." -ForegroundColor Green
  } catch { Write-Host "`n$($_.Exception.Message)" -ForegroundColor Red }
  finally { Remove-Item -Recurse -Force $T -ErrorAction SilentlyContinue }
}
