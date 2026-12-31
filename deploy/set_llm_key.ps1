# Puts your model API key on the server and restarts the two services that use it.
# Run it yourself:   powershell -ExecutionPolicy Bypass -File deploy\set_llm_key.ps1
# The key is typed into a hidden prompt, sent hex-encoded through Azure's run-command to the server's
# deploy/.env, and never saved in git. The temporary command file holds no key and is deleted at the end.
$ErrorActionPreference = "Stop"
$env:Path += ";C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin"

$secure = Read-Host "Paste your API key (it will not be shown)" -AsSecureString
$key = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
$key = $key.Trim()
if ($key.Length -lt 20) { throw "That does not look like an API key." }
# hex has only 0-9 and a-f, so Azure cannot mistake it for a "name=value" setting
$hex = -join ([Text.Encoding]::UTF8.GetBytes($key) | ForEach-Object { $_.ToString("x2") })

$tmp = Join-Path $env:TEMP "novaflow_set_key.sh"
$lines = @(
  '#!/bin/bash',
  'set -e',
  'cd /home/azureuser/AI-Operations-Intelligence/deploy',
  'KEY=$(python3 -c "import sys; print(bytes.fromhex(sys.argv[1]).decode())" "$1")',
  'if [ ${#KEY} -lt 20 ]; then echo "ERROR: the key did not arrive, nothing changed"; exit 1; fi',
  'grep -v "^LLM_API_KEY=" .env > .env.new || true',
  'printf "LLM_API_KEY=%s\n" "$KEY" >> .env.new',
  'mv .env.new .env && chown azureuser:azureuser .env && chmod 600 .env',
  'echo "key saved on the server (${#KEY} characters)"',
  'docker compose up -d --force-recreate --no-deps api investigator > /dev/null 2>&1',
  'sleep 25',
  'docker compose exec -T api python scripts/llm.py 2>&1 | tail -n 2'
)
[IO.File]::WriteAllText($tmp, ($lines -join "`n") + "`n")
try {
  Write-Host "Saving the key on the server and testing it (about a minute)..."
  az vm run-command invoke -g novaflow-rg -n novaflow-vm --command-id RunShellScript `
    --scripts "@$tmp" --parameters $hex --query "value[0].message" -o tsv
} finally {
  Remove-Item $tmp -ErrorAction SilentlyContinue
  Remove-Variable key, hex, secure -ErrorAction SilentlyContinue
}
