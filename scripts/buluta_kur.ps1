# Uçtan uca buluta kurulum (yerelde Docker gerekmez).
# Ön koşul: gcloud CLI + terraform kurulu, `gcloud auth login` ve
#           `gcloud auth application-default login` yapılmış, model eğitilip ONNX'e çevrilmiş.
#
# Kullanım:  powershell -ExecutionPolicy Bypass -File scripts\buluta_kur.ps1 -Proje benim-proje-id

param(
    [Parameter(Mandatory = $true)][string]$Proje,
    [string]$Bolge = "europe-west1"
)
$ErrorActionPreference = "Stop"
$kok = Split-Path $PSScriptRoot -Parent

if (-not (Test-Path "$kok\data\modeller\stgnn.onnx")) {
    throw "ONNX model yok: önce 'python -m ikiz.model.disa_aktar' çalıştırın"
}

Write-Host "1/3 Altyapı: API'ler + imaj deposu" -ForegroundColor Cyan
terraform -chdir="$kok\infra" init -input=false
terraform -chdir="$kok\infra" apply -auto-approve -var "proje_id=$Proje" -var "bolge=$Bolge"
$depo = terraform -chdir="$kok\infra" output -raw depo

Write-Host "2/3 İmaj: Cloud Build ile oluştur ve yükle" -ForegroundColor Cyan
$etiket = (git -C $kok rev-parse --short HEAD)
$imaj = "$depo/api:$etiket"
gcloud builds submit $kok --project $Proje --region $Bolge --tag $imaj

Write-Host "3/3 Cloud Run servisi" -ForegroundColor Cyan
terraform -chdir="$kok\infra" apply -auto-approve -var "proje_id=$Proje" -var "bolge=$Bolge" -var "imaj=$imaj"
Write-Host ("Canlı adres: " + (terraform -chdir="$kok\infra" output -raw url)) -ForegroundColor Green
