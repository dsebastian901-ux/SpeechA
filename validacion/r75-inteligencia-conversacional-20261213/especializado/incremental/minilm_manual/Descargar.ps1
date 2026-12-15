$ErrorActionPreference = 'Stop'
$spec = Get-Content (Join-Path $PSScriptRoot 'archivos.json') -Raw | ConvertFrom-Json
$dest = Join-Path $PSScriptRoot 'MiniLM_R75/mini'
New-Item -ItemType Directory -Force $dest | Out-Null
foreach ($f in $spec.files) {
    $path = Join-Path $dest $f.local
    Invoke-WebRequest -Uri $f.url -OutFile $path
    if ((Get-Item $path).Length -ne $f.bytes) { throw "Tamaño incorrecto: $($f.local)" }
    if ((Get-FileHash $path -Algorithm SHA256).Hash.ToLower() -ne $f.sha256) { throw "SHA incorrecto: $($f.local)" }
}
# Cada parte queda por debajo de 32 MiB. No contiene datos de clientes.
$model = Join-Path $dest 'model_quint8_avx2.onnx'
$inputStream = [IO.File]::OpenRead($model)
try {
    $buffer = New-Object byte[] (24 * 1024 * 1024)
    $i = 0
    while ($inputStream.Position -lt $inputStream.Length) {
        $count = 0
        while ($count -lt $buffer.Length) {
            $n = $inputStream.Read($buffer, $count, $buffer.Length - $count)
            if ($n -eq 0) { break }
            $count += $n
        }
        $part = Join-Path $dest ('model_quint8_avx2.onnx.part{0:D3}' -f $i)
        $outputStream = [IO.File]::Create($part)
        try { $outputStream.Write($buffer, 0, $count) } finally { $outputStream.Dispose() }
        $i++
    }
} finally { $inputStream.Dispose() }
Write-Host 'Adjuntar config.json, tokenizer.json y las cinco partes .part000 a .part004 de MiniLM_R75/mini.'
