# Methodology

Formulas, conventions and known limitations. Each section is filled in as its step is built.

| Section | Step | Status |
| --- | --- | --- |
| [Data sources, validation and versioning](docs/DATA.md) | 1 | Done |
| Regime classification | 2 | Not started |
| Portfolio construction | 3 | Not started |
| Back-test mechanics | 4 | Not started |
| Risk measures | 5 | Not started |
| Attribution | 6 | Not started |
| Reconciliation | 7 | Not started |
| AI analyst and tools | 8 | Not started |
| Evaluation | 9 | Not started |

## Conventions (fixed in Step 0)

- Returns are simple returns aggregated across assets and compounded geometrically across time.
- Annualisation uses 252 trading days.
- All parameters live in `plab/config.py` and are described in `PRINCIPLES.md`.
