# FACTORA Phase 5: Google Colab training guide

## What is ready

The local package builder verifies the existing Phase 3 splits do not share
group IDs and creates one upload file:

`data\colab_upload\factora_phase5_training.zip`

The ZIP contains `backend\train_dl.py`, `backend\requirements-dl.txt`, the
three exact Phase 3 split CSVs, the Phase 4 `models\ml_metrics.json` baseline,
and a SHA-256 manifest. It does not contain raw Kaggle CSVs or model weights.
The notebook is a separate file:

`notebooks\04_distilbert_training.ipynb`

Generate or refresh the package from the project root:

```powershell
.\.venv\Scripts\python.exe backend\package_colab.py
```

## Upload the notebook and training package

1. Open [Google Colab](https://colab.research.google.com/) and sign in.
2. Select **File > Upload notebook**. Browse to
   `notebooks\04_distilbert_training.ipynb` in this FACTORA project.
3. Open [Google Drive](https://drive.google.com/). Click **New > File upload**.
   Select `data\colab_upload\factora_phase5_training.zip` and let the upload
   finish. Keep the ZIP at the top level of **My Drive**; do not rename it or
   put it inside another folder.
4. In Colab, select **Runtime > Change runtime type**, set **Hardware
   accelerator** to **T4 GPU** (or another GPU if offered), then click
   **Save**.
5. Run the notebook code cells in order. The first cell installs
   Transformers/Safetensors and checks that CUDA is available. The next cell
   asks for Drive access; select the same Google account that owns the ZIP and
   approve the request.

## Cells and expected output

1. **Install and check GPU:** prints the PyTorch version, `CUDA available:
   True`, and the GPU name. If it says False, stop and select a GPU runtime,
   then rerun the cell.
2. **Mount Drive and verify package:** prompts for Drive authorization, extracts
   the upload ZIP into temporary Colab storage, prints the actual train,
   validation, and test row/label counts, and confirms the existing Phase 4
   selected model. The expected split sizes are 31,248 / 3,906 / 3,907; the
   script independently checks that group IDs do not overlap.
3. **Train:** prints the command and then per-epoch training loss, validation
   loss, validation macro F1/accuracy, and elapsed seconds. It may take a while;
   Colab's GPU availability and session limit affect the runtime. No particular
   score is expected or assumed. The first run downloads the public pretrained
   `distilbert/distilbert-base-uncased` checkpoint.
4. **Read evaluation:** displays measured validation/test metrics, calibration
   values, the validation-based model recommendation, and generated charts.
   Test metrics are calculated only after the validation-selected checkpoint
   is fixed; they are not used to tune or select a model.
5. **Sample inference:** prints a demonstration prediction and its two class
   probabilities. This example is illustrative, not a fact-check or a model
   performance result.
6. **Download model bundle:** creates `factora-distilbert.zip`, saves a copy
   under `My Drive\FACTORA\`, and triggers a browser download. The bundle
   includes the trained model, tokenizer, measured metrics, report, history,
   and charts, but omits the large temporary optimizer checkpoint.

## If Colab disconnects

The script writes model and optimizer checkpoints to
`My Drive\FACTORA\models\distilbert\` after completed epochs. Reconnect to a
GPU runtime, rerun the install/GPU check and Drive/package setup cells, then
rerun the training cell. Its `--resume` flag restores the most recent completed
epoch, optimizer, scheduler, and random-number-generator state. Keep the Drive
output folder and its checkpoint files intact while resuming.

## After training: local integration

When Colab downloads `factora-distilbert.zip`, leave it in your Windows
Downloads folder. From the FACTORA project root, create the destination and
extract it:

```powershell
New-Item -ItemType Directory -Force .\models\distilbert | Out-Null
Expand-Archive -LiteralPath "$HOME\Downloads\factora-distilbert.zip" -DestinationPath ".\models\distilbert" -Force
```

Then verify that `models\distilbert\config.json`,
`model.safetensors`, tokenizer files, `dl_metrics.json`, and
`distilbert_report.md` exist. Run:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_distilbert_integration.py" -v
.\.venv\Scripts\python.exe -c "from backend.dl_predictor import predict_news_with_fallback; print(predict_news_with_fallback(headline='A sample headline', article='A sample article body.'))"
```

The completed run is Phase 5 complete when `dl_metrics.json`/report output,
local model loading, inference tests, classical-model comparison, and project
documentation are all verified.
