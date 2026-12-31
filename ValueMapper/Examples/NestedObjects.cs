#region full
using ValueMapperUtility;

namespace Examples.NestedObjects;

public class Address { public string City { get; set; } = ""; }
public class Line { public string Product { get; set; } = ""; public int Quantity { get; set; } }
public class Order
{
    public int Id { get; set; }
    public Address ShipTo { get; set; } = new();
    public List<Line> Lines { get; set; } = new();
}

public class AddressDto { public string City { get; set; } = ""; }
public class LineDto { public string Product { get; set; } = ""; public int Quantity { get; set; } }
public class OrderDto
{
    public int Id { get; set; }
    public AddressDto? ShipTo { get; set; }
    public List<LineDto>? Lines { get; set; }
}

public static class Example
{
    public static void Run()
    {
        var order = new Order
        {
            Id = 100,
            ShipTo = new Address { City = "Chennai" },
            Lines = { new Line { Product = "Keyboard", Quantity = 2 }, new Line { Product = "Mouse", Quantity = 1 } }
        };

        var dto = ValueMapper.Map<Order, OrderDto>(order);

        Console.WriteLine($"Order {dto.Id} to {dto.ShipTo!.City}");
        foreach (var line in dto.Lines!)
            Console.WriteLine($"{line.Quantity} x {line.Product}");
    }
}
#endregion
