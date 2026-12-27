# Kinweave

A private, local family tree editor for tracing pedigree relationships and comparing incomplete records.

![Synthetic family in the local workbench](docs/media/pedigree.png)

The example family includes two documented kinship routes between Juniper Vale and Elodie Wren. Expand the first-cousin and second-cousin entries to see each branch. Remove the disputed link and answer an evidence question. The candidate weights change and the assessment abstains.

```sh
npm ci --no-audit --no-fund
cargo fetch --locked
make tree-demo
```

Open [the local workbench](http://127.0.0.1:8765). Use Rust 1.88 or newer, Node 22 or newer and Python 3.11 or newer. The workspace stays in the current browser profile. Switch between biological and social parentage, edit facts and links, undo or branch a revision, restore a private backup, and import the documented subset of GEDCOM 7.

Run `make pedigree` for a noninteractive walkthrough, `make test` for native and statistical controls, and `make browser` for the browser workflows. Research setup and full commands are in the [runbook](docs/RUNBOOK.md).

[Architecture and diagrams](docs/ARCHITECTURE.md) · [Schema and GEDCOM support](docs/CONTRACTS.md) · [Research studies](docs/THESIS.md) · [Measured results](docs/RESULTS.md) · [Build status](docs/BUILD_STATUS.md)

The evidence panel uses synthetic assumptions. The weights have no validated interpretation for real cousin-degree identification. [Data and limitations](docs/DATA.md)

## Separate mathematical study

[Descending abstract path pairs](research/abstract-path-study/README.md) is an isolated Rust combinatorics experiment on built-in artificial integer labels, with no application-record adapter or real data. It includes exact ordered length populations, conditioned ordinal arithmetic, an independent literal benchmark and a reproducible offline source kit.
