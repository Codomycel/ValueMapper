using BenchmarkDotNet.Attributes;
using BenchmarkDotNet.Engines;
using Mapster;
using VM = ValueMapperUtility.ValueMapper;

namespace Benchmark.Comparison;

// Cold path: the first mapping in a fresh process (one invocation per process, 15 processes),
// including JIT and any runtime code generation. Nothing here may call a mapper before the
// measured method; ClearCaches() would not be cold because converter caches survive it.
// Equivalence is verified by Program before any benchmark runs.

[MemoryDiagnoser]
[SimpleJob(RunStrategy.ColdStart, launchCount: 15, warmupCount: 0, iterationCount: 1, invocationCount: 1)]
public class ColdFlatBenchmarks
{
    private readonly FlatSource _source = TestData.Flat();

    [Benchmark(Baseline = true)]
    public FlatDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public FlatDto ValueMapper() => VM.Map<FlatSource, FlatDto>(_source);

    [Benchmark]
    public FlatDto AutoMapper() => AutoMap.Instance.Map<FlatDto>(_source);

    [Benchmark]
    public FlatDto Mapster() => _source.Adapt<FlatSource, FlatDto>();

    [Benchmark]
    public FlatDto Mapperly() => MapperlyMapper.Map(_source);
}

[MemoryDiagnoser]
[SimpleJob(RunStrategy.ColdStart, launchCount: 15, warmupCount: 0, iterationCount: 1, invocationCount: 1)]
public class ColdNestedBenchmarks
{
    private readonly NestedSource _source = TestData.Nested();

    [Benchmark(Baseline = true)]
    public NestedDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public NestedDto ValueMapper() => VM.Map<NestedSource, NestedDto>(_source);

    [Benchmark]
    public NestedDto AutoMapper() => AutoMap.Instance.Map<NestedDto>(_source);

    [Benchmark]
    public NestedDto Mapster() => _source.Adapt<NestedSource, NestedDto>();

    [Benchmark]
    public NestedDto Mapperly() => MapperlyMapper.Map(_source);
}
