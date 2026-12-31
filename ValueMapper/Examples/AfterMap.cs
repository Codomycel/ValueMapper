#region full
using ValueMapperUtility;

namespace Examples.AfterMap;

public class Person { public string First { get; set; } = ""; public string Last { get; set; } = ""; }
public class PersonDto { public string First { get; set; } = ""; public string Last { get; set; } = ""; public string Display { get; set; } = ""; }

public static class Example
{
    public static void Run()
    {
        var person = new Person { First = "Kavi", Last = "Raj" };

        var one = ValueMapper.Map<Person, PersonDto>(person, (s, d) => d.Display = $"{s.Last}, {s.First}");
        var many = ValueMapper.MapList<Person, PersonDto>(new[] { person }, (s, d) => d.Display = s.First.ToUpperInvariant());

        Console.WriteLine(one.Display);
        Console.WriteLine(many[0].Display);
    }
}
#endregion
