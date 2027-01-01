using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class Part { public int Id { get; set; } }
    public class PartDto { public int Id { get; set; } }

    public class ListAndMemberSource { public List<Part>? Parts { get; set; } public Part? Main { get; set; } }
    public class ListAndMemberDto { public List<PartDto>? Parts { get; set; } public PartDto? Main { get; set; } }

    public class TwoListsSource { public List<Part>? First { get; set; } public List<Part>? Second { get; set; } }
    public class TwoListsDto { public List<PartDto>? First { get; set; } public List<PartDto>? Second { get; set; } }

    // Which destination objects are the same instance has to be what the runtime makes it
    public class ReferenceTests
    {
        [Fact]
        public void AListAndANestedMember_ShareAsOnTheRuntime()
        {
            var part = new Part { Id = 1 };
            var source = new ListAndMemberSource { Parts = new List<Part> { part, part }, Main = part };

            var expected = ValueMapper.Map<ListAndMemberSource, ListAndMemberDto>(source, new HashSet<string>());
            var actual = ValueMapper.Map<ListAndMemberSource, ListAndMemberDto>(source);

            Assert.Same(actual.Parts![0], actual.Parts[1]);
            Assert.Equal(ReferenceEquals(expected.Parts![0], expected.Main),
                ReferenceEquals(actual.Parts[0], actual.Main));
            Assert.Equal(1, actual.Main!.Id);
            Assert.True(IsGenerated<ListAndMemberSource, ListAndMemberDto>());
        }

        [Fact]
        public void TwoListsOfOneElementType_AreLeftToTheRuntime()
        {
            var part = new Part { Id = 1 };
            var source = new TwoListsSource { First = new List<Part> { part }, Second = new List<Part> { part } };

            var expected = ValueMapper.Map<TwoListsSource, TwoListsDto>(source, new HashSet<string>());
            var actual = ValueMapper.Map<TwoListsSource, TwoListsDto>(source);

            Assert.Equal(ReferenceEquals(expected.First![0], expected.Second![0]),
                ReferenceEquals(actual.First![0], actual.Second![0]));
            Assert.False(IsGenerated<TwoListsSource, TwoListsDto>());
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
