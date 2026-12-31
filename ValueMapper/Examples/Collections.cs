#region full
using ValueMapperUtility;

namespace Examples.Collections;

public class Product { public int Id { get; set; } public string Name { get; set; } = ""; }
public class ProductDto { public int Id { get; set; } public string Name { get; set; } = ""; }
public class Scores { public List<int> Values { get; set; } = new(); public string[] Tags { get; set; } = Array.Empty<string>(); }
public class ScoresDto { public List<long>? Values { get; set; } public string[]? Tags { get; set; } }

public static class Example
{
    public static void Run()
    {
        var products = new List<Product> { new() { Id = 1, Name = "Pen" }, new() { Id = 2, Name = "Pad" } };

        List<ProductDto> list = ValueMapper.MapList<Product, ProductDto>(products);
        ProductDto[] array = ValueMapper.MapToArray<Product, ProductDto>(products);

        var existing = new List<ProductDto> { new() { Id = 0, Name = "Header" } };
        ValueMapper.MapToExistingList<Product, ProductDto>(products, existing);

        Console.WriteLine(string.Join(", ", list.Select(p => p.Name)));
        Console.WriteLine(array.Length);
        Console.WriteLine(string.Join(", ", existing.Select(p => p.Name)));

        // Element types may differ, and the copies are independent of the source.
        var scores = new Scores { Values = { 1, 2 }, Tags = new[] { "a" } };
        var copy = ValueMapper.Map<Scores, ScoresDto>(scores);
        scores.Tags[0] = "changed";
        Console.WriteLine($"{string.Join(", ", copy.Values!)} | {copy.Tags![0]}");
    }
}
#endregion
