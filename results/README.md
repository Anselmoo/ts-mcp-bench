# Results

Two studies, one folder each, with every evaluated run.

| | Study 1 | Study 2 |
|:-|:-|:-|
| Folder | `study-1/` | `study-2/` |
| Preregistration | 10.5281/zenodo.23889782 | 10.5281/zenodo.24841401 |
| Evaluated runs | 2970 | 2862 |
| Models | 6 | 6 |
| Tasks | 55 | 53 (task set v3) |
| Conditions | no tools, shell, MCP server | no tools, shell, MCP server |
| Run files | in the folder | one archive in parts, `study-2/study2-runs.tar.xz.part-*`; `study-2/unpack.py` unpacks it |
| Checksums | `study-1/SHA256SUMS` | `study-2/runs.sha256` |
| Analysis | `study-1/analysis/` | `study-2/analysis/` (start with its `README.md`) |

`study-1/` was `results/` in release v0.1.0. Its files are unchanged, only the folder is new; paths in its own README
and reports are relative to `study-1/`.

`study-2/verify.py` recalculates the main results from the recorded scores with the Python standard library only.

`study-2/unpack.py` puts the runs into `runs/study2`: the confirmatory runs, the pilots, the schema and smoke runs,
and the plans. Machine paths and the account name are replaced by placeholders (`<HOME>`, `<B_VENV>`, `<REPO>`,
`<USER>`); `study-2/REDACTIONS.csv` lists every changed file with its sha256 before and after. Nothing else in a file is
changed, and the manifests keep the sha256 of the original transcripts. Left out are two folders without runs of their own, with working copies and
logs of the data transfer.
