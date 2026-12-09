param(
    [Parameter(Mandatory=$true)][string]$ModelsDir,
    [Parameter(Mandatory=$true)][string]$FrozenSource,
    [Parameter(Mandatory=$true)][string]$RegressionXml,
    [Parameter(Mandatory=$true)][string]$OutputDir,
    [string]$ModelProvenance,
    [string]$PythonExe='python',
    [string]$IsccPath='C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
)
$ErrorActionPreference='Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Se requiere Windows nativo x64.' }
if (Test-Path $OutputDir) { throw 'Seleccione una carpeta de candidato nueva.' }
$Repo=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$App=Join-Path $Repo 'proyecto\MRS_Speech_Analytics_v3.6.19_Revision'
$Support=Join-Path $PSScriptRoot 'candidate.py'
$Stage=Join-Path ([IO.Path]::GetTempPath()) ('MRS-candidate-'+[guid]::NewGuid().ToString('N'))
$OldModels=$env:MRS_BUILD_MODELS
$OldManifest=$env:MRS_ENGINE_MANIFEST
New-Item -ItemType Directory -Path $Stage | Out-Null
try {
    New-Item -ItemType Directory -Path $OutputDir | Out-Null
    $Manifest=Join-Path $Stage 'engine_source_manifest.json'
    $Report=Join-Path $OutputDir 'candidate-validation.json'
    & $PythonExe $Support prepare --frozen $FrozenSource --junit $RegressionXml --models $ModelsDir --manifest $Manifest --report $Report
    if ($LASTEXITCODE -ne 0) { throw 'Candidato bloqueado: entradas o regresion invalidas.' }
    $env:MRS_BUILD_MODELS=(Resolve-Path $ModelsDir).Path
    $env:MRS_ENGINE_MANIFEST=$Manifest
    & $PythonExe -m PyInstaller --clean --noconfirm --distpath $OutputDir --workpath (Join-Path $Stage 'work') (Join-Path $PSScriptRoot 'MRS.spec')
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller no completo el candidato.' }
    $Bundle=Join-Path $OutputDir 'MRS-Speech-Analytics'
    $Arguments=@($Support,'seal','--bundle',$Bundle,'--report',$Report)
    if ($ModelProvenance) { $Arguments+=@('--provenance',$ModelProvenance) }
    & $PythonExe @Arguments
    if ($LASTEXITCODE -ne 0) { throw 'Inventario o herramientas administrativas incompletos.' }
    $Version=(& $PythonExe -c 'import sys; sys.path.insert(0,sys.argv[1]); from app.config.release import APP_VERSION; print(APP_VERSION)' $App)
    if ($LASTEXITCODE -ne 0) { throw 'Version no disponible.' }
    & $IsccPath '/DCandidateBuild=1' "/DReleaseVersion=$Version" "/DDistributionDir=$Bundle" "/O$OutputDir" (Join-Path $PSScriptRoot 'MRS.iss') 2>&1 | Tee-Object -FilePath (Join-Path $OutputDir 'inno-build.log')
    if ($LASTEXITCODE -ne 0) {
        $Reason=((Get-Content (Join-Path $OutputDir 'inno-build.log') -Tail 12) -join "`n").Replace('%','%25').Replace("`r",'%0D').Replace("`n",'%0A')
        Write-Output "::error title=Inno candidate compilation::$Reason"
        throw 'Inno Setup no completo el candidato.'
    }
    & $PythonExe $Support portable --bundle $Bundle --inventory (Join-Path $OutputDir 'candidate-inventory.json') --output (Join-Path $OutputDir 'MRS-Speech-Analytics-Candidato-r72-Portable.zip')
    if ($LASTEXITCODE -ne 0) { throw 'ZIP portable no verificado.' }
} finally {
    $env:MRS_BUILD_MODELS=$OldModels
    $env:MRS_ENGINE_MANIFEST=$OldManifest
    if (Test-Path $Stage) { Remove-Item -LiteralPath $Stage -Recurse -Force }
}
