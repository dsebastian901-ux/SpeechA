param(
    [string]$ModelsDir,
    [ValidateSet('Check','Build','Installer')][string]$Mode='Check',
    [string]$PythonExe='python',
    [string]$ValidationReport,
    [string]$DistributionDir,
    [string]$IsccPath
)
$ErrorActionPreference='Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Se requiere Windows nativo x64.' }
$Repo=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$App=Join-Path $Repo 'proyecto\MRS_Speech_Analytics_v3.6.19_Revision'
$Support=Join-Path $PSScriptRoot 'build_support.py'
$Stage=Join-Path ([IO.Path]::GetTempPath()) ('MRS-build-'+[guid]::NewGuid().ToString('N'))
$OldModels=$env:MRS_BUILD_MODELS
$OldManifest=$env:MRS_ENGINE_MANIFEST
New-Item -ItemType Directory -Path $Stage | Out-Null
try {
    if ($Mode -eq 'Installer') {
        if (!$ValidationReport -or !$DistributionDir -or !(Test-Path $IsccPath -PathType Leaf)) {
            throw 'Falta validación nativa, candidato ya probado o ISCC.exe.'
        }
        $Bundle=Join-Path $DistributionDir 'MRS-Speech-Analytics'
        & $PythonExe $Support --distribution $Bundle --validation $ValidationReport --installer
        if ($LASTEXITCODE -ne 0) { throw 'No es el mismo candidato instalado y validado.' }
        $Version=(& $PythonExe -c 'import sys; sys.path.insert(0,sys.argv[1]); from app.config.release import APP_VERSION; print(APP_VERSION)' $App)
        if ($LASTEXITCODE -ne 0) { throw 'No se pudo consultar la versión.' }
        & $IsccPath "/DReleaseVersion=$Version" "/DDistributionDir=$Bundle" (Join-Path $PSScriptRoot 'MRS.iss')
        if ($LASTEXITCODE -ne 0) { throw 'No se completó el instalador.' }
        return
    }
    $Manifest=Join-Path $Stage 'engine_source_manifest.json'
    if (!$ModelsDir) { throw 'Falta carpeta local de modelos para Check/Build.' }
    $Arguments=@($Support,'--models',$ModelsDir,'--manifest',$Manifest)
    if ($Mode -eq 'Build') {
        if (!$ValidationReport) { throw 'Falta informe de validación del código exacto.' }
        $Arguments+=@('--validation',$ValidationReport)
    }
    & $PythonExe @Arguments
    if ($LASTEXITCODE -ne 0) { throw 'Entradas de compilación no válidas.' }
    if ($Mode -eq 'Check') { return }
    if (!$DistributionDir) { throw 'Seleccione carpeta de distribución nueva.' }
    if ((Test-Path $DistributionDir) -and (Get-ChildItem -LiteralPath $DistributionDir -Force)) { throw 'La distribución ya contiene archivos; no se sobrescribe.' }
    $env:MRS_BUILD_MODELS=(Resolve-Path $ModelsDir).Path
    $env:MRS_ENGINE_MANIFEST=$Manifest
    & $PythonExe -m PyInstaller --clean --noconfirm --distpath $DistributionDir --workpath (Join-Path $Stage 'work') (Join-Path $PSScriptRoot 'MRS.spec')
    if ($LASTEXITCODE -ne 0) { throw 'No se completó la aplicación autocontenida.' }
    & $PythonExe $Support --distribution (Join-Path $DistributionDir 'MRS-Speech-Analytics') --inventory-output (Join-Path $DistributionDir 'bundle_inventory.json')
    if ($LASTEXITCODE -ne 0) { throw 'La distribución no contiene todos los componentes offline.' }
} finally {
    $env:MRS_BUILD_MODELS=$OldModels
    $env:MRS_ENGINE_MANIFEST=$OldManifest
    if (Test-Path $Stage) { Remove-Item -LiteralPath $Stage -Recurse -Force }
}
