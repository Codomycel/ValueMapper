using System.Reflection;
using ValueMapperUtility;
using ValueMapperUtility.Attribute;

namespace UnitTestXUnitNet6
{
    public class ConstructorTests
    {
        public class Person
        {
            public int Id { get; set; }
            public string Name { get; set; } = "";
            public string Age { get; set; } = "";
            public string Note { get; set; } = "";
            public Address? Home { get; set; }
        }

        public class Address
        {
            public string City { get; set; } = "";
        }

        public class GetOnly
        {
            public GetOnly(int id, string name)
            {
                Id = id;
                Name = name;
            }

            public int Id { get; }
            public string Name { get; }
            public string? Note { get; init; }
        }

        public class Overloads
        {
            public Overloads(int id) { Used = 1; }
            public Overloads(int id, string name) { Used = 2; }
            public Overloads(int id, string name, bool missing) { Used = 3; }
            public int Used { get; }
        }

        public class Tie
        {
            public Tie(int id) { }
            public Tie(string name) { }
        }

        public class Defaults
        {
            public Defaults(int id, string title = "none", DayOfWeek day = DayOfWeek.Friday, int? score = 7)
            {
                Id = id;
                Title = title;
                Day = day;
                Score = score;
            }

            public int Id { get; }
            public string Title { get; }
            public DayOfWeek Day { get; }
            public int? Score { get; }
        }

        public class Unmatched
        {
            public Unmatched(int id, string surname) { }
        }

        public class Converted
        {
            public Converted(int age) => Age = age;
            public int Age { get; }
        }

        public class Throwing
        {
            public Throwing(int id) => throw new InvalidDataException("boom");
        }

        public class Renamed
        {
            public Renamed(string title, string note = "kept")
            {
                Title = title;
                Note = note;
            }

            [ValueMapperMapping("Name")]
            public string Title { get; }

            [ValueMapperIgnore]
            public string Note { get; }
        }

        public record AddressRecord(string City);

        public record PersonRecord(int Id, string Name, AddressRecord? Home);

        public record struct Point(int Id, string Name);

        public class Plain
        {
            public int Id { get; set; }
            public string Name { get; set; } = "";
        }

        public class Node
        {
            public int Id { get; set; }
            public Node? Next { get; set; }
        }

        public record NodeRecord(int Id, NodeRecord? Next);

        public record Line(int Id);

        public class LineSource
        {
            public int Id { get; set; }
        }

        public class OrderSource
        {
            public List<LineSource?>? Lines { get; set; }
            public LineSource[]? Extra { get; set; }
        }

        public record OrderRecord(IReadOnlyList<Line?>? Lines, Line[]? Extra);

        public record Positional(int Id)
        {
            public string Name { get; init; } = "";
        }

        public record Parameterless
        {
            public int Id { get; set; }
            public string Name { get; init; } = "";
        }

        [Fact]
        public void PositionalRecord_AlsoSetsInitProperties()
            => Assert.Equal(new Positional(5) { Name = "Ada" }, ValueMapper.Create<Person, Positional>(Sample()));

        [Fact]
        public void RecordWithParameterlessConstructor_MapsAsMapDoes()
            => Assert.Equal(ValueMapper.Map<Person, Parameterless>(Sample()), ValueMapper.Create<Person, Parameterless>(Sample()));

        [Fact]
        public void ListsAndArraysOfRecords_AreBuilt_KeepingNulls()
        {
            var source = new OrderSource
            {
                Lines = new List<LineSource?> { new LineSource { Id = 1 }, null, new LineSource { Id = 3 } },
                Extra = new[] { new LineSource { Id = 4 } },
            };

            var result = ValueMapper.Create<OrderSource, OrderRecord>(source);
            var empty = ValueMapper.Create<OrderSource, OrderRecord>(new OrderSource());

            Assert.Equal(new Line?[] { new Line(1), null, new Line(3) }, result.Lines);
            Assert.Equal(new[] { new Line(4) }, result.Extra);
            Assert.Null(empty.Lines);
            Assert.Null(empty.Extra);
        }

        public class Immutable
        {
            public Immutable(int id) => Id = id;
            public int Id { get; }
            public string Name { get; } = "computed";
            public string Note { get; init; } = "";
        }

        public record Chain(int Id, Chain? Next);

        public class ChainSource
        {
            public int Id { get; set; }
            public ChainSource? Next { get; set; }
        }

        public class Guarded
        {
            public static int Built;

            public Guarded(int id)
            {
                if (id < 0) throw new ArgumentOutOfRangeException(nameof(id));
                Built++;
            }
        }

        public class InitOnly
        {
            public int Id { get; init; }
        }

        [Fact]
        public void CreationReport_NamesGetOnlyPropertiesNoParameterCovers()
        {
            var report = ValueMapper.GetCreationReport<Person, Immutable>();

            Assert.Equal(new[] { "Id", "Note" }, report.MappedProperties.OrderBy(n => n));
            Assert.Equal(new[] { "Name" }, report.UnmappedProperties);
            Assert.Equal("computed", ValueMapper.Create<Person, Immutable>(Sample()).Name);
            Assert.Throws<InvalidOperationException>(() => ValueMapper.GetCreationReport<Person, Unmatched>());
        }

        [Fact]
        public void NestedImmutableGraph_StopsAtTheDepthLimit()
        {
            var source = new ChainSource { Id = 0 };
            for (var i = 1; i <= ValueMapper.MaxMappingDepth + 5; i++)
                source = new ChainSource { Id = i, Next = source };

            var depth = 0;
            for (var node = ValueMapper.Create<ChainSource, Chain>(source).Next; node != null; node = node.Next)
                depth++;

            Assert.Equal(ValueMapper.MaxMappingDepth, depth);
        }

        [Fact]
        public void ThrowingConstructor_LeavesNoObject()
        {
            var source = Sample();
            source.Id = -1;
            Guarded? result = null;
            var built = Guarded.Built;

            Assert.Throws<TargetInvocationException>(() => result = ValueMapper.Create<Person, Guarded>(source));

            Assert.Null(result);
            Assert.Equal(built, Guarded.Built);
        }

        [Fact]
        public void InitProperty_IsWrittenOnAnExistingInstance()
        {
            var existing = new InitOnly { Id = 1 };

            ValueMapper.MapToExisting(Sample(), existing);

            Assert.Equal(5, existing.Id);
        }

        private static Person Sample() => new()
        {
            Id = 5,
            Name = "Ada",
            Age = "36",
            Note = "n",
            Home = new Address { City = "London" },
        };

        [Fact]
        public void GetOnlyProperties_AreSetByConstructor_AndInitPropertiesAfterIt()
        {
            var result = ValueMapper.Create<Person, GetOnly>(Sample());

            Assert.Equal((5, "Ada", "n"), (result.Id, result.Name, result.Note));
        }

        [Fact]
        public void MostMatchedEligibleConstructor_IsUsed()
            => Assert.Equal(2, ValueMapper.Create<Person, Overloads>(Sample()).Used);

        [Fact]
        public void Tie_IsReported_NamingBothConstructors()
        {
            var error = Assert.Throws<InvalidOperationException>(() => ValueMapper.Create<Person, Tie>(Sample()));

            Assert.Contains("(Int32 id)", error.Message);
            Assert.Contains("(String name)", error.Message);
        }

        [Fact]
        public void UnmatchedParameters_TakeDeclaredDefaults()
        {
            var result = ValueMapper.Create<Person, Defaults>(Sample());

            Assert.Equal((5, "none", DayOfWeek.Friday, 7), (result.Id, result.Title, result.Day, result.Score));
        }

        [Fact]
        public void UnmatchedParameterWithoutDefault_IsNamed()
        {
            var error = Assert.Throws<InvalidOperationException>(() => ValueMapper.Create<Person, Unmatched>(Sample()));

            Assert.Contains("surname", error.Message);
        }

        [Fact]
        public void Arguments_FollowPropertyConversionRules()
        {
            Assert.Equal(36, ValueMapper.Create<Person, Converted>(Sample()).Age);

            var invalid = Sample();
            invalid.Age = "not a number";
            Assert.Equal(0, ValueMapper.Create<Person, Converted>(invalid).Age);
        }

        [Fact]
        public void ConstructorFailure_IsWrappedAsForNewDestinations()
        {
            var error = Assert.Throws<TargetInvocationException>(() => ValueMapper.Create<Person, Throwing>(Sample()));

            Assert.IsType<InvalidDataException>(error.InnerException);
        }

        [Fact]
        public void PropertyAttributes_ApplyToTheParameterOfTheSameName()
        {
            var result = ValueMapper.Create<Person, Renamed>(Sample());

            Assert.Equal(("Ada", "kept"), (result.Title, result.Note));
        }

        [Fact]
        public void Records_AreBuilt_IncludingNestedOnes()
        {
            var result = ValueMapper.Create<Person, PersonRecord>(Sample());

            Assert.Equal(new PersonRecord(5, "Ada", new AddressRecord("London")), result);
        }

        [Fact]
        public void RecordStruct_IsBuiltThroughItsConstructor()
            => Assert.Equal(new Point(5, "Ada"), ValueMapper.Create<Person, Point>(Sample()));

        [Fact]
        public void NullableDestination_IsRejected()
            => Assert.Throws<InvalidOperationException>(() => ValueMapper.Create<Person, Point?>(Sample()));

        [Fact]
        public void ParameterlessDestination_MapsAsMapDoes()
        {
            var result = ValueMapper.Create<Person, Plain>(Sample());

            Assert.Equal((5, "Ada"), (result.Id, result.Name));
        }

        [Fact]
        public void CycleThroughConstructorArguments_EndsInNull()
        {
            var node = new Node { Id = 1 };
            node.Next = new Node { Id = 2, Next = node };

            var result = ValueMapper.Create<Node, NodeRecord>(node);

            Assert.Equal(new NodeRecord(1, new NodeRecord(2, null)), result);
        }

        [Fact]
        public void CreateList_KeepsOrder_AndRejectsNullItems()
        {
            var second = Sample();
            second.Id = 6;

            var result = ValueMapper.CreateList<Person, GetOnly>(new[] { Sample(), second });
            var plain = ValueMapper.CreateList<Person, Plain>(new[] { Sample(), second });

            Assert.Equal(new[] { 5, 6 }, result.Select(r => r.Id));
            Assert.Equal(new[] { 5, 6 }, plain.Select(r => r.Id));
            Assert.Throws<ArgumentNullException>(() => ValueMapper.CreateList<Person, GetOnly>(new Person[] { null! }));
        }

#if NET7_0_OR_GREATER
        public class WithRequired
        {
            public required int Id { get; init; }
            public required string Surname { get; init; }
        }

        public record RequiredRecord(int Id)
        {
            public required string Name { get; init; }
        }

        [Fact]
        public void RequiredMemberOnRecord_IsSet()
            => Assert.Equal("Ada", ValueMapper.Create<Person, RequiredRecord>(Sample()).Name);

        public class RequiredPresent
        {
            public required int Id { get; init; }
            public required string Name { get; set; }
        }

        [Fact]
        public void RequiredMembers_AreSatisfiedOrReported()
        {
            var result = ValueMapper.Create<Person, RequiredPresent>(Sample());
            var error = Assert.Throws<InvalidOperationException>(() => ValueMapper.Create<Person, WithRequired>(Sample()));

            Assert.Equal((5, "Ada"), (result.Id, result.Name));
            Assert.Contains("Surname", error.Message);
        }
#endif
    }
}
