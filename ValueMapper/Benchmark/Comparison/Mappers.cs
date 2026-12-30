using Microsoft.Extensions.Logging.Abstractions;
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
    public static partial Level1Dto Map(Level1Source source);
    public static partial OrderDto Map(OrderSource source);

    [MapProperty(nameof(RenamedSource.UserId), nameof(RenamedDto.Id))]
    [MapProperty(nameof(RenamedSource.FullName), nameof(RenamedDto.DisplayName))]
    [MapperIgnoreTarget(nameof(RenamedDto.Secret))]
    [MapperIgnoreSource(nameof(RenamedSource.Secret))]
    public static partial RenamedDto Map(RenamedSource source);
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

    public static Level1Dto Map(Level1Source s) => new()
    {
        Value = s.Value,
        Child = new Level2Dto
        {
            Value = s.Child.Value,
            Child = new Level3Dto
            {
                Value = s.Child.Child.Value,
                Child = new Level4Dto
                {
                    Value = s.Child.Child.Child.Value,
                    Child = new Level5Dto { Value = s.Child.Child.Child.Child.Value, Name = s.Child.Child.Child.Child.Name }
                }
            }
        }
    };

    public static OrderDto Map(OrderSource s)
    {
        var lines = new List<LineDto>(s.Lines.Count);
        foreach (var line in s.Lines)
            lines.Add(new LineDto { ProductId = line.ProductId, Product = line.Product, Quantity = line.Quantity, Price = line.Price });

        return new OrderDto
        {
            Id = s.Id,
            Placed = s.Placed,
            Status = s.Status,
            Customer = new CustomerDto
            {
                Id = s.Customer.Id,
                Name = s.Customer.Name,
                Address = new AddressDto { Street = s.Customer.Address.Street, City = s.Customer.Address.City }
            },
            Lines = lines
        };
    }

    public static RenamedDto Map(RenamedSource s) => new() { Id = s.UserId, DisplayName = s.FullName, Email = s.Email };

    public static List<FlatDto> Map(List<FlatSource> source)
    {
        var result = new List<FlatDto>(source.Count);
        foreach (var item in source)
            result.Add(Map(item));
        return result;
    }
}

/// <summary>
/// AutoMapper setup. Built on first use so cold-start benchmarks include its configuration cost.
/// No license key is configured; this project is never shipped.
/// </summary>
public static class AutoMap
{
    public static readonly global::AutoMapper.IMapper Instance = new global::AutoMapper.MapperConfiguration(cfg =>
    {
        cfg.CreateMap<FlatSource, FlatDto>();
        cfg.CreateMap<AddressSource, AddressDto>();
        cfg.CreateMap<CustomerSource, CustomerDto>();
        cfg.CreateMap<NestedSource, NestedDto>();
        cfg.CreateMap<CollectionSource, CollectionDto>();
        cfg.CreateMap<DictionarySource, DictionaryDto>();
        cfg.CreateMap<ConversionSource, ConversionDto>();
        cfg.CreateMap<Level5Source, Level5Dto>();
        cfg.CreateMap<Level4Source, Level4Dto>();
        cfg.CreateMap<Level3Source, Level3Dto>();
        cfg.CreateMap<Level2Source, Level2Dto>();
        cfg.CreateMap<Level1Source, Level1Dto>();
        cfg.CreateMap<LineSource, LineDto>();
        cfg.CreateMap<OrderSource, OrderDto>();
        cfg.CreateMap<RenamedSource, RenamedDto>()
            .ForMember(d => d.Id, o => o.MapFrom(s => s.UserId))
            .ForMember(d => d.DisplayName, o => o.MapFrom(s => s.FullName))
            .ForMember(d => d.Secret, o => o.Ignore());
    }, NullLoggerFactory.Instance).CreateMapper();
}

/// <summary>The only Mapster configuration any scenario needs.</summary>
public static class MapsterSetup
{
    private static readonly bool Configured = Configure();

    public static void Ensure() => _ = Configured;

    private static bool Configure()
    {
        global::Mapster.TypeAdapterConfig<RenamedSource, RenamedDto>.NewConfig()
            .Map(d => d.Id, s => s.UserId)
            .Map(d => d.DisplayName, s => s.FullName)
            .Ignore(d => d.Secret);
        return true;
    }
}
