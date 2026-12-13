# Selected public RVC-01 evidence

These files were selected from the passing sealed private campaign. Original traces and audit JSON are byte-preserved. `provenance.json` maps each copied file to its exact original archive member and SHA-256. `campaign_summary.json` and `metrics.csv` are derived public summaries, not the original seal. The full sealed archive includes host paths, console transcripts, execution metadata and custody records and remains private.

Use `runs/<release ID>/` to inspect native `batches.csv`, `timing.csv`, runtime report, exit code, V6 and independent audit reports, and advisor logs where applicable. R07 has exit 2 by design and an intentional stop at release 101. Do not relabel it as full-duration success. The original full verifier passed on the private archive during preparation; the public verifier checks hashes and recomputes selected raw timing/count/energy metrics, not all original custody gates.
