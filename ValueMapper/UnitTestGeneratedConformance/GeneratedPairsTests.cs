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
            var map = typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(source, destination)
                .GetField("Map", BindingFlags.Public | BindingFlags.Static)!.GetValue(null);
            Assert.Equal(registered, map != null);
        }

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
