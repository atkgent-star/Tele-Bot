# ML preprocessing integrity — implementation record

Goal: fit each candidate's preprocessing on training data only, evaluate on isolated data, bind model and preprocessing artifacts, and preserve the current champions until replacements pass verification.

- Reset categorical maps and PCA for each training fit. Transform validation and holdout without fitting.
- Split by whole days and keep each fold's preprocessing state isolated. Train final candidates on earlier days and reserve later days for validation.
- Disable model-weight warm starts until model and preprocessing provenance can both be verified.
- Bind new model weights, encode maps and PCA with a versioned, hashed manifest. Snapshot legacy model hashes so the existing selection remains eligible under the existing audit and quarantine gates.
- Run M1 Match2 with strictly chronological walk-forward folds in `.abi_cache/tmp`, post-promote hooks disabled and the last 90 days reserved for independent inference and audit.
- Only replace a champion after the candidate passes independent audit, inference verification and applicable risk gates; zero trades or incomplete walk-forward folds are not certification.

Implementation evidence and acceptance criteria are tracked in `docs/planning/requirement-contract-ml-preprocessing-integrity.json`.
