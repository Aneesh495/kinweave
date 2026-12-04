# Execution walkthroughs

## Two collateral paths

Run `make pedigree` or open the synthetic sample and compare Juniper Vale and Elodie Wren. Expand the two labels. Iona and Silas connect a first-cousin branch. Hollis connects a second-cousin branch. Open the disputed record and remove it. Both accepted labels persist. Open Evidence review, answer one question and compare the weights. The model abstains. [Runnable CLI](../kinweave/walkthrough.py), [browser proof](../tests/browser/workspace.spec.mjs), [algorithm](../src/graph.rs).

## Private import and restore

Import a GEDCOM 7 file you may store and confirm permission. Inspect disputed edges in People & records. The explicit import opt-in accepts proven, typed single-parent links. Export mapped GEDCOM for interchange, preserved originals for unknown fields and JSON for backup. Erase and restore the JSON file. [Parser](../src/gedcom.rs), [UI](../web/src/main.ts), [browser check](../tests/browser/workspace.spec.mjs).

## Invalid date recovery

Open Add person and enter 1900-02-29. The validator rejects it. The edit remains open. Correct the date to 1904-02-29, save, reload and confirm the people count. [Calendar](../src/model.rs), [dialog](../web/src/forms.ts), [browser check](../tests/browser/workspace.spec.mjs).

## Merge and split

Use Find duplicate candidates, inspect the references to move and confirm the merge. In Revision history restore the pre-merge revision to split the records. An edit from that revision creates a branch. [Merge](../src/edit.rs), [branching history](../web/src/store.ts).

## Rehashed failure evidence

Run `make acceptance PROFILE=quick RUN_ID=<unique-id>`. The controls copy the run, replace a file and refresh ordinary hashes for semantic mutations. A false ancestor must fail replay with a fresh hash. [Controls](../kinweave/controls.py), [verification](../kinweave/verify.py).
