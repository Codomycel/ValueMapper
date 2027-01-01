using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class ListsSource { public List<string?>? Words { get; set; } public List<int>? Numbers { get; set; } }
    public class ListsDto { public List<string?>? Words { get; set; } public List<long>? Numbers { get; set; } }

    public class SequenceSource { public IEnumerable<int>? Value { get; set; } }
    public class SequenceDto { public List<int>? Value { get; set; } }
    public class SetSource { public HashSet<int>? Value { get; set; } }
    public class SetDto { public HashSet<int>? Value { get; set; } }

    public class WordList : List<string?> { }

    public class Trip { public int Id { get; set; } }
    public class TripDto
    {
        internal static Action? OnBuild;
        public TripDto() => OnBuild?.Invoke();
        public int Id { get; set; }
    }
    public class TripsSource { public List<Trip>? Items { get; set; } public int Total { get; set; } }
    public class TripsDto { public List<TripDto>? Items { get; set; } public int Total { get; set; } }

    // Lists of built-in values and flat objects against the runtime
    public class ListTests
    {
        [Fact]
        public void NullListsSubclassesAndNullElements_Match()
        {
            foreach (var source in new[]
            {
                new ListsSource(),
                new ListsSource { Words = new List<string?> { "a", null }, Numbers = new List<int> { 1, 2 } },
                new ListsSource { Words = new WordList { "b" }, Numbers = new List<int>() }
            })
            {
            var expected1 = ValueMapper.Map<ListsSource, ListsDto>(source, new HashSet<string>());
            var actual1 = ValueMapper.Map<ListsSource, ListsDto>(source);
            Assert.Equal(expected1.Words, actual1.Words);
            Assert.Equal(expected1.Numbers, actual1.Numbers);
            }
            Assert.True(IsGenerated<ListsSource, ListsDto>());
        }

        [Fact]
        public void InterfaceTypedAndOtherCollections_AreLeftToTheRuntime()
        {
            var sequence = new SequenceSource { Value = new[] { 1, 2 } };
            var set = new SetSource { Value = new HashSet<int> { 1 } };

            var expected1 = ValueMapper.Map<SequenceSource, SequenceDto>(sequence, new HashSet<string>());
            var actual1 = ValueMapper.Map<SequenceSource, SequenceDto>(sequence);
            Assert.Equal(expected1.Value, actual1.Value);
            var expected2 = ValueMapper.Map<SetSource, SetDto>(set, new HashSet<string>());
            var actual2 = ValueMapper.Map<SetSource, SetDto>(set);
            Assert.Equal(ReferenceEquals(set.Value, expected2.Value), ReferenceEquals(set.Value, actual2.Value));

            Assert.False(IsGenerated<SequenceSource, SequenceDto>());
            Assert.False(IsGenerated<SetSource, SetDto>());
        }

        [Fact]
        public void AListChangedWhileItIsMapped_BehavesAsOnTheRuntime()
        {
            TripsDto Run(Func<TripsSource, TripsDto> map)
            {
                var source = new TripsSource { Items = new List<Trip> { new() { Id = 1 } }, Total = 5 };
                TripDto.OnBuild = () => source.Items!.Add(new Trip());
                try
                {
                    return map(source);
                }
                finally
                {
                    TripDto.OnBuild = null;
                }
            }

            var expected = Run(s => ValueMapper.Map<TripsSource, TripsDto>(s, new HashSet<string>()));
            var actual = Run(s => ValueMapper.Map<TripsSource, TripsDto>(s));

            Assert.Equal(expected.Items?.Count, actual.Items?.Count);
            Assert.Equal(expected.Total, actual.Total);
            Assert.True(IsGenerated<TripsSource, TripsDto>());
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
