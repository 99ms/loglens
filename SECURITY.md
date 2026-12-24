# Security

Run LogLens over HTTPS in deployed environments and set `SECURE_COOKIES=true`. The Compose default binds to loopback for local development. Change the database password, limit network access, and configure authentication throttling and network restrictions on the outer proxy where applicable. Browser sessions expire after seven days and support logout and password rotation. An ingestion key is shown at creation, applies to one project, and can be revoked.

Treat application logs and database backups as potentially sensitive. Built-in redaction handles common authorization, token, password and API key fields and text patterns. It can miss custom formats, unusual encodings, multiline values, credentials embedded in URLs, and sensitive data without a recognizable key. Changes to redaction affect newly ingested records. Use application-side filtering at the source.

Report suspected security issues privately to the repository owner through your existing contact channel. Include affected versions, impact, and diagnostic details with secrets removed.
