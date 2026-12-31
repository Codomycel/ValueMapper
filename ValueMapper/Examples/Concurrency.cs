#region full
using ValueMapperUtility;

namespace Examples.Concurrency;

public class Reading { public int Sensor { get; set; } public double Value { get; set; } }
public class ReadingDto { public int Sensor { get; set; } public double Value { get; set; } }

public static class Example
{
    public static void Run()
    {
        var results = new ReadingDto[1000];

        // No set-up and no locking: any thread may map at any time.
        Parallel.For(0, results.Length, i =>
            results[i] = ValueMapper.Map<Reading, ReadingDto>(new Reading { Sensor = i, Value = i / 2.0 }));

        Console.WriteLine(results.Sum(r => (long)r.Sensor));
    }
}
#endregion
