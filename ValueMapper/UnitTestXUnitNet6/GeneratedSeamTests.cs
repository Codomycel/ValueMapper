using System.Reflection;
using ValueMapperUtility;
using ValueMapperUtility.CompilerServices;

namespace UnitTestXUnitNet6
{
    // The runtime's side of a registered generated mapping. The registered delegate marks its
    // result, which shows which engine served each call.
    public class GeneratedSeamTests
    {
        public class Source { public int Value { get; set; } = 1; }
        public class Target { public int Value { get; set; } public bool Generated { get; set; } }
        public class LoopSource { public int Value { get; set; } = 1; }
        public class StaleSource { public int Value { get; set; } = 1; }
        public class LateSource { public int Value { get; set; } = 1; }
        public class UnusedSource { public int Value { get; set; } = 1; }

        private const BindingFlags Hidden = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;

        private static Type Internal(string name, params Type[] arguments)
            => typeof(ValueMapper).Assembly.GetType("ValueMapperUtility." + name + "`2")!.MakeGenericType(arguments);

        private static void Register<TSrc>(int contract = GeneratedMappings.ContractVersion) =>
            GeneratedMappings.Register<TSrc, Target>(_ => new Target { Value = 1, Generated = true }, contract);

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

        // The loop paths of a generated pair call its delegate, with the same null handling
        [Fact]
        public void RegisteredPair_CollectionLoopsHandleNullItems()
        {
            Register<LoopSource>();
            var item = new LoopSource();
            var holed = new[] { item, null!, item };

            Assert.Contains("index 1 is", Assert.Throws<ArgumentNullException>(
                () => ValueMapper.MapList<LoopSource, Target>(holed)).Message);
            Assert.Contains("index 1 is", Assert.Throws<ArgumentNullException>(
                () => ValueMapper.MapToArray<LoopSource, Target>(holed)).Message);

            var appended = new List<Target>();
            ValueMapper.MapToExistingList(holed.ToList(), appended);
            Assert.Equal(new[] { true, false, true }, appended.Select(t => t.Generated));
            Assert.All(ValueMapper.MapList<LoopSource, Target>(Enumerable.Repeat(item, 2000).ToArray()),
                t => Assert.True(t.Generated));
        }

        [Fact]
        public void UnregisteredPair_StillBuildsTheFirstTierAtOnce()
        {
            ValueMapper.PreWarmMapping<UnusedSource, Target>();
            Assert.NotNull(FirstTier<UnusedSource>());
        }

        [Fact]
        public void Register_IgnoresOtherContractsAndKeepsTheFirst()
        {
            Register<StaleSource>(GeneratedMappings.ContractVersion + 1);
            GeneratedMappings.Register<StaleSource, Target>(null!, GeneratedMappings.ContractVersion);
            Assert.False(ValueMapper.Map<StaleSource, Target>(new StaleSource()).Generated);

            Register<StaleSource>();
            GeneratedMappings.Register<StaleSource, Target>(_ => new Target { Value = 2 }, GeneratedMappings.ContractVersion);
            ValueMapper.Clear<StaleSource, Target>();
            Assert.True(ValueMapper.Map<StaleSource, Target>(new StaleSource()).Generated);
        }

        [Fact]
        public void Register_AfterThePairHasRun_TakesEffectAfterClear()
        {
            Assert.False(ValueMapper.Map<LateSource, Target>(new LateSource()).Generated);
            Register<LateSource>();
            Assert.False(ValueMapper.Map<LateSource, Target>(new LateSource()).Generated);
            ValueMapper.Clear<LateSource, Target>();
            Assert.True(ValueMapper.Map<LateSource, Target>(new LateSource()).Generated);
        }
    }
}
