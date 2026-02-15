# Thomas & Friends to NRM Matcher

This project fetches train character basis models from the Thomas & Friends Fandom wiki and tries to match them against National Railway Museum (York) rolling stock using fuzzy string matching.

## Project status

This project is now closed and retained as a one-off data extraction/matching archive.

Reason:
- In practice, basis naming in TTTE Fandom and NRM records is too semantically inconsistent for reliable traditional/fuzzy matching.
- Robust matching requires inference/reasoning (LLM-assisted or manual review), not deterministic string methods alone.

For future similar tasks, prefer an LLM-assisted entity-linking workflow over this repository's matcher output.

## What it does

1. Reads train character pages from the Fandom MediaWiki API (`https://ttte.fandom.com/api.php`).
2. Targets pages in `Category:Thomas & Friends characters` and extracts `basis` fields from infobox technical data in wikitext.
3. Fetches rolling stock entries from the Science Museum Group collection API (NRM York subset).
   - If the API is blocked (for example by CloudFront 403), it falls back to the official SMG object CSV dump.
4. Performs fuzzy matching between basis names and rolling stock titles.
5. Uses editable matcher knowledge (`matcher_knowledge.json`) for acronym expansion and exemplar aliases.
6. Exports matches as CSV or JSON.
7. Always exports intermediate JSON files for:
   - train characters with basis (`train_characters_with_basis.json`)
   - NRM rolling stock (`rolling_stock.json`)

## Requirements

- Python 3.14
- Internet access for live API calls

## Setup

```bash
python3.14 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
```

No third-party packages are required at runtime. If you want editable package installation and your environment has `setuptools` available, you can run:

```bash
pip install -e . --no-build-isolation
```

## Run

```bash
PYTHONPATH=src python run_match.py --output matches.csv --format csv --threshold 65
```

Arguments:

- `--output`: output file path (default: `matches.csv`)
- `--format`: `csv` or `json` (default: `csv`)
- `--threshold`: fuzzy score threshold 0-100 (default: `65`)
- `--refresh`: ignore cached intermediates and force fresh fetch from network

When you run the script, it writes four outputs in the same directory as `--output`:
- `train_characters_with_basis.json`
- `rolling_stock.json`
- `unmatched_characters.json`
- final matches file (`--output`)

Caching behavior:
- If `train_characters_with_basis.json` already exists, the script reuses it instead of calling Fandom again.
- If `rolling_stock.json` already exists, the script reuses it instead of calling NRM again.
- Delete either file when you want to force a fresh network fetch for that dataset.
- Or run with `--refresh` to force both datasets to be fetched again.

Matcher knowledge:
- File: `src/ttte_nrm_matcher/matcher_knowledge.json`
- You can edit acronym expansions and class exemplar aliases there without changing Python code.

Notes on NRM fallback:
- Dump fallback source: `smg_object_records_all_09_04_2025.csv` from the SMG dataset index.
- That dump does not expose a clean `museum` field, so fallback filtering uses rolling-stock categories and query text matching rather than strict NRM museum filtering.

## Test

Tests use fake API implementations and do not call external services.

```bash
python -m unittest discover -s tests -p "test_*.py"
```

Live integration tests (real APIs):

```bash
RUN_LIVE_API_TESTS=1 PYTHONPATH=src python -m unittest tests.test_live_apis
```

## Project structure

- `src/ttte_nrm_matcher/fandom_api.py`: Fandom API client and basis extraction.
- `src/ttte_nrm_matcher/nrm_api.py`: NRM/SMG API client.
- `src/ttte_nrm_matcher/matcher.py`: fuzzy matching orchestration.
- `src/ttte_nrm_matcher/matcher_knowledge.json`: editable acronym and alias knowledge base.
- `src/ttte_nrm_matcher/cli.py`: command-line entrypoint.
- `run_match.py`: direct script wrapper around the CLI entrypoint.
- `tests/`: unit tests with fakes.
