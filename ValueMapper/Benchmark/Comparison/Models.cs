using ValueMapperUtility.Attribute;

namespace Benchmark.Comparison;

// Source and destination are always distinct types so that no mapper can take a
// same-type shortcut (ValueMapper.Map<T,T> returns the source reference).
public enum Status { Pending, Active, Closed }

public class FlatSource
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public string Description { get; set; } = "";
    public DateTime CreatedDate { get; set; }
    public bool IsActive { get; set; }
    public decimal Price { get; set; }
    public double Score { get; set; }
}

public class FlatDto
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public string Description { get; set; } = "";
    public DateTime CreatedDate { get; set; }
    public bool IsActive { get; set; }
    public decimal Price { get; set; }
    public double Score { get; set; }
}

public class AddressSource
{
    public string Street { get; set; } = "";
    public string City { get; set; } = "";
}

public class AddressDto
{
    public string Street { get; set; } = "";
    public string City { get; set; } = "";
}

public class CustomerSource
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public AddressSource Address { get; set; } = new();
}

public class CustomerDto
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public AddressDto Address { get; set; } = new();
}

public class NestedSource
{
    public int Id { get; set; }
    public CustomerSource Customer { get; set; } = new();
}

public class NestedDto
{
    public int Id { get; set; }
    public CustomerDto Customer { get; set; } = new();
}

public class CollectionSource
{
    public List<string> Tags { get; set; } = new();
    public int[] Numbers { get; set; } = Array.Empty<int>();
    public List<int> Widened { get; set; } = new();
}

public class CollectionDto
{
    public List<string> Tags { get; set; } = new();
    public int[] Numbers { get; set; } = Array.Empty<int>();
    public List<long> Widened { get; set; } = new();
}

public class DictionarySource
{
    public Dictionary<string, int> Counts { get; set; } = new();
    public Dictionary<int, string> Labels { get; set; } = new();
}

public class DictionaryDto
{
    public Dictionary<string, int> Counts { get; set; } = new();
    public Dictionary<int, string> Labels { get; set; } = new();
}

public class ConversionSource
{
    public int? NullableWithValue { get; set; }
    public int? NullableWithoutValue { get; set; }
    public int ToNullable { get; set; }
    public int ToLong { get; set; }
    public int ToText { get; set; }
    public string ParseToInt { get; set; } = "";
    public decimal ToDouble { get; set; }
    public Status EnumToText { get; set; }
    public Guid GuidToText { get; set; }
}

public class ConversionDto
{
    public int? NullableWithValue { get; set; }
    public int? NullableWithoutValue { get; set; }
    public int? ToNullable { get; set; }
    public long ToLong { get; set; }
    public string ToText { get; set; } = "";
    public int ParseToInt { get; set; }
    public double ToDouble { get; set; }
    public string EnumToText { get; set; } = "";
    public string GuidToText { get; set; } = "";
}

// Five levels of nesting.
public class Level5Source { public int Value { get; set; } public string Name { get; set; } = ""; }
public class Level4Source { public int Value { get; set; } public Level5Source Child { get; set; } = new(); }
public class Level3Source { public int Value { get; set; } public Level4Source Child { get; set; } = new(); }
public class Level2Source { public int Value { get; set; } public Level3Source Child { get; set; } = new(); }
public class Level1Source { public int Value { get; set; } public Level2Source Child { get; set; } = new(); }
public class Level5Dto { public int Value { get; set; } public string Name { get; set; } = ""; }
public class Level4Dto { public int Value { get; set; } public Level5Dto Child { get; set; } = new(); }
public class Level3Dto { public int Value { get; set; } public Level4Dto Child { get; set; } = new(); }
public class Level2Dto { public int Value { get; set; } public Level3Dto Child { get; set; } = new(); }
public class Level1Dto { public int Value { get; set; } public Level2Dto Child { get; set; } = new(); }

// Scalars, a nested graph and a list of objects in one root.
public class LineSource { public int ProductId { get; set; } public string Product { get; set; } = ""; public int Quantity { get; set; } public decimal Price { get; set; } }
public class LineDto { public int ProductId { get; set; } public string Product { get; set; } = ""; public int Quantity { get; set; } public decimal Price { get; set; } }

public class OrderSource
{
    public int Id { get; set; }
    public DateTime Placed { get; set; }
    public Status Status { get; set; }
    public CustomerSource Customer { get; set; } = new();
    public List<LineSource> Lines { get; set; } = new();
}

public class OrderDto
{
    public int Id { get; set; }
    public DateTime Placed { get; set; }
    public Status Status { get; set; }
    public CustomerDto Customer { get; set; } = new();
    public List<LineDto> Lines { get; set; } = new();
}

// Large object graph: many orders, each with its customer and lines
public class GraphSource { public List<OrderSource> Orders { get; set; } = new(); }
public class GraphDto { public List<OrderDto> Orders { get; set; } = new(); }

// Custom mapping: two renamed properties and one ignored property.
public class RenamedSource
{
    public int UserId { get; set; }
    public string FullName { get; set; } = "";
    public string Email { get; set; } = "";
    public string Secret { get; set; } = "";
}

public class RenamedDto
{
    [ValueMapperMapping("UserId")]
    public int Id { get; set; }
    [ValueMapperMapping("FullName")]
    public string DisplayName { get; set; } = "";
    public string Email { get; set; } = "";
    [ValueMapperIgnore]
    public string Secret { get; set; } = "";
}

// Nullable values copied to nullable values, one of them empty.
public class NullableSource { public int? Number { get; set; } public int? Missing { get; set; } public DateTime? When { get; set; } public decimal? Amount { get; set; } public bool? Flag { get; set; } }
public class NullableDto { public int? Number { get; set; } public int? Missing { get; set; } public DateTime? When { get; set; } public decimal? Amount { get; set; } public bool? Flag { get; set; } }
