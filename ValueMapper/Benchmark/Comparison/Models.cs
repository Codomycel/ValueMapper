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
