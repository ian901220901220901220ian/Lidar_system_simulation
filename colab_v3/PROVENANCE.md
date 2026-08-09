# colab_v3/ provenance

- cut from commit **188570c** (2026-08-09) by `tools/make_colab_package.py`
- `simulator/` intentionally excluded: training reads pre-rendered `.npz`,
  so this package cannot re-render scenes with a different forward model.
- the dataset this is meant to train on must be rendered by the SAME commit.
  Check `data/manifest.json` before training.
