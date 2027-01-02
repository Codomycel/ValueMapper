using Mapster;

namespace Benchmark.Comparison;

// The interface Mapster.Tool generates a mapper from at build time. Regenerate after changing it
// or the models; the command is in the benchmark README.
[Mapper]
public interface IMapsterCodeGen
{
    FlatDto Map(FlatSource source);
    NestedDto Map(NestedSource source);
    CollectionDto Map(CollectionSource source);
    DictionaryDto Map(DictionarySource source);
    ConversionDto Map(ConversionSource source);
    List<FlatDto> Map(List<FlatSource> source);
    Level1Dto Map(Level1Source source);
    OrderDto Map(OrderSource source);
    GraphDto Map(GraphSource source);
    RenamedDto Map(RenamedSource source);
    NullableDto Map(NullableSource source);
    FlatDto[] Map(FlatSource[] source);
}

// The configuration MapsterSetup applies at run time, in the form the tool reads
public class MapsterCodeGenRegister : IRegister
{
    public void Register(TypeAdapterConfig config)
        => config.NewConfig<RenamedSource, RenamedDto>()
            .Map(d => d.Id, s => s.UserId)
            .Map(d => d.DisplayName, s => s.FullName)
            .Ignore(d => d.Secret);
}

// The generated class itself, not the interface, so that the call is direct as Mapperly's is
public static class MapsterGen
{
    private static readonly Generated.MapsterCodeGen Mapper = new();

    public static FlatDto Map(FlatSource s) => Mapper.Map(s);
    public static NestedDto Map(NestedSource s) => Mapper.Map(s);
    public static CollectionDto Map(CollectionSource s) => Mapper.Map(s);
    public static DictionaryDto Map(DictionarySource s) => Mapper.Map(s);
    public static ConversionDto Map(ConversionSource s) => Mapper.Map(s);
    public static List<FlatDto> Map(List<FlatSource> s) => Mapper.Map(s);
    public static Level1Dto Map(Level1Source s) => Mapper.Map(s);
    public static OrderDto Map(OrderSource s) => Mapper.Map(s);
    public static GraphDto Map(GraphSource s) => Mapper.Map(s);
    public static RenamedDto Map(RenamedSource s) => Mapper.Map(s);
    public static NullableDto Map(NullableSource s) => Mapper.Map(s);
    public static FlatDto[] Map(FlatSource[] s) => Mapper.Map(s);
}
