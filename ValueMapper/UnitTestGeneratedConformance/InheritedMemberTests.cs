using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class Animal { public int Legs { get; set; } public virtual string? Call { get; set; } }
    public class Dog : Animal { public string? Name { get; set; } }
    public class DogDto : AnimalDto { public string? Name { get; set; } }
    public class AnimalDto { public int Legs { get; set; } }
    public class VirtualDto : AnimalDto { public virtual string? Call { get; set; } }

    public class CountBase { public int Count { get; set; } }
    public class CountSame : CountBase { public new int Count { get; set; } }
    public class CountWider : CountBase { public new long Count { get; set; } }
    public class CountDto { public int Count { get; set; } }

    // Inherited, virtual and hidden members
    public class InheritedMemberTests
    {
        [Fact]
        public void BaseAndDerivedMembers_Match()
        {
            var source = new Dog { Legs = 4, Name = "Rex", Call = "woof" };

            AssertParity(() => ValueMapper.Map<Dog, DogDto>(source, new HashSet<string>()),
                () => ValueMapper.Map<Dog, DogDto>(source));
            AssertParity(() => ValueMapper.Map<Dog, VirtualDto>(source, new HashSet<string>()),
                () => ValueMapper.Map<Dog, VirtualDto>(source));

            Assert.Equal(4, ValueMapper.Map<Dog, DogDto>(source).Legs);
            Assert.True(IsGenerated<Dog, DogDto>());
            Assert.False(IsGenerated<Dog, VirtualDto>());
        }

        // Including where the runtime throws: generated code must not succeed where it fails
        [Fact]
        public void HiddenMembers_MatchOnEitherSide()
        {
            var same = new CountSame { Count = 2 };
            ((CountBase)same).Count = 1;
            var wider = new CountWider { Count = 3 };
            var plain = new CountDto { Count = 5 };

            AssertParity(() => ValueMapper.Map<CountSame, CountDto>(same, new HashSet<string>()),
                () => ValueMapper.Map<CountSame, CountDto>(same));
            AssertParity(() => ValueMapper.Map<CountWider, CountDto>(wider, new HashSet<string>()),
                () => ValueMapper.Map<CountWider, CountDto>(wider));
            AssertParity(() => ValueMapper.Map<CountDto, CountSame>(plain, new HashSet<string>()),
                () => ValueMapper.Map<CountDto, CountSame>(plain));
            AssertParity(() => ValueMapper.Map<CountDto, CountWider>(plain, new HashSet<string>()),
                () => ValueMapper.Map<CountDto, CountWider>(plain));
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
