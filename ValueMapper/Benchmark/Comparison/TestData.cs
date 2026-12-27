namespace Benchmark.Comparison;

/// <summary>Deterministic inputs: no clock, random or culture dependent values.</summary>
public static class TestData
{
    public const int BulkCount = 10_000;

    public static FlatSource Flat(int i = 1) => new()
    {
        Id = i,
        Name = $"Name {i}",
        Description = $"Description for item {i}",
        CreatedDate = new DateTime(2025, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddMinutes(i),
        IsActive = i % 2 == 1,
        Price = i * 10.5m,
        Score = i / 3.0
    };

    public static List<FlatSource> Bulk() => Enumerable.Range(1, BulkCount).Select(Flat).ToList();

    public static NestedSource Nested() => new()
    {
        Id = 1,
        Customer = new CustomerSource
        {
            Id = 2,
            Name = "Customer",
            Address = new AddressSource { Street = "1 Main Street", City = "Chennai" }
        }
    };

    public static CollectionSource Collection() => new()
    {
        Tags = Enumerable.Range(1, 20).Select(i => $"Tag {i}").ToList(),
        Numbers = Enumerable.Range(1, 100).ToArray(),
        Widened = Enumerable.Range(1, 100).ToList()
    };

    public static DictionarySource Dictionary() => new()
    {
        Counts = Enumerable.Range(1, 50).ToDictionary(i => $"Key {i}", i => i),
        Labels = Enumerable.Range(1, 50).ToDictionary(i => i, i => $"Label {i}")
    };

    public static ConversionSource Conversion() => new()
    {
        NullableWithValue = 7,
        NullableWithoutValue = null,
        ToNullable = 8,
        ToLong = 9,
        ToText = 10,
        ParseToInt = "11",
        ToDouble = 12.5m,
        EnumToText = Status.Active,
        GuidToText = new Guid("6f9619ff-8b86-d011-b42d-00c04fc964ff")
    };
}
