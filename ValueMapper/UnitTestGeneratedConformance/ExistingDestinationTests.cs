using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class StoredSource { public int Id { get; set; } public string? Name { get; set; } }
    public class StoredDto
    {
        public int Id { get; init; }
        public string? Name { get; set; }
        public string Untouched { get; set; } = "default";
    }

    // Mapping into existing objects stays with the runtime, also for a generated pair
    public class ExistingDestinationTests
    {
        [Fact]
        public void AnExistingDestination_KeepsUnmappedMembersAndTakesInitOnlyOnes()
        {
            var source = new StoredSource { Id = 4, Name = "n" };
            Assert.Equal(4, ValueMapper.Map<StoredSource, StoredDto>(source).Id);
            var destination = new StoredDto { Id = 1, Untouched = "mine" };

            var result = ValueMapper.MapToExisting<StoredSource, StoredDto>(source, destination);

            Assert.Same(destination, result);
            Assert.Equal(4, destination.Id);
            Assert.Equal("n", destination.Name);
            Assert.Equal("mine", destination.Untouched);
            Assert.True(IsGenerated<StoredSource, StoredDto>());
        }

        [Fact]
        public void AnExistingList_KeepsWhatItHeld()
        {
            var held = new StoredDto { Id = 9, Untouched = "mine" };
            var destination = new List<StoredDto> { held };

            ValueMapper.MapToExistingList<StoredSource, StoredDto>(
                new List<StoredSource> { new() { Id = 5 } }, destination);

            Assert.Equal(2, destination.Count);
            Assert.Same(held, destination[0]);
            Assert.Equal("mine", held.Untouched);
            Assert.Equal(5, destination[1].Id);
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
