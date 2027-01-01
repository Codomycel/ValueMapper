using Microsoft.CodeAnalysis;

namespace UnitTestGenerator
{
    public partial class GeneratorTests
    {
        // Every name here is a C# keyword or outside ASCII, so unescaped or mangled output would not compile
        private const string AwkwardNames = @"
using ValueMapperUtility;

namespace @namespace.@class
{
    public class @event { public int @int { get; set; } public string @return { get; set; } = """"; public int Straße { get; set; } }
    public class @delegate { public int @int { get; set; } public string @return { get; set; } = """"; public long Straße { get; set; } }
    public class @struct { public @event @base { get; set; } = new(); }
    public class @void { public @delegate @base { get; set; } = new(); }

    public static class @static
    {
        public static void Run()
        {
            ValueMapper.Map<@event, @delegate>(new @event());
            ValueMapper.Map<@struct, @void>(new @struct());
        }
    }
}";

        [Fact]
        public void KeywordAndUnicodeNames_ProduceCompilingCode()
        {
            var (output, result) = Generate(Compile(AwkwardNames));

            Assert.NotEmpty(result.GeneratedTrees);
            Assert.Empty(output.GetDiagnostics().Where(d => d.Severity >= DiagnosticSeverity.Warning
                && d.Location.SourceTree != null && result.GeneratedTrees.Contains(d.Location.SourceTree)));
            Load(output);
        }

        [Theory]
        [InlineData("ValueMapper.Map<Missing, Target>(new Missing());")]
        [InlineData("ValueMapper.Map<Source, Missing>(new Source());")]
        [InlineData("ValueMapper.Map<Source, Target>(")]
        [InlineData("ValueMapper.Map<Source,>(new Source());")]
        [InlineData("ValueMapper.Map<Cycle, Target>(null);")]
        [InlineData("ValueMapper.Map<Source, Twice>(new Source());")]
        [InlineData("ValueMapper.Map<Source, Unknown>(new Source());")]
        [InlineData("ValueMapper.MapList<Source, Target>(missing);")]
        public void BrokenCode_CausesNoGeneratorException(string statement)
        {
            var source = @"
using ValueMapperUtility;
public class Source { public int Value { get; set; } }
public class Target { public int Value { get; set; } }
public class Cycle : Cycle { public int Value { get; set; } }
public class Twice { public int Value { get; set; } public int Value { get; set; } }
public class Unknown { public Nowhere Value { get; set; } }
public static class Program { public static void Run() { " + statement + " } }";

            var (_, result) = Generate(Compile(source));

            Assert.All(result.Results, r => Assert.Null(r.Exception));
            Assert.DoesNotContain(result.Diagnostics, d => d.Severity >= DiagnosticSeverity.Warning);
        }

        [Theory]
        [InlineData("public class S { public int A { get; set; } public int a { get; set; } } public class D { public int A { get; set; } }", "'a'")]
        [InlineData("public class B { public int A { get; set; } } public class S { public int A { get; set; } } public class D : B { public new long A { get; set; } }", "'A'")]
        [InlineData("public class N { public int V { get; set; } } public class M { public System.Guid V { get; set; } } public class S { public N? Child { get; set; } } public class D { public M? Child { get; set; } }", "in 'Child', 'V'")]
        public void FallbackDiagnostics_NameThePairTheMemberAndWhatHappens(string types, string member)
        {
            var (_, result) = Generate(Compile("using ValueMapperUtility; " + types +
                " public static class Run { public static void Go() => ValueMapper.Map<S, D>(new S()); }"));

            var message = Assert.Single(result.Diagnostics).GetMessage();
            Assert.Contains("from 'global::S' to 'global::D'", message);
            Assert.Contains(member, message);
            Assert.Contains("The runtime engine maps it.", message);
        }

        [Fact]
        public void GeneratedCodeAndDiagnostics_HoldNoPaths()
        {
            const string folder = "C:\\private-folder\\";
            var tree = Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree.ParseText(AwkwardNames, path: folder + "Names.cs");
            var compilation = Compile("public class Unused { }").AddSyntaxTrees(tree);

            var (_, result) = Generate(compilation);

            Assert.NotEmpty(result.GeneratedTrees);
            Assert.All(result.GeneratedTrees, t => Assert.DoesNotContain("private-folder", t.ToString()));
            Assert.All(result.Diagnostics, d => Assert.DoesNotContain("private-folder", d.GetMessage()));
        }
    }
}
