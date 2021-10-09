# Reproduction and recovery

The core needs a locked Rust build, TypeScript and Python. Browser tests also need Chromium. Research needs NumPy and Graphviz. The browser's storage origin includes the port. Use the original port when reopening a workspace. Keep private exports outside the checkout.

| Task | Command |
| --- | --- |
| Install locked build dependencies | `npm ci --no-audit --no-fund` and `cargo fetch --locked` |
| Prepare research and browser checks | `python3 -m pip install -r requirements.txt` and `npx playwright install chromium` |
| Check environment and local budgets | `make doctor` |
| Start a workspace | `make tree-demo` |
| Replay mixed synthetic pedigree | `make pedigree` |
| Verify independent exact checks | `make verify-kinship` |
| Test browser journeys | `make browser` |
| Short native benchmark | `make bench` |
| 10,000-person workload | `make stress` |
| Check rendered documentation | `make docs` |
| Package a source preview | `make release` |
| Run diagnostic end to end | `make acceptance PROFILE=quick RUN_ID=<fresh-id>` |
| Execute the full synthetic workload and record the real gate | `make acceptance PROFILE=full RUN_ID=<fresh-id>` |
| Require complete acceptance | `make verify EVIDENCE=<run-directory>` |
| Verify the executed synthetic portion | `python3 -m kinweave.verify <run-directory> --allow-blocked` |

For isolated stages use `make simulate SIM_OUT=<fresh-folder> PROFILE=full`, `make train SIM_OUT=<same-folder>`, and `make calibrate SIM_OUT=<same-folder>`. Resume interrupted fitting with `python3 -m kinweave.learn <same-folder> --resume`. Checkpoints hold RNG, optimizer, current epoch, scheduler config and a data hash. Keep failed evidence and use a new run ID for a new campaign.

Verify in the exact source checkout identified in SOURCE_INPUTS.json. Runs retain environment, commands, resource samples, browser screenshots and traces, families, pairs, models, held-out distributions and surveys, rejection results, and acceptance status. Full acceptance remains blocked by the real panel. The diagnostic profile has no full acceptance role.

When an edit fails validation, correct the invalid field or cancel. When a second tab changed the tree, reload before editing. To back up, export a private JSON tree and verify restoration in a fresh profile before erasing. Browser erasure removes the private revision document. Files already exported remain separate.
