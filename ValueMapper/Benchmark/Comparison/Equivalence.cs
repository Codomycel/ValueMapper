using System.Collections;
using System.Text.Json;
using Mapster;
using VM = ValueMapperUtility.ValueMapper;

namespace Benchmark.Comparison;

/// <summary>
/// Fails loudly unless every mapper does the same work as the hand-written baseline:
/// identical output values, and no mutable object shared with the source (deep copy).
/// </summary>
public static class Equivalence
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
        Renamed();
    }

    public static void Deep()
    {
        var s = TestData.Deep();
        Check("Deep", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<Level1Source, Level1Dto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<Level1Dto>(s)),
            ("Mapster", s.Adapt<Level1Source, Level1Dto>()),
            ("Mapperly", MapperlyMapper.Map(s)));
    }

    public static void Order()
    {
        var s = TestData.Order();
        Check("Order", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<OrderSource, OrderDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<OrderDto>(s)),
            ("Mapster", s.Adapt<OrderSource, OrderDto>()),
            ("Mapperly", MapperlyMapper.Map(s)));
    }

    public static void Renamed()
    {
        MapsterSetup.Ensure();
        var s = TestData.Renamed();
        Check("Renamed", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<RenamedSource, RenamedDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<RenamedDto>(s)),
            ("Mapster", s.Adapt<RenamedSource, RenamedDto>()),
            ("Mapperly", MapperlyMapper.Map(s)));
    }

    public static void Flat()
    {
        var s = TestData.Flat();
        Check("Flat", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<FlatSource, FlatDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<FlatDto>(s)),
            ("Mapster", s.Adapt<FlatSource, FlatDto>()),
            ("Mapperly", MapperlyMapper.Map(s)));
    }

    public static void Nested()
    {
        var s = TestData.Nested();
        Check("Nested", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<NestedSource, NestedDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<NestedDto>(s)),
            ("Mapster", s.Adapt<NestedSource, NestedDto>()),
            ("Mapperly", MapperlyMapper.Map(s)));
    }

    public static void Collection()
    {
        var s = TestData.Collection();
        Check("Collection", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<CollectionSource, CollectionDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<CollectionDto>(s)),
            ("Mapster", s.Adapt<CollectionSource, CollectionDto>()),
            ("Mapperly", MapperlyMapper.Map(s)));
    }

    public static void Dictionary()
    {
        var s = TestData.Dictionary();
        Check("Dictionary", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<DictionarySource, DictionaryDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<DictionaryDto>(s)),
            ("Mapster", s.Adapt<DictionarySource, DictionaryDto>()),
            ("Mapperly", MapperlyMapper.Map(s)));
    }

    public static void Conversion()
    {
        var s = TestData.Conversion();
        Check("Conversion", s, ManualMapper.Map(s),
            ("ValueMapper", VM.Map<ConversionSource, ConversionDto>(s)),
            ("AutoMapper", AutoMap.Instance.Map<ConversionDto>(s)),
            ("Mapster", s.Adapt<ConversionSource, ConversionDto>()),
            ("Mapperly", MapperlyMapper.Map(s)));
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
            ("Mapperly", MapperlyMapper.Map(s)));
    }

    private static void Check<T>(string scenario, object source, T expected, params (string Mapper, T Result)[] results)
    {
        var expectedJson = JsonSerializer.Serialize(expected);
        var sourceObjects = new HashSet<object>(ReferenceEqualityComparer.Instance);
        Walk(source, o => sourceObjects.Add(o));

        foreach (var (mapper, result) in results.Append(("Manual", expected)))
        {
            if (JsonSerializer.Serialize(result) != expectedJson)
                throw new InvalidOperationException($"{scenario}: {mapper} output differs from the manual baseline.");

            Walk(result, o =>
            {
                // Empty arrays are immutable singletons and safe to share.
                if (o is not Array { Length: 0 } && sourceObjects.Contains(o))
                    throw new InvalidOperationException(
                        $"{scenario}: {mapper} shares a {o.GetType().Name} with the source (shallow copy).");
            });
        }
    }

    // Visits every mutable reference object in the graph. Strings are immutable and skipped.
    private static void Walk(object? node, Action<object> visit)
    {
        if (node is null or string || node.GetType().IsValueType)
            return;

        visit(node);

        if (node is IEnumerable items)
        {
            foreach (var item in items)
                Walk(item, visit);
            return;
        }

        foreach (var property in node.GetType().GetProperties())
            Walk(property.GetValue(node), visit);
    }
}
