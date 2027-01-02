using BenchmarkDotNet.Attributes;
using Mapster;
using VM = ValueMapperUtility.ValueMapper;

namespace Benchmark.Comparison;

// Warm path: every mapper has already built its mapping (GlobalSetup verifies, which
// also initialises each mapper) before measurement starts.

[MemoryDiagnoser]
public class FlatBenchmarks
{
    private readonly FlatSource _source = TestData.Flat();

    [GlobalSetup]
    public void Setup() => Equivalence.Flat();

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
public class NestedBenchmarks
{
    private readonly NestedSource _source = TestData.Nested();

    [GlobalSetup]
    public void Setup() => Equivalence.Nested();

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
public class CollectionBenchmarks
{
    private readonly CollectionSource _source = TestData.Collection();

    [GlobalSetup]
    public void Setup() => Equivalence.Collection();

    [Benchmark(Baseline = true)]
    public CollectionDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public CollectionDto ValueMapper() => VM.Map<CollectionSource, CollectionDto>(_source);

    [Benchmark]
    public CollectionDto AutoMapper() => AutoMap.Instance.Map<CollectionDto>(_source);

    [Benchmark]
    public CollectionDto Mapster() => _source.Adapt<CollectionSource, CollectionDto>();

    [Benchmark]
    public CollectionDto Mapperly() => MapperlyMapper.Map(_source);

    [Benchmark]
    public CollectionDto MapsterGenerated() => MapsterGen.Map(_source);
}

[MemoryDiagnoser]
public class DictionaryBenchmarks
{
    private readonly DictionarySource _source = TestData.Dictionary();

    [GlobalSetup]
    public void Setup() => Equivalence.Dictionary();

    [Benchmark(Baseline = true)]
    public DictionaryDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public DictionaryDto ValueMapper() => VM.Map<DictionarySource, DictionaryDto>(_source);

    [Benchmark]
    public DictionaryDto AutoMapper() => AutoMap.Instance.Map<DictionaryDto>(_source);

    [Benchmark]
    public DictionaryDto Mapster() => _source.Adapt<DictionarySource, DictionaryDto>();

    [Benchmark]
    public DictionaryDto Mapperly() => MapperlyMapper.Map(_source);

    [Benchmark]
    public DictionaryDto MapsterGenerated() => MapsterGen.Map(_source);
}

[MemoryDiagnoser]
public class ConversionBenchmarks
{
    private readonly ConversionSource _source = TestData.Conversion();

    [GlobalSetup]
    public void Setup() => Equivalence.Conversion();

    [Benchmark(Baseline = true)]
    public ConversionDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public ConversionDto ValueMapper() => VM.Map<ConversionSource, ConversionDto>(_source);

    [Benchmark]
    public ConversionDto AutoMapper() => AutoMap.Instance.Map<ConversionDto>(_source);

    [Benchmark]
    public ConversionDto Mapster() => _source.Adapt<ConversionSource, ConversionDto>();

    [Benchmark]
    public ConversionDto Mapperly() => MapperlyMapper.Map(_source);

    [Benchmark]
    public ConversionDto MapsterGenerated() => MapsterGen.Map(_source);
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
        Equivalence.Bulk();
        _source = TestData.Bulk(Count);
    }

    [Benchmark(Baseline = true)]
    public List<FlatDto> Manual() => ManualMapper.Map(_source);

    // Runs in parallel (Parallel.For, up to 8 threads) from 200 items; all others are single-threaded.
    [Benchmark]
    public List<FlatDto> ValueMapper_MapList_Parallel() => VM.MapList<FlatSource, FlatDto>(_source);

    [Benchmark]
    public List<FlatDto> ValueMapper_Sequential()
    {
        var result = new List<FlatDto>(_source.Count);
        VM.MapToExistingList<FlatSource, FlatDto>(_source, result);
        return result;
    }

    [Benchmark]
    public List<FlatDto> AutoMapper() => AutoMap.Instance.Map<List<FlatDto>>(_source);

    [Benchmark]
    public List<FlatDto> Mapster() => _source.Adapt<List<FlatSource>, List<FlatDto>>();

    [Benchmark]
    public List<FlatDto> Mapperly() => MapperlyMapper.Map(_source);

    [Benchmark]
    public List<FlatDto> MapsterGenerated() => MapsterGen.Map(_source);
}

[MemoryDiagnoser]
public class DeepBenchmarks
{
    private readonly Level1Source _source = TestData.Deep();

    [GlobalSetup]
    public void Setup() => Equivalence.Deep();

    [Benchmark(Baseline = true)]
    public Level1Dto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public Level1Dto ValueMapper() => VM.Map<Level1Source, Level1Dto>(_source);

    [Benchmark]
    public Level1Dto AutoMapper() => AutoMap.Instance.Map<Level1Dto>(_source);

    [Benchmark]
    public Level1Dto Mapster() => _source.Adapt<Level1Source, Level1Dto>();

    [Benchmark]
    public Level1Dto Mapperly() => MapperlyMapper.Map(_source);

    [Benchmark]
    public Level1Dto MapsterGenerated() => MapsterGen.Map(_source);
}

[MemoryDiagnoser]
public class OrderBenchmarks
{
    private readonly OrderSource _source = TestData.Order();

    [GlobalSetup]
    public void Setup() => Equivalence.Order();

    [Benchmark(Baseline = true)]
    public OrderDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public OrderDto ValueMapper() => VM.Map<OrderSource, OrderDto>(_source);

    [Benchmark]
    public OrderDto AutoMapper() => AutoMap.Instance.Map<OrderDto>(_source);

    [Benchmark]
    public OrderDto Mapster() => _source.Adapt<OrderSource, OrderDto>();

    [Benchmark]
    public OrderDto Mapperly() => MapperlyMapper.Map(_source);

    [Benchmark]
    public OrderDto MapsterGenerated() => MapsterGen.Map(_source);
}

// The same graph at three sizes: ten times the orders should cost about ten times as much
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
        Equivalence.Graph(Count);
    }

    [Benchmark(Baseline = true)]
    public GraphDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public GraphDto ValueMapper() => VM.Map<GraphSource, GraphDto>(_source);

    [Benchmark]
    public GraphDto AutoMapper() => AutoMap.Instance.Map<GraphDto>(_source);

    [Benchmark]
    public GraphDto Mapster() => _source.Adapt<GraphSource, GraphDto>();

    [Benchmark]
    public GraphDto Mapperly() => MapperlyMapper.Map(_source);

    [Benchmark]
    public GraphDto MapsterGenerated() => MapsterGen.Map(_source);
}

[MemoryDiagnoser]
public class CustomBenchmarks
{
    private readonly RenamedSource _source = TestData.Renamed();

    [GlobalSetup]
    public void Setup() => Equivalence.Renamed();

    [Benchmark(Baseline = true)]
    public RenamedDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public RenamedDto ValueMapper() => VM.Map<RenamedSource, RenamedDto>(_source);

    private readonly HashSet<string> _ignored = new() { "Email" };

    // Only ValueMapper takes an ignored set per call; such a call always runs on the runtime engine
    [Benchmark]
    public RenamedDto ValueMapper_IgnoredSet() => VM.Map<RenamedSource, RenamedDto>(_source, _ignored);

    [Benchmark]
    public RenamedDto AutoMapper() => AutoMap.Instance.Map<RenamedDto>(_source);

    [Benchmark]
    public RenamedDto Mapster() => _source.Adapt<RenamedSource, RenamedDto>();

    [Benchmark]
    public RenamedDto Mapperly() => MapperlyMapper.Map(_source);

    [Benchmark]
    public RenamedDto MapsterGenerated() => MapsterGen.Map(_source);
}

// Flat mappings issued from every core at once; the figures are per mapping.
[MemoryDiagnoser]
public class ConcurrentBenchmarks
{
    private const int Operations = 100_000;
    private readonly FlatSource _source = TestData.Flat();

    [GlobalSetup]
    public void Setup() => Equivalence.Flat();

    [Benchmark(Baseline = true, OperationsPerInvoke = Operations)]
    public void Manual() => Parallel.For(0, Operations, _ => GC.KeepAlive(ManualMapper.Map(_source)));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void ValueMapper() => Parallel.For(0, Operations, _ => GC.KeepAlive(VM.Map<FlatSource, FlatDto>(_source)));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void AutoMapper() => Parallel.For(0, Operations, _ => GC.KeepAlive(AutoMap.Instance.Map<FlatDto>(_source)));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void Mapster() => Parallel.For(0, Operations, _ => GC.KeepAlive(_source.Adapt<FlatSource, FlatDto>()));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void Mapperly() => Parallel.For(0, Operations, _ => GC.KeepAlive(MapperlyMapper.Map(_source)));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void MapsterGenerated() => Parallel.For(0, Operations, _ => GC.KeepAlive(MapsterGen.Map(_source)));
}

// Nested mappings from every core at once, which exercises the per-thread depth tracking
[MemoryDiagnoser]
public class ConcurrentNestedBenchmarks
{
    private const int Operations = 100_000;
    private readonly NestedSource _source = TestData.Nested();

    [GlobalSetup]
    public void Setup() => Equivalence.Nested();

    [Benchmark(Baseline = true, OperationsPerInvoke = Operations)]
    public void Manual() => Parallel.For(0, Operations, _ => GC.KeepAlive(ManualMapper.Map(_source)));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void ValueMapper() => Parallel.For(0, Operations, _ => GC.KeepAlive(VM.Map<NestedSource, NestedDto>(_source)));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void AutoMapper() => Parallel.For(0, Operations, _ => GC.KeepAlive(AutoMap.Instance.Map<NestedDto>(_source)));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void Mapster() => Parallel.For(0, Operations, _ => GC.KeepAlive(_source.Adapt<NestedSource, NestedDto>()));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void Mapperly() => Parallel.For(0, Operations, _ => GC.KeepAlive(MapperlyMapper.Map(_source)));

    [Benchmark(OperationsPerInvoke = Operations)]
    public void MapsterGenerated() => Parallel.For(0, Operations, _ => GC.KeepAlive(MapsterGen.Map(_source)));
}

[MemoryDiagnoser]
public class NullableBenchmarks
{
    private readonly NullableSource _source = TestData.Nullable();

    [GlobalSetup]
    public void Setup() => Equivalence.Nullable();

    [Benchmark(Baseline = true)]
    public NullableDto Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public NullableDto ValueMapper() => VM.Map<NullableSource, NullableDto>(_source);

    [Benchmark]
    public NullableDto AutoMapper() => AutoMap.Instance.Map<NullableDto>(_source);

    [Benchmark]
    public NullableDto Mapster() => _source.Adapt<NullableSource, NullableDto>();

    [Benchmark]
    public NullableDto Mapperly() => MapperlyMapper.Map(_source);

    [Benchmark]
    public NullableDto MapsterGenerated() => MapsterGen.Map(_source);
}

[MemoryDiagnoser]
public class ArrayBenchmarks
{
    private readonly FlatSource[] _source = TestData.Array();

    [GlobalSetup]
    public void Setup() => Equivalence.Array();

    [Benchmark(Baseline = true)]
    public FlatDto[] Manual() => ManualMapper.Map(_source);

    [Benchmark]
    public FlatDto[] ValueMapper() => VM.MapToArray<FlatSource, FlatDto>(_source);

    [Benchmark]
    public FlatDto[] AutoMapper() => AutoMap.Instance.Map<FlatDto[]>(_source);

    [Benchmark]
    public FlatDto[] Mapster() => _source.Adapt<FlatSource[], FlatDto[]>();

    [Benchmark]
    public FlatDto[] Mapperly() => MapperlyMapper.Map(_source);

    [Benchmark]
    public FlatDto[] MapsterGenerated() => MapsterGen.Map(_source);
}
