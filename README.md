# Neck of the Woods Historical Shows

Static archive app for browsing and searching historical Neck of the Woods event listings, artwork, dates, and extracted artists.

## What this project does

- Fetches the public Squarespace event archive from `www.neckofthewoods.co.nz`
- Builds a searchable static app in `output/`
- Exports machine-readable data as CSV and JSON
- Supports manual review and correction of older ambiguous artist listings

## Project structure

- `extract_notw_archive.py`: Rebuilds the app and archive datasets
- `output/index.html`: Generated static web app
- `output/notw_events.csv`: Generated event data
- `output/notw_events.json`: Generated event data
- `manual_curation_2015_2016.csv`: Review workbook for unresolved older rows
- `manual_curation_2015_2016_import_template.csv`: Merge-ready corrections template
- `apply_manual_corrections.py`: Applies approved corrections to the archive data
- `report_unresolved_curation.py`: Reports unresolved 2015-2016 rows
- `run_full_update.py`: Runs corrections + unresolved reporting in one step
- `assets/notw-serval-logo.png`: Bundled logo used by the app

## Local rebuild

```bash
python3 extract_notw_archive.py
```

This regenerates the app and output files in `output/`.

## Manual review workflow

1. Review unresolved rows in `output/manual_curation_2015_2016.csv`
2. Fill confirmed artist corrections into `output/manual_curation_2015_2016_import_template.csv`
3. Set `apply_update` to `yes` for rows you want to merge
4. Apply and refresh reports:

```bash
python3 run_full_update.py
```

## Deploying to Vercel

This repo is configured for GitHub-to-Vercel deployment using `vercel.json`.

### Option 1: Deploy from the Vercel dashboard

1. Push this folder to a GitHub repository
2. In Vercel, click **Add New Project**
3. Import the GitHub repository
4. Leave the project root as the repo root
5. Vercel will use:
   - Build Command: `python3 extract_notw_archive.py`
   - Output Directory: `output`
6. Deploy

### Option 2: Deploy from the CLI

```bash
vercel
vercel --prod
```

Run those commands from this project directory:

```bash
cd /Users/jonahmerchant/Documents/Playground/notw_archive
```

## Notes

- The build fetches live public event data from the venue website during deployment
- If the source site structure changes, `extract_notw_archive.py` may need updates
- Generated files in `output/` are intentionally kept in the project because they are the deployable site output
