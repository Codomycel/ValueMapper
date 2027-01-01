using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class Box<T> { public T? Value { get; set; } public int Id { get; set; } }
    public class BoxDto<T> { public T? Value { get; set; } public int Id { get; set; } }
    public class Pairing<TKey, TValue> where TKey : struct where TValue : class
    {
        public TKey Key { get; set; }
        public TValue? Value { get; set; }
    }
    public class PairingDto<TKey, TValue> where TKey : struct where TValue : class
    {
        public TKey Key { get; set; }
        public TValue? Value { get; set; }
    }

    // Closed generic types map like any class
    public class GenericTypeTests
    {
        [Fact]
        public void ClosedGenericPairs_AreGeneratedAndMatch()
        {
            var number = new Box<int> { Value = 3, Id = 1 };
            var text = new Box<string> { Value = "a", Id = 2 };
            var constrained = new Pairing<Guid, string> { Key = Guid.NewGuid(), Value = "v" };

            AssertParity(() => ValueMapper.Map<Box<int>, BoxDto<int>>(number, new HashSet<string>()),
                () => ValueMapper.Map<Box<int>, BoxDto<int>>(number));
            AssertParity(() => ValueMapper.Map<Box<string>, BoxDto<string>>(text, new HashSet<string>()),
                () => ValueMapper.Map<Box<string>, BoxDto<string>>(text));
            AssertParity(() => ValueMapper.Map<Pairing<Guid, string>, PairingDto<Guid, string>>(constrained, new HashSet<string>()),
                () => ValueMapper.Map<Pairing<Guid, string>, PairingDto<Guid, string>>(constrained));

            Assert.True(IsGenerated<Box<int>, BoxDto<int>>());
            Assert.True(IsGenerated<Box<string>, BoxDto<string>>());
            Assert.True(IsGenerated<Pairing<Guid, string>, PairingDto<Guid, string>>());
        }

        [Fact]
        public void NestedGenericPairs_Match()
        {
            var source = new Box<Box<int>> { Value = new Box<int> { Value = 7, Id = 2 }, Id = 1 };

            var expected = ValueMapper.Map<Box<Box<int>>, BoxDto<BoxDto<int>>>(source, new HashSet<string>());
            var actual = ValueMapper.Map<Box<Box<int>>, BoxDto<BoxDto<int>>>(source);

            Assert.Equal(expected.Id, actual.Id);
            Assert.Equal(expected.Value?.Value, actual.Value?.Value);
            Assert.Equal(expected.Value?.Id, actual.Value?.Id);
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
