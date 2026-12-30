# Measured results

Measured at commit c0ea867 on one Windows 11 machine (Intel(R) Core(TM) Ultra 7 155H), .NET 8.0.31, BenchmarkDotNet 0.15.1, Release.
Competitors: AutoMapper 17.0.0, Mapster 7.4.0, Mapperly 4.2.1. Absolute times vary by machine; compare rows within one run.

## Where ValueMapper stands (warm)

| Scenario | ValueMapper | Fastest competitor | Manual | Verdict |
|---|---:|---:|---:|---|
| Concurrent flat | 7.9 ns | 8.8 ns (Mapster) | 9.0 ns | level (within noise) |
| Two 50-entry dictionaries | 810 ns | 808 ns (Mapperly) | 796 ns | level |
| Flat | 10.6 ns | 9.8 ns (Mapperly) | 9.7 ns | about 9% slower |
| Renamed/ignored | 11.3 ns | 9.8 ns (Mapperly) | 9.7 ns | 16% slower |
| Nested | 40 ns | 33 ns (Mapster) | 34 ns | 23% slower |
| Five levels deep | 68 ns | 55 ns (Mapperly) | 58 ns | 22% slower |
| Type conversions | 42 ns | 31 ns (Mapperly) | 38 ns | 33% slower |
| Collections | 451 ns | 262 ns (Mapster) | 309 ns | 72% slower |
| Order graph (list of objects) | 947 ns | 134 ns (Mapster) | 138 ns | 7x slower |
| 1,000 items, sequential | 18.4 us | 11.4 us (Mapster) | 11.5 us | 61% slower |

Cold start is lower than AutoMapper and Mapster and about 50x Mapperly, which generates code at build time.
Parallel `MapList` uses several threads, so its elapsed time is not compared above.

## Change in ValueMapper since the first baseline (4b4ff07)

| Scenario | Before | After |
|---|---:|---:|
| Flat | 96 ns | 10.6 ns |
| Renamed/ignored | 55 ns | 11.3 ns |
| Type conversions | 1,862 ns / 688 B | 42 ns / 208 B |
| Nested | 294 ns / 288 B | 40 ns / 208 B |
| Five levels deep | 715 ns / 640 B | 68 ns / 480 B |
| Order graph | 2,218 ns / 2,488 B | 947 ns / 2,080 B |
| Collections | 725 ns / 3.35 KB | 451 ns / 1.56 KB |
| 10,000 items, sequential | 1,001 us | 197 us |

## Caveats

- Hot type pairs switch to a second compiled method after 32 uses; warm figures measure that method
  where the pair is eligible (all auto-properties, built-in conversions, no collections or cycles).
- Cold-start and parallel rows are noisy on this machine. The cold tables below come from a repeat run
  on the same commit; across runs ValueMapper's first mapping measured 20-34 ms, and alternating runs
  against 944630d showed no difference.
- Parallel `MapList` of 10,000 read 190 us in the main run and 124 us on repeat.


## Bulk

| Method                       | Count | Mean       | Error      | StdDev      | Median     | Ratio | RatioSD | Gen0    | Gen1    | Gen2    | Allocated | Alloc Ratio |
|----------------------------- |------ |-----------:|-----------:|------------:|-----------:|------:|--------:|--------:|--------:|--------:|----------:|------------:|
| Manual                       | 100   |   1.127 μs |  0.0224 μs |   0.0591 μs |   1.103 μs |  1.00 |    0.07 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
| ValueMapper_MapList_Parallel | 100   |   1.463 μs |  0.0085 μs |   0.0075 μs |   1.463 μs |  1.30 |    0.06 |  0.7114 |  0.0172 |       - |   8.72 KB |        1.11 |
| ValueMapper_Sequential       | 100   |   1.783 μs |  0.0354 μs |   0.0639 μs |   1.781 μs |  1.59 |    0.09 |  0.6447 |  0.0153 |       - |   7.91 KB |        1.00 |
| AutoMapper                   | 100   |   1.462 μs |  0.0109 μs |   0.0097 μs |   1.462 μs |  1.30 |    0.06 |  0.7477 |  0.0210 |       - |   9.17 KB |        1.17 |
| Mapster                      | 100   |   1.109 μs |  0.0092 μs |   0.0076 μs |   1.107 μs |  0.99 |    0.05 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
| Mapperly                     | 100   |   1.154 μs |  0.0118 μs |   0.0110 μs |   1.152 μs |  1.03 |    0.05 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
|                              |       |            |            |             |            |       |         |         |         |         |           |             |
| Manual                       | 1000  |  11.481 μs |  0.2277 μs |   0.2960 μs |  11.593 μs |  1.00 |    0.04 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
| ValueMapper_MapList_Parallel | 1000  |  14.076 μs |  0.1603 μs |   0.1499 μs |  14.136 μs |  1.23 |    0.03 |  8.2092 |  1.8616 |       - |  96.78 KB |        1.24 |
| ValueMapper_Sequential       | 1000  |  18.374 μs |  0.3627 μs |   0.3881 μs |  18.390 μs |  1.60 |    0.05 |  6.3782 |  1.0681 |       - |  78.22 KB |        1.00 |
| AutoMapper                   | 1000  |  13.893 μs |  0.2644 μs |   0.4700 μs |  13.747 μs |  1.21 |    0.05 |  7.0496 |  1.4038 |       - |  86.52 KB |        1.11 |
| Mapster                      | 1000  |  11.440 μs |  0.0872 μs |   0.0728 μs |  11.433 μs |  1.00 |    0.03 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
| Mapperly                     | 1000  |  11.950 μs |  0.2054 μs |   0.2109 μs |  11.948 μs |  1.04 |    0.03 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
|                              |       |            |            |             |            |       |         |         |         |         |           |             |
| Manual                       | 10000 | 141.153 μs |  4.8226 μs |  13.6023 μs | 137.568 μs |  1.01 |    0.13 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |
| ValueMapper_MapList_Parallel | 10000 | 189.629 μs |  5.0408 μs |  14.8631 μs | 194.288 μs |  1.35 |    0.16 | 77.3926 | 41.5039 |       - | 940.54 KB |        1.20 |
| ValueMapper_Sequential       | 10000 | 197.186 μs |  3.7099 μs |   7.9061 μs | 197.631 μs |  1.41 |    0.14 | 63.7207 | 24.4141 |       - | 781.34 KB |        1.00 |
| AutoMapper                   | 10000 | 767.921 μs | 84.7623 μs | 249.9235 μs | 843.870 μs |  5.49 |    1.85 | 82.0313 | 80.0781 | 41.0156 | 959.47 KB |        1.23 |
| Mapster                      | 10000 | 136.050 μs |  2.1123 μs |   3.0962 μs | 135.099 μs |  0.97 |    0.09 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |
| Mapperly                     | 10000 | 141.035 μs |  2.5744 μs |   2.2821 μs | 141.260 μs |  1.01 |    0.09 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |

## ColdFlat

| Method      | Mean        | Error       | StdDev      | Ratio  | RatioSD | Allocated | Alloc Ratio |
|------------ |------------:|------------:|------------:|-------:|--------:|----------:|------------:|
| Manual      |    443.7 μs |    90.10 μs |    84.28 μs |   1.03 |    0.27 |     184 B |        1.00 |
| ValueMapper | 22,523.3 μs | 1,124.41 μs | 1,051.78 μs |  52.51 |    9.94 |     136 B |        0.74 |
| AutoMapper  | 90,675.3 μs | 4,666.38 μs | 4,364.93 μs | 211.41 |   40.08 |     272 B |        1.48 |
| Mapster     | 58,324.6 μs | 2,237.35 μs | 2,092.82 μs | 135.98 |   25.42 |     184 B |        1.00 |
| Mapperly    |    385.0 μs |    35.55 μs |    33.25 μs |   0.90 |    0.18 |     472 B |        2.57 |

## ColdNested

| Method      | Mean         | Error        | StdDev       | Ratio  | RatioSD | Allocated | Alloc Ratio |
|------------ |-------------:|-------------:|-------------:|-------:|--------:|----------:|------------:|
| Manual      |     505.6 μs |    156.07 μs |    145.99 μs |   1.08 |    0.44 |     272 B |        1.00 |
| ValueMapper |  33,733.1 μs |  2,991.00 μs |  2,797.78 μs |  72.31 |   21.21 |     608 B |        2.24 |
| AutoMapper  | 104,578.1 μs | 15,017.13 μs | 14,047.03 μs | 224.16 |   69.92 |     408 B |        1.50 |
| Mapster     |  54,083.4 μs |  1,231.27 μs |  1,151.73 μs | 115.93 |   32.69 |     320 B |        1.18 |
| Mapperly    |     503.7 μs |     61.89 μs |     57.90 μs |   1.08 |    0.33 |     272 B |        1.00 |

## Collection

| Method      | Mean     | Error    | StdDev   | Median   | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|---------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      | 308.9 ns |  5.66 ns | 10.50 ns | 305.8 ns |  1.00 |    0.05 | 0.1273 |      - |   1.56 KB |        1.00 |
| ValueMapper | 451.2 ns | 18.45 ns | 52.95 ns | 426.1 ns |  1.46 |    0.18 | 0.1268 |      - |   1.56 KB |        1.00 |
| AutoMapper  | 652.9 ns | 15.97 ns | 45.29 ns | 644.3 ns |  2.12 |    0.16 | 0.2651 |      - |   3.25 KB |        2.08 |
| Mapster     | 262.0 ns |  5.28 ns | 12.46 ns | 259.4 ns |  0.85 |    0.05 | 0.1273 |      - |   1.56 KB |        1.00 |
| Mapperly    | 382.9 ns |  7.08 ns |  9.45 ns | 381.9 ns |  1.24 |    0.05 | 0.1307 | 0.0005 |    1.6 KB |        1.02 |

## Concurrent

| Method      | Mean      | Error     | StdDev    | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      |  8.963 ns | 0.4165 ns | 1.2280 ns |  1.02 |    0.21 | 0.0058 | 0.0003 |      72 B |        1.00 |
| ValueMapper |  7.894 ns | 0.0900 ns | 0.0842 ns |  0.90 |    0.13 | 0.0058 | 0.0002 |      72 B |        1.00 |
| AutoMapper  | 11.541 ns | 0.2301 ns | 0.5242 ns |  1.31 |    0.20 | 0.0058 | 0.0001 |      72 B |        1.00 |
| Mapster     |  8.823 ns | 0.3415 ns | 1.0071 ns |  1.00 |    0.19 | 0.0058 | 0.0003 |      72 B |        1.00 |
| Mapperly    |  9.191 ns | 0.3464 ns | 1.0160 ns |  1.05 |    0.19 | 0.0058 | 0.0003 |      72 B |        1.00 |

## Conversion

| Method      | Mean     | Error    | StdDev   | Median   | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|---------:|------:|--------:|-------:|----------:|------------:|
| Manual      | 37.94 ns | 0.806 ns | 1.076 ns | 37.93 ns |  1.00 |    0.04 | 0.0166 |     208 B |        1.00 |
| ValueMapper | 41.54 ns | 0.880 ns | 1.344 ns | 41.66 ns |  1.10 |    0.05 | 0.0166 |     208 B |        1.00 |
| AutoMapper  | 80.66 ns | 1.658 ns | 3.031 ns | 79.04 ns |  2.13 |    0.10 | 0.0166 |     208 B |        1.00 |
| Mapster     | 32.15 ns | 0.388 ns | 0.303 ns | 32.11 ns |  0.85 |    0.02 | 0.0147 |     184 B |        0.88 |
| Mapperly    | 31.35 ns | 0.518 ns | 0.459 ns | 31.20 ns |  0.83 |    0.03 | 0.0147 |     184 B |        0.88 |

## Custom

| Method      | Mean      | Error     | StdDev    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |  9.665 ns | 0.2440 ns | 0.3576 ns |  1.00 |    0.05 | 0.0038 |      48 B |        1.00 |
| ValueMapper | 11.324 ns | 0.1858 ns | 0.1738 ns |  1.17 |    0.05 | 0.0038 |      48 B |        1.00 |
| AutoMapper  | 57.268 ns | 1.1656 ns | 1.2955 ns |  5.93 |    0.26 | 0.0038 |      48 B |        1.00 |
| Mapster     | 11.029 ns | 0.2679 ns | 0.2867 ns |  1.14 |    0.05 | 0.0038 |      48 B |        1.00 |
| Mapperly    |  9.757 ns | 0.1208 ns | 0.1130 ns |  1.01 |    0.04 | 0.0038 |      48 B |        1.00 |

## Deep

| Method      | Mean      | Error    | StdDev   | Median    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|---------:|---------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |  57.84 ns | 1.193 ns | 3.142 ns |  56.72 ns |  1.00 |    0.07 | 0.0381 |     480 B |        1.00 |
| ValueMapper |  67.86 ns | 0.981 ns | 0.870 ns |  67.65 ns |  1.18 |    0.06 | 0.0381 |     480 B |        1.00 |
| AutoMapper  | 109.82 ns | 2.241 ns | 4.527 ns | 110.95 ns |  1.90 |    0.12 | 0.0381 |     480 B |        1.00 |
| Mapster     |  56.69 ns | 1.008 ns | 0.990 ns |  56.82 ns |  0.98 |    0.05 | 0.0382 |     480 B |        1.00 |
| Mapperly    |  55.40 ns | 0.581 ns | 0.515 ns |  55.29 ns |  0.96 |    0.05 | 0.0382 |     480 B |        1.00 |

## Dictionary

| Method      | Mean       | Error    | StdDev    | Median     | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |-----------:|---------:|----------:|-----------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      |   796.2 ns | 15.17 ns |  41.27 ns |   776.6 ns |  1.00 |    0.07 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |
| ValueMapper |   810.0 ns | 12.64 ns |   9.87 ns |   808.2 ns |  1.02 |    0.05 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |
| AutoMapper  | 3,352.7 ns | 66.89 ns | 143.99 ns | 3,310.0 ns |  4.22 |    0.28 | 0.7515 | 0.0153 |   9.22 KB |        2.51 |
| Mapster     | 2,148.5 ns | 41.09 ns |  38.43 ns | 2,145.3 ns |  2.71 |    0.14 | 0.5341 | 0.0076 |   6.55 KB |        1.79 |
| Mapperly    |   808.4 ns | 14.47 ns |  12.82 ns |   810.4 ns |  1.02 |    0.05 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |

## Flat

| Method      | Mean      | Error     | StdDev    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |  9.743 ns | 0.2416 ns | 0.4294 ns |  1.00 |    0.06 | 0.0057 |      72 B |        1.00 |
| ValueMapper | 10.648 ns | 0.2612 ns | 0.2566 ns |  1.10 |    0.06 | 0.0057 |      72 B |        1.00 |
| AutoMapper  | 56.296 ns | 0.6650 ns | 0.5553 ns |  5.79 |    0.27 | 0.0057 |      72 B |        1.00 |
| Mapster     | 10.142 ns | 0.2387 ns | 0.2233 ns |  1.04 |    0.05 | 0.0057 |      72 B |        1.00 |
| Mapperly    |  9.765 ns | 0.2457 ns | 0.4616 ns |  1.00 |    0.07 | 0.0057 |      72 B |        1.00 |

## Nested

| Method      | Mean     | Error    | StdDev   | Median   | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|---------:|------:|--------:|-------:|----------:|------------:|
| Manual      | 33.78 ns | 0.707 ns | 1.947 ns | 33.41 ns |  1.00 |    0.08 | 0.0166 |     208 B |        1.00 |
| ValueMapper | 40.31 ns | 0.663 ns | 0.588 ns | 40.10 ns |  1.20 |    0.07 | 0.0166 |     208 B |        1.00 |
| AutoMapper  | 82.48 ns | 1.694 ns | 3.927 ns | 82.20 ns |  2.45 |    0.17 | 0.0166 |     208 B |        1.00 |
| Mapster     | 32.90 ns | 0.444 ns | 0.394 ns | 32.92 ns |  0.98 |    0.05 | 0.0166 |     208 B |        1.00 |
| Mapperly    | 33.74 ns | 0.686 ns | 1.201 ns | 33.18 ns |  1.00 |    0.06 | 0.0166 |     208 B |        1.00 |

## Order

| Method      | Mean     | Error    | StdDev   | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      | 138.3 ns |  2.81 ns |  7.15 ns |  1.00 |    0.07 | 0.0694 |      - |     872 B |        1.00 |
| ValueMapper | 946.6 ns | 10.95 ns | 10.25 ns |  6.86 |    0.35 | 0.1650 | 0.0010 |    2080 B |        2.39 |
| AutoMapper  | 245.4 ns |  4.69 ns |  4.60 ns |  1.78 |    0.09 | 0.0844 |      - |    1064 B |        1.22 |
| Mapster     | 134.1 ns |  0.78 ns |  0.65 ns |  0.97 |    0.05 | 0.0694 |      - |     872 B |        1.00 |
| Mapperly    | 138.1 ns |  1.44 ns |  1.35 ns |  1.00 |    0.05 | 0.0725 |      - |     912 B |        1.05 |
