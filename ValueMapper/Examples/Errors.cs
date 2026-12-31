#region full
using ValueMapperUtility;

namespace Examples.Errors;

public enum Level { Low, High }
public class Input { public string Level { get; set; } = ""; }
public class Output { public Level Level { get; set; } }

public static class Example
{
    public static void Run()
    {
        // TryMap reports failure instead of throwing.
        var ok = ValueMapper.TryMap<Input, Output>(new Input { Level = "medium" }, out var result);
        Console.WriteLine($"{ok} {result is null}");

        // Map throws for text that names no enum value.
        try { ValueMapper.Map<Input, Output>(new Input { Level = "medium" }); }
        catch (ArgumentException) { Console.WriteLine("ArgumentException"); }

        // A null source is rejected.
        try { ValueMapper.Map<Input, Output>(null!); }
        catch (ArgumentNullException) { Console.WriteLine("ArgumentNullException"); }

        // So is a null item in a list; the message gives its position.
        try { ValueMapper.MapList<Input, Output>(new Input?[] { new() { Level = "low" }, null }!); }
        catch (ArgumentNullException ex) { Console.WriteLine(ex.Message.Split(" (")[0]); }
    }
}
#endregion
