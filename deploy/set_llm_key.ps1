# Puts your model API key on the server and restarts the two services that use it.
# Run it yourself in PowerShell:   .\deploy\set_llm_key.ps1
# The key is typed into a hidden prompt, sent through Azure's run-command to the server's deploy/.env,
# and never saved on this laptop or in git.
$ErrorActionPreference = "Stop"
$env:Path += ";C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin"

$secure = Read-Host "Paste your API key (it will not be shown)" -AsSecureString
$key = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
if ($key.Length -lt 20) { throw "That does not look like an API key." }
$b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($key))

$script = @'
set -e
cd /home/azureuser/AI-Operations-Intelligence/deploy
KEY=$(echo "$1" | base64 -d)
grep -v '^LLM_API_KEY=' .env > .env.new || true
echo "LLM_API_KEY=$KEY" >> .env.new
mv .env.new .env && chown azureuser:azureuser .env && chmod 600 .env
docker compose up -d api investigator >/dev/null 2>&1
sleep 15
docker compose exec -T api python scripts/llm.py 2>&1 | tail -2
'@
Write-Host "Saving the key on the server and testing it (about a minute)..."
az vm run-command invoke -g novaflow-rg -n novaflow-vm --command-id RunShellScript `
  --scripts $script --parameters $b64 --query "value[0].message" -o tsv
Remove-Variable key, b64, secure
