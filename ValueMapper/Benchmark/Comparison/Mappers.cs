using Riok.Mapperly.Abstractions;

namespace Benchmark.Comparison;

// UseDeepCloning: without it Mapperly assigns same-typed lists, arrays and dictionaries
// by reference, which is less work than ValueMapper and Mapster do.
[Mapper(UseDeepCloning = true)]
public static partial class MapperlyMapper
{
    public static partial FlatDto Map(FlatSource source);
    public static partial NestedDto Map(NestedSource source);
    public static partial CollectionDto Map(CollectionSource source);
    public static partial DictionaryDto Map(DictionarySource source);
    public static partial ConversionDto Map(ConversionSource source);
    public static partial List<FlatDto> Map(List<FlatSource> source);
}

/// <summary>Hand-written baseline.</summary>
public static class ManualMapper
{
    public static FlatDto Map(FlatSource s) => new()
    {
        Id = s.Id,
        Name = s.Name,
        Description = s.Description,
        CreatedDate = s.CreatedDate,
        IsActive = s.IsActive,
        Price = s.Price,
        Score = s.Score
    };

    public static NestedDto Map(NestedSource s) => new()
    {
        Id = s.Id,
        Customer = new CustomerDto
        {
            Id = s.Customer.Id,
            Name = s.Customer.Name,
            Address = new AddressDto { Street = s.Customer.Address.Street, City = s.Customer.Address.City }
        }
    };

    public static CollectionDto Map(CollectionSource s)
    {
        var widened = new List<long>(s.Widened.Count);
        foreach (var value in s.Widened)
            widened.Add(value);

        return new CollectionDto
        {
            Tags = new List<string>(s.Tags),
            Numbers = s.Numbers.AsSpan().ToArray(),
            Widened = widened
        };
    }

    public static DictionaryDto Map(DictionarySource s) => new()
    {
        Counts = new Dictionary<string, int>(s.Counts),
        Labels = new Dictionary<int, string>(s.Labels)
    };

    public static ConversionDto Map(ConversionSource s) => new()
    {
        NullableWithValue = s.NullableWithValue,
        NullableWithoutValue = s.NullableWithoutValue,
        ToNullable = s.ToNullable,
        ToLong = s.ToLong,
        ToText = s.ToText.ToString(),
        ParseToInt = int.Parse(s.ParseToInt),
        ToDouble = (double)s.ToDouble,
        EnumToText = s.EnumToText.ToString(),
        GuidToText = s.GuidToText.ToString()
    };

    public static List<FlatDto> Map(List<FlatSource> source)
    {
        var result = new List<FlatDto>(source.Count);
        foreach (var item in source)
            result.Add(Map(item));
        return result;
    }
}
