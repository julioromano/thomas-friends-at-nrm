# AGENTS.md

## Project intent

Build and maintain a Python tool that links Thomas & Friends character basis models to rolling stock records in the National Railway Museum (York) collection.

## Current implementation status

- Fandom API access is implemented via `FandomApiClient`.
- NRM/Science Museum Group API access is implemented via `NrmApiClient`.
- Matching logic is implemented in `ThomasNrmMatcher` using RapidFuzz.
- CLI entrypoint exists as `ttte-nrm-match`.
- Unit tests replace real APIs with fakes and validate parsing/matching behavior.

## Core assumptions

- Thomas data source: `https://ttte.fandom.com/api.php` (MediaWiki Action API).
- NRM data source: `https://collection.sciencemuseumgroup.org.uk/search`.
- Fandom train list default category: `Category:Thomas & Friends characters`.
- Basis values are parsed from page wikitext fields matching `| basis... = ...`.
- NRM rolling stock query is filtered by museum (`NRM`) and category (`Locomotives and rolling stock`).

## Architecture

- `src/ttte_nrm_matcher/models.py`
  - Dataclasses: `CharacterBasis`, `RollingStockItem`, `MatchResult`.
- `src/ttte_nrm_matcher/fandom_api.py`
  - Category listing pagination.
  - Per-page wikitext fetch.
  - Basis extraction and wiki-markup cleanup.
- `src/ttte_nrm_matcher/nrm_api.py`
  - Paginated collection search fetch.
  - Rolling stock item parsing + de-duplication by item id.
- `src/ttte_nrm_matcher/matcher.py`
  - `ThomasNrmMatcher` orchestration.
  - Fuzzy scoring with `token_set_ratio`, `partial_ratio`, and `WRatio`.
  - Threshold filtering and best-match de-duplication.
- `src/ttte_nrm_matcher/cli.py`
  - CLI args for threshold, output path, output format.

## How to run

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m unittest discover -s tests -p "test_*.py"
RUN_LIVE_API_TESTS=1 PYTHONPATH=src python -m unittest tests.test_live_apis

PYTHONPATH=src python run_match.py --output matches.csv --format csv --threshold 65
```

## Quality gates

- Keep code Python 3.14-compatible.
- Keep public interfaces typed and PEP-8 compliant.
- Maintain test isolation from external APIs.
- Avoid hard-coding behavior that depends on unstable wiki formatting; parsing should remain defensive.

## Recommended next improvements

- Add retry/backoff for HTTP requests.
- Add CLI flags for category override and NRM query filter tuning.
- Improve basis normalization (e.g., expand known rail class aliases).
- Add structured logging and optional debug output.
- Add snapshot tests for real API payload shapes to detect contract drift.
