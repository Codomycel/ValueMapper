# Benchmark summary

For readers who want the result without the statistics. The figures behind it are in the [technical report](technical.md).

## What was measured

How long one copy takes and how much memory it uses, for typical jobs, using ValueMapper, Mapperly, Mapster and AutoMapper, and code written by hand. Every library had to produce the same result. Each measurement was repeated in 3 to 5 separate rounds on one computer. Shorter bars are better.

ValueMapper can work in two ways: *generated*, where the mapping code is written while the application is built, and *runtime*, where it is prepared on first use. "1.4 preview" is version 1.4.0-preview.1: "generated" uses its source generator, "runtime" does not. 1.3.0, the stable package, and 1.2.7 have no source generator.

Times are tiny: a nanosecond (ns) is a billionth of a second and a microsecond (µs) a millionth. The difference matters when an application copies very many objects.

## The short answer

Against the fastest other library in each of 22 scenarios, ValueMapper's generated mapping is faster in 3, equivalent in 1, slower in 10 and not conclusively different in 8.

Memory: generated mapping allocates no more than the leanest other library in 14 of 18 scenarios; more in Object graph: 1,000 orders (1.99 MB against 859.5 KB), Bulk: 100 objects (8.7 KB against 7.9 KB), Bulk: 1,000 objects (86.1 KB against 78.2 KB), Bulk: 10,000 objects (940.6 KB against 781.3 KB).

Against 1.2.7, the generated mapping is faster in 14 of 15 comparable scenarios, slower in 1 and not clearly different in 0.

Hand-written code is the reference. For lists of objects that contain further objects, ValueMapper takes much longer than the others because it keeps an object that appears twice in the source as one object in the copy; the other libraries and the hand-written code copy it twice.

First-use figures time the first mapping call only. Generated code also registers itself when the application starts, which is not in them.

## ValueMapper in each scenario

| Scenario | ValueMapper (generated) | Fastest other library | Difference | Speed rank | Memory rank |
|---|---|---|---|---|---|
| Simple object | 9.21 ns | Mapperly | ValueMapper is faster | 1st of 8 | joint 1st |
| Renamed and ignored properties | 10.4 ns | Mapster build-time | 7% longer, not conclusive | 2nd of 8 | joint 1st |
| Nullable values | 5.55 ns | Mapperly | ValueMapper is faster | 1st of 6 | joint 1st |
| Nested objects | 38.1 ns | Mapster build-time | 10% longer, not conclusive | 4th of 8 | joint 1st |
| Deeply nested objects | 58.0 ns | Mapster build-time | equivalent | joint 1st of 8 | joint 1st |
| Order with lines | 200.4 ns | Mapster build-time | 67% longer | 5th of 6 | joint 1st |
| Object graph: 10 orders | 10.8 µs | Mapster build-time | 8.3× as long | 6th of 7 | joint 1st |
| Object graph: 100 orders | 105.1 µs | Mapster build-time | 7.6× as long | 5th of 7 | joint 1st |
| Object graph: 1,000 orders | 2.17 ms | Mapster build-time | 13.2× as long | 6th of 7 | 6th |
| Collections | 273.4 ns | Mapster build-time | 6% longer | 2nd of 6 | joint 1st |
| Array of objects | 1.18 µs | Mapperly | 12% longer | 3rd of 8 | joint 1st |
| Dictionaries | 806.0 ns | Mapperly | 7% longer, not conclusive | 4th of 8 | joint 2nd |
| Type conversions | 33.1 ns | Mapster build-time | 9% longer | 3rd of 6 | joint 1st |
| Bulk: 100 objects | 1.33 µs | Mapster build-time | 19% longer | 5th of 8 | joint 5th |
| Bulk: 1,000 objects | 11.9 µs | Mapster build-time | 8% longer | 3rd of 8 | joint 4th |
| Bulk: 10,000 objects | 114.7 µs | Mapster build-time | ValueMapper is faster | 2nd of 8 | 6th |
| Concurrent use | 5.38 ns | Mapster | lower mean, not conclusive | 1st of 8 | joint 1st |
| First use: simple object | 479.5 µs | Mapperly | 13% longer, not conclusive | 2nd of 8 | not measured |
| First use: nested object | 586.0 µs | Mapperly | 18% longer | 2nd of 8 | not measured |
| Concurrent use: nested | 17.1 ns | Mapster build-time | 7% longer, not conclusive | 5th of 8 | joint 1st |
| First use: renamed and ignored | 350.9 µs | Mapperly | 4% longer, not conclusive | 2nd of 8 | not measured |
| First use: all cores at once | 10.9 ms | Mapperly | 4% longer, not conclusive | 3rd of 8 | not measured |

Equivalent means the runs show a difference within 3%. A position is shared (joint) only then. Bulk figures for ValueMapper use several processor cores for large lists; the others use one.

## Improvement over version 1.2.7

| Scenario | 1.2.7 | 1.3.0 | New, runtime | New, generated | Generated against 1.2.7 |
|---|---|---|---|---|---|
| Simple object | 90.4 ns | 11.5 ns | 10.6 ns | 9.21 ns | 9.8× faster |
| Renamed and ignored properties | 51.2 ns | 11.8 ns | 12.4 ns | 10.4 ns | 4.9× faster |
| Nullable values | not comparable | – | 6.77 ns | 5.55 ns | newly correct |
| Nested objects | 233.9 ns | 39.9 ns | 40.7 ns | 38.1 ns | 6.1× faster |
| Deeply nested objects | 465.7 ns | 61.2 ns | 69.6 ns | 58.0 ns | 8.0× faster |
| Order with lines | not comparable | – | 184.4 ns | 200.4 ns | newly correct |
| Object graph: 10 orders | not comparable | 11.1 µs | 9.95 µs | 10.8 µs | newly correct |
| Object graph: 100 orders | not comparable | 137.4 µs | 106.5 µs | 105.1 µs | newly correct |
| Object graph: 1,000 orders | not comparable | 1.87 ms | 2.18 ms | 2.17 ms | newly correct |
| Collections | not comparable | – | 379.1 ns | 273.4 ns | newly correct |
| Array of objects * | 8.67 µs | 1.27 µs | 1.25 µs | 1.18 µs | 7.4× faster |
| Dictionaries * | 63.2 ns | 758.0 ns | 813.5 ns | 806.0 ns | 12.8× slower |
| Type conversions | not comparable | – | 34.4 ns | 33.1 ns | newly correct |
| Bulk: 100 objects | 8.86 µs | 1.20 µs | 1.38 µs | 1.33 µs | 6.6× faster |
| Bulk: 1,000 objects | 31.1 µs | 12.0 µs | 12.9 µs | 11.9 µs | 2.6× faster |
| Bulk: 10,000 objects | 263.2 µs | 111.1 µs | 118.7 µs | 114.7 µs | 2.3× faster |
| Concurrent use | 19.0 ns | 5.47 ns | 5.89 ns | 5.38 ns | 3.5× faster |
| First use: simple object | 29.5 ms | 24.4 ms | 24.6 ms | 479.5 µs | 61.6× faster |
| First use: nested object | 28.0 ms | 28.5 ms | 27.1 ms | 586.0 µs | 47.7× faster |
| Concurrent use: nested | 51.7 ns | 15.8 ns | 16.8 ns | 17.1 ns | 3.0× faster |
| First use: renamed and ignored | 24.7 ms | 23.4 ms | 25.9 ms | 350.9 µs | 70.5× faster |
| First use: all cores at once | 44.1 ms | 40.4 ms | 47.4 ms | 10.9 ms | 4.0× faster |

- Object graph: 10 orders: 1.2.7 returns a wrong result (no orders copied).
- Object graph: 100 orders: 1.2.7 returns a wrong result (no orders copied).
- Object graph: 1,000 orders: 1.2.7 returns a wrong result (no orders copied).
- Collections: 1.2.7 returns a wrong result (converted list left null).
- Type conversions: 1.2.7 returns a wrong result (several values left empty).
- Nullable values: 1.2.7 returns a wrong result (every value null).
- Order with lines: 1.2.7 returns a wrong result (status and order lines not copied).
- Dictionaries (*): 1.2.7 did not copy: it shared the source dictionaries, so it did less work.
- Array of objects (*): 1.2.7 has no MapToArray; MapList(...).ToArray() was measured.

![Time per operation, 1.2.7 and generated](history-time.svg)

## Speed by scenario

![Time per operation by library](competitive-time.svg)

## Memory by scenario

![Memory allocated per operation by library](competitive-memory.svg)

## What these figures do not tell you

Most rounds used short measurements to finish in hours rather than a day, so small differences are often not conclusive. They come from one computer and small example objects. Database and network work usually take thousands of times longer than copying an object. Measure your own application before choosing a library on speed alone.
