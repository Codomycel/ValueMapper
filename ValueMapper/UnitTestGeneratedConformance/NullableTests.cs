using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public enum Shade { Light, Dark }

    // T to T, T to T? and T? to T? without conversion, which are generated
    public class NullableSource
    {
        public int Plain { get; set; }
        public int Wrapped { get; set; }
        public int? Kept { get; set; }
        public Shade? Shade { get; set; }
        public DateTime? When { get; set; }
    }

    public class NullableTarget
    {
        public int Plain { get; set; } = 9;
        public int? Wrapped { get; set; } = 9;
        public int? Kept { get; set; } = 9;
        public Shade? Shade { get; set; } = UnitTestGeneratedConformance.Shade.Dark;
        public DateTime? When { get; set; } = DateTime.MaxValue;
    }

    // Each of the remaining shapes in a pair of its own, so that one cannot hide another
    public class Unwrapped { public int? Value { get; set; } }
    public class UnwrappedDto { public int Value { get; set; } = 9; }
    public class UnwrappedWide { public long Value { get; set; } = 9; }
    public class Narrow { public int Value { get; set; } }
    public class WideDto { public long? Value { get; set; } = 9; }
    public class NarrowMaybe { public int? Value { get; set; } }
    public class WideMaybeDto { public long? Value { get; set; } = 9; }
    public class TextDto { public string? Value { get; set; } = "x"; }

    // A call with an ignored set uses the runtime engine, which has to give the same result
    public class NullableTests
    {
        [Theory]
        [InlineData(null)]
        [InlineData(0)]
        [InlineData(-3)]
        public void CopiedNullables_AreGeneratedAndMatchTheRuntime(int? value)
        {
            var source = new NullableSource
            {
                Plain = value ?? 1, Wrapped = value ?? 2, Kept = value,
                Shade = value == null ? null : Shade.Light,
                When = value == null ? null : new DateTime(2020, 1, 1)
            };

            AssertParity(source, ValueMapper.Map<NullableSource, NullableTarget>(source), generated: true);
        }

        [Theory]
        [InlineData(null)]
        [InlineData(0)]
        [InlineData(-3)]
        public void UnwrappingAndConvertedNullables_MatchTheRuntime(int? value)
        {
            var unwrapped = new Unwrapped { Value = value };
            var narrow = new Narrow { Value = value ?? 1 };
            var maybe = new NarrowMaybe { Value = value };

            AssertParity(unwrapped, ValueMapper.Map<Unwrapped, UnwrappedDto>(unwrapped), generated: false);
            AssertParity(unwrapped, ValueMapper.Map<Unwrapped, UnwrappedWide>(unwrapped), generated: false);
            AssertParity(narrow, ValueMapper.Map<Narrow, WideDto>(narrow), generated: false);
            AssertParity(maybe, ValueMapper.Map<NarrowMaybe, WideMaybeDto>(maybe), generated: false);
            AssertParity(unwrapped, ValueMapper.Map<Unwrapped, TextDto>(unwrapped), generated: false);
        }

        // Map is called by the tests themselves: the generator registers only pairs it can see
        private static void AssertParity<TSource, TDestination>(TSource source, TDestination actual, bool generated)
            where TDestination : new()
        {
            var expected = ValueMapper.Map<TSource, TDestination>(source, new HashSet<string>());

            foreach (var property in typeof(TDestination).GetProperties())
                Assert.Equal(property.GetValue(expected), property.GetValue(actual));

            typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.CompilerServices.GeneratedMappings")!
                .GetMethod("RunDeferred", BindingFlags.NonPublic | BindingFlags.Static)!.Invoke(null, null);
            var registration = typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(typeof(TSource), typeof(TDestination))
                .GetField("Map", BindingFlags.Public | BindingFlags.Static)!.GetValue(null);
            Assert.Equal(generated, registration != null);
        }
    }
}
