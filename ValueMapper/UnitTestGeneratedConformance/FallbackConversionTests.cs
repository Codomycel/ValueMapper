using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class OverflowSource { public long Value { get; set; } }
    public class OverflowTarget { public int Value { get; set; } }
    public class RoundingSource { public double Value { get; set; } }
    public class RoundingTarget { public int Value { get; set; } }
    public class TextToDateSource { public string? Value { get; set; } }
    public class TextToDateTarget { public DateTime Value { get; set; } }
    public class TextToGuidSource { public string? Value { get; set; } }
    public class TextToGuidTarget { public Guid Value { get; set; } }
    public class TextToSpanSource { public string? Value { get; set; } }
    public class TextToSpanTarget { public TimeSpan Value { get; set; } }
    public class TextToBoolSource { public string? Value { get; set; } }
    public class TextToBoolTarget { public bool Value { get; set; } }
    public class TextToCharSource { public string? Value { get; set; } }
    public class TextToCharTarget { public char Value { get; set; } }

    // Conversions the generator does not emit stay with the runtime, whatever the input
    public class FallbackConversionTests
    {
        [Fact]
        public void NarrowingOverflow_IsLeftToTheRuntime()
        {
            static void Check(OverflowSource source)
            {
                var actual = Record.Exception(() => AssertSame(
                    ValueMapper.Map<OverflowSource, OverflowTarget>(source, new HashSet<string>()),
                    ValueMapper.Map<OverflowSource, OverflowTarget>(source)));
                Assert.Null(actual);
            }

            Check(new OverflowSource { Value = long.MaxValue });
            Check(new OverflowSource { Value = long.MinValue });
            Check(new OverflowSource { Value = 7 });
            Assert.False(IsGenerated<OverflowSource, OverflowTarget>());
        }

        [Fact]
        public void FloatingPointToInteger_IsLeftToTheRuntime()
        {
            static void Check(RoundingSource source)
            {
                var actual = Record.Exception(() => AssertSame(
                    ValueMapper.Map<RoundingSource, RoundingTarget>(source, new HashSet<string>()),
                    ValueMapper.Map<RoundingSource, RoundingTarget>(source)));
                Assert.Null(actual);
            }

            Check(new RoundingSource { Value = 2.5 });
            Check(new RoundingSource { Value = double.NaN });
            Check(new RoundingSource { Value = 1e30 });
            Assert.False(IsGenerated<RoundingSource, RoundingTarget>());
        }

        [Fact]
        public void TextToDate_IsLeftToTheRuntime()
        {
            static void Check(TextToDateSource source)
            {
                var actual = Record.Exception(() => AssertSame(
                    ValueMapper.Map<TextToDateSource, TextToDateTarget>(source, new HashSet<string>()),
                    ValueMapper.Map<TextToDateSource, TextToDateTarget>(source)));
                Assert.Null(actual);
            }

            Check(new TextToDateSource { Value = null });
            Check(new TextToDateSource { Value = "" });
            Check(new TextToDateSource { Value = "nonsense" });
            Check(new TextToDateSource { Value = "2020-02-29" });
            Assert.False(IsGenerated<TextToDateSource, TextToDateTarget>());
        }

        [Fact]
        public void TextToGuid_IsLeftToTheRuntime()
        {
            static void Check(TextToGuidSource source)
            {
                var actual = Record.Exception(() => AssertSame(
                    ValueMapper.Map<TextToGuidSource, TextToGuidTarget>(source, new HashSet<string>()),
                    ValueMapper.Map<TextToGuidSource, TextToGuidTarget>(source)));
                Assert.Null(actual);
            }

            Check(new TextToGuidSource { Value = null });
            Check(new TextToGuidSource { Value = "nonsense" });
            Check(new TextToGuidSource { Value = "6f9619ff-8b86-d011-b42d-00c04fc964ff" });
            Assert.False(IsGenerated<TextToGuidSource, TextToGuidTarget>());
        }

        [Fact]
        public void TextToTimeSpan_IsLeftToTheRuntime()
        {
            static void Check(TextToSpanSource source)
            {
                var actual = Record.Exception(() => AssertSame(
                    ValueMapper.Map<TextToSpanSource, TextToSpanTarget>(source, new HashSet<string>()),
                    ValueMapper.Map<TextToSpanSource, TextToSpanTarget>(source)));
                Assert.Null(actual);
            }

            Check(new TextToSpanSource { Value = null });
            Check(new TextToSpanSource { Value = "nonsense" });
            Check(new TextToSpanSource { Value = "00:01:30" });
            Assert.False(IsGenerated<TextToSpanSource, TextToSpanTarget>());
        }

        [Fact]
        public void TextToBool_IsLeftToTheRuntime()
        {
            static void Check(TextToBoolSource source)
            {
                var actual = Record.Exception(() => AssertSame(
                    ValueMapper.Map<TextToBoolSource, TextToBoolTarget>(source, new HashSet<string>()),
                    ValueMapper.Map<TextToBoolSource, TextToBoolTarget>(source)));
                Assert.Null(actual);
            }

            Check(new TextToBoolSource { Value = null });
            Check(new TextToBoolSource { Value = "nonsense" });
            Check(new TextToBoolSource { Value = "TRUE" });
            Assert.False(IsGenerated<TextToBoolSource, TextToBoolTarget>());
        }

        [Fact]
        public void TextToChar_IsLeftToTheRuntime()
        {
            static void Check(TextToCharSource source)
            {
                var actual = Record.Exception(() => AssertSame(
                    ValueMapper.Map<TextToCharSource, TextToCharTarget>(source, new HashSet<string>()),
                    ValueMapper.Map<TextToCharSource, TextToCharTarget>(source)));
                Assert.Null(actual);
            }

            Check(new TextToCharSource { Value = null });
            Check(new TextToCharSource { Value = "ab" });
            Check(new TextToCharSource { Value = "a" });
            Assert.False(IsGenerated<TextToCharSource, TextToCharTarget>());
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
