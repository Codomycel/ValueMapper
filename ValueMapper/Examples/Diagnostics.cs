#region full
using ValueMapperUtility;
using ValueMapperUtility.Attribute;

namespace Examples.Diagnostics;

public class Source { public string Name { get; set; } = ""; public string Code { get; set; } = ""; }
public class Target
{
    public string Name { get; set; } = "";
    [ValueMapperIgnore] public string Code { get; set; } = "";
    public string Notes { get; set; } = "";
}

public static class Example
{
    public static void Run()
    {
        var report = ValueMapper.GetMappingReport<Source, Target>();
        Console.WriteLine("Mapped: " + string.Join(", ", report.MappedProperties));
        Console.WriteLine("Ignored: " + string.Join(", ", report.IgnoredProperties));
        Console.WriteLine("Unmapped: " + string.Join(", ", report.UnmappedProperties));

        ValueMapper.PreWarmMapping<Source, Target>(); // build at start-up
        ValueMapper.Clear<Source, Target>();          // discard one mapping
        ValueMapper.ClearCaches();                    // discard all of them

        Console.WriteLine(ValueMapper.Map<Source, Target>(new Source { Name = "still works" }).Name);
    }
}
#endregion
