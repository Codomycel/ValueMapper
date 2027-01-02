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

    [Benchmark]
    public FlatDto MapsterGenerated() => MapsterGen.Map(_source);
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

    [Benchmark]
    public NestedDto MapsterGenerated() => MapsterGen.Map(_source);
}

[MemoryDiagnoser]
[SimpleJob(RunStrategy.ColdStart, launchCount: 15, warmupCount: 0, iterationCount: 1, invocationCount: 1)]
public class ColdCustomBenchmarks
{
    private readonly RenamedSource _source = TestData.Renamed();

    [Benchmark(Baseline = true)]
    public RenamedDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public RenamedDto ValueMapper() => VM.Map<RenamedSource, RenamedDto>(_source);

    [Benchmark]
    public RenamedDto AutoMapper() => AutoMap.Instance.Map<RenamedDto>(_source);

    [Benchmark]
    public RenamedDto Mapster() => _source.Adapt<RenamedSource, RenamedDto>();

    [Benchmark]
    public RenamedDto Mapperly() => MapperlyMapper.Map(_source);

    [Benchmark]
    public RenamedDto MapsterGenerated() => MapsterGen.Map(_source);
}

// First use by every core at once: the callers race to set the pair up. One operation is one
// mapping per logical processor
[MemoryDiagnoser]
[SimpleJob(RunStrategy.ColdStart, launchCount: 15, warmupCount: 0, iterationCount: 1, invocationCount: 1)]
public class ColdConcurrentBenchmarks
{
    private readonly FlatSource _source = TestData.Flat();

    [Benchmark(Baseline = true)]
    public void Manual() => Parallel.For(0, Environment.ProcessorCount, _ => GC.KeepAlive(ManualMapper.Map(_source)));

    [Benchmark]
    public void ValueMapper() => Parallel.For(0, Environment.ProcessorCount, _ => GC.KeepAlive(VM.Map<FlatSource, FlatDto>(_source)));

    [Benchmark]
    public void AutoMapper() => Parallel.For(0, Environment.ProcessorCount, _ => GC.KeepAlive(AutoMap.Instance.Map<FlatDto>(_source)));

    [Benchmark]
    public void Mapster() => Parallel.For(0, Environment.ProcessorCount, _ => GC.KeepAlive(_source.Adapt<FlatSource, FlatDto>()));

    [Benchmark]
    public void Mapperly() => Parallel.For(0, Environment.ProcessorCount, _ => GC.KeepAlive(MapperlyMapper.Map(_source)));

    [Benchmark]
    public void MapsterGenerated() => Parallel.For(0, Environment.ProcessorCount, _ => GC.KeepAlive(MapsterGen.Map(_source)));
}
