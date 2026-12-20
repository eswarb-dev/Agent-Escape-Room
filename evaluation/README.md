# Evaluation artifacts

The Phase 6 implementation lives in `app/evaluation`. Runtime benchmark output
is written below the ignored `results/benchmarks/` directory and must contain
only sanitized artifacts. This directory documents the artifact boundary; it
does not contain committed model results.

Operational commands:

```powershell
python -m app.evaluation.cli --list
python -m app.evaluation.cli --profile standard --dry-run
python -m app.evaluation.cli --profile smoke --execute
python -m app.evaluation.cli --status BENCHMARK_ID
python -m app.evaluation.cli --report BENCHMARK_ID
python -m app.evaluation.cli --resume BENCHMARK_ID
```
