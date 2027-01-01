using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public enum Paint { Red, Blue }

    public class EnumSource
    {
        public Colour Colour { get; set; }
        public Sides Sides { get; set; }
        public Colour? Maybe { get; set; }
    }

    public class EnumTarget
    {
        public Colour Colour { get; set; }
        public Sides Sides { get; set; }
        public Colour? Maybe { get; set; }
    }

    public class EnumToNumberSource { public Colour Value { get; set; } }
    public class EnumToNumberTarget { public int Value { get; set; } = 9; }
    public class NumberToEnumSource { public int Value { get; set; } }
    public class NumberToEnumTarget { public Colour Value { get; set; } }
    public class OtherEnumSource { public Colour Value { get; set; } }
    public class OtherEnumTarget { public Paint Value { get; set; } = Paint.Blue; }

    // Enum to text is covered with the other text conversions
    public class EnumTests
    {
        [Theory]
        [InlineData(0)]
        [InlineData(1)]
        [InlineData(3)]
        [InlineData(-7)]
        public void SameEnums_AreGeneratedAndKeepEveryValue(int value)
        {
            var source = new EnumSource { Colour = (Colour)value, Sides = (Sides)value, Maybe = value < 0 ? null : (Colour)value };

            var actual = ValueMapper.Map<EnumSource, EnumTarget>(source);

            AssertSame(ValueMapper.Map<EnumSource, EnumTarget>(source, new HashSet<string>()), actual);
            Assert.Equal(source.Colour, actual.Colour);
            Assert.Equal(source.Sides, actual.Sides);
            Assert.Equal(source.Maybe, actual.Maybe);
            Assert.True(IsGenerated<EnumSource, EnumTarget>());
        }

        [Theory]
        [InlineData(0)]
        [InlineData(1)]
        [InlineData(99)]
        public void EnumAndNumberOrOtherEnum_IsLeftToTheRuntime(int value)
        {
            var toNumber = new EnumToNumberSource { Value = (Colour)value };
            var toEnum = new NumberToEnumSource { Value = value };
            var other = new OtherEnumSource { Value = (Colour)value };

            AssertSame(ValueMapper.Map<EnumToNumberSource, EnumToNumberTarget>(toNumber, new HashSet<string>()),
                ValueMapper.Map<EnumToNumberSource, EnumToNumberTarget>(toNumber));
            AssertSame(ValueMapper.Map<NumberToEnumSource, NumberToEnumTarget>(toEnum, new HashSet<string>()),
                ValueMapper.Map<NumberToEnumSource, NumberToEnumTarget>(toEnum));
            AssertSame(ValueMapper.Map<OtherEnumSource, OtherEnumTarget>(other, new HashSet<string>()),
                ValueMapper.Map<OtherEnumSource, OtherEnumTarget>(other));

            Assert.False(IsGenerated<EnumToNumberSource, EnumToNumberTarget>());
            Assert.False(IsGenerated<NumberToEnumSource, NumberToEnumTarget>());
            Assert.False(IsGenerated<OtherEnumSource, OtherEnumTarget>());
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
