using System.Reflection;
using ValueMapperUtility;
using ValueMapperUtility.Attribute;

namespace UnitTestGeneratedConformance
{
    public class NamedSource
    {
        public string? Original { get; set; }
        [ValueMapperMapping("Renamed")] public string? Marked { get; set; }
        public string? Skipped { get; set; }
        public string? Inherited { get; set; }
        public string? Overridden { get; set; }
        public string? Name { get; set; }
    }

    public class NamedTargetBase
    {
        [ValueMapperIgnore] public string? Inherited { get; set; } = "kept";
        [ValueMapperMapping("Original")] public virtual string? Overridden { get; set; }
    }

    public class NamedTarget : NamedTargetBase
    {
        [ValueMapperMapping("Original")] public string? FromDestination { get; set; }
        public string? Renamed { get; set; }
        [ValueMapperIgnore] public string? Skipped { get; set; } = "kept";
        // The attribute comes from the overridden property
        public sealed override string? Overridden { get; set; }
        public string? Name { get; set; } = "unset";
    }

    public class AttributeTests
    {
        private static NamedSource Source() => new()
        {
            Original = "o", Marked = "m", Skipped = "s", Inherited = "i", Overridden = "v", Name = "n"
        };

        [Fact]
        public void RenameAndIgnoreAttributes_SelectTheSameMembers()
        {
            var source = Source();

            var actual = ValueMapper.Map<NamedSource, NamedTarget>(source);

            AssertSame(ValueMapper.Map<NamedSource, NamedTarget>(source, new HashSet<string>()), actual);
            Assert.Equal("o", actual.FromDestination);
            Assert.Equal("m", actual.Renamed);
            Assert.Equal("kept", actual.Skipped);
            Assert.Equal("kept", actual.Inherited);
            Assert.Equal("o", actual.Overridden);
            Assert.True(IsGenerated<NamedSource, NamedTarget>());
        }

        // Generated code is only used without an ignored set, whose own comparer decides what matches
        [Fact]
        public void IgnoredNames_FollowTheSetsComparer()
        {
            var source = Source();

            Assert.Equal("unset", ValueMapper.Map<NamedSource, NamedTarget>(source, new HashSet<string> { "Name" }).Name);
            Assert.Equal("n", ValueMapper.Map<NamedSource, NamedTarget>(source, new HashSet<string> { "name" }).Name);
            Assert.Equal("unset", ValueMapper.Map<NamedSource, NamedTarget>(source,
                new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "name" }).Name);
            Assert.Equal("n", ValueMapper.Map<NamedSource, NamedTarget>(source).Name);
        }

        private static void AssertSame<T>(T expected, T actual)
        {
            foreach (var property in typeof(T).GetProperties())
                Assert.Equal(property.GetValue(expected), property.GetValue(actual));
        }

        private static bool IsGenerated<TSource, TDestination>()
        {
            typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.CompilerServices.GeneratedMappings")!
                .GetMethod("RunDeferred", BindingFlags.NonPublic | BindingFlags.Static)!.Invoke(null, null);
            return typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(typeof(TSource), typeof(TDestination))
                .GetField("Map", BindingFlags.Public | BindingFlags.Static)!.GetValue(null) != null;
        }
    }
}
