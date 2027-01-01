using ValueMapperUtility;

namespace UnitTestXUnitNet6
{
    public class CompatibilityTests
    {
        [Fact]
        public void LibraryCompiledAgainst130_RunsUnchanged()
        {
            // The library under test, not the 1.3.0 package, is what got loaded
            Assert.NotNull(typeof(ValueMapper).GetMethod("Create"));

            Assert.Equal(new[]
            {
                "1|a|kept", "2|a|kept", "1|a|kept", "1|a|kept", "1|a|kept", "2|a|kept", "1|a|kept", "1|a|kept",
                "Id,Title|Name|", "5",
            }, CompatibilityConsumer130.Consumer.Run());
        }
    }
}
