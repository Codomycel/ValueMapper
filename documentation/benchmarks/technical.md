# Technical benchmark report

Source commit `aad50d40c048afd0ebcc63a234dde562f21043a4`. (That commit is now `8004aab`: history was rewritten after the measurements.) Raw data: [dataset.json](dataset.json). Every table and chart in this documentation is generated from that file by `ValueMapper/Benchmark/report.py`.

## Environment

| Item | Value |
|---|---|
| OsVersion | Windows 11 (10.0.26200.10251) |
| ProcessorName | Unknown processor |
| PhysicalCoreCount | None |
| LogicalCoreCount | None |
| RuntimeVersion | .NET 8.0.31 (8.0.3126.42015) |
| Architecture | X64 |
| DotNetCliVersion | 10.0.405 |
| BenchmarkDotNetVersion | 0.15.1 |
| HasRyuJit | True |
| Configuration | RELEASE |

Libraries: ValueMapper 1.3.0, AutoMapper 17.0.0, Mapster 10.0.16, Mapperly 4.3.1; ValueMapper 1.2.7 from NuGet.

## Method

- Three full runs of each suite, alternating, with no other benchmark running; BenchmarkDotNet default jobs, Release, memory diagnoser.
- First-use figures: one call in each of 15 fresh processes per run.
- Outputs are checked against hand-written code before timing; a mapper must not share mutable objects with the source.
- Figures below are the mean of the three run means. The range is the lowest and highest run mean. A time position is shared only when the 90% confidence interval of the per-run ratio to its first library lies within 3% (`ValueMapper/Benchmark/stats.py`); memory positions when byte counts are equal.
- 1.2.7 is measured by `ValueMapper/Benchmark.Historical` with the same data and job settings.

## Reproduce

```sh
cd ValueMapper/Benchmark
dotnet run -c Release -- --filter "Benchmark.Comparison*" --exporters json github --artifacts <dir>/current-run1
cd ../Benchmark.Historical
dotnet run -c Release -- --filter "*" --exporters json github --artifacts <dir>/v127-run1
# repeat for run2 and run3, write the commit SHA to <dir>/commit.txt, then
python ../Benchmark/report.py collect <dir> && python ../Benchmark/report.py render
```

## Historical comparison: 1.2.7 and 1.3.0

Against 1.2.7, 1.3.0 is faster in 10 of 12 comparable scenarios, slower in 1 and unchanged in 1.

| Scenario | 1.2.7 | 1.3.0 | Difference | Time reduction | Speed-up | Memory 1.2.7 | Memory 1.3.0 | Memory reduction | Throughput 1.2.7 | Throughput 1.3.0 |
|---|---|---|---|---|---|---|---|---|---|---|
| Simple object | 87.0 ns | 11.0 ns | −76.0 ns | 87% | 7.93× | 72 B | 72 B | 0% | 11.5 M/s | 91.2 M/s |
| Renamed and ignored properties | 47.3 ns | 12.2 ns | −35.1 ns | 74% | 3.88× | 48 B | 48 B | 0% | 21.1 M/s | 82.0 M/s |
| Nullable values | not comparable | 6.68 ns | – | – | – | – | 80 B | – | – | 149.7 M/s |
| Nested objects | 222.6 ns | 37.8 ns | −184.9 ns | 83% | 5.90× | 288 B | 208 B | 28% | 4.5 M/s | 26.5 M/s |
| Deeply nested objects | 414.5 ns | 60.6 ns | −353.8 ns | 85% | 6.84× | 640 B | 480 B | 25% | 2.4 M/s | 16.5 M/s |
| Order with lines | not comparable | 178.1 ns | – | – | – | – | 872 B | – | – | 5.6 M/s |
| Collections | not comparable | 341.0 ns | – | – | – | – | 1.6 KB | – | – | 2.9 M/s |
| Array of objects * | 8.58 µs | 1.49 µs | −7.09 µs | 83% | 5.76× | 8.7 KB | 7.9 KB | 9% | 116.5 K/s | 670.7 K/s |
| Dictionaries * | 54.6 ns | 754.2 ns | +699.7 ns | -1282% | 0.07× | 192 B | 3.7 KB | -1858% | 18.3 M/s | 1.3 M/s |
| Type conversions | not comparable | 34.7 ns | – | – | – | – | 184 B | – | – | 28.8 M/s |
| Bulk: 100 objects | 8.04 µs | 1.25 µs | −6.78 µs | 84% | 6.41× | 8.7 KB | 8.7 KB | -0% | 124.4 K/s | 797.6 K/s |
| Bulk: 1,000 objects | 31.5 µs | 12.2 µs | −19.4 µs | 61% | 2.59× | 96.8 KB | 86.1 KB | 11% | 31.7 K/s | 82.1 K/s |
| Bulk: 10,000 objects | 273.0 µs | 121.8 µs | −151.2 µs | 55% | 2.24× | 940.6 KB | 940.6 KB | 0% | 3.7 K/s | 8.2 K/s |
| Concurrent use | 16.6 ns | 9.03 ns | −7.62 ns | 46% | 1.84× | 72 B | 72 B | 0% | 60.1 M/s | 110.8 M/s |
| First use: simple object | 26.7 ms | 23.3 ms | −3.35 ms | 13% | 1.14× | – | – | – | 37/s | 43/s |
| First use: nested object | 26.1 ms | 25.6 ms | −434.9 µs | 2% | 1.02× | – | – | – | 38/s | 39/s |

- Collections: 1.2.7 returns a wrong result (converted list left null).
- Type conversions: 1.2.7 returns a wrong result (several values left empty).
- Nullable values: 1.2.7 returns a wrong result (every value null).
- Order with lines: 1.2.7 returns a wrong result (status and order lines not copied).
- Dictionaries (*): 1.2.7 did not copy: it shared the source dictionaries, so it did less work.
- Array of objects (*): 1.2.7 has no MapToArray; MapList(...).ToArray() was measured.

## Competitive results, ranked by time

### Simple object

Input: seven plain properties.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 10.0 ns | 9.39 ns – 11.0 ns | 0.99× | 72 B | 99.8 M/s |
| 2 | Mapster | 10.5 ns | 9.89 ns – 11.7 ns | 1.04× | 72 B | 95.0 M/s |
| 3 | **ValueMapper** | 11.0 ns | 10.5 ns – 11.8 ns | 1.08× | 72 B | 91.2 M/s |
| 4 | AutoMapper | 58.2 ns | 54.7 ns – 63.9 ns | 5.75× | 72 B | 17.2 M/s |
| ref | hand-written | 10.1 ns | 9.03 ns – 11.5 ns | 1.00× | 72 B | 98.9 M/s |

Memory, lowest first: 1. ValueMapper (72 B), 1. AutoMapper (72 B), 1. Mapster (72 B), 1. Mapperly (72 B).

### Renamed and ignored properties

Input: two renamed, one ignored.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 10.2 ns | 9.86 ns – 10.4 ns | 0.98× | 48 B | 97.8 M/s |
| 2 | Mapster | 10.8 ns | 10.2 ns – 11.2 ns | 1.04× | 48 B | 92.3 M/s |
| 3 | **ValueMapper** | 12.2 ns | 10.9 ns – 14.1 ns | 1.17× | 48 B | 82.0 M/s |
| 4 | AutoMapper | 55.3 ns | 52.9 ns – 58.8 ns | 5.33× | 48 B | 18.1 M/s |
| ref | hand-written | 10.4 ns | 9.59 ns – 11.6 ns | 1.00× | 48 B | 96.3 M/s |

Memory, lowest first: 1. ValueMapper (48 B), 1. AutoMapper (48 B), 1. Mapster (48 B), 1. Mapperly (48 B).

### Nullable values

Input: five optional values.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 5.52 ns | 5.41 ns – 5.60 ns | 1.00× | 80 B | 181.2 M/s |
| 2 | **ValueMapper** | 6.68 ns | 6.61 ns – 6.79 ns | 1.21× | 80 B | 149.7 M/s |
| 3 | Mapster | 16.0 ns | 15.9 ns – 16.1 ns | 2.90× | 80 B | 62.5 M/s |
| 4 | AutoMapper | 52.1 ns | 50.6 ns – 53.0 ns | 9.46× | 80 B | 19.2 M/s |
| ref | hand-written | 5.51 ns | 5.33 ns – 5.79 ns | 1.00× | 80 B | 181.3 M/s |

Memory, lowest first: 1. ValueMapper (80 B), 1. AutoMapper (80 B), 1. Mapster (80 B), 1. Mapperly (80 B).

### Nested objects

Input: two levels.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster | 32.6 ns | 31.7 ns – 34.1 ns | 0.95× | 208 B | 30.7 M/s |
| 2 | Mapperly | 34.9 ns | 33.3 ns – 37.1 ns | 1.01× | 208 B | 28.7 M/s |
| 3 | **ValueMapper** | 37.8 ns | 36.3 ns – 39.9 ns | 1.10× | 208 B | 26.5 M/s |
| 4 | AutoMapper | 86.4 ns | 80.5 ns – 89.5 ns | 2.51× | 208 B | 11.6 M/s |
| ref | hand-written | 34.4 ns | 32.9 ns – 36.4 ns | 1.00× | 208 B | 29.0 M/s |

Memory, lowest first: 1. ValueMapper (208 B), 1. AutoMapper (208 B), 1. Mapster (208 B), 1. Mapperly (208 B).

### Deeply nested objects

Input: five levels.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 52.1 ns | 49.9 ns – 53.8 ns | 0.91× | 480 B | 19.2 M/s |
| 2 | Mapster | 57.1 ns | 55.8 ns – 59.6 ns | 1.00× | 480 B | 17.5 M/s |
| 3 | **ValueMapper** | 60.6 ns | 59.7 ns – 61.8 ns | 1.06× | 480 B | 16.5 M/s |
| 4 | AutoMapper | 107.2 ns | 102.3 ns – 114.8 ns | 1.87× | 480 B | 9.3 M/s |
| ref | hand-written | 57.3 ns | 55.0 ns – 60.4 ns | 1.00× | 480 B | 17.5 M/s |

Memory, lowest first: 1. ValueMapper (480 B), 1. AutoMapper (480 B), 1. Mapster (480 B), 1. Mapperly (480 B).

### Order with lines

Input: nested customer and ten order lines.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster | 134.0 ns | 126.6 ns – 147.8 ns | 1.06× | 872 B | 7.5 M/s |
| 2 | Mapperly | 146.9 ns | 138.4 ns – 158.0 ns | 1.16× | 912 B | 6.8 M/s |
| 3 | **ValueMapper** | 178.1 ns | 172.1 ns – 186.9 ns | 1.41× | 872 B | 5.6 M/s |
| 4 | AutoMapper | 252.4 ns | 232.8 ns – 282.2 ns | 2.00× | 1.0 KB | 4.0 M/s |
| ref | hand-written | 126.4 ns | 120.6 ns – 136.8 ns | 1.00× | 872 B | 7.9 M/s |

Memory, lowest first: 1. ValueMapper (872 B), 1. Mapster (872 B), 3. Mapperly (912 B), 4. AutoMapper (1.0 KB).

### Collections

Input: a text list, a number array and a converted list.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster | 273.4 ns | 260.7 ns – 285.8 ns | 0.83× | 1.6 KB | 3.7 M/s |
| 2 | **ValueMapper** | 341.0 ns | 323.2 ns – 362.7 ns | 1.03× | 1.6 KB | 2.9 M/s |
| 3 | Mapperly | 412.4 ns | 393.0 ns – 440.3 ns | 1.25× | 1.6 KB | 2.4 M/s |
| 4 | AutoMapper | 683.5 ns | 668.2 ns – 709.9 ns | 2.07× | 3.2 KB | 1.5 M/s |
| ref | hand-written | 329.5 ns | 312.2 ns – 363.2 ns | 1.00× | 1.6 KB | 3.0 M/s |

Memory, lowest first: 1. ValueMapper (1.6 KB), 1. Mapster (1.6 KB), 3. Mapperly (1.6 KB), 4. AutoMapper (3.2 KB).

### Array of objects

Input: 100 objects into an array.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 1.01 µs | 997.0 ns – 1.03 µs | 0.97× | 7.8 KB | 991.1 K/s |
| 2 | Mapster | 1.03 µs | 1.01 µs – 1.05 µs | 0.99× | 7.8 KB | 966.3 K/s |
| 3 | AutoMapper | 1.17 µs | 1.15 µs – 1.18 µs | 1.12× | 7.8 KB | 856.4 K/s |
| 4 | **ValueMapper** | 1.49 µs | 1.48 µs – 1.51 µs | 1.43× | 7.9 KB | 670.7 K/s |
| ref | hand-written | 1.04 µs | 988.9 ns – 1.07 µs | 1.00× | 7.8 KB | 960.1 K/s |

Memory, lowest first: 1. AutoMapper (7.8 KB), 1. Mapster (7.8 KB), 1. Mapperly (7.8 KB), 4. ValueMapper (7.9 KB).

### Dictionaries

Input: two dictionaries of 50 entries.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 740.7 ns | 713.1 ns – 773.2 ns | 1.00× | 3.7 KB | 1.4 M/s |
| 2 | **ValueMapper** | 754.2 ns | 726.9 ns – 805.8 ns | 1.02× | 3.7 KB | 1.3 M/s |
| 3 | Mapster | 2.33 µs | 2.22 µs – 2.52 µs | 3.15× | 6.6 KB | 429.7 K/s |
| 4 | AutoMapper | 3.35 µs | 3.33 µs – 3.37 µs | 4.54× | 9.2 KB | 298.1 K/s |
| ref | hand-written | 739.4 ns | 701.8 ns – 799.2 ns | 1.00× | 3.7 KB | 1.4 M/s |

Memory, lowest first: 1. ValueMapper (3.7 KB), 1. Mapperly (3.7 KB), 3. Mapster (6.6 KB), 4. AutoMapper (9.2 KB).

### Type conversions

Input: nine converted values.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 31.2 ns | 29.1 ns – 34.3 ns | 0.80× | 184 B | 32.1 M/s |
| 2 | **ValueMapper** | 34.7 ns | 33.3 ns – 36.8 ns | 0.89× | 184 B | 28.8 M/s |
| 3 | Mapster | 35.1 ns | 32.8 ns – 39.2 ns | 0.90× | 184 B | 28.5 M/s |
| 4 | AutoMapper | 85.3 ns | 80.8 ns – 93.8 ns | 2.19× | 208 B | 11.7 M/s |
| ref | hand-written | 38.9 ns | 35.9 ns – 44.5 ns | 1.00× | 208 B | 25.7 M/s |

Memory, lowest first: 1. ValueMapper (184 B), 1. Mapster (184 B), 1. Mapperly (184 B), 4. AutoMapper (208 B).

### Bulk: 100 objects

Input: a list of 100.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 1.18 µs | 1.10 µs – 1.28 µs | 0.93× | 7.9 KB | 848.6 K/s |
| 2 | Mapster | 1.21 µs | 1.13 µs – 1.28 µs | 0.96× | 7.9 KB | 826.7 K/s |
| 3 | **ValueMapper** | 1.25 µs | 1.14 µs – 1.36 µs | 0.99× | 8.7 KB | 797.6 K/s |
| 4 | AutoMapper | 1.60 µs | 1.47 µs – 1.69 µs | 1.26× | 9.2 KB | 626.1 K/s |
| ref | hand-written | 1.26 µs | 1.16 µs – 1.37 µs | 1.00× | 7.9 KB | 791.1 K/s |
| – | ValueMapper `MapToExistingList` (one thread) | 1.22 µs | 1.13 µs – 1.32 µs | 0.97× | 7.9 KB | 816.6 K/s |

Memory, lowest first: 1. Mapster (7.9 KB), 1. Mapperly (7.9 KB), 3. ValueMapper (8.7 KB), 4. AutoMapper (9.2 KB).

### Bulk: 1,000 objects

Input: a list of 1,000.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | **ValueMapper** | 12.2 µs | 11.2 µs – 13.1 µs | 1.01× | 86.1 KB | 82.1 K/s |
| 1 | Mapster | 12.2 µs | 11.3 µs – 12.9 µs | 1.01× | 78.2 KB | 81.9 K/s |
| 3 | Mapperly | 12.5 µs | 11.2 µs – 13.6 µs | 1.03× | 78.2 KB | 80.2 K/s |
| 4 | AutoMapper | 14.9 µs | 13.7 µs – 16.1 µs | 1.24× | 86.5 KB | 66.9 K/s |
| ref | hand-written | 12.1 µs | 11.5 µs – 13.1 µs | 1.00× | 78.2 KB | 82.7 K/s |
| – | ValueMapper `MapToExistingList` (one thread) | 12.2 µs | 11.8 µs – 12.6 µs | 1.01× | 78.2 KB | 82.1 K/s |

Memory, lowest first: 1. Mapster (78.2 KB), 1. Mapperly (78.2 KB), 3. ValueMapper (86.1 KB), 4. AutoMapper (86.5 KB).

### Bulk: 10,000 objects

Input: a list of 10,000.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | **ValueMapper** | 121.8 µs | 114.5 µs – 132.6 µs | 0.86× | 940.6 KB | 8.2 K/s |
| 2 | Mapster | 141.1 µs | 133.0 µs – 147.2 µs | 0.99× | 781.3 KB | 7.1 K/s |
| 3 | Mapperly | 149.2 µs | 142.7 µs – 156.3 µs | 1.05× | 781.3 KB | 6.7 K/s |
| 4 | AutoMapper | 517.5 µs | 478.7 µs – 589.5 µs | 3.64× | 959.5 KB | 1.9 K/s |
| ref | hand-written | 142.0 µs | 131.7 µs – 150.1 µs | 1.00× | 781.3 KB | 7.0 K/s |
| – | ValueMapper `MapToExistingList` (one thread) | 146.9 µs | 136.4 µs – 155.5 µs | 1.03× | 781.3 KB | 6.8 K/s |

Memory, lowest first: 1. Mapster (781.3 KB), 1. Mapperly (781.3 KB), 3. ValueMapper (940.6 KB), 4. AutoMapper (959.5 KB).

### Concurrent use

Input: every processor core mapping at once, per object.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 8.83 ns | 8.00 ns – 9.39 ns | 0.99× | 72 B | 113.3 M/s |
| 2 | **ValueMapper** | 9.03 ns | 8.04 ns – 9.79 ns | 1.02× | 72 B | 110.8 M/s |
| 3 | Mapster | 9.61 ns | 9.43 ns – 9.74 ns | 1.08× | 72 B | 104.0 M/s |
| 4 | AutoMapper | 13.2 ns | 12.4 ns – 13.9 ns | 1.49× | 72 B | 75.8 M/s |
| ref | hand-written | 8.87 ns | 7.86 ns – 9.41 ns | 1.00× | 72 B | 112.7 M/s |

Memory, lowest first: 1. ValueMapper (72 B), 1. AutoMapper (72 B), 1. Mapster (72 B), 1. Mapperly (72 B).

### First use: simple object

Input: first call in a new process.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 416.8 µs | 372.9 µs – 455.9 µs | 1.02× | – | 2.4 K/s |
| 2 | **ValueMapper** | 23.3 ms | 23.0 ms – 23.5 ms | 57.02× | – | 43/s |
| 3 | Mapster | 68.3 ms | 61.8 ms – 77.1 ms | 166.95× | – | 15/s |
| 4 | AutoMapper | 93.0 ms | 89.9 ms – 94.7 ms | 227.51× | – | 11/s |
| ref | hand-written | 408.9 µs | 403.3 µs – 412.5 µs | 1.00× | – | 2.4 K/s |

Memory is not reported: BenchmarkDotNet measures it on an already-warm call.

### First use: nested object

Input: first call in a new process.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 525.0 µs | 511.4 µs – 541.0 µs | 1.24× | – | 1.9 K/s |
| 2 | **ValueMapper** | 25.6 ms | 24.6 ms – 26.5 ms | 60.58× | – | 39/s |
| 3 | Mapster | 67.7 ms | 65.2 ms – 69.1 ms | 160.07× | – | 15/s |
| 4 | AutoMapper | 95.2 ms | 89.5 ms – 98.8 ms | 225.15× | – | 11/s |
| ref | hand-written | 423.0 µs | 402.3 µs – 458.0 µs | 1.00× | – | 2.4 K/s |

Memory is not reported: BenchmarkDotNet measures it on an already-warm call.

## Every run

Error is half of the 99.9% confidence interval. Gen0/1/2 are collections per 1,000 operations.

| Suite | Scenario | Method | Run | Mean | Median | Error | StdDev | N | Allocated | Gen0/1/2 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1.3.0 | Array | AutoMapper | 1 | 1.17 µs | 1.15 µs | 23.0 ns | 35.9 ns | 32 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | AutoMapper | 2 | 1.15 µs | 1.15 µs | 22.9 ns | 22.5 ns | 16 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | AutoMapper | 3 | 1.18 µs | 1.18 µs | 22.7 ns | 40.4 ns | 40 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | Manual | 1 | 1.07 µs | 1.07 µs | 27.8 ns | 81.6 ns | 99 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | Manual | 2 | 988.9 ns | 983.9 ns | 15.2 ns | 19.2 ns | 23 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | Manual | 3 | 1.06 µs | 1.06 µs | 20.5 ns | 19.2 ns | 15 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | Mapperly | 1 | 1.00 µs | 991.2 ns | 20.0 ns | 29.4 ns | 29 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | Mapperly | 2 | 1.03 µs | 1.02 µs | 12.1 ns | 11.3 ns | 15 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | Mapperly | 3 | 997.0 ns | 996.6 ns | 12.3 ns | 11.5 ns | 15 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | Mapster | 1 | 1.05 µs | 1.04 µs | 20.7 ns | 26.9 ns | 24 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | Mapster | 2 | 1.04 µs | 1.03 µs | 20.5 ns | 40.6 ns | 48 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | Mapster | 3 | 1.01 µs | 1.00 µs | 20.0 ns | 28.7 ns | 28 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.3.0 | Array | ValueMapper | 1 | 1.48 µs | 1.46 µs | 25.5 ns | 41.9 ns | 35 | 7.9 KB | 0.643 / 0.017 / 0.000 |
| 1.3.0 | Array | ValueMapper | 2 | 1.51 µs | 1.52 µs | 30.3 ns | 26.8 ns | 14 | 7.9 KB | 0.643 / 0.017 / 0.000 |
| 1.3.0 | Array | ValueMapper | 3 | 1.49 µs | 1.48 µs | 29.1 ns | 45.3 ns | 32 | 7.9 KB | 0.643 / 0.017 / 0.000 |
| 1.3.0 | Bulk100 | AutoMapper | 1 | 1.69 µs | 1.68 µs | 33.6 ns | 79.9 ns | 67 | 9.2 KB | 0.748 / 0.021 / 0.000 |
| 1.3.0 | Bulk100 | AutoMapper | 2 | 1.64 µs | 1.64 µs | 32.2 ns | 61.3 ns | 45 | 9.2 KB | 0.748 / 0.021 / 0.000 |
| 1.3.0 | Bulk100 | AutoMapper | 3 | 1.47 µs | 1.47 µs | 7.23 ns | 6.03 ns | 13 | 9.2 KB | 0.748 / 0.021 / 0.000 |
| 1.3.0 | Bulk100 | Manual | 1 | 1.37 µs | 1.37 µs | 25.8 ns | 21.6 ns | 13 | 7.9 KB | 0.641 / 0.015 / 0.000 |
| 1.3.0 | Bulk100 | Manual | 2 | 1.27 µs | 1.25 µs | 25.1 ns | 65.8 ns | 80 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| 1.3.0 | Bulk100 | Manual | 3 | 1.16 µs | 1.14 µs | 23.0 ns | 57.2 ns | 73 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| 1.3.0 | Bulk100 | Mapperly | 1 | 1.28 µs | 1.28 µs | 24.3 ns | 22.7 ns | 15 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| 1.3.0 | Bulk100 | Mapperly | 2 | 1.15 µs | 1.13 µs | 22.5 ns | 45.9 ns | 51 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| 1.3.0 | Bulk100 | Mapperly | 3 | 1.10 µs | 1.09 µs | 17.3 ns | 23.1 ns | 25 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| 1.3.0 | Bulk100 | Mapster | 1 | 1.28 µs | 1.28 µs | 23.1 ns | 39.3 ns | 37 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| 1.3.0 | Bulk100 | Mapster | 2 | 1.22 µs | 1.23 µs | 24.1 ns | 32.1 ns | 25 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| 1.3.0 | Bulk100 | Mapster | 3 | 1.13 µs | 1.12 µs | 22.7 ns | 48.3 ns | 55 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| 1.3.0 | Bulk100 | ValueMapper_MapList_Parallel | 1 | 1.36 µs | 1.35 µs | 32.5 ns | 95.4 ns | 99 | 8.7 KB | 0.711 / 0.021 / 0.000 |
| 1.3.0 | Bulk100 | ValueMapper_MapList_Parallel | 2 | 1.26 µs | 1.25 µs | 25.2 ns | 58.9 ns | 65 | 8.7 KB | 0.711 / 0.021 / 0.000 |
| 1.3.0 | Bulk100 | ValueMapper_MapList_Parallel | 3 | 1.14 µs | 1.14 µs | 16.1 ns | 13.4 ns | 13 | 8.7 KB | 0.711 / 0.021 / 0.000 |
| 1.3.0 | Bulk100 | ValueMapper_Sequential | 1 | 1.32 µs | 1.30 µs | 25.5 ns | 73.2 ns | 95 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| 1.3.0 | Bulk100 | ValueMapper_Sequential | 2 | 1.22 µs | 1.22 µs | 19.8 ns | 17.6 ns | 14 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| 1.3.0 | Bulk100 | ValueMapper_Sequential | 3 | 1.13 µs | 1.13 µs | 5.22 ns | 4.63 ns | 14 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| 1.3.0 | Bulk1000 | AutoMapper | 1 | 16.1 µs | 16.2 µs | 174.8 ns | 136.4 ns | 12 | 86.5 KB | 7.050 / 1.404 / 0.000 |
| 1.3.0 | Bulk1000 | AutoMapper | 2 | 15.0 µs | 14.9 µs | 279.7 ns | 261.6 ns | 15 | 86.5 KB | 7.050 / 1.404 / 0.000 |
| 1.3.0 | Bulk1000 | AutoMapper | 3 | 13.7 µs | 13.6 µs | 254.0 ns | 364.2 ns | 28 | 86.5 KB | 7.050 / 1.404 / 0.000 |
| 1.3.0 | Bulk1000 | Manual | 1 | 13.1 µs | 13.1 µs | 251.8 ns | 235.6 ns | 15 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| 1.3.0 | Bulk1000 | Manual | 2 | 11.7 µs | 11.7 µs | 141.1 ns | 117.8 ns | 13 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| 1.3.0 | Bulk1000 | Manual | 3 | 11.5 µs | 11.3 µs | 227.7 ns | 541.0 ns | 67 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| 1.3.0 | Bulk1000 | Mapperly | 1 | 13.6 µs | 13.5 µs | 271.1 ns | 714.1 ns | 81 | 78.2 KB | 6.378 / 1.190 / 0.000 |
| 1.3.0 | Bulk1000 | Mapperly | 2 | 12.6 µs | 12.6 µs | 249.4 ns | 486.5 ns | 47 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| 1.3.0 | Bulk1000 | Mapperly | 3 | 11.2 µs | 11.2 µs | 185.3 ns | 206.0 ns | 19 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| 1.3.0 | Bulk1000 | Mapster | 1 | 12.9 µs | 13.0 µs | 258.5 ns | 609.4 ns | 66 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| 1.3.0 | Bulk1000 | Mapster | 2 | 12.4 µs | 12.4 µs | 241.6 ns | 447.9 ns | 43 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| 1.3.0 | Bulk1000 | Mapster | 3 | 11.3 µs | 11.1 µs | 222.4 ns | 464.1 ns | 53 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| 1.3.0 | Bulk1000 | ValueMapper_MapList_Parallel | 1 | 13.1 µs | 12.9 µs | 256.5 ns | 512.3 ns | 49 | 86.1 KB | 7.019 / 1.404 / 0.000 |
| 1.3.0 | Bulk1000 | ValueMapper_MapList_Parallel | 2 | 12.3 µs | 12.2 µs | 234.9 ns | 386.0 ns | 35 | 86.1 KB | 7.019 / 1.404 / 0.000 |
| 1.3.0 | Bulk1000 | ValueMapper_MapList_Parallel | 3 | 11.2 µs | 11.2 µs | 203.1 ns | 169.6 ns | 13 | 86.1 KB | 7.019 / 1.404 / 0.000 |
| 1.3.0 | Bulk1000 | ValueMapper_Sequential | 1 | 12.6 µs | 12.6 µs | 155.8 ns | 138.1 ns | 14 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| 1.3.0 | Bulk1000 | ValueMapper_Sequential | 2 | 12.1 µs | 12.1 µs | 148.7 ns | 124.2 ns | 13 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| 1.3.0 | Bulk1000 | ValueMapper_Sequential | 3 | 11.8 µs | 11.8 µs | 236.2 ns | 518.4 ns | 58 | 78.2 KB | 6.378 / 1.190 / 0.000 |
| 1.3.0 | Bulk10000 | AutoMapper | 1 | 484.2 µs | 477.1 µs | 9.60 µs | 20.0 µs | 53 | 959.5 KB | 83.008 / 82.031 / 41.016 |
| 1.3.0 | Bulk10000 | AutoMapper | 2 | 478.7 µs | 478.7 µs | 5.66 µs | 10.5 µs | 43 | 959.5 KB | 83.008 / 82.031 / 41.016 |
| 1.3.0 | Bulk10000 | AutoMapper | 3 | 589.5 µs | 469.2 µs | 70.5 µs | 207.9 µs | 100 | 959.5 KB | 83.008 / 82.031 / 41.016 |
| 1.3.0 | Bulk10000 | Manual | 1 | 150.1 µs | 149.1 µs | 2.51 µs | 2.35 µs | 15 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | Bulk10000 | Manual | 2 | 144.2 µs | 143.2 µs | 2.84 µs | 4.82 µs | 37 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | Bulk10000 | Manual | 3 | 131.7 µs | 131.2 µs | 2.40 µs | 2.13 µs | 14 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | Bulk10000 | Mapperly | 1 | 148.7 µs | 146.4 µs | 3.78 µs | 11.2 µs | 100 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | Bulk10000 | Mapperly | 2 | 142.7 µs | 142.6 µs | 2.81 µs | 4.11 µs | 29 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | Bulk10000 | Mapperly | 3 | 156.3 µs | 148.1 µs | 6.68 µs | 19.2 µs | 95 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | Bulk10000 | Mapster | 1 | 147.2 µs | 146.6 µs | 2.94 µs | 6.20 µs | 54 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | Bulk10000 | Mapster | 2 | 143.1 µs | 139.6 µs | 2.85 µs | 8.27 µs | 97 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | Bulk10000 | Mapster | 3 | 133.0 µs | 131.6 µs | 2.65 µs | 6.65 µs | 74 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | Bulk10000 | ValueMapper_MapList_Parallel | 1 | 132.6 µs | 132.0 µs | 3.47 µs | 10.1 µs | 98 | 940.6 KB | 77.393 / 40.527 / 0.000 |
| 1.3.0 | Bulk10000 | ValueMapper_MapList_Parallel | 2 | 118.2 µs | 117.3 µs | 2.36 µs | 4.86 µs | 52 | 940.6 KB | 77.393 / 40.283 / 0.000 |
| 1.3.0 | Bulk10000 | ValueMapper_MapList_Parallel | 3 | 114.5 µs | 114.1 µs | 2.21 µs | 3.09 µs | 27 | 940.5 KB | 77.393 / 41.992 / 0.000 |
| 1.3.0 | Bulk10000 | ValueMapper_Sequential | 1 | 155.5 µs | 154.2 µs | 3.09 µs | 9.02 µs | 98 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | Bulk10000 | ValueMapper_Sequential | 2 | 148.8 µs | 146.8 µs | 3.86 µs | 11.3 µs | 98 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | Bulk10000 | ValueMapper_Sequential | 3 | 136.4 µs | 133.7 µs | 2.71 µs | 6.12 µs | 61 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.3.0 | ColdFlat | AutoMapper | 1 | 94.5 ms | 91.1 ms | 14.2 ms | 13.3 ms | 15 | 272 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | AutoMapper | 2 | 94.7 ms | 93.5 ms | 5.30 ms | 4.96 ms | 15 | 560 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | AutoMapper | 3 | 89.9 ms | 89.2 ms | 1.39 ms | 1.30 ms | 15 | 624 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | Manual | 1 | 410.9 µs | 408.1 µs | 33.7 µs | 31.6 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | Manual | 2 | 412.5 µs | 387.6 µs | 73.6 µs | 68.8 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | Manual | 3 | 403.3 µs | 400.2 µs | 41.5 µs | 38.8 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | Mapperly | 1 | 455.9 µs | 421.8 µs | 93.5 µs | 87.4 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | Mapperly | 2 | 421.6 µs | 393.6 µs | 51.6 µs | 48.3 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | Mapperly | 3 | 372.9 µs | 371.1 µs | 18.1 µs | 17.0 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | Mapster | 1 | 65.8 ms | 64.5 ms | 7.22 ms | 6.75 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | Mapster | 2 | 61.8 ms | 61.7 ms | 1.31 ms | 1.23 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | Mapster | 3 | 77.1 ms | 62.6 ms | 55.8 ms | 52.2 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | ValueMapper | 1 | 23.0 ms | 22.7 ms | 1.50 ms | 1.40 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | ValueMapper | 2 | 23.4 ms | 23.5 ms | 1.10 ms | 1.03 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdFlat | ValueMapper | 3 | 23.5 ms | 23.9 ms | 1.39 ms | 1.30 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | AutoMapper | 1 | 97.4 ms | 94.8 ms | 6.82 ms | 6.38 ms | 15 | 1.2 KB | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | AutoMapper | 2 | 98.8 ms | 91.8 ms | 16.1 ms | 15.1 ms | 15 | 696 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | AutoMapper | 3 | 89.5 ms | 89.1 ms | 3.67 ms | 3.43 ms | 15 | 408 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | Manual | 1 | 458.0 µs | 424.7 µs | 98.9 µs | 92.5 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | Manual | 2 | 408.5 µs | 403.8 µs | 28.8 µs | 26.9 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | Manual | 3 | 402.3 µs | 398.5 µs | 19.9 µs | 18.6 µs | 15 | 272 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | Mapperly | 1 | 511.4 µs | 498.6 µs | 32.6 µs | 30.5 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | Mapperly | 2 | 541.0 µs | 510.5 µs | 89.3 µs | 83.6 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | Mapperly | 3 | 522.7 µs | 513.5 µs | 70.0 µs | 65.5 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | Mapster | 1 | 65.2 ms | 63.9 ms | 4.55 ms | 4.26 ms | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | Mapster | 2 | 69.1 ms | 66.0 ms | 6.71 ms | 6.27 ms | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | Mapster | 3 | 68.8 ms | 58.8 ms | 37.7 ms | 35.2 ms | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | ValueMapper | 1 | 25.7 ms | 25.4 ms | 1.32 ms | 1.24 ms | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | ValueMapper | 2 | 26.5 ms | 26.4 ms | 1.37 ms | 1.28 ms | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | ColdNested | ValueMapper | 3 | 24.6 ms | 24.3 ms | 1.47 ms | 1.38 ms | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.3.0 | Collection | AutoMapper | 1 | 709.9 ns | 714.2 ns | 14.1 ns | 28.8 ns | 51 | 3.2 KB | 0.265 / 0.000 / 0.000 |
| 1.3.0 | Collection | AutoMapper | 2 | 672.4 ns | 661.3 ns | 13.5 ns | 26.9 ns | 49 | 3.2 KB | 0.265 / 0.000 / 0.000 |
| 1.3.0 | Collection | AutoMapper | 3 | 668.2 ns | 670.5 ns | 12.9 ns | 17.7 ns | 26 | 3.2 KB | 0.265 / 0.000 / 0.000 |
| 1.3.0 | Collection | Manual | 1 | 363.2 ns | 358.1 ns | 7.26 ns | 17.5 ns | 69 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| 1.3.0 | Collection | Manual | 2 | 313.0 ns | 309.2 ns | 5.74 ns | 6.38 ns | 19 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| 1.3.0 | Collection | Manual | 3 | 312.2 ns | 312.3 ns | 5.15 ns | 4.82 ns | 15 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| 1.3.0 | Collection | Mapperly | 1 | 440.3 ns | 439.3 ns | 8.82 ns | 21.3 ns | 69 | 1.6 KB | 0.131 / 0.000 / 0.000 |
| 1.3.0 | Collection | Mapperly | 2 | 393.0 ns | 390.5 ns | 5.32 ns | 4.71 ns | 14 | 1.6 KB | 0.131 / 0.000 / 0.000 |
| 1.3.0 | Collection | Mapperly | 3 | 403.7 ns | 403.8 ns | 3.22 ns | 3.01 ns | 15 | 1.6 KB | 0.131 / 0.000 / 0.000 |
| 1.3.0 | Collection | Mapster | 1 | 285.8 ns | 285.7 ns | 5.48 ns | 8.70 ns | 33 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| 1.3.0 | Collection | Mapster | 2 | 273.7 ns | 269.0 ns | 5.73 ns | 16.8 ns | 99 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| 1.3.0 | Collection | Mapster | 3 | 260.7 ns | 257.1 ns | 4.62 ns | 10.1 ns | 58 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| 1.3.0 | Collection | ValueMapper | 1 | 362.7 ns | 361.4 ns | 6.51 ns | 6.09 ns | 15 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| 1.3.0 | Collection | ValueMapper | 2 | 337.0 ns | 336.5 ns | 6.64 ns | 9.31 ns | 27 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| 1.3.0 | Collection | ValueMapper | 3 | 323.2 ns | 322.6 ns | 2.58 ns | 2.42 ns | 15 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | AutoMapper | 1 | 13.9 ns | 13.7 ns | 0.28 ns | 0.49 ns | 40 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | AutoMapper | 2 | 13.3 ns | 13.3 ns | 0.26 ns | 0.67 ns | 78 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | AutoMapper | 3 | 12.4 ns | 12.3 ns | 0.25 ns | 0.36 ns | 29 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | Manual | 1 | 9.41 ns | 9.47 ns | 0.37 ns | 1.09 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | Manual | 2 | 9.35 ns | 9.54 ns | 0.35 ns | 1.03 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | Manual | 3 | 7.86 ns | 7.99 ns | 0.16 ns | 0.29 ns | 44 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | Mapperly | 1 | 8.00 ns | 8.04 ns | 0.15 ns | 0.14 ns | 15 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | Mapperly | 2 | 9.39 ns | 9.74 ns | 0.32 ns | 0.95 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | Mapperly | 3 | 9.10 ns | 9.08 ns | 0.34 ns | 1.00 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | Mapster | 1 | 9.67 ns | 9.84 ns | 0.37 ns | 1.08 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | Mapster | 2 | 9.43 ns | 9.62 ns | 0.34 ns | 1.01 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | Mapster | 3 | 9.74 ns | 10.3 ns | 0.43 ns | 1.28 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | ValueMapper | 1 | 9.79 ns | 9.94 ns | 0.37 ns | 1.10 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | ValueMapper | 2 | 8.04 ns | 8.06 ns | 0.16 ns | 0.15 ns | 15 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Concurrent | ValueMapper | 3 | 9.24 ns | 9.63 ns | 0.30 ns | 0.89 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Conversion | AutoMapper | 1 | 93.8 ns | 93.6 ns | 1.91 ns | 1.87 ns | 16 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Conversion | AutoMapper | 2 | 80.8 ns | 80.6 ns | 1.63 ns | 2.00 ns | 22 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Conversion | AutoMapper | 3 | 81.2 ns | 80.2 ns | 1.66 ns | 3.24 ns | 47 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Conversion | Manual | 1 | 44.5 ns | 44.4 ns | 0.95 ns | 2.08 ns | 58 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Conversion | Manual | 2 | 36.2 ns | 35.3 ns | 0.78 ns | 1.81 ns | 64 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Conversion | Manual | 3 | 35.9 ns | 35.6 ns | 0.69 ns | 1.18 ns | 37 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Conversion | Mapperly | 1 | 34.3 ns | 34.4 ns | 0.74 ns | 1.88 ns | 76 | 184 B | 0.015 / 0.000 / 0.000 |
| 1.3.0 | Conversion | Mapperly | 2 | 29.1 ns | 29.0 ns | 0.57 ns | 0.53 ns | 15 | 184 B | 0.015 / 0.000 / 0.000 |
| 1.3.0 | Conversion | Mapperly | 3 | 30.2 ns | 30.2 ns | 0.64 ns | 0.84 ns | 24 | 184 B | 0.015 / 0.000 / 0.000 |
| 1.3.0 | Conversion | Mapster | 1 | 39.2 ns | 38.9 ns | 0.68 ns | 0.64 ns | 15 | 184 B | 0.015 / 0.000 / 0.000 |
| 1.3.0 | Conversion | Mapster | 2 | 32.8 ns | 32.7 ns | 0.62 ns | 0.80 ns | 24 | 184 B | 0.015 / 0.000 / 0.000 |
| 1.3.0 | Conversion | Mapster | 3 | 33.4 ns | 33.0 ns | 0.53 ns | 0.87 ns | 35 | 184 B | 0.015 / 0.000 / 0.000 |
| 1.3.0 | Conversion | ValueMapper | 1 | 36.8 ns | 36.7 ns | 0.60 ns | 0.53 ns | 14 | 184 B | 0.015 / 0.000 / 0.000 |
| 1.3.0 | Conversion | ValueMapper | 2 | 33.3 ns | 33.0 ns | 0.71 ns | 1.25 ns | 39 | 184 B | 0.015 / 0.000 / 0.000 |
| 1.3.0 | Conversion | ValueMapper | 3 | 34.0 ns | 33.7 ns | 0.72 ns | 1.90 ns | 80 | 184 B | 0.015 / 0.000 / 0.000 |
| 1.3.0 | Custom | AutoMapper | 1 | 58.8 ns | 58.6 ns | 1.01 ns | 1.04 ns | 17 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | AutoMapper | 2 | 52.9 ns | 52.9 ns | 0.51 ns | 0.48 ns | 15 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | AutoMapper | 3 | 54.3 ns | 53.8 ns | 1.01 ns | 1.83 ns | 41 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | Manual | 1 | 11.6 ns | 11.6 ns | 0.28 ns | 0.37 ns | 25 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | Manual | 2 | 9.59 ns | 9.59 ns | 0.10 ns | 0.08 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | Manual | 3 | 9.98 ns | 9.98 ns | 0.24 ns | 0.33 ns | 26 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | Mapperly | 1 | 10.4 ns | 10.4 ns | 0.27 ns | 0.53 ns | 49 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | Mapperly | 2 | 9.86 ns | 9.81 ns | 0.25 ns | 0.43 ns | 38 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | Mapperly | 3 | 10.4 ns | 10.4 ns | 0.26 ns | 0.39 ns | 30 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | Mapster | 1 | 11.2 ns | 11.2 ns | 0.24 ns | 0.24 ns | 16 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | Mapster | 2 | 10.2 ns | 10.1 ns | 0.24 ns | 0.42 ns | 39 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | Mapster | 3 | 11.1 ns | 11.0 ns | 0.27 ns | 0.76 ns | 91 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | ValueMapper | 1 | 14.1 ns | 14.2 ns | 0.33 ns | 0.49 ns | 30 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | ValueMapper | 2 | 11.5 ns | 11.3 ns | 0.25 ns | 0.45 ns | 39 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Custom | ValueMapper | 3 | 10.9 ns | 10.9 ns | 0.18 ns | 0.15 ns | 13 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.3.0 | Deep | AutoMapper | 1 | 114.8 ns | 113.9 ns | 2.33 ns | 5.07 ns | 57 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | AutoMapper | 2 | 104.5 ns | 105.1 ns | 2.11 ns | 2.25 ns | 18 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | AutoMapper | 3 | 102.3 ns | 101.2 ns | 1.77 ns | 2.03 ns | 20 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | Manual | 1 | 60.4 ns | 60.5 ns | 1.07 ns | 2.19 ns | 51 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | Manual | 2 | 56.5 ns | 55.8 ns | 1.18 ns | 1.61 ns | 26 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | Manual | 3 | 55.0 ns | 54.7 ns | 0.99 ns | 0.88 ns | 14 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | Mapperly | 1 | 53.8 ns | 53.7 ns | 1.14 ns | 1.70 ns | 30 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | Mapperly | 2 | 49.9 ns | 49.9 ns | 0.72 ns | 0.60 ns | 13 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | Mapperly | 3 | 52.7 ns | 51.6 ns | 1.09 ns | 2.26 ns | 52 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | Mapster | 1 | 59.6 ns | 58.5 ns | 1.25 ns | 3.49 ns | 90 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | Mapster | 2 | 55.9 ns | 56.0 ns | 1.15 ns | 1.08 ns | 15 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | Mapster | 3 | 55.8 ns | 55.1 ns | 0.97 ns | 1.26 ns | 24 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | ValueMapper | 1 | 61.8 ns | 61.7 ns | 1.29 ns | 1.63 ns | 23 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | ValueMapper | 2 | 59.7 ns | 58.6 ns | 1.25 ns | 3.12 ns | 73 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Deep | ValueMapper | 3 | 60.3 ns | 59.6 ns | 1.26 ns | 1.99 ns | 33 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.3.0 | Dictionary | AutoMapper | 1 | 3.36 µs | 3.35 µs | 21.5 ns | 18.0 ns | 13 | 9.2 KB | 0.751 / 0.015 / 0.000 |
| 1.3.0 | Dictionary | AutoMapper | 2 | 3.37 µs | 3.37 µs | 66.6 ns | 120.0 ns | 41 | 9.2 KB | 0.751 / 0.015 / 0.000 |
| 1.3.0 | Dictionary | AutoMapper | 3 | 3.33 µs | 3.34 µs | 46.7 ns | 41.4 ns | 14 | 9.2 KB | 0.751 / 0.015 / 0.000 |
| 1.3.0 | Dictionary | Manual | 1 | 799.2 ns | 791.2 ns | 15.9 ns | 36.4 ns | 63 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.3.0 | Dictionary | Manual | 2 | 717.1 ns | 712.6 ns | 11.7 ns | 15.2 ns | 24 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.3.0 | Dictionary | Manual | 3 | 701.8 ns | 699.4 ns | 6.09 ns | 5.70 ns | 15 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.3.0 | Dictionary | Mapperly | 1 | 773.2 ns | 772.5 ns | 14.1 ns | 17.3 ns | 22 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.3.0 | Dictionary | Mapperly | 2 | 735.7 ns | 735.6 ns | 11.5 ns | 10.2 ns | 14 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.3.0 | Dictionary | Mapperly | 3 | 713.1 ns | 718.5 ns | 12.8 ns | 9.99 ns | 12 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.3.0 | Dictionary | Mapster | 1 | 2.52 µs | 2.53 µs | 50.5 ns | 99.6 ns | 48 | 6.6 KB | 0.534 / 0.008 / 0.000 |
| 1.3.0 | Dictionary | Mapster | 2 | 2.24 µs | 2.23 µs | 42.0 ns | 95.7 ns | 62 | 6.6 KB | 0.534 / 0.008 / 0.000 |
| 1.3.0 | Dictionary | Mapster | 3 | 2.22 µs | 2.18 µs | 44.2 ns | 78.5 ns | 40 | 6.6 KB | 0.534 / 0.008 / 0.000 |
| 1.3.0 | Dictionary | ValueMapper | 1 | 805.8 ns | 780.4 ns | 23.5 ns | 68.5 ns | 98 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.3.0 | Dictionary | ValueMapper | 2 | 726.9 ns | 721.6 ns | 14.5 ns | 12.8 ns | 14 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.3.0 | Dictionary | ValueMapper | 3 | 730.0 ns | 723.8 ns | 14.6 ns | 30.5 ns | 53 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.3.0 | Flat | AutoMapper | 1 | 63.9 ns | 63.5 ns | 1.33 ns | 2.23 ns | 36 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | AutoMapper | 2 | 56.0 ns | 56.1 ns | 1.15 ns | 1.07 ns | 15 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | AutoMapper | 3 | 54.7 ns | 54.4 ns | 1.14 ns | 1.53 ns | 25 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | Manual | 1 | 11.5 ns | 11.5 ns | 0.28 ns | 0.49 ns | 39 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | Manual | 2 | 9.83 ns | 9.74 ns | 0.24 ns | 0.47 ns | 45 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | Manual | 3 | 9.03 ns | 9.02 ns | 0.08 ns | 0.08 ns | 15 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | Mapperly | 1 | 11.0 ns | 10.9 ns | 0.26 ns | 0.60 ns | 62 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | Mapperly | 2 | 9.39 ns | 9.37 ns | 0.20 ns | 0.20 ns | 16 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | Mapperly | 3 | 9.67 ns | 9.53 ns | 0.24 ns | 0.40 ns | 35 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | Mapster | 1 | 11.7 ns | 11.7 ns | 0.17 ns | 0.16 ns | 15 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | Mapster | 2 | 10.0 ns | 10.0 ns | 0.16 ns | 0.15 ns | 15 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | Mapster | 3 | 9.89 ns | 9.84 ns | 0.12 ns | 0.11 ns | 14 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | ValueMapper | 1 | 11.8 ns | 11.7 ns | 0.12 ns | 0.12 ns | 15 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | ValueMapper | 2 | 10.7 ns | 10.6 ns | 0.25 ns | 0.36 ns | 28 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Flat | ValueMapper | 3 | 10.5 ns | 10.4 ns | 0.26 ns | 0.39 ns | 31 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nested | AutoMapper | 1 | 89.5 ns | 88.7 ns | 1.79 ns | 2.20 ns | 22 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | AutoMapper | 2 | 89.0 ns | 88.4 ns | 1.82 ns | 2.10 ns | 20 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | AutoMapper | 3 | 80.5 ns | 80.4 ns | 1.59 ns | 1.48 ns | 15 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | Manual | 1 | 36.4 ns | 36.6 ns | 0.77 ns | 0.79 ns | 17 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | Manual | 2 | 34.1 ns | 34.2 ns | 0.68 ns | 0.63 ns | 15 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | Manual | 3 | 32.9 ns | 32.7 ns | 0.63 ns | 0.56 ns | 14 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | Mapperly | 1 | 37.1 ns | 37.0 ns | 0.79 ns | 1.68 ns | 55 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | Mapperly | 2 | 34.3 ns | 34.2 ns | 0.58 ns | 0.51 ns | 14 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | Mapperly | 3 | 33.3 ns | 33.4 ns | 0.36 ns | 0.33 ns | 15 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | Mapster | 1 | 34.1 ns | 33.9 ns | 0.73 ns | 1.42 ns | 46 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | Mapster | 2 | 31.7 ns | 31.6 ns | 0.40 ns | 0.37 ns | 15 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | Mapster | 3 | 31.8 ns | 31.9 ns | 0.15 ns | 0.13 ns | 13 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | ValueMapper | 1 | 39.9 ns | 39.7 ns | 0.85 ns | 1.02 ns | 21 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | ValueMapper | 2 | 36.3 ns | 36.5 ns | 0.55 ns | 0.52 ns | 15 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nested | ValueMapper | 3 | 37.0 ns | 37.1 ns | 0.79 ns | 0.81 ns | 17 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.3.0 | Nullable | AutoMapper | 1 | 53.0 ns | 53.0 ns | 1.10 ns | 1.74 ns | 33 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | AutoMapper | 2 | 50.6 ns | 50.1 ns | 1.05 ns | 1.44 ns | 26 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | AutoMapper | 3 | 52.8 ns | 51.8 ns | 1.10 ns | 2.04 ns | 43 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | Manual | 1 | 5.43 ns | 5.42 ns | 0.06 ns | 0.06 ns | 14 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | Manual | 2 | 5.33 ns | 5.31 ns | 0.09 ns | 0.08 ns | 14 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | Manual | 3 | 5.79 ns | 5.68 ns | 0.16 ns | 0.34 ns | 54 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | Mapperly | 1 | 5.55 ns | 5.50 ns | 0.16 ns | 0.18 ns | 19 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | Mapperly | 2 | 5.41 ns | 5.41 ns | 0.07 ns | 0.06 ns | 14 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | Mapperly | 3 | 5.60 ns | 5.59 ns | 0.10 ns | 0.09 ns | 14 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | Mapster | 1 | 15.9 ns | 15.9 ns | 0.16 ns | 0.13 ns | 13 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | Mapster | 2 | 16.1 ns | 15.9 ns | 0.37 ns | 0.64 ns | 39 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | Mapster | 3 | 16.0 ns | 15.9 ns | 0.18 ns | 0.16 ns | 14 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | ValueMapper | 1 | 6.79 ns | 6.62 ns | 0.18 ns | 0.38 ns | 51 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | ValueMapper | 2 | 6.61 ns | 6.53 ns | 0.16 ns | 0.29 ns | 42 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Nullable | ValueMapper | 3 | 6.64 ns | 6.62 ns | 0.18 ns | 0.18 ns | 17 | 80 B | 0.006 / 0.000 / 0.000 |
| 1.3.0 | Order | AutoMapper | 1 | 282.2 ns | 281.8 ns | 5.70 ns | 15.3 ns | 84 | 1.0 KB | 0.084 / 0.000 / 0.000 |
| 1.3.0 | Order | AutoMapper | 2 | 242.0 ns | 243.8 ns | 4.32 ns | 3.60 ns | 13 | 1.0 KB | 0.084 / 0.000 / 0.000 |
| 1.3.0 | Order | AutoMapper | 3 | 232.8 ns | 232.4 ns | 2.00 ns | 1.78 ns | 14 | 1.0 KB | 0.084 / 0.000 / 0.000 |
| 1.3.0 | Order | Manual | 1 | 136.8 ns | 137.1 ns | 2.01 ns | 1.98 ns | 16 | 872 B | 0.069 / 0.000 / 0.000 |
| 1.3.0 | Order | Manual | 2 | 120.6 ns | 119.8 ns | 2.07 ns | 1.94 ns | 15 | 872 B | 0.069 / 0.000 / 0.000 |
| 1.3.0 | Order | Manual | 3 | 121.7 ns | 121.3 ns | 1.14 ns | 1.07 ns | 15 | 872 B | 0.069 / 0.000 / 0.000 |
| 1.3.0 | Order | Mapperly | 1 | 158.0 ns | 158.7 ns | 3.11 ns | 7.15 ns | 63 | 912 B | 0.072 / 0.000 / 0.000 |
| 1.3.0 | Order | Mapperly | 2 | 144.3 ns | 144.0 ns | 2.61 ns | 3.74 ns | 28 | 912 B | 0.072 / 0.000 / 0.000 |
| 1.3.0 | Order | Mapperly | 3 | 138.4 ns | 136.1 ns | 2.61 ns | 4.56 ns | 39 | 912 B | 0.072 / 0.000 / 0.000 |
| 1.3.0 | Order | Mapster | 1 | 147.8 ns | 146.3 ns | 2.99 ns | 8.34 ns | 90 | 872 B | 0.069 / 0.000 / 0.000 |
| 1.3.0 | Order | Mapster | 2 | 126.6 ns | 126.6 ns | 1.03 ns | 0.86 ns | 13 | 872 B | 0.069 / 0.000 / 0.000 |
| 1.3.0 | Order | Mapster | 3 | 127.5 ns | 126.4 ns | 2.02 ns | 1.69 ns | 13 | 872 B | 0.069 / 0.000 / 0.000 |
| 1.3.0 | Order | ValueMapper | 1 | 186.9 ns | 186.3 ns | 2.49 ns | 2.21 ns | 14 | 872 B | 0.069 / 0.000 / 0.000 |
| 1.3.0 | Order | ValueMapper | 2 | 175.2 ns | 174.3 ns | 3.33 ns | 6.80 ns | 51 | 872 B | 0.069 / 0.000 / 0.000 |
| 1.3.0 | Order | ValueMapper | 3 | 172.1 ns | 168.8 ns | 3.48 ns | 7.27 ns | 53 | 872 B | 0.069 / 0.000 / 0.000 |
| 1.2.7 | Array | Manual | 1 | 1.03 µs | 1.03 µs | 18.7 ns | 29.1 ns | 32 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.2.7 | Array | Manual | 2 | 1.02 µs | 1.01 µs | 20.4 ns | 43.8 ns | 56 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.2.7 | Array | Manual | 3 | 1.06 µs | 1.05 µs | 20.8 ns | 34.7 ns | 36 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| 1.2.7 | Array | ValueMapper | 1 | 8.94 µs | 8.90 µs | 176.1 ns | 299.0 ns | 37 | 8.7 KB | 0.702 / 0.015 / 0.000 |
| 1.2.7 | Array | ValueMapper | 2 | 8.43 µs | 8.41 µs | 122.8 ns | 108.8 ns | 14 | 8.7 KB | 0.702 / 0.015 / 0.000 |
| 1.2.7 | Array | ValueMapper | 3 | 8.37 µs | 8.36 µs | 81.6 ns | 76.3 ns | 15 | 8.7 KB | 0.702 / 0.015 / 0.000 |
| 1.2.7 | Bulk100 | Manual | 1 | 1.14 µs | 1.14 µs | 21.8 ns | 20.4 ns | 15 | 7.9 KB | 0.641 / 0.019 / 0.000 |
| 1.2.7 | Bulk100 | Manual | 2 | 1.14 µs | 1.14 µs | 20.7 ns | 19.3 ns | 15 | 7.9 KB | 0.641 / 0.019 / 0.000 |
| 1.2.7 | Bulk100 | Manual | 3 | 1.05 µs | 1.05 µs | 12.5 ns | 11.1 ns | 14 | 7.9 KB | 0.641 / 0.019 / 0.000 |
| 1.2.7 | Bulk100 | ValueMapper_MapList_Parallel | 1 | 8.39 µs | 8.37 µs | 118.2 ns | 98.7 ns | 13 | 8.7 KB | 0.702 / 0.015 / 0.000 |
| 1.2.7 | Bulk100 | ValueMapper_MapList_Parallel | 2 | 7.93 µs | 7.95 µs | 89.9 ns | 75.1 ns | 13 | 8.7 KB | 0.702 / 0.015 / 0.000 |
| 1.2.7 | Bulk100 | ValueMapper_MapList_Parallel | 3 | 7.80 µs | 7.80 µs | 66.4 ns | 55.4 ns | 13 | 8.7 KB | 0.702 / 0.015 / 0.000 |
| 1.2.7 | Bulk1000 | Manual | 1 | 11.1 µs | 11.1 µs | 105.0 ns | 87.7 ns | 13 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| 1.2.7 | Bulk1000 | Manual | 2 | 11.0 µs | 10.9 µs | 215.1 ns | 376.8 ns | 39 | 78.2 KB | 6.378 / 1.511 / 0.000 |
| 1.2.7 | Bulk1000 | Manual | 3 | 10.5 µs | 10.5 µs | 189.2 ns | 310.8 ns | 35 | 78.2 KB | 6.378 / 1.511 / 0.000 |
| 1.2.7 | Bulk1000 | ValueMapper_MapList_Parallel | 1 | 34.4 µs | 34.0 µs | 686.9 ns | 1.70 µs | 72 | 96.8 KB | 8.057 / 2.258 / 0.000 |
| 1.2.7 | Bulk1000 | ValueMapper_MapList_Parallel | 2 | 31.1 µs | 31.1 µs | 619.2 ns | 579.2 ns | 15 | 96.8 KB | 8.057 / 1.831 / 0.000 |
| 1.2.7 | Bulk1000 | ValueMapper_MapList_Parallel | 3 | 29.1 µs | 29.1 µs | 560.9 ns | 667.7 ns | 21 | 96.8 KB | 8.057 / 1.709 / 0.000 |
| 1.2.7 | Bulk10000 | Manual | 1 | 134.1 µs | 133.3 µs | 2.01 µs | 2.94 µs | 29 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.2.7 | Bulk10000 | Manual | 2 | 130.2 µs | 129.1 µs | 2.51 µs | 2.47 µs | 16 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.2.7 | Bulk10000 | Manual | 3 | 135.9 µs | 136.3 µs | 1.76 µs | 1.56 µs | 14 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| 1.2.7 | Bulk10000 | ValueMapper_MapList_Parallel | 1 | 293.4 µs | 292.6 µs | 5.86 µs | 12.7 µs | 57 | 940.6 KB | 77.148 / 41.992 / 0.000 |
| 1.2.7 | Bulk10000 | ValueMapper_MapList_Parallel | 2 | 268.8 µs | 268.4 µs | 3.85 µs | 3.60 µs | 15 | 940.6 KB | 77.148 / 41.504 / 0.000 |
| 1.2.7 | Bulk10000 | ValueMapper_MapList_Parallel | 3 | 256.9 µs | 255.3 µs | 5.01 µs | 6.34 µs | 23 | 940.6 KB | 77.148 / 41.992 / 0.000 |
| 1.2.7 | ColdFlat | Manual | 1 | 410.1 µs | 400.6 µs | 28.9 µs | 27.0 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.2.7 | ColdFlat | Manual | 2 | 413.9 µs | 378.2 µs | 93.5 µs | 87.4 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.2.7 | ColdFlat | Manual | 3 | 371.1 µs | 373.0 µs | 23.3 µs | 21.7 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| 1.2.7 | ColdFlat | ValueMapper | 1 | 27.3 ms | 27.4 ms | 760.6 µs | 711.5 µs | 15 | 1.4 KB | 0.000 / 0.000 / 0.000 |
| 1.2.7 | ColdFlat | ValueMapper | 2 | 26.2 ms | 26.2 ms | 909.1 µs | 850.3 µs | 15 | 1.1 KB | 0.000 / 0.000 / 0.000 |
| 1.2.7 | ColdFlat | ValueMapper | 3 | 26.5 ms | 26.5 ms | 1.07 ms | 998.9 µs | 15 | 1.4 KB | 0.000 / 0.000 / 0.000 |
| 1.2.7 | ColdNested | Manual | 1 | 412.6 µs | 409.8 µs | 15.2 µs | 14.2 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.2.7 | ColdNested | Manual | 2 | 410.0 µs | 387.7 µs | 74.9 µs | 70.0 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.2.7 | ColdNested | Manual | 3 | 389.6 µs | 387.4 µs | 14.7 µs | 13.8 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| 1.2.7 | ColdNested | ValueMapper | 1 | 27.1 ms | 26.3 ms | 1.86 ms | 1.74 ms | 15 | 7.4 KB | 0.000 / 0.000 / 0.000 |
| 1.2.7 | ColdNested | ValueMapper | 2 | 25.4 ms | 25.2 ms | 766.0 µs | 716.5 µs | 15 | 7.1 KB | 0.000 / 0.000 / 0.000 |
| 1.2.7 | ColdNested | ValueMapper | 3 | 25.7 ms | 25.4 ms | 1.21 ms | 1.13 ms | 15 | 7.4 KB | 0.000 / 0.000 / 0.000 |
| 1.2.7 | Concurrent | Manual | 1 | 8.21 ns | 8.26 ns | 0.16 ns | 0.22 ns | 26 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Concurrent | Manual | 2 | 9.42 ns | 9.74 ns | 0.35 ns | 1.03 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Concurrent | Manual | 3 | 7.84 ns | 7.87 ns | 0.16 ns | 0.20 ns | 24 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Concurrent | ValueMapper | 1 | 16.7 ns | 16.4 ns | 0.33 ns | 0.63 ns | 45 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Concurrent | ValueMapper | 2 | 16.4 ns | 16.4 ns | 0.32 ns | 0.46 ns | 28 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Concurrent | ValueMapper | 3 | 16.8 ns | 16.8 ns | 0.31 ns | 0.56 ns | 42 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Custom | Manual | 1 | 11.4 ns | 11.4 ns | 0.28 ns | 0.43 ns | 31 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.2.7 | Custom | Manual | 2 | 10.1 ns | 10.1 ns | 0.20 ns | 0.17 ns | 13 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.2.7 | Custom | Manual | 3 | 9.49 ns | 9.56 ns | 0.22 ns | 0.19 ns | 13 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.2.7 | Custom | ValueMapper | 1 | 49.3 ns | 49.1 ns | 1.00 ns | 1.07 ns | 18 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.2.7 | Custom | ValueMapper | 2 | 46.9 ns | 46.8 ns | 0.96 ns | 1.07 ns | 19 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.2.7 | Custom | ValueMapper | 3 | 45.7 ns | 45.1 ns | 0.96 ns | 1.85 ns | 46 | 48 B | 0.004 / 0.000 / 0.000 |
| 1.2.7 | Deep | Manual | 1 | 56.0 ns | 55.9 ns | 0.65 ns | 0.61 ns | 15 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.2.7 | Deep | Manual | 2 | 58.2 ns | 58.0 ns | 1.06 ns | 1.00 ns | 15 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.2.7 | Deep | Manual | 3 | 55.0 ns | 54.4 ns | 1.12 ns | 1.57 ns | 27 | 480 B | 0.038 / 0.000 / 0.000 |
| 1.2.7 | Deep | ValueMapper | 1 | 457.0 ns | 466.9 ns | 15.3 ns | 45.1 ns | 100 | 640 B | 0.051 / 0.000 / 0.000 |
| 1.2.7 | Deep | ValueMapper | 2 | 394.5 ns | 423.7 ns | 17.8 ns | 52.6 ns | 100 | 640 B | 0.051 / 0.000 / 0.000 |
| 1.2.7 | Deep | ValueMapper | 3 | 391.9 ns | 425.4 ns | 18.6 ns | 54.7 ns | 100 | 640 B | 0.051 / 0.000 / 0.000 |
| 1.2.7 | Dictionary | Manual | 1 | 776.6 ns | 781.3 ns | 15.3 ns | 18.2 ns | 21 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.2.7 | Dictionary | Manual | 2 | 708.3 ns | 702.7 ns | 13.5 ns | 13.9 ns | 17 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.2.7 | Dictionary | Manual | 3 | 690.7 ns | 689.5 ns | 3.60 ns | 3.19 ns | 14 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| 1.2.7 | Dictionary | ValueMapper | 1 | 57.2 ns | 56.1 ns | 1.16 ns | 2.95 ns | 76 | 192 B | 0.015 / 0.000 / 0.000 |
| 1.2.7 | Dictionary | ValueMapper | 2 | 53.6 ns | 52.5 ns | 1.04 ns | 2.22 ns | 55 | 192 B | 0.015 / 0.000 / 0.000 |
| 1.2.7 | Dictionary | ValueMapper | 3 | 52.9 ns | 52.6 ns | 1.05 ns | 1.51 ns | 28 | 192 B | 0.015 / 0.000 / 0.000 |
| 1.2.7 | Flat | Manual | 1 | 9.96 ns | 9.89 ns | 0.25 ns | 0.54 ns | 58 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Flat | Manual | 2 | 8.95 ns | 8.94 ns | 0.13 ns | 0.12 ns | 15 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Flat | Manual | 3 | 8.81 ns | 8.78 ns | 0.11 ns | 0.11 ns | 15 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Flat | ValueMapper | 1 | 87.7 ns | 88.0 ns | 0.80 ns | 0.75 ns | 15 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Flat | ValueMapper | 2 | 85.9 ns | 86.6 ns | 1.76 ns | 1.88 ns | 18 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Flat | ValueMapper | 3 | 87.5 ns | 86.7 ns | 1.80 ns | 3.48 ns | 46 | 72 B | 0.006 / 0.000 / 0.000 |
| 1.2.7 | Nested | Manual | 1 | 34.1 ns | 33.6 ns | 0.73 ns | 1.39 ns | 45 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.2.7 | Nested | Manual | 2 | 31.9 ns | 31.9 ns | 0.31 ns | 0.26 ns | 13 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.2.7 | Nested | Manual | 3 | 32.5 ns | 32.4 ns | 0.56 ns | 0.53 ns | 15 | 208 B | 0.017 / 0.000 / 0.000 |
| 1.2.7 | Nested | ValueMapper | 1 | 243.3 ns | 243.4 ns | 4.89 ns | 11.2 ns | 63 | 288 B | 0.023 / 0.000 / 0.000 |
| 1.2.7 | Nested | ValueMapper | 2 | 214.1 ns | 215.6 ns | 4.65 ns | 13.7 ns | 100 | 288 B | 0.023 / 0.000 / 0.000 |
| 1.2.7 | Nested | ValueMapper | 3 | 210.4 ns | 212.0 ns | 4.31 ns | 12.6 ns | 99 | 288 B | 0.023 / 0.000 / 0.000 |

## Variability

Largest differences between runs: Custom ValueMapper 30%; Flat Manual 27%; ColdFlat Mapster 25%; Conversion Manual 24%; Bulk10000 AutoMapper 23%; ColdFlat Mapperly 22%; Concurrent ValueMapper 22%; Order AutoMapper 21%.

The identical hand-written code measured 0.88× to 1.00× as long in the 1.2.7 suite as in the 1.3.0 suite (median 0.96×). Differences of that size between suites are noise.

## Limitations

- The nullable and array benchmarks of 1.3.0 were added after the main runs and measured separately, three times, with the same library source.
- One machine, one runtime (.NET 8). No ARM, Linux or Native AOT measurements.
- Small example models; no I/O.
- ValueMapper `MapList` uses several threads for large lists, so its elapsed time is not its processor time.
- First-use figures vary much more than warm figures.
