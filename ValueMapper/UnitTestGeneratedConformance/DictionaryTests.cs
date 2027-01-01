using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class DictSource { public Dictionary<string, int>? Value { get; set; } }
    public class DictDto { public Dictionary<string, int>? Value { get; set; } }
    public class AbstractDictSource { public IDictionary<string, int>? Value { get; set; } }
    public class AbstractDictDto { public IDictionary<string, int>? Value { get; set; } }
    public class ObjectDictSource { public Dictionary<string, object>? Value { get; set; } }
    public class ObjectDictDto { public Dictionary<string, object>? Value { get; set; } }
    public class TextKeysSource { public Dictionary<string, int>? Value { get; set; } }
    public class NumberKeysDto { public Dictionary<int, int>? Value { get; set; } }

    // Dictionaries against the runtime
    public class DictionaryTests
    {
        [Fact]
        public void BuiltInDictionaries_AreGeneratedAndTreatTheComparerAsTheRuntimeDoes()
        {
            foreach (var source in new[]
            {
                new DictSource(),
                new DictSource { Value = new Dictionary<string, int>() },
                new DictSource { Value = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase) { ["a"] = 1 } }
            })
            {
            var expected1 = ValueMapper.Map<DictSource, DictDto>(source, new HashSet<string>());
            var actual1 = ValueMapper.Map<DictSource, DictDto>(source);
            Assert.Equal(expected1.Value, actual1.Value);
                Assert.Equal(expected1.Value?.Comparer, actual1.Value?.Comparer);
                Assert.Equal(expected1.Value?.ContainsKey("A"), actual1.Value?.ContainsKey("A"));
            }
            Assert.True(IsGenerated<DictSource, DictDto>());
        }

        [Fact]
        public void InterfaceObjectValueAndCollidingKeyDictionaries_AreLeftToTheRuntime()
        {
            var abstraction = new AbstractDictSource { Value = new Dictionary<string, int> { ["a"] = 1 } };
            var objects = new ObjectDictSource { Value = new Dictionary<string, object> { ["a"] = new object() } };
            var colliding = new TextKeysSource { Value = new Dictionary<string, int> { ["1"] = 1, ["01"] = 2 } };

            var expected1 = ValueMapper.Map<AbstractDictSource, AbstractDictDto>(abstraction, new HashSet<string>());
            var actual1 = ValueMapper.Map<AbstractDictSource, AbstractDictDto>(abstraction);
            Assert.Equal(expected1.Value, actual1.Value);
            var expected2 = ValueMapper.Map<ObjectDictSource, ObjectDictDto>(objects, new HashSet<string>());
            var actual2 = ValueMapper.Map<ObjectDictSource, ObjectDictDto>(objects);
            Assert.Equal(ReferenceEquals(objects.Value!["a"], expected2.Value!["a"]),
                ReferenceEquals(objects.Value["a"], actual2.Value!["a"]));
            var expected3 = ValueMapper.Map<TextKeysSource, NumberKeysDto>(colliding, new HashSet<string>());
            var actual3 = ValueMapper.Map<TextKeysSource, NumberKeysDto>(colliding);
            Assert.Equal(expected3.Value, actual3.Value);

            Assert.False(IsGenerated<AbstractDictSource, AbstractDictDto>());
            Assert.False(IsGenerated<ObjectDictSource, ObjectDictDto>());
            Assert.False(IsGenerated<TextKeysSource, NumberKeysDto>());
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
