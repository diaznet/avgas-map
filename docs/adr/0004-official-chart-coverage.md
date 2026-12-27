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

## Source access and reuse (reviewed 24 December 2026)

Access, quotation and redistribution are separate questions. The map links
out to documents; it does not host, embed or proxy the PDFs. Record evidence
at extraction time, before throwing away the source folder or page boundaries.
Use the dated SIA chart for France and the published Austrian AD 2 index when
it matches the edition. Otherwise link to the actual authenticated Autorouter
document without credentials. Expose the page numbers even when the reader's
viewer ignores PDF fragments. A live mirror is not an archive.

| Issuer | Evidence for public reuse of fuel wording |
|---|---|
| France | [SIA, Propriété intellectuelle and Liens hypertextes](https://www.sia.aviation-civile.gouv.fr/informationslegales): unaltered public information without third-party rights may be reused with visible source and update date. Direct links are allowed, not framing. |
| Spain | [ENAIRE, §11.1 AIS](https://www.enaire.es/Aviso-legal) specifically allows reuse and redistribution of public AIS products with attribution, product/version, identified changes and no implication of endorsement. Special conditions, third-party rights and Ícaro XXI are excluded. This is not blanket clearance for all mirrored documents. §7 addresses links to www.enaire.es. |
| Germany | [DFS AIS, §§2, 8, 11](https://ais.dfs.de/pilotservice/service/information/disclaimer/disclaimer.jsp) limits automated access and requires written approval for reproduction of site content and third-party chart use. |
| Austria | [Austro Control](https://eaip.austrocontrol.at/) reserves rights and requires written consent for commercial uses. No general licence for free public republication was found. |
| Belgium and Luxembourg | [skeyes, §§2–4](https://www.skeyes.be/en/legal/terms-and-conditions) limits copying and links on www.skeyes.be. A separate grant for the joint operational AIP was not established. |
| Italy | [ENAV](https://www.enav.it/note-legali) restricts copying and deep links on its site. Personal copies are not public redistribution. No separate AIP grant was verified. |
| Switzerland | [Skybriefing](https://www.skybriefing.com/agb) limits its data to individual flight preparation and related services. No separate public republication grant was verified. |

[EUROCONTROL](https://www.eurocontrol.int/service/european-ais-database)
states that providers retain rights. [Autorouter's WebDAV guide](https://www.autorouter.aero/wiki/aip-library/)
describes retrieval, not permission to republish. Its [API terms](https://www.autorouter.aero/termsandconditions)
require an agreement for non-interactive use. Confirm the applicable agreement
for automated WebDAV use and downstream rights before expanding publication.
These are operational decisions, not legal advice.
