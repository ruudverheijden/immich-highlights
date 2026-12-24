# Reporting a security issue

Use a private maintainer channel or GitHub private vulnerability reporting when available. If no private channel is listed, request one without disclosing sensitive details in a public issue.

Include the revision or image digest, environment, affected behavior, impact and minimal steps using synthetic data. Omit keys, server addresses, private photos, EXIF, database copies and raw logs.

If an API key may have reached an unintended host, stop scheduled runs and revoke or rotate the affected key in Immich. Confirm the effective destination with dummy values before restoring access. Review [privacy](docs/PRIVACY.md) and [recovery](docs/OPERATIONS.md).
