#region full
using ValueMapperUtility;

namespace Examples.Constructors;

public class Person { public string Name { get; set; } = ""; public int Age { get; set; } public string City { get; set; } = ""; }

// A positional record: no parameterless constructor, so Map does not accept it.
public record PersonRecord(string Name, int Age);

// A get-only class whose second parameter has a default value.
public class PersonCard
{
    public PersonCard(string name, string title = "Guest") => (Name, Title) = (name, title);

    public string Name { get; }
    public string Title { get; }
    public string City { get; init; } = "";
}

public static class Example
{
    public static void Run()
    {
        var person = new Person { Name = "Ada", Age = 36, City = "London" };

        Console.WriteLine(ValueMapper.Create<Person, PersonRecord>(person));

        // The unmatched parameter keeps its default; City is set during construction.
        var card = ValueMapper.Create<Person, PersonCard>(person);
        Console.WriteLine($"{card.Name} {card.Title} {card.City}");

        var records = ValueMapper.CreateList<Person, PersonRecord>(new[] { person, new Person { Name = "Bob", Age = 20 } });
        Console.WriteLine(string.Join(", ", records.Select(r => r.Name)));

        var report = ValueMapper.GetCreationReport<Person, PersonCard>();
        Console.WriteLine($"mapped: {string.Join(", ", report.MappedProperties)}");
        Console.WriteLine($"unmapped: {string.Join(", ", report.UnmappedProperties)}");
    }
}
#endregion
