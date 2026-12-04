# Dependency policy

The relationship engine is authored in Rust. Serialization uses locked serde packages. The teaching simulator, assessment and loopback service use the Python standard library. TypeScript compiles a browser app with platform DOM and storage APIs. Graphviz renders project-owned diagrams. Browser tests use Playwright. Exact versions are recorded in the lockfiles and run evidence.

Do not commit build caches, private tree exports, names from real records, raw genotype data or restricted input data. Public reference papers are cited without copying their datasets.
