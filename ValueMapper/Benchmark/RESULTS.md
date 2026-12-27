# Measured results

Measured 2026-12-28 at commit 3cb3b0f on one developer laptop/desktop (Intel(R) Core(TM) Ultra 7 155H), .NET 8.0.31, BenchmarkDotNet 0.15.1. Absolute times vary by machine. Scenario definitions and limitations are in [README.md](README.md).

## Summary

- Warm flat (102 ns vs 10 ns manual), nested (260 ns vs 36 ns) and conversion (1,642 ns vs 39 ns) mapping are considerably slower than Mapster and Mapperly.
- Dictionaries are on par with the manual baseline.
- Collections allocate about 2.1x the manual baseline.
- Cold start is about half of Mapster's time and far above Mapperly's, which generates code at build time.
- Parallel MapList (320 us) is faster than sequential ValueMapper (1,022 us) but slower than single-threaded Mapster and Mapperly (about 145 us).

## Flat

| Method      | Mean       | Error     | StdDev    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |-----------:|----------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |   9.567 ns | 0.2567 ns | 0.4629 ns |  1.00 |    0.07 | 0.0057 |      72 B |        1.00 |
| ValueMapper | 102.394 ns | 2.1144 ns | 3.1648 ns | 10.73 |    0.60 | 0.0057 |      72 B |        1.00 |
| Mapster     |  10.984 ns | 0.2725 ns | 0.7226 ns |  1.15 |    0.09 | 0.0057 |      72 B |        1.00 |
| Mapperly    |  10.018 ns | 0.2523 ns | 0.5797 ns |  1.05 |    0.08 | 0.0057 |      72 B |        1.00 |

## Nested

| Method      | Mean      | Error    | StdDev    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |----------:|---------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |  36.07 ns | 0.725 ns |  1.846 ns |  1.00 |    0.07 | 0.0166 |     208 B |        1.00 |
| ValueMapper | 259.66 ns | 5.362 ns | 15.809 ns |  7.22 |    0.57 | 0.0229 |     288 B |        1.38 |
| Mapster     |  35.95 ns | 0.784 ns |  1.529 ns |  1.00 |    0.07 | 0.0166 |     208 B |        1.00 |
| Mapperly    |  38.53 ns | 0.675 ns |  0.631 ns |  1.07 |    0.06 | 0.0166 |     208 B |        1.00 |

## Collection

| Method      | Mean     | Error    | StdDev   | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |---------:|---------:|---------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      | 358.3 ns |  7.65 ns | 21.06 ns |  1.00 |    0.08 | 0.1268 |      - |   1.56 KB |        1.00 |
| ValueMapper | 792.5 ns | 15.02 ns | 21.06 ns |  2.22 |    0.14 | 0.2728 | 0.0019 |   3.35 KB |        2.15 |
| Mapster     | 289.1 ns |  2.98 ns |  2.32 ns |  0.81 |    0.05 | 0.1273 |      - |   1.56 KB |        1.00 |
| Mapperly    | 457.5 ns |  9.13 ns | 11.88 ns |  1.28 |    0.08 | 0.1307 | 0.0005 |    1.6 KB |        1.02 |

## Dictionary

| Method      | Mean       | Error    | StdDev   | Ratio | RatioSD | Gen0   | Gen1   | Allocated | Alloc Ratio |
|------------ |-----------:|---------:|---------:|------:|--------:|-------:|-------:|----------:|------------:|
| Manual      |   769.4 ns |  8.16 ns | 13.86 ns |  1.00 |    0.03 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |
| ValueMapper |   829.0 ns | 16.49 ns | 29.74 ns |  1.08 |    0.04 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |
| Mapster     | 2,167.8 ns | 19.09 ns | 16.93 ns |  2.82 |    0.05 | 0.5341 | 0.0076 |   6.55 KB |        1.79 |
| Mapperly    |   771.4 ns |  7.83 ns |  6.53 ns |  1.00 |    0.02 | 0.2995 | 0.0019 |   3.67 KB |        1.00 |

## Conversion

| Method      | Mean        | Error     | StdDev    | Ratio | RatioSD | Gen0   | Allocated | Alloc Ratio |
|------------ |------------:|----------:|----------:|------:|--------:|-------:|----------:|------------:|
| Manual      |    39.48 ns |  0.913 ns |  2.606 ns |  1.00 |    0.09 | 0.0166 |     208 B |        1.00 |
| ValueMapper | 1,642.45 ns | 31.197 ns | 29.182 ns | 41.77 |    2.71 | 0.0534 |     688 B |        3.31 |
| Mapster     |    37.24 ns |  0.794 ns |  0.882 ns |  0.95 |    0.06 | 0.0147 |     184 B |        0.88 |
| Mapperly    |    33.67 ns |  0.731 ns |  1.963 ns |  0.86 |    0.07 | 0.0147 |     184 B |        0.88 |

## Bulk

| Method                       | Mean       | Error    | StdDev   | Median     | Ratio | RatioSD | Gen0    | Gen1    | Allocated | Alloc Ratio |
|----------------------------- |-----------:|---------:|---------:|-----------:|------:|--------:|--------:|--------:|----------:|------------:|
| Manual                       |   162.3 us |  5.04 us | 14.39 us |   161.1 us |  1.01 |    0.12 | 63.7207 | 24.4141 |  781.3 KB |        1.00 |
| ValueMapper_MapList_Parallel |   320.5 us |  6.24 us |  8.12 us |   318.3 us |  1.99 |    0.17 | 77.1484 | 41.5039 | 940.64 KB |        1.20 |
| ValueMapper_Sequential       | 1,022.3 us | 20.40 us | 50.44 us | 1,003.7 us |  6.35 |    0.62 | 62.5000 | 21.4844 | 781.41 KB |        1.00 |
| Mapster                      |   146.6 us |  2.91 us |  4.52 us |   146.9 us |  0.91 |    0.08 | 63.7207 | 24.4141 |  781.3 KB |        1.00 |
| Mapperly                     |   141.4 us |  2.80 us |  5.85 us |   141.3 us |  0.88 |    0.08 | 63.7207 | 24.4141 |  781.3 KB |        1.00 |

## ColdFlat

| Method      | Mean        | Error       | StdDev      | Ratio  | RatioSD | Allocated | Alloc Ratio |
|------------ |------------:|------------:|------------:|-------:|--------:|----------:|------------:|
| Manual      |    437.9 us |   117.25 us |   109.68 us |   1.04 |    0.31 |     472 B |        1.00 |
| ValueMapper | 35,332.5 us | 5,748.95 us | 5,377.57 us |  83.90 |   18.68 |    1432 B |        3.03 |
| Mapster     | 72,146.1 us | 5,098.99 us | 4,769.60 us | 171.32 |   30.39 |     472 B |        1.00 |
| Mapperly    |    432.0 us |    53.93 us |    50.44 us |   1.03 |    0.21 |     472 B |        1.00 |

## ColdNested

| Method      | Mean        | Error       | StdDev      | Ratio  | RatioSD | Allocated | Alloc Ratio |
|------------ |------------:|------------:|------------:|-------:|--------:|----------:|------------:|
| Manual      |    450.8 us |    92.76 us |    86.76 us |   1.03 |    0.25 |     608 B |        1.00 |
| ValueMapper | 31,659.6 us | 4,255.92 us | 3,980.99 us |  72.34 |   14.58 |    7568 B |       12.45 |
| Mapster     | 61,565.1 us | 3,282.44 us | 3,070.40 us | 140.68 |   23.45 |     320 B |        0.53 |
| Mapperly    |    522.5 us |   158.96 us |   148.69 us |   1.19 |    0.38 |     272 B |        0.45 |
