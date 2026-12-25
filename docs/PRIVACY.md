# Personal data boundaries

| Surface | Data and handling |
| --- | --- |
| Immich requests | API key, search terms, metadata and previews. Check the effective host with dummy inputs first. Dry-run performs reads. |
| Temporary files | Previews normally disappear after processing. Check for leftovers after crashes. Use a separate directory for each isolated run. |
| SQLite and backups | EXIF may include location. Face details, ratings, labels, timestamps and membership can identify people. Keep copies private and limit access. |
| Logging | Routine service logs report counts, permission names and exception types. Third-party diagnostics and unexpected tracebacks can still include sensitive details. Review locally and redact before sharing. |
| Review export | Generated HTML and previews may disclose a library outside Immich access controls. Keep the export private and delete disposable copies after use. |
| Blind studies | Keep HTML, local thumbnails, snapshots, downloaded ratings and browser storage private. Use anonymous event codes. See [blind review](PREFERENCE_VALIDATION.md). |
| Test and release artifacts | Use synthetic IDs and approved fixtures. Keep real photos, .env, private TOML, databases, reviews and raw logs outside Git and build contexts. |

For a bug report use synthetic dates, example.invalid, fake keys and a small fabricated response. Record counts in place of member lists. Inspect diffs and attachments before publishing. See [security reporting](../SECURITY.md) for suspected exposure.
