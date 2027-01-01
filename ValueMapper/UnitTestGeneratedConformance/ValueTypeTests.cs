using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public struct Money
    {
        public decimal Amount { get; set; }
        public string? Currency { get; set; }
    }

    public class Primitives
    {
        public bool Bool { get; set; }
        public char Char { get; set; }
        public sbyte SByte { get; set; }
        public byte Byte { get; set; }
        public short Short { get; set; }
        public ushort UShort { get; set; }
        public int Int { get; set; }
        public uint UInt { get; set; }
        public long Long { get; set; }
        public ulong ULong { get; set; }
        public float Float { get; set; }
        public double Double { get; set; }
        public decimal Decimal { get; set; }
        public nint Native { get; set; }
        public nuint UNative { get; set; }
    }

    public class PrimitivesDto : Primitives { }

    public class Values
    {
        public DateTime DateTime { get; set; }
        public DateTimeOffset Offset { get; set; }
        public DateOnly Date { get; set; }
        public TimeOnly Time { get; set; }
        public TimeSpan Span { get; set; }
        public Guid Id { get; set; }
        public Money Money { get; set; }
        public KeyValuePair<int, string> Pair { get; set; }
        public (int, string) Tuple { get; set; }
    }

    public class ValuesDto
    {
        public DateTime DateTime { get; set; }
        public DateTimeOffset Offset { get; set; }
        public DateOnly Date { get; set; }
        public TimeOnly Time { get; set; }
        public TimeSpan Span { get; set; }
        public Guid Id { get; set; }
        public Money Money { get; set; }
        public KeyValuePair<int, string> Pair { get; set; }
        public (int, string) Tuple { get; set; }
    }

    public struct ValueSource
    {
        public int Int { get; set; }
        public Money Money { get; set; }
    }

    public class ValueSourceDto
    {
        public int Int { get; set; }
        public Money Money { get; set; }
    }

    public struct StructTarget
    {
        public int Int { get; set; }
    }

    // A call with an ignored set uses the runtime engine, which the generated copy has to match
    public class ValueTypeTests
    {
        [Fact]
        public void Primitives_MatchTheRuntime()
        {
            var source = new Primitives
            {
                Bool = true, Char = 'v', SByte = sbyte.MinValue, Byte = byte.MaxValue, Short = short.MinValue,
                UShort = ushort.MaxValue, Int = int.MinValue, UInt = uint.MaxValue, Long = long.MinValue,
                ULong = ulong.MaxValue, Float = float.NaN, Double = -0.0, Decimal = decimal.MinValue,
                Native = -5, UNative = 5
            };

            AssertMatches(source, ValueMapper.Map<Primitives, PrimitivesDto>(source),
                ValueMapper.Map<Primitives, PrimitivesDto>(source, new HashSet<string>()));
        }

        [Fact]
        public void DatesGuidsAndStructMembers_MatchTheRuntime()
        {
            var source = new Values
            {
                DateTime = new DateTime(2020, 2, 29, 23, 59, 59, DateTimeKind.Utc),
                Offset = new DateTimeOffset(2020, 2, 29, 12, 0, 0, TimeSpan.FromHours(5.5)),
                Date = new DateOnly(2020, 2, 29), Time = new TimeOnly(23, 59, 59), Span = TimeSpan.MinValue,
                Id = new Guid("6f9619ff-8b86-d011-b42d-00c04fc964ff"),
                Money = new Money { Amount = 12.50m, Currency = "EUR" },
                Pair = new KeyValuePair<int, string>(1, "a"), Tuple = (2, "b")
            };

            var generated = ValueMapper.Map<Values, ValuesDto>(source);

            AssertMatches(source, generated, ValueMapper.Map<Values, ValuesDto>(source, new HashSet<string>()));
            Assert.Equal(DateTimeKind.Utc, generated.DateTime.Kind);
            Assert.Equal(source.Offset.Offset, generated.Offset.Offset);
        }

        [Fact]
        public void AStructSource_MatchesTheRuntime()
        {
            var source = new ValueSource { Int = 3, Money = new Money { Amount = 1m, Currency = "SEK" } };

            AssertMatches(source, ValueMapper.Map<ValueSource, ValueSourceDto>(source),
                ValueMapper.Map<ValueSource, ValueSourceDto>(source, new HashSet<string>()));
        }

        // The runtime writes into a boxed copy, so a struct destination comes back unpopulated.
        // Generated code leaves the pair alone rather than behaving differently
        [Fact]
        public void AStructDestination_IsLeftToTheRuntime()
        {
            var source = new ValueSource { Int = 3 };

            var result = ValueMapper.Map<ValueSource, StructTarget>(source);

            Assert.Equal(ValueMapper.Map<ValueSource, StructTarget>(source, new HashSet<string>()).Int, result.Int);
            Assert.Equal(0, result.Int);
            Assert.Null(Generated<ValueSource, StructTarget>());
        }

        // Fails if the pair was not generated, so that the comparison cannot pass on the runtime alone
        private static void AssertMatches<TSource, TDestination>(TSource source, TDestination generated,
            TDestination runtime)
        {
            Assert.NotNull(Generated<TSource, TDestination>());
            foreach (var property in typeof(TDestination).GetProperties())
            {
                var expected = typeof(TSource).GetProperty(property.Name)!.GetValue(source);
                Assert.Equal(expected, property.GetValue(runtime));
                Assert.Equal(expected, property.GetValue(generated));
            }
        }

        private static object? Generated<TSource, TDestination>()
        {
            typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.CompilerServices.GeneratedMappings")!
                .GetMethod("RunDeferred", BindingFlags.NonPublic | BindingFlags.Static)!.Invoke(null, null);
            return typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(typeof(TSource), typeof(TDestination))
                .GetField("Map", BindingFlags.Public | BindingFlags.Static)!.GetValue(null);
        }
    }
}
