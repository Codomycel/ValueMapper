namespace UnitTestGenerator
{
    // A list element is built by one method per pair, not once per property that copies it (SG-508)
    public partial class GeneratorTests
    {
        [Fact]
        public void ListsOfTheSameElement_ShareOneMethod()
        {
            var compilation = Compile(@"using System.Collections.Generic; using ValueMapperUtility;
public class Line { public int Id { get; set; } }
public class LineDto { public int Id { get; set; } }
public class Order { public List<Line> Lines { get; set; } = new List<Line>(); }
public class OrderDto { public List<LineDto> Lines { get; set; } }
public class Basket { public List<Line> Lines { get; set; } = new List<Line>(); }
public class BasketDto { public List<LineDto> Lines { get; set; } }
public static class Run { public static void Go() {
    ValueMapper.Map<Order, OrderDto>(new Order());
    ValueMapper.Map<Basket, BasketDto>(new Basket());
} }");

            var (output, _) = Generate(compilation);
            var sources = output.SyntaxTrees.Select(t => t.ToString()).ToList();

            Assert.Single(sources, s => s.Contains("internal static global::LineDto Element_"));
            Assert.Equal(2, sources.Count(s => s.Contains("=> Element_")));
            using var assembly = new MemoryStream();
            Assert.True(output.Emit(assembly).Success);
        }
    }
}
