# Sube main a GitHub y actualiza el bot en la VM.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$cfg = Import-PowerShellDataFile "$PSScriptRoot\deploy.local.psd1"
$clave = [Environment]::ExpandEnvironmentVariables($cfg.Clave)

if ((git branch --show-current) -ne 'main') { throw 'Debes estar en la rama main.' }
if (git status --porcelain) { throw 'Hay cambios sin commit.' }

git push origin main
if ($LASTEXITCODE -ne 0) { throw 'Falló git push. No se tocó la VM.' }

$remoto = 'cd ~/Ofertas_bot && test -s .env && git pull --ff-only origin main && ' +
          '.venv/bin/pip install -q -r requirements.txt && ' +
          'sudo systemctl restart botofertas && sleep 5 && systemctl is-active botofertas'
ssh -i $clave -o BatchMode=yes -o ConnectTimeout=15 $cfg.Servidor $remoto
if ($LASTEXITCODE -ne 0) { throw 'Falló el despliegue en la VM. Revisa: journalctl -u botofertas -n 50' }

Write-Host 'Despliegue correcto.' -ForegroundColor Green
