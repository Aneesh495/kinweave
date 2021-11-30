# Schema and numerical contracts

## Records

Canonical JSON trees use schema 1. IDs are unique across people, parent links, unions and facts. IDs use 1 to 80 ASCII alphanumeric characters or underscore, dot, colon and hyphen. Dates use Gregorian YYYY, YYYY-MM, YYYY-MM-DD or a slash-separated pair of those forms. Dates map to inclusive intervals. An overlap leaves the record possible. Impossible ordering fails validation for accepted biological, legal and adoptive parent edges. Disputed claims can preserve inconsistent evidence.

Edges point from child to parent. Biological includes accepted biological records. Social includes accepted biological, legal, adoptive, foster and step records. Unspecified links require manual attribution. Two biological parent slots are modeled. Named alternative groups are exclusive for each child. Rejected records and unknown options stay outside projected ancestry. [Schema](../src/model.rs), [projection](../src/graph.rs), [scenarios](../src/scenarios.rs).

## Interchange

| GEDCOM 7 surface | Import | Mapped export |
| --- | --- | --- |
| INDI NAME, primary birth/death DATE, birth PLAC | Parsed when supported | Normalized text and Gregorian dates |
| FAM HUSB/WIFE/CHIL with matching FAMC | Individual attribution disputed by default | One family per supported parent link |
| PEDI BIRTH, ADOPTED, FOSTER | Kind hints, with single-parent PROVEN opt-in | Supported kind |
| Missing PEDI, family-wide ambiguity, CHALLENGED | Disputed | Explicit status when representable |
| DISPROVEN | Rejected | DISPROVEN |
| MARR with two partners | Imported union and optional date | Accepted unions |
| Unsupported tags, date forms, source structures, media | Original text retained | Omitted in mapped export |

Mapped export can split a family into several entries, changes external record IDs and can omit custom facts and sources. JSON export preserves current editable tree. The preserved GEDCOM file contains the original imported UTF-8 text decoded by the browser. GEDZIP and binary inputs are outside the supported surface. [Interchange source](../src/gedcom.rs).

IndexedDB schema 2 stores revisions, parent indexes and an active cursor owned by a version token. A schema-1 tree migrates on first read. An earlier schema-2 revision with no parent index uses its previous chronological entry. Edits create a branch after restore. Revision storage is capped at 100 entries or 28 MiB. Current tree JSON export contains the current revision. Workspace backup export contains version history. Restoration validates every revision before replacing the private workspace. [Persistence source](../web/src/store.ts).

## Runtime limits

Native limits include 4 MiB per JSON request, 2 MiB per GEDCOM, 20,000 records, 24 ancestry edges per side, 24,000 path expansions per side, 72,000 comparisons, 128 traces and 1,000 relevant people for kinship. Estimates use binary64. Questions use normalized probability masses. Centimorgans are 100 times simulated Morgan length. Simulated segment totals use union coverage over a 7 cM threshold. [Projection](../src/graph.rs), [coefficient](../src/coefficient.rs), [simulation](../kinweave/inheritance.py).

Biological alternative scenarios report a minimum and maximum pedigree kinship across distinct valid assignments. The range is exact for the declared alternatives only when all valid assignments were enumerated and all their coefficients were computed. A bounded search reports an observed range. Both use the same unrelated-founder treatment of unfilled parent slots. The range has no probability or confidence interpretation. Social scenarios omit inheritance coefficients. [Alternative graph search](../src/scenarios.rs), [coefficient](../src/coefficient.rs).
