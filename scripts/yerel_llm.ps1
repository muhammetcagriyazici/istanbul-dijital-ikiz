# Ücretsiz yerel LLM sunucusu (llama.cpp, yalnızca CPU) — ajanın "yerel" beyni.
# Kullanım:  powershell -ExecutionPolicy Bypass -File scripts\yerel_llm.ps1
#
# Kurulum (bir kez):
#   1. https://github.com/ggml-org/llama.cpp/releases → llama-*-bin-win-cpu-x64.zip
#      → %LOCALAPPDATA%\llama.cpp klasörüne aç
#   2. Model: https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF
#      → Qwen3-4B-Instruct-2507-Q4_K_M.gguf → %LOCALAPPDATA%\llama.cpp\modeller

$kok   = Join-Path $env:LOCALAPPDATA "llama.cpp"
$model = Join-Path $kok "modeller\Qwen3-4B-Instruct-2507-Q4_K_M.gguf"

if (-not (Test-Path $model)) { Write-Error "Model bulunamadı: $model"; exit 1 }

# --jinja: modelin kendi sohbet şablonu (araç çağırma için gerekli)
# -c 16384: bağlam penceresi (sistem istemi + araç şemaları + araç sonuçları)
& (Join-Path $kok "llama-server.exe") `
    -m $model --jinja -c 16384 `
    --host 127.0.0.1 --port 8080 `
    -t ([Environment]::ProcessorCount / 2)
