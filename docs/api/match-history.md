# API: Keeping match history current

Part of the [API reference](../api.md). Paths are under `/v2` unless a section says otherwise; `/v1` keeps the frozen v1.0.0 contract (ADR 014).

## Keeping match history current

The server loads the newest `match_results_live_v*.csv` from
`datasets/processed/football_data/` at startup, falling back to the newest
`match_results_top5_v*.csv`.

It then keeps it current itself (ADR 013). Every day at `LIVE_REFRESH_HOUR`:00
local time (default 6), it downloads the season in progress and writes a new
live dataset. It then rebuilds server-side features and the goals model without
restarting. If the data is older than the last scheduled time when the server
starts, it refreshes straight away. Set `LIVE_REFRESH_HOUR=off` to turn this off, for example when working offline.

To refresh by hand instead:

```sh
uv run python -m scripts.refresh_live_dataset --confirm
```

Then restart the backend. Configure the directories with `MATCHES_DIR` and
`DATASETS_DIR`, and the leagues with `SERVED_COMPETITIONS`.
