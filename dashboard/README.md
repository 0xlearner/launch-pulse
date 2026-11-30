# launch-pulse dashboard

[Evidence](https://github.com/evidence-dev/evidence) (open-source framework, static build) pages in `pages/`,
reading the Parquet snapshot in `snapshot/` through the DuckDB source in `sources/launch_pulse/`.

```bash
make snapshot        # refresh snapshot/ from your local warehouse (after `make transform`); aggregates only
make dashboard-dev   # live-reload dev server
make dashboard       # static build in dashboard/build (what GitHub Pages serves)
```

`pull-marts` (`uv run launch-pulse pull-marts`) downloads the latest export from R2 into `snapshot/` instead;
`.github/workflows/pages.yml` does that when the repository variable `DASHBOARD_FROM_R2=true`.

Colours: Reddit is always categorical slot 1 (blue) and TikTok slot 2 (orange), set with `seriesColors` so a
filter never repaints a platform. The palette in `evidence.config.yaml` is validated for colour-vision
deficiency in light and dark mode; every chart has a table next to it.
