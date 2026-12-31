#region full
using ValueMapperUtility;

namespace Examples.SameType;

public class Settings { public string Theme { get; set; } = ""; }

public static class Example
{
    public static void Run()
    {
        var settings = new Settings { Theme = "dark" };

        // Identical types are not copied: you get the same instance back.
        Console.WriteLine(ReferenceEquals(settings, ValueMapper.Map(settings)));
        Console.WriteLine(ReferenceEquals(settings, ValueMapper.Map<Settings, Settings>(settings)));
    }
}
#endregion
