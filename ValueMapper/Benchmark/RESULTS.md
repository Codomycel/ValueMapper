# Measured results

Measured at commit 514f5f0 (ValueMapperCore as of 4b4ff07) on one Windows 11 machine (Intel(R) Core(TM) Ultra 7 155H), .NET 8.0.31, BenchmarkDotNet 0.15.1, Release.
Competitors: AutoMapper 17.0.0, Mapster 7.4.0, Mapperly 4.2.1. Absolute times vary by machine; compare rows within one run.

## Summary

- Warm flat, nested, deep, order, custom, conversion and bulk mapping are considerably slower than Mapster and Mapperly, and slower than AutoMapper except custom (level) and sequential bulk at 10,000.
- Dictionaries are level with the manual baseline. Collections are level with AutoMapper and behind Mapster and Mapperly.
- Cold start is lower than AutoMapper and Mapster, and far above Mapperly, which generates code at build time.

## Bulk

| Method                       | Count | Mean         | Error      | StdDev      | Median     | Ratio | RatioSD | Gen0    | Gen1    | Gen2    | Allocated | Alloc Ratio |
|----------------------------- |------ |-------------:|-----------:|------------:|-----------:|------:|--------:|--------:|--------:|--------:|----------:|------------:|
| Manual                       | 100   |     1.268 μs |  0.0296 μs |   0.0841 μs |   1.234 μs |  1.00 |    0.09 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
| ValueMapper_MapList_Parallel | 100   |    10.452 μs |  0.1928 μs |   0.1709 μs |  10.429 μs |  8.28 |    0.53 |  0.7019 |  0.0153 |       - |   8.72 KB |        1.11 |
| ValueMapper_Sequential       | 100   |    10.563 μs |  0.2110 μs |   0.3158 μs |  10.542 μs |  8.36 |    0.57 |  0.6409 |  0.0153 |       - |   7.91 KB |        1.00 |
| AutoMapper                   | 100   |     1.454 μs |  0.0254 μs |   0.0225 μs |   1.443 μs |  1.15 |    0.07 |  0.7477 |  0.0210 |       - |   9.17 KB |        1.17 |
| Mapster                      | 100   |     1.101 μs |  0.0087 μs |   0.0072 μs |   1.100 μs |  0.87 |    0.05 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
| Mapperly                     | 100   |     1.100 μs |  0.0063 μs |   0.0056 μs |   1.098 μs |  0.87 |    0.05 |  0.6409 |  0.0172 |       - |   7.87 KB |        1.00 |
|                              |       |              |            |             |            |       |         |         |         |         |           |             |
| Manual                       | 1000  |    11.756 μs |  0.2275 μs |   0.4383 μs |  11.731 μs |  1.00 |    0.05 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
| ValueMapper_MapList_Parallel | 1000  |    33.487 μs |  0.6536 μs |   0.8947 μs |  33.556 μs |  2.85 |    0.13 |  8.0566 |  1.8005 |       - |  96.79 KB |        1.24 |
| ValueMapper_Sequential       | 1000  |    97.785 μs |  1.8874 μs |   2.8250 μs |  98.405 μs |  8.33 |    0.38 |  6.3477 |  1.0986 |       - |  78.22 KB |        1.00 |
| AutoMapper                   | 1000  |    14.391 μs |  0.1151 μs |   0.1077 μs |  14.379 μs |  1.23 |    0.05 |  7.0496 |  1.4038 |       - |  86.52 KB |        1.11 |
| Mapster                      | 1000  |    12.036 μs |  0.2383 μs |   0.4174 μs |  12.117 μs |  1.03 |    0.05 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
| Mapperly                     | 1000  |    12.342 μs |  0.1233 μs |   0.1029 μs |  12.337 μs |  1.05 |    0.04 |  6.3782 |  1.2054 |       - |  78.18 KB |        1.00 |
|                              |       |              |            |             |            |       |         |         |         |         |           |             |
| Manual                       | 10000 |   135.656 μs |  1.3885 μs |   1.2309 μs | 135.291 μs |  1.00 |    0.01 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |
| ValueMapper_MapList_Parallel | 10000 |   287.460 μs |  5.1589 μs |   5.7341 μs | 288.793 μs |  2.12 |    0.05 | 77.1484 | 43.4570 |       - |  940.6 KB |        1.20 |
| ValueMapper_Sequential       | 10000 | 1,000.892 μs | 19.9926 μs |  27.3661 μs | 995.914 μs |  7.38 |    0.21 | 63.4766 | 23.4375 |       - | 781.38 KB |        1.00 |
| AutoMapper                   | 10000 |   636.202 μs | 58.0920 μs | 169.4571 μs | 574.382 μs |  4.69 |    1.24 | 83.0078 | 82.0313 | 41.0156 | 959.47 KB |        1.23 |
| Mapster                      | 10000 |   137.399 μs |  2.6803 μs |   2.0926 μs | 137.646 μs |  1.01 |    0.02 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |
| Mapperly                     | 10000 |   138.268 μs |  2.7442 μs |   5.3524 μs | 138.818 μs |  1.02 |    0.04 | 63.7207 | 24.4141 |       - |  781.3 KB |        1.00 |

## ColdFlat

| Method      | Mean        | Error       | StdDev      | Ratio  | RatioSD | Allocated | Alloc Ratio |
|------------ |------------:|------------:|------------:|-------:|--------:|----------:|------------:|
| Manual      |    444.3 μs |    75.29 μs |    70.43 μs |   1.02 |    0.22 |     184 B |        1.00 |
| ValueMapper | 28,039.2 μs | 1,183.31 μs | 1,106.87 μs |  64.48 |    9.53 |    1096 B |        5.96 |
| AutoMapper  | 90,051.4 μs | 1,392.32 μs | 1,302.37 μs | 207.09 |   29.69 |     560 B |        3.04 |
| Mapster     | 56,401.8 μs | 4,877.67 μs | 4,562.57 μs | 129.70 |   21.16 |     136 B |        0.74 |
| Mapperly    |    385.6 μs |    26.10 μs |    24.41 μs |   0.89 |    0.14 |     472 B |        2.57 |

## ColdNested

| Method      | Mean        | Error        | StdDev       | Ratio  | RatioSD | Allocated | Alloc Ratio |
|------------ |------------:|-------------:|-------------:|-------:|--------:|----------:|------------:|
| Manual      |    397.0 μs |     66.45 μs |     62.16 μs |   1.02 |    0.21 |     608 B |        1.00 |
| ValueMapper | 24,677.0 μs |  1,361.88 μs |  1,273.90 μs |  63.52 |    9.63 |    7568 B |       12.45 |
| AutoMapper  | 84,139.6 μs | 10,760.76 μs | 10,065.62 μs | 216.59 |   40.00 |     696 B |        1.14 |
| Mapster     | 49,464.7 μs |  2,153.89 μs |  2,014.75 μs | 127.33 |   18.89 |     608 B |        1.00 |
| Mapperly    |    434.3 μs |     50.18 μs |     46.94 μs |   1.12 |    0.20 |     608 B |        1.00 |

## Collection

| Method      | Mean     | Error    | StdDev   | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      | 332.3 ns |  6.61 ns | 16.83 ns |  1.00 |    0.07 | 0.1273 |      - |   1.56 KB |        1.00 |
| ValueMapper | 725.2 ns |  3.27 ns |  2.90 ns |  2.19 |    0.11 | 0.2728 | 0.0010 |   3.35 KB |        2.15 |
| AutoMapper  | 710.1 ns |  6.81 ns |  6.37 ns |  2.14 |    0.11 | 0.2651 |      - |   3.25 KB |        2.08 |
| Mapster     | 263.6 ns |  1.88 ns |  1.67 ns |  0.80 |    0.04 | 0.1273 |      - |   1.56 KB |        1.00 |
| Mapperly    | 474.4 ns | 21.16 ns | 62.38 ns |  1.43 |    0.20 | 0.1307 | 0.0005 |    1.6 KB |        1.02 |

## Concurrent

| Method      | Mean      | Error     | StdDev    | Median    | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|----------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      |  9.599 ns | 0.3339 ns | 0.9845 ns |  9.651 ns |  1.01 |    0.15 | 0.0058 | 0.0003 |      72 B |        1.00 |
| ValueMapper | 20.873 ns | 0.4085 ns | 0.6937 ns | 20.990 ns |  2.20 |    0.25 | 0.0058 | 0.0001 |      72 B |        1.00 |
| AutoMapper  | 13.682 ns | 0.2713 ns | 0.7739 ns | 13.665 ns |  1.44 |    0.18 | 0.0058 | 0.0001 |      72 B |        1.00 |
| Mapster     |  9.241 ns | 0.3400 ns | 1.0025 ns |  9.695 ns |  0.97 |    0.15 | 0.0058 | 0.0002 |      72 B |        1.00 |
| Mapperly    |  8.873 ns | 0.4501 ns | 1.3271 ns |  8.968 ns |  0.93 |    0.17 | 0.0058 | 0.0002 |      72 B |        1.00 |

## Conversion

| Method      | Mean        | Error     | StdDev     | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |------------:|----------:|-----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |    51.24 ns |  3.456 ns |  10.080 ns |  1.04 |    0.30 | 0.0166 |     208 B |        1.00 |
| ValueMapper | 1,862.28 ns | 99.627 ns | 289.037 ns | 37.81 |    9.71 | 0.0534 |     688 B |        3.31 |
| AutoMapper  |    92.63 ns |  3.308 ns |   9.492 ns |  1.88 |    0.43 | 0.0166 |     208 B |        1.00 |
| Mapster     |    34.44 ns |  0.662 ns |   0.680 ns |  0.70 |    0.14 | 0.0147 |     184 B |        0.88 |
| Mapperly    |    32.82 ns |  0.576 ns |   0.729 ns |  0.67 |    0.14 | 0.0147 |     184 B |        0.88 |

## Custom

| Method      | Mean      | Error     | StdDev    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      | 10.355 ns | 0.2627 ns | 0.5929 ns |  1.00 |    0.08 | 0.0038 |      48 B |        1.00 |
| ValueMapper | 54.849 ns | 0.4127 ns | 0.3659 ns |  5.31 |    0.32 | 0.0038 |      48 B |        1.00 |
| AutoMapper  | 59.259 ns | 0.9740 ns | 0.9110 ns |  5.74 |    0.35 | 0.0038 |      48 B |        1.00 |
| Mapster     |  9.836 ns | 0.2226 ns | 0.3121 ns |  0.95 |    0.06 | 0.0038 |      48 B |        1.00 |
| Mapperly    |  9.666 ns | 0.2192 ns | 0.1943 ns |  0.94 |    0.06 | 0.0038 |      48 B |        1.00 |

## Deep

| Method      | Mean      | Error     | StdDev     | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|-----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |  63.77 ns |  2.173 ns |   6.236 ns |  1.01 |    0.14 | 0.0381 |     480 B |        1.00 |
| ValueMapper | 715.24 ns | 39.321 ns | 114.702 ns | 11.32 |    2.10 | 0.0505 |     640 B |        1.33 |
| AutoMapper  | 122.09 ns |  4.284 ns |  12.291 ns |  1.93 |    0.26 | 0.0381 |     480 B |        1.00 |
| Mapster     |  63.41 ns |  1.626 ns |   4.742 ns |  1.00 |    0.12 | 0.0381 |     480 B |        1.00 |
| Mapperly    |  76.91 ns |  3.243 ns |   9.563 ns |  1.22 |    0.19 | 0.0381 |     480 B |        1.00 |

## Dictionary

| Method      | Mean       | Error    | StdDev    | Median     | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |-----------:|---------:|----------:|-----------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      |   888.4 ns | 22.03 ns |  61.05 ns |   886.8 ns |  1.00 |    0.10 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |
| ValueMapper |   948.7 ns | 38.82 ns | 113.24 ns |   904.0 ns |  1.07 |    0.15 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |
| AutoMapper  | 3,845.9 ns | 55.49 ns |  46.34 ns | 3,857.4 ns |  4.35 |    0.29 | 0.7477 | 0.0153 |   9.22 KB |        2.51 |
| Mapster     | 2,279.9 ns | 95.02 ns | 274.16 ns | 2,192.1 ns |  2.58 |    0.35 | 0.5341 | 0.0076 |   6.55 KB |        1.79 |
| Mapperly    |   754.7 ns | 15.11 ns |  31.87 ns |   756.5 ns |  0.85 |    0.07 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |

## Flat

| Method      | Mean      | Error     | StdDev    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|----------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      | 10.068 ns | 0.2386 ns | 0.2116 ns |  1.00 |    0.03 | 0.0057 |      72 B |        1.00 |
| ValueMapper | 96.338 ns | 1.8428 ns | 3.8058 ns |  9.57 |    0.42 | 0.0057 |      72 B |        1.00 |
| AutoMapper  | 59.003 ns | 0.9196 ns | 0.7679 ns |  5.86 |    0.14 | 0.0057 |      72 B |        1.00 |
| Mapster     | 10.294 ns | 0.2592 ns | 0.5055 ns |  1.02 |    0.05 | 0.0057 |      72 B |        1.00 |
| Mapperly    |  9.925 ns | 0.2445 ns | 0.3180 ns |  0.99 |    0.04 | 0.0057 |      72 B |        1.00 |

## Nested

| Method      | Mean      | Error    | StdDev    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|---------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |  32.48 ns | 0.659 ns |  0.584 ns |  1.00 |    0.02 | 0.0166 |     208 B |        1.00 |
| ValueMapper | 293.83 ns | 5.914 ns | 16.289 ns |  9.05 |    0.52 | 0.0229 |     288 B |        1.38 |
| AutoMapper  |  90.60 ns | 1.800 ns |  2.582 ns |  2.79 |    0.09 | 0.0166 |     208 B |        1.00 |
| Mapster     |  34.29 ns | 0.694 ns |  1.121 ns |  1.06 |    0.04 | 0.0166 |     208 B |        1.00 |
| Mapperly    |  37.89 ns | 0.735 ns |  1.187 ns |  1.17 |    0.04 | 0.0166 |     208 B |        1.00 |

## Order

| Method      | Mean       | Error    | StdDev   | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |-----------:|---------:|---------:|------:|--------:|-------:|----------:|------------:|
| Manual      |   131.7 ns |  2.71 ns |  7.33 ns |  1.00 |    0.08 | 0.0694 |     872 B |        1.00 |
| ValueMapper | 2,217.6 ns | 35.49 ns | 29.64 ns | 16.88 |    0.93 | 0.1945 |    2488 B |        2.85 |
| AutoMapper  |   246.5 ns |  4.73 ns |  5.06 ns |  1.88 |    0.11 | 0.0844 |    1064 B |        1.22 |
| Mapster     |   139.4 ns |  2.82 ns |  4.71 ns |  1.06 |    0.07 | 0.0694 |     872 B |        1.00 |
| Mapperly    |   155.2 ns |  3.00 ns |  6.00 ns |  1.18 |    0.08 | 0.0725 |     912 B |        1.05 |
