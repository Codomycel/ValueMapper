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
    public static partial GraphDto Map(GraphSource source);

    [MapProperty(nameof(RenamedSource.UserId), nameof(RenamedDto.Id))]
    [MapProperty(nameof(RenamedSource.FullName), nameof(RenamedDto.DisplayName))]
    [MapperIgnoreTarget(nameof(RenamedDto.Secret))]
    [MapperIgnoreSource(nameof(RenamedSource.Secret))]
    public static partial RenamedDto Map(RenamedSource source);
    public static partial NullableDto Map(NullableSource source);
    public static partial FlatDto[] Map(FlatSource[] source);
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
        cfg.CreateMap<NullableSource, NullableDto>();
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
        cfg.CreateMap<GraphSource, GraphDto>();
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
