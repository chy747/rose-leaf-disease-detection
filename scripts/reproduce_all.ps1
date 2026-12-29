param(
    [Parameter(Mandatory = $true)][string]$DatasetRoot,
    [string]$ArtifactsDir = "artifacts",
    [ValidateSet("auto", "cpu", "cuda")][string]$Device = "cuda",
    [ValidateSet("full", "neck-only")][string]$TrainMode = "full",
    [int]$EpochsWarmup = 5,
    [int]$EpochsFinetune = 25,
    [int]$BatchSize = 32,
    [int]$Seed = 42
)
# End-to-end reproduction script for the rose leaf disease detection system.
# Every output is written under $ArtifactsDir; no machine-specific path is hardcoded in sources.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$art = Join-Path $root $ArtifactsDir
$logs = Join-Path $art "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

function Invoke-Step([string]$name, [scriptblock]$block) {
    Write-Host "[STEP] $name" -ForegroundColor Cyan
    & $block
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[FAILED] $name exit=$LASTEXITCODE" -ForegroundColor Red
        exit $LASTEXITCODE
    }
}

Invoke-Step "1/12 构建 C11 引擎 (ISO C11 -Wpedantic -Wvla -Werror)" {
    & powershell -NoProfile -ExecutionPolicy Bypass -File "$PSScriptRoot\build.ps1" *> "$logs\build.log"
}

Invoke-Step "2/12 prepare-data (多源隔离/归一/去重/同源聚类/7:1:2/仅训练集5x)" {
    python -u -m rose_detect prepare-data --dataset-root $DatasetRoot --out-dir "$art\work_data" --seed $Seed --ratios 0.7 0.1 0.2 --aug-factor 5 1> "$logs\prepare_data_cli.json"
}

Invoke-Step "3/12 train-encoder (ConvNeXt-Tiny + Projection Neck, ArcFace+SupCon)" {
    python -u -m rose_detect train-encoder --dataset-root $DatasetRoot --manifest "$art\work_data\split_manifest.csv" --out-dir "$art\train_encoder" --seed $Seed --device $Device --train-mode $TrainMode --epochs-warmup $EpochsWarmup --epochs-finetune $EpochsFinetune --batch-size $BatchSize 1> "$logs\train_encoder_cli.json" 2> "$logs\train_encoder_cli.err"
}

Invoke-Step "4/12 extract-features (deep-trained 256 / deep-frozen 768 / traditional 64)" {
    python -u -m rose_detect extract-features --dataset-root $DatasetRoot --manifest "$art\work_data\split_manifest.csv" --track all --out-dir "$art\features" --encoder-ckpt "$art\train_encoder\models\metric_encoder_convnext_tiny.pt" --device $Device --batch-size 64 1> "$logs\extract_features_cli.json"
}

Invoke-Step "5/12 validate (VAL grid search K x beta)" {
    python -u -m rose_detect validate --feature-bank "$art\features\deep_trained\features_deep_trained256.bin" --k-grid 1 3 5 7 9 11 15 --beta-grid 0.0 0.5 --out-dir "$art\validate" 1> "$logs\validate_cli.json"
}

$validate = Get-Content "$art\validate\validate_summary.json" -Raw | ConvertFrom-Json
$k = [int]$validate.best.k
$beta = [double]$validate.best.beta
Write-Host "[INFO] VAL best: K*=$k beta*=$beta accuracy=$($validate.best.accuracy) macro_recall=$($validate.best.macro_recall)"

Invoke-Step "6/12 exp1-features (traditional64 vs frozen768 vs trained256 vs no-aug)" {
    python -u -m rose_detect exp1-features --trad-bank "$art\features\traditional\features_traditional64.bin" --deep-frozen-bank "$art\features\deep_frozen\features_deep_frozen768.bin" --deep-trained-bank "$art\features\deep_trained\features_deep_trained256.bin" --k $k --beta $beta --out-dir "$art\exp1" 1> "$logs\exp1_cli.json"
}

Invoke-Step "7/12 exp2-structures (verify-equiv + native 3-trial bench)" {
    python -u -m rose_detect exp2-structures --deep-trained-bank "$art\features\deep_trained\features_deep_trained256.bin" --k $k --beta $beta --leaf-size 16 --out-dir "$art\exp2" 1> "$logs\exp2_cli.json"
}

$row = Import-Csv "$art\work_data\split_manifest.csv" | Where-Object { $_.split -eq "TEST" } | Sort-Object { [int]$_.sample_id } | Select-Object -First 1
$img = Join-Path $DatasetRoot ($row.rel_image_key -replace "/", "\")

Invoke-Step "8/12 predict-one (online single image, path stripped) + compare-modes" {
    python -u -m rose_detect predict-one --image $img --encoder-ckpt "$art\train_encoder\models\metric_encoder_convnext_tiny.pt" --train-bank "$art\features\deep_trained\features_deep_trained256.bin" --scaler "$art\validate\scaler.bin" --k $k --beta $beta --retrieval-mode balltree --compare-modes --trace-out "$art\predict_one\trace_one.json" --figure-out "$art\predict_one\fig3_single_prediction.png" --out-json "$art\predict_one\pred_one.json" 1> "$logs\predict_one_cli.json"
}

Invoke-Step "9/12 predict-batch (TEST 490 + CM verification + ConfusionGraph + 20 online/offline checks)" {
    python -u -m rose_detect predict-batch --feature-bank "$art\features\deep_trained\features_deep_trained256.bin" --manifest "$art\work_data\split_manifest.csv" --k $k --beta $beta --retrieval-mode balltree --out-dir "$art\predict_batch" --verify-online-subset 20 --dataset-root $DatasetRoot --encoder-ckpt "$art\train_encoder\models\metric_encoder_convnext_tiny.pt" 1> "$logs\predict_batch_cli.json"
}

Invoke-Step "10/12 export-evidence + acceptance_check" {
    python -u -m rose_detect export-evidence --out-dir "$art\evidence" --deep-trained-bank "$art\features\deep_trained\features_deep_trained256.bin" --sample-id $row.sample_id --e-dist 2.0 1> "$logs\export_evidence_cli.json"
}
python -u scripts\acceptance_check.py --dataset-root $DatasetRoot --artifacts $ArtifactsDir
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Invoke-Step "11/12 eval_improvements (leaf-size sweep + TTA / cross-track fusion probe)" {
    python -u scripts\eval_improvements.py --dataset-root $DatasetRoot --artifacts $ArtifactsDir --out "$art\optimization" 1> "$logs\eval_improvements.log" 2> "$logs\eval_improvements.err"
}

Invoke-Step "12/12 build_report (offline single-file HTML dashboard)" {
    python -u scripts\build_report.py --artifacts $ArtifactsDir --out "$art\report\dashboard.html" 1> "$logs\build_report.log"
}

Write-Host "ALL DONE. See $art\acceptance\acceptance_report.json" -ForegroundColor Green
