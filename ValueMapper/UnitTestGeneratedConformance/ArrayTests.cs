using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class ArraysSource { public int[]? Numbers { get; set; } public string[]? Words { get; set; } }
    public class ArraysDto { public int[]? Numbers { get; set; } public string[]? Words { get; set; } }

    public class Cell { public int Id { get; set; } }
    public class CellDto { public int Id { get; set; } }
    public class CellsSource { public Cell[]? Value { get; set; } }
    public class CellsDto { public CellDto[]? Value { get; set; } }
    public class IntsSource { public int[]? Value { get; set; } }
    public class LongsDto { public long[]? Value { get; set; } }
    public class GridSource { public int[,]? Value { get; set; } }
    public class GridDto { public int[,]? Value { get; set; } }

    // Value arrays are copied by generated code; other arrays stay with the runtime
    public class ArrayTests
    {
        [Theory]
        [InlineData(null)]
        [InlineData(0)]
        [InlineData(3)]
        public void ValueArrays_AreGeneratedCopies(int? length)
        {
            var source = new ArraysSource
            {
                Numbers = length is { } n ? Enumerable.Range(0, n).ToArray() : null,
                Words = length is { } w ? Enumerable.Repeat("a", w).ToArray() : null
            };

            AssertParity(() => ValueMapper.Map<ArraysSource, ArraysDto>(source, new HashSet<string>()),
                () => ValueMapper.Map<ArraysSource, ArraysDto>(source));

            var actual = ValueMapper.Map<ArraysSource, ArraysDto>(source);
            if (source.Numbers is { Length: > 0 })
                Assert.NotSame(source.Numbers, actual.Numbers);
            Assert.True(IsGenerated<ArraysSource, ArraysDto>());
        }

        [Fact]
        public void ConvertedObjectAndMultidimensionalArrays_AreLeftToTheRuntime()
        {
            var cells = new CellsSource { Value = new[] { new Cell { Id = 1 }, null! } };
            var ints = new IntsSource { Value = new[] { 1, 2 } };
            var grid = new GridSource { Value = new[,] { { 1, 2 }, { 3, 4 } } };

            AssertParity(() => ValueMapper.Map<IntsSource, LongsDto>(ints, new HashSet<string>()),
                () => ValueMapper.Map<IntsSource, LongsDto>(ints));
            AssertParity(() => ValueMapper.Map<GridSource, GridDto>(grid, new HashSet<string>()),
                () => ValueMapper.Map<GridSource, GridDto>(grid));
            Assert.Equal(1, ValueMapper.Map<CellsSource, CellsDto>(cells).Value![0].Id);

            Assert.False(IsGenerated<CellsSource, CellsDto>());
            Assert.False(IsGenerated<IntsSource, LongsDto>());
            Assert.False(IsGenerated<GridSource, GridDto>());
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
