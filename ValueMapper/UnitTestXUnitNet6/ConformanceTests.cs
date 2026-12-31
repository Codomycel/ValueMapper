using System.Collections;
using System.Globalization;
using System.Reflection;
using ValueMapperUtility;
using ValueMapperUtility.Attribute;

// One scenario per rule of design/mapping-semantics.md, named after the rule ID. Every scenario
// runs on a freshly cleared pair and again after it is hot. Test projects that add the generator
// compile this same file, so generated mappings must satisfy the same assertions.
namespace UnitTestXUnitNet6.Conformance
{
    public class ConformanceTests
    {
        private static void Check<TSrc, TDst>(Func<TSrc> make, Action<TSrc, TDst> verify) where TDst : new()
        {
            ValueMapper.Clear<TSrc, TDst>();
            for (var use = 0; use < 40; use++)
            {
                var source = make();
                var destination = ValueMapper.Map<TSrc, TDst>(source);
                if (use is 0 or 39)
                    verify(source, destination);
            }
        }

        [Fact]
        public void M1_OnlyPublicInstancePropertiesTakePart() =>
            Check<Members, MembersDto>(() => new Members { Field = 1 }, (_, d) => Assert.Equal(0, d.Field));

        [Fact]
        public void M2_M3_NonPublicAccessorsAreUsed() =>
            Check<Accessors, AccessorsDto>(() => new Accessors(), (_, d) =>
            {
                Assert.Equal(1, d.Private);
                Assert.Equal(2, d.Protected);
                Assert.Equal(3, d.Internal);
                Assert.Equal(4, d.Init);
                Assert.Equal(5, d.Hidden);
            });

        [Fact]
        public void M3_InitAndPrivateSettersAreWrittenOnExistingObjects()
        {
            var destination = new AccessorsDto();
            ValueMapper.MapToExisting(new Accessors(), destination);
            Assert.Equal(1, destination.Private);
            Assert.Equal(4, destination.Init);
        }

        [Fact]
        public void M4_M5_AttributesDecideSourceAndExclusion() =>
            Check<Named, NamedDto>(() => new Named(), (_, d) =>
            {
                Assert.Equal("renamed", d.FromDestination);
                Assert.Equal("back", d.Target);
                Assert.Null(d.Skipped);
                Assert.Null(d.InheritedSkipped);
                Assert.Equal("case", d.casing);
            });

        [Fact]
        public void M6_IgnoredSetUsesItsOwnComparer()
        {
            var exact = ValueMapper.Map<Named, NamedDto>(new Named(), new HashSet<string> { "CASING" });
            var loose = ValueMapper.Map<Named, NamedDto>(new Named(), new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "CASING" });
            Assert.Equal("case", exact.casing);
            Assert.Null(loose.casing);
        }

        [Fact]
        public void M7_InheritedInterfacePropertiesAreNotMapped()
        {
            Check<IChild, ChildDto>(() => new Child(), (_, d) =>
            {
                Assert.Equal(0, d.FromBase);
                Assert.Equal(2, d.Own);
            });
            Check<Derived, ChildDto>(() => new Derived(), (_, d) => Assert.Equal(1, d.FromBase));
        }

        [Fact]
        public void M8_AmbiguousSourceNamesFailThePair()
        {
            Assert.Throws<TypeInitializationException>(() => ValueMapper.Map<Ambiguous, MembersDto>(new Ambiguous()));
        }

        [Fact]
        public void Conversions_FollowTheTable() =>
            Check<Values, ValuesDto>(() => new Values(), (_, d) =>
            {
                Assert.Equal(7L, d.Widened);
                Assert.Equal(12, d.Parsed);
                Assert.Equal(0, d.BadNumber);
                Assert.Equal(3, d.Wrapped);
                Assert.Equal(9, d.FromNull);
                Assert.Equal(Colour.Blue, d.ByName);
                Assert.Equal(Colour.Red, d.FromEmpty);
                Assert.Equal(Colour.Blue, d.ByValue);
                Assert.Equal("Blue", d.Name);
                Assert.Equal(Shade.Light, d.OtherEnum);
                Assert.Equal(Guid.Empty, d.BadGuid);
                Assert.Equal(TimeSpan.FromHours(1), d.Span);
                Assert.Null(d.Site);
            });

        [Fact]
        public void Conversions_UseTheCurrentCulture()
        {
            var before = CultureInfo.CurrentCulture;
            try
            {
                CultureInfo.CurrentCulture = new CultureInfo("de-DE");
                Check<Fraction, Text>(() => new Fraction { Value = 1.5 }, (_, d) => Assert.Equal("1,5", d.Value));
            }
            finally
            {
                CultureInfo.CurrentCulture = before;
            }
        }

        [Fact]
        public void C1_AFailingPropertyLeavesTheOthers() =>
            Check<Failing, FailingDto>(() => new Failing(), (_, d) =>
            {
                Assert.Equal(9, d.Broken);
                Assert.Equal(1, d.Fine);
            });

        [Fact]
        public void C2_C5_InvalidEnumNamesPropagate()
        {
            Assert.Throws<ArgumentException>(() => ValueMapper.Map<Text, ColourDto>(new Text { Value = "nope" }));
            Assert.False(ValueMapper.TryMap<Text, ColourDto>(new Text { Value = "nope" }, out var destination));
            Assert.Null(destination);
        }

        [Fact]
        public void C3_NullSourceThrows() =>
            Assert.Throws<ArgumentNullException>(() => ValueMapper.Map<Members, MembersDto>(null!));

        [Fact]
        public void C4_ThrowingConstructorIsWrapped()
        {
            for (var use = 0; use < 40; use++)
                Assert.Throws<TargetInvocationException>(() => ValueMapper.Map<Members, Unbuildable>(new Members()));
        }

        [Fact]
        public void C6_StructDestinationStaysUnpopulated() =>
            Check<Members, StructDto>(() => new Members { Value = 3 }, (_, d) => Assert.Equal(0, d.Value));

        [Fact]
        public void N1_N2_NestedObjects()
        {
            Check<Holder, HolderDto>(() => new Holder { Same = new Leaf(), Other = new Leaf() }, (s, d) =>
            {
                Assert.NotSame(s.Same, d.Same);
                Assert.Equal(1, d.Same!.Value);
                Assert.Equal(1, d.Other!.Value);
                Assert.Null(d.Missing);
            });
            Check<Holder, BrokenHolderDto>(() => new Holder { Other = new Leaf() }, (_, d) => Assert.Null(d.Other));
        }

        [Fact]
        public void N3_N4_N6_Collections() =>
            Check<Bags, BagsDto>(() => new Bags(), (s, d) =>
            {
                Assert.NotSame(s.Shared, d.Shared);
                Assert.Same(s.Shared![0], d.Shared![0]);
                Assert.Equal(new long[] { 1, 2 }, d.Converted);
                Assert.Null(d.NullSame);
                Assert.Empty(d.NullConverted!);
                Assert.Null(d.NullArray);
                Assert.Null(d.NullMap);
                Assert.Same(s.Other, d.Other);
                Assert.Null(d.Leaves![0]);
            });

        [Fact]
        public void N5_Dictionaries() =>
            Check<Maps, MapsDto>(() => new Maps(), (s, d) =>
            {
                Assert.NotSame(s.Good, d.Good);
                Assert.Equal(1L, d.Good!["a"]);
                Assert.Null(d.Colliding);
            });

        [Fact]
        public void N7_ListSubclassKeepsItsEnumeration() =>
            Check<Reversed, ReversedDto>(() => new Reversed(), (_, d) => Assert.Equal(new long[] { 2, 1 }, d.Items));

        [Fact]
        public void R1_IdenticalTypes()
        {
            var item = new Leaf();
            Assert.Same(item, ValueMapper.Map<Leaf, Leaf>(item));
            Assert.Same(item, ValueMapper.MapList<Leaf, Leaf>(new[] { item })[0]);
            Assert.NotSame(item, ValueMapper.MapToArray<Leaf, Leaf>(new[] { item }, new HashSet<string> { "x" })[0]);
            var appended = new List<Leaf>();
            ValueMapper.MapToExistingList(new[] { item }, appended);
            Assert.NotSame(item, appended[0]);
        }

        [Fact]
        public void R2_DepthLimitAppliesToDifferingTypes()
        {
            var limit = ValueMapper.MaxMappingDepth;
            try
            {
                Check<Holder, HolderDto>(() => new Holder { Other = new Leaf() }, (_, d) => Assert.NotNull(d.Other));
                ValueMapper.MaxMappingDepth = 0;
                var destination = ValueMapper.Map<Holder, HolderDto>(new Holder { Other = new Leaf(), Same = new Leaf() });
                Assert.Null(destination.Other);
                Assert.NotNull(destination.Same);
            }
            finally
            {
                ValueMapper.MaxMappingDepth = limit;
            }
        }

        [Fact]
        public void R3_R4_CyclesAreCutAndElementsShared() =>
            Check<Team, TeamDto>(() =>
            {
                var team = new Team();
                var player = new Player { Team = team };
                team.Players = new List<Player> { player, player };
                return team;
            }, (_, d) =>
            {
                Assert.Same(d.Players![0], d.Players[1]);
                Assert.Null(d.Players[0].Team);
            });

        [Fact]
        public void R5_MapToExistingKeepsUnmappedProperties()
        {
            var destination = new HolderDto { Untouched = 5 };
            Assert.Same(destination, ValueMapper.MapToExisting(new Holder(), destination));
            Assert.Equal(5, destination.Untouched);
        }

        [Theory]
        [InlineData(3)]
        [InlineData(2000)]
        public void R6_R7_NullItemsAndLargeInputs(int count)
        {
            var items = Enumerable.Range(0, count).Select(_ => new Leaf()).ToArray();
            items[1] = null!;
            Assert.Contains("index 1", Assert.Throws<ArgumentNullException>(() => ValueMapper.MapList<Leaf, LeafDto>(items)).Message);
            Assert.Contains("index 1", Assert.Throws<ArgumentNullException>(() => ValueMapper.MapToArray<Leaf, LeafDto>(items)).Message);
            var appended = new List<LeafDto>();
            ValueMapper.MapToExistingList(items, appended);
            Assert.Equal(count, appended.Count);
            Assert.Equal(0, appended[1].Value);
        }

        [Fact]
        public void R8_ClearedPairsStillMap()
        {
            Check<Leaf, LeafDto>(() => new Leaf(), (_, d) => Assert.Equal(1, d.Value));
            ValueMapper.Clear<Leaf, LeafDto>();
            Assert.Equal(1, ValueMapper.Map<Leaf, LeafDto>(new Leaf()).Value);
            ValueMapper.ClearCaches();
            Assert.Equal(1, ValueMapper.Map<Leaf, LeafDto>(new Leaf()).Value);
        }
    }

    public enum Colour { Red, Blue }
    public enum Shade { Light, Dark }

    public class Members { public int Field; public int Value { get; set; } }
    public class MembersDto { public int Field; public int Value { get; set; } }
    public struct StructDto { public int Value { get; set; } }
    public class Unbuildable { public Unbuildable() => throw new InvalidOperationException(); public int Value { get; set; } }

    public class Accessors
    {
        public int Private { get; set; } = 1;
        public int Protected { get; set; } = 2;
        public int Internal { get; set; } = 3;
        public int Init { get; set; } = 4;
        public int Hidden { private get; set; } = 5;
    }
    public class AccessorsDto
    {
        public int Private { get; private set; }
        public int Protected { get; protected set; }
        public int Internal { get; internal set; }
        public int Init { get; init; }
        public int Hidden { get; set; }
    }

    public class Named
    {
        public string Original { get; set; } = "renamed";
        [ValueMapperMapping("Target")] public string Back { get; set; } = "back";
        public string Skipped { get; set; } = "x";
        public string InheritedSkipped { get; set; } = "x";
        public string CASING { get; set; } = "case";
    }
    public class NamedBase { [ValueMapperIgnore] public string? InheritedSkipped { get; set; } }
    public class NamedDto : NamedBase
    {
        [ValueMapperMapping("Original")] public string? FromDestination { get; set; }
        public string? Target { get; set; }
        [ValueMapperIgnore] public string? Skipped { get; set; }
        public string? casing { get; set; }
    }

    public interface IBase { int FromBase { get; } }
    public interface IChild : IBase { int Own { get; } }
    public class Child : IChild { public int FromBase => 1; public int Own => 2; }
    public class BaseClass { public int FromBase { get; set; } = 1; }
    public class Derived : BaseClass { public int Own { get; set; } = 2; }
    public class ChildDto { public int FromBase { get; set; } public int Own { get; set; } }
    public class Ambiguous { public int Value { get; set; } public int value { get; set; } }

    public class Values
    {
        public int Widened { get; set; } = 7;
        public string Parsed { get; set; } = "12";
        public string BadNumber { get; set; } = "x";
        public int Wrapped { get; set; } = 3;
        public int? FromNull { get; set; }
        public string ByName { get; set; } = "bLuE";
        public string FromEmpty { get; set; } = "";
        public int ByValue { get; set; } = 1;
        public Colour Name { get; set; } = Colour.Blue;
        public Colour OtherEnum { get; set; } = Colour.Blue;
        public string BadGuid { get; set; } = "x";
        public string Span { get; set; } = "01:00:00";
        public string Site { get; set; } = "https://example.invalid";
    }
    public class ValuesDto
    {
        public long Widened { get; set; }
        public int Parsed { get; set; }
        public int BadNumber { get; set; } = 9;
        public int? Wrapped { get; set; }
        public int FromNull { get; set; } = 9;
        public Colour ByName { get; set; }
        public Colour FromEmpty { get; set; } = Colour.Blue;
        public Colour ByValue { get; set; }
        public string? Name { get; set; }
        public Shade OtherEnum { get; set; }
        public Guid BadGuid { get; set; } = Guid.NewGuid();
        public TimeSpan Span { get; set; }
        public Uri? Site { get; set; }
    }
    public class Fraction { public double Value { get; set; } }
    public class Text { public string? Value { get; set; } }
    public class ColourDto { public Colour Value { get; set; } }
    public class Failing { public int Broken => throw new InvalidOperationException(); public int Fine => 1; }
    public class FailingDto { public int Broken { get; set; } = 9; public int Fine { get; set; } }

    public class Leaf { public int Value { get; set; } = 1; }
    public class LeafDto { public int Value { get; set; } }
    public class BrokenLeaf { public BrokenLeaf() => throw new InvalidOperationException(); public int Value { get; set; } }
    public class Holder { public Leaf? Same { get; set; } public Leaf? Other { get; set; } public Leaf? Missing { get; set; } }
    public class HolderDto
    {
        public Leaf? Same { get; set; }
        public LeafDto? Other { get; set; }
        public LeafDto? Missing { get; set; } = new LeafDto();
        public int Untouched { get; set; }
    }
    public class BrokenHolderDto { public BrokenLeaf? Other { get; set; } }

    public class Bags
    {
        public List<Leaf> Shared { get; set; } = new() { new Leaf() };
        public List<int> Converted { get; set; } = new() { 1, 2 };
        public List<int>? NullSame { get; set; }
        public List<int>? NullConverted { get; set; }
        public int[]? NullArray { get; set; }
        public Dictionary<string, int>? NullMap { get; set; }
        public HashSet<int> Other { get; set; } = new() { 1 };
        public List<Leaf?> Leaves { get; set; } = new() { null };
    }
    public class BagsDto
    {
        public List<Leaf>? Shared { get; set; }
        public List<long>? Converted { get; set; }
        public List<int>? NullSame { get; set; }
        public List<long>? NullConverted { get; set; }
        public int[]? NullArray { get; set; }
        public Dictionary<string, int>? NullMap { get; set; }
        public HashSet<int>? Other { get; set; }
        public List<LeafDto?>? Leaves { get; set; }
    }
    public class Maps
    {
        public Dictionary<string, int> Good { get; set; } = new() { ["a"] = 1 };
        public Dictionary<double, int> Colliding { get; set; } = new() { [1.1] = 1, [1.2] = 2 };
    }
    public class MapsDto
    {
        public Dictionary<string, long>? Good { get; set; }
        public Dictionary<int, int>? Colliding { get; set; }
    }
    public class BackwardsList : List<int>, IEnumerable<int>
    {
        IEnumerator<int> IEnumerable<int>.GetEnumerator()
        {
            for (var i = Count - 1; i >= 0; i--)
                yield return this[i];
        }

        IEnumerator IEnumerable.GetEnumerator() => ((IEnumerable<int>)this).GetEnumerator();
    }
    public class Reversed { public BackwardsList Items { get; set; } = new() { 1, 2 }; }
    public class ReversedDto { public List<long>? Items { get; set; } }

    public class Team { public List<Player>? Players { get; set; } }
    public class Player { public Team? Team { get; set; } }
    public class TeamDto { public List<PlayerDto>? Players { get; set; } }
    public class PlayerDto { public TeamDto? Team { get; set; } }
}
