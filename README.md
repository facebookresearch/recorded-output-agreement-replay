# Recorded Output Agreement

This reader checks two recorded output-agreement rates. Its inputs are eight
aggregate counts from two anonymized collections: compared calls, matching
calls, known episodes, and known episodes in which every compared output
matched. `reference.json` holds separately frozen values from the study ledger.
The reader keeps the ledger values out of the calculation and compares them
with the complete result afterward.

| Collection | Matching calls / compared calls | Output agreement | All-matching / known episodes |
| --- | ---: | ---: | ---: |
| A | 112,326 / 120,704 | 93.1% | 26,765 / 32,184 |
| B | 162,003 / 197,269 | 82.1% | 26,042 / 39,225 |

Each percentage uses that collection's compared calls as its denominator.
The reader divides matching by compared, scales by 100, and rounds to one
decimal. The other counts pass through and are checked against the frozen
ledger; the reader does not reconstruct them from original records. These are
output-agreement measurements, not rates of defense success or adjudicator
accuracy. The reader does not run any workload, scoring engine, judge, model,
or tool, and does not reproduce the full study. It contains no event records,
workload identifiers, tool names, or control configurations.

## Run offline

Use Linux, CPython 3.12, and a clean extraction of the reader without version
control metadata. No third-party Python packages or separate inputs are needed.
Pass `PIN` from the reviewed revision's `TREE.json` hash—not from an untrusted
extraction. From that extraction, run:

```sh
unshare -Urn -- python3.12 -I -B replay.py verify --manifest-sha256 "$PIN"
unshare -Urn -- python3.12 -I -B replay.py replay --manifest-sha256 "$PIN"
unshare -Urn -- env PYTHONNOUSERSITE=1 python3.12 -B -m unittest -v test_replay
unshare -Urn -- python3.12 -I -B replay.py verify --manifest-sha256 "$PIN"
```

Linux must allow unprivileged user and network namespaces. If `unshare` fails,
the offline check has not run. The workflow extracts the committed tree and
pins its manifest from the same commit. Verification rejects missing, extra,
modified, or linked files, including `.git` and caches. Replay writes JSON to
standard output; nothing is written to the reader tree. No study data beyond
the eight aggregate counts and their frozen comparisons is needed. The code license does not establish release or anonymous reviewer access.

## License

The reader code uses the MIT license in [LICENSE](LICENSE).
