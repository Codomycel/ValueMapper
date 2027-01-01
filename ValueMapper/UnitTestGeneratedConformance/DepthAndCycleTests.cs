using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class Loop { public int Id { get; set; } public Loop? Next { get; set; } }
    public class LoopDto { public int Id { get; set; } public LoopDto? Next { get; set; } }

    public class Core { public int Id { get; set; } }
    public class CoreDto { public int Id { get; set; } }
    public class Middle { public Core? Core { get; set; } }
    public class MiddleDto { public CoreDto? Core { get; set; } }
    public class Outer { public Middle? Middle { get; set; } }
    public class OuterDto { public MiddleDto? Middle { get; set; } }

    public class DepthAndCycleTests
    {
        [Fact]
        public void CyclicTypes_AreLeftToTheRuntimeWhichCutsTheCycle()
        {
            var source = new Loop { Id = 1 };
            source.Next = new Loop { Id = 2, Next = source };

            var actual = ValueMapper.Map<Loop, LoopDto>(source);

            Assert.Equal(2, actual.Next!.Id);
            Assert.False(IsGenerated<Loop, LoopDto>());
        }

        [Fact]
        public void ADepthLimitChangedAtRunTime_AppliesToGeneratedPairs()
        {
            var source = new Outer { Middle = new Middle { Core = new Core { Id = 3 } } };
            var previous = ValueMapper.MaxMappingDepth;
            try
            {
                foreach (var limit in new[] { 32, 0, 1, 2, 32 })
                {
                    ValueMapper.MaxMappingDepth = limit;
                    var expected = ValueMapper.Map<Outer, OuterDto>(source, new HashSet<string>());
                    var actual = ValueMapper.Map<Outer, OuterDto>(source);

                    Assert.Equal(expected.Middle == null, actual.Middle == null);
                    Assert.Equal(expected.Middle?.Core?.Id, actual.Middle?.Core?.Id);
                }
            }
            finally
            {
                ValueMapper.MaxMappingDepth = previous;
            }
            Assert.True(IsGenerated<Outer, OuterDto>());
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
