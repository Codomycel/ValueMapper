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
    public FlatDto Mapster() => _source.Adapt<FlatSource, FlatDto>();

    [Benchmark]
    public FlatDto Mapperly() => MapperlyMapper.Map(_source);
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
    public NestedDto Mapster() => _source.Adapt<NestedSource, NestedDto>();

    [Benchmark]
    public NestedDto Mapperly() => MapperlyMapper.Map(_source);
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
    public CollectionDto Mapster() => _source.Adapt<CollectionSource, CollectionDto>();

    [Benchmark]
    public CollectionDto Mapperly() => MapperlyMapper.Map(_source);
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
    public DictionaryDto Mapster() => _source.Adapt<DictionarySource, DictionaryDto>();

    [Benchmark]
    public DictionaryDto Mapperly() => MapperlyMapper.Map(_source);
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
    public ConversionDto Mapster() => _source.Adapt<ConversionSource, ConversionDto>();

    [Benchmark]
    public ConversionDto Mapperly() => MapperlyMapper.Map(_source);
}

[MemoryDiagnoser]
public class BulkBenchmarks
{
    private readonly List<FlatSource> _source = TestData.Bulk();

    [GlobalSetup]
    public void Setup() => Equivalence.Bulk();

    [Benchmark(Baseline = true)]
    public List<FlatDto> Manual() => ManualMapper.Map(_source);

    // Runs in parallel (Parallel.For, up to 8 threads) at this size; all others are single-threaded.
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
    public List<FlatDto> Mapster() => _source.Adapt<List<FlatSource>, List<FlatDto>>();

    [Benchmark]
    public List<FlatDto> Mapperly() => MapperlyMapper.Map(_source);
}
