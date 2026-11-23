# LiteLLM gateway on SALON (owner 24.11). Started at logon by the scheduled task "YB-LiteLLM". Listens only on 127.0.0.1:4000;
# the other computers reach it through "tailscale serve" (tailnet only). Log: litellm.log next to this file.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Get-Content "$here\keys.env" | ForEach-Object { if ($_ -match '^([^=#]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process') } }
$exe = "$env:USERPROFILE\.local\bin\litellm.exe"
& $exe --config "$here\config.yaml" --host 127.0.0.1 --port 4000 *>> "$here\litellm.log"
