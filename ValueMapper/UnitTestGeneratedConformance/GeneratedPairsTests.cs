using System.Reflection;
using UnitTestXUnitNet6.Conformance;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class GeneratedPairsTests
    {
        // Without this the suite could pass while generating nothing
        [Theory]
        [InlineData(typeof(Members), typeof(MembersDto), true)]
        [InlineData(typeof(Leaf), typeof(LeafDto), true)]
        [InlineData(typeof(Members), typeof(Unbuildable), true)]
        [InlineData(typeof(Accessors), typeof(AccessorsDto), false)]
        [InlineData(typeof(Holder), typeof(HolderDto), true)]
        public void SuitePairs_AreRegisteredWhenEligible(Type source, Type destination, bool registered)
        {
            typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.CompilerServices.GeneratedMappings")!
                .GetMethod("RunDeferred", BindingFlags.NonPublic | BindingFlags.Static)!.Invoke(null, null);
            var map = typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(source, destination)
                .GetField("Map", BindingFlags.Public | BindingFlags.Static)!.GetValue(null);
            Assert.Equal(registered, map != null);
        }

        // Generated registrations run on first need; a thread that arrives meanwhile waits for them
        [Fact]
        public void DeferredRegistrations_AreSeenByConcurrentFirstUses()
        {
            var runs = 0;
            ValueMapperUtility.CompilerServices.GeneratedMappings.RegisterLater(() =>
            {
                Interlocked.Increment(ref runs);
                Thread.Sleep(100);
                ValueMapperUtility.CompilerServices.GeneratedMappings.Register<LaterSource, LaterTarget>(
                    _ => new LaterTarget { Id = 42 }, 1);
            }, 1);

            var results = new int[8];
            var threads = results.Select((_, i) => new Thread(() =>
                results[i] = ValueMapper.Map<LaterSource, LaterTarget>(new LaterSource(), new HashSet<string>()).Id +
                             ValueMapper.MapList<LaterSource, LaterTarget>(new[] { new LaterSource() })[0].Id)).ToList();
            threads.ForEach(t => t.Start());
            threads.ForEach(t => t.Join());

            Assert.All(results, r => Assert.Equal(42, r));
            Assert.Equal(1, runs);
        }

        // Not mapped anywhere else, and built where the generator cannot see a call to register them
        private sealed class LaterSource { public int Id { get; set; } }
        private sealed class LaterTarget { public int Id { get; set; } }

        // A flat pair also registers a loop, used by list calls on a List<T>
        [Fact]
        public void FlatPairs_AppendToAListThroughTheGeneratedLoop()
        {
            var source = new List<Leaf> { new Leaf(), null!, new Leaf() };
            var result = new List<LeafDto>();

            ValueMapper.MapToExistingList<Leaf, LeafDto>(source, result);

            var loop = typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(typeof(Leaf), typeof(LeafDto))
                .GetField("Append", BindingFlags.Public | BindingFlags.Static)!.GetValue(null);
            Assert.NotNull(loop);
            Assert.Equal(3, result.Count);
            Assert.All(result, Assert.NotNull);
        }
    }
}
