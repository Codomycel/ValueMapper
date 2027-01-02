using Mapster;
using VM = ValueMapperUtility.ValueMapper;

namespace Benchmark.Comparison;

/// <summary>
/// Fails loudly unless every mapper does the same work as the hand-written baseline:
/// identical output values, and no mutable object shared with the source (deep copy).
/// </summary>
public static partial class Equivalence
{
    public static void VerifyAll()
    {
        Flat();
        Nested();
        Collection();
        Dictionary();
        Conversion();
        Bulk();
        Deep();
        Order();
        Graph(10);
        Renamed();
        Nullable();
        Array();
    }

    public static void Deep()
    {
        var s = TestData.Deep();
        Check("Deep", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<Level1Source, Level1Dto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<Level1Dto>(s)),
            ("Mapster", s.Adapt<Level1Source, Level1Dto>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));
    }

    public static void Order()
    {
        var s = TestData.Order();
        Check("Order", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<OrderSource, OrderDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<OrderDto>(s)),
            ("Mapster", s.Adapt<OrderSource, OrderDto>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));
    }

    public static void Graph(int orders)
    {
        var s = TestData.Graph(orders);
        Check("Graph", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<GraphSource, GraphDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<GraphDto>(s)),
            ("Mapster", s.Adapt<GraphSource, GraphDto>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));
    }

    public static void Renamed()
    {
        MapsterSetup.Ensure();
        var s = TestData.Renamed();
        Check("Renamed", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<RenamedSource, RenamedDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<RenamedDto>(s)),
            ("Mapster", s.Adapt<RenamedSource, RenamedDto>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));

        var without = VM.Map<RenamedSource, RenamedDto>(s, new HashSet<string> { "Email" });
        var expected = ManualMapper.Map(s);
        expected.Email = "";
        Check("Renamed with an ignored set", s, expected, ("ValueMapper", without));
    }

    public static void Flat()
    {
        var s = TestData.Flat();
        Check("Flat", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<FlatSource, FlatDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<FlatDto>(s)),
            ("Mapster", s.Adapt<FlatSource, FlatDto>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));
    }

    public static void Nested()
    {
        var s = TestData.Nested();
        Check("Nested", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<NestedSource, NestedDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<NestedDto>(s)),
            ("Mapster", s.Adapt<NestedSource, NestedDto>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));
    }

    public static void Collection()
    {
        var s = TestData.Collection();
        Check("Collection", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<CollectionSource, CollectionDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<CollectionDto>(s)),
            ("Mapster", s.Adapt<CollectionSource, CollectionDto>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));
    }

    public static void Dictionary()
    {
        var s = TestData.Dictionary();
        Check("Dictionary", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<DictionarySource, DictionaryDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<DictionaryDto>(s)),
            ("Mapster", s.Adapt<DictionarySource, DictionaryDto>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));
    }

    public static void Conversion()
    {
        var s = TestData.Conversion();
        Check("Conversion", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<ConversionSource, ConversionDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<ConversionDto>(s)),
            ("Mapster", s.Adapt<ConversionSource, ConversionDto>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));
    }

    public static void Bulk()
    {
        var s = TestData.Bulk();
        var sequential = new List<FlatDto>(s.Count);
        VM.MapToExistingList<FlatSource, FlatDto>(s, sequential);

        Check("Bulk", s, ManualMapper.Map(s),
            ("ValueMapper.MapList", VM.MapList<FlatSource, FlatDto>(s)),
            ("ValueMapper.MapToExistingList", sequential),
            ("AutoMapper", AutoMap.Instance.Map<List<FlatDto>>(s)),
            ("Mapster", s.Adapt<List<FlatSource>, List<FlatDto>>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));
    }

    public static void Nullable()
    {
        var s = TestData.Nullable();
        Check("Nullable", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<NullableSource, NullableDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<NullableDto>(s)),
            ("Mapster", s.Adapt<NullableSource, NullableDto>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));
    }

    public static void Array()
    {
        var s = TestData.Array();
        Check("Array", s, ManualMapper.Map(s),
            ("ValueMapper", VM.MapToArray<FlatSource, FlatDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<FlatDto[]>(s)),
            ("Mapster", s.Adapt<FlatSource[], FlatDto[]>()),
            ("Mapperly", MapperlyMapper.Map(s)), ("MapsterGenerated", MapsterGen.Map(s)));
    }
}
