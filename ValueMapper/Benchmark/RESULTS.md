# Measured results

Measured at commit db6c157 on one Windows 11 machine (Intel(R) Core(TM) Ultra 7 155H), .NET 8.0.31, BenchmarkDotNet 0.15.1, Release.
Competitors: AutoMapper 17.0.0, Mapster 7.4.0, Mapperly 4.2.1. Absolute times vary by machine; compare rows within one run.

## Where ValueMapper stands (warm)

The target is to match the fastest library in every scenario. It is not met.

| Scenario | ValueMapper | Fastest competitor | Manual | Verdict |
|---|---:|---:|---:|---|
| Concurrent flat | 9.7 ns | 9.4 ns (Mapster) | 9.3 ns | level (within noise) |
| Two 50-entry dictionaries | 739 ns | 720 ns (Mapperly) | 747 ns | level (within noise) |
| Flat | 10.9 ns | 9.6 ns (Mapperly) | 9.2 ns | 13% slower |
| Renamed/ignored | 11.9 ns | 9.7 ns (Mapster) | 9.3 ns | 22% slower |
| Nested | 38 ns | 32 ns (Mapster) | 33 ns | 20% slower |
| Five levels deep | 70 ns | 56 ns (Mapster) | 59 ns | 25% slower |
| Type conversions | 43 ns | 30 ns (Mapperly) | 39 ns | 43% slower |
| Collections | 335 ns | 265 ns (Mapster) | 324 ns | 27% slower |
| Order graph (list of objects) | 194 ns | 134 ns (Mapster) | 133 ns | 45% slower |
| 1,000 items, sequential | 16.7 us | 12.1 us (Mapster) | 12.1 us | 38% slower |

Cold start is lower than AutoMapper and Mapster and about 50x Mapperly, which generates code at build time.
Parallel `MapList` uses several threads, so its elapsed time is not compared above.

## Change in ValueMapper since the first baseline (4b4ff07)

| Scenario | Before | After |
|---|---:|---:|
| Flat | 96 ns | 10.9 ns |
| Renamed/ignored | 55 ns | 11.9 ns |
| Type conversions | 1,862 ns / 688 B | 43 ns / 208 B |
| Nested | 294 ns / 288 B | 38 ns / 208 B |
| Five levels deep | 715 ns / 640 B | 70 ns / 480 B |
| Order graph | 2,218 ns / 2,488 B | 194 ns / 872 B |
| Collections | 725 ns / 3.35 KB | 335 ns / 1.56 KB |
| 10,000 items, sequential | 1,001 us | 193 us |

## Caveats

- Hot type pairs switch to a second compiled method after 32 uses; warm figures measure that method
  where the pair is eligible (auto-properties, built-in conversions, collections of built-in values
  and lists of flat objects; no cycles).
- Cold-start and parallel rows vary noticeably between runs on this machine.
- This is a single run. Differences of a few percent are not meaningful.

## Bulk

| Method                       | Count | Mean       | Error     | StdDev     | Median     | Ratio | RatioSD | Gen0    | Gen1    | Gen2    | Allocated | Alloc Ratio |
|----------------------------- |------ |-----------:|----------:|-----------:|-----------:|------:|--------:|--------:|--------:|--------:|----------:|------------:|
| Manual                       | 100   |   1.175 μs | 0.0231 μs |  0.0559 μs |   1.157 μs |  1.00 |    0.07 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
| ValueMapper_MapList_Parallel | 100   |   1.321 μs | 0.0262 μs |  0.0727 μs |   1.310 μs |  1.13 |    0.08 |  0.7114 |  0.0210 |       - |   8.73 KB |        1.11 |
| ValueMapper_Sequential       | 100   |   1.608 μs | 0.0426 μs |  0.1236 μs |   1.578 μs |  1.37 |    0.12 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
| AutoMapper                   | 100   |   1.512 μs | 0.0297 μs |  0.0263 μs |   1.509 μs |  1.29 |    0.06 |  0.7477 |  0.0210 |       - |   9.17 KB |        1.17 |
| Mapster                      | 100   |   1.210 μs | 0.0242 μs |  0.0620 μs |   1.202 μs |  1.03 |    0.07 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
| Mapperly                     | 100   |   1.189 μs | 0.0188 μs |  0.0258 μs |   1.184 μs |  1.01 |    0.05 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
|                              |       |            |           |            |            |       |         |         |         |         |           |             |
| Manual                       | 1000  |  12.068 μs | 0.2361 μs |  0.2319 μs |  12.010 μs |  1.00 |    0.03 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
| ValueMapper_MapList_Parallel | 1000  |  14.149 μs | 0.2638 μs |  0.4107 μs |  14.073 μs |  1.17 |    0.04 |  8.2703 |  1.8463 |       - |  96.79 KB |        1.24 |
| ValueMapper_Sequential       | 1000  |  16.689 μs | 0.2836 μs |  0.2653 μs |  16.565 μs |  1.38 |    0.03 |  6.3782 |  1.1902 |       - |  78.18 KB |        1.00 |
| AutoMapper                   | 1000  |  15.092 μs | 0.1484 μs |  0.1388 μs |  15.105 μs |  1.25 |    0.03 |  7.0496 |  1.4038 |       - |  86.52 KB |        1.11 |
| Mapster                      | 1000  |  12.130 μs | 0.2419 μs |  0.2689 μs |  12.142 μs |  1.01 |    0.03 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
| Mapperly                     | 1000  |  12.815 μs | 0.2441 μs |  0.2507 μs |  12.865 μs |  1.06 |    0.03 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
|                              |       |            |           |            |            |       |         |         |         |         |           |             |
| Manual                       | 10000 | 135.859 μs | 2.5301 μs |  2.3667 μs | 134.830 μs |  1.00 |    0.02 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |
| ValueMapper_MapList_Parallel | 10000 | 112.286 μs | 2.2387 μs |  5.3638 μs | 112.469 μs |  0.83 |    0.04 | 77.3926 | 41.3818 |       - | 940.54 KB |        1.20 |
| ValueMapper_Sequential       | 10000 | 192.805 μs | 3.7486 μs |  3.1302 μs | 193.081 μs |  1.42 |    0.03 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |
| AutoMapper                   | 10000 | 458.263 μs | 6.7077 μs | 12.4332 μs | 459.288 μs |  3.37 |    0.11 | 83.0078 | 82.0313 | 41.0156 | 959.47 KB |        1.23 |
| Mapster                      | 10000 | 142.047 μs | 2.8395 μs |  3.5911 μs | 143.063 μs |  1.05 |    0.03 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |
| Mapperly                     | 10000 | 135.257 μs | 1.1052 μs |  0.8629 μs | 135.081 μs |  1.00 |    0.02 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |

## ColdFlat

| Method      | Mean        | Error       | StdDev      | Ratio  | RatioSD | Allocated | Alloc Ratio |
|------------ |------------:|------------:|------------:|-------:|--------:|----------:|------------:|
| Manual      |    347.1 μs |    35.61 μs |    33.31 μs |   1.01 |    0.13 |     472 B |        1.00 |
| ValueMapper | 21,672.0 μs | 2,621.81 μs | 2,452.44 μs |  62.95 |    8.82 |     184 B |        0.39 |
| AutoMapper  | 87,264.7 μs | 1,313.54 μs | 1,228.69 μs | 253.47 |   22.28 |     560 B |        1.19 |
| Mapster     | 55,152.9 μs |   514.14 μs |   480.93 μs | 160.20 |   13.97 |     472 B |        1.00 |
| Mapperly    |    403.8 μs |    38.43 μs |    35.95 μs |   1.17 |    0.14 |     472 B |        1.00 |

## ColdNested

| Method      | Mean        | Error        | StdDev       | Ratio  | RatioSD | Allocated | Alloc Ratio |
|------------ |------------:|-------------:|-------------:|-------:|--------:|----------:|------------:|
| Manual      |    407.5 μs |    131.32 μs |    122.84 μs |   1.06 |    0.38 |     608 B |        1.00 |
| ValueMapper | 22,957.2 μs |  1,580.08 μs |  1,478.01 μs |  59.61 |   12.15 |     608 B |        1.00 |
| AutoMapper  | 90,914.0 μs | 11,935.54 μs | 11,164.51 μs | 236.07 |   53.93 |     696 B |        1.14 |
| Mapster     | 57,913.3 μs |  5,142.61 μs |  4,810.40 μs | 150.38 |   31.62 |     608 B |        1.00 |
| Mapperly    |    491.3 μs |     70.13 μs |     65.60 μs |   1.28 |    0.30 |     608 B |        1.00 |

## Collection

| Method      | Mean     | Error    | StdDev   | Median   | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|---------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      | 323.5 ns |  6.36 ns | 15.96 ns | 318.2 ns |  1.00 |    0.07 | 0.1273 |      - |   1.56 KB |        1.00 |
| ValueMapper | 335.4 ns |  6.73 ns |  9.65 ns | 332.7 ns |  1.04 |    0.06 | 0.1273 |      - |   1.56 KB |        1.00 |
| AutoMapper  | 680.9 ns | 10.75 ns | 10.06 ns | 677.9 ns |  2.11 |    0.10 | 0.2651 |      - |   3.25 KB |        2.08 |
| Mapster     | 264.6 ns |  4.22 ns |  3.74 ns | 264.2 ns |  0.82 |    0.04 | 0.1273 |      - |   1.56 KB |        1.00 |
| Mapperly    | 405.9 ns |  2.11 ns |  1.98 ns | 406.0 ns |  1.26 |    0.06 | 0.1307 | 0.0005 |    1.6 KB |        1.02 |

## Concurrent

| Method      | Mean      | Error     | StdDev    | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      |  9.346 ns | 0.3861 ns | 1.1384 ns |  1.02 |    0.18 | 0.0058 | 0.0003 |      72 B |        1.00 |
| ValueMapper |  9.692 ns | 0.3406 ns | 1.0042 ns |  1.05 |    0.17 | 0.0058 | 0.0003 |      72 B |        1.00 |
| AutoMapper  | 11.410 ns | 0.1582 ns | 0.1402 ns |  1.24 |    0.16 | 0.0058 | 0.0001 |      72 B |        1.00 |
| Mapster     |  9.446 ns | 0.2899 ns | 0.8548 ns |  1.03 |    0.16 | 0.0058 | 0.0003 |      72 B |        1.00 |
| Mapperly    |  9.602 ns | 0.2367 ns | 0.6942 ns |  1.04 |    0.15 | 0.0058 | 0.0003 |      72 B |        1.00 |

## Conversion

| Method      | Mean     | Error    | StdDev   | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|------:|--------:|-------:|----------:|------------:|
| Manual      | 38.79 ns | 0.822 ns | 0.844 ns |  1.00 |    0.03 | 0.0166 |     208 B |        1.00 |
| ValueMapper | 42.77 ns | 0.863 ns | 1.028 ns |  1.10 |    0.03 | 0.0166 |     208 B |        1.00 |
| AutoMapper  | 84.12 ns | 1.736 ns | 3.130 ns |  2.17 |    0.09 | 0.0166 |     208 B |        1.00 |
| Mapster     | 31.91 ns | 0.441 ns | 0.391 ns |  0.82 |    0.02 | 0.0147 |     184 B |        0.88 |
| Mapperly    | 29.98 ns | 0.641 ns | 0.686 ns |  0.77 |    0.02 | 0.0147 |     184 B |        0.88 |

## Custom

| Method      | Mean      | Error     | StdDev    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |  9.276 ns | 0.2229 ns | 0.4652 ns |  1.00 |    0.07 | 0.0038 |      48 B |        1.00 |
| ValueMapper | 11.872 ns | 0.1118 ns | 0.0873 ns |  1.28 |    0.06 | 0.0038 |      48 B |        1.00 |
| AutoMapper  | 55.782 ns | 1.1333 ns | 1.3051 ns |  6.03 |    0.31 | 0.0038 |      48 B |        1.00 |
| Mapster     |  9.734 ns | 0.2195 ns | 0.1833 ns |  1.05 |    0.05 | 0.0038 |      48 B |        1.00 |
| Mapperly    |  9.838 ns | 0.1870 ns | 0.1750 ns |  1.06 |    0.05 | 0.0038 |      48 B |        1.00 |

## Deep

| Method      | Mean      | Error    | StdDev   | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|---------:|---------:|------:|--------:|-------:|----------:|------------:|
| Manual      |  58.87 ns | 1.219 ns | 3.233 ns |  1.00 |    0.08 | 0.0381 |     480 B |        1.00 |
| ValueMapper |  69.56 ns | 1.427 ns | 2.385 ns |  1.18 |    0.07 | 0.0381 |     480 B |        1.00 |
| AutoMapper  | 107.71 ns | 2.192 ns | 3.540 ns |  1.83 |    0.11 | 0.0381 |     480 B |        1.00 |
| Mapster     |  55.52 ns | 1.149 ns | 1.129 ns |  0.95 |    0.05 | 0.0382 |     480 B |        1.00 |
| Mapperly    |  57.66 ns | 0.786 ns | 0.735 ns |  0.98 |    0.05 | 0.0381 |     480 B |        1.00 |

## Dictionary

| Method      | Mean       | Error    | StdDev   | Median     | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |-----------:|---------:|---------:|-----------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      |   747.1 ns | 14.02 ns | 37.17 ns |   733.2 ns |  1.00 |    0.07 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |
| ValueMapper |   739.0 ns | 14.76 ns | 29.13 ns |   728.8 ns |  0.99 |    0.06 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |
| AutoMapper  | 3,286.7 ns | 41.33 ns | 34.51 ns | 3,284.0 ns |  4.41 |    0.21 | 0.7515 | 0.0153 |   9.22 KB |        2.51 |
| Mapster     | 2,165.8 ns | 35.78 ns | 33.46 ns | 2,171.8 ns |  2.91 |    0.14 | 0.5341 | 0.0076 |   6.55 KB |        1.79 |
| Mapperly    |   719.6 ns | 13.98 ns | 15.54 ns |   711.6 ns |  0.97 |    0.05 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |

## Flat

| Method      | Mean      | Error     | StdDev    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |  9.231 ns | 0.2518 ns | 0.5143 ns |  1.00 |    0.08 | 0.0057 |      72 B |        1.00 |
| ValueMapper | 10.882 ns | 0.2349 ns | 0.2197 ns |  1.18 |    0.07 | 0.0057 |      72 B |        1.00 |
| AutoMapper  | 56.069 ns | 1.1639 ns | 1.7421 ns |  6.09 |    0.38 | 0.0057 |      72 B |        1.00 |
| Mapster     | 10.431 ns | 0.2470 ns | 0.2642 ns |  1.13 |    0.07 | 0.0057 |      72 B |        1.00 |
| Mapperly    |  9.647 ns | 0.1414 ns | 0.1254 ns |  1.05 |    0.06 | 0.0057 |      72 B |        1.00 |

## Nested

| Method      | Mean     | Error    | StdDev   | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|------:|--------:|-------:|----------:|------------:|
| Manual      | 33.42 ns | 0.719 ns | 0.706 ns |  1.00 |    0.03 | 0.0166 |     208 B |        1.00 |
| ValueMapper | 38.19 ns | 0.594 ns | 0.556 ns |  1.14 |    0.03 | 0.0166 |     208 B |        1.00 |
| AutoMapper  | 85.34 ns | 0.545 ns | 0.510 ns |  2.55 |    0.05 | 0.0166 |     208 B |        1.00 |
| Mapster     | 31.73 ns | 0.160 ns | 0.142 ns |  0.95 |    0.02 | 0.0166 |     208 B |        1.00 |
| Mapperly    | 36.12 ns | 0.678 ns | 0.566 ns |  1.08 |    0.03 | 0.0166 |     208 B |        1.00 |

## Order

| Method      | Mean     | Error   | StdDev  | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |---------:|--------:|--------:|------:|--------:|-------:|----------:|------------:|
| Manual      | 132.5 ns | 2.66 ns | 5.00 ns |  1.00 |    0.05 | 0.0694 |     872 B |        1.00 |
| ValueMapper | 194.3 ns | 3.05 ns | 2.71 ns |  1.47 |    0.06 | 0.0694 |     872 B |        1.00 |
| AutoMapper  | 254.7 ns | 5.09 ns | 5.44 ns |  1.92 |    0.08 | 0.0844 |    1064 B |        1.22 |
| Mapster     | 134.1 ns | 2.34 ns | 2.08 ns |  1.01 |    0.04 | 0.0694 |     872 B |        1.00 |
| Mapperly    | 152.7 ns | 3.11 ns | 6.83 ns |  1.15 |    0.07 | 0.0725 |     912 B |        1.05 |
