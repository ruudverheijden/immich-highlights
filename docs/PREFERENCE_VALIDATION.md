# Blind album validation

Use this development workflow to compare score-only selection and event diversity on the same scored candidates. The comparison runs offline. It leaves scoring weights, cached analysis and Immich albums unchanged. It measures personal preferences without training a model.

## Prepare a held-out window

Choose a completed album bucket that you have not used to tune the settings. Keep the candidate limit and the local selection size fixed. Record the date window and configuration privately. Use a copy of the SQLite database from that pass and its matching local thumbnails. Keep files under the ignored `review/` folder.

If you lack thumbnails, the existing `python src/export_review.py --bucket last-week` exporter downloads them from your configured Immich server. That optional step uses your API key. Check the host and database first. Export the entire bucket without a limit and leave the ordinary scored report closed until you finish rating.

From the project root, run the following command using your actual bucket and its candidate cap. Omit the cap if unknown. Adjust the database path as needed.

```sh
.venv/bin/python -m tools.validate_preferences prepare \
  --db db/scorer.db --bucket last-week --max-candidates 100
```

By default the comparison uses a minimum incoming score of 50 and a maximum drop of 5. Supply `--scoring-config scoring.toml` to use different selection bounds. Existing scores, timestamp groups, duplicate exclusions and local pick count stay fixed. Preparation checks that the original score-only picks can be recovered, including tie order. A changed or incomplete bucket may require a new complete pass.

## Rate the photos

1. Open the printed `review/study-<id>.html` in your browser. Keep its matching JSON file and thumbnails together. The order is randomized. The page hides scores, detected groups and both selections.
2. Click a star or press 1–5 to rate the outlined photo and advance. Clicking a star keeps the current photo active. Rate every photo, including similar shots. Use 1 or 2 for rejects, 3 for neutral and 4 or 5 for photos you would keep.
3. Use the same event button for photos from one occasion. Use + Feest 2 for a second party or Eigen code for a custom label. Click a selected button again to clear it. Use distinct codes for different events. Codes are case-sensitive. Leave uncertain events blank. Avoid names or places.
4. Choose **Download beoordelingen**. Save the resulting file under `review/`. Replace ID below with the shared identifier from the filenames.

```sh
.venv/bin/python -m tools.validate_preferences compare \
  review/study-ID.json review/ratings-ID.json
```

Each preparation creates a fresh study. Browser autosave is best effort. Preserve the downloaded answers to repeat a comparison. The HTML references private asset identifiers. The JSON files use shuffled positions. Keep all files private and remove downloads and browser data when finished.

## Read the comparison

- Compare mean rating, preferred photos kept, preferred photos missed and rejects at equal album size. The missed photo numbers refer to the numbered blind page. Suppressed favorites were excluded before either selector ran.
- Compare distinct manual events and the largest selected group. Check how many picks lack codes. Without annotations, zero manual events means no evidence.
- The pair counts use only photos with both manual and detected events. A false merge puts two different manual events together. A false split separates photos you grouped together. Large events contribute many pairs.
- The discovered count covers recorded candidate IDs. The scored count excludes failed analysis. Reaching the cap indicates possible truncation. It cannot establish how many photos were unseen. For a coverage check, compare a second isolated run with a higher cap and the same fixed window and library state. Review newly discovered photos separately.

Use multiple independent windows before adopting new defaults. Look for broader coverage without more rejects or lower personal ratings. Keep evaluation windows separate from future tuning examples.
