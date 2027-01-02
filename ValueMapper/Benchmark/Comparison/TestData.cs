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

    public static List<FlatSource> Bulk(int count = BulkCount) => Enumerable.Range(1, count).Select(Flat).ToList();

    public static Level1Source Deep() => new()
    {
        Value = 1,
        Child = new Level2Source { Value = 2, Child = new Level3Source { Value = 3, Child = new Level4Source { Value = 4, Child = new Level5Source { Value = 5, Name = "Leaf" } } } }
    };

    // Every order, customer and line is its own instance, so that no mapper can share results
    public static GraphSource Graph(int orders) => new()
    {
        Orders = Enumerable.Range(0, orders).Select(_ => Order()).ToList()
    };

    public static OrderSource Order() => new()
    {
        Id = 1,
        Placed = new DateTime(2025, 1, 1, 0, 0, 0, DateTimeKind.Utc),
        Status = Status.Active,
        Customer = Nested().Customer,
        Lines = Enumerable.Range(1, 10).Select(i => new LineSource { ProductId = i, Product = $"Product {i}", Quantity = i, Price = i * 1.5m }).ToList()
    };

    public static RenamedSource Renamed() => new() { UserId = 7, FullName = "Full Name", Email = "user@example.invalid", Secret = "secret" };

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

    public static NullableSource Nullable() => new()
    {
        Number = 7,
        When = new DateTime(2025, 1, 1, 0, 0, 0, DateTimeKind.Utc),
        Amount = 12.5m,
        Flag = true
    };

    public static FlatSource[] Array(int count = 100) => Bulk(count).ToArray();
}
