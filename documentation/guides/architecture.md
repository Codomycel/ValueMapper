# How it works

1. On first use of a source and destination pair, ValueMapper reads both types once and compiles a
   delegate with .NET expression trees. It is cached for the life of the process.
2. After 32 uses, an eligible pair gets a second, faster delegate that creates and fills the
   destination in one step. It behaves the same as the first.
3. `MapList` and `MapToArray` use up to 8 threads for large inputs. `MapList` stays on one thread
   below 1,500 items for simple pairs where that is faster.

Version 1.3.0 has no code generation at build time and no configuration step, so the first call for
each pair pays for compilation. Version 1.4.0-preview.1, a preview, adds a [source generator](source-generator.md) that
does this work at build time for eligible pairs.
