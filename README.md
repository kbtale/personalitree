# PersonaliTree

Open-source psychometric assessment, cross-platform identity discovery tree, and consented self-analysis toolkit built with Python 3.12, Django 5.1, `uv`, Playwright, and React (`@ui-sdk/react`).

## Where Things Live

- `personalitree/` - Django settings and strictly scoped Self-Analysis URL config (`/admin/` stays disabled).
- `core/` - Models, parent-child identity discovery tree, scraper, multi-provider LLM pipeline (OpenAI, Anthropic, Google, OpenRouter, Ollama), scoring engine, self-analysis core, standalone HTML/PDF report renderer, and CLI management commands.
- `banks/` - 10 public-domain and open-research psychometric instrument banks.
- `web/` - Consented Self-Analysis Web Studio (Vite + React + TypeScript + Tailwind CSS + `@ui-sdk/react`), built into `static/app/`.
- `tests/` - Pytest suite with branch coverage.

## Setup

```bash
uv sync
npm --prefix web ci
npm --prefix web run build
uv run python manage.py migrate
```

## Self-Analysis Web Studio (Consented Mode)

Start the local server and open `http://127.0.0.1:8000`:

```bash
uv run python manage.py runserver
```

The Web Studio strictly serves consented self-analysis features (zero scraping endpoints, zero target enumeration, zero burner credentials, and `/admin/` remains 404):

- **Sample Report:** Zero-setup demonstration with SVG radar charts, Jungian pole meters, RIASEC/Enneagram/DISC summaries, verified evidence quotes, and a parent-child identity discovery tree.
- **Interactive Quiz (Zero API Key):** Take any of the 10 instruments interactively with click or keyboard `1`-`5` shortcuts and get exact reverse-keyed scoring immediately.
- **Own-Writing Analysis (Ephemeral):** Paste your own writing, toggle explicit consent, and run in-memory LLM evaluation (never stored in the database) with verbatim quote verification.
- **Standalone HTML / PDF Export:** Download a zero-CDN, print-friendly HTML report from any result.

## Psychometric Framing

Self-report questionnaire scores reflect a respondent's own endorsement of published items. Text-inferred LLM evaluations are exploratory approximations derived from public or self-provided writing, not clinical diagnoses. When evidence for an item is absent, the evaluator abstains (`score: null`) and reports per-trait coverage alongside verbatim quote verification.

## Instrument Catalogue (`banks/`)

Load any instrument with `uv run python manage.py load_questionnaire banks/<file>.json` and toggle active status with `toggle_framework <slug> --active|--inactive`:

| Slug | Construct | Items | Summary Output |
| --- | --- | --- | --- |
| `ipip-big-five-50` | Big Five (Goldberg, 1992) | 50 | 5 factor averages |
| `mini-ipip6-24` | Big Six abridged (Milojev et al., 2013) | 24 | 6 factor averages |
| `oejts-1.2` | Jungian Type / MBTI equivalent (Jorgenson, 2015) | 32 | 4-letter type (e.g. `INTJ`) |
| `hexaco-60` | HEXACO Six-Factor (Ashton & Lee, 2009) | 60 | 6 factor averages |
| `sd3-27` | Short Dark Triad (Jones & Paulhus, 2014) | 27 | 3 factor averages |
| `mfq-2-36` | Moral Foundations 2 (Atari et al., 2023) | 36 | 6 foundation averages |
| `riasec-48` | Holland Codes RIASEC (Armstrong et al., 2008) | 48 | 3-letter Holland code (e.g. `IRC`) |
| `enneagram-36` | Enneagram Types 1-9 | 36 | Primary type + wing (e.g. `5w4`) |
| `disc-24` | DISC Behavioral Styles | 24 | Top 2 styles (e.g. `DC`) |
| `four-temperaments-24` | Four Temperaments | 24 | Primary-secondary (e.g. `Melancholic-Choleric`) |

## CLI Pipeline

```bash
uv run python manage.py load_questionnaire banks/mini-ipip6-24.json
uv run python manage.py add_target seed_username
uv run python manage.py run_target 1 --platforms github,dev.to,substack --max-depth 2
uv run python manage.py report_target 1
uv run python manage.py report_target 1 --html --out report.html
```

Operational commands:
- `list_targets`, `delete_target <id>`, `reset_target <id>`, `rescore_target <id>`
- `list_frameworks`, `toggle_framework <slug> --active|--inactive`
- `manage_settings list|set|delete`, `manage_burners list|add|toggle|delete`, `encrypt_burner_passwords`
- `purge_scrapes <id>`, `queue_scrape <id>`, `qcluster`
- `run_target <id> --platforms ... --categories ... --max-depth N --dry-run`

## Retention & Secrets

- `RETENTION_MODE=ephemeral` clears raw scrape text and metadata as soon as a run finishes.
- `FIELD_ENCRYPTION_KEY` encrypts `BurnerAccount` passwords at rest with Fernet.
- When `DJANGO_DEBUG=False`, `DJANGO_SECRET_KEY` must be set to a strong random value or Django refuses to boot.

## Checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run black --check .
uv run pytest
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
npm --prefix web run build
```
