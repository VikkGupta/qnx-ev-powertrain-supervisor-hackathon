# Release status — EVG–JEV v0.9.5-RC1-R

Primary evidence: `RVC-01_20261213T002251Z_f781123f`. All 21 jobs PASS (20 complete and one intentional fail-stop). 63,700 executed batches / 637,000 plant steps. Four historical host regression tests were skipped. Earlier unsuccessful native attempts and supplemental 300/600 s runs remain limitations, not part of the 21/21 denominator.

The frozen source snapshot retains historical documents and evidence whose status statements predate the final native campaign; use this page and the final campaign for current status. The root `jev/optimizer` contribution is preserved as the initial component snapshot; the integrated runtime uses `release/EVG_v0.9.5-RC1-R/integration/`. Do not substitute one for the other.

## Limits
Synthetic plant, not physical vehicle validation or production safety certification. Native QNX executes on a Windows-hosted VMware guest. Keepalive is a deployment mitigation, not a hard timing guarantee. Earlier nominal runs stopped on full-period late wakes. After the final campaign, supplemental L300H stopped at 17.08 s and L600S at 157.23 s on release lateness; neither passed. No 300/600 s success is claimed. R08 completed 180 s; maximum observed completed response 8.999857 ms; 1.000143 ms minimum observed margin. R07 expected stop is a passing fault-containment test, not successful full-duration operation. Energy reduction 0.2223318% (1.312253 Wh) is one matched synthetic comparison, not range improvement.

The private original sealed archives are not in the repository. Public data are selected unchanged trace files plus derived summaries, with a separate manifest. Full original verification requires the private archive. Review rights for contributor code and compiled project binaries before publication.

[Earlier failed attempts](../evidence/failed_attempts/README.md).
