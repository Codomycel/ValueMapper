#region full
using ValueMapperUtility;

namespace Examples.Dictionaries;

public class Stock { public Dictionary<string, int> Levels { get; set; } = new(); }
public class StockDto { public Dictionary<string, long>? Levels { get; set; } }

public static class Example
{
    public static void Run()
    {
        var stock = new Stock { Levels = { ["pen"] = 10, ["pad"] = 3 } };

        var dto = ValueMapper.Map<Stock, StockDto>(stock);
        stock.Levels["pen"] = 0; // does not affect the copy

        foreach (var (item, level) in dto.Levels!)
            Console.WriteLine($"{item}: {level}");
    }
}
#endregion
