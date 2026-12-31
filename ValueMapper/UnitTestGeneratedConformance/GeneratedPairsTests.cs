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
        [InlineData(typeof(Holder), typeof(HolderDto), false)]
        public void SuitePairs_AreRegisteredWhenEligible(Type source, Type destination, bool registered)
        {
            var map = typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(source, destination)
                .GetField("Map", BindingFlags.Public | BindingFlags.Static)!.GetValue(null);
            Assert.Equal(registered, map != null);
        }
    }
}
