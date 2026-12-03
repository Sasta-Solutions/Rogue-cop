# Starts the local suspect AI for Hot Entry's "talk suspects down" feature.
# Needs KRAFTON's llama.cpp build (raon-1-nano branch) and the Raon-1 nano GGUF model.
# Usage: .\tools\raon-server.ps1 -LlamaServer C:\path\llama-server.exe -Model C:\path\raon-1-nano-Q4_K_M.gguf
param(
  [Parameter(Mandatory = $true)][string]$LlamaServer,
  [Parameter(Mandatory = $true)][string]$Model,
  [int]$Port = 8089,
  [int]$Threads = 8
)
if (-not (Test-Path $LlamaServer)) { throw "llama-server not found: $LlamaServer" }
if (-not (Test-Path $Model)) { throw "Model not found: $Model" }
Write-Host "Suspect AI starting on http://127.0.0.1:$Port  (Ctrl+C to stop)"
& $LlamaServer -m $Model --host 127.0.0.1 --port $Port --alias Raon-1-nano -t $Threads --ctx-size 8192 --parallel 1 --jinja
