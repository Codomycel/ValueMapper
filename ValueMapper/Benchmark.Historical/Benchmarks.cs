using BenchmarkDotNet.Attributes;
using BenchmarkDotNet.Engines;
using VM = ValueMapperUtility.ValueMapper;

namespace Benchmark.Comparison;

// Same class and method names, data and job settings as the current-version benchmarks.
// Collection, Conversion, Nullable and Order are absent: 1.2.7 cannot produce their results (see Program).

[MemoryDiagnoser]
public class FlatBenchmarks
{
    private readonly FlatSource _source = TestData.Flat();

    [GlobalSetup]
    public void Setup() => Program.Verify("Flat");

    [Benchmark(Baseline = true)]
    public FlatDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public FlatDto ValueMapper() => VM.Map<FlatSource, FlatDto>(_source);
}

[MemoryDiagnoser]
public class NestedBenchmarks
{
    private readonly NestedSource _source = TestData.Nested();

    [GlobalSetup]
    public void Setup() => Program.Verify("Nested");

    [Benchmark(Baseline = true)]
    public NestedDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public NestedDto ValueMapper() => VM.Map<NestedSource, NestedDto>(_source);
}

[MemoryDiagnoser]
public class DictionaryBenchmarks
{
    private readonly DictionarySource _source = TestData.Dictionary();

    [GlobalSetup]
    public void Setup() => Program.Verify("Dictionary");

    [Benchmark(Baseline = true)]
    public DictionaryDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public DictionaryDto ValueMapper() => VM.Map<DictionarySource, DictionaryDto>(_source);
}

[MemoryDiagnoser]
public class DeepBenchmarks
{
    private readonly Level1Source _source = TestData.Deep();

    [GlobalSetup]
    public void Setup() => Program.Verify("Deep");

    [Benchmark(Baseline = true)]
    public Level1Dto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public Level1Dto ValueMapper() => VM.Map<Level1Source, Level1Dto>(_source);
}

[MemoryDiagnoser]
public class CustomBenchmarks
{
    private readonly RenamedSource _source = TestData.Renamed();

    [GlobalSetup]
    public void Setup() => Program.Verify("Renamed");

    [Benchmark(Baseline = true)]
    public RenamedDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public RenamedDto ValueMapper() => VM.Map<RenamedSource, RenamedDto>(_source);
}

[MemoryDiagnoser]
public class ArrayBenchmarks
{
    private readonly FlatSource[] _source = TestData.Array();

    [GlobalSetup]
    public void Setup() => Program.Verify("Array");

    [Benchmark(Baseline = true)]
    public FlatDto[] Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public FlatDto[] ValueMapper() => VM.MapList<FlatSource, FlatDto>(_source).ToArray();
}

[MemoryDiagnoser]
public class BulkBenchmarks
{
    private List<FlatSource> _source = new();

    [Params(100, 1_000, 10_000)]
    public int Count { get; set; }

    [GlobalSetup]
    public void Setup()
    {
        Program.Verify("Bulk");
        _source = TestData.Bulk(Count);
    }

    [Benchmark(Baseline = true)]
    public List<FlatDto> Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public List<FlatDto> ValueMapper_MapList_Parallel() => VM.MapList<FlatSource, FlatDto>(_source);
}

[MemoryDiagnoser]
public class ConcurrentBenchmarks
{
    private const int Operations = 100_000;
    private readonly FlatSource _source = TestData.Flat();

    [GlobalSetup]
    public void Setup() => Program.Verify("Flat");

    [Benchmark(Baseline = true, OperationsPerInvoke = Operations)]
    public void Manual() => Parallel.For(0, Operations, _ => GC.KeepAlive(ManualMapper.Map(_source)));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void ValueMapper() => Parallel.For(0, Operations, _ => GC.KeepAlive(VM.Map<FlatSource, FlatDto>(_source)));
}

[MemoryDiagnoser]
[SimpleJob(RunStrategy.ColdStart, launchCount: 15, warmupCount: 0, iterationCount: 1, invocationCount: 1)]
public class ColdFlatBenchmarks
{
    private readonly FlatSource _source = TestData.Flat();

    [Benchmark(Baseline = true)]
    public FlatDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public FlatDto ValueMapper() => VM.Map<FlatSource, FlatDto>(_source);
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
}

// Nested mappings from every core at once, which exercises the per-thread depth tracking
[MemoryDiagnoser]
public class ConcurrentNestedBenchmarks
{
    private const int Operations = 100_000;
    private readonly NestedSource _source = TestData.Nested();

    [GlobalSetup]
    public void Setup() => Program.Verify("Nested");

    [Benchmark(Baseline = true, OperationsPerInvoke = Operations)]
    public void Manual() => Parallel.For(0, Operations, _ => GC.KeepAlive(ManualMapper.Map(_source)));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void ValueMapper() => Parallel.For(0, Operations, _ => GC.KeepAlive(VM.Map<NestedSource, NestedDto>(_source)));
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
}

[MemoryDiagnoser]
public class GraphBenchmarks
{
    private GraphSource _source = null!;

    [Params(10, 100, 1000)]
    public int Count { get; set; }

    [GlobalSetup]
    public void Setup()
    {
        _source = TestData.Graph(Count);
        Program.Verify("Graph");
    }

    [Benchmark(Baseline = true)]
    public GraphDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public GraphDto ValueMapper() => VM.Map<GraphSource, GraphDto>(_source);
}
