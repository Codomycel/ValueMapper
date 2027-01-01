using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class NoDefault { public NoDefault(int id) => Id = id; public int Id { get; set; } }

    public class UriSource { public Uri? Value { get; set; } public int Id { get; set; } }
    public class UriDto { public Uri? Value { get; set; } public int Id { get; set; } }
    public class VersionSource { public Version? Value { get; set; } public int Id { get; set; } }
    public class VersionDto { public Version? Value { get; set; } public int Id { get; set; } }
    public class AbstractionSource { public IComparable? Value { get; set; } public int Id { get; set; } }
    public class AbstractionDto { public IComparable? Value { get; set; } public int Id { get; set; } }
    public class NoDefaultSource { public NoDefault? Value { get; set; } public int Id { get; set; } }
    public class NoDefaultDto { public NoDefault? Value { get; set; } public int Id { get; set; } }

    public class ReportSource { public int Id { get; set; } }
    public class ReportDto { public int Id { get; set; } public int Extra { get; set; } }

    // What the generator cannot reproduce it leaves to the runtime
    public class UnsupportedMemberTests
    {
        [Fact]
        public void MembersNeitherEngineAssigns_StayAsConstructed()
        {
            var uri = new UriSource { Value = new Uri("https://example.org"), Id = 1 };
            var version = new VersionSource { Value = new Version(1, 2), Id = 1 };
            var abstraction = new AbstractionSource { Value = 5, Id = 1 };
            var noDefault = new NoDefaultSource { Value = new NoDefault(2), Id = 1 };

            AssertParity(() => ValueMapper.Map<UriSource, UriDto>(uri, new HashSet<string>()),
                () => ValueMapper.Map<UriSource, UriDto>(uri));
            AssertParity(() => ValueMapper.Map<VersionSource, VersionDto>(version, new HashSet<string>()),
                () => ValueMapper.Map<VersionSource, VersionDto>(version));
            AssertParity(() => ValueMapper.Map<AbstractionSource, AbstractionDto>(abstraction, new HashSet<string>()),
                () => ValueMapper.Map<AbstractionSource, AbstractionDto>(abstraction));
            AssertParity(() => ValueMapper.Map<NoDefaultSource, NoDefaultDto>(noDefault, new HashSet<string>()),
                () => ValueMapper.Map<NoDefaultSource, NoDefaultDto>(noDefault));

            Assert.Null(ValueMapper.Map<UriSource, UriDto>(uri).Value);
            Assert.False(IsGenerated<UriSource, UriDto>());
            Assert.False(IsGenerated<VersionSource, VersionDto>());
            Assert.False(IsGenerated<AbstractionSource, AbstractionDto>());
            Assert.False(IsGenerated<NoDefaultSource, NoDefaultDto>());
        }

        // The report comes from the runtime's own analysis, whichever engine maps the pair
        [Fact]
        public void TheReport_IsUnchangedForAGeneratedPair()
        {
            Assert.Equal(1, ValueMapper.Map<ReportSource, ReportDto>(new ReportSource { Id = 1 }).Id);

            var report = ValueMapper.GetMappingReport<ReportSource, ReportDto>();

            Assert.Equal(new[] { "Id" }, report.MappedProperties);
            Assert.Equal(new[] { "Extra" }, report.UnmappedProperties);
            Assert.Empty(report.IgnoredProperties);
            Assert.True(IsGenerated<ReportSource, ReportDto>());
        }


        // The same values, or the same kind of failure, as the runtime engine
        private static void AssertParity<T>(Func<T> runtime, Func<T> generated)
        {
            T expected = default!, actual = default!;
            var expectedFailure = Record.Exception(() => expected = runtime());
            var actualFailure = Record.Exception(() => actual = generated());

            Assert.Equal(expectedFailure?.GetType(), actualFailure?.GetType());
            if (expectedFailure == null)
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
