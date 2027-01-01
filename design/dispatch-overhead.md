# Dispatch overhead (SG-408, #213)

Does checking for a generated mapping tax anyone who has none?

Five paired rounds of the full job at `3a808ae` (.NET 8.0.31, Intel Core Ultra 7 155H, Windows 11,
developer laptop). Ratios are per-round means with a 90% interval, as defined in
`ValueMapper/Benchmark/stats.py`; below 1 is faster. Release figures are in
`documentation/benchmarks/baseline.json`.

| Question | Compared | Result |
|---|---|---|
| Runtime-only users | current runtime engine / 1.3.0 | No scenario slower. Flat 0.959, array 0.918; nested equivalent; the rest inconclusive |
| A pair with no registration, generator on | registered build / runtime-only | Warm 1.017 [0.971, 1.065]; first call 0.969 [0.910, 1.032] |
| Generated dispatch | intercepted / registered | Flat 0.804, nullable 0.766, renamed 0.856; array 1.038 and parallel list of 1,000 1.038 slower |
| First call, generated | intercepted / runtime-only | Flat 0.022 (about 0.5 ms against 22 ms), nested 0.024 |
| `ValueMapperGeneration=false` | compiler output | No generated files, against 25 with generation on, so the build is the runtime-only one |

Warm figures for a flat pair: 1.3.0 11.0 ns, runtime engine 10.5 ns, registered 11.1 ns,
intercepted 8.9 ns, hand-written 9.4 ns.

**Conclusion**: no measured cost above noise for pairs without generated code, so no budget is
spent. The two intercepted regressions of about 4% (arrays, parallel lists) are for the
optimization stage.

**Limits**: one machine. Differences of a few percent are near its noise floor. The `disabled`
variant of `run.py` measured the intercepted build until this change exposed the property to the
compiler, and no figure from it is used here.
