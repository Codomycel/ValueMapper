# Measured results

Measured at commit bf8bddf on one Windows 11 machine (Intel(R) Core(TM) Ultra 7 155H), .NET 8.0.31, BenchmarkDotNet 0.15.1, Release.
Competitors: AutoMapper 17.0.0, Mapster 7.4.0, Mapperly 4.2.1. Absolute times vary by machine; compare rows within one run.

## Where ValueMapper stands (warm)

The target is to match the fastest library in every scenario. It is not met.

| Scenario | ValueMapper | Fastest competitor | Manual | Verdict |
|---|---:|---:|---:|---|
| Concurrent flat | 9.3 ns | 9.3 ns (Mapperly) | 9.3 ns | level |
| Two 50-entry dictionaries | 718 ns | 707 ns (Mapperly) | 695 ns | level (within noise) |
| 1,000 items, sequential | 11.0 us | 11.2 us (Mapster) | 12.0 us | level (within noise) |
| 1,000 items, `MapList` | 11.1 us | 11.2 us (Mapster) | 12.0 us | level (within noise) |
| Five levels deep | 57 ns | 55 ns (Mapster) | 58 ns | 4% slower |
| Nested | 37 ns | 36 ns (Mapster) | 32 ns | 4% slower here; 22% in an earlier run, where Mapster read 31 ns |
| Flat | 10.6 ns | 9.4 ns (Mapperly) | 9.7 ns | 13% slower |
| Type conversions | 33 ns | 29 ns (Mapperly) | 39 ns | 13% slower |
| Renamed/ignored | 11.5 ns | 10.0 ns (Mapperly) | 10.2 ns | 15% slower |
| Collections | 319 ns | 261 ns (Mapster) | 318 ns | 22% slower, level with manual |
| Order graph (list of objects) | 165 ns | 135 ns (Mapster) | 136 ns | 23% slower |

Cold start is about 24 ms: lower than AutoMapper and Mapster and about 60x Mapperly, which generates code
at build time. .NET's own first use of expression trees accounts for about 20 ms of it (#131).

## Change in ValueMapper since the first baseline (4b4ff07)

| Scenario | Before | After |
|---|---:|---:|
| Flat | 96 ns | 10.6 ns |
| Renamed/ignored | 55 ns | 11.5 ns |
| Type conversions | 1,862 ns / 688 B | 33 ns / 184 B |
| Nested | 294 ns / 288 B | 37 ns / 208 B |
| Five levels deep | 715 ns / 640 B | 57 ns / 480 B |
| Order graph | 2,218 ns / 2,488 B | 165 ns / 872 B |
| Collections | 725 ns / 3.35 KB | 319 ns / 1.56 KB |
| 10,000 items, sequential | 1,001 us | 142 us |

## Caveats

- Hot type pairs switch to a second compiled method after 32 uses; warm figures measure that method
  where the pair is eligible (auto-properties, built-in conversions, collections of built-in values
  and lists of flat objects; no cycles).
- Destination constructors that only set constants, empty collections and other such objects also
  run without exception handling in nested objects and list elements. Other constructors keep it,
  and are a little slower.
- `MapList` of 10,000 items uses several threads.
- Cold-start rows vary noticeably between runs on this machine.
- This is a single run. Differences of a few percent are not meaningful.

## Bulk

| Method                       | Count | Mean       | Error      | StdDev      | Median     | Ratio | RatioSD | Gen0    | Gen1    | Gen2    | Allocated | Alloc Ratio |
|----------------------------- |------ |-----------:|-----------:|------------:|-----------:|------:|--------:|--------:|--------:|--------:|----------:|------------:|
| Manual                       | 100   |   1.165 μs |  0.0219 μs |   0.0183 μs |   1.168 μs |  1.00 |    0.02 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
| ValueMapper_MapList_Parallel | 100   |   1.167 μs |  0.0142 μs |   0.0119 μs |   1.161 μs |  1.00 |    0.02 |  0.7114 |  0.0210 |       - |   8.73 KB |        1.11 |
| ValueMapper_Sequential       | 100   |   1.244 μs |  0.0237 μs |   0.0243 μs |   1.247 μs |  1.07 |    0.03 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
| AutoMapper                   | 100   |   1.502 μs |  0.0149 μs |   0.0132 μs |   1.497 μs |  1.29 |    0.02 |  0.7477 |  0.0210 |       - |   9.17 KB |        1.17 |
| Mapster                      | 100   |   1.178 μs |  0.0231 μs |   0.0455 μs |   1.175 μs |  1.01 |    0.04 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
| Mapperly                     | 100   |   1.163 μs |  0.0154 μs |   0.0129 μs |   1.160 μs |  1.00 |    0.02 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
|                              |       |            |            |             |            |       |         |         |         |         |           |             |
| Manual                       | 1000  |  12.007 μs |  0.2374 μs |   0.2733 μs |  12.030 μs |  1.00 |    0.03 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
| ValueMapper_MapList_Parallel | 1000  |  11.080 μs |  0.1145 μs |   0.0956 μs |  11.057 μs |  0.92 |    0.02 |  7.0190 |  1.4038 |       - |  86.07 KB |        1.10 |
| ValueMapper_Sequential       | 1000  |  11.023 μs |  0.0993 μs |   0.0880 μs |  10.997 μs |  0.92 |    0.02 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
| AutoMapper                   | 1000  |  13.947 μs |  0.2732 μs |   0.5198 μs |  13.776 μs |  1.16 |    0.05 |  7.0496 |  1.4038 |       - |  86.52 KB |        1.11 |
| Mapster                      | 1000  |  11.224 μs |  0.0914 μs |   0.0763 μs |  11.209 μs |  0.94 |    0.02 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
| Mapperly                     | 1000  |  12.162 μs |  0.1649 μs |   0.1462 μs |  12.179 μs |  1.01 |    0.03 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
|                              |       |            |            |             |            |       |         |         |         |         |           |             |
| Manual                       | 10000 | 124.233 μs |  0.8390 μs |   0.7006 μs | 123.962 μs |  1.00 |    0.01 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |
| ValueMapper_MapList_Parallel | 10000 | 112.436 μs |  2.2099 μs |   3.0249 μs | 112.675 μs |  0.91 |    0.02 | 77.3926 | 41.8701 |       - | 940.54 KB |        1.20 |
| ValueMapper_Sequential       | 10000 | 141.679 μs |  2.7767 μs |   3.8008 μs | 140.547 μs |  1.14 |    0.03 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |
| AutoMapper                   | 10000 | 584.411 μs | 55.1688 μs | 162.6665 μs | 527.301 μs |  4.70 |    1.30 | 83.0078 | 82.0313 | 41.0156 | 959.47 KB |        1.23 |
| Mapster                      | 10000 | 134.300 μs |  2.6619 μs |   4.0649 μs | 133.509 μs |  1.08 |    0.03 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |
| Mapperly                     | 10000 | 127.680 μs |  0.5466 μs |   0.4565 μs | 127.646 μs |  1.03 |    0.01 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |

## ColdFlat

| Method      | Mean        | Error       | StdDev      | Ratio  | RatioSD | Allocated | Alloc Ratio |
|------------ |------------:|------------:|------------:|-------:|--------:|----------:|------------:|
| Manual      |    406.8 μs |    89.99 μs |    84.18 μs |   1.04 |    0.28 |     136 B |        1.00 |
| ValueMapper | 23,793.6 μs | 1,114.59 μs | 1,042.59 μs |  60.70 |   11.45 |     184 B |        1.35 |
| AutoMapper  | 99,289.5 μs | 5,227.49 μs | 4,889.80 μs | 253.28 |   48.13 |     272 B |        2.00 |
| Mapster     | 66,363.6 μs | 5,629.72 μs | 5,266.04 μs | 169.29 |   33.80 |     472 B |        3.47 |
| Mapperly    |    385.0 μs |    22.41 μs |    20.96 μs |   0.98 |    0.19 |     472 B |        3.47 |

## ColdNested

| Method      | Mean        | Error       | StdDev      | Ratio  | RatioSD | Allocated | Alloc Ratio |
|------------ |------------:|------------:|------------:|-------:|--------:|----------:|------------:|
| Manual      |    412.2 μs |    34.45 μs |    32.22 μs |   1.01 |    0.10 |     608 B |        1.00 |
| ValueMapper | 23,068.0 μs |   583.09 μs |   545.42 μs |  56.25 |    4.02 |     944 B |        1.55 |
| AutoMapper  | 85,658.2 μs | 1,537.70 μs | 1,438.36 μs | 208.86 |   14.53 |     696 B |        1.14 |
| Mapster     | 51,744.7 μs | 1,374.14 μs | 1,285.37 μs | 126.17 |    9.06 |     608 B |        1.00 |
| Mapperly    |    497.8 μs |    32.50 μs |    30.40 μs |   1.21 |    0.11 |     608 B |        1.00 |

## Collection

| Method      | Mean     | Error    | StdDev   | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      | 317.6 ns |  5.70 ns |  6.10 ns |  1.00 |    0.03 | 0.1273 |      - |   1.56 KB |        1.00 |
| ValueMapper | 318.7 ns |  2.73 ns |  2.42 ns |  1.00 |    0.02 | 0.1273 |      - |   1.56 KB |        1.00 |
| AutoMapper  | 683.2 ns | 12.94 ns | 14.39 ns |  2.15 |    0.06 | 0.2651 |      - |   3.25 KB |        2.08 |
| Mapster     | 260.7 ns |  4.31 ns |  4.03 ns |  0.82 |    0.02 | 0.1273 |      - |   1.56 KB |        1.00 |
| Mapperly    | 395.5 ns |  3.84 ns |  3.59 ns |  1.25 |    0.03 | 0.1307 | 0.0005 |    1.6 KB |        1.02 |

## Concurrent

| Method      | Mean      | Error     | StdDev    | Median    | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|----------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      |  9.264 ns | 0.4521 ns | 1.3331 ns |  9.069 ns |  1.02 |    0.21 | 0.0058 | 0.0003 |      72 B |        1.00 |
| ValueMapper |  9.308 ns | 0.3485 ns | 1.0276 ns |  9.726 ns |  1.03 |    0.19 | 0.0058 | 0.0003 |      72 B |        1.00 |
| AutoMapper  | 11.800 ns | 0.2326 ns | 0.4855 ns | 11.781 ns |  1.30 |    0.20 | 0.0058 | 0.0001 |      72 B |        1.00 |
| Mapster     |  9.406 ns | 0.3723 ns | 1.0978 ns |  9.803 ns |  1.04 |    0.19 | 0.0058 | 0.0003 |      72 B |        1.00 |
| Mapperly    |  9.310 ns | 0.3225 ns | 0.9509 ns |  9.517 ns |  1.03 |    0.18 | 0.0058 | 0.0003 |      72 B |        1.00 |

## Conversion

| Method      | Mean     | Error    | StdDev   | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|------:|--------:|-------:|----------:|------------:|
| Manual      | 39.18 ns | 0.817 ns | 1.222 ns |  1.00 |    0.04 | 0.0166 |     208 B |        1.00 |
| ValueMapper | 33.06 ns | 0.705 ns | 1.340 ns |  0.84 |    0.04 | 0.0147 |     184 B |        0.88 |
| AutoMapper  | 85.76 ns | 1.768 ns | 3.449 ns |  2.19 |    0.11 | 0.0166 |     208 B |        1.00 |
| Mapster     | 33.34 ns | 0.713 ns | 1.373 ns |  0.85 |    0.04 | 0.0147 |     184 B |        0.88 |
| Mapperly    | 29.20 ns | 0.124 ns | 0.104 ns |  0.75 |    0.02 | 0.0147 |     184 B |        0.88 |

## Custom

| Method      | Mean      | Error     | StdDev    | Median    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      | 10.229 ns | 0.2224 ns | 0.1972 ns | 10.168 ns |  1.00 |    0.03 | 0.0038 |      48 B |        1.00 |
| ValueMapper | 11.511 ns | 0.2730 ns | 0.6848 ns | 11.244 ns |  1.13 |    0.07 | 0.0038 |      48 B |        1.00 |
| AutoMapper  | 53.978 ns | 0.3559 ns | 0.3155 ns | 53.932 ns |  5.28 |    0.10 | 0.0038 |      48 B |        1.00 |
| Mapster     | 11.355 ns | 0.2751 ns | 0.6376 ns | 11.257 ns |  1.11 |    0.07 | 0.0038 |      48 B |        1.00 |
| Mapperly    |  9.992 ns | 0.2187 ns | 0.2994 ns |  9.941 ns |  0.98 |    0.03 | 0.0038 |      48 B |        1.00 |

## Deep

| Method      | Mean      | Error    | StdDev   | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|---------:|---------:|------:|--------:|-------:|----------:|------------:|
| Manual      |  58.33 ns | 1.117 ns | 1.045 ns |  1.00 |    0.02 | 0.0381 |     480 B |        1.00 |
| ValueMapper |  57.19 ns | 0.451 ns | 0.400 ns |  0.98 |    0.02 | 0.0381 |     480 B |        1.00 |
| AutoMapper  | 107.55 ns | 0.796 ns | 0.745 ns |  1.84 |    0.03 | 0.0381 |     480 B |        1.00 |
| Mapster     |  54.99 ns | 0.792 ns | 0.702 ns |  0.94 |    0.02 | 0.0382 |     480 B |        1.00 |
| Mapperly    |  55.45 ns | 1.023 ns | 1.593 ns |  0.95 |    0.03 | 0.0381 |     480 B |        1.00 |

## Dictionary

| Method      | Mean       | Error    | StdDev   | Median     | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |-----------:|---------:|---------:|-----------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      |   695.2 ns |  5.80 ns |  4.85 ns |   693.6 ns |  1.00 |    0.01 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |
| ValueMapper |   717.9 ns | 14.10 ns | 22.36 ns |   705.8 ns |  1.03 |    0.03 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |
| AutoMapper  | 3,296.7 ns | 64.18 ns | 87.84 ns | 3,314.0 ns |  4.74 |    0.13 | 0.7515 | 0.0153 |   9.22 KB |        2.51 |
| Mapster     | 2,119.4 ns | 40.87 ns | 76.77 ns | 2,081.0 ns |  3.05 |    0.11 | 0.5341 | 0.0076 |   6.55 KB |        1.79 |
| Mapperly    |   706.8 ns | 13.61 ns | 12.73 ns |   702.3 ns |  1.02 |    0.02 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |

## Flat

| Method      | Mean      | Error     | StdDev    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |  9.718 ns | 0.2436 ns | 0.4576 ns |  1.00 |    0.06 | 0.0057 |      72 B |        1.00 |
| ValueMapper | 10.599 ns | 0.2548 ns | 0.3401 ns |  1.09 |    0.06 | 0.0057 |      72 B |        1.00 |
| AutoMapper  | 56.594 ns | 0.9785 ns | 0.8171 ns |  5.84 |    0.27 | 0.0057 |      72 B |        1.00 |
| Mapster     | 10.198 ns | 0.2461 ns | 0.3450 ns |  1.05 |    0.06 | 0.0057 |      72 B |        1.00 |
| Mapperly    |  9.363 ns | 0.2108 ns | 0.3219 ns |  0.97 |    0.05 | 0.0057 |      72 B |        1.00 |

## Nested

| Method      | Mean     | Error    | StdDev   | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|------:|--------:|-------:|----------:|------------:|
| Manual      | 32.13 ns | 0.231 ns | 0.204 ns |  1.00 |    0.01 | 0.0166 |     208 B |        1.00 |
| ValueMapper | 37.17 ns | 0.792 ns | 1.600 ns |  1.16 |    0.05 | 0.0166 |     208 B |        1.00 |
| AutoMapper  | 83.64 ns | 0.736 ns | 0.575 ns |  2.60 |    0.02 | 0.0166 |     208 B |        1.00 |
| Mapster     | 35.69 ns | 0.760 ns | 0.780 ns |  1.11 |    0.02 | 0.0166 |     208 B |        1.00 |
| Mapperly    | 38.72 ns | 0.823 ns | 1.924 ns |  1.20 |    0.06 | 0.0166 |     208 B |        1.00 |

## Order

| Method      | Mean     | Error   | StdDev   | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |---------:|--------:|---------:|------:|--------:|-------:|----------:|------------:|
| Manual      | 135.5 ns | 3.65 ns | 10.31 ns |  1.01 |    0.11 | 0.0694 |     872 B |        1.00 |
| ValueMapper | 165.0 ns | 1.69 ns |  1.50 ns |  1.22 |    0.09 | 0.0694 |     872 B |        1.00 |
| AutoMapper  | 255.5 ns | 5.17 ns | 11.23 ns |  1.90 |    0.16 | 0.0844 |    1064 B |        1.22 |
| Mapster     | 134.6 ns | 0.65 ns |  0.58 ns |  1.00 |    0.07 | 0.0694 |     872 B |        1.00 |
| Mapperly    | 160.0 ns | 2.04 ns |  1.91 ns |  1.19 |    0.09 | 0.0725 |     912 B |        1.05 |
