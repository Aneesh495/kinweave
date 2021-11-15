# Dependency policy

The relationship engine is authored in Rust. Serialization uses locked serde packages. The teaching simulator, assessment and loopback service use the Python standard library. TypeScript compiles a browser app with platform DOM and storage APIs. Graphviz renders project-owned diagrams. Browser tests use Playwright. Exact versions are recorded in the lockfiles and run evidence.

Do not commit build caches, private tree exports, names from real records, raw genotype data or restricted input data. Public reference papers are cited without copying their datasets.

| Dependency | Distribution and license |
| --- | --- |
| Serde and Serde JSON | Cargo crates, MIT or Apache-2.0 |
| TypeScript and Playwright | npm packages, Apache-2.0 |
| NumPy | Pinned development dependency, wheel lists BSD-3-Clause, 0BSD, MIT, Zlib and CC0-1.0 |
| Graphviz | External diagram renderer, EPL-1.0 |

See Cargo.lock, package-lock.json and requirements.txt for exact pins. No external library performs pedigree traversal, synthetic recombination, estimation, questioning or semantic verification.
