param(
    [Parameter(Mandatory = $true)]
    [string]$Owner,

    [Parameter(Mandatory = $true)]
    [string]$Repo,

    [Parameter(Mandatory = $true)]
    [string]$Token,

    [Parameter(Mandatory = $true)]
    [string]$Tag,

    [string]$Name = "",
    [string]$Body = "",
    [string]$TargetCommitish = "master",
    [string]$AssetPath = "./Autosorter.exe",
    [switch]$PreRelease
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $AssetPath)) {
    throw "Asset file not found: $AssetPath"
}

$assetFile = Resolve-Path -LiteralPath $AssetPath
$assetName = Split-Path -Leaf $assetFile

if ([string]::IsNullOrWhiteSpace($Name)) {
    $Name = $Tag
}

$baseApi = "https://gitee.com/api/v5/repos/$Owner/$Repo/releases"

function Invoke-GiteeApi {
    param(
        [Parameter(Mandatory = $true)]
        [ValidateSet("Get", "Post", "Patch", "Delete")]
        [string]$Method,

        [Parameter(Mandatory = $true)]
        [string]$Uri,

        [object]$BodyObj = $null,
        [string]$ContentType = "application/json"
    )

    if ($null -ne $BodyObj -and $ContentType -eq "application/json") {
        $json = $BodyObj | ConvertTo-Json -Depth 10
        return Invoke-RestMethod -Method $Method -Uri $Uri -Body $json -ContentType $ContentType
    }

    if ($null -ne $BodyObj) {
        return Invoke-RestMethod -Method $Method -Uri $Uri -Body $BodyObj -ContentType $ContentType
    }

    return Invoke-RestMethod -Method $Method -Uri $Uri
}

Write-Host "[1/4] 查询是否已存在同名 Tag 的发行版..."
$releasesUri = "$baseApi?access_token=$Token&page=1&per_page=100"
$allReleases = Invoke-GiteeApi -Method Get -Uri $releasesUri
$release = $allReleases | Where-Object { $_.tag_name -eq $Tag } | Select-Object -First 1

if ($null -eq $release) {
    Write-Host "[2/4] 创建新发行版: $Tag"
    $createUri = "$baseApi?access_token=$Token"
    $createBody = @{
        tag_name         = $Tag
        target_commitish = $TargetCommitish
        name             = $Name
        body             = $Body
        prerelease       = [bool]$PreRelease
    }
    $release = Invoke-GiteeApi -Method Post -Uri $createUri -BodyObj $createBody
}
else {
    Write-Host "[2/4] 发行版已存在，更新标题与说明: $Tag"
    $updateUri = "$baseApi/$($release.id)?access_token=$Token"
    $updateBody = @{
        name       = $Name
        body       = $Body
        prerelease = [bool]$PreRelease
    }
    $release = Invoke-GiteeApi -Method Patch -Uri $updateUri -BodyObj $updateBody
}

Write-Host "[3/4] 检查并删除同名附件（如果存在）..."
$assetListUri = "$baseApi/$($release.id)/attach_files?access_token=$Token"
$assets = Invoke-GiteeApi -Method Get -Uri $assetListUri
$matched = @($assets | Where-Object { $_.name -eq $assetName })
foreach ($item in $matched) {
    $deleteUri = "$baseApi/$($release.id)/attach_files/$($item.id)?access_token=$Token"
    Invoke-GiteeApi -Method Delete -Uri $deleteUri | Out-Null
    Write-Host "  deleted: $($item.name)"
}

Write-Host "[4/4] 上传附件: $assetName"
$uploadUri = "$baseApi/$($release.id)/attach_files?access_token=$Token"
$form = @{ file = Get-Item -LiteralPath $assetFile }
Invoke-RestMethod -Method Post -Uri $uploadUri -Form $form | Out-Null

$releaseUrl = "https://gitee.com/$Owner/$Repo/releases/tag/$Tag"
Write-Host ""
Write-Host "Upload done."
Write-Host "Release URL: $releaseUrl"