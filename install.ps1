# Installs AutomatU on Windows, for you alone and without an administrator. In PowerShell:
#
#   irm https://raw.githubusercontent.com/paveenpratheek/AutomatU/main/install.ps1 | iex
#
# From then on automatu works in any folder, and /update in it brings later versions.
# It installs the newest release. uv (docs.astral.sh/uv) does the installing and brings a
# Python of its own; when this PC has none, the version AutomatU was tried with is fetched
# from its makers. AUTOMATU_FROM names another place to install from, as the clean Windows
# test does.
& {
    $ErrorActionPreference = 'Stop'
    $from = $env:AUTOMATU_FROM
    if (-not $from) {
        # This page only points on to the newest release's own, whose address ends in its version.
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        $ask = [Net.WebRequest]::Create('https://github.com/paveenpratheek/AutomatU/releases/latest')
        $ask.AllowAutoRedirect = $false
        $ask.Timeout = 30000
        $said = $ask.GetResponse()
        $version = "$($said.Headers['Location'])".Split('/')[-1]
        $said.Close()
        if ($version -notmatch '^v\d+(\.\d+)*$') { throw 'GitHub did not say which version is the newest. Run this line again in a moment.' }
        $from = "https://github.com/paveenpratheek/AutomatU/archive/refs/tags/$version.zip"
    }

    function Find-Uv {
        $on = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($on) { return $on.Source }
        foreach ($at in "$env:USERPROFILE\.local\bin\uv.exe", "$env:USERPROFILE\.cargo\bin\uv.exe") { if (Test-Path $at) { return $at } }
    }

    # Everything is in this block and nothing calls exit: under iex that would close the user's window.
    $uv = Find-Uv
    if (-not $uv) {
        Write-Host 'Getting uv, which installs AutomatU ...'
        powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; irm https://astral.sh/uv/0.14.0/install.ps1 | iex"
        $uv = Find-Uv
        if (-not $uv) { throw 'uv could not be installed. See docs.astral.sh/uv, then run this line again.' }
    }

    $bin = "$(& $uv tool dir --bin)".Trim().TrimEnd('\')
    if ($LASTEXITCODE -or -not $bin) { throw 'uv did not say where it puts commands. Type: uv self update - then run this line again.' }
    if (($env:Path -split ';' | ForEach-Object { $_.TrimEnd('\') }) -notcontains $bin) {
        & $uv tool update-shell                      # for every terminal opened from now on
        $env:Path = "$bin;$env:Path"                 # and for this one
    }

    Write-Host "Installing AutomatU $version ...".Replace('  ', ' ')
    & $uv tool install --managed-python --python 3.12 --force --reinstall-package automatu "automatu @ $from"
    if ($LASTEXITCODE) { throw 'AutomatU was not installed; the lines above say why. If it is running, close its terminal, type: automatu stop all, and run this line again.' }

    Write-Host ''
    Write-Host 'AutomatU is installed. In any folder, type: automatu'
}
