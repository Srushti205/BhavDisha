# BhavDisha (भावदिशा) — Small-Load Mandi Decision Engine

Problem statement **AG-05: Farm-to-Market Price Intelligence & Market Linkage**.
PICT TechFiesta'27, Round 1. Team PestoPasta (`DMAG384_PestoPasta`).

BhavDisha tells a small onion farmer which mandi leaves the most cash in hand after
the whole pickup rent, travel loss, loading, weighing, and mandi commission are paid.
It returns one of four verdicts: **Clear Winner**, **Likely Winner**,
**Too Close to Call**, or **Call Mandi Before Leaving**.

Round 1 scope: onion end-to-end. Tomato is a JSON crop profile only.
Prototype mandis: Pimpalgaon Baswant, Lasalgaon, Yeola, Pune.

## Repository layout

```
backend/
  engine/          pure Python decision engine, no web imports
    cash.py        whole-truck cash, break-even price, Q_min, freight modes
    variety_gate.py  Exact / Close / Mismatch / Unknown variety states
    freshness.py   market calendar, trading-day gap, V80, 7-day trend, win-rate
    activity.py    arrivals indicator, no synthetic demand
    verdict.py     strict 4-gate verdict, Marathi templates, 6 judge presets
    backtest.py    30-day walk-forward replay and ablations
  data/            config and text files
    marathi_templates.json   every Marathi verdict and alert string, by key
  tests/           pytest verification suite
frontend/
  src/pages/       TripSheet (Farmer View shell), EvidenceView (Judge Audit)
  src/components/farmer/   farmer UI: form, verdict card, compare, buyers
  src/components/audit/    audit UI: gate ledger, blocked rows, data audit, ablations
```

## Run it

Backend tests (from the repo root):

```bash
python -m pytest backend/tests -q
```

Frontend (from `frontend/`):

```bash
npm install
npm run dev        # dev server on http://127.0.0.1:5173
npm run build      # production build
```

## Judge Audit Mode

Open the **Judge Audit** tab. It shows five parts:

1. **Gate ledger** — Gate 1 variety match, Gate 2 freshness and V80 guard,
   Gate 3 profit lead size, Gate 4 paired win-rate. Each gate shows PASS,
   ABSTAIN, FILTERED or SKIPPED, with its numbers.
2. **Rupee ledger** — one row per mandi: km, variety state, provenance,
   price date against fetched time, spoilage, hamali and tolai, adat, truck cost,
   net cash, break-even price, V80 spread, arrivals status.
3. **Blocked rows** — mandis dropped at Gate 1, with the raw record kept.
4. **Data pipeline audit** — the `data_audit.csv` counts.
5. **Backtest and ablations** — four strategies, three rupee-regret ablations,
   and one variety-gate integrity ablation.

The page has an EN / मराठी switch.

## Marathi text

All Marathi strings live in `backend/data/marathi_templates.json`. The engine reads
them by key. `pytest` fails if a required key is missing or blank.
Wording still needs a native-speaker review before submission.

## Measured results are not in yet

The data audit panel and the backtest tables show a **Pending run** mark. Numbers
appear only after these files are generated:

- `backend/data/backtest_results.json`
- `backend/data/backtest_replay.csv`
- `backend/data/data_audit.csv`

Types are defined in `frontend/src/components/audit/evidenceData.js`.
Set each value there, or fetch it from the API later. Do not type guessed numbers.

## Demo data notice

All prices in the app are demo values from the Dindori 10-quintal Red Onion worked
example. They are not live mandi rates. Every screen marks them Demo.

## Out of scope for Round 1

No price forecasting, no ML, no photo grading, no OCR, no payments or escrow,
no logistics booking, no LLM chatbot, and no weather prediction.

## Team file ownership

| Member | Owns |
| --- | --- |
| 1 | data pipeline, `backend/main.py`, `schemas.py`, `App.tsx`, API types, mocks, dependencies |
| 2 | `backend/engine/*`, `backend/tests/*`, backtest output files |
| 3 | `frontend/src/pages/TripSheet`, `frontend/src/components/farmer/*` |
| 4 | `frontend/src/pages/EvidenceView`, `frontend/src/components/audit/*`, `backend/data/marathi_templates.json`, demo video |

`App.jsx` and the audit tab wiring in `TripSheet.jsx` were changed together with
this module so the Evidence View is reachable. Tell Members 1 and 3 before they
pull this branch.
