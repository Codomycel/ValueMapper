# Technical benchmark report

Source commit `32a11e807e14a2d78d94ed4bec35969e6794374d`. "1.4 preview" is version 1.4.0-preview.1: "generated" uses its source generator, "runtime" does not. 1.3.0, the stable package, and 1.2.7 have no source generator. Raw data: [dataset.json](dataset.json). Every table and chart in this documentation is generated from that file by `ValueMapper/Benchmark/report.py`.

## Environment

| Item | Value |
|---|---|
| OsVersion | Windows 11 (10.0.26200.10251) |
| ProcessorName | Intel(R) Core(TM) Ultra 7 155H |
| PhysicalCoreCount | None |
| LogicalCoreCount | 22 |
| RuntimeVersion | .NET 8.0.31 (8.0.3126.42015) |
| Architecture | X64 |
| DotNetCliVersion | 10.0.405 |
| BenchmarkDotNetVersion | 0.15.1 |
| HasRyuJit | True |
| Configuration | RELEASE |

Libraries: AutoMapper 17.0.0, Mapster 10.0.16, Mapster build-time Mapster.Tool 10.0.16, Mapperly 4.3.1; ValueMapper 1.2.7 and 1.3.0 from NuGet.

## Method

- 3 to 5 rounds of each benchmark, alternating, with no other benchmark running; Release, memory diagnoser, pinned to the performance cores.
- Round 1 of every suite but 1.3.0 used BenchmarkDotNet's default job; all else a shorter one (8 warm-up and 12 measured iterations of 250 ms). First-use benchmarks keep their own job in every round.
- The stopping rule was fixed before measuring (`ValueMapper/Benchmark/adaptive.py`): three rounds, then up to five for every scenario not clearly different by more than 10%. The short job is less precise, so small differences often stay inconclusive.
- First-use figures: one call in each of 15 fresh processes per run. Work done before the first call, such as a module initializer or loading the library, is not in them.
- Outputs are checked against hand-written code before timing; a mapper must not share mutable objects with the source.
- Figures below are the mean of the run means. The range is the lowest and highest run mean. A time position is shared only when the 90% confidence interval of the per-run ratio to its first library lies within 3% (`ValueMapper/Benchmark/stats.py`); memory positions when byte counts are equal.
- Generated means the source generator with `Map` calls intercepted.

## Reproduce

```sh
python ValueMapper/Benchmark/adaptive.py <dir>
python ValueMapper/Benchmark/report.py collect <dir>
python ValueMapper/Benchmark/report.py render
```

## Historical comparison

Against 1.2.7, the generated mapping is faster in 14 of 15 comparable scenarios, slower in 1 and not clearly different in 0.

| Scenario | 1.2.7 | 1.3.0 | New, runtime | New, generated | Generated against 1.2.7 | Time reduction | Memory 1.2.7 | Memory generated | Throughput 1.2.7 | Throughput generated |
|---|---|---|---|---|---|---|---|---|---|---|
| Simple object | 90.4 ns | 11.5 ns | 10.6 ns | 9.21 ns | 9.8× faster | 90% | 72 B | 72 B | 11.1 M/s | 108.6 M/s |
| Renamed and ignored properties | 51.2 ns | 11.8 ns | 12.4 ns | 10.4 ns | 4.9× faster | 80% | 48 B | 48 B | 19.5 M/s | 96.0 M/s |
| Nullable values | not comparable | – | 6.77 ns | 5.55 ns | newly correct | – | – | 80 B | – | 180.2 M/s |
| Nested objects | 233.9 ns | 39.9 ns | 40.7 ns | 38.1 ns | 6.1× faster | 84% | 288 B | 208 B | 4.3 M/s | 26.3 M/s |
| Deeply nested objects | 465.7 ns | 61.2 ns | 69.6 ns | 58.0 ns | 8.0× faster | 88% | 640 B | 480 B | 2.1 M/s | 17.2 M/s |
| Order with lines | not comparable | – | 184.4 ns | 200.4 ns | newly correct | – | – | 872 B | – | 5.0 M/s |
| Object graph: 10 orders | not comparable | 11.1 µs | 9.95 µs | 10.8 µs | newly correct | – | – | 8.7 KB | – | 92.8 K/s |
| Object graph: 100 orders | not comparable | 137.4 µs | 106.5 µs | 105.1 µs | newly correct | – | – | 86.0 KB | – | 9.5 K/s |
| Object graph: 1,000 orders | not comparable | 1.87 ms | 2.18 ms | 2.17 ms | newly correct | – | – | 1.99 MB | – | 461/s |
| Collections | not comparable | – | 379.1 ns | 273.4 ns | newly correct | – | – | 1.6 KB | – | 3.7 M/s |
| Array of objects * | 8.67 µs | 1.27 µs | 1.25 µs | 1.18 µs | 7.4× faster | 86% | 8.7 KB | 7.8 KB | 115.4 K/s | 850.8 K/s |
| Dictionaries * | 63.2 ns | 758.0 ns | 813.5 ns | 806.0 ns | 12.8× slower | -1176% | 192 B | 3.7 KB | 15.8 M/s | 1.2 M/s |
| Type conversions | not comparable | – | 34.4 ns | 33.1 ns | newly correct | – | – | 184 B | – | 30.2 M/s |
| Bulk: 100 objects | 8.86 µs | 1.20 µs | 1.38 µs | 1.33 µs | 6.6× faster | 85% | 8.7 KB | 8.7 KB | 112.9 K/s | 749.6 K/s |
| Bulk: 1,000 objects | 31.1 µs | 12.0 µs | 12.9 µs | 11.9 µs | 2.6× faster | 62% | 96.8 KB | 86.1 KB | 32.1 K/s | 84.1 K/s |
| Bulk: 10,000 objects | 263.2 µs | 111.1 µs | 118.7 µs | 114.7 µs | 2.3× faster | 56% | 940.6 KB | 940.6 KB | 3.8 K/s | 8.7 K/s |
| Concurrent use | 19.0 ns | 5.47 ns | 5.89 ns | 5.38 ns | 3.5× faster | 72% | 72 B | 72 B | 52.5 M/s | 185.9 M/s |
| First use: simple object | 29.5 ms | 24.4 ms | 24.6 ms | 479.5 µs | 61.6× faster | 98% | – | – | 34/s | 2.1 K/s |
| First use: nested object | 28.0 ms | 28.5 ms | 27.1 ms | 586.0 µs | 47.7× faster | 98% | – | – | 36/s | 1.7 K/s |
| Concurrent use: nested | 51.7 ns | 15.8 ns | 16.8 ns | 17.1 ns | 3.0× faster | 67% | 288 B | 208 B | 19.3 M/s | 58.4 M/s |
| First use: renamed and ignored | 24.7 ms | 23.4 ms | 25.9 ms | 350.9 µs | 70.5× faster | 99% | – | – | 40/s | 2.8 K/s |
| First use: all cores at once | 44.1 ms | 40.4 ms | 47.4 ms | 10.9 ms | 4.0× faster | 75% | – | – | 23/s | 91/s |

- Object graph: 10 orders: 1.2.7 returns a wrong result (no orders copied).
- Object graph: 100 orders: 1.2.7 returns a wrong result (no orders copied).
- Object graph: 1,000 orders: 1.2.7 returns a wrong result (no orders copied).
- Collections: 1.2.7 returns a wrong result (converted list left null).
- Type conversions: 1.2.7 returns a wrong result (several values left empty).
- Nullable values: 1.2.7 returns a wrong result (every value null).
- Order with lines: 1.2.7 returns a wrong result (status and order lines not copied).
- Dictionaries (*): 1.2.7 did not copy: it shared the source dictionaries, so it did less work.
- Array of objects (*): 1.2.7 has no MapToArray; MapList(...).ToArray() was measured.

## Competitive results, ranked by time

Against the fastest other library in each of 22 scenarios, ValueMapper's generated mapping is faster in 3, equivalent in 1, slower in 10 and not conclusively different in 8.

Memory: generated mapping allocates no more than the leanest other library in 14 of 18 scenarios; more in Object graph: 1,000 orders (1.99 MB against 859.5 KB), Bulk: 100 objects (8.7 KB against 7.9 KB), Bulk: 1,000 objects (86.1 KB against 78.2 KB), Bulk: 10,000 objects (940.6 KB against 781.3 KB).

Throughput is the inverse of time, so its ranking, highest first, is the same. The first-use scenarios are the cold-start ranking.

### Simple object

Input: seven plain properties.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | **ValueMapper 1.4 preview generated** | 9.21 ns | 8.64 ns – 10.2 ns | 0.92× | 72 B | 108.6 M/s |
| 2 | Mapperly | 10.5 ns | 10.3 ns – 10.7 ns | 1.05× | 72 B | 95.2 M/s |
| 3 | **ValueMapper 1.4 preview runtime** | 10.6 ns | 10.1 ns – 11.0 ns | 1.05× | 72 B | 94.6 M/s |
| 4 | Mapster build-time | 10.7 ns | 10.3 ns – 11.2 ns | 1.07× | 72 B | 93.4 M/s |
| 5 | Mapster | 10.8 ns | 10.4 ns – 11.7 ns | 1.08× | 72 B | 92.6 M/s |
| 6 | **ValueMapper 1.3.0** | 11.5 ns | 10.5 ns – 12.7 ns | 1.15× | 72 B | 87.0 M/s |
| 7 | AutoMapper | 59.4 ns | 55.2 ns – 62.4 ns | 5.93× | 72 B | 16.8 M/s |
| 8 | **ValueMapper 1.2.7** | 90.4 ns | 84.9 ns – 97.6 ns | 9.02× | 72 B | 11.1 M/s |
| ref | hand-written | 10.0 ns | 9.72 ns – 10.7 ns | 1.00× | 72 B | 99.7 M/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (72 B), 1. ValueMapper 1.4 preview runtime (72 B), 1. Mapperly (72 B), 1. Mapster build-time (72 B), 1. Mapster (72 B), 1. AutoMapper (72 B), 1. ValueMapper 1.2.7 (72 B), 1. ValueMapper 1.3.0 (72 B).

### Renamed and ignored properties

Input: two renamed, one ignored.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster build-time | 9.74 ns | 9.09 ns – 10.4 ns | 0.96× | 48 B | 102.6 M/s |
| 2 | **ValueMapper 1.4 preview generated** | 10.4 ns | 9.61 ns – 11.4 ns | 1.02× | 48 B | 96.0 M/s |
| 3 | Mapperly | 10.4 ns | 10.0 ns – 11.2 ns | 1.02× | 48 B | 95.8 M/s |
| 4 | Mapster | 11.7 ns | 11.3 ns – 12.2 ns | 1.15× | 48 B | 85.4 M/s |
| 4 | **ValueMapper 1.3.0** | 11.8 ns | 11.4 ns – 12.2 ns | 1.15× | 48 B | 85.0 M/s |
| 6 | **ValueMapper 1.4 preview runtime** | 12.4 ns | 11.4 ns – 14.9 ns | 1.21× | 48 B | 80.9 M/s |
| 7 | **ValueMapper 1.2.7** | 51.2 ns | 47.4 ns – 59.0 ns | 5.02× | 48 B | 19.5 M/s |
| 8 | AutoMapper | 59.5 ns | 55.3 ns – 64.0 ns | 5.83× | 48 B | 16.8 M/s |
| ref | hand-written | 10.2 ns | 9.97 ns – 10.3 ns | 1.00× | 48 B | 98.1 M/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (48 B), 1. ValueMapper 1.4 preview runtime (48 B), 1. Mapperly (48 B), 1. Mapster build-time (48 B), 1. Mapster (48 B), 1. AutoMapper (48 B), 1. ValueMapper 1.2.7 (48 B), 1. ValueMapper 1.3.0 (48 B).

### Nullable values

Input: five optional values.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | **ValueMapper 1.4 preview generated** | 5.55 ns | 4.97 ns – 6.97 ns | 0.82× | 80 B | 180.2 M/s |
| 2 | **ValueMapper 1.4 preview runtime** | 6.77 ns | 5.61 ns – 8.38 ns | 1.00× | 80 B | 147.7 M/s |
| 3 | Mapperly | 6.92 ns | 5.65 ns – 10.7 ns | 1.02× | 80 B | 144.5 M/s |
| 4 | Mapster | 19.0 ns | 16.5 ns – 27.7 ns | 2.80× | 80 B | 52.7 M/s |
| 5 | Mapster build-time | 19.3 ns | 15.9 ns – 30.9 ns | 2.85× | 80 B | 51.9 M/s |
| 6 | AutoMapper | 57.1 ns | 52.1 ns – 71.5 ns | 8.44× | 80 B | 17.5 M/s |
| ref | hand-written | 6.76 ns | 5.85 ns – 8.91 ns | 1.00× | 80 B | 147.8 M/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (80 B), 1. ValueMapper 1.4 preview runtime (80 B), 1. Mapperly (80 B), 1. Mapster build-time (80 B), 1. Mapster (80 B), 1. AutoMapper (80 B).

### Nested objects

Input: two levels.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster build-time | 34.5 ns | 30.5 ns – 38.1 ns | 1.01× | 208 B | 29.0 M/s |
| 2 | Mapster | 35.4 ns | 33.1 ns – 38.3 ns | 1.04× | 208 B | 28.2 M/s |
| 3 | Mapperly | 37.1 ns | 33.3 ns – 41.3 ns | 1.09× | 208 B | 26.9 M/s |
| 4 | **ValueMapper 1.4 preview generated** | 38.1 ns | 33.6 ns – 46.3 ns | 1.12× | 208 B | 26.3 M/s |
| 5 | **ValueMapper 1.3.0** | 39.9 ns | 37.0 ns – 42.7 ns | 1.17× | 208 B | 25.0 M/s |
| 6 | **ValueMapper 1.4 preview runtime** | 40.7 ns | 35.6 ns – 48.3 ns | 1.19× | 208 B | 24.5 M/s |
| 7 | AutoMapper | 94.2 ns | 84.8 ns – 103.2 ns | 2.76× | 208 B | 10.6 M/s |
| 8 | **ValueMapper 1.2.7** | 233.9 ns | 226.2 ns – 247.8 ns | 6.86× | 288 B | 4.3 M/s |
| ref | hand-written | 34.1 ns | 31.9 ns – 37.6 ns | 1.00× | 208 B | 29.3 M/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (208 B), 1. ValueMapper 1.4 preview runtime (208 B), 1. Mapperly (208 B), 1. Mapster build-time (208 B), 1. Mapster (208 B), 1. AutoMapper (208 B), 1. ValueMapper 1.3.0 (208 B), 8. ValueMapper 1.2.7 (288 B).

### Deeply nested objects

Input: five levels.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | **ValueMapper 1.4 preview generated** | 58.0 ns | 56.0 ns – 60.6 ns | 0.92× | 480 B | 17.2 M/s |
| 1 | Mapster build-time | 58.1 ns | 54.8 ns – 59.6 ns | 0.92× | 480 B | 17.2 M/s |
| 3 | Mapperly | 59.7 ns | 54.6 ns – 67.1 ns | 0.94× | 480 B | 16.7 M/s |
| 4 | **ValueMapper 1.3.0** | 61.2 ns | 60.4 ns – 62.2 ns | 0.97× | 480 B | 16.3 M/s |
| 5 | Mapster | 63.8 ns | 53.6 ns – 92.5 ns | 1.01× | 480 B | 15.7 M/s |
| 6 | **ValueMapper 1.4 preview runtime** | 69.6 ns | 61.2 ns – 95.4 ns | 1.10× | 480 B | 14.4 M/s |
| 7 | AutoMapper | 108.6 ns | 102.6 ns – 113.7 ns | 1.72× | 480 B | 9.2 M/s |
| 8 | **ValueMapper 1.2.7** | 465.7 ns | 415.5 ns – 541.8 ns | 7.37× | 640 B | 2.1 M/s |
| ref | hand-written | 63.2 ns | 59.4 ns – 71.5 ns | 1.00× | 480 B | 15.8 M/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (480 B), 1. ValueMapper 1.4 preview runtime (480 B), 1. Mapperly (480 B), 1. Mapster build-time (480 B), 1. Mapster (480 B), 1. AutoMapper (480 B), 1. ValueMapper 1.3.0 (480 B), 8. ValueMapper 1.2.7 (640 B).

### Order with lines

Input: nested customer and ten order lines.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster build-time | 120.1 ns | 116.3 ns – 125.7 ns | 0.77× | 872 B | 8.3 M/s |
| 2 | Mapster | 149.4 ns | 131.8 ns – 173.4 ns | 0.96× | 872 B | 6.7 M/s |
| 3 | Mapperly | 160.0 ns | 144.7 ns – 184.0 ns | 1.02× | 912 B | 6.3 M/s |
| 4 | **ValueMapper 1.4 preview runtime** | 184.4 ns | 172.5 ns – 204.9 ns | 1.18× | 872 B | 5.4 M/s |
| 5 | **ValueMapper 1.4 preview generated** | 200.4 ns | 174.6 ns – 250.6 ns | 1.28× | 872 B | 5.0 M/s |
| 6 | AutoMapper | 285.7 ns | 242.4 ns – 370.3 ns | 1.83× | 1.0 KB | 3.5 M/s |
| ref | hand-written | 156.4 ns | 129.2 ns – 209.3 ns | 1.00× | 872 B | 6.4 M/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (872 B), 1. ValueMapper 1.4 preview runtime (872 B), 1. Mapster build-time (872 B), 1. Mapster (872 B), 5. Mapperly (912 B), 6. AutoMapper (1.0 KB).

### Object graph: 10 orders

Input: orders with customers and lines.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster build-time | 1.30 µs | 1.24 µs – 1.36 µs | 0.90× | 8.7 KB | 771.8 K/s |
| 2 | Mapster | 1.47 µs | 1.39 µs – 1.64 µs | 1.02× | 8.7 KB | 679.5 K/s |
| 3 | Mapperly | 1.51 µs | 1.44 µs – 1.60 µs | 1.05× | 9.1 KB | 660.3 K/s |
| 4 | AutoMapper | 2.25 µs | 2.12 µs – 2.36 µs | 1.56× | 10.8 KB | 444.5 K/s |
| 5 | **ValueMapper 1.4 preview runtime** | 9.95 µs | 9.44 µs – 10.5 µs | 6.88× | 8.7 KB | 100.5 K/s |
| 6 | **ValueMapper 1.4 preview generated** | 10.8 µs | 9.69 µs – 14.4 µs | 7.45× | 8.7 KB | 92.8 K/s |
| 7 | **ValueMapper 1.3.0** | 11.1 µs | 10.4 µs – 11.8 µs | 7.71× | 8.7 KB | 89.7 K/s |
| ref | hand-written | 1.45 µs | 1.30 µs – 1.69 µs | 1.00× | 8.7 KB | 691.2 K/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (8.7 KB), 1. ValueMapper 1.4 preview runtime (8.7 KB), 1. Mapster build-time (8.7 KB), 1. Mapster (8.7 KB), 1. ValueMapper 1.3.0 (8.7 KB), 6. Mapperly (9.1 KB), 7. AutoMapper (10.8 KB).

### Object graph: 100 orders

Input: orders with customers and lines.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster build-time | 13.9 µs | 12.8 µs – 16.0 µs | 1.02× | 86.0 KB | 72.0 K/s |
| 2 | Mapster | 16.2 µs | 15.0 µs – 16.7 µs | 1.19× | 86.0 KB | 61.8 K/s |
| 3 | Mapperly | 16.7 µs | 15.4 µs – 19.2 µs | 1.23× | 90.0 KB | 59.9 K/s |
| 4 | AutoMapper | 20.8 µs | 19.6 µs – 22.0 µs | 1.53× | 106.1 KB | 48.1 K/s |
| 5 | **ValueMapper 1.4 preview generated** | 105.1 µs | 100.2 µs – 111.9 µs | 7.74× | 86.0 KB | 9.5 K/s |
| 6 | **ValueMapper 1.4 preview runtime** | 106.5 µs | 102.3 µs – 111.4 µs | 7.85× | 86.0 KB | 9.4 K/s |
| 7 | **ValueMapper 1.3.0** | 137.4 µs | 124.4 µs – 144.3 µs | 10.13× | 216.2 KB | 7.3 K/s |
| ref | hand-written | 13.6 µs | 13.1 µs – 14.1 µs | 1.00× | 86.0 KB | 73.7 K/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (86.0 KB), 1. Mapster build-time (86.0 KB), 1. Mapster (86.0 KB), 4. ValueMapper 1.4 preview runtime (86.0 KB), 5. Mapperly (90.0 KB), 6. AutoMapper (106.1 KB), 7. ValueMapper 1.3.0 (216.2 KB).

### Object graph: 1,000 orders

Input: orders with customers and lines.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster build-time | 164.7 µs | 154.1 µs – 185.7 µs | 1.01× | 859.5 KB | 6.1 K/s |
| 2 | Mapster | 172.6 µs | 164.6 µs – 192.7 µs | 1.06× | 859.5 KB | 5.8 K/s |
| 3 | Mapperly | 191.3 µs | 177.0 µs – 202.2 µs | 1.17× | 898.6 KB | 5.2 K/s |
| 4 | AutoMapper | 243.2 µs | 230.7 µs – 264.1 µs | 1.49× | 1.03 MB | 4.1 K/s |
| 5 | **ValueMapper 1.3.0** | 1.87 ms | 1.76 ms – 1.97 ms | 11.44× | 2.03 MB | 535/s |
| 6 | **ValueMapper 1.4 preview generated** | 2.17 ms | 2.00 ms – 2.40 ms | 13.26× | 1.99 MB | 461/s |
| 7 | **ValueMapper 1.4 preview runtime** | 2.18 ms | 1.96 ms – 2.51 ms | 13.35× | 1.99 MB | 458/s |
| ref | hand-written | 163.5 µs | 154.8 µs – 172.3 µs | 1.00× | 859.5 KB | 6.1 K/s |

Memory, lowest first: 1. Mapster build-time (859.5 KB), 1. Mapster (859.5 KB), 3. Mapperly (898.6 KB), 4. AutoMapper (1.03 MB), 5. ValueMapper 1.4 preview runtime (1.99 MB), 6. ValueMapper 1.4 preview generated (1.99 MB), 7. ValueMapper 1.3.0 (2.03 MB).

### Collections

Input: a text list, a number array and a converted list.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster build-time | 257.1 ns | 240.8 ns – 279.4 ns | 0.74× | 1.6 KB | 3.9 M/s |
| 2 | **ValueMapper 1.4 preview generated** | 273.4 ns | 253.3 ns – 295.3 ns | 0.79× | 1.6 KB | 3.7 M/s |
| 3 | Mapster | 297.3 ns | 256.0 ns – 326.0 ns | 0.86× | 1.6 KB | 3.4 M/s |
| 4 | **ValueMapper 1.4 preview runtime** | 379.1 ns | 320.5 ns – 475.5 ns | 1.09× | 1.6 KB | 2.6 M/s |
| 5 | Mapperly | 427.5 ns | 389.3 ns – 480.5 ns | 1.23× | 1.6 KB | 2.3 M/s |
| 6 | AutoMapper | 752.2 ns | 659.4 ns – 826.1 ns | 2.17× | 3.2 KB | 1.3 M/s |
| ref | hand-written | 347.4 ns | 312.6 ns – 383.8 ns | 1.00× | 1.6 KB | 2.9 M/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (1.6 KB), 1. ValueMapper 1.4 preview runtime (1.6 KB), 1. Mapster build-time (1.6 KB), 1. Mapster (1.6 KB), 5. Mapperly (1.6 KB), 6. AutoMapper (3.2 KB).

### Array of objects

Input: 100 objects into an array.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 1.05 µs | 1.01 µs – 1.08 µs | 0.91× | 7.8 KB | 956.9 K/s |
| 2 | Mapster | 1.12 µs | 1.01 µs – 1.24 µs | 0.98× | 7.8 KB | 891.7 K/s |
| 3 | **ValueMapper 1.4 preview generated** | 1.18 µs | 1.08 µs – 1.34 µs | 1.02× | 7.8 KB | 850.8 K/s |
| 4 | Mapster build-time | 1.21 µs | 1.04 µs – 1.62 µs | 1.05× | 7.8 KB | 826.5 K/s |
| 5 | **ValueMapper 1.4 preview runtime** | 1.25 µs | 1.10 µs – 1.44 µs | 1.09× | 7.8 KB | 800.4 K/s |
| 6 | AutoMapper | 1.27 µs | 1.20 µs – 1.33 µs | 1.11× | 7.8 KB | 788.7 K/s |
| 7 | **ValueMapper 1.3.0** | 1.27 µs | 1.22 µs – 1.36 µs | 1.11× | 8.7 KB | 786.4 K/s |
| 8 | **ValueMapper 1.2.7** | 8.67 µs | 8.33 µs – 9.10 µs | 7.56× | 8.7 KB | 115.4 K/s |
| ref | hand-written | 1.15 µs | 1.04 µs – 1.27 µs | 1.00× | 7.8 KB | 871.7 K/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (7.8 KB), 1. ValueMapper 1.4 preview runtime (7.8 KB), 1. Mapperly (7.8 KB), 1. Mapster build-time (7.8 KB), 1. Mapster (7.8 KB), 1. AutoMapper (7.8 KB), 7. ValueMapper 1.2.7 (8.7 KB), 8. ValueMapper 1.3.0 (8.7 KB).

### Dictionaries

Input: two dictionaries of 50 entries.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | **ValueMapper 1.2.7** | 63.2 ns | 54.4 ns – 88.9 ns | 0.09× | 192 B | 15.8 M/s |
| 2 | Mapperly | 751.2 ns | 696.8 ns – 840.1 ns | 1.01× | 3.7 KB | 1.3 M/s |
| 3 | **ValueMapper 1.3.0** | 758.0 ns | 714.4 ns – 853.2 ns | 1.02× | 3.7 KB | 1.3 M/s |
| 4 | **ValueMapper 1.4 preview generated** | 806.0 ns | 744.6 ns – 900.0 ns | 1.09× | 3.7 KB | 1.2 M/s |
| 5 | **ValueMapper 1.4 preview runtime** | 813.5 ns | 725.6 ns – 987.6 ns | 1.10× | 3.7 KB | 1.2 M/s |
| 6 | Mapster build-time | 1.52 µs | 1.40 µs – 1.62 µs | 2.05× | 6.6 KB | 658.5 K/s |
| 7 | Mapster | 2.29 µs | 2.20 µs – 2.38 µs | 3.08× | 6.6 KB | 437.4 K/s |
| 8 | AutoMapper | 3.43 µs | 3.36 µs – 3.50 µs | 4.62× | 9.2 KB | 291.6 K/s |
| ref | hand-written | 741.6 ns | 695.7 ns – 794.4 ns | 1.00× | 3.7 KB | 1.3 M/s |

Memory, lowest first: 1. ValueMapper 1.2.7 (192 B), 2. ValueMapper 1.4 preview generated (3.7 KB), 2. ValueMapper 1.4 preview runtime (3.7 KB), 2. Mapperly (3.7 KB), 2. ValueMapper 1.3.0 (3.7 KB), 6. Mapster build-time (6.6 KB), 6. Mapster (6.6 KB), 8. AutoMapper (9.2 KB).

### Type conversions

Input: nine converted values.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster build-time | 30.4 ns | 28.8 ns – 31.9 ns | 0.79× | 184 B | 32.9 M/s |
| 2 | Mapperly | 32.5 ns | 29.4 ns – 34.2 ns | 0.85× | 184 B | 30.8 M/s |
| 3 | **ValueMapper 1.4 preview generated** | 33.1 ns | 30.9 ns – 34.9 ns | 0.87× | 184 B | 30.2 M/s |
| 4 | Mapster | 34.1 ns | 31.4 ns – 37.2 ns | 0.89× | 184 B | 29.3 M/s |
| 5 | **ValueMapper 1.4 preview runtime** | 34.4 ns | 32.5 ns – 36.6 ns | 0.90× | 184 B | 29.1 M/s |
| 6 | AutoMapper | 89.4 ns | 82.8 ns – 100.5 ns | 2.33× | 208 B | 11.2 M/s |
| ref | hand-written | 38.3 ns | 35.6 ns – 40.7 ns | 1.00× | 208 B | 26.1 M/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (184 B), 1. ValueMapper 1.4 preview runtime (184 B), 1. Mapperly (184 B), 1. Mapster build-time (184 B), 1. Mapster (184 B), 6. AutoMapper (208 B).

### Bulk: 100 objects

Input: a list of 100.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster build-time | 1.12 µs | 1.08 µs – 1.15 µs | 0.91× | 7.9 KB | 889.9 K/s |
| 2 | Mapperly | 1.17 µs | 1.05 µs – 1.28 µs | 0.95× | 7.9 KB | 856.1 K/s |
| 3 | Mapster | 1.18 µs | 1.09 µs – 1.23 µs | 0.96× | 7.9 KB | 848.2 K/s |
| 4 | **ValueMapper 1.3.0** | 1.20 µs | 1.15 µs – 1.25 µs | 0.97× | 8.7 KB | 835.9 K/s |
| 5 | **ValueMapper 1.4 preview generated** | 1.33 µs | 1.20 µs – 1.60 µs | 1.08× | 8.7 KB | 749.6 K/s |
| 6 | **ValueMapper 1.4 preview runtime** | 1.38 µs | 1.21 µs – 1.78 µs | 1.12× | 8.7 KB | 722.5 K/s |
| 7 | AutoMapper | 1.57 µs | 1.44 µs – 1.76 µs | 1.28× | 9.2 KB | 635.2 K/s |
| 8 | **ValueMapper 1.2.7** | 8.86 µs | 7.95 µs – 9.89 µs | 7.19× | 8.7 KB | 112.9 K/s |
| ref | hand-written | 1.23 µs | 1.14 µs – 1.36 µs | 1.00× | 7.9 KB | 811.6 K/s |
| – | ValueMapper generated `MapToExistingList` (one thread) | 1.15 µs | 1.09 µs – 1.22 µs | 0.94× | 7.9 KB | 866.7 K/s |
| – | ValueMapper runtime `MapToExistingList` (one thread) | 1.27 µs | 1.18 µs – 1.42 µs | 1.03× | 7.9 KB | 788.7 K/s |

Memory, lowest first: 1. Mapperly (7.9 KB), 1. Mapster build-time (7.9 KB), 1. Mapster (7.9 KB), 4. ValueMapper 1.2.7 (8.7 KB), 5. ValueMapper 1.4 preview generated (8.7 KB), 5. ValueMapper 1.4 preview runtime (8.7 KB), 5. ValueMapper 1.3.0 (8.7 KB), 8. AutoMapper (9.2 KB).

### Bulk: 1,000 objects

Input: a list of 1,000.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapster build-time | 11.0 µs | 10.6 µs – 11.6 µs | 0.92× | 78.2 KB | 90.7 K/s |
| 2 | Mapster | 11.7 µs | 11.4 µs – 12.4 µs | 0.98× | 78.2 KB | 85.8 K/s |
| 3 | **ValueMapper 1.4 preview generated** | 11.9 µs | 11.5 µs – 12.5 µs | 1.00× | 86.1 KB | 84.1 K/s |
| 4 | **ValueMapper 1.3.0** | 12.0 µs | 11.1 µs – 13.1 µs | 1.01× | 86.1 KB | 83.4 K/s |
| 5 | Mapperly | 12.1 µs | 11.4 µs – 13.6 µs | 1.02× | 78.2 KB | 82.4 K/s |
| 6 | **ValueMapper 1.4 preview runtime** | 12.9 µs | 12.0 µs – 14.7 µs | 1.08× | 86.1 KB | 77.4 K/s |
| 7 | AutoMapper | 14.0 µs | 12.9 µs – 15.2 µs | 1.18× | 86.5 KB | 71.3 K/s |
| 8 | **ValueMapper 1.2.7** | 31.1 µs | 30.5 µs – 31.7 µs | 2.61× | 96.8 KB | 32.1 K/s |
| ref | hand-written | 11.9 µs | 11.5 µs – 12.1 µs | 1.00× | 78.2 KB | 83.8 K/s |
| – | ValueMapper generated `MapToExistingList` (one thread) | 11.1 µs | 10.6 µs – 11.4 µs | 0.93× | 78.2 KB | 89.8 K/s |
| – | ValueMapper runtime `MapToExistingList` (one thread) | 12.1 µs | 11.5 µs – 12.4 µs | 1.01× | 78.2 KB | 83.0 K/s |

Memory, lowest first: 1. Mapperly (78.2 KB), 1. Mapster build-time (78.2 KB), 1. Mapster (78.2 KB), 4. ValueMapper 1.4 preview generated (86.1 KB), 4. ValueMapper 1.4 preview runtime (86.1 KB), 4. ValueMapper 1.3.0 (86.1 KB), 7. AutoMapper (86.5 KB), 8. ValueMapper 1.2.7 (96.8 KB).

### Bulk: 10,000 objects

Input: a list of 10,000.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | **ValueMapper 1.3.0** | 111.1 µs | 104.2 µs – 119.3 µs | 0.86× | 940.6 KB | 9.0 K/s |
| 2 | **ValueMapper 1.4 preview generated** | 114.7 µs | 109.5 µs – 126.1 µs | 0.88× | 940.6 KB | 8.7 K/s |
| 3 | **ValueMapper 1.4 preview runtime** | 118.7 µs | 107.4 µs – 155.4 µs | 0.91× | 940.6 KB | 8.4 K/s |
| 4 | Mapster build-time | 129.8 µs | 120.7 µs – 139.8 µs | 1.00× | 781.3 KB | 7.7 K/s |
| 5 | Mapperly | 140.6 µs | 129.8 µs – 160.6 µs | 1.08× | 781.3 KB | 7.1 K/s |
| 6 | Mapster | 152.9 µs | 132.6 µs – 170.1 µs | 1.18× | 781.3 KB | 6.5 K/s |
| 7 | **ValueMapper 1.2.7** | 263.2 µs | 255.5 µs – 270.3 µs | 2.03× | 940.6 KB | 3.8 K/s |
| 8 | AutoMapper | 798.3 µs | 513.1 µs – 978.6 µs | 6.15× | 959.5 KB | 1.3 K/s |
| ref | hand-written | 129.8 µs | 124.4 µs – 137.0 µs | 1.00× | 781.3 KB | 7.7 K/s |
| – | ValueMapper generated `MapToExistingList` (one thread) | 134.7 µs | 125.3 µs – 155.6 µs | 1.04× | 781.3 KB | 7.4 K/s |
| – | ValueMapper runtime `MapToExistingList` (one thread) | 146.5 µs | 136.8 µs – 176.6 µs | 1.13× | 781.3 KB | 6.8 K/s |

Memory, lowest first: 1. Mapster build-time (781.3 KB), 2. Mapperly (781.3 KB), 2. Mapster (781.3 KB), 4. ValueMapper 1.4 preview runtime (940.6 KB), 4. ValueMapper 1.3.0 (940.6 KB), 6. ValueMapper 1.4 preview generated (940.6 KB), 7. ValueMapper 1.2.7 (940.6 KB), 8. AutoMapper (959.5 KB).

### Concurrent use

Input: every processor core mapping at once, per object.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | **ValueMapper 1.4 preview generated** | 5.38 ns | 5.10 ns – 5.80 ns | 0.96× | 72 B | 185.9 M/s |
| 2 | **ValueMapper 1.3.0** | 5.47 ns | 5.20 ns – 5.66 ns | 0.97× | 72 B | 183.0 M/s |
| 3 | Mapster | 5.68 ns | 5.13 ns – 6.73 ns | 1.01× | 72 B | 176.1 M/s |
| 4 | Mapster build-time | 5.74 ns | 5.27 ns – 6.99 ns | 1.02× | 72 B | 174.2 M/s |
| 5 | Mapperly | 5.77 ns | 5.35 ns – 6.58 ns | 1.03× | 72 B | 173.3 M/s |
| 6 | **ValueMapper 1.4 preview runtime** | 5.89 ns | 5.19 ns – 7.83 ns | 1.05× | 72 B | 169.8 M/s |
| 7 | AutoMapper | 15.7 ns | 13.2 ns – 19.5 ns | 2.80× | 72 B | 63.6 M/s |
| 8 | **ValueMapper 1.2.7** | 19.0 ns | 17.3 ns – 24.6 ns | 3.39× | 72 B | 52.5 M/s |
| ref | hand-written | 5.61 ns | 5.17 ns – 6.66 ns | 1.00× | 72 B | 178.2 M/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (72 B), 1. ValueMapper 1.4 preview runtime (72 B), 1. Mapperly (72 B), 1. Mapster build-time (72 B), 1. Mapster (72 B), 1. AutoMapper (72 B), 1. ValueMapper 1.2.7 (72 B), 1. ValueMapper 1.3.0 (72 B).

### First use: simple object

Input: first call in a new process.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 425.2 µs | 397.7 µs – 451.6 µs | 0.99× | – | 2.4 K/s |
| 2 | **ValueMapper 1.4 preview generated** | 479.5 µs | 431.5 µs – 552.5 µs | 1.12× | – | 2.1 K/s |
| 3 | Mapster build-time | 587.2 µs | 519.1 µs – 670.1 µs | 1.37× | – | 1.7 K/s |
| 4 | **ValueMapper 1.3.0** | 24.4 ms | 21.9 ms – 27.4 ms | 56.95× | – | 41/s |
| 5 | **ValueMapper 1.4 preview runtime** | 24.6 ms | 23.0 ms – 27.9 ms | 57.39× | – | 41/s |
| 6 | **ValueMapper 1.2.7** | 29.5 ms | 26.0 ms – 35.5 ms | 68.92× | – | 34/s |
| 7 | Mapster | 66.7 ms | 64.0 ms – 75.4 ms | 155.65× | – | 15/s |
| 8 | AutoMapper | 103.4 ms | 92.8 ms – 116.1 ms | 241.28× | – | 10/s |
| ref | hand-written | 428.6 µs | 388.9 µs – 500.3 µs | 1.00× | – | 2.3 K/s |

Memory is not reported: BenchmarkDotNet measures it on an already-warm call.

### First use: nested object

Input: first call in a new process.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 495.8 µs | 460.2 µs – 549.8 µs | 1.07× | – | 2.0 K/s |
| 2 | **ValueMapper 1.4 preview generated** | 586.0 µs | 530.5 µs – 706.4 µs | 1.26× | – | 1.7 K/s |
| 3 | Mapster build-time | 599.9 µs | 576.7 µs – 626.1 µs | 1.29× | – | 1.7 K/s |
| 4 | **ValueMapper 1.4 preview runtime** | 27.1 ms | 25.9 ms – 28.9 ms | 58.33× | – | 37/s |
| 5 | **ValueMapper 1.2.7** | 28.0 ms | 26.1 ms – 31.3 ms | 60.12× | – | 36/s |
| 6 | **ValueMapper 1.3.0** | 28.5 ms | 26.4 ms – 32.7 ms | 61.19× | – | 35/s |
| 7 | Mapster | 67.4 ms | 61.1 ms – 77.5 ms | 144.87× | – | 15/s |
| 8 | AutoMapper | 98.2 ms | 93.6 ms – 107.3 ms | 210.96× | – | 10/s |
| ref | hand-written | 465.4 µs | 416.1 µs – 532.8 µs | 1.00× | – | 2.1 K/s |

Memory is not reported: BenchmarkDotNet measures it on an already-warm call.

### Concurrent use: nested

Input: every processor core mapping at once, per object.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | **ValueMapper 1.3.0** | 15.8 ns | 15.1 ns – 16.3 ns | 0.96× | 208 B | 63.4 M/s |
| 2 | Mapster build-time | 16.0 ns | 15.1 ns – 17.3 ns | 0.97× | 208 B | 62.4 M/s |
| 3 | Mapperly | 16.7 ns | 15.3 ns – 19.4 ns | 1.01× | 208 B | 59.7 M/s |
| 4 | **ValueMapper 1.4 preview runtime** | 16.8 ns | 15.3 ns – 22.0 ns | 1.02× | 208 B | 59.5 M/s |
| 5 | **ValueMapper 1.4 preview generated** | 17.1 ns | 15.0 ns – 21.9 ns | 1.04× | 208 B | 58.4 M/s |
| 6 | Mapster | 17.2 ns | 15.5 ns – 22.0 ns | 1.04× | 208 B | 58.0 M/s |
| 7 | AutoMapper | 25.4 ns | 22.2 ns – 32.6 ns | 1.54× | 208 B | 39.3 M/s |
| 8 | **ValueMapper 1.2.7** | 51.7 ns | 50.6 ns – 53.2 ns | 3.13× | 288 B | 19.3 M/s |
| ref | hand-written | 16.5 ns | 15.5 ns – 19.1 ns | 1.00× | 208 B | 60.6 M/s |

Memory, lowest first: 1. ValueMapper 1.4 preview generated (208 B), 1. ValueMapper 1.4 preview runtime (208 B), 1. Mapperly (208 B), 1. Mapster build-time (208 B), 1. Mapster (208 B), 1. AutoMapper (208 B), 1. ValueMapper 1.3.0 (208 B), 8. ValueMapper 1.2.7 (288 B).

### First use: renamed and ignored

Input: first call in a new process.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 338.2 µs | 301.1 µs – 423.3 µs | 1.06× | – | 3.0 K/s |
| 2 | **ValueMapper 1.4 preview generated** | 350.9 µs | 323.9 µs – 400.3 µs | 1.10× | – | 2.8 K/s |
| 3 | Mapster build-time | 501.2 µs | 426.8 µs – 699.3 µs | 1.57× | – | 2.0 K/s |
| 4 | **ValueMapper 1.3.0** | 23.4 ms | 22.2 ms – 25.0 ms | 73.20× | – | 43/s |
| 5 | **ValueMapper 1.2.7** | 24.7 ms | 23.0 ms – 26.1 ms | 77.37× | – | 40/s |
| 6 | **ValueMapper 1.4 preview runtime** | 25.9 ms | 23.4 ms – 34.4 ms | 81.02× | – | 39/s |
| 7 | Mapster | 67.0 ms | 59.6 ms – 74.5 ms | 209.51× | – | 15/s |
| 8 | AutoMapper | 105.3 ms | 93.2 ms – 130.5 ms | 329.40× | – | 9/s |
| ref | hand-written | 319.7 µs | 301.7 µs – 349.4 µs | 1.00× | – | 3.1 K/s |

Memory is not reported: BenchmarkDotNet measures it on an already-warm call.

### First use: all cores at once

Input: one first call per processor in a new process.

| Rank | Mapper | Mean | Range of runs | vs hand-written | Allocated | Throughput |
|---|---|---|---|---|---|---|
| 1 | Mapperly | 10.5 ms | 10.1 ms – 11.4 ms | 0.97× | – | 95/s |
| 2 | Mapster build-time | 10.6 ms | 10.1 ms – 10.9 ms | 0.97× | – | 95/s |
| 3 | **ValueMapper 1.4 preview generated** | 10.9 ms | 9.75 ms – 14.0 ms | 1.01× | – | 91/s |
| 4 | **ValueMapper 1.3.0** | 40.4 ms | 31.7 ms – 49.4 ms | 3.72× | – | 25/s |
| 5 | **ValueMapper 1.2.7** | 44.1 ms | 38.1 ms – 51.2 ms | 4.06× | – | 23/s |
| 6 | **ValueMapper 1.4 preview runtime** | 47.4 ms | 42.1 ms – 50.8 ms | 4.37× | – | 21/s |
| 7 | Mapster | 94.8 ms | 82.3 ms – 102.5 ms | 8.74× | – | 11/s |
| 8 | AutoMapper | 119.9 ms | 112.8 ms – 127.2 ms | 11.05× | – | 8/s |
| ref | hand-written | 10.8 ms | 10.0 ms – 11.5 ms | 1.00× | – | 92/s |

Memory is not reported: BenchmarkDotNet measures it on an already-warm call.

## Every run

Error is half of the 99.9% confidence interval. Gen0/1/2 are collections per 1,000 operations.

| Suite | Scenario | Method | Run | Mean | Median | Error | StdDev | N | Allocated | Gen0/1/2 |
|---|---|---|---|---|---|---|---|---|---|---|
| libraries | Array | AutoMapper | 1 | 1.22 µs | 1.21 µs | 20.3 ns | 53.2 ns | 80 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| libraries | Array | AutoMapper | 2 | 1.33 µs | 1.31 µs | 86.4 ns | 67.4 ns | 12 | 7.8 KB | 0.639 / 0.015 / 0.000 |
| libraries | Array | AutoMapper | 3 | 1.28 µs | 1.27 µs | 22.0 ns | 17.2 ns | 12 | 7.8 KB | 0.638 / 0.015 / 0.000 |
| libraries | Array | AutoMapper | 4 | 1.31 µs | 1.31 µs | 23.3 ns | 18.2 ns | 12 | 7.8 KB | 0.635 / 0.016 / 0.000 |
| libraries | Array | AutoMapper | 5 | 1.20 µs | 1.20 µs | 10.8 ns | 7.13 ns | 10 | 7.8 KB | 0.635 / 0.015 / 0.000 |
| libraries | Array | Manual | 1 | 1.27 µs | 1.20 µs | 62.7 ns | 184.7 ns | 100 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| libraries | Array | Manual | 2 | 1.06 µs | 1.06 µs | 29.4 ns | 23.0 ns | 12 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| libraries | Array | Manual | 3 | 1.10 µs | 1.09 µs | 26.8 ns | 20.9 ns | 12 | 7.8 KB | 0.636 / 0.016 / 0.000 |
| libraries | Array | Manual | 4 | 1.04 µs | 1.03 µs | 22.3 ns | 17.4 ns | 12 | 7.8 KB | 0.639 / 0.018 / 0.000 |
| libraries | Array | Manual | 5 | 1.26 µs | 1.25 µs | 103.8 ns | 81.1 ns | 12 | 7.8 KB | 0.635 / 0.018 / 0.000 |
| libraries | Array | Mapperly | 1 | 1.03 µs | 1.00 µs | 29.0 ns | 80.0 ns | 88 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| libraries | Array | Mapperly | 2 | 1.01 µs | 1.01 µs | 18.1 ns | 14.2 ns | 12 | 7.8 KB | 0.636 / 0.017 / 0.000 |
| libraries | Array | Mapperly | 3 | 1.07 µs | 1.07 µs | 21.5 ns | 15.6 ns | 11 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| libraries | Array | Mapperly | 4 | 1.08 µs | 1.07 µs | 86.4 ns | 57.1 ns | 10 | 7.8 KB | 0.637 / 0.017 / 0.000 |
| libraries | Array | Mapperly | 5 | 1.04 µs | 1.02 µs | 53.4 ns | 41.7 ns | 12 | 7.8 KB | 0.638 / 0.017 / 0.000 |
| libraries | Array | Mapster | 1 | 1.07 µs | 1.04 µs | 24.5 ns | 68.6 ns | 91 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| libraries | Array | Mapster | 2 | 1.15 µs | 1.15 µs | 42.9 ns | 33.5 ns | 12 | 7.8 KB | 0.636 / 0.014 / 0.000 |
| libraries | Array | Mapster | 3 | 1.24 µs | 1.26 µs | 94.8 ns | 74.0 ns | 12 | 7.8 KB | 0.638 / 0.017 / 0.000 |
| libraries | Array | Mapster | 4 | 1.14 µs | 1.13 µs | 58.8 ns | 45.9 ns | 12 | 7.8 KB | 0.637 / 0.017 / 0.000 |
| libraries | Array | Mapster | 5 | 1.01 µs | 1.01 µs | 17.4 ns | 12.6 ns | 11 | 7.8 KB | 0.639 / 0.016 / 0.000 |
| libraries | Array | MapsterGenerated | 1 | 1.62 µs | 1.67 µs | 77.4 ns | 228.1 ns | 100 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| libraries | Array | MapsterGenerated | 2 | 1.04 µs | 1.04 µs | 22.8 ns | 15.1 ns | 10 | 7.8 KB | 0.639 / 0.016 / 0.000 |
| libraries | Array | MapsterGenerated | 3 | 1.10 µs | 1.10 µs | 20.7 ns | 16.1 ns | 12 | 7.8 KB | 0.638 / 0.018 / 0.000 |
| libraries | Array | MapsterGenerated | 4 | 1.20 µs | 1.23 µs | 124.8 ns | 97.4 ns | 12 | 7.8 KB | 0.639 / 0.014 / 0.000 |
| libraries | Array | MapsterGenerated | 5 | 1.09 µs | 1.07 µs | 42.9 ns | 33.5 ns | 12 | 7.8 KB | 0.638 / 0.015 / 0.000 |
| libraries | Array | ValueMapper | 1 | 1.34 µs | 1.45 µs | 79.1 ns | 233.3 ns | 100 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| libraries | Array | ValueMapper | 2 | 1.17 µs | 1.17 µs | 32.2 ns | 25.2 ns | 12 | 7.8 KB | 0.638 / 0.018 / 0.000 |
| libraries | Array | ValueMapper | 3 | 1.11 µs | 1.11 µs | 16.3 ns | 11.8 ns | 11 | 7.8 KB | 0.636 / 0.018 / 0.000 |
| libraries | Array | ValueMapper | 4 | 1.08 µs | 1.08 µs | 13.0 ns | 8.58 ns | 10 | 7.8 KB | 0.637 / 0.017 / 0.000 |
| libraries | Array | ValueMapper | 5 | 1.18 µs | 1.18 µs | 28.5 ns | 22.2 ns | 12 | 7.8 KB | 0.639 / 0.014 / 0.000 |
| libraries | Bulk100 | AutoMapper | 1 | 1.76 µs | 1.65 µs | 104.1 ns | 306.9 ns | 100 | 9.2 KB | 0.748 / 0.021 / 0.000 |
| libraries | Bulk100 | AutoMapper | 2 | 1.67 µs | 1.68 µs | 66.6 ns | 52.0 ns | 12 | 9.2 KB | 0.742 / 0.019 / 0.000 |
| libraries | Bulk100 | AutoMapper | 3 | 1.53 µs | 1.53 µs | 18.5 ns | 13.4 ns | 11 | 9.2 KB | 0.744 / 0.019 / 0.000 |
| libraries | Bulk100 | AutoMapper | 4 | 1.44 µs | 1.43 µs | 50.0 ns | 36.2 ns | 11 | 9.2 KB | 0.748 / 0.023 / 0.000 |
| libraries | Bulk100 | AutoMapper | 5 | 1.47 µs | 1.47 µs | 32.0 ns | 25.0 ns | 12 | 9.2 KB | 0.744 / 0.018 / 0.000 |
| libraries | Bulk100 | Manual | 1 | 1.36 µs | 1.36 µs | 48.3 ns | 140.9 ns | 98 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| libraries | Bulk100 | Manual | 2 | 1.14 µs | 1.14 µs | 16.2 ns | 11.7 ns | 11 | 7.9 KB | 0.641 / 0.018 / 0.000 |
| libraries | Bulk100 | Manual | 3 | 1.25 µs | 1.25 µs | 25.4 ns | 19.8 ns | 12 | 7.9 KB | 0.640 / 0.015 / 0.000 |
| libraries | Bulk100 | Manual | 4 | 1.26 µs | 1.26 µs | 45.1 ns | 35.2 ns | 12 | 7.9 KB | 0.639 / 0.015 / 0.000 |
| libraries | Bulk100 | Manual | 5 | 1.15 µs | 1.15 µs | 36.3 ns | 28.4 ns | 12 | 7.9 KB | 0.638 / 0.015 / 0.000 |
| libraries | Bulk100 | Mapperly | 1 | 1.15 µs | 1.15 µs | 23.1 ns | 23.7 ns | 17 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| libraries | Bulk100 | Mapperly | 2 | 1.21 µs | 1.20 µs | 38.7 ns | 28.0 ns | 11 | 7.9 KB | 0.638 / 0.014 / 0.000 |
| libraries | Bulk100 | Mapperly | 3 | 1.15 µs | 1.15 µs | 11.9 ns | 9.27 ns | 12 | 7.9 KB | 0.640 / 0.014 / 0.000 |
| libraries | Bulk100 | Mapperly | 4 | 1.28 µs | 1.28 µs | 33.7 ns | 26.3 ns | 12 | 7.9 KB | 0.638 / 0.015 / 0.000 |
| libraries | Bulk100 | Mapperly | 5 | 1.05 µs | 1.04 µs | 26.1 ns | 17.2 ns | 10 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| libraries | Bulk100 | Mapster | 1 | 1.20 µs | 1.18 µs | 33.9 ns | 92.3 ns | 86 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| libraries | Bulk100 | Mapster | 2 | 1.15 µs | 1.14 µs | 24.4 ns | 19.0 ns | 12 | 7.9 KB | 0.638 / 0.015 / 0.000 |
| libraries | Bulk100 | Mapster | 3 | 1.23 µs | 1.21 µs | 106.3 ns | 83.0 ns | 12 | 7.9 KB | 0.638 / 0.015 / 0.000 |
| libraries | Bulk100 | Mapster | 4 | 1.23 µs | 1.22 µs | 14.9 ns | 11.6 ns | 12 | 7.9 KB | 0.640 / 0.015 / 0.000 |
| libraries | Bulk100 | Mapster | 5 | 1.09 µs | 1.09 µs | 15.2 ns | 11.8 ns | 12 | 7.9 KB | 0.640 / 0.017 / 0.000 |
| libraries | Bulk100 | MapsterGenerated | 1 | 1.08 µs | 1.07 µs | 21.4 ns | 43.7 ns | 51 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| libraries | Bulk100 | MapsterGenerated | 2 | 1.12 µs | 1.12 µs | 15.3 ns | 11.1 ns | 11 | 7.9 KB | 0.641 / 0.018 / 0.000 |
| libraries | Bulk100 | MapsterGenerated | 3 | 1.15 µs | 1.15 µs | 10.1 ns | 7.32 ns | 11 | 7.9 KB | 0.641 / 0.018 / 0.000 |
| libraries | Bulk100 | MapsterGenerated | 4 | 1.13 µs | 1.14 µs | 35.2 ns | 25.5 ns | 11 | 7.9 KB | 0.640 / 0.018 / 0.000 |
| libraries | Bulk100 | MapsterGenerated | 5 | 1.14 µs | 1.14 µs | 23.3 ns | 16.8 ns | 11 | 7.9 KB | 0.638 / 0.014 / 0.000 |
| libraries | Bulk100 | ValueMapper_MapList_Parallel | 1 | 1.60 µs | 1.60 µs | 55.9 ns | 162.3 ns | 97 | 8.7 KB | 0.711 / 0.021 / 0.000 |
| libraries | Bulk100 | ValueMapper_MapList_Parallel | 2 | 1.33 µs | 1.32 µs | 41.2 ns | 32.2 ns | 12 | 8.7 KB | 0.708 / 0.019 / 0.000 |
| libraries | Bulk100 | ValueMapper_MapList_Parallel | 3 | 1.30 µs | 1.30 µs | 16.3 ns | 11.8 ns | 11 | 8.7 KB | 0.707 / 0.021 / 0.000 |
| libraries | Bulk100 | ValueMapper_MapList_Parallel | 4 | 1.20 µs | 1.20 µs | 19.6 ns | 14.1 ns | 11 | 8.7 KB | 0.711 / 0.019 / 0.000 |
| libraries | Bulk100 | ValueMapper_MapList_Parallel | 5 | 1.25 µs | 1.26 µs | 35.8 ns | 28.0 ns | 12 | 8.7 KB | 0.708 / 0.021 / 0.000 |
| libraries | Bulk100 | ValueMapper_Sequential | 1 | 1.22 µs | 1.22 µs | 23.7 ns | 36.9 ns | 32 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| libraries | Bulk100 | ValueMapper_Sequential | 2 | 1.15 µs | 1.15 µs | 25.5 ns | 19.9 ns | 12 | 7.9 KB | 0.639 / 0.014 / 0.000 |
| libraries | Bulk100 | ValueMapper_Sequential | 3 | 1.21 µs | 1.21 µs | 99.7 ns | 77.8 ns | 12 | 7.9 KB | 0.642 / 0.018 / 0.000 |
| libraries | Bulk100 | ValueMapper_Sequential | 4 | 1.09 µs | 1.06 µs | 66.7 ns | 52.1 ns | 12 | 7.9 KB | 0.640 / 0.017 / 0.000 |
| libraries | Bulk100 | ValueMapper_Sequential | 5 | 1.11 µs | 1.11 µs | 17.4 ns | 13.6 ns | 12 | 7.9 KB | 0.640 / 0.017 / 0.000 |
| libraries | Bulk1000 | AutoMapper | 1 | 13.6 µs | 13.5 µs | 264.4 ns | 259.7 ns | 16 | 86.5 KB | 7.050 / 1.404 / 0.000 |
| libraries | Bulk1000 | AutoMapper | 2 | 15.2 µs | 15.3 µs | 717.9 ns | 474.8 ns | 10 | 86.5 KB | 7.033 / 1.361 / 0.000 |
| libraries | Bulk1000 | AutoMapper | 3 | 12.9 µs | 12.7 µs | 454.1 ns | 354.5 ns | 12 | 86.5 KB | 7.035 / 1.363 / 0.000 |
| libraries | Bulk1000 | AutoMapper | 4 | 14.7 µs | 14.8 µs | 221.5 ns | 172.9 ns | 12 | 86.5 KB | 7.021 / 1.383 / 0.000 |
| libraries | Bulk1000 | AutoMapper | 5 | 13.8 µs | 13.8 µs | 105.7 ns | 76.4 ns | 11 | 86.5 KB | 7.048 / 1.377 / 0.000 |
| libraries | Bulk1000 | Manual | 1 | 12.0 µs | 11.9 µs | 173.1 ns | 153.5 ns | 14 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| libraries | Bulk1000 | Manual | 2 | 12.1 µs | 12.1 µs | 182.4 ns | 142.4 ns | 12 | 78.2 KB | 6.351 / 1.155 / 0.000 |
| libraries | Bulk1000 | Manual | 3 | 11.5 µs | 11.5 µs | 134.8 ns | 105.2 ns | 12 | 78.2 KB | 6.371 / 1.211 / 0.000 |
| libraries | Bulk1000 | Manual | 4 | 12.1 µs | 12.0 µs | 469.7 ns | 366.7 ns | 12 | 78.2 KB | 6.357 / 1.175 / 0.000 |
| libraries | Bulk1000 | Manual | 5 | 12.0 µs | 11.9 µs | 164.1 ns | 108.6 ns | 10 | 78.2 KB | 6.363 / 1.184 / 0.000 |
| libraries | Bulk1000 | Mapperly | 1 | 11.5 µs | 11.5 µs | 181.1 ns | 151.2 ns | 13 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| libraries | Bulk1000 | Mapperly | 2 | 11.6 µs | 11.6 µs | 95.5 ns | 74.6 ns | 12 | 78.2 KB | 6.347 / 1.205 / 0.000 |
| libraries | Bulk1000 | Mapperly | 3 | 11.4 µs | 11.4 µs | 140.0 ns | 109.3 ns | 12 | 78.2 KB | 6.355 / 1.189 / 0.000 |
| libraries | Bulk1000 | Mapperly | 4 | 12.5 µs | 12.8 µs | 1.04 µs | 808.7 ns | 12 | 78.2 KB | 6.335 / 1.197 / 0.000 |
| libraries | Bulk1000 | Mapperly | 5 | 13.6 µs | 13.5 µs | 1.03 µs | 806.7 ns | 12 | 78.2 KB | 6.343 / 1.166 / 0.000 |
| libraries | Bulk1000 | Mapster | 1 | 11.6 µs | 11.5 µs | 231.3 ns | 512.6 ns | 59 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| libraries | Bulk1000 | Mapster | 2 | 11.4 µs | 11.3 µs | 153.4 ns | 119.8 ns | 12 | 78.2 KB | 6.356 / 1.204 / 0.000 |
| libraries | Bulk1000 | Mapster | 3 | 11.4 µs | 11.4 µs | 322.0 ns | 251.4 ns | 12 | 78.2 KB | 6.352 / 1.205 / 0.000 |
| libraries | Bulk1000 | Mapster | 4 | 12.4 µs | 12.3 µs | 445.8 ns | 348.0 ns | 12 | 78.2 KB | 6.353 / 1.182 / 0.000 |
| libraries | Bulk1000 | Mapster | 5 | 11.5 µs | 11.5 µs | 162.8 ns | 127.1 ns | 12 | 78.2 KB | 6.342 / 1.195 / 0.000 |
| libraries | Bulk1000 | MapsterGenerated | 1 | 10.7 µs | 10.6 µs | 214.1 ns | 285.8 ns | 25 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| libraries | Bulk1000 | MapsterGenerated | 2 | 10.6 µs | 10.5 µs | 331.0 ns | 258.4 ns | 12 | 78.2 KB | 6.375 / 1.208 / 0.000 |
| libraries | Bulk1000 | MapsterGenerated | 3 | 10.7 µs | 10.9 µs | 562.6 ns | 439.3 ns | 12 | 78.2 KB | 6.351 / 1.173 / 0.000 |
| libraries | Bulk1000 | MapsterGenerated | 4 | 11.6 µs | 11.7 µs | 258.3 ns | 201.6 ns | 12 | 78.2 KB | 6.343 / 1.204 / 0.000 |
| libraries | Bulk1000 | MapsterGenerated | 5 | 11.4 µs | 11.3 µs | 228.7 ns | 178.5 ns | 12 | 78.2 KB | 6.380 / 1.213 / 0.000 |
| libraries | Bulk1000 | ValueMapper_MapList_Parallel | 1 | 11.5 µs | 11.5 µs | 222.6 ns | 297.2 ns | 25 | 86.1 KB | 7.019 / 1.404 / 0.000 |
| libraries | Bulk1000 | ValueMapper_MapList_Parallel | 2 | 11.7 µs | 11.4 µs | 708.8 ns | 553.3 ns | 12 | 86.1 KB | 6.986 / 1.360 / 0.000 |
| libraries | Bulk1000 | ValueMapper_MapList_Parallel | 3 | 12.3 µs | 12.2 µs | 217.5 ns | 169.8 ns | 12 | 86.1 KB | 7.000 / 1.373 / 0.000 |
| libraries | Bulk1000 | ValueMapper_MapList_Parallel | 4 | 11.6 µs | 11.6 µs | 172.1 ns | 124.4 ns | 11 | 86.1 KB | 7.018 / 1.366 / 0.000 |
| libraries | Bulk1000 | ValueMapper_MapList_Parallel | 5 | 12.5 µs | 12.6 µs | 464.2 ns | 335.7 ns | 11 | 86.1 KB | 6.980 / 1.387 / 0.000 |
| libraries | Bulk1000 | ValueMapper_Sequential | 1 | 10.6 µs | 10.6 µs | 209.4 ns | 279.5 ns | 25 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| libraries | Bulk1000 | ValueMapper_Sequential | 2 | 11.3 µs | 11.3 µs | 102.6 ns | 74.2 ns | 11 | 78.2 KB | 6.344 / 1.206 / 0.000 |
| libraries | Bulk1000 | ValueMapper_Sequential | 3 | 11.2 µs | 11.2 µs | 169.1 ns | 132.0 ns | 12 | 78.2 KB | 6.379 / 1.204 / 0.000 |
| libraries | Bulk1000 | ValueMapper_Sequential | 4 | 11.4 µs | 11.4 µs | 514.8 ns | 401.9 ns | 12 | 78.2 KB | 6.342 / 1.193 / 0.000 |
| libraries | Bulk1000 | ValueMapper_Sequential | 5 | 11.2 µs | 11.2 µs | 101.2 ns | 79.0 ns | 12 | 78.2 KB | 6.376 / 1.212 / 0.000 |
| libraries | Bulk10000 | AutoMapper | 1 | 513.1 µs | 464.9 µs | 37.1 µs | 104.0 µs | 91 | 959.5 KB | 83.008 / 82.031 / 41.016 |
| libraries | Bulk10000 | AutoMapper | 2 | 821.5 µs | 812.9 µs | 118.5 µs | 92.5 µs | 12 | 959.5 KB | 93.750 / 90.625 / 28.125 |
| libraries | Bulk10000 | AutoMapper | 3 | 978.6 µs | 985.7 µs | 50.7 µs | 36.7 µs | 11 | 959.5 KB | 95.238 / 92.262 / 29.762 |
| libraries | Bulk10000 | AutoMapper | 4 | 911.2 µs | 923.5 µs | 61.5 µs | 48.0 µs | 12 | 959.5 KB | 95.238 / 92.262 / 29.762 |
| libraries | Bulk10000 | AutoMapper | 5 | 767.1 µs | 769.5 µs | 54.7 µs | 39.5 µs | 11 | 959.5 KB | 93.750 / 90.625 / 28.125 |
| libraries | Bulk10000 | Manual | 1 | 124.4 µs | 124.1 µs | 2.46 µs | 2.63 µs | 18 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| libraries | Bulk10000 | Manual | 2 | 128.7 µs | 128.4 µs | 1.27 µs | 840.0 ns | 10 | 781.3 KB | 63.525 / 24.078 / 0.000 |
| libraries | Bulk10000 | Manual | 3 | 137.0 µs | 137.0 µs | 1.96 µs | 1.53 µs | 12 | 781.3 KB | 63.596 / 24.123 / 0.000 |
| libraries | Bulk10000 | Manual | 4 | 131.9 µs | 130.5 µs | 8.27 µs | 5.47 µs | 10 | 781.3 KB | 63.725 / 23.897 / 0.000 |
| libraries | Bulk10000 | Manual | 5 | 126.9 µs | 127.3 µs | 1.56 µs | 1.22 µs | 12 | 781.3 KB | 63.210 / 24.148 / 0.000 |
| libraries | Bulk10000 | Mapperly | 1 | 136.6 µs | 136.2 µs | 2.85 µs | 7.79 µs | 87 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| libraries | Bulk10000 | Mapperly | 2 | 142.7 µs | 143.0 µs | 4.55 µs | 3.29 µs | 11 | 781.3 KB | 63.492 / 24.306 / 0.000 |
| libraries | Bulk10000 | Mapperly | 3 | 129.8 µs | 129.8 µs | 1.03 µs | 805.0 ns | 12 | 781.3 KB | 63.525 / 24.078 / 0.000 |
| libraries | Bulk10000 | Mapperly | 4 | 133.5 µs | 133.6 µs | 3.15 µs | 2.46 µs | 12 | 781.3 KB | 63.668 / 23.949 / 0.000 |
| libraries | Bulk10000 | Mapperly | 5 | 160.6 µs | 162.0 µs | 20.4 µs | 15.9 µs | 12 | 781.3 KB | 63.165 / 23.936 / 0.000 |
| libraries | Bulk10000 | Mapster | 1 | 157.9 µs | 145.8 µs | 9.06 µs | 26.7 µs | 100 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| libraries | Bulk10000 | Mapster | 2 | 170.1 µs | 171.3 µs | 15.4 µs | 12.0 µs | 12 | 781.3 KB | 63.172 / 23.522 / 0.000 |
| libraries | Bulk10000 | Mapster | 3 | 132.6 µs | 131.4 µs | 3.88 µs | 3.03 µs | 12 | 781.3 KB | 63.616 / 23.996 / 0.000 |
| libraries | Bulk10000 | Mapster | 4 | 162.9 µs | 161.9 µs | 13.0 µs | 10.1 µs | 12 | 781.3 KB | 63.138 / 24.235 / 0.000 |
| libraries | Bulk10000 | Mapster | 5 | 141.2 µs | 141.6 µs | 3.95 µs | 2.86 µs | 11 | 781.3 KB | 63.626 / 24.212 / 0.000 |
| libraries | Bulk10000 | MapsterGenerated | 1 | 127.9 µs | 125.4 µs | 3.38 µs | 9.20 µs | 86 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| libraries | Bulk10000 | MapsterGenerated | 2 | 134.7 µs | 134.2 µs | 7.07 µs | 5.52 µs | 12 | 781.3 KB | 63.550 / 24.160 / 0.000 |
| libraries | Bulk10000 | MapsterGenerated | 3 | 120.7 µs | 120.2 µs | 1.27 µs | 991.9 ns | 12 | 781.3 KB | 63.484 / 24.114 / 0.000 |
| libraries | Bulk10000 | MapsterGenerated | 4 | 126.1 µs | 124.7 µs | 5.06 µs | 3.95 µs | 12 | 781.3 KB | 63.477 / 23.926 / 0.000 |
| libraries | Bulk10000 | MapsterGenerated | 5 | 139.8 µs | 137.4 µs | 8.69 µs | 6.79 µs | 12 | 781.3 KB | 63.462 / 24.038 / 0.000 |
| libraries | Bulk10000 | ValueMapper_MapList_Parallel | 1 | 126.1 µs | 128.7 µs | 4.28 µs | 12.5 µs | 99 | 940.5 KB | 77.393 / 41.504 / 0.000 |
| libraries | Bulk10000 | ValueMapper_MapList_Parallel | 2 | 114.3 µs | 114.6 µs | 2.27 µs | 1.50 µs | 10 | 940.6 KB | 77.324 / 41.266 / 0.000 |
| libraries | Bulk10000 | ValueMapper_MapList_Parallel | 3 | 113.5 µs | 113.4 µs | 4.34 µs | 3.39 µs | 12 | 940.6 KB | 77.437 / 40.487 / 0.000 |
| libraries | Bulk10000 | ValueMapper_MapList_Parallel | 4 | 109.9 µs | 109.9 µs | 3.18 µs | 2.10 µs | 10 | 940.6 KB | 77.338 / 39.119 / 0.000 |
| libraries | Bulk10000 | ValueMapper_MapList_Parallel | 5 | 109.5 µs | 109.9 µs | 4.76 µs | 3.72 µs | 12 | 940.6 KB | 77.110 / 40.990 / 0.000 |
| libraries | Bulk10000 | ValueMapper_Sequential | 1 | 155.6 µs | 145.0 µs | 8.34 µs | 24.3 µs | 98 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| libraries | Bulk10000 | ValueMapper_Sequential | 2 | 125.3 µs | 125.3 µs | 3.30 µs | 2.58 µs | 12 | 781.3 KB | 63.500 / 24.000 / 0.000 |
| libraries | Bulk10000 | ValueMapper_Sequential | 3 | 132.9 µs | 132.2 µs | 3.08 µs | 2.40 µs | 12 | 781.3 KB | 63.559 / 23.835 / 0.000 |
| libraries | Bulk10000 | ValueMapper_Sequential | 4 | 127.7 µs | 126.8 µs | 2.44 µs | 1.91 µs | 12 | 781.3 KB | 63.525 / 24.078 / 0.000 |
| libraries | Bulk10000 | ValueMapper_Sequential | 5 | 132.2 µs | 132.4 µs | 2.01 µs | 1.33 µs | 10 | 781.3 KB | 63.542 / 23.958 / 0.000 |
| libraries | ColdConcurrent | AutoMapper | 1 | 112.8 ms | 113.7 ms | 11.5 ms | 10.8 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | AutoMapper | 2 | 116.3 ms | 105.7 ms | 39.7 ms | 37.1 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | AutoMapper | 3 | 121.5 ms | 107.6 ms | 54.9 ms | 51.3 ms | 15 | 3.8 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | AutoMapper | 4 | 127.2 ms | 119.4 ms | 41.0 ms | 38.4 ms | 15 | 3.2 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | AutoMapper | 5 | 121.5 ms | 111.4 ms | 38.4 ms | 35.9 ms | 15 | 3.4 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Manual | 1 | 10.8 ms | 10.3 ms | 1.68 ms | 1.57 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Manual | 2 | 11.5 ms | 11.3 ms | 1.29 ms | 1.21 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Manual | 3 | 10.3 ms | 10.1 ms | 949.1 µs | 887.8 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Manual | 4 | 11.5 ms | 11.1 ms | 2.58 ms | 2.41 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Manual | 5 | 10.0 ms | 9.99 ms | 688.5 µs | 644.0 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Mapperly | 1 | 10.6 ms | 10.8 ms | 858.5 µs | 803.1 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Mapperly | 2 | 10.1 ms | 10.2 ms | 375.2 µs | 351.0 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Mapperly | 3 | 11.4 ms | 10.5 ms | 1.62 ms | 1.51 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Mapperly | 4 | 10.2 ms | 9.99 ms | 542.4 µs | 507.4 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Mapperly | 5 | 10.1 ms | 10.0 ms | 454.2 µs | 424.9 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Mapster | 1 | 82.3 ms | 78.8 ms | 17.0 ms | 15.9 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Mapster | 2 | 91.0 ms | 73.6 ms | 68.5 ms | 64.1 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Mapster | 3 | 100.4 ms | 83.3 ms | 73.5 ms | 68.7 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Mapster | 4 | 98.1 ms | 88.5 ms | 48.3 ms | 45.1 ms | 15 | 3.8 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | Mapster | 5 | 102.5 ms | 87.1 ms | 49.8 ms | 46.5 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | MapsterGenerated | 1 | 10.7 ms | 10.1 ms | 2.70 ms | 2.53 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | MapsterGenerated | 2 | 10.7 ms | 10.4 ms | 711.8 µs | 665.8 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | MapsterGenerated | 3 | 10.3 ms | 10.1 ms | 742.2 µs | 694.3 µs | 15 | 3.3 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | MapsterGenerated | 4 | 10.1 ms | 9.94 ms | 583.1 µs | 545.5 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | MapsterGenerated | 5 | 10.9 ms | 10.5 ms | 1.35 ms | 1.26 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | ValueMapper | 1 | 14.0 ms | 14.1 ms | 2.47 ms | 2.31 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | ValueMapper | 2 | 10.4 ms | 10.1 ms | 751.6 µs | 703.0 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | ValueMapper | 3 | 10.2 ms | 10.1 ms | 414.4 µs | 387.6 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | ValueMapper | 4 | 10.5 ms | 10.1 ms | 986.2 µs | 922.5 µs | 15 | 3.3 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdConcurrent | ValueMapper | 5 | 9.75 ms | 9.65 ms | 322.8 µs | 301.9 µs | 15 | 3.7 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | AutoMapper | 1 | 130.5 ms | 125.7 ms | 14.3 ms | 13.4 ms | 15 | 600 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | AutoMapper | 2 | 106.6 ms | 104.6 ms | 6.39 ms | 5.98 ms | 15 | 5.6 KB | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | AutoMapper | 3 | 93.2 ms | 93.8 ms | 2.66 ms | 2.49 ms | 15 | 536 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | AutoMapper | 4 | 102.4 ms | 99.5 ms | 8.39 ms | 7.84 ms | 15 | 600 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | AutoMapper | 5 | 93.9 ms | 92.8 ms | 3.68 ms | 3.44 ms | 15 | 536 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Manual | 1 | 323.9 µs | 317.1 µs | 56.9 µs | 53.2 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Manual | 2 | 312.3 µs | 312.0 µs | 17.0 µs | 15.9 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Manual | 3 | 349.4 µs | 323.6 µs | 105.6 µs | 98.8 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Manual | 4 | 311.4 µs | 311.6 µs | 11.4 µs | 10.7 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Manual | 5 | 301.7 µs | 302.8 µs | 13.7 µs | 12.8 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Mapperly | 1 | 325.3 µs | 311.4 µs | 38.1 µs | 35.7 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Mapperly | 2 | 331.0 µs | 316.2 µs | 63.3 µs | 59.3 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Mapperly | 3 | 423.3 µs | 405.3 µs | 168.9 µs | 158.0 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Mapperly | 4 | 310.1 µs | 302.7 µs | 31.8 µs | 29.8 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Mapperly | 5 | 301.1 µs | 300.2 µs | 15.6 µs | 14.6 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Mapster | 1 | 74.5 ms | 73.5 ms | 9.69 ms | 9.07 ms | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Mapster | 2 | 65.5 ms | 62.0 ms | 6.16 ms | 5.77 ms | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Mapster | 3 | 73.6 ms | 73.5 ms | 12.2 ms | 11.4 ms | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Mapster | 4 | 61.8 ms | 61.7 ms | 970.8 µs | 908.0 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | Mapster | 5 | 59.6 ms | 59.7 ms | 1.50 ms | 1.40 ms | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | MapsterGenerated | 1 | 501.6 µs | 441.7 µs | 137.7 µs | 128.8 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | MapsterGenerated | 2 | 426.8 µs | 418.1 µs | 42.3 µs | 39.6 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | MapsterGenerated | 3 | 699.3 µs | 677.1 µs | 193.0 µs | 180.5 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | MapsterGenerated | 4 | 433.4 µs | 424.2 µs | 33.9 µs | 31.7 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | MapsterGenerated | 5 | 444.8 µs | 434.1 µs | 38.9 µs | 36.4 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | ValueMapper | 1 | 400.3 µs | 343.7 µs | 83.8 µs | 78.3 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | ValueMapper | 2 | 358.2 µs | 352.1 µs | 39.9 µs | 37.3 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | ValueMapper | 3 | 323.9 µs | 317.6 µs | 38.9 µs | 36.4 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | ValueMapper | 4 | 336.2 µs | 336.0 µs | 10.8 µs | 10.1 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdCustom | ValueMapper | 5 | 336.1 µs | 334.6 µs | 6.97 µs | 6.52 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | AutoMapper | 1 | 116.1 ms | 116.5 ms | 17.6 ms | 16.5 ms | 15 | 560 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | AutoMapper | 2 | 95.6 ms | 94.6 ms | 3.52 ms | 3.29 ms | 15 | 560 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | AutoMapper | 3 | 108.6 ms | 99.8 ms | 22.0 ms | 20.6 ms | 15 | 560 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | AutoMapper | 4 | 104.0 ms | 101.4 ms | 10.6 ms | 9.95 ms | 15 | 560 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | AutoMapper | 5 | 92.8 ms | 92.7 ms | 2.36 ms | 2.21 ms | 15 | 560 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Manual | 1 | 415.2 µs | 398.6 µs | 60.7 µs | 56.8 µs | 15 | 136 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Manual | 2 | 407.4 µs | 399.7 µs | 19.0 µs | 17.7 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Manual | 3 | 500.3 µs | 513.3 µs | 135.6 µs | 126.8 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Manual | 4 | 388.9 µs | 391.3 µs | 14.0 µs | 13.1 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Manual | 5 | 431.3 µs | 415.7 µs | 41.0 µs | 38.4 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Mapperly | 1 | 447.8 µs | 419.1 µs | 92.1 µs | 86.1 µs | 15 | 184 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Mapperly | 2 | 422.6 µs | 408.2 µs | 58.3 µs | 54.6 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Mapperly | 3 | 397.7 µs | 388.0 µs | 26.7 µs | 25.0 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Mapperly | 4 | 451.6 µs | 456.4 µs | 62.6 µs | 58.6 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Mapperly | 5 | 406.4 µs | 403.2 µs | 15.7 µs | 14.6 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Mapster | 1 | 75.4 ms | 76.2 ms | 8.59 ms | 8.03 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Mapster | 2 | 64.3 ms | 63.5 ms | 4.09 ms | 3.82 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Mapster | 3 | 64.0 ms | 64.3 ms | 1.63 ms | 1.52 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Mapster | 4 | 64.4 ms | 64.1 ms | 1.90 ms | 1.78 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | Mapster | 5 | 65.6 ms | 65.1 ms | 3.35 ms | 3.14 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | MapsterGenerated | 1 | 537.0 µs | 524.2 µs | 63.5 µs | 59.4 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | MapsterGenerated | 2 | 670.1 µs | 669.4 µs | 143.7 µs | 134.4 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | MapsterGenerated | 3 | 519.1 µs | 511.5 µs | 36.4 µs | 34.0 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | MapsterGenerated | 4 | 662.0 µs | 692.7 µs | 125.1 µs | 117.0 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | MapsterGenerated | 5 | 547.8 µs | 534.3 µs | 46.7 µs | 43.7 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | ValueMapper | 1 | 431.5 µs | 424.8 µs | 45.5 µs | 42.5 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | ValueMapper | 2 | 438.3 µs | 430.0 µs | 24.8 µs | 23.2 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | ValueMapper | 3 | 535.1 µs | 535.9 µs | 197.4 µs | 184.6 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | ValueMapper | 4 | 552.5 µs | 573.3 µs | 114.9 µs | 107.4 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdFlat | ValueMapper | 5 | 440.1 µs | 429.0 µs | 33.9 µs | 31.7 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | AutoMapper | 1 | 107.3 ms | 107.0 ms | 10.6 ms | 9.94 ms | 15 | 696 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | AutoMapper | 2 | 94.5 ms | 94.8 ms | 2.34 ms | 2.19 ms | 15 | 696 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | AutoMapper | 3 | 93.6 ms | 93.1 ms | 2.34 ms | 2.19 ms | 15 | 696 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | AutoMapper | 4 | 97.5 ms | 95.3 ms | 5.65 ms | 5.29 ms | 15 | 696 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | AutoMapper | 5 | 97.9 ms | 97.1 ms | 5.51 ms | 5.15 ms | 15 | 408 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Manual | 1 | 455.9 µs | 435.6 µs | 80.3 µs | 75.1 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Manual | 2 | 532.8 µs | 489.9 µs | 108.0 µs | 101.0 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Manual | 3 | 416.1 µs | 414.8 µs | 36.8 µs | 34.4 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Manual | 4 | 475.8 µs | 439.1 µs | 89.7 µs | 83.9 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Manual | 5 | 446.2 µs | 439.8 µs | 31.7 µs | 29.6 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Mapperly | 1 | 549.8 µs | 494.9 µs | 205.3 µs | 192.1 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Mapperly | 2 | 492.3 µs | 480.7 µs | 38.9 µs | 36.4 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Mapperly | 3 | 495.4 µs | 472.8 µs | 57.7 µs | 54.0 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Mapperly | 4 | 481.5 µs | 479.2 µs | 26.5 µs | 24.8 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Mapperly | 5 | 460.2 µs | 459.8 µs | 12.7 µs | 11.9 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Mapster | 1 | 70.1 ms | 67.3 ms | 8.11 ms | 7.59 ms | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Mapster | 2 | 61.1 ms | 61.0 ms | 1.11 ms | 1.04 ms | 15 | 272 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Mapster | 3 | 77.5 ms | 78.2 ms | 11.5 ms | 10.8 ms | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Mapster | 4 | 62.7 ms | 62.2 ms | 2.69 ms | 2.52 ms | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | Mapster | 5 | 65.7 ms | 63.8 ms | 5.97 ms | 5.58 ms | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | MapsterGenerated | 1 | 599.8 µs | 594.3 µs | 76.6 µs | 71.6 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | MapsterGenerated | 2 | 626.1 µs | 611.8 µs | 62.3 µs | 58.3 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | MapsterGenerated | 3 | 576.7 µs | 579.2 µs | 31.6 µs | 29.5 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | MapsterGenerated | 4 | 595.2 µs | 592.7 µs | 26.6 µs | 24.8 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | MapsterGenerated | 5 | 601.9 µs | 589.0 µs | 62.6 µs | 58.5 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | ValueMapper | 1 | 706.4 µs | 604.2 µs | 276.6 µs | 258.7 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | ValueMapper | 2 | 562.3 µs | 557.6 µs | 27.3 µs | 25.5 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | ValueMapper | 3 | 530.5 µs | 511.6 µs | 52.5 µs | 49.1 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | ValueMapper | 4 | 566.5 µs | 559.9 µs | 24.2 µs | 22.6 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdNested | ValueMapper | 5 | 564.5 µs | 558.4 µs | 22.0 µs | 20.6 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdUnseen | ValueMapper | 1 | 24.6 ms | 23.7 ms | 3.82 ms | 3.57 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdUnseen | ValueMapper | 2 | 26.4 ms | 26.0 ms | 3.03 ms | 2.83 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | ColdUnseen | ValueMapper | 3 | 24.5 ms | 24.2 ms | 606.5 µs | 567.3 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| libraries | Collection | AutoMapper | 1 | 826.1 ns | 777.9 ns | 47.4 ns | 139.1 ns | 99 | 3.2 KB | 0.265 / 0.000 / 0.000 |
| libraries | Collection | AutoMapper | 2 | 746.2 ns | 741.9 ns | 19.0 ns | 13.7 ns | 11 | 3.2 KB | 0.264 / 0.000 / 0.000 |
| libraries | Collection | AutoMapper | 3 | 736.2 ns | 736.5 ns | 14.6 ns | 10.6 ns | 11 | 3.2 KB | 0.264 / 0.000 / 0.000 |
| libraries | Collection | AutoMapper | 4 | 793.2 ns | 792.8 ns | 29.5 ns | 23.0 ns | 12 | 3.2 KB | 0.264 / 0.000 / 0.000 |
| libraries | Collection | AutoMapper | 5 | 659.4 ns | 659.5 ns | 9.28 ns | 6.71 ns | 11 | 3.2 KB | 0.263 / 0.000 / 0.000 |
| libraries | Collection | Manual | 1 | 378.6 ns | 354.3 ns | 21.6 ns | 63.8 ns | 100 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | Manual | 2 | 312.6 ns | 313.9 ns | 4.60 ns | 3.59 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | Manual | 3 | 332.7 ns | 334.2 ns | 7.21 ns | 5.21 ns | 11 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | Manual | 4 | 383.8 ns | 384.9 ns | 14.1 ns | 11.0 ns | 12 | 1.6 KB | 0.126 / 0.000 / 0.000 |
| libraries | Collection | Manual | 5 | 329.5 ns | 326.1 ns | 13.8 ns | 10.8 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | Mapperly | 1 | 480.5 ns | 465.1 ns | 18.7 ns | 53.6 ns | 95 | 1.6 KB | 0.131 / 0.000 / 0.000 |
| libraries | Collection | Mapperly | 2 | 406.9 ns | 408.2 ns | 12.5 ns | 9.76 ns | 12 | 1.6 KB | 0.129 / 0.000 / 0.000 |
| libraries | Collection | Mapperly | 3 | 428.0 ns | 425.4 ns | 13.8 ns | 9.99 ns | 11 | 1.6 KB | 0.129 / 0.000 / 0.000 |
| libraries | Collection | Mapperly | 4 | 432.9 ns | 433.8 ns | 10.1 ns | 7.90 ns | 12 | 1.6 KB | 0.129 / 0.000 / 0.000 |
| libraries | Collection | Mapperly | 5 | 389.3 ns | 389.9 ns | 5.31 ns | 4.15 ns | 12 | 1.6 KB | 0.129 / 0.000 / 0.000 |
| libraries | Collection | Mapster | 1 | 326.0 ns | 306.7 ns | 23.2 ns | 68.0 ns | 99 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | Mapster | 2 | 290.6 ns | 289.0 ns | 16.2 ns | 12.7 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | Mapster | 3 | 306.4 ns | 308.1 ns | 7.73 ns | 5.12 ns | 10 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | Mapster | 4 | 307.5 ns | 306.5 ns | 13.2 ns | 10.3 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | Mapster | 5 | 256.0 ns | 256.2 ns | 3.47 ns | 2.51 ns | 11 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | MapsterGenerated | 1 | 279.4 ns | 267.8 ns | 10.6 ns | 29.9 ns | 92 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | MapsterGenerated | 2 | 253.6 ns | 254.5 ns | 5.87 ns | 4.58 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | MapsterGenerated | 3 | 248.0 ns | 248.6 ns | 3.43 ns | 2.68 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | MapsterGenerated | 4 | 264.0 ns | 264.4 ns | 3.21 ns | 2.50 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | MapsterGenerated | 5 | 240.8 ns | 240.5 ns | 8.85 ns | 6.91 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | ValueMapper | 1 | 295.3 ns | 278.0 ns | 16.0 ns | 46.8 ns | 98 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | ValueMapper | 2 | 262.9 ns | 259.9 ns | 11.3 ns | 8.84 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | ValueMapper | 3 | 278.9 ns | 280.5 ns | 7.71 ns | 6.02 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | ValueMapper | 4 | 276.7 ns | 277.2 ns | 14.2 ns | 11.1 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Collection | ValueMapper | 5 | 253.3 ns | 250.8 ns | 8.27 ns | 5.98 ns | 11 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| libraries | Concurrent | AutoMapper | 1 | 19.5 ns | 19.5 ns | 0.38 ns | 0.37 ns | 16 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | AutoMapper | 2 | 14.7 ns | 14.6 ns | 1.40 ns | 1.09 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | AutoMapper | 3 | 16.8 ns | 17.0 ns | 1.17 ns | 0.91 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | AutoMapper | 4 | 14.3 ns | 14.3 ns | 0.33 ns | 0.24 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | AutoMapper | 5 | 13.2 ns | 13.3 ns | 0.33 ns | 0.26 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Manual | 1 | 6.66 ns | 6.67 ns | 0.13 ns | 0.39 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Manual | 2 | 5.17 ns | 5.14 ns | 0.31 ns | 0.24 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Manual | 3 | 5.50 ns | 5.51 ns | 0.31 ns | 0.24 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Manual | 4 | 5.53 ns | 5.59 ns | 0.60 ns | 0.47 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Manual | 5 | 5.21 ns | 5.21 ns | 0.65 ns | 0.51 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Mapperly | 1 | 6.58 ns | 6.66 ns | 0.13 ns | 0.31 ns | 67 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Mapperly | 2 | 5.35 ns | 5.39 ns | 0.44 ns | 0.35 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Mapperly | 3 | 5.72 ns | 5.69 ns | 0.24 ns | 0.19 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Mapperly | 4 | 5.71 ns | 5.68 ns | 0.55 ns | 0.43 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Mapperly | 5 | 5.49 ns | 5.63 ns | 0.38 ns | 0.29 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Mapster | 1 | 6.73 ns | 6.83 ns | 0.17 ns | 0.49 ns | 92 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Mapster | 2 | 5.90 ns | 5.89 ns | 0.19 ns | 0.14 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Mapster | 3 | 5.39 ns | 5.36 ns | 0.30 ns | 0.24 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Mapster | 4 | 5.25 ns | 5.16 ns | 0.30 ns | 0.23 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | Mapster | 5 | 5.13 ns | 5.13 ns | 0.27 ns | 0.21 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | MapsterGenerated | 1 | 6.99 ns | 7.11 ns | 0.15 ns | 0.46 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | MapsterGenerated | 2 | 5.50 ns | 5.43 ns | 0.34 ns | 0.26 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | MapsterGenerated | 3 | 5.32 ns | 5.27 ns | 0.21 ns | 0.16 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | MapsterGenerated | 4 | 5.63 ns | 5.65 ns | 0.28 ns | 0.22 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | MapsterGenerated | 5 | 5.27 ns | 5.26 ns | 0.25 ns | 0.20 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | ValueMapper | 1 | 5.80 ns | 5.82 ns | 0.12 ns | 0.16 ns | 27 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | ValueMapper | 2 | 5.22 ns | 5.24 ns | 0.31 ns | 0.24 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | ValueMapper | 3 | 5.43 ns | 5.43 ns | 0.30 ns | 0.23 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | ValueMapper | 4 | 5.10 ns | 5.10 ns | 0.18 ns | 0.14 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Concurrent | ValueMapper | 5 | 5.35 ns | 5.31 ns | 0.25 ns | 0.20 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | ConcurrentNested | AutoMapper | 1 | 32.6 ns | 32.4 ns | 0.74 ns | 2.12 ns | 95 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | AutoMapper | 2 | 24.7 ns | 24.7 ns | 1.91 ns | 1.50 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | AutoMapper | 3 | 22.2 ns | 22.0 ns | 1.04 ns | 0.75 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | AutoMapper | 4 | 24.0 ns | 23.5 ns | 2.07 ns | 1.62 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | AutoMapper | 5 | 23.7 ns | 23.7 ns | 1.46 ns | 1.14 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Manual | 1 | 19.1 ns | 19.3 ns | 0.49 ns | 1.42 ns | 99 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Manual | 2 | 16.4 ns | 16.0 ns | 1.47 ns | 1.14 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Manual | 3 | 15.6 ns | 15.5 ns | 0.76 ns | 0.59 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Manual | 4 | 15.5 ns | 15.6 ns | 0.66 ns | 0.51 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Manual | 5 | 15.9 ns | 15.6 ns | 1.23 ns | 0.96 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Mapperly | 1 | 19.4 ns | 19.5 ns | 0.53 ns | 1.44 ns | 84 | 208 B | 0.017 / 0.001 / 0.000 |
| libraries | ConcurrentNested | Mapperly | 2 | 16.2 ns | 16.1 ns | 0.89 ns | 0.69 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Mapperly | 3 | 16.1 ns | 15.9 ns | 1.01 ns | 0.79 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Mapperly | 4 | 16.8 ns | 16.9 ns | 0.89 ns | 0.70 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Mapperly | 5 | 15.3 ns | 15.4 ns | 1.00 ns | 0.78 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Mapster | 1 | 22.0 ns | 22.6 ns | 0.70 ns | 2.08 ns | 100 | 208 B | 0.017 / 0.001 / 0.000 |
| libraries | ConcurrentNested | Mapster | 2 | 16.0 ns | 16.1 ns | 1.11 ns | 0.87 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Mapster | 3 | 16.1 ns | 16.1 ns | 1.07 ns | 0.83 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Mapster | 4 | 16.6 ns | 17.0 ns | 1.08 ns | 0.84 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | Mapster | 5 | 15.5 ns | 15.4 ns | 0.96 ns | 0.75 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | MapsterGenerated | 1 | 17.3 ns | 17.2 ns | 0.34 ns | 0.65 ns | 45 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | MapsterGenerated | 2 | 16.4 ns | 16.5 ns | 0.94 ns | 0.74 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | MapsterGenerated | 3 | 15.5 ns | 15.6 ns | 0.69 ns | 0.45 ns | 10 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | MapsterGenerated | 4 | 15.1 ns | 15.0 ns | 1.04 ns | 0.75 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | MapsterGenerated | 5 | 15.8 ns | 16.0 ns | 1.05 ns | 0.82 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | ValueMapper | 1 | 21.9 ns | 20.9 ns | 1.20 ns | 3.51 ns | 99 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | ValueMapper | 2 | 16.7 ns | 16.8 ns | 1.05 ns | 0.76 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | ValueMapper | 3 | 15.6 ns | 15.6 ns | 1.22 ns | 0.95 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | ValueMapper | 4 | 16.4 ns | 16.6 ns | 1.10 ns | 0.86 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | ConcurrentNested | ValueMapper | 5 | 15.0 ns | 15.2 ns | 0.80 ns | 0.62 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Conversion | AutoMapper | 1 | 100.5 ns | 96.6 ns | 5.73 ns | 16.9 ns | 100 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Conversion | AutoMapper | 2 | 85.4 ns | 84.0 ns | 3.27 ns | 2.55 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Conversion | AutoMapper | 3 | 87.8 ns | 87.4 ns | 1.65 ns | 1.19 ns | 11 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Conversion | AutoMapper | 4 | 90.4 ns | 90.2 ns | 1.17 ns | 0.85 ns | 11 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Conversion | AutoMapper | 5 | 82.8 ns | 82.6 ns | 1.72 ns | 1.34 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Conversion | Manual | 1 | 40.7 ns | 39.4 ns | 1.86 ns | 5.32 ns | 94 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Conversion | Manual | 2 | 39.7 ns | 39.4 ns | 1.31 ns | 0.95 ns | 11 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Conversion | Manual | 3 | 39.1 ns | 38.1 ns | 2.23 ns | 1.74 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Conversion | Manual | 4 | 36.5 ns | 36.4 ns | 0.25 ns | 0.20 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Conversion | Manual | 5 | 35.6 ns | 35.6 ns | 0.40 ns | 0.31 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Conversion | Mapperly | 1 | 33.3 ns | 32.3 ns | 1.29 ns | 3.56 ns | 89 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | Mapperly | 2 | 33.7 ns | 33.3 ns | 1.54 ns | 1.20 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | Mapperly | 3 | 29.4 ns | 29.3 ns | 0.53 ns | 0.35 ns | 10 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | Mapperly | 4 | 34.2 ns | 33.1 ns | 5.25 ns | 4.10 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | Mapperly | 5 | 31.7 ns | 31.6 ns | 1.06 ns | 0.83 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | Mapster | 1 | 37.2 ns | 35.9 ns | 1.50 ns | 4.21 ns | 91 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | Mapster | 2 | 32.9 ns | 32.6 ns | 1.38 ns | 1.08 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | Mapster | 3 | 31.4 ns | 31.5 ns | 0.42 ns | 0.33 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | Mapster | 4 | 32.8 ns | 32.8 ns | 0.26 ns | 0.20 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | Mapster | 5 | 36.4 ns | 35.9 ns | 1.89 ns | 1.37 ns | 11 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | MapsterGenerated | 1 | 31.9 ns | 30.8 ns | 1.17 ns | 3.22 ns | 88 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | MapsterGenerated | 2 | 31.0 ns | 31.0 ns | 0.17 ns | 0.11 ns | 10 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | MapsterGenerated | 3 | 28.8 ns | 28.8 ns | 0.26 ns | 0.21 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | MapsterGenerated | 4 | 30.8 ns | 31.0 ns | 1.64 ns | 1.28 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | MapsterGenerated | 5 | 29.7 ns | 29.7 ns | 0.49 ns | 0.32 ns | 10 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | ValueMapper | 1 | 34.9 ns | 33.8 ns | 1.54 ns | 4.29 ns | 90 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | ValueMapper | 2 | 34.1 ns | 33.2 ns | 2.04 ns | 1.60 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | ValueMapper | 3 | 33.3 ns | 33.6 ns | 1.57 ns | 1.14 ns | 11 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | ValueMapper | 4 | 30.9 ns | 30.6 ns | 1.36 ns | 1.06 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Conversion | ValueMapper | 5 | 32.5 ns | 32.4 ns | 0.83 ns | 0.60 ns | 11 | 184 B | 0.015 / 0.000 / 0.000 |
| libraries | Custom | AutoMapper | 1 | 63.3 ns | 59.6 ns | 3.11 ns | 9.06 ns | 98 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | AutoMapper | 2 | 59.2 ns | 59.0 ns | 0.92 ns | 0.72 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | AutoMapper | 3 | 64.0 ns | 63.9 ns | 3.04 ns | 2.37 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | AutoMapper | 4 | 55.3 ns | 55.3 ns | 1.31 ns | 1.02 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | AutoMapper | 5 | 55.5 ns | 55.4 ns | 0.34 ns | 0.27 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Manual | 1 | 9.97 ns | 9.67 ns | 0.41 ns | 1.19 ns | 95 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Manual | 2 | 10.3 ns | 10.3 ns | 0.17 ns | 0.13 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Manual | 3 | 10.2 ns | 10.2 ns | 0.29 ns | 0.22 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Manual | 4 | 10.3 ns | 10.3 ns | 0.36 ns | 0.28 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Manual | 5 | 10.2 ns | 10.1 ns | 0.44 ns | 0.32 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Mapperly | 1 | 11.2 ns | 10.9 ns | 0.52 ns | 1.51 ns | 99 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Mapperly | 2 | 10.3 ns | 10.3 ns | 0.13 ns | 0.09 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Mapperly | 3 | 10.0 ns | 9.86 ns | 0.54 ns | 0.42 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Mapperly | 4 | 10.2 ns | 10.2 ns | 0.11 ns | 0.08 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Mapperly | 5 | 10.4 ns | 10.3 ns | 0.32 ns | 0.25 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Mapster | 1 | 12.0 ns | 11.2 ns | 0.63 ns | 1.85 ns | 100 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Mapster | 2 | 11.7 ns | 11.6 ns | 0.62 ns | 0.45 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Mapster | 3 | 11.4 ns | 11.4 ns | 0.26 ns | 0.20 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Mapster | 4 | 11.3 ns | 11.3 ns | 0.15 ns | 0.11 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | Mapster | 5 | 12.2 ns | 12.3 ns | 1.19 ns | 0.93 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | MapsterGenerated | 1 | 9.09 ns | 8.95 ns | 0.25 ns | 0.64 ns | 79 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | MapsterGenerated | 2 | 10.4 ns | 10.4 ns | 0.10 ns | 0.08 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | MapsterGenerated | 3 | 9.43 ns | 9.39 ns | 0.24 ns | 0.16 ns | 10 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | MapsterGenerated | 4 | 9.71 ns | 9.67 ns | 0.26 ns | 0.20 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | MapsterGenerated | 5 | 10.1 ns | 10.1 ns | 0.17 ns | 0.12 ns | 10 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | ValueMapper | 1 | 10.8 ns | 10.3 ns | 0.50 ns | 1.46 ns | 99 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | ValueMapper | 2 | 10.5 ns | 10.4 ns | 0.59 ns | 0.46 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | ValueMapper | 3 | 11.4 ns | 11.3 ns | 0.81 ns | 0.63 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | ValueMapper | 4 | 9.77 ns | 9.67 ns | 0.40 ns | 0.32 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | ValueMapper | 5 | 9.61 ns | 9.40 ns | 0.60 ns | 0.47 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | ValueMapper_IgnoredSet | 1 | 53.9 ns | 54.1 ns | 1.03 ns | 0.86 ns | 13 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | ValueMapper_IgnoredSet | 2 | 65.1 ns | 65.2 ns | 0.67 ns | 0.48 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | ValueMapper_IgnoredSet | 3 | 61.7 ns | 61.5 ns | 1.75 ns | 1.16 ns | 10 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | ValueMapper_IgnoredSet | 4 | 77.9 ns | 78.0 ns | 2.53 ns | 1.97 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Custom | ValueMapper_IgnoredSet | 5 | 59.7 ns | 59.7 ns | 0.92 ns | 0.72 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| libraries | Deep | AutoMapper | 1 | 112.8 ns | 106.5 ns | 5.39 ns | 15.9 ns | 100 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | AutoMapper | 2 | 102.6 ns | 102.6 ns | 1.32 ns | 0.96 ns | 11 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | AutoMapper | 3 | 110.0 ns | 110.2 ns | 2.60 ns | 2.03 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | AutoMapper | 4 | 113.7 ns | 113.3 ns | 4.00 ns | 3.12 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | AutoMapper | 5 | 103.8 ns | 103.5 ns | 1.83 ns | 1.43 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Manual | 1 | 61.5 ns | 59.3 ns | 2.45 ns | 7.21 ns | 100 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Manual | 2 | 59.4 ns | 60.3 ns | 3.55 ns | 2.57 ns | 11 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Manual | 3 | 71.5 ns | 70.2 ns | 6.84 ns | 5.34 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Manual | 4 | 62.7 ns | 62.4 ns | 1.64 ns | 1.28 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Manual | 5 | 60.8 ns | 61.5 ns | 2.95 ns | 2.30 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Mapperly | 1 | 60.2 ns | 58.1 ns | 2.16 ns | 6.36 ns | 100 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Mapperly | 2 | 56.1 ns | 55.7 ns | 2.29 ns | 1.79 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Mapperly | 3 | 60.6 ns | 61.2 ns | 3.99 ns | 3.12 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Mapperly | 4 | 67.1 ns | 63.2 ns | 12.0 ns | 9.40 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Mapperly | 5 | 54.6 ns | 54.1 ns | 2.04 ns | 1.59 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Mapster | 1 | 53.6 ns | 53.7 ns | 1.11 ns | 1.14 ns | 17 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Mapster | 2 | 54.0 ns | 54.2 ns | 0.94 ns | 0.73 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Mapster | 3 | 55.9 ns | 55.2 ns | 2.31 ns | 1.80 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Mapster | 4 | 92.5 ns | 91.8 ns | 4.25 ns | 3.32 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | Mapster | 5 | 63.0 ns | 63.7 ns | 3.70 ns | 2.89 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | MapsterGenerated | 1 | 59.6 ns | 56.4 ns | 2.41 ns | 6.96 ns | 96 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | MapsterGenerated | 2 | 57.7 ns | 57.7 ns | 0.46 ns | 0.33 ns | 11 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | MapsterGenerated | 3 | 59.5 ns | 59.4 ns | 0.89 ns | 0.59 ns | 10 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | MapsterGenerated | 4 | 58.7 ns | 58.9 ns | 1.06 ns | 0.76 ns | 11 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | MapsterGenerated | 5 | 54.8 ns | 54.7 ns | 0.73 ns | 0.53 ns | 11 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | ValueMapper | 1 | 56.9 ns | 55.6 ns | 1.65 ns | 4.64 ns | 91 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | ValueMapper | 2 | 57.1 ns | 57.0 ns | 2.33 ns | 1.68 ns | 11 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | ValueMapper | 3 | 60.6 ns | 60.3 ns | 1.02 ns | 0.74 ns | 11 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | ValueMapper | 4 | 59.3 ns | 59.2 ns | 0.87 ns | 0.57 ns | 10 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Deep | ValueMapper | 5 | 56.0 ns | 56.3 ns | 1.41 ns | 0.93 ns | 10 | 480 B | 0.038 / 0.000 / 0.000 |
| libraries | Dictionary | AutoMapper | 1 | 3.36 µs | 3.30 µs | 72.0 ns | 199.6 ns | 89 | 9.2 KB | 0.751 / 0.015 / 0.000 |
| libraries | Dictionary | AutoMapper | 2 | 3.43 µs | 3.42 µs | 53.4 ns | 41.7 ns | 12 | 9.2 KB | 0.750 / 0.014 / 0.000 |
| libraries | Dictionary | AutoMapper | 3 | 3.44 µs | 3.44 µs | 30.3 ns | 20.0 ns | 10 | 9.2 KB | 0.746 / 0.015 / 0.000 |
| libraries | Dictionary | AutoMapper | 4 | 3.42 µs | 3.41 µs | 57.1 ns | 41.3 ns | 11 | 9.2 KB | 0.744 / 0.014 / 0.000 |
| libraries | Dictionary | AutoMapper | 5 | 3.50 µs | 3.49 µs | 103.3 ns | 80.6 ns | 12 | 9.2 KB | 0.751 / 0.014 / 0.000 |
| libraries | Dictionary | Manual | 1 | 779.8 ns | 723.0 ns | 37.5 ns | 108.1 ns | 96 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| libraries | Dictionary | Manual | 2 | 794.4 ns | 794.3 ns | 7.52 ns | 5.87 ns | 12 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| libraries | Dictionary | Manual | 3 | 715.5 ns | 711.5 ns | 21.5 ns | 15.5 ns | 11 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| libraries | Dictionary | Manual | 4 | 695.7 ns | 694.4 ns | 9.16 ns | 7.15 ns | 12 | 3.7 KB | 0.299 / 0.000 / 0.000 |
| libraries | Dictionary | Manual | 5 | 722.7 ns | 729.3 ns | 28.8 ns | 22.5 ns | 12 | 3.7 KB | 0.299 / 0.000 / 0.000 |
| libraries | Dictionary | Mapperly | 1 | 768.5 ns | 719.6 ns | 34.9 ns | 100.2 ns | 95 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| libraries | Dictionary | Mapperly | 2 | 704.3 ns | 705.1 ns | 6.35 ns | 4.96 ns | 12 | 3.7 KB | 0.300 / 0.000 / 0.000 |
| libraries | Dictionary | Mapperly | 3 | 696.8 ns | 697.0 ns | 7.50 ns | 5.42 ns | 11 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| libraries | Dictionary | Mapperly | 4 | 746.4 ns | 740.8 ns | 34.3 ns | 26.8 ns | 12 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| libraries | Dictionary | Mapperly | 5 | 840.1 ns | 838.6 ns | 60.6 ns | 47.3 ns | 12 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| libraries | Dictionary | Mapster | 1 | 2.38 µs | 2.31 µs | 71.3 ns | 204.7 ns | 95 | 6.6 KB | 0.534 / 0.008 / 0.000 |
| libraries | Dictionary | Mapster | 2 | 2.24 µs | 2.23 µs | 48.3 ns | 37.7 ns | 12 | 6.6 KB | 0.529 / 0.009 / 0.000 |
| libraries | Dictionary | Mapster | 3 | 2.35 µs | 2.35 µs | 21.6 ns | 16.8 ns | 12 | 6.6 KB | 0.528 / 0.010 / 0.000 |
| libraries | Dictionary | Mapster | 4 | 2.25 µs | 2.26 µs | 74.0 ns | 57.8 ns | 12 | 6.6 KB | 0.530 / 0.000 / 0.000 |
| libraries | Dictionary | Mapster | 5 | 2.20 µs | 2.19 µs | 72.2 ns | 56.4 ns | 12 | 6.6 KB | 0.530 / 0.009 / 0.000 |
| libraries | Dictionary | MapsterGenerated | 1 | 1.62 µs | 1.54 µs | 79.4 ns | 229.0 ns | 96 | 6.6 KB | 0.534 / 0.010 / 0.000 |
| libraries | Dictionary | MapsterGenerated | 2 | 1.40 µs | 1.40 µs | 10.6 ns | 7.01 ns | 10 | 6.6 KB | 0.531 / 0.006 / 0.000 |
| libraries | Dictionary | MapsterGenerated | 3 | 1.58 µs | 1.58 µs | 32.8 ns | 25.6 ns | 12 | 6.6 KB | 0.529 / 0.006 / 0.000 |
| libraries | Dictionary | MapsterGenerated | 4 | 1.46 µs | 1.45 µs | 28.3 ns | 22.1 ns | 12 | 6.6 KB | 0.531 / 0.006 / 0.000 |
| libraries | Dictionary | MapsterGenerated | 5 | 1.54 µs | 1.54 µs | 24.5 ns | 19.2 ns | 12 | 6.6 KB | 0.535 / 0.006 / 0.000 |
| libraries | Dictionary | ValueMapper | 1 | 808.7 ns | 765.4 ns | 39.9 ns | 116.4 ns | 98 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| libraries | Dictionary | ValueMapper | 2 | 900.0 ns | 905.1 ns | 62.7 ns | 49.0 ns | 12 | 3.7 KB | 0.297 / 0.000 / 0.000 |
| libraries | Dictionary | ValueMapper | 3 | 812.8 ns | 801.9 ns | 37.0 ns | 28.9 ns | 12 | 3.7 KB | 0.299 / 0.000 / 0.000 |
| libraries | Dictionary | ValueMapper | 4 | 764.1 ns | 759.5 ns | 19.8 ns | 15.4 ns | 12 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| libraries | Dictionary | ValueMapper | 5 | 744.6 ns | 738.7 ns | 17.7 ns | 13.8 ns | 12 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| libraries | Flat | AutoMapper | 1 | 62.2 ns | 62.0 ns | 1.03 ns | 0.92 ns | 14 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | AutoMapper | 2 | 60.7 ns | 60.2 ns | 1.78 ns | 1.39 ns | 12 | 72 B | 0.005 / 0.000 / 0.000 |
| libraries | Flat | AutoMapper | 3 | 62.4 ns | 62.1 ns | 2.35 ns | 1.83 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | AutoMapper | 4 | 56.7 ns | 56.6 ns | 1.11 ns | 0.86 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | AutoMapper | 5 | 55.2 ns | 55.1 ns | 0.75 ns | 0.59 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Manual | 1 | 9.72 ns | 9.39 ns | 0.36 ns | 1.04 ns | 94 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Manual | 2 | 9.73 ns | 9.71 ns | 0.20 ns | 0.15 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Manual | 3 | 10.1 ns | 10.1 ns | 0.12 ns | 0.08 ns | 10 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Manual | 4 | 9.89 ns | 9.83 ns | 0.26 ns | 0.18 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Manual | 5 | 10.7 ns | 10.7 ns | 0.26 ns | 0.19 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Mapperly | 1 | 10.4 ns | 10.5 ns | 0.27 ns | 0.58 ns | 58 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Mapperly | 2 | 10.4 ns | 10.4 ns | 0.11 ns | 0.09 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Mapperly | 3 | 10.7 ns | 10.7 ns | 0.15 ns | 0.11 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Mapperly | 4 | 10.7 ns | 10.6 ns | 0.85 ns | 0.67 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Mapperly | 5 | 10.3 ns | 10.2 ns | 0.72 ns | 0.56 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Mapster | 1 | 11.7 ns | 11.7 ns | 0.29 ns | 0.43 ns | 30 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Mapster | 2 | 10.6 ns | 10.5 ns | 0.31 ns | 0.24 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Mapster | 3 | 10.5 ns | 10.5 ns | 0.14 ns | 0.09 ns | 10 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Mapster | 4 | 10.4 ns | 10.4 ns | 0.25 ns | 0.16 ns | 10 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | Mapster | 5 | 10.9 ns | 10.9 ns | 0.39 ns | 0.30 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | MapsterGenerated | 1 | 10.7 ns | 10.6 ns | 0.26 ns | 0.43 ns | 35 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | MapsterGenerated | 2 | 10.7 ns | 10.7 ns | 0.24 ns | 0.16 ns | 10 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | MapsterGenerated | 3 | 11.2 ns | 11.1 ns | 0.62 ns | 0.48 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | MapsterGenerated | 4 | 10.3 ns | 10.3 ns | 0.19 ns | 0.14 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | MapsterGenerated | 5 | 10.7 ns | 10.8 ns | 0.30 ns | 0.23 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | ValueMapper | 1 | 10.2 ns | 9.98 ns | 0.36 ns | 1.02 ns | 92 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | ValueMapper | 2 | 8.64 ns | 8.62 ns | 0.19 ns | 0.13 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | ValueMapper | 3 | 9.07 ns | 9.14 ns | 0.32 ns | 0.25 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | ValueMapper | 4 | 9.06 ns | 9.10 ns | 0.29 ns | 0.22 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Flat | ValueMapper | 5 | 9.10 ns | 9.10 ns | 0.12 ns | 0.09 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Graph10 | AutoMapper | 1 | 2.19 µs | 2.19 µs | 27.8 ns | 26.0 ns | 15 | 10.8 KB | 0.877 / 0.023 / 0.000 |
| libraries | Graph10 | AutoMapper | 2 | 2.25 µs | 2.23 µs | 128.6 ns | 100.4 ns | 12 | 10.8 KB | 0.870 / 0.018 / 0.000 |
| libraries | Graph10 | AutoMapper | 3 | 2.36 µs | 2.36 µs | 100.6 ns | 78.5 ns | 12 | 10.8 KB | 0.876 / 0.019 / 0.000 |
| libraries | Graph10 | AutoMapper | 4 | 2.33 µs | 2.34 µs | 66.8 ns | 52.1 ns | 12 | 10.8 KB | 0.874 / 0.025 / 0.000 |
| libraries | Graph10 | AutoMapper | 5 | 2.12 µs | 2.11 µs | 29.7 ns | 21.5 ns | 11 | 10.8 KB | 0.877 / 0.025 / 0.000 |
| libraries | Graph10 | Manual | 1 | 1.41 µs | 1.41 µs | 28.1 ns | 59.3 ns | 54 | 8.7 KB | 0.710 / 0.019 / 0.000 |
| libraries | Graph10 | Manual | 2 | 1.42 µs | 1.41 µs | 51.4 ns | 40.1 ns | 12 | 8.7 KB | 0.706 / 0.017 / 0.000 |
| libraries | Graph10 | Manual | 3 | 1.69 µs | 1.67 µs | 117.6 ns | 91.8 ns | 12 | 8.7 KB | 0.709 / 0.014 / 0.000 |
| libraries | Graph10 | Manual | 4 | 1.30 µs | 1.29 µs | 23.0 ns | 18.0 ns | 12 | 8.7 KB | 0.707 / 0.016 / 0.000 |
| libraries | Graph10 | Manual | 5 | 1.41 µs | 1.40 µs | 41.5 ns | 30.0 ns | 11 | 8.7 KB | 0.710 / 0.017 / 0.000 |
| libraries | Graph10 | Mapperly | 1 | 1.53 µs | 1.52 µs | 17.6 ns | 16.5 ns | 15 | 9.1 KB | 0.744 / 0.019 / 0.000 |
| libraries | Graph10 | Mapperly | 2 | 1.60 µs | 1.60 µs | 49.5 ns | 38.7 ns | 12 | 9.1 KB | 0.745 / 0.020 / 0.000 |
| libraries | Graph10 | Mapperly | 3 | 1.44 µs | 1.44 µs | 13.8 ns | 9.10 ns | 10 | 9.1 KB | 0.741 / 0.019 / 0.000 |
| libraries | Graph10 | Mapperly | 4 | 1.50 µs | 1.48 µs | 72.3 ns | 56.4 ns | 12 | 9.1 KB | 0.742 / 0.017 / 0.000 |
| libraries | Graph10 | Mapperly | 5 | 1.50 µs | 1.49 µs | 42.2 ns | 30.5 ns | 11 | 9.1 KB | 0.740 / 0.019 / 0.000 |
| libraries | Graph10 | Mapster | 1 | 1.43 µs | 1.41 µs | 26.6 ns | 45.1 ns | 37 | 8.7 KB | 0.710 / 0.019 / 0.000 |
| libraries | Graph10 | Mapster | 2 | 1.64 µs | 1.64 µs | 44.4 ns | 34.7 ns | 12 | 8.7 KB | 0.709 / 0.019 / 0.000 |
| libraries | Graph10 | Mapster | 3 | 1.50 µs | 1.47 µs | 84.3 ns | 65.8 ns | 12 | 8.7 KB | 0.705 / 0.018 / 0.000 |
| libraries | Graph10 | Mapster | 4 | 1.39 µs | 1.40 µs | 23.5 ns | 17.0 ns | 11 | 8.7 KB | 0.706 / 0.017 / 0.000 |
| libraries | Graph10 | Mapster | 5 | 1.40 µs | 1.40 µs | 45.4 ns | 35.5 ns | 12 | 8.7 KB | 0.709 / 0.016 / 0.000 |
| libraries | Graph10 | MapsterGenerated | 1 | 1.28 µs | 1.25 µs | 25.6 ns | 58.9 ns | 63 | 8.7 KB | 0.710 / 0.019 / 0.000 |
| libraries | Graph10 | MapsterGenerated | 2 | 1.30 µs | 1.30 µs | 19.5 ns | 14.1 ns | 11 | 8.7 KB | 0.709 / 0.015 / 0.000 |
| libraries | Graph10 | MapsterGenerated | 3 | 1.36 µs | 1.35 µs | 18.6 ns | 13.4 ns | 11 | 8.7 KB | 0.708 / 0.017 / 0.000 |
| libraries | Graph10 | MapsterGenerated | 4 | 1.31 µs | 1.29 µs | 53.1 ns | 41.5 ns | 12 | 8.7 KB | 0.705 / 0.018 / 0.000 |
| libraries | Graph10 | MapsterGenerated | 5 | 1.24 µs | 1.23 µs | 47.8 ns | 37.4 ns | 12 | 8.7 KB | 0.708 / 0.019 / 0.000 |
| libraries | Graph10 | ValueMapper | 1 | 10.2 µs | 10.1 µs | 142.3 ns | 133.1 ns | 15 | 8.7 KB | 0.702 / 0.015 / 0.000 |
| libraries | Graph10 | ValueMapper | 2 | 9.98 µs | 10.1 µs | 257.6 ns | 201.1 ns | 12 | 8.7 KB | 0.697 / 0.000 / 0.000 |
| libraries | Graph10 | ValueMapper | 3 | 14.4 µs | 14.2 µs | 2.36 µs | 1.84 µs | 12 | 8.7 KB | 0.700 / 0.000 / 0.000 |
| libraries | Graph10 | ValueMapper | 4 | 9.70 µs | 9.62 µs | 274.3 ns | 214.2 ns | 12 | 8.7 KB | 0.700 / 0.000 / 0.000 |
| libraries | Graph10 | ValueMapper | 5 | 9.69 µs | 9.67 µs | 120.0 ns | 93.7 ns | 12 | 8.7 KB | 0.710 / 0.000 / 0.000 |
| libraries | Graph100 | AutoMapper | 1 | 22.0 µs | 22.0 µs | 422.5 ns | 395.2 ns | 15 | 106.1 KB | 8.606 / 1.587 / 0.000 |
| libraries | Graph100 | AutoMapper | 2 | 20.3 µs | 20.5 µs | 1.16 µs | 908.7 ns | 12 | 106.1 KB | 8.595 / 1.583 / 0.000 |
| libraries | Graph100 | AutoMapper | 3 | 19.6 µs | 19.4 µs | 670.9 ns | 523.8 ns | 12 | 106.1 KB | 8.639 / 1.578 / 0.000 |
| libraries | Graph100 | AutoMapper | 4 | 21.5 µs | 21.7 µs | 702.6 ns | 548.5 ns | 12 | 106.1 KB | 8.628 / 1.605 / 0.000 |
| libraries | Graph100 | AutoMapper | 5 | 20.5 µs | 20.5 µs | 246.3 ns | 162.9 ns | 10 | 106.1 KB | 8.597 / 1.547 / 0.000 |
| libraries | Graph100 | Manual | 1 | 13.5 µs | 13.5 µs | 210.5 ns | 186.6 ns | 14 | 86.0 KB | 7.019 / 1.358 / 0.000 |
| libraries | Graph100 | Manual | 2 | 13.1 µs | 13.0 µs | 451.8 ns | 352.7 ns | 12 | 86.0 KB | 7.012 / 1.325 / 0.000 |
| libraries | Graph100 | Manual | 3 | 13.7 µs | 13.8 µs | 199.7 ns | 144.4 ns | 11 | 86.0 KB | 7.021 / 1.313 / 0.000 |
| libraries | Graph100 | Manual | 4 | 13.4 µs | 13.4 µs | 197.7 ns | 154.4 ns | 12 | 86.0 KB | 7.022 / 1.350 / 0.000 |
| libraries | Graph100 | Manual | 5 | 14.1 µs | 14.0 µs | 404.7 ns | 267.7 ns | 10 | 86.0 KB | 7.021 / 1.313 / 0.000 |
| libraries | Graph100 | Mapperly | 1 | 15.4 µs | 15.4 µs | 245.7 ns | 205.2 ns | 13 | 90.0 KB | 7.324 / 1.282 / 0.000 |
| libraries | Graph100 | Mapperly | 2 | 16.8 µs | 16.8 µs | 443.3 ns | 346.1 ns | 12 | 90.0 KB | 7.325 / 1.277 / 0.000 |
| libraries | Graph100 | Mapperly | 3 | 16.1 µs | 16.1 µs | 318.5 ns | 248.7 ns | 12 | 90.0 KB | 7.279 / 1.260 / 0.000 |
| libraries | Graph100 | Mapperly | 4 | 15.8 µs | 15.8 µs | 260.1 ns | 203.1 ns | 12 | 90.0 KB | 7.283 / 1.258 / 0.000 |
| libraries | Graph100 | Mapperly | 5 | 19.2 µs | 19.3 µs | 929.6 ns | 725.7 ns | 12 | 90.0 KB | 7.318 / 1.253 / 0.000 |
| libraries | Graph100 | Mapster | 1 | 15.0 µs | 14.9 µs | 299.5 ns | 676.1 ns | 61 | 86.0 KB | 7.019 / 1.343 / 0.000 |
| libraries | Graph100 | Mapster | 2 | 16.4 µs | 16.0 µs | 1.22 µs | 956.1 ns | 12 | 86.0 KB | 6.986 / 1.310 / 0.000 |
| libraries | Graph100 | Mapster | 3 | 16.7 µs | 16.6 µs | 338.7 ns | 244.9 ns | 11 | 86.0 KB | 6.970 / 1.288 / 0.000 |
| libraries | Graph100 | Mapster | 4 | 16.7 µs | 16.3 µs | 1.61 µs | 1.26 µs | 12 | 86.0 KB | 6.987 / 1.334 / 0.000 |
| libraries | Graph100 | Mapster | 5 | 16.2 µs | 16.4 µs | 956.3 ns | 746.6 ns | 12 | 86.0 KB | 6.985 / 1.348 / 0.000 |
| libraries | Graph100 | MapsterGenerated | 1 | 13.6 µs | 13.4 µs | 283.5 ns | 831.3 ns | 99 | 86.0 KB | 7.019 / 1.358 / 0.000 |
| libraries | Graph100 | MapsterGenerated | 2 | 12.8 µs | 12.8 µs | 184.3 ns | 133.2 ns | 11 | 86.0 KB | 7.011 / 1.359 / 0.000 |
| libraries | Graph100 | MapsterGenerated | 3 | 13.5 µs | 13.5 µs | 398.7 ns | 311.3 ns | 12 | 86.0 KB | 6.984 / 1.350 / 0.000 |
| libraries | Graph100 | MapsterGenerated | 4 | 13.5 µs | 13.5 µs | 557.5 ns | 403.1 ns | 11 | 86.0 KB | 6.984 / 1.335 / 0.000 |
| libraries | Graph100 | MapsterGenerated | 5 | 16.0 µs | 16.0 µs | 1.08 µs | 844.8 ns | 12 | 86.0 KB | 6.977 / 1.308 / 0.000 |
| libraries | Graph100 | ValueMapper | 1 | 111.9 µs | 111.3 µs | 2.22 µs | 2.55 µs | 20 | 86.0 KB | 6.836 / 1.221 / 0.000 |
| libraries | Graph100 | ValueMapper | 2 | 100.2 µs | 100.3 µs | 983.5 ns | 767.8 ns | 12 | 86.0 KB | 6.899 / 1.218 / 0.000 |
| libraries | Graph100 | ValueMapper | 3 | 100.6 µs | 100.8 µs | 1.26 µs | 982.7 ns | 12 | 86.0 KB | 6.849 / 1.284 / 0.000 |
| libraries | Graph100 | ValueMapper | 4 | 106.2 µs | 105.9 µs | 1.50 µs | 1.17 µs | 12 | 86.0 KB | 6.602 / 0.880 / 0.000 |
| libraries | Graph100 | ValueMapper | 5 | 106.4 µs | 106.5 µs | 1.26 µs | 912.6 ns | 11 | 86.0 KB | 6.843 / 0.912 / 0.000 |
| libraries | Graph1000 | AutoMapper | 1 | 264.1 µs | 251.3 µs | 10.8 µs | 31.2 µs | 96 | 1.03 MB | 85.938 / 33.691 / 0.000 |
| libraries | Graph1000 | AutoMapper | 2 | 235.7 µs | 236.4 µs | 7.26 µs | 5.67 µs | 12 | 1.03 MB | 85.129 / 33.405 / 0.000 |
| libraries | Graph1000 | AutoMapper | 3 | 247.5 µs | 247.5 µs | 2.76 µs | 2.16 µs | 12 | 1.03 MB | 85.805 / 33.898 / 0.000 |
| libraries | Graph1000 | AutoMapper | 4 | 230.7 µs | 231.4 µs | 4.95 µs | 3.58 µs | 11 | 1.03 MB | 85.317 / 33.730 / 0.000 |
| libraries | Graph1000 | AutoMapper | 5 | 237.9 µs | 237.9 µs | 4.34 µs | 3.39 µs | 12 | 1.03 MB | 85.938 / 33.482 / 0.000 |
| libraries | Graph1000 | Manual | 1 | 172.3 µs | 167.6 µs | 5.50 µs | 15.3 µs | 90 | 859.5 KB | 70.068 / 31.006 / 0.000 |
| libraries | Graph1000 | Manual | 2 | 154.8 µs | 154.7 µs | 2.94 µs | 2.12 µs | 11 | 859.5 KB | 69.926 / 30.322 / 0.000 |
| libraries | Graph1000 | Manual | 3 | 162.1 µs | 161.2 µs | 5.25 µs | 4.10 µs | 12 | 859.5 KB | 69.814 / 30.585 / 0.000 |
| libraries | Graph1000 | Manual | 4 | 164.1 µs | 161.5 µs | 13.8 µs | 10.8 µs | 12 | 859.5 KB | 69.515 / 29.974 / 0.000 |
| libraries | Graph1000 | Manual | 5 | 164.3 µs | 160.2 µs | 13.9 µs | 9.18 µs | 10 | 859.5 KB | 70.030 / 30.873 / 0.000 |
| libraries | Graph1000 | Mapperly | 1 | 193.1 µs | 193.3 µs | 3.71 µs | 3.97 µs | 18 | 898.6 KB | 73.242 / 26.855 / 0.000 |
| libraries | Graph1000 | Mapperly | 2 | 202.2 µs | 203.7 µs | 15.9 µs | 12.4 µs | 12 | 898.6 KB | 72.656 / 26.562 / 0.000 |
| libraries | Graph1000 | Mapperly | 3 | 177.0 µs | 177.1 µs | 1.59 µs | 1.15 µs | 11 | 898.6 KB | 73.276 / 26.580 / 0.000 |
| libraries | Graph1000 | Mapperly | 4 | 194.1 µs | 193.6 µs | 3.73 µs | 2.91 µs | 12 | 898.6 KB | 71.429 / 26.786 / 0.000 |
| libraries | Graph1000 | Mapperly | 5 | 190.3 µs | 189.5 µs | 4.29 µs | 3.10 µs | 11 | 898.6 KB | 72.674 / 26.890 / 0.000 |
| libraries | Graph1000 | Mapster | 1 | 192.7 µs | 180.3 µs | 10.6 µs | 31.3 µs | 100 | 859.5 KB | 70.068 / 31.006 / 0.000 |
| libraries | Graph1000 | Mapster | 2 | 164.6 µs | 164.7 µs | 1.43 µs | 1.03 µs | 11 | 859.5 KB | 69.737 / 30.263 / 0.000 |
| libraries | Graph1000 | Mapster | 3 | 173.5 µs | 173.6 µs | 3.42 µs | 2.67 µs | 12 | 859.5 KB | 69.767 / 30.523 / 0.000 |
| libraries | Graph1000 | Mapster | 4 | 164.9 µs | 164.7 µs | 2.57 µs | 2.01 µs | 12 | 859.5 KB | 69.737 / 30.263 / 0.000 |
| libraries | Graph1000 | Mapster | 5 | 167.2 µs | 167.0 µs | 1.98 µs | 1.55 µs | 12 | 859.5 KB | 69.737 / 30.263 / 0.000 |
| libraries | Graph1000 | MapsterGenerated | 1 | 185.7 µs | 182.4 µs | 8.93 µs | 25.9 µs | 97 | 859.5 KB | 70.068 / 31.006 / 0.000 |
| libraries | Graph1000 | MapsterGenerated | 2 | 166.0 µs | 166.3 µs | 1.52 µs | 1.10 µs | 11 | 859.5 KB | 70.122 / 30.488 / 0.000 |
| libraries | Graph1000 | MapsterGenerated | 3 | 161.7 µs | 165.1 µs | 9.03 µs | 7.05 µs | 12 | 859.5 KB | 69.926 / 30.322 / 0.000 |
| libraries | Graph1000 | MapsterGenerated | 4 | 154.1 µs | 154.2 µs | 724.8 ns | 479.4 ns | 10 | 859.5 KB | 69.926 / 30.322 / 0.000 |
| libraries | Graph1000 | MapsterGenerated | 5 | 156.0 µs | 156.7 µs | 2.06 µs | 1.61 µs | 12 | 859.5 KB | 69.853 / 30.025 / 0.000 |
| libraries | Graph1000 | ValueMapper | 1 | 2.16 ms | 2.03 ms | 98.9 µs | 285.5 µs | 96 | 1.99 MB | 285.156 / 285.156 / 285.156 |
| libraries | Graph1000 | ValueMapper | 2 | 2.20 ms | 2.17 ms | 155.2 µs | 121.1 µs | 12 | 1.99 MB | 298.611 / 277.778 / 208.333 |
| libraries | Graph1000 | ValueMapper | 3 | 2.40 ms | 2.51 ms | 509.5 µs | 397.8 µs | 12 | 1.99 MB | 250.000 / 218.750 / 187.500 |
| libraries | Graph1000 | ValueMapper | 4 | 2.08 ms | 2.09 ms | 317.3 µs | 247.7 µs | 12 | 1.99 MB | 270.833 / 229.167 / 187.500 |
| libraries | Graph1000 | ValueMapper | 5 | 2.00 ms | 1.98 ms | 301.7 µs | 218.2 µs | 11 | 1.99 MB | 250.000 / 218.750 / 187.500 |
| libraries | Nested | AutoMapper | 1 | 93.3 ns | 92.0 ns | 1.83 ns | 4.77 ns | 79 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | AutoMapper | 2 | 103.2 ns | 101.5 ns | 11.0 ns | 7.95 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | AutoMapper | 3 | 91.4 ns | 89.8 ns | 4.90 ns | 3.83 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Nested | AutoMapper | 4 | 98.4 ns | 99.1 ns | 2.09 ns | 1.63 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Nested | AutoMapper | 5 | 84.8 ns | 85.0 ns | 0.93 ns | 0.73 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Nested | Manual | 1 | 34.4 ns | 33.7 ns | 1.17 ns | 3.27 ns | 91 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | Manual | 2 | 33.7 ns | 33.6 ns | 0.67 ns | 0.49 ns | 11 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Nested | Manual | 3 | 31.9 ns | 32.0 ns | 0.43 ns | 0.34 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | Manual | 4 | 33.1 ns | 32.9 ns | 1.36 ns | 1.06 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | Manual | 5 | 37.6 ns | 37.3 ns | 2.57 ns | 1.86 ns | 11 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Nested | Mapperly | 1 | 37.4 ns | 37.2 ns | 0.57 ns | 0.53 ns | 15 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | Mapperly | 2 | 41.3 ns | 41.5 ns | 3.42 ns | 2.67 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Nested | Mapperly | 3 | 33.3 ns | 33.3 ns | 0.40 ns | 0.26 ns | 10 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | Mapperly | 4 | 34.1 ns | 34.0 ns | 0.35 ns | 0.28 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | Mapperly | 5 | 39.6 ns | 38.3 ns | 5.63 ns | 4.40 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | Mapster | 1 | 35.9 ns | 35.3 ns | 0.76 ns | 1.51 ns | 48 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | Mapster | 2 | 38.3 ns | 38.3 ns | 2.65 ns | 2.07 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Nested | Mapster | 3 | 34.7 ns | 34.7 ns | 0.52 ns | 0.41 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | Mapster | 4 | 33.1 ns | 33.2 ns | 0.37 ns | 0.27 ns | 11 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Nested | Mapster | 5 | 35.3 ns | 35.2 ns | 0.76 ns | 0.59 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | MapsterGenerated | 1 | 33.4 ns | 33.2 ns | 0.63 ns | 0.84 ns | 25 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | MapsterGenerated | 2 | 38.1 ns | 37.5 ns | 3.02 ns | 2.36 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | MapsterGenerated | 3 | 35.3 ns | 35.4 ns | 1.73 ns | 1.35 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | MapsterGenerated | 4 | 30.5 ns | 30.5 ns | 0.28 ns | 0.20 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | MapsterGenerated | 5 | 35.2 ns | 35.4 ns | 1.32 ns | 0.95 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | ValueMapper | 1 | 33.6 ns | 33.6 ns | 0.67 ns | 0.83 ns | 22 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | ValueMapper | 2 | 33.8 ns | 33.7 ns | 0.68 ns | 0.53 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Nested | ValueMapper | 3 | 46.3 ns | 47.1 ns | 4.48 ns | 3.50 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| libraries | Nested | ValueMapper | 4 | 41.1 ns | 41.7 ns | 3.91 ns | 3.05 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Nested | ValueMapper | 5 | 35.6 ns | 35.1 ns | 2.82 ns | 2.20 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| libraries | Nullable | AutoMapper | 1 | 71.5 ns | 69.1 ns | 3.34 ns | 9.69 ns | 97 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | AutoMapper | 2 | 52.2 ns | 52.3 ns | 0.64 ns | 0.50 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | AutoMapper | 3 | 52.1 ns | 52.2 ns | 0.67 ns | 0.52 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | AutoMapper | 4 | 57.6 ns | 57.4 ns | 1.31 ns | 1.02 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | AutoMapper | 5 | 52.1 ns | 52.1 ns | 1.20 ns | 0.87 ns | 11 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Manual | 1 | 8.91 ns | 7.93 ns | 1.14 ns | 3.37 ns | 100 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Manual | 2 | 5.87 ns | 5.83 ns | 0.15 ns | 0.12 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Manual | 3 | 6.02 ns | 6.02 ns | 0.08 ns | 0.06 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Manual | 4 | 5.85 ns | 5.85 ns | 0.13 ns | 0.10 ns | 11 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Manual | 5 | 7.16 ns | 6.63 ns | 1.25 ns | 0.97 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Mapperly | 1 | 10.7 ns | 11.5 ns | 0.98 ns | 2.90 ns | 100 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Mapperly | 2 | 5.82 ns | 5.82 ns | 0.21 ns | 0.16 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Mapperly | 3 | 5.65 ns | 5.67 ns | 0.16 ns | 0.11 ns | 11 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Mapperly | 4 | 6.28 ns | 6.29 ns | 0.17 ns | 0.12 ns | 11 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Mapperly | 5 | 6.12 ns | 6.11 ns | 0.25 ns | 0.20 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Mapster | 1 | 27.7 ns | 27.4 ns | 2.31 ns | 6.81 ns | 100 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Mapster | 2 | 17.0 ns | 17.0 ns | 0.67 ns | 0.49 ns | 11 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Mapster | 3 | 16.7 ns | 16.7 ns | 0.15 ns | 0.10 ns | 10 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Mapster | 4 | 16.5 ns | 16.6 ns | 0.11 ns | 0.06 ns | 9 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | Mapster | 5 | 16.9 ns | 16.9 ns | 0.20 ns | 0.15 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | MapsterGenerated | 1 | 30.9 ns | 32.1 ns | 1.92 ns | 5.67 ns | 100 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | MapsterGenerated | 2 | 16.3 ns | 16.2 ns | 1.37 ns | 1.07 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | MapsterGenerated | 3 | 16.1 ns | 16.1 ns | 0.30 ns | 0.24 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | MapsterGenerated | 4 | 15.9 ns | 15.9 ns | 0.10 ns | 0.06 ns | 10 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | MapsterGenerated | 5 | 17.1 ns | 17.1 ns | 0.25 ns | 0.18 ns | 11 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | ValueMapper | 1 | 6.97 ns | 6.63 ns | 0.59 ns | 1.72 ns | 98 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | ValueMapper | 2 | 4.97 ns | 4.96 ns | 0.11 ns | 0.09 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | ValueMapper | 3 | 5.18 ns | 5.19 ns | 0.06 ns | 0.05 ns | 11 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | ValueMapper | 4 | 4.98 ns | 5.06 ns | 0.35 ns | 0.26 ns | 11 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Nullable | ValueMapper | 5 | 5.64 ns | 5.69 ns | 0.45 ns | 0.35 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| libraries | Order | AutoMapper | 1 | 370.3 ns | 361.3 ns | 19.6 ns | 57.2 ns | 98 | 1.0 KB | 0.084 / 0.000 / 0.000 |
| libraries | Order | AutoMapper | 2 | 244.4 ns | 248.6 ns | 9.99 ns | 7.80 ns | 12 | 1.0 KB | 0.084 / 0.000 / 0.000 |
| libraries | Order | AutoMapper | 3 | 242.4 ns | 242.2 ns | 1.83 ns | 1.43 ns | 12 | 1.0 KB | 0.085 / 0.000 / 0.000 |
| libraries | Order | Manual | 1 | 209.3 ns | 208.8 ns | 11.7 ns | 34.2 ns | 99 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Order | Manual | 2 | 130.9 ns | 131.2 ns | 3.06 ns | 2.02 ns | 10 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Order | Manual | 3 | 129.2 ns | 128.8 ns | 2.41 ns | 1.88 ns | 12 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Order | Mapperly | 1 | 184.0 ns | 170.9 ns | 13.4 ns | 39.6 ns | 100 | 912 B | 0.072 / 0.000 / 0.000 |
| libraries | Order | Mapperly | 2 | 144.7 ns | 144.5 ns | 1.45 ns | 1.05 ns | 11 | 912 B | 0.072 / 0.000 / 0.000 |
| libraries | Order | Mapperly | 3 | 151.1 ns | 150.9 ns | 3.14 ns | 2.45 ns | 12 | 912 B | 0.072 / 0.000 / 0.000 |
| libraries | Order | Mapster | 1 | 173.4 ns | 167.8 ns | 9.63 ns | 27.9 ns | 97 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Order | Mapster | 2 | 143.0 ns | 142.2 ns | 6.33 ns | 4.95 ns | 12 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Order | Mapster | 3 | 131.8 ns | 131.8 ns | 1.88 ns | 1.47 ns | 12 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Order | MapsterGenerated | 1 | 118.2 ns | 117.8 ns | 2.38 ns | 3.41 ns | 28 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Order | MapsterGenerated | 2 | 116.3 ns | 116.1 ns | 1.52 ns | 1.19 ns | 12 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Order | MapsterGenerated | 3 | 125.7 ns | 126.4 ns | 8.88 ns | 6.93 ns | 12 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Order | ValueMapper | 1 | 250.6 ns | 250.2 ns | 10.4 ns | 30.5 ns | 99 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Order | ValueMapper | 2 | 175.9 ns | 176.3 ns | 4.75 ns | 3.71 ns | 12 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Order | ValueMapper | 3 | 174.6 ns | 174.6 ns | 2.05 ns | 1.48 ns | 11 | 872 B | 0.069 / 0.000 / 0.000 |
| libraries | Unseen | ValueMapper | 1 | 11.4 ns | 10.4 ns | 0.94 ns | 2.75 ns | 99 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Unseen | ValueMapper | 2 | 13.7 ns | 13.7 ns | 0.16 ns | 0.11 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| libraries | Unseen | ValueMapper | 3 | 14.5 ns | 14.8 ns | 0.81 ns | 0.63 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Array | ValueMapper | 1 | 1.44 µs | 1.43 µs | 81.8 ns | 241.1 ns | 100 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| runtime | Array | ValueMapper | 2 | 1.15 µs | 1.15 µs | 28.7 ns | 22.4 ns | 12 | 7.8 KB | 0.638 / 0.014 / 0.000 |
| runtime | Array | ValueMapper | 3 | 1.15 µs | 1.16 µs | 61.9 ns | 48.3 ns | 12 | 7.8 KB | 0.637 / 0.015 / 0.000 |
| runtime | Array | ValueMapper | 4 | 1.40 µs | 1.39 µs | 93.7 ns | 73.2 ns | 12 | 7.8 KB | 0.638 / 0.018 / 0.000 |
| runtime | Array | ValueMapper | 5 | 1.10 µs | 1.10 µs | 23.5 ns | 18.3 ns | 12 | 7.8 KB | 0.639 / 0.015 / 0.000 |
| runtime | Bulk100 | ValueMapper_MapList_Parallel | 1 | 1.78 µs | 1.75 µs | 122.6 ns | 357.7 ns | 98 | 8.7 KB | 0.711 / 0.021 / 0.000 |
| runtime | Bulk100 | ValueMapper_MapList_Parallel | 2 | 1.21 µs | 1.21 µs | 32.5 ns | 23.5 ns | 11 | 8.7 KB | 0.707 / 0.020 / 0.000 |
| runtime | Bulk100 | ValueMapper_MapList_Parallel | 3 | 1.27 µs | 1.28 µs | 75.0 ns | 58.5 ns | 12 | 8.7 KB | 0.710 / 0.020 / 0.000 |
| runtime | Bulk100 | ValueMapper_MapList_Parallel | 4 | 1.23 µs | 1.23 µs | 20.9 ns | 16.3 ns | 12 | 8.7 KB | 0.708 / 0.021 / 0.000 |
| runtime | Bulk100 | ValueMapper_MapList_Parallel | 5 | 1.42 µs | 1.42 µs | 56.9 ns | 44.4 ns | 12 | 8.7 KB | 0.711 / 0.019 / 0.000 |
| runtime | Bulk100 | ValueMapper_Sequential | 1 | 1.42 µs | 1.40 µs | 62.8 ns | 183.2 ns | 98 | 7.9 KB | 0.641 / 0.017 / 0.000 |
| runtime | Bulk100 | ValueMapper_Sequential | 2 | 1.23 µs | 1.23 µs | 55.7 ns | 43.5 ns | 12 | 7.9 KB | 0.638 / 0.014 / 0.000 |
| runtime | Bulk100 | ValueMapper_Sequential | 3 | 1.18 µs | 1.18 µs | 19.7 ns | 15.4 ns | 12 | 7.9 KB | 0.640 / 0.014 / 0.000 |
| runtime | Bulk100 | ValueMapper_Sequential | 4 | 1.22 µs | 1.22 µs | 21.7 ns | 17.0 ns | 12 | 7.9 KB | 0.639 / 0.015 / 0.000 |
| runtime | Bulk100 | ValueMapper_Sequential | 5 | 1.29 µs | 1.30 µs | 21.4 ns | 15.5 ns | 11 | 7.9 KB | 0.639 / 0.016 / 0.000 |
| runtime | Bulk1000 | ValueMapper_MapList_Parallel | 1 | 14.7 µs | 14.6 µs | 985.4 ns | 2.91 µs | 100 | 86.1 KB | 7.019 / 1.404 / 0.000 |
| runtime | Bulk1000 | ValueMapper_MapList_Parallel | 2 | 12.8 µs | 12.7 µs | 348.7 ns | 272.2 ns | 12 | 86.1 KB | 7.020 / 1.359 / 0.000 |
| runtime | Bulk1000 | ValueMapper_MapList_Parallel | 3 | 12.5 µs | 12.4 µs | 608.6 ns | 475.2 ns | 12 | 86.1 KB | 6.988 / 1.368 / 0.000 |
| runtime | Bulk1000 | ValueMapper_MapList_Parallel | 4 | 12.6 µs | 12.6 µs | 300.6 ns | 234.7 ns | 12 | 86.1 KB | 7.020 / 1.404 / 0.000 |
| runtime | Bulk1000 | ValueMapper_MapList_Parallel | 5 | 12.0 µs | 12.0 µs | 241.0 ns | 174.2 ns | 11 | 86.1 KB | 7.009 / 1.402 / 0.000 |
| runtime | Bulk1000 | ValueMapper_Sequential | 1 | 11.5 µs | 11.5 µs | 223.1 ns | 297.8 ns | 25 | 78.2 KB | 6.378 / 1.205 / 0.000 |
| runtime | Bulk1000 | ValueMapper_Sequential | 2 | 12.2 µs | 12.1 µs | 719.5 ns | 561.8 ns | 12 | 78.2 KB | 6.363 / 1.178 / 0.000 |
| runtime | Bulk1000 | ValueMapper_Sequential | 3 | 12.1 µs | 12.1 µs | 131.0 ns | 102.3 ns | 12 | 78.2 KB | 6.343 / 1.171 / 0.000 |
| runtime | Bulk1000 | ValueMapper_Sequential | 4 | 12.4 µs | 12.3 µs | 333.4 ns | 260.3 ns | 12 | 78.2 KB | 6.341 / 1.192 / 0.000 |
| runtime | Bulk1000 | ValueMapper_Sequential | 5 | 12.1 µs | 12.0 µs | 449.7 ns | 351.1 ns | 12 | 78.2 KB | 6.336 / 1.200 / 0.000 |
| runtime | Bulk10000 | ValueMapper_MapList_Parallel | 1 | 155.4 µs | 153.4 µs | 5.54 µs | 16.1 µs | 97 | 940.5 KB | 77.148 / 41.016 / 0.000 |
| runtime | Bulk10000 | ValueMapper_MapList_Parallel | 2 | 111.9 µs | 110.6 µs | 3.43 µs | 2.68 µs | 12 | 940.6 KB | 77.381 / 39.966 / 0.000 |
| runtime | Bulk10000 | ValueMapper_MapList_Parallel | 3 | 107.4 µs | 106.8 µs | 2.86 µs | 2.23 µs | 12 | 940.6 KB | 77.465 / 40.933 / 0.000 |
| runtime | Bulk10000 | ValueMapper_MapList_Parallel | 4 | 111.3 µs | 111.3 µs | 1.92 µs | 1.50 µs | 12 | 940.6 KB | 77.465 / 39.173 / 0.000 |
| runtime | Bulk10000 | ValueMapper_MapList_Parallel | 5 | 107.6 µs | 107.9 µs | 3.26 µs | 2.35 µs | 11 | 940.6 KB | 77.483 / 41.096 / 0.000 |
| runtime | Bulk10000 | ValueMapper_Sequential | 1 | 176.6 µs | 172.1 µs | 9.86 µs | 28.8 µs | 98 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| runtime | Bulk10000 | ValueMapper_Sequential | 2 | 140.6 µs | 139.5 µs | 4.89 µs | 3.53 µs | 11 | 781.3 KB | 63.568 / 24.038 / 0.000 |
| runtime | Bulk10000 | ValueMapper_Sequential | 3 | 137.6 µs | 137.6 µs | 1.89 µs | 1.47 µs | 12 | 781.3 KB | 63.606 / 24.336 / 0.000 |
| runtime | Bulk10000 | ValueMapper_Sequential | 4 | 136.8 µs | 137.2 µs | 2.25 µs | 1.49 µs | 10 | 781.3 KB | 63.587 / 23.913 / 0.000 |
| runtime | Bulk10000 | ValueMapper_Sequential | 5 | 140.8 µs | 140.8 µs | 4.86 µs | 3.79 µs | 12 | 781.3 KB | 63.702 / 24.038 / 0.000 |
| runtime | ColdConcurrent | ValueMapper | 1 | 50.8 ms | 47.5 ms | 8.09 ms | 7.57 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| runtime | ColdConcurrent | ValueMapper | 2 | 50.0 ms | 33.0 ms | 67.0 ms | 62.7 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| runtime | ColdConcurrent | ValueMapper | 3 | 49.4 ms | 33.0 ms | 67.4 ms | 63.0 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| runtime | ColdConcurrent | ValueMapper | 4 | 42.1 ms | 30.8 ms | 45.7 ms | 42.8 ms | 15 | 3.3 KB | 0.000 / 0.000 / 0.000 |
| runtime | ColdConcurrent | ValueMapper | 5 | 44.9 ms | 31.6 ms | 52.3 ms | 48.9 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| runtime | ColdCustom | ValueMapper | 1 | 34.4 ms | 33.0 ms | 8.41 ms | 7.86 ms | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdCustom | ValueMapper | 2 | 23.8 ms | 23.8 ms | 754.2 µs | 705.5 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdCustom | ValueMapper | 3 | 24.3 ms | 23.9 ms | 1.39 ms | 1.30 ms | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdCustom | ValueMapper | 4 | 23.4 ms | 23.2 ms | 1.29 ms | 1.21 ms | 15 | 160 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdCustom | ValueMapper | 5 | 23.6 ms | 23.4 ms | 839.1 µs | 784.9 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdFlat | ValueMapper | 1 | 27.9 ms | 28.1 ms | 2.94 ms | 2.75 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdFlat | ValueMapper | 2 | 23.3 ms | 23.3 ms | 774.9 µs | 724.8 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdFlat | ValueMapper | 3 | 25.3 ms | 25.2 ms | 1.06 ms | 987.3 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdFlat | ValueMapper | 4 | 23.0 ms | 23.1 ms | 605.1 µs | 566.0 µs | 15 | 136 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdFlat | ValueMapper | 5 | 23.5 ms | 23.3 ms | 629.1 µs | 588.4 µs | 15 | 184 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdNested | ValueMapper | 1 | 28.9 ms | 27.4 ms | 3.57 ms | 3.34 ms | 15 | 320 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdNested | ValueMapper | 2 | 25.9 ms | 26.0 ms | 628.8 µs | 588.2 µs | 15 | 272 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdNested | ValueMapper | 3 | 28.2 ms | 28.1 ms | 840.4 µs | 786.1 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdNested | ValueMapper | 4 | 26.6 ms | 26.6 ms | 759.8 µs | 710.7 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdNested | ValueMapper | 5 | 26.0 ms | 26.0 ms | 341.2 µs | 319.2 µs | 15 | 272 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdUnseen | ValueMapper | 1 | 33.3 ms | 33.4 ms | 6.81 ms | 6.37 ms | 15 | 184 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdUnseen | ValueMapper | 2 | 24.5 ms | 23.8 ms | 1.88 ms | 1.76 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| runtime | ColdUnseen | ValueMapper | 3 | 24.8 ms | 24.4 ms | 1.13 ms | 1.05 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| runtime | Collection | ValueMapper | 1 | 475.5 ns | 451.2 ns | 32.5 ns | 95.3 ns | 99 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| runtime | Collection | ValueMapper | 2 | 320.5 ns | 321.0 ns | 2.30 ns | 1.66 ns | 11 | 1.6 KB | 0.128 / 0.000 / 0.000 |
| runtime | Collection | ValueMapper | 3 | 340.3 ns | 344.0 ns | 12.6 ns | 9.86 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| runtime | Collection | ValueMapper | 4 | 402.6 ns | 405.2 ns | 13.8 ns | 10.8 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| runtime | Collection | ValueMapper | 5 | 356.6 ns | 354.5 ns | 22.0 ns | 17.1 ns | 12 | 1.6 KB | 0.127 / 0.000 / 0.000 |
| runtime | Concurrent | ValueMapper | 1 | 7.83 ns | 7.85 ns | 0.16 ns | 0.43 ns | 89 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Concurrent | ValueMapper | 2 | 5.19 ns | 5.16 ns | 0.19 ns | 0.15 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Concurrent | ValueMapper | 3 | 5.59 ns | 5.64 ns | 0.23 ns | 0.15 ns | 10 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Concurrent | ValueMapper | 4 | 5.45 ns | 5.46 ns | 0.30 ns | 0.23 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Concurrent | ValueMapper | 5 | 5.39 ns | 5.35 ns | 0.20 ns | 0.16 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | ConcurrentNested | ValueMapper | 1 | 22.0 ns | 21.7 ns | 0.64 ns | 1.88 ns | 100 | 208 B | 0.017 / 0.000 / 0.000 |
| runtime | ConcurrentNested | ValueMapper | 2 | 15.3 ns | 15.3 ns | 1.00 ns | 0.78 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| runtime | ConcurrentNested | ValueMapper | 3 | 15.6 ns | 15.5 ns | 1.18 ns | 0.92 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| runtime | ConcurrentNested | ValueMapper | 4 | 15.5 ns | 15.5 ns | 1.08 ns | 0.84 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| runtime | ConcurrentNested | ValueMapper | 5 | 15.6 ns | 15.7 ns | 0.97 ns | 0.76 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| runtime | Conversion | ValueMapper | 1 | 32.5 ns | 31.4 ns | 1.20 ns | 3.23 ns | 84 | 184 B | 0.015 / 0.000 / 0.000 |
| runtime | Conversion | ValueMapper | 2 | 35.8 ns | 35.5 ns | 1.05 ns | 0.76 ns | 11 | 184 B | 0.015 / 0.000 / 0.000 |
| runtime | Conversion | ValueMapper | 3 | 34.2 ns | 34.0 ns | 0.80 ns | 0.63 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| runtime | Conversion | ValueMapper | 4 | 32.7 ns | 32.7 ns | 0.45 ns | 0.35 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| runtime | Conversion | ValueMapper | 5 | 36.6 ns | 34.7 ns | 5.13 ns | 4.01 ns | 12 | 184 B | 0.015 / 0.000 / 0.000 |
| runtime | Custom | ValueMapper | 1 | 14.9 ns | 14.3 ns | 1.15 ns | 3.38 ns | 100 | 48 B | 0.004 / 0.000 / 0.000 |
| runtime | Custom | ValueMapper | 2 | 11.7 ns | 11.7 ns | 0.27 ns | 0.20 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| runtime | Custom | ValueMapper | 3 | 12.1 ns | 12.0 ns | 0.16 ns | 0.11 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| runtime | Custom | ValueMapper | 4 | 11.4 ns | 11.3 ns | 0.45 ns | 0.35 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| runtime | Custom | ValueMapper | 5 | 11.7 ns | 11.8 ns | 0.10 ns | 0.08 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| runtime | Custom | ValueMapper_IgnoredSet | 1 | 86.0 ns | 85.2 ns | 5.68 ns | 16.8 ns | 100 | 48 B | 0.004 / 0.000 / 0.000 |
| runtime | Custom | ValueMapper_IgnoredSet | 2 | 54.9 ns | 54.8 ns | 1.49 ns | 1.16 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| runtime | Custom | ValueMapper_IgnoredSet | 3 | 56.3 ns | 56.5 ns | 1.00 ns | 0.72 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| runtime | Custom | ValueMapper_IgnoredSet | 4 | 55.8 ns | 56.0 ns | 1.16 ns | 0.91 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| runtime | Custom | ValueMapper_IgnoredSet | 5 | 54.9 ns | 55.0 ns | 0.98 ns | 0.65 ns | 10 | 48 B | 0.004 / 0.000 / 0.000 |
| runtime | Deep | ValueMapper | 1 | 95.4 ns | 92.9 ns | 6.62 ns | 19.5 ns | 100 | 480 B | 0.038 / 0.000 / 0.000 |
| runtime | Deep | ValueMapper | 2 | 63.0 ns | 62.7 ns | 1.81 ns | 1.31 ns | 11 | 480 B | 0.038 / 0.000 / 0.000 |
| runtime | Deep | ValueMapper | 3 | 61.9 ns | 61.8 ns | 1.43 ns | 1.11 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| runtime | Deep | ValueMapper | 4 | 61.2 ns | 61.2 ns | 1.03 ns | 0.68 ns | 10 | 480 B | 0.038 / 0.000 / 0.000 |
| runtime | Deep | ValueMapper | 5 | 66.4 ns | 64.3 ns | 5.29 ns | 4.13 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| runtime | Dictionary | ValueMapper | 1 | 987.6 ns | 955.9 ns | 64.2 ns | 186.4 ns | 97 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| runtime | Dictionary | ValueMapper | 2 | 725.6 ns | 723.4 ns | 25.0 ns | 19.5 ns | 12 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| runtime | Dictionary | ValueMapper | 3 | 815.1 ns | 822.2 ns | 38.8 ns | 28.1 ns | 11 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| runtime | Dictionary | ValueMapper | 4 | 784.6 ns | 764.9 ns | 48.3 ns | 37.7 ns | 12 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| runtime | Dictionary | ValueMapper | 5 | 754.8 ns | 754.2 ns | 10.2 ns | 7.96 ns | 12 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| runtime | Flat | ValueMapper | 1 | 10.3 ns | 10.2 ns | 0.22 ns | 0.24 ns | 19 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Flat | ValueMapper | 2 | 11.0 ns | 10.9 ns | 0.45 ns | 0.35 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Flat | ValueMapper | 3 | 11.0 ns | 11.1 ns | 0.37 ns | 0.29 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Flat | ValueMapper | 4 | 10.4 ns | 10.4 ns | 0.20 ns | 0.14 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Flat | ValueMapper | 5 | 10.1 ns | 10.1 ns | 0.27 ns | 0.19 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Graph10 | ValueMapper | 1 | 10.3 µs | 10.3 µs | 176.3 ns | 241.3 ns | 26 | 8.7 KB | 0.702 / 0.015 / 0.000 |
| runtime | Graph10 | ValueMapper | 2 | 10.5 µs | 10.6 µs | 358.5 ns | 279.9 ns | 12 | 8.7 KB | 0.705 / 0.000 / 0.000 |
| runtime | Graph10 | ValueMapper | 3 | 9.94 µs | 9.98 µs | 155.4 ns | 121.4 ns | 12 | 8.7 KB | 0.680 / 0.000 / 0.000 |
| runtime | Graph10 | ValueMapper | 4 | 9.44 µs | 9.43 µs | 69.5 ns | 54.2 ns | 12 | 8.7 KB | 0.686 / 0.000 / 0.000 |
| runtime | Graph10 | ValueMapper | 5 | 9.60 µs | 9.60 µs | 96.9 ns | 75.7 ns | 12 | 8.7 KB | 0.706 / 0.000 / 0.000 |
| runtime | Graph100 | ValueMapper | 1 | 108.1 µs | 107.5 µs | 1.94 µs | 1.81 µs | 15 | 86.0 KB | 6.958 / 1.343 / 0.000 |
| runtime | Graph100 | ValueMapper | 2 | 108.3 µs | 108.3 µs | 594.8 ns | 464.4 ns | 12 | 86.0 KB | 6.993 / 1.311 / 0.000 |
| runtime | Graph100 | ValueMapper | 3 | 111.4 µs | 111.4 µs | 4.25 µs | 3.07 µs | 11 | 86.0 KB | 6.731 / 0.962 / 0.000 |
| runtime | Graph100 | ValueMapper | 4 | 102.3 µs | 102.0 µs | 2.02 µs | 1.58 µs | 12 | 86.0 KB | 5.435 / 0.000 / 0.000 |
| runtime | Graph100 | ValueMapper | 5 | 102.6 µs | 102.3 µs | 1.66 µs | 1.10 µs | 10 | 86.0 KB | 5.435 / 0.000 / 0.000 |
| runtime | Graph1000 | ValueMapper | 1 | 2.09 ms | 2.07 ms | 40.7 µs | 86.0 µs | 54 | 1.99 MB | 285.156 / 285.156 / 285.156 |
| runtime | Graph1000 | ValueMapper | 2 | 2.51 ms | 2.72 ms | 460.5 µs | 359.5 µs | 12 | 1.99 MB | 250.000 / 218.750 / 187.500 |
| runtime | Graph1000 | ValueMapper | 3 | 2.30 ms | 2.27 ms | 253.2 µs | 197.7 µs | 12 | 1.99 MB | 296.875 / 273.438 / 210.938 |
| runtime | Graph1000 | ValueMapper | 4 | 1.96 ms | 1.95 ms | 189.3 µs | 147.8 µs | 12 | 1.99 MB | 298.611 / 277.778 / 208.333 |
| runtime | Graph1000 | ValueMapper | 5 | 2.06 ms | 2.03 ms | 219.1 µs | 171.1 µs | 12 | 1.99 MB | 289.062 / 257.812 / 203.125 |
| runtime | Nested | ValueMapper | 1 | 42.9 ns | 42.4 ns | 2.02 ns | 5.72 ns | 93 | 208 B | 0.017 / 0.000 / 0.000 |
| runtime | Nested | ValueMapper | 2 | 48.3 ns | 47.6 ns | 7.70 ns | 6.01 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| runtime | Nested | ValueMapper | 3 | 40.5 ns | 40.1 ns | 3.19 ns | 2.49 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| runtime | Nested | ValueMapper | 4 | 35.6 ns | 35.4 ns | 0.85 ns | 0.66 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| runtime | Nested | ValueMapper | 5 | 36.4 ns | 35.8 ns | 1.64 ns | 1.18 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| runtime | Nullable | ValueMapper | 1 | 7.07 ns | 6.82 ns | 0.25 ns | 0.68 ns | 87 | 80 B | 0.006 / 0.000 / 0.000 |
| runtime | Nullable | ValueMapper | 2 | 6.53 ns | 6.43 ns | 0.33 ns | 0.26 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| runtime | Nullable | ValueMapper | 3 | 5.61 ns | 5.60 ns | 0.44 ns | 0.32 ns | 11 | 80 B | 0.006 / 0.000 / 0.000 |
| runtime | Nullable | ValueMapper | 4 | 6.27 ns | 6.21 ns | 0.19 ns | 0.15 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| runtime | Nullable | ValueMapper | 5 | 8.38 ns | 7.97 ns | 1.14 ns | 0.89 ns | 12 | 80 B | 0.006 / 0.000 / 0.000 |
| runtime | Order | ValueMapper | 1 | 204.9 ns | 193.8 ns | 11.5 ns | 33.4 ns | 98 | 872 B | 0.069 / 0.000 / 0.000 |
| runtime | Order | ValueMapper | 2 | 176.0 ns | 177.1 ns | 4.65 ns | 3.63 ns | 12 | 872 B | 0.069 / 0.000 / 0.000 |
| runtime | Order | ValueMapper | 3 | 172.5 ns | 172.4 ns | 1.67 ns | 1.30 ns | 12 | 872 B | 0.070 / 0.000 / 0.000 |
| runtime | Unseen | ValueMapper | 1 | 9.75 ns | 9.62 ns | 0.25 ns | 0.38 ns | 30 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Unseen | ValueMapper | 2 | 12.7 ns | 12.4 ns | 0.64 ns | 0.50 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| runtime | Unseen | ValueMapper | 3 | 14.5 ns | 14.5 ns | 0.48 ns | 0.38 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Array | Manual | 1 | 1.38 µs | 1.30 µs | 104.0 ns | 306.5 ns | 100 | 7.8 KB | 0.639 / 0.017 / 0.000 |
| v127 | Array | Manual | 2 | 1.13 µs | 1.13 µs | 108.5 ns | 71.8 ns | 10 | 7.8 KB | 0.639 / 0.018 / 0.000 |
| v127 | Array | Manual | 3 | 1.04 µs | 1.04 µs | 41.0 ns | 29.7 ns | 11 | 7.8 KB | 0.638 / 0.017 / 0.000 |
| v127 | Array | Manual | 4 | 1.08 µs | 1.08 µs | 21.0 ns | 13.9 ns | 10 | 7.8 KB | 0.639 / 0.016 / 0.000 |
| v127 | Array | Manual | 5 | 1.07 µs | 1.07 µs | 23.1 ns | 15.3 ns | 10 | 7.8 KB | 0.640 / 0.016 / 0.000 |
| v127 | Array | ValueMapper | 1 | 8.67 µs | 8.10 µs | 428.6 ns | 1.22 µs | 93 | 8.7 KB | 0.702 / 0.015 / 0.000 |
| v127 | Array | ValueMapper | 2 | 8.53 µs | 8.53 µs | 162.5 ns | 117.5 ns | 11 | 8.7 KB | 0.680 / 0.000 / 0.000 |
| v127 | Array | ValueMapper | 3 | 9.10 µs | 9.00 µs | 417.3 ns | 325.8 ns | 12 | 8.7 KB | 0.691 / 0.000 / 0.000 |
| v127 | Array | ValueMapper | 4 | 8.71 µs | 8.69 µs | 211.5 ns | 165.1 ns | 12 | 8.7 KB | 0.697 / 0.000 / 0.000 |
| v127 | Array | ValueMapper | 5 | 8.33 µs | 8.29 µs | 301.3 ns | 235.2 ns | 12 | 8.7 KB | 0.694 / 0.000 / 0.000 |
| v127 | Bulk100 | Manual | 1 | 1.28 µs | 1.18 µs | 85.3 ns | 251.6 ns | 100 | 7.9 KB | 0.641 / 0.019 / 0.000 |
| v127 | Bulk100 | Manual | 2 | 1.17 µs | 1.17 µs | 19.4 ns | 15.1 ns | 12 | 7.9 KB | 0.641 / 0.019 / 0.000 |
| v127 | Bulk100 | Manual | 3 | 1.20 µs | 1.19 µs | 35.6 ns | 27.8 ns | 12 | 7.9 KB | 0.637 / 0.016 / 0.000 |
| v127 | Bulk100 | Manual | 4 | 1.19 µs | 1.20 µs | 32.9 ns | 25.7 ns | 12 | 7.9 KB | 0.640 / 0.015 / 0.000 |
| v127 | Bulk100 | Manual | 5 | 1.12 µs | 1.12 µs | 32.1 ns | 25.1 ns | 12 | 7.9 KB | 0.638 / 0.018 / 0.000 |
| v127 | Bulk100 | ValueMapper_MapList_Parallel | 1 | 9.89 µs | 9.23 µs | 680.6 ns | 2.01 µs | 100 | 8.7 KB | 0.702 / 0.015 / 0.000 |
| v127 | Bulk100 | ValueMapper_MapList_Parallel | 2 | 8.91 µs | 8.92 µs | 171.5 ns | 133.9 ns | 12 | 8.7 KB | 0.700 / 0.000 / 0.000 |
| v127 | Bulk100 | ValueMapper_MapList_Parallel | 3 | 8.70 µs | 8.70 µs | 142.2 ns | 111.0 ns | 12 | 8.7 KB | 0.680 / 0.000 / 0.000 |
| v127 | Bulk100 | ValueMapper_MapList_Parallel | 4 | 8.85 µs | 8.82 µs | 177.4 ns | 138.5 ns | 12 | 8.7 KB | 0.696 / 0.000 / 0.000 |
| v127 | Bulk100 | ValueMapper_MapList_Parallel | 5 | 7.95 µs | 7.94 µs | 74.5 ns | 53.8 ns | 11 | 8.7 KB | 0.689 / 0.000 / 0.000 |
| v127 | Bulk1000 | Manual | 1 | 13.8 µs | 13.3 µs | 719.6 ns | 2.11 µs | 99 | 78.2 KB | 6.378 / 1.495 / 0.000 |
| v127 | Bulk1000 | Manual | 2 | 11.8 µs | 11.8 µs | 216.4 ns | 168.9 ns | 12 | 78.2 KB | 6.362 / 1.166 / 0.000 |
| v127 | Bulk1000 | Manual | 3 | 10.8 µs | 10.8 µs | 86.6 ns | 62.6 ns | 11 | 78.2 KB | 6.339 / 1.197 / 0.000 |
| v127 | Bulk1000 | Manual | 4 | 12.2 µs | 12.3 µs | 572.3 ns | 446.8 ns | 12 | 78.2 KB | 6.377 / 1.172 / 0.000 |
| v127 | Bulk1000 | Manual | 5 | 12.5 µs | 12.5 µs | 663.9 ns | 518.3 ns | 12 | 78.2 KB | 6.361 / 1.195 / 0.000 |
| v127 | Bulk1000 | ValueMapper_MapList_Parallel | 1 | 31.7 µs | 31.5 µs | 613.6 ns | 839.9 ns | 26 | 96.8 KB | 8.240 / 2.380 / 0.000 |
| v127 | Bulk1000 | ValueMapper_MapList_Parallel | 2 | 31.6 µs | 31.7 µs | 312.4 ns | 206.6 ns | 10 | 96.8 KB | 8.268 / 1.824 / 0.000 |
| v127 | Bulk1000 | ValueMapper_MapList_Parallel | 3 | 30.5 µs | 30.5 µs | 328.5 ns | 256.4 ns | 12 | 96.8 KB | 8.179 / 1.709 / 0.000 |
| v127 | Bulk1000 | ValueMapper_MapList_Parallel | 4 | 30.9 µs | 30.9 µs | 331.2 ns | 258.6 ns | 12 | 96.8 KB | 8.259 / 1.726 / 0.000 |
| v127 | Bulk1000 | ValueMapper_MapList_Parallel | 5 | 30.8 µs | 30.9 µs | 426.8 ns | 333.2 ns | 12 | 96.8 KB | 8.309 / 1.860 / 0.000 |
| v127 | Bulk10000 | Manual | 1 | 147.2 µs | 145.8 µs | 2.92 µs | 5.35 µs | 42 | 781.3 KB | 63.721 / 24.414 / 0.000 |
| v127 | Bulk10000 | Manual | 2 | 144.5 µs | 145.3 µs | 4.43 µs | 3.46 µs | 12 | 781.3 KB | 63.668 / 23.949 / 0.000 |
| v127 | Bulk10000 | Manual | 3 | 153.7 µs | 149.8 µs | 19.2 µs | 15.0 µs | 12 | 781.3 KB | 63.657 / 24.306 / 0.000 |
| v127 | Bulk10000 | Manual | 4 | 135.6 µs | 134.3 µs | 3.62 µs | 2.62 µs | 11 | 781.3 KB | 63.647 / 24.083 / 0.000 |
| v127 | Bulk10000 | Manual | 5 | 141.4 µs | 142.0 µs | 3.15 µs | 2.28 µs | 11 | 781.3 KB | 63.679 / 24.175 / 0.000 |
| v127 | Bulk10000 | ValueMapper_MapList_Parallel | 1 | 270.3 µs | 270.0 µs | 3.90 µs | 3.45 µs | 14 | 940.6 KB | 77.148 / 42.969 / 0.000 |
| v127 | Bulk10000 | ValueMapper_MapList_Parallel | 2 | 257.9 µs | 258.0 µs | 2.50 µs | 1.65 µs | 10 | 940.6 KB | 77.331 / 44.492 / 0.000 |
| v127 | Bulk10000 | ValueMapper_MapList_Parallel | 3 | 268.2 µs | 269.1 µs | 3.01 µs | 2.17 µs | 11 | 940.6 KB | 76.823 / 41.667 / 0.000 |
| v127 | Bulk10000 | ValueMapper_MapList_Parallel | 4 | 255.5 µs | 255.9 µs | 2.47 µs | 1.93 µs | 12 | 940.6 KB | 77.083 / 41.667 / 0.000 |
| v127 | Bulk10000 | ValueMapper_MapList_Parallel | 5 | 264.1 µs | 263.0 µs | 5.73 µs | 4.48 µs | 12 | 940.6 KB | 77.331 / 43.432 / 0.000 |
| v127 | ColdConcurrent | Manual | 1 | 10.9 ms | 10.3 ms | 1.20 ms | 1.12 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdConcurrent | Manual | 2 | 10.4 ms | 10.0 ms | 1.32 ms | 1.23 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdConcurrent | Manual | 3 | 9.81 ms | 9.63 ms | 615.6 µs | 575.9 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdConcurrent | Manual | 4 | 10.5 ms | 10.2 ms | 876.0 µs | 819.4 µs | 15 | 3.4 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdConcurrent | Manual | 5 | 11.6 ms | 11.9 ms | 1.35 ms | 1.26 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdConcurrent | ValueMapper | 1 | 38.1 ms | 37.5 ms | 2.63 ms | 2.46 ms | 15 | 4.7 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdConcurrent | ValueMapper | 2 | 51.2 ms | 45.2 ms | 29.7 ms | 27.7 ms | 15 | 4.7 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdConcurrent | ValueMapper | 3 | 41.4 ms | 34.4 ms | 27.6 ms | 25.8 ms | 15 | 4.6 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdConcurrent | ValueMapper | 4 | 41.7 ms | 36.3 ms | 23.1 ms | 21.6 ms | 15 | 4.6 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdConcurrent | ValueMapper | 5 | 47.8 ms | 41.0 ms | 25.9 ms | 24.2 ms | 15 | 4.3 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdCustom | Manual | 1 | 326.1 µs | 314.6 µs | 43.5 µs | 40.7 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdCustom | Manual | 2 | 295.8 µs | 288.9 µs | 22.9 µs | 21.5 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdCustom | Manual | 3 | 290.2 µs | 290.0 µs | 15.1 µs | 14.2 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdCustom | Manual | 4 | 336.0 µs | 352.1 µs | 60.2 µs | 56.3 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdCustom | Manual | 5 | 409.4 µs | 402.8 µs | 55.9 µs | 52.3 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdCustom | ValueMapper | 1 | 25.1 ms | 24.6 ms | 3.20 ms | 2.99 ms | 15 | 768 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdCustom | ValueMapper | 2 | 23.0 ms | 22.7 ms | 934.6 µs | 874.2 µs | 15 | 768 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdCustom | ValueMapper | 3 | 23.9 ms | 23.4 ms | 1.35 ms | 1.26 ms | 15 | 768 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdCustom | ValueMapper | 4 | 25.6 ms | 25.2 ms | 1.56 ms | 1.46 ms | 15 | 768 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdCustom | ValueMapper | 5 | 26.1 ms | 23.9 ms | 4.94 ms | 4.62 ms | 15 | 768 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdFlat | Manual | 1 | 379.2 µs | 359.3 µs | 52.0 µs | 48.7 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdFlat | Manual | 2 | 361.9 µs | 359.2 µs | 8.10 µs | 7.58 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdFlat | Manual | 3 | 460.1 µs | 449.6 µs | 108.4 µs | 101.4 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdFlat | Manual | 4 | 417.6 µs | 406.0 µs | 33.1 µs | 30.9 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdFlat | Manual | 5 | 366.3 µs | 365.9 µs | 17.5 µs | 16.4 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdFlat | ValueMapper | 1 | 26.0 ms | 25.6 ms | 1.07 ms | 997.0 µs | 15 | 1.4 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdFlat | ValueMapper | 2 | 28.8 ms | 28.2 ms | 4.08 ms | 3.82 ms | 15 | 1.1 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdFlat | ValueMapper | 3 | 35.5 ms | 36.6 ms | 4.99 ms | 4.66 ms | 15 | 1.4 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdFlat | ValueMapper | 4 | 28.8 ms | 27.2 ms | 4.25 ms | 3.97 ms | 15 | 1.4 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdFlat | ValueMapper | 5 | 28.6 ms | 27.9 ms | 2.55 ms | 2.38 ms | 15 | 1.4 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdNested | Manual | 1 | 426.8 µs | 408.9 µs | 117.2 µs | 109.6 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdNested | Manual | 2 | 448.2 µs | 435.1 µs | 82.7 µs | 77.3 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdNested | Manual | 3 | 429.4 µs | 424.9 µs | 24.1 µs | 22.6 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdNested | Manual | 4 | 414.5 µs | 412.9 µs | 26.4 µs | 24.7 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdNested | Manual | 5 | 420.5 µs | 410.2 µs | 33.4 µs | 31.2 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v127 | ColdNested | ValueMapper | 1 | 31.3 ms | 29.0 ms | 5.63 ms | 5.26 ms | 15 | 7.4 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdNested | ValueMapper | 2 | 26.7 ms | 27.1 ms | 2.06 ms | 1.93 ms | 15 | 7.1 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdNested | ValueMapper | 3 | 28.3 ms | 28.8 ms | 2.49 ms | 2.33 ms | 15 | 7.1 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdNested | ValueMapper | 4 | 27.6 ms | 26.1 ms | 2.66 ms | 2.49 ms | 15 | 7.1 KB | 0.000 / 0.000 / 0.000 |
| v127 | ColdNested | ValueMapper | 5 | 26.1 ms | 25.4 ms | 2.66 ms | 2.49 ms | 15 | 7.1 KB | 0.000 / 0.000 / 0.000 |
| v127 | Concurrent | Manual | 1 | 7.33 ns | 7.34 ns | 0.30 ns | 0.90 ns | 100 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Concurrent | Manual | 2 | 5.29 ns | 5.16 ns | 0.59 ns | 0.46 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Concurrent | Manual | 3 | 5.37 ns | 5.28 ns | 0.45 ns | 0.35 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Concurrent | Manual | 4 | 5.42 ns | 5.40 ns | 0.26 ns | 0.20 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Concurrent | Manual | 5 | 5.49 ns | 5.55 ns | 0.29 ns | 0.23 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Concurrent | ValueMapper | 1 | 24.6 ns | 24.7 ns | 0.44 ns | 0.71 ns | 33 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Concurrent | ValueMapper | 2 | 17.7 ns | 17.6 ns | 0.49 ns | 0.38 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Concurrent | ValueMapper | 3 | 17.3 ns | 17.3 ns | 0.27 ns | 0.21 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Concurrent | ValueMapper | 4 | 18.0 ns | 17.9 ns | 0.41 ns | 0.30 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Concurrent | ValueMapper | 5 | 17.7 ns | 17.8 ns | 0.35 ns | 0.28 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | ConcurrentNested | Manual | 1 | 21.6 ns | 22.1 ns | 1.43 ns | 4.23 ns | 100 | 208 B | 0.017 / 0.001 / 0.000 |
| v127 | ConcurrentNested | Manual | 2 | 15.2 ns | 15.2 ns | 0.63 ns | 0.46 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| v127 | ConcurrentNested | Manual | 3 | 15.8 ns | 15.8 ns | 0.59 ns | 0.46 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v127 | ConcurrentNested | Manual | 4 | 15.6 ns | 15.6 ns | 0.94 ns | 0.73 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v127 | ConcurrentNested | Manual | 5 | 17.7 ns | 17.6 ns | 1.75 ns | 1.37 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v127 | ConcurrentNested | ValueMapper | 1 | 53.2 ns | 53.2 ns | 1.06 ns | 1.72 ns | 34 | 288 B | 0.023 / 0.000 / 0.000 |
| v127 | ConcurrentNested | ValueMapper | 2 | 52.7 ns | 52.5 ns | 2.22 ns | 1.73 ns | 12 | 288 B | 0.023 / 0.000 / 0.000 |
| v127 | ConcurrentNested | ValueMapper | 3 | 51.3 ns | 51.1 ns | 2.40 ns | 1.88 ns | 12 | 288 B | 0.023 / 0.000 / 0.000 |
| v127 | ConcurrentNested | ValueMapper | 4 | 51.0 ns | 51.1 ns | 1.17 ns | 0.85 ns | 11 | 288 B | 0.023 / 0.000 / 0.000 |
| v127 | ConcurrentNested | ValueMapper | 5 | 50.6 ns | 50.5 ns | 2.49 ns | 1.94 ns | 12 | 288 B | 0.023 / 0.000 / 0.000 |
| v127 | Custom | Manual | 1 | 13.5 ns | 13.2 ns | 0.74 ns | 2.17 ns | 99 | 48 B | 0.004 / 0.000 / 0.000 |
| v127 | Custom | Manual | 2 | 11.7 ns | 12.0 ns | 0.86 ns | 0.67 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v127 | Custom | Manual | 3 | 10.6 ns | 10.6 ns | 0.36 ns | 0.28 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v127 | Custom | Manual | 4 | 10.8 ns | 10.7 ns | 0.52 ns | 0.41 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v127 | Custom | Manual | 5 | 12.1 ns | 12.4 ns | 0.85 ns | 0.66 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v127 | Custom | ValueMapper | 1 | 59.0 ns | 55.1 ns | 4.48 ns | 13.2 ns | 100 | 48 B | 0.004 / 0.000 / 0.000 |
| v127 | Custom | ValueMapper | 2 | 51.7 ns | 51.5 ns | 0.75 ns | 0.59 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v127 | Custom | ValueMapper | 3 | 48.0 ns | 47.9 ns | 0.63 ns | 0.49 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v127 | Custom | ValueMapper | 4 | 47.4 ns | 47.3 ns | 0.94 ns | 0.68 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| v127 | Custom | ValueMapper | 5 | 49.7 ns | 49.5 ns | 2.33 ns | 1.82 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v127 | Deep | Manual | 1 | 61.7 ns | 56.5 ns | 3.48 ns | 10.0 ns | 96 | 480 B | 0.038 / 0.000 / 0.000 |
| v127 | Deep | Manual | 2 | 60.5 ns | 60.1 ns | 2.14 ns | 1.67 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| v127 | Deep | Manual | 3 | 62.9 ns | 62.3 ns | 2.02 ns | 1.46 ns | 11 | 480 B | 0.038 / 0.000 / 0.000 |
| v127 | Deep | Manual | 4 | 57.9 ns | 58.0 ns | 0.60 ns | 0.40 ns | 10 | 480 B | 0.038 / 0.000 / 0.000 |
| v127 | Deep | Manual | 5 | 58.5 ns | 58.5 ns | 1.03 ns | 0.74 ns | 11 | 480 B | 0.038 / 0.000 / 0.000 |
| v127 | Deep | ValueMapper | 1 | 541.8 ns | 491.6 ns | 60.3 ns | 176.8 ns | 99 | 640 B | 0.051 / 0.000 / 0.000 |
| v127 | Deep | ValueMapper | 2 | 415.5 ns | 414.9 ns | 74.2 ns | 57.9 ns | 12 | 640 B | 0.050 / 0.000 / 0.000 |
| v127 | Deep | ValueMapper | 3 | 467.8 ns | 467.5 ns | 3.99 ns | 2.64 ns | 10 | 640 B | 0.050 / 0.000 / 0.000 |
| v127 | Deep | ValueMapper | 4 | 457.4 ns | 474.0 ns | 50.6 ns | 39.5 ns | 12 | 640 B | 0.051 / 0.000 / 0.000 |
| v127 | Deep | ValueMapper | 5 | 446.1 ns | 471.2 ns | 67.7 ns | 52.8 ns | 12 | 640 B | 0.050 / 0.000 / 0.000 |
| v127 | Dictionary | Manual | 1 | 902.2 ns | 856.2 ns | 65.9 ns | 184.8 ns | 91 | 3.7 KB | 0.299 / 0.002 / 0.000 |
| v127 | Dictionary | Manual | 2 | 754.1 ns | 753.5 ns | 11.0 ns | 8.58 ns | 12 | 3.7 KB | 0.299 / 0.000 / 0.000 |
| v127 | Dictionary | Manual | 3 | 748.5 ns | 747.2 ns | 7.65 ns | 5.53 ns | 11 | 3.7 KB | 0.299 / 0.000 / 0.000 |
| v127 | Dictionary | Manual | 4 | 704.6 ns | 704.8 ns | 9.85 ns | 7.12 ns | 11 | 3.7 KB | 0.297 / 0.000 / 0.000 |
| v127 | Dictionary | Manual | 5 | 764.9 ns | 760.7 ns | 20.9 ns | 15.1 ns | 11 | 3.7 KB | 0.297 / 0.000 / 0.000 |
| v127 | Dictionary | ValueMapper | 1 | 88.9 ns | 86.6 ns | 7.43 ns | 21.9 ns | 100 | 192 B | 0.015 / 0.000 / 0.000 |
| v127 | Dictionary | ValueMapper | 2 | 57.1 ns | 56.3 ns | 2.86 ns | 2.23 ns | 12 | 192 B | 0.015 / 0.000 / 0.000 |
| v127 | Dictionary | ValueMapper | 3 | 54.4 ns | 54.0 ns | 1.81 ns | 1.42 ns | 12 | 192 B | 0.015 / 0.000 / 0.000 |
| v127 | Dictionary | ValueMapper | 4 | 54.9 ns | 54.9 ns | 0.61 ns | 0.41 ns | 10 | 192 B | 0.015 / 0.000 / 0.000 |
| v127 | Dictionary | ValueMapper | 5 | 60.6 ns | 57.9 ns | 7.08 ns | 5.53 ns | 12 | 192 B | 0.015 / 0.000 / 0.000 |
| v127 | Flat | Manual | 1 | 12.9 ns | 12.2 ns | 1.18 ns | 3.48 ns | 99 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Flat | Manual | 2 | 11.9 ns | 11.9 ns | 1.14 ns | 0.89 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Flat | Manual | 3 | 9.49 ns | 9.43 ns | 0.30 ns | 0.24 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Flat | Manual | 4 | 13.7 ns | 14.5 ns | 2.46 ns | 1.92 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Flat | Manual | 5 | 8.89 ns | 8.83 ns | 0.21 ns | 0.15 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Flat | ValueMapper | 1 | 97.6 ns | 94.2 ns | 3.42 ns | 9.82 ns | 95 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Flat | ValueMapper | 2 | 88.9 ns | 88.7 ns | 2.36 ns | 1.84 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Flat | ValueMapper | 3 | 84.9 ns | 84.7 ns | 3.25 ns | 2.54 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v127 | Flat | ValueMapper | 4 | 93.3 ns | 93.4 ns | 3.67 ns | 2.87 ns | 12 | 72 B | 0.005 / 0.000 / 0.000 |
| v127 | Flat | ValueMapper | 5 | 87.3 ns | 86.8 ns | 2.35 ns | 1.84 ns | 12 | 72 B | 0.005 / 0.000 / 0.000 |
| v127 | Graph10 | Manual | 1 | 1.50 µs | 1.45 µs | 63.9 ns | 186.3 ns | 98 | 8.7 KB | 0.710 / 0.019 / 0.000 |
| v127 | Graph10 | Manual | 2 | 1.42 µs | 1.42 µs | 36.0 ns | 23.8 ns | 10 | 8.7 KB | 0.707 / 0.016 / 0.000 |
| v127 | Graph10 | Manual | 3 | 1.29 µs | 1.29 µs | 16.6 ns | 13.0 ns | 12 | 8.7 KB | 0.708 / 0.016 / 0.000 |
| v127 | Graph10 | Manual | 4 | 1.39 µs | 1.37 µs | 70.7 ns | 51.1 ns | 11 | 8.7 KB | 0.708 / 0.016 / 0.000 |
| v127 | Graph10 | Manual | 5 | 1.44 µs | 1.43 µs | 59.6 ns | 43.1 ns | 11 | 8.7 KB | 0.709 / 0.017 / 0.000 |
| v127 | Graph10 | ValueMapper | 1 | 14.0 µs | 14.0 µs | 258.1 ns | 555.7 ns | 56 | 1.0 KB | 0.076 / 0.000 / 0.000 |
| v127 | Graph10 | ValueMapper | 2 | 14.0 µs | 14.1 µs | 183.1 ns | 132.4 ns | 11 | 1.0 KB | 0.057 / 0.000 / 0.000 |
| v127 | Graph10 | ValueMapper | 3 | 14.6 µs | 14.7 µs | 382.5 ns | 276.5 ns | 11 | 1.0 KB | 0.054 / 0.000 / 0.000 |
| v127 | Graph10 | ValueMapper | 4 | 13.5 µs | 13.5 µs | 86.6 ns | 57.2 ns | 10 | 1.0 KB | 0.054 / 0.000 / 0.000 |
| v127 | Graph10 | ValueMapper | 5 | 13.7 µs | 13.7 µs | 352.4 ns | 275.1 ns | 12 | 1.0 KB | 0.060 / 0.000 / 0.000 |
| v127 | Graph100 | Manual | 1 | 16.0 µs | 14.8 µs | 1.00 µs | 2.91 µs | 97 | 86.0 KB | 7.019 / 1.434 / 0.000 |
| v127 | Graph100 | Manual | 2 | 13.6 µs | 13.6 µs | 209.0 ns | 163.2 ns | 12 | 86.0 KB | 7.015 / 1.382 / 0.000 |
| v127 | Graph100 | Manual | 3 | 13.8 µs | 13.8 µs | 198.8 ns | 143.8 ns | 11 | 86.0 KB | 6.988 / 1.398 / 0.000 |
| v127 | Graph100 | Manual | 4 | 13.0 µs | 13.1 µs | 138.6 ns | 108.2 ns | 12 | 86.0 KB | 6.984 / 1.427 / 0.000 |
| v127 | Graph100 | Manual | 5 | 13.3 µs | 13.6 µs | 682.2 ns | 532.6 ns | 12 | 86.0 KB | 7.014 / 1.403 / 0.000 |
| v127 | Graph100 | ValueMapper | 1 | 15.0 µs | 14.9 µs | 304.9 ns | 824.3 ns | 85 | 1.0 KB | 0.061 / 0.000 / 0.000 |
| v127 | Graph100 | ValueMapper | 2 | 14.0 µs | 13.7 µs | 928.3 ns | 724.7 ns | 12 | 1.0 KB | 0.054 / 0.000 / 0.000 |
| v127 | Graph100 | ValueMapper | 3 | 13.8 µs | 13.8 µs | 381.8 ns | 298.1 ns | 12 | 1.0 KB | 0.055 / 0.000 / 0.000 |
| v127 | Graph100 | ValueMapper | 4 | 13.9 µs | 14.0 µs | 229.0 ns | 178.8 ns | 12 | 1.0 KB | 0.054 / 0.000 / 0.000 |
| v127 | Graph100 | ValueMapper | 5 | 13.9 µs | 13.8 µs | 193.2 ns | 150.9 ns | 12 | 1.0 KB | 0.058 / 0.000 / 0.000 |
| v127 | Graph1000 | Manual | 1 | 180.7 µs | 173.9 µs | 9.52 µs | 27.6 µs | 97 | 859.5 KB | 70.068 / 31.006 / 0.000 |
| v127 | Graph1000 | Manual | 2 | 187.4 µs | 186.6 µs | 9.78 µs | 7.64 µs | 12 | 859.5 KB | 69.767 / 30.523 / 0.000 |
| v127 | Graph1000 | Manual | 3 | 162.4 µs | 162.5 µs | 1.34 µs | 970.8 ns | 11 | 859.5 KB | 69.926 / 30.322 / 0.000 |
| v127 | Graph1000 | Manual | 4 | 164.4 µs | 164.7 µs | 2.53 µs | 1.67 µs | 10 | 859.5 KB | 69.892 / 30.242 / 0.000 |
| v127 | Graph1000 | Manual | 5 | 152.5 µs | 152.1 µs | 3.00 µs | 1.98 µs | 10 | 859.5 KB | 70.000 / 30.000 / 0.000 |
| v127 | Graph1000 | ValueMapper | 1 | 14.7 µs | 14.7 µs | 287.3 ns | 402.7 ns | 27 | 1.0 KB | 0.076 / 0.000 / 0.000 |
| v127 | Graph1000 | ValueMapper | 2 | 14.3 µs | 14.3 µs | 207.6 ns | 162.1 ns | 12 | 1.0 KB | 0.057 / 0.000 / 0.000 |
| v127 | Graph1000 | ValueMapper | 3 | 14.0 µs | 14.0 µs | 373.9 ns | 291.9 ns | 12 | 1.0 KB | 0.056 / 0.000 / 0.000 |
| v127 | Graph1000 | ValueMapper | 4 | 15.1 µs | 15.1 µs | 265.8 ns | 207.5 ns | 12 | 1.0 KB | 0.058 / 0.000 / 0.000 |
| v127 | Graph1000 | ValueMapper | 5 | 14.0 µs | 14.0 µs | 392.9 ns | 306.8 ns | 12 | 1.0 KB | 0.060 / 0.000 / 0.000 |
| v127 | Nested | Manual | 1 | 34.8 ns | 34.7 ns | 0.74 ns | 0.73 ns | 16 | 208 B | 0.017 / 0.000 / 0.000 |
| v127 | Nested | Manual | 2 | 36.3 ns | 36.4 ns | 0.64 ns | 0.50 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v127 | Nested | Manual | 3 | 32.9 ns | 32.8 ns | 0.70 ns | 0.55 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v127 | Nested | Manual | 4 | 35.4 ns | 35.4 ns | 0.94 ns | 0.73 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| v127 | Nested | Manual | 5 | 40.8 ns | 40.7 ns | 2.55 ns | 1.99 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v127 | Nested | ValueMapper | 1 | 232.8 ns | 233.8 ns | 4.86 ns | 14.3 ns | 100 | 288 B | 0.023 / 0.000 / 0.000 |
| v127 | Nested | ValueMapper | 2 | 247.8 ns | 252.1 ns | 11.6 ns | 9.07 ns | 12 | 288 B | 0.022 / 0.000 / 0.000 |
| v127 | Nested | ValueMapper | 3 | 236.3 ns | 238.1 ns | 8.44 ns | 6.59 ns | 12 | 288 B | 0.023 / 0.000 / 0.000 |
| v127 | Nested | ValueMapper | 4 | 226.2 ns | 232.1 ns | 12.9 ns | 10.0 ns | 12 | 288 B | 0.022 / 0.000 / 0.000 |
| v127 | Nested | ValueMapper | 5 | 226.4 ns | 231.6 ns | 13.7 ns | 10.7 ns | 12 | 288 B | 0.023 / 0.000 / 0.000 |
| v130 | Array | Manual | 1 | 1.03 µs | 1.03 µs | 19.5 ns | 15.2 ns | 12 | 7.8 KB | 0.636 / 0.017 / 0.000 |
| v130 | Array | Manual | 2 | 1.07 µs | 1.07 µs | 26.3 ns | 20.5 ns | 12 | 7.8 KB | 0.637 / 0.017 / 0.000 |
| v130 | Array | Manual | 3 | 971.7 ns | 969.6 ns | 16.0 ns | 11.5 ns | 11 | 7.8 KB | 0.638 / 0.016 / 0.000 |
| v130 | Array | Manual | 4 | 1.12 µs | 1.13 µs | 42.7 ns | 33.3 ns | 12 | 7.8 KB | 0.639 / 0.019 / 0.000 |
| v130 | Array | Manual | 5 | 1.11 µs | 1.09 µs | 37.3 ns | 29.1 ns | 12 | 7.8 KB | 0.639 / 0.018 / 0.000 |
| v130 | Array | ValueMapper | 1 | 1.27 µs | 1.27 µs | 22.5 ns | 17.6 ns | 12 | 8.7 KB | 0.709 / 0.000 / 0.000 |
| v130 | Array | ValueMapper | 2 | 1.25 µs | 1.23 µs | 61.9 ns | 48.3 ns | 12 | 8.7 KB | 0.709 / 0.000 / 0.000 |
| v130 | Array | ValueMapper | 3 | 1.36 µs | 1.37 µs | 69.5 ns | 54.2 ns | 12 | 8.7 KB | 0.712 / 0.000 / 0.000 |
| v130 | Array | ValueMapper | 4 | 1.22 µs | 1.22 µs | 20.1 ns | 14.6 ns | 11 | 8.7 KB | 0.709 / 0.000 / 0.000 |
| v130 | Array | ValueMapper | 5 | 1.25 µs | 1.24 µs | 64.5 ns | 46.6 ns | 11 | 8.7 KB | 0.709 / 0.000 / 0.000 |
| v130 | Bulk100 | Manual | 1 | 1.24 µs | 1.26 µs | 89.9 ns | 70.2 ns | 12 | 7.9 KB | 0.638 / 0.015 / 0.000 |
| v130 | Bulk100 | Manual | 2 | 1.13 µs | 1.13 µs | 25.1 ns | 18.1 ns | 11 | 7.9 KB | 0.640 / 0.018 / 0.000 |
| v130 | Bulk100 | Manual | 3 | 1.18 µs | 1.18 µs | 15.5 ns | 10.2 ns | 10 | 7.9 KB | 0.641 / 0.015 / 0.000 |
| v130 | Bulk100 | Manual | 4 | 1.17 µs | 1.16 µs | 18.8 ns | 14.7 ns | 12 | 7.9 KB | 0.641 / 0.018 / 0.000 |
| v130 | Bulk100 | Manual | 5 | 1.19 µs | 1.19 µs | 22.1 ns | 17.3 ns | 12 | 7.9 KB | 0.642 / 0.018 / 0.000 |
| v130 | Bulk100 | ValueMapper_MapList_Parallel | 1 | 1.22 µs | 1.21 µs | 61.2 ns | 44.2 ns | 11 | 8.7 KB | 0.710 / 0.019 / 0.000 |
| v130 | Bulk100 | ValueMapper_MapList_Parallel | 2 | 1.19 µs | 1.19 µs | 23.2 ns | 16.8 ns | 11 | 8.7 KB | 0.710 / 0.019 / 0.000 |
| v130 | Bulk100 | ValueMapper_MapList_Parallel | 3 | 1.17 µs | 1.17 µs | 16.6 ns | 13.0 ns | 12 | 8.7 KB | 0.711 / 0.019 / 0.000 |
| v130 | Bulk100 | ValueMapper_MapList_Parallel | 4 | 1.15 µs | 1.14 µs | 16.6 ns | 12.0 ns | 11 | 8.7 KB | 0.711 / 0.023 / 0.000 |
| v130 | Bulk100 | ValueMapper_MapList_Parallel | 5 | 1.25 µs | 1.24 µs | 56.8 ns | 44.4 ns | 12 | 8.7 KB | 0.712 / 0.020 / 0.000 |
| v130 | Bulk1000 | Manual | 1 | 12.1 µs | 12.1 µs | 216.7 ns | 169.2 ns | 12 | 78.2 KB | 6.377 / 1.176 / 0.000 |
| v130 | Bulk1000 | Manual | 2 | 11.2 µs | 11.3 µs | 323.0 ns | 233.6 ns | 11 | 78.2 KB | 6.371 / 1.211 / 0.000 |
| v130 | Bulk1000 | Manual | 3 | 11.6 µs | 11.6 µs | 422.7 ns | 330.0 ns | 12 | 78.2 KB | 6.377 / 1.179 / 0.000 |
| v130 | Bulk1000 | Manual | 4 | 11.1 µs | 11.2 µs | 157.4 ns | 122.9 ns | 12 | 78.2 KB | 6.352 / 1.199 / 0.000 |
| v130 | Bulk1000 | Manual | 5 | 11.5 µs | 11.5 µs | 390.3 ns | 304.7 ns | 12 | 78.2 KB | 6.352 / 1.199 / 0.000 |
| v130 | Bulk1000 | ValueMapper_MapList_Parallel | 1 | 11.7 µs | 11.5 µs | 407.4 ns | 318.0 ns | 12 | 86.1 KB | 7.002 / 1.372 / 0.000 |
| v130 | Bulk1000 | ValueMapper_MapList_Parallel | 2 | 13.1 µs | 13.0 µs | 829.0 ns | 647.3 ns | 12 | 86.1 KB | 6.979 / 1.396 / 0.000 |
| v130 | Bulk1000 | ValueMapper_MapList_Parallel | 3 | 11.9 µs | 11.8 µs | 464.2 ns | 362.4 ns | 12 | 86.1 KB | 6.985 / 1.370 / 0.000 |
| v130 | Bulk1000 | ValueMapper_MapList_Parallel | 4 | 11.1 µs | 11.1 µs | 208.1 ns | 162.5 ns | 12 | 86.1 KB | 6.989 / 1.389 / 0.000 |
| v130 | Bulk1000 | ValueMapper_MapList_Parallel | 5 | 12.1 µs | 12.0 µs | 280.0 ns | 218.6 ns | 12 | 86.1 KB | 6.997 / 1.380 / 0.000 |
| v130 | Bulk10000 | Manual | 1 | 133.3 µs | 132.3 µs | 3.15 µs | 2.46 µs | 12 | 781.3 KB | 63.559 / 23.835 / 0.000 |
| v130 | Bulk10000 | Manual | 2 | 133.0 µs | 132.3 µs | 1.90 µs | 1.37 µs | 11 | 781.3 KB | 63.550 / 24.160 / 0.000 |
| v130 | Bulk10000 | Manual | 3 | 125.3 µs | 125.4 µs | 1.22 µs | 951.3 ns | 12 | 781.3 KB | 63.533 / 24.277 / 0.000 |
| v130 | Bulk10000 | Manual | 4 | 138.5 µs | 137.8 µs | 2.28 µs | 1.65 µs | 11 | 781.3 KB | 63.606 / 24.336 / 0.000 |
| v130 | Bulk10000 | Manual | 5 | 145.6 µs | 142.7 µs | 6.81 µs | 5.31 µs | 12 | 781.3 KB | 63.606 / 24.336 / 0.000 |
| v130 | Bulk10000 | ValueMapper_MapList_Parallel | 1 | 104.2 µs | 104.2 µs | 1.61 µs | 1.07 µs | 10 | 940.5 KB | 77.351 / 40.223 / 0.000 |
| v130 | Bulk10000 | ValueMapper_MapList_Parallel | 2 | 113.1 µs | 112.9 µs | 4.48 µs | 3.50 µs | 12 | 940.6 KB | 77.055 / 40.668 / 0.000 |
| v130 | Bulk10000 | ValueMapper_MapList_Parallel | 3 | 108.2 µs | 108.1 µs | 1.73 µs | 1.25 µs | 11 | 940.6 KB | 77.110 / 40.990 / 0.000 |
| v130 | Bulk10000 | ValueMapper_MapList_Parallel | 4 | 119.3 µs | 119.3 µs | 1.60 µs | 1.25 µs | 12 | 940.6 KB | 76.868 / 39.511 / 0.000 |
| v130 | Bulk10000 | ValueMapper_MapList_Parallel | 5 | 110.6 µs | 110.6 µs | 1.57 µs | 1.23 µs | 12 | 940.6 KB | 77.381 / 41.241 / 0.000 |
| v130 | ColdConcurrent | Manual | 1 | 9.83 ms | 9.72 ms | 444.5 µs | 415.8 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| v130 | ColdConcurrent | Manual | 2 | 10.2 ms | 10.1 ms | 704.4 µs | 658.9 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| v130 | ColdConcurrent | Manual | 3 | 9.49 ms | 9.45 ms | 586.7 µs | 548.8 µs | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| v130 | ColdConcurrent | Manual | 4 | 10.1 ms | 9.83 ms | 1.20 ms | 1.12 ms | 15 | 3.3 KB | 0.000 / 0.000 / 0.000 |
| v130 | ColdConcurrent | Manual | 5 | 9.58 ms | 9.60 ms | 1.08 ms | 1.01 ms | 15 | 3.4 KB | 0.000 / 0.000 / 0.000 |
| v130 | ColdConcurrent | ValueMapper | 1 | 31.7 ms | 31.5 ms | 1.70 ms | 1.59 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| v130 | ColdConcurrent | ValueMapper | 2 | 37.4 ms | 29.4 ms | 33.8 ms | 31.6 ms | 15 | 3.3 KB | 0.000 / 0.000 / 0.000 |
| v130 | ColdConcurrent | ValueMapper | 3 | 41.2 ms | 30.2 ms | 42.9 ms | 40.2 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| v130 | ColdConcurrent | ValueMapper | 4 | 42.3 ms | 34.1 ms | 32.5 ms | 30.4 ms | 15 | 3.4 KB | 0.000 / 0.000 / 0.000 |
| v130 | ColdConcurrent | ValueMapper | 5 | 49.4 ms | 34.8 ms | 55.6 ms | 52.0 ms | 15 | 3.6 KB | 0.000 / 0.000 / 0.000 |
| v130 | ColdCustom | Manual | 1 | 303.9 µs | 297.2 µs | 23.9 µs | 22.4 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdCustom | Manual | 2 | 294.3 µs | 294.4 µs | 14.3 µs | 13.4 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdCustom | Manual | 3 | 286.7 µs | 278.0 µs | 30.1 µs | 28.1 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdCustom | Manual | 4 | 309.5 µs | 290.9 µs | 49.3 µs | 46.1 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdCustom | Manual | 5 | 371.2 µs | 382.6 µs | 104.3 µs | 97.5 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdCustom | ValueMapper | 1 | 22.4 ms | 22.3 ms | 499.8 µs | 467.5 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdCustom | ValueMapper | 2 | 22.2 ms | 22.0 ms | 648.9 µs | 607.0 µs | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdCustom | ValueMapper | 3 | 23.7 ms | 22.9 ms | 3.16 ms | 2.96 ms | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdCustom | ValueMapper | 4 | 23.8 ms | 22.9 ms | 2.02 ms | 1.89 ms | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdCustom | ValueMapper | 5 | 25.0 ms | 24.1 ms | 2.67 ms | 2.49 ms | 15 | 448 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdFlat | Manual | 1 | 393.1 µs | 391.3 µs | 16.2 µs | 15.2 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdFlat | Manual | 2 | 401.7 µs | 398.8 µs | 19.2 µs | 18.0 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdFlat | Manual | 3 | 412.5 µs | 415.6 µs | 61.2 µs | 57.3 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdFlat | Manual | 4 | 525.5 µs | 491.0 µs | 167.6 µs | 156.7 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdFlat | Manual | 5 | 388.8 µs | 381.0 µs | 34.7 µs | 32.5 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdFlat | ValueMapper | 1 | 21.9 ms | 21.9 ms | 515.5 µs | 482.2 µs | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdFlat | ValueMapper | 2 | 24.0 ms | 23.8 ms | 1.93 ms | 1.81 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdFlat | ValueMapper | 3 | 25.2 ms | 24.8 ms | 2.48 ms | 2.32 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdFlat | ValueMapper | 4 | 27.4 ms | 27.8 ms | 3.79 ms | 3.54 ms | 15 | 472 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdFlat | ValueMapper | 5 | 23.5 ms | 23.0 ms | 2.58 ms | 2.42 ms | 15 | 184 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdNested | Manual | 1 | 412.2 µs | 411.6 µs | 16.0 µs | 15.0 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdNested | Manual | 2 | 479.4 µs | 428.9 µs | 104.9 µs | 98.2 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdNested | Manual | 3 | 507.0 µs | 485.0 µs | 81.3 µs | 76.1 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdNested | Manual | 4 | 414.6 µs | 408.9 µs | 34.2 µs | 32.0 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdNested | Manual | 5 | 473.2 µs | 489.6 µs | 159.0 µs | 148.7 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdNested | ValueMapper | 1 | 26.4 ms | 26.4 ms | 692.9 µs | 648.1 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdNested | ValueMapper | 2 | 32.7 ms | 31.7 ms | 3.62 ms | 3.39 ms | 15 | 272 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdNested | ValueMapper | 3 | 28.1 ms | 26.9 ms | 2.92 ms | 2.73 ms | 15 | 272 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdNested | ValueMapper | 4 | 27.5 ms | 27.5 ms | 883.0 µs | 826.0 µs | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v130 | ColdNested | ValueMapper | 5 | 27.7 ms | 26.2 ms | 4.34 ms | 4.06 ms | 15 | 608 B | 0.000 / 0.000 / 0.000 |
| v130 | Concurrent | Manual | 1 | 5.35 ns | 5.33 ns | 0.27 ns | 0.21 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Concurrent | Manual | 2 | 5.55 ns | 5.64 ns | 0.28 ns | 0.22 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Concurrent | Manual | 3 | 5.41 ns | 5.47 ns | 0.35 ns | 0.28 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Concurrent | Manual | 4 | 5.28 ns | 5.18 ns | 0.40 ns | 0.31 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Concurrent | Manual | 5 | 5.10 ns | 5.01 ns | 0.41 ns | 0.32 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Concurrent | ValueMapper | 1 | 5.52 ns | 5.57 ns | 0.29 ns | 0.23 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Concurrent | ValueMapper | 2 | 5.44 ns | 5.36 ns | 0.45 ns | 0.35 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Concurrent | ValueMapper | 3 | 5.66 ns | 5.69 ns | 0.16 ns | 0.12 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Concurrent | ValueMapper | 4 | 5.51 ns | 5.52 ns | 0.20 ns | 0.16 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Concurrent | ValueMapper | 5 | 5.20 ns | 5.21 ns | 0.26 ns | 0.20 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | ConcurrentNested | Manual | 1 | 15.8 ns | 15.5 ns | 0.87 ns | 0.68 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | ConcurrentNested | Manual | 2 | 16.2 ns | 16.2 ns | 0.49 ns | 0.38 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | ConcurrentNested | Manual | 3 | 15.2 ns | 15.0 ns | 0.83 ns | 0.65 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | ConcurrentNested | Manual | 4 | 15.4 ns | 15.5 ns | 0.74 ns | 0.58 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | ConcurrentNested | Manual | 5 | 14.9 ns | 14.9 ns | 0.77 ns | 0.60 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | ConcurrentNested | ValueMapper | 1 | 16.2 ns | 16.4 ns | 0.69 ns | 0.50 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | ConcurrentNested | ValueMapper | 2 | 15.3 ns | 14.8 ns | 0.89 ns | 0.70 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | ConcurrentNested | ValueMapper | 3 | 16.0 ns | 16.2 ns | 1.04 ns | 0.81 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | ConcurrentNested | ValueMapper | 4 | 15.1 ns | 15.2 ns | 0.76 ns | 0.60 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | ConcurrentNested | ValueMapper | 5 | 16.3 ns | 16.3 ns | 1.22 ns | 0.95 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | Custom | Manual | 1 | 11.2 ns | 11.1 ns | 0.32 ns | 0.25 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v130 | Custom | Manual | 2 | 12.4 ns | 12.5 ns | 0.56 ns | 0.44 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v130 | Custom | Manual | 3 | 10.3 ns | 10.2 ns | 0.19 ns | 0.13 ns | 10 | 48 B | 0.004 / 0.000 / 0.000 |
| v130 | Custom | Manual | 4 | 9.40 ns | 9.37 ns | 0.13 ns | 0.10 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| v130 | Custom | Manual | 5 | 9.82 ns | 9.78 ns | 0.47 ns | 0.34 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| v130 | Custom | ValueMapper | 1 | 12.0 ns | 11.9 ns | 0.22 ns | 0.17 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v130 | Custom | ValueMapper | 2 | 11.7 ns | 11.8 ns | 0.33 ns | 0.24 ns | 11 | 48 B | 0.004 / 0.000 / 0.000 |
| v130 | Custom | ValueMapper | 3 | 11.4 ns | 11.4 ns | 0.34 ns | 0.26 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v130 | Custom | ValueMapper | 4 | 11.5 ns | 11.4 ns | 0.48 ns | 0.37 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v130 | Custom | ValueMapper | 5 | 12.2 ns | 12.4 ns | 1.23 ns | 0.96 ns | 12 | 48 B | 0.004 / 0.000 / 0.000 |
| v130 | Deep | Manual | 1 | 57.0 ns | 56.9 ns | 1.13 ns | 0.88 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| v130 | Deep | Manual | 2 | 58.0 ns | 57.9 ns | 1.46 ns | 1.06 ns | 11 | 480 B | 0.038 / 0.000 / 0.000 |
| v130 | Deep | Manual | 3 | 54.3 ns | 54.3 ns | 0.82 ns | 0.54 ns | 10 | 480 B | 0.038 / 0.000 / 0.000 |
| v130 | Deep | Manual | 4 | 62.8 ns | 63.4 ns | 3.34 ns | 2.61 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| v130 | Deep | Manual | 5 | 56.6 ns | 56.6 ns | 0.81 ns | 0.63 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| v130 | Deep | ValueMapper | 1 | 60.4 ns | 60.5 ns | 0.89 ns | 0.59 ns | 10 | 480 B | 0.038 / 0.000 / 0.000 |
| v130 | Deep | ValueMapper | 2 | 60.8 ns | 60.8 ns | 0.93 ns | 0.72 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| v130 | Deep | ValueMapper | 3 | 60.5 ns | 59.7 ns | 2.92 ns | 2.28 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| v130 | Deep | ValueMapper | 4 | 62.2 ns | 61.9 ns | 2.42 ns | 1.89 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| v130 | Deep | ValueMapper | 5 | 61.9 ns | 61.9 ns | 1.28 ns | 1.00 ns | 12 | 480 B | 0.038 / 0.000 / 0.000 |
| v130 | Dictionary | Manual | 1 | 899.7 ns | 871.5 ns | 69.3 ns | 54.1 ns | 12 | 3.7 KB | 0.297 / 0.000 / 0.000 |
| v130 | Dictionary | Manual | 2 | 721.4 ns | 721.3 ns | 7.77 ns | 5.14 ns | 10 | 3.7 KB | 0.299 / 0.000 / 0.000 |
| v130 | Dictionary | Manual | 3 | 727.4 ns | 712.1 ns | 43.5 ns | 34.0 ns | 12 | 3.7 KB | 0.297 / 0.000 / 0.000 |
| v130 | Dictionary | Manual | 4 | 908.7 ns | 902.0 ns | 32.5 ns | 23.5 ns | 11 | 3.7 KB | 0.299 / 0.000 / 0.000 |
| v130 | Dictionary | Manual | 5 | 753.8 ns | 755.8 ns | 9.44 ns | 6.83 ns | 11 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| v130 | Dictionary | ValueMapper | 1 | 743.7 ns | 743.2 ns | 25.3 ns | 19.8 ns | 12 | 3.7 KB | 0.297 / 0.000 / 0.000 |
| v130 | Dictionary | ValueMapper | 2 | 723.8 ns | 723.0 ns | 9.29 ns | 7.25 ns | 12 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| v130 | Dictionary | ValueMapper | 3 | 714.4 ns | 715.2 ns | 8.01 ns | 5.79 ns | 11 | 3.7 KB | 0.300 / 0.000 / 0.000 |
| v130 | Dictionary | ValueMapper | 4 | 853.2 ns | 876.2 ns | 69.0 ns | 53.9 ns | 12 | 3.7 KB | 0.297 / 0.000 / 0.000 |
| v130 | Dictionary | ValueMapper | 5 | 754.9 ns | 753.8 ns | 6.65 ns | 4.81 ns | 11 | 3.7 KB | 0.298 / 0.000 / 0.000 |
| v130 | Flat | Manual | 1 | 9.51 ns | 9.53 ns | 0.29 ns | 0.22 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Flat | Manual | 2 | 9.35 ns | 9.33 ns | 0.12 ns | 0.08 ns | 10 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Flat | Manual | 3 | 9.99 ns | 10.1 ns | 0.33 ns | 0.26 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Flat | Manual | 4 | 9.48 ns | 9.53 ns | 0.38 ns | 0.28 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Flat | Manual | 5 | 10.2 ns | 10.3 ns | 0.43 ns | 0.34 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Flat | ValueMapper | 1 | 12.4 ns | 12.4 ns | 0.28 ns | 0.22 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Flat | ValueMapper | 2 | 12.7 ns | 12.6 ns | 1.28 ns | 1.00 ns | 12 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Flat | ValueMapper | 3 | 11.1 ns | 11.1 ns | 0.23 ns | 0.16 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Flat | ValueMapper | 4 | 10.8 ns | 10.8 ns | 0.18 ns | 0.13 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Flat | ValueMapper | 5 | 10.5 ns | 10.5 ns | 0.23 ns | 0.17 ns | 11 | 72 B | 0.006 / 0.000 / 0.000 |
| v130 | Graph10 | Manual | 1 | 1.37 µs | 1.37 µs | 48.7 ns | 38.0 ns | 12 | 8.7 KB | 0.707 / 0.017 / 0.000 |
| v130 | Graph10 | Manual | 2 | 1.33 µs | 1.33 µs | 17.5 ns | 13.7 ns | 12 | 8.7 KB | 0.705 / 0.017 / 0.000 |
| v130 | Graph10 | Manual | 3 | 1.27 µs | 1.28 µs | 13.6 ns | 9.82 ns | 11 | 8.7 KB | 0.708 / 0.015 / 0.000 |
| v130 | Graph10 | Manual | 4 | 1.42 µs | 1.37 µs | 173.2 ns | 135.2 ns | 12 | 8.7 KB | 0.710 / 0.015 / 0.000 |
| v130 | Graph10 | Manual | 5 | 1.37 µs | 1.36 µs | 61.2 ns | 47.8 ns | 12 | 8.7 KB | 0.708 / 0.016 / 0.000 |
| v130 | Graph10 | ValueMapper | 1 | 11.1 µs | 11.1 µs | 266.2 ns | 207.8 ns | 12 | 8.7 KB | 0.680 / 0.000 / 0.000 |
| v130 | Graph10 | ValueMapper | 2 | 11.1 µs | 11.1 µs | 100.8 ns | 78.7 ns | 12 | 8.7 KB | 0.671 / 0.000 / 0.000 |
| v130 | Graph10 | ValueMapper | 3 | 11.5 µs | 11.5 µs | 243.8 ns | 176.3 ns | 11 | 8.7 KB | 0.695 / 0.000 / 0.000 |
| v130 | Graph10 | ValueMapper | 4 | 11.8 µs | 11.8 µs | 289.4 ns | 226.0 ns | 12 | 8.7 KB | 0.691 / 0.000 / 0.000 |
| v130 | Graph10 | ValueMapper | 5 | 10.4 µs | 10.3 µs | 133.3 ns | 96.4 ns | 11 | 8.7 KB | 0.678 / 0.000 / 0.000 |
| v130 | Graph100 | Manual | 1 | 13.6 µs | 13.6 µs | 116.8 ns | 84.5 ns | 11 | 86.0 KB | 7.004 / 1.390 / 0.000 |
| v130 | Graph100 | Manual | 2 | 13.6 µs | 13.7 µs | 328.0 ns | 256.0 ns | 12 | 86.0 KB | 7.010 / 1.402 / 0.000 |
| v130 | Graph100 | Manual | 3 | 13.9 µs | 13.9 µs | 193.5 ns | 139.9 ns | 11 | 86.0 KB | 6.987 / 1.430 / 0.000 |
| v130 | Graph100 | Manual | 4 | 14.5 µs | 14.5 µs | 256.1 ns | 199.9 ns | 12 | 86.0 KB | 7.003 / 1.401 / 0.000 |
| v130 | Graph100 | Manual | 5 | 13.5 µs | 13.5 µs | 468.6 ns | 365.9 ns | 12 | 86.0 KB | 7.000 / 1.390 / 0.000 |
| v130 | Graph100 | ValueMapper | 1 | 143.7 µs | 145.8 µs | 5.95 µs | 4.64 µs | 12 | 216.2 KB | 17.262 / 4.167 / 0.000 |
| v130 | Graph100 | ValueMapper | 2 | 124.4 µs | 124.4 µs | 1.21 µs | 875.3 ns | 11 | 216.2 KB | 17.276 / 4.573 / 0.000 |
| v130 | Graph100 | ValueMapper | 3 | 141.9 µs | 138.7 µs | 8.73 µs | 6.82 µs | 12 | 216.2 KB | 15.625 / 3.125 / 0.000 |
| v130 | Graph100 | ValueMapper | 4 | 132.7 µs | 132.3 µs | 4.64 µs | 3.62 µs | 12 | 216.2 KB | 17.241 / 4.310 / 0.000 |
| v130 | Graph100 | ValueMapper | 5 | 144.3 µs | 144.0 µs | 3.06 µs | 2.39 µs | 12 | 216.2 KB | 17.479 / 4.767 / 0.000 |
| v130 | Graph1000 | Manual | 1 | 159.4 µs | 159.8 µs | 5.92 µs | 4.62 µs | 12 | 859.5 KB | 70.139 / 30.556 / 0.000 |
| v130 | Graph1000 | Manual | 2 | 153.0 µs | 153.0 µs | 1.78 µs | 1.39 µs | 12 | 859.5 KB | 69.853 / 30.025 / 0.000 |
| v130 | Graph1000 | Manual | 3 | 156.8 µs | 156.8 µs | 1.26 µs | 913.0 ns | 11 | 859.5 KB | 70.076 / 30.303 / 0.000 |
| v130 | Graph1000 | Manual | 4 | 158.7 µs | 158.8 µs | 2.44 µs | 1.61 µs | 10 | 859.5 KB | 69.588 / 30.284 / 0.000 |
| v130 | Graph1000 | Manual | 5 | 166.0 µs | 166.0 µs | 4.31 µs | 3.36 µs | 12 | 859.5 KB | 70.139 / 30.556 / 0.000 |
| v130 | Graph1000 | ValueMapper | 1 | 1.76 ms | 1.76 ms | 26.7 µs | 20.8 µs | 12 | 2.03 MB | 218.750 / 218.750 / 218.750 |
| v130 | Graph1000 | ValueMapper | 2 | 1.78 ms | 1.77 ms | 24.4 µs | 17.6 µs | 11 | 2.03 MB | 215.278 / 215.278 / 215.278 |
| v130 | Graph1000 | ValueMapper | 3 | 1.91 ms | 1.86 ms | 118.4 µs | 92.4 µs | 12 | 2.03 MB | 218.750 / 218.750 / 218.750 |
| v130 | Graph1000 | ValueMapper | 4 | 1.97 ms | 1.95 ms | 74.4 µs | 58.1 µs | 12 | 2.03 MB | 218.750 / 218.750 / 218.750 |
| v130 | Graph1000 | ValueMapper | 5 | 1.94 ms | 1.94 ms | 18.1 µs | 12.0 µs | 10 | 2.03 MB | 218.750 / 218.750 / 218.750 |
| v130 | Nested | Manual | 1 | 32.8 ns | 32.1 ns | 2.42 ns | 1.89 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | Nested | Manual | 2 | 41.1 ns | 41.5 ns | 3.04 ns | 2.37 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | Nested | Manual | 3 | 30.5 ns | 30.5 ns | 0.34 ns | 0.27 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | Nested | Manual | 4 | 32.9 ns | 32.8 ns | 0.40 ns | 0.31 ns | 12 | 208 B | 0.016 / 0.000 / 0.000 |
| v130 | Nested | Manual | 5 | 35.8 ns | 35.7 ns | 0.84 ns | 0.61 ns | 11 | 208 B | 0.016 / 0.000 / 0.000 |
| v130 | Nested | ValueMapper | 1 | 41.7 ns | 41.7 ns | 0.44 ns | 0.32 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | Nested | ValueMapper | 2 | 37.0 ns | 36.8 ns | 1.21 ns | 0.88 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | Nested | ValueMapper | 3 | 39.1 ns | 39.2 ns | 1.01 ns | 0.73 ns | 11 | 208 B | 0.016 / 0.000 / 0.000 |
| v130 | Nested | ValueMapper | 4 | 39.0 ns | 38.9 ns | 0.48 ns | 0.34 ns | 11 | 208 B | 0.017 / 0.000 / 0.000 |
| v130 | Nested | ValueMapper | 5 | 42.7 ns | 43.3 ns | 3.06 ns | 2.39 ns | 12 | 208 B | 0.017 / 0.000 / 0.000 |

## Variability

Largest differences between runs: libraries Nullable MapsterGenerated 95%; libraries Bulk10000 AutoMapper 91%; libraries Nullable Mapperly 90%; libraries Deep Mapster 73%; libraries Nullable Mapster 67%; libraries ColdCustom MapsterGenerated 64%; v127 Dictionary ValueMapper 63%; libraries Order Manual 62%.

The identical hand-written code measured 0.92× to 1.15× as long in the 1.2.7 suite as in the libraries suite (median 1.03×). Differences of that size between suites are noise.

## Limitations

- One machine, one runtime (.NET 8). No ARM, Linux or Native AOT measurements.
- Small example models; no I/O.
- ValueMapper `MapList` uses several threads for large lists, so its elapsed time is not its processor time.
- First-use figures vary much more than warm figures.
