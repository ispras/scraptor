# Paper analysis

## 1. Download the artifacts

Download the [job artifacts](https://nextcloud.ispras.ru/index.php/s/HKfrHsbNBiaB3ay) accompanying the paper and extract the numbered job directories into `artifacts/` at the repository root.

```text
artifacts/
  13568/
    seed_1/
      run_1/
    seed_2/
      run_1/
    seed_3/
      run_1/
    ...
```

The notebooks read the fixed job IDs in [job_ids.json](job_ids.json) and use only the numbered directories. To read the archive elsewhere, set `SCRAPTOR_ARTIFACTS_DIR` before starting Jupyter.

## 2. Choose a notebook

- **Benchmark results** (`*_res.ipynb`) compare the methods on each dataset using archived metrics.
- **Refinement and voting ablations** (`scraptor_ablation_*.ipynb`) compare refinement stages and XPath voting methods. Recomputing Self-Agreement F1 requires local datasets.
- **Identification ablations** (`scraptor_identification_ablation_*.ipynb`) compare text-node IDs and copied text values using archived metrics.

To recompute Self-Agreement F1 in the refinement and voting ablations, prepare the [Hugging Face datasets](../data/README.md) at the paths below.

| Dataset | Default path | Override |
| --- | --- | --- |
| SWDE | `datasets/swde` | `SCRAPTOR_SWDE_PATH` |
| Extended SWDE | `datasets/extended-swde` | `SCRAPTOR_EXTENDED_SWDE_PATH` |
| NewsXLM | `datasets/newsxlm` | `SCRAPTOR_NEWSXLM_PATH` |

Dataset paths are relative to the repository root unless they are absolute. The notebooks cache recomputed Self-Agreement F1 results in `artifacts/<dataset>_<variant>_self_agreement_f1/` by default.

## 3. Run the notebooks

From the repository root, install the analysis (Jupyter) dependencies.

```sh
uv sync --locked --inexact --extra analytics
```

Open a notebook and run its cells.
