using BenchmarkDotNet.Attributes;
using BenchmarkDotNet.Engines;
using VM = ValueMapperUtility.ValueMapper;

namespace Benchmark.Comparison;

// A pair the generator never sees: it is only named through a generic method, so a build with the
// generator has registrations for other pairs and none for this one (SG-408, #213)
public class UnseenSource
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public string Email { get; set; } = "";
    public int Age { get; set; }
    public DateTime Created { get; set; }
    public bool Active { get; set; }
    public decimal Balance { get; set; }
}

public class UnseenDto
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public string Email { get; set; } = "";
    public int Age { get; set; }
    public DateTime Created { get; set; }
    public bool Active { get; set; }
    public decimal Balance { get; set; }
}

internal static class Dispatch
{
    public static TTarget Open<TSource, TTarget>(TSource source) where TTarget : new()
        => VM.Map<TSource, TTarget>(source);

    public static UnseenSource Source() => new() { Id = 1, Name = "name", Email = "user@example.invalid", Age = 30, Active = true, Balance = 1.5m };
}

[MemoryDiagnoser]
public class UnseenBenchmarks
{
    private readonly UnseenSource _source = Dispatch.Source();

    [Benchmark]
    public UnseenDto ValueMapper() => Dispatch.Open<UnseenSource, UnseenDto>(_source);
}

[SimpleJob(RunStrategy.ColdStart, launchCount: 15, iterationCount: 1, invocationCount: 1)]
[MemoryDiagnoser]
public class ColdUnseenBenchmarks
{
    private readonly UnseenSource _source = Dispatch.Source();

    [Benchmark]
    public UnseenDto ValueMapper() => Dispatch.Open<UnseenSource, UnseenDto>(_source);
}
