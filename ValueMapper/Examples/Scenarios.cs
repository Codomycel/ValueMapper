#region full
using ValueMapperUtility;
using ValueMapperUtility.Attribute;

namespace Examples.Scenarios;

public enum Priority { Normal, Urgent }

public class Ticket
{
    public int Number { get; set; }
    public string Summary { get; set; } = "";
    public string Priority { get; set; } = "";
    public string Audit { get; set; } = "";
    public Dictionary<int, string> Tags { get; set; } = new();
    public Person? Owner { get; set; }
}

public class Person { public string Name { get; set; } = ""; public Person? Manager { get; set; } }
public class PersonDto { public string Name { get; set; } = ""; public PersonDto? Manager { get; set; } }

public class TicketDto
{
    public string Number { get; set; } = "";                    // number to text
    [ValueMapperMapping("Summary")] public string Title { get; set; } = "";
    public Priority Priority { get; set; }
    [ValueMapperIgnore] public string Audit { get; set; } = "";
    public Dictionary<int, string>? Tags { get; set; }
    public PersonDto? Owner { get; set; }
}

public static class Example
{
    public static void Run()
    {
        var owner = new Person { Name = "Meena" };
        owner.Manager = new Person { Name = "Arun", Manager = owner }; // a cycle of two

        var ticket = new Ticket
        {
            Number = 12,
            Summary = "Printer offline",
            Priority = "URGENT",
            Audit = "internal",
            Tags = { [1] = "hardware" },
            Owner = owner
        };

        var dto = ValueMapper.Map<Ticket, TicketDto>(ticket);
        Console.WriteLine($"{dto.Number} {dto.Title} {dto.Priority} '{dto.Audit}'");

        ticket.Tags[1] = "changed"; // the dictionary was copied
        Console.WriteLine(dto.Tags![1]);

        var depth = 0;
        for (var person = dto.Owner; person != null; person = person.Manager)
            depth++;
        Console.WriteLine($"{dto.Owner!.Manager!.Name} {depth <= ValueMapper.MaxMappingDepth + 1}");

        // A missing nested object stays missing
        Console.WriteLine(ValueMapper.Map<Ticket, TicketDto>(new Ticket { Priority = "normal" }).Owner is null);

        // Many threads may share one pair, and a failure on one does not affect the others
        var failures = 0;
        Parallel.For(0, 100, i =>
        {
            var source = new Ticket { Number = i, Priority = i % 10 == 0 ? "unknown" : "normal" };
            if (!ValueMapper.TryMap<Ticket, TicketDto>(source, out _))
                Interlocked.Increment(ref failures);
        });
        Console.WriteLine(failures);

        var report = ValueMapper.GetMappingReport<Ticket, TicketDto>();
        Console.WriteLine(string.Join(", ", report.IgnoredProperties));
    }
}
#endregion
