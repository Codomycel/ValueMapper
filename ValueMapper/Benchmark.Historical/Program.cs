using BenchmarkDotNet.Running;
using Benchmark.Comparison;
using VM = ValueMapperUtility.ValueMapper;

namespace Benchmark;

public class Program
{
    private static readonly Dictionary<string, Action> Scenarios = new()
    {
        ["Flat"] = () => Run("Flat", TestData.Flat(), ManualMapper.Map, s => VM.Map<FlatSource, FlatDto>(s)),
        ["Nested"] = () => Run("Nested", TestData.Nested(), ManualMapper.Map, s => VM.Map<NestedSource, NestedDto>(s)),
        ["Collection"] = () => Run("Collection", TestData.Collection(), ManualMapper.Map, s => VM.Map<CollectionSource, CollectionDto>(s)),
        ["Dictionary"] = () => Run("Dictionary", TestData.Dictionary(), ManualMapper.Map, s => VM.Map<DictionarySource, DictionaryDto>(s)),
        ["Conversion"] = () => Run("Conversion", TestData.Conversion(), ManualMapper.Map, s => VM.Map<ConversionSource, ConversionDto>(s)),
        ["Graph"] = () => Run("Graph", TestData.Graph(10), ManualMapper.Map, s => VM.Map<GraphSource, GraphDto>(s)),
        ["Deep"] = () => Run("Deep", TestData.Deep(), ManualMapper.Map, s => VM.Map<Level1Source, Level1Dto>(s)),
        ["Order"] = () => Run("Order", TestData.Order(), ManualMapper.Map, s => VM.Map<OrderSource, OrderDto>(s)),
        ["Renamed"] = () => Run("Renamed", TestData.Renamed(), ManualMapper.Map, s => VM.Map<RenamedSource, RenamedDto>(s)),
        ["Nullable"] = () => Run("Nullable", TestData.Nullable(), ManualMapper.Map, s => VM.Map<NullableSource, NullableDto>(s)),
        ["Array"] = () => Run("Array", TestData.Array(), ManualMapper.Map, s => VM.MapList<FlatSource, FlatDto>(s).ToArray()),
        ["Bulk"] = () => Run("Bulk", TestData.Bulk(1000), ManualMapper.Map, s => VM.MapList<FlatSource, FlatDto>(s))
    };

    // Reports a difference instead of failing: it is a finding about 1.2.7, listed in the reports.
    public static void Verify(string scenario) => Scenarios[scenario]();

    private static void Run<TSource, TResult>(string name, TSource source, Func<TSource, TResult> manual, Func<TSource, TResult> mapper)
        where TSource : class
    {
        try
        {
            Equivalence.Check(name, source, manual(source), ("ValueMapper 1.2.7", mapper(source)));
            Console.WriteLine($"{name}: equivalent");
        }
        catch (InvalidOperationException ex)
        {
            Console.WriteLine(ex.Message);
            Console.WriteLine($"  1.2.7: {System.Text.Json.JsonSerializer.Serialize(mapper(source))}");
        }
    }

    public static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "verify")
        {
            foreach (var scenario in Scenarios.Keys)
                Verify(scenario);
            return 0;
        }

        var summaries = BenchmarkSwitcher.FromAssembly(typeof(Program).Assembly)
            .Run(args.Length == 0 ? new[] { "--filter", "*" } : args);

        var failed = summaries.Any(s => s.HasCriticalValidationErrors || s.Reports.Any(r => !r.Success));
        return failed ? 1 : 0;
    }
}
