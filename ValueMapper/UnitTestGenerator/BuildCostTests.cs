using System.Diagnostics;
using System.Text;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using ValueMapperUtility.Generator;

namespace UnitTestGenerator
{
    // Build cost of the generator (SG-614, SG-615): what it costs a build, and how its output grows
    public partial class GeneratorTests
    {
        private static CSharpCompilation ManyPairs(int pairs, out SyntaxTree last, string extra = "")
        {
            var trees = new List<SyntaxTree>();
            var calls = new StringBuilder("using ValueMapperUtility; public static class Run { public static void Go() {");
            for (var i = 0; i < pairs; i++)
            {
                var members = "public int A { get; set; } public string B { get; set; } = \"\"; public long C { get; set; }"
                    + (i == pairs - 1 ? extra : "");
                trees.Add(CSharpSyntaxTree.ParseText($"public class S{i} {{ {members} }} public class D{i} {{ {members} }}"));
                calls.Append($"ValueMapper.Map<S{i}, D{i}>(new S{i}());");
            }
            last = trees[pairs - 1];
            trees.Add(CSharpSyntaxTree.ParseText(calls.Append("} }").ToString()));
            return Compile("").RemoveAllSyntaxTrees().AddSyntaxTrees(trees);
        }

        [Fact]
        public void ManyPairs_StayWithinBudgetAndAnEditRegeneratesOne()
        {
            // Budgets: 10 s for a first run, which is many times the measured cost, and one output per edit
            foreach (var pairs in new[] { 10, 50, 200 })
            for (var run = 0; run < 3; run++)
            {
                var compilation = ManyPairs(pairs, out var last);
                GeneratorDriver driver = CSharpGeneratorDriver.Create(
                    new[] { new ValueMapperGenerator().AsSourceGenerator() },
                    driverOptions: new GeneratorDriverOptions(default, trackIncrementalGeneratorSteps: true));
                var watch = Stopwatch.StartNew();
                driver = driver.RunGenerators(compilation);
                var first = watch.Elapsed;

                var edited = ManyPairs(pairs, out var changed, " public int Added { get; set; }");
                watch.Restart();
                driver = driver.RunGenerators(compilation.ReplaceSyntaxTree(last, changed));
                var second = watch.Elapsed;

                var reasons = OutputReasons(driver);
                Console.WriteLine($"{pairs} pairs: first {first.TotalMilliseconds:F0} ms, after a one-member edit " +
                                  $"{second.TotalMilliseconds:F0} ms, outputs {string.Join(", ", reasons.GroupBy(r => r).Select(g => $"{g.Count()} {g.Key}"))}");
                Assert.True(first < TimeSpan.FromSeconds(10), $"first run took {first}");
                Assert.Single(reasons, r => r == IncrementalStepRunReason.Modified);
            }
        }

        [Fact]
        public void GeneratedAssemblySize_GrowsLinearly()
        {
            long Size(int pairs)
            {
                var (output, _) = Generate(ManyPairs(pairs, out _));
                using var with = new MemoryStream();
                Assert.True(output.Emit(with).Success);
                using var without = new MemoryStream();
                Assert.True(ManyPairs(pairs, out _).Emit(without).Success);
                return with.Length - without.Length;
            }

            long ten = Size(10), hundred = Size(100), twoHundred = Size(200);
            Console.WriteLine($"added bytes: 10 pairs {ten}, 100 pairs {hundred}, 200 pairs {twoHundred}");

            var perPair = (hundred - ten) / 90.0;
            Assert.InRange((twoHundred - hundred) / 100.0, perPair * 0.8, perPair * 1.2);
        }
    }
}
