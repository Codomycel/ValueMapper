# Benchmark summary

For readers who want the result without the statistics. The figures behind it are in the [technical report](technical.md).

## What was measured

How long one copy takes and how much memory it uses, for typical jobs, using four libraries and code written by hand. Every library had to produce the same result. Each measurement was repeated in three separate full runs on one computer. Shorter bars are better.

Times are tiny: a nanosecond (ns) is a billionth of a second and a microsecond (µs) a millionth. The difference matters when an application copies very many objects.

## The short answer

ValueMapper is the fastest of the four libraries in 1 of 16 scenarios and joint fastest in 6. It is second in 4, third in 4 and fourth in 1.

Against 1.2.7, 1.3.0 is faster in 10 of 12 comparable scenarios, slower in 1 and unchanged in 1.

Hand-written code is the reference and is usually the quickest. Mapperly writes its code while the application is built, so it starts instantly; the other libraries, ValueMapper included, prepare on first use.

## ValueMapper's place in each scenario

| Scenario | Fastest library | ValueMapper speed | Gap to fastest | ValueMapper memory |
|---|---|---|---|---|
| Simple object | Mapperly / Mapster / ValueMapper | joint 1st | within run variation | joint 1st |
| Renamed and ignored properties | Mapperly / Mapster | 3rd | 19% longer | joint 1st |
| Nullable values | Mapperly | 2nd | 21% longer | joint 1st |
| Nested objects | Mapster / Mapperly | 3rd | 16% longer | joint 1st |
| Deeply nested objects | Mapperly | 3rd | 16% longer | joint 1st |
| Order with lines | Mapster / Mapperly | 3rd | 33% longer | joint 1st |
| Collections | Mapster | 2nd | 25% longer | joint 1st |
| Array of objects | Mapperly / Mapster | 4th | 48% longer | 4th |
| Dictionaries | Mapperly / ValueMapper | joint 1st | within run variation | joint 1st |
| Type conversions | Mapperly / ValueMapper / Mapster | joint 1st | within run variation | joint 1st |
| Bulk: 100 objects | Mapperly / Mapster / ValueMapper | joint 1st | within run variation | 3rd |
| Bulk: 1,000 objects | ValueMapper / Mapster / Mapperly | joint 1st | fastest | 3rd |
| Bulk: 10,000 objects | ValueMapper | 1st | fastest | 3rd |
| Concurrent use | Mapperly / ValueMapper | joint 1st | within run variation | joint 1st |
| First use: simple object | Mapperly | 2nd | 56× as long | not measured |
| First use: nested object | Mapperly | 2nd | 49× as long | not measured |

A position is shared (joint) when a library's three runs overlap those of the leader of that position. Bulk figures for ValueMapper use several processor cores for large lists; the others use one.

## Improvement over version 1.2.7

| Scenario | 1.2.7 | 1.3.0 | Change |
|---|---|---|---|
| Simple object | 87.0 ns | 11.0 ns | 7.9× faster |
| Renamed and ignored properties | 47.3 ns | 12.2 ns | 3.9× faster |
| Nullable values | not comparable | 6.68 ns | newly correct |
| Nested objects | 222.6 ns | 37.8 ns | 5.9× faster |
| Deeply nested objects | 414.5 ns | 60.6 ns | 6.8× faster |
| Order with lines | not comparable | 178.1 ns | newly correct |
| Collections | not comparable | 341.0 ns | newly correct |
| Array of objects * | 8.58 µs | 1.49 µs | 5.8× faster |
| Dictionaries * | 54.6 ns | 754.2 ns | 13.8× slower |
| Type conversions | not comparable | 34.7 ns | newly correct |
| Bulk: 100 objects | 8.04 µs | 1.25 µs | 6.4× faster |
| Bulk: 1,000 objects | 31.5 µs | 12.2 µs | 2.6× faster |
| Bulk: 10,000 objects | 273.0 µs | 121.8 µs | 2.2× faster |
| Concurrent use | 16.6 ns | 9.03 ns | 1.8× faster |
| First use: simple object | 26.7 ms | 23.3 ms | 1.1× faster |
| First use: nested object | 26.1 ms | 25.6 ms | no clear change |

- Collections: 1.2.7 returns a wrong result (converted list left null).
- Type conversions: 1.2.7 returns a wrong result (several values left empty).
- Nullable values: 1.2.7 returns a wrong result (every value null).
- Order with lines: 1.2.7 returns a wrong result (status and order lines not copied).
- Dictionaries (*): 1.2.7 did not copy: it shared the source dictionaries, so it did less work.
- Array of objects (*): 1.2.7 has no MapToArray; MapList(...).ToArray() was measured.

![Time per operation, 1.2.7 and 1.3.0](history-time.svg)

## Speed by scenario

![Time per operation by library](competitive-time.svg)

## Memory by scenario

![Memory allocated per operation by library](competitive-memory.svg)

## What these figures do not tell you

They come from one computer and small example objects. Database and network work usually take thousands of times longer than copying an object. Measure your own application before choosing a library on speed alone.
