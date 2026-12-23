# 0004: Prefer autorouter and qualify official chart sources before publication

The shared retriever uses autorouter WebDAV first. Providers declare chart
selection rules and parse local files; they do not fetch. A documented gap in
the mirror may be filled from the issuing national AIS only when access,
automated retrieval, effective edition and redistribution of fuel excerpts
are confirmed. A timeout, authentication error or missing permission is not a
coverage gap. No fallback transport is enabled without this evidence.

Use authorized local PDFs and synthetic fixtures to qualify parsers. Publish
normalized AD 2 facts with issuer and amendment, not verbatim chart excerpts.
Source text stays available for local inspection. Retain the existing French
VAC presentation. Never treat absent information as NIL or mix cached files
into a live build. Join by exact ICAO and use no community fuel claims.

All eight supported providers run on every release. ELNT and ELUS explicitly
omit AD 2.4. If both are retrieved and every Luxembourg record documents
that omission, the first release can have no EL markers. Retrieval errors,
unexplained empty output and loss of previously published markers still fail.
Current-cycle reruns admit amendments through the run date, not future data.
Record the later cutoff in dataset metadata without changing the AIRAC date.
