using System.Reflection;
using ValueMapperUtility;

namespace UnitTestXUnitNet6
{
    // The runtime's side of a registered generated mapping. The registered delegate marks its
    // result, which shows which engine served each call.
    public class GeneratedSeamTests
    {
        public class Source { public int Value { get; set; } = 1; }
        public class Target { public int Value { get; set; } public bool Generated { get; set; } }
        public class UnusedSource { public int Value { get; set; } = 1; }

        private const BindingFlags Hidden = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;

        private static Type Internal(string name, params Type[] arguments)
            => typeof(ValueMapper).Assembly.GetType("ValueMapperUtility." + name + "`2")!.MakeGenericType(arguments);

        private static void Register<TSrc>() =>
            Internal("GeneratedMapping", typeof(TSrc), typeof(Target)).GetField("Map", Hidden)!
                .SetValue(null, new Func<TSrc, Target>(_ => new Target { Value = 1, Generated = true }));

        private static object? FirstTier<TSrc>() =>
            Internal("StaticMapper", typeof(TSrc), typeof(Target)).GetField("Map", Hidden)!.GetValue(null);

        [Fact]
        public void RegisteredPair_UsesGeneratedMappingAndCompilesOnlyWhenTheRuntimeIsNeeded()
        {
            Register<Source>();
            var item = new Source();

            void EveryCreatingApiIsGenerated()
            {
                var appended = new List<Target>();
                ValueMapper.PreWarmMapping<Source, Target>();
                ValueMapper.MapToExistingList(new[] { item }, appended);
                Assert.True(ValueMapper.Map<Source, Target>(item).Generated);
                Assert.True(ValueMapper.MapList<Source, Target>(new[] { item })[0].Generated);
                Assert.True(ValueMapper.MapList<Source, Target>(Enumerable.Repeat(item, 2000))[1999].Generated);
                Assert.True(ValueMapper.MapToArray<Source, Target>(new[] { item })[0].Generated);
                Assert.True(appended[0].Generated);
                Assert.Null(FirstTier<Source>());
            }

            EveryCreatingApiIsGenerated();
            ValueMapper.Clear<Source, Target>();
            EveryCreatingApiIsGenerated();
            ValueMapper.ClearCaches();
            EveryCreatingApiIsGenerated();

            var ignoring = new HashSet<string> { "Value" };
            var viaRuntime = ValueMapper.Map<Source, Target>(item, ignoring);
            Assert.False(viaRuntime.Generated);
            Assert.Equal(0, viaRuntime.Value);
            Assert.Equal(1, ValueMapper.MapToExisting(item, new Target()).Value);
            Assert.NotNull(FirstTier<Source>());
            Assert.True(ValueMapper.Map<Source, Target>(item).Generated);
        }

        [Fact]
        public void UnregisteredPair_StillBuildsTheFirstTierAtOnce()
        {
            ValueMapper.PreWarmMapping<UnusedSource, Target>();
            Assert.NotNull(FirstTier<UnusedSource>());
        }
    }
}
