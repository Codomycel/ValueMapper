using System.Collections.Immutable;
using System.Reflection;
using System.Runtime.Loader;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using ValueMapperUtility;
using ValueMapperUtility.Generator;

[assembly: CollectionBehavior(DisableTestParallelization = true)]

namespace UnitTestGenerator
{
    public partial class GeneratorTests
    {
        private static readonly MetadataReference[] Framework =
            ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
            .Split(Path.PathSeparator)
            .Where(p => Path.GetFileName(p).StartsWith("System.") || Path.GetFileName(p) is "netstandard.dll" or "mscorlib.dll")
            .Select(p => (MetadataReference)MetadataReference.CreateFromFile(p))
            .Append(MetadataReference.CreateFromFile(typeof(ValueMapper).Assembly.Location))
            .ToArray();

        private static CSharpCompilation Compile(string source, params MetadataReference[] extra) =>
            CSharpCompilation.Create("Consumer_" + Guid.NewGuid().ToString("N"),
                new[] { CSharpSyntaxTree.ParseText(source, path: "Consumer.cs") },
                Framework.Concat(extra),
                new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary, nullableContextOptions: NullableContextOptions.Enable));

        private static (Compilation Output, GeneratorDriverRunResult Result) Generate(CSharpCompilation compilation)
        {
            GeneratorDriver driver = CSharpGeneratorDriver.Create(new ValueMapperGenerator());
            driver = driver.RunGeneratorsAndUpdateCompilation(compilation, out var output, out _);
            return (output, driver.GetRunResult());
        }

        private static Assembly Load(Compilation compilation)
        {
            using var stream = new MemoryStream();
            var result = compilation.Emit(stream);
            Assert.True(result.Success, string.Join("\n", result.Diagnostics));
            stream.Position = 0;
            return AssemblyLoadContext.Default.LoadFromStream(stream);
        }

        // Types with a generated mapping and a method per pair that compares it with the runtime,
        // which an ignored set forces without ignoring anything
        private const string Consumer = @"
using System;
using System.Collections.Generic;
using ValueMapperUtility;
using ValueMapperUtility.Attribute;

namespace Demo
{
    public enum Kind { A, B }
    public class Base { public int Inherited { get; set; } = 4; }
    public class Source : Base
    {
        public int Number { get; set; } = 7;
        public string? Text { get; set; } = ""t"";
        public Kind Kind { get; set; } = Kind.B;
        public DateTime When { get; set; } = new DateTime(2020, 1, 2);
        public int Widened { get; set; } = 3;
        public byte Small { get; set; } = 200;
        public int Wrapped { get; set; } = 5;
        public int Original { get; set; } = 8;
        public int Skipped { get; set; } = 1;
        public object Anything { get; set; } = 2;
        public int @class { get; set; } = 6;
    }
    public record Target
    {
        public int Inherited { get; set; }
        public int number { get; init; }
        public string? Text { get; internal set; }
        public Kind Kind { get; set; }
        public DateTime When { get; set; }
        public long Widened { get; set; }
        public decimal Small { get; set; }
        public int? Wrapped { get; set; }
        [ValueMapperMapping(""Original"")] public int Renamed { get; set; }
        [ValueMapperIgnore] public int Skipped { get; set; } = 9;
        public object? Anything { get; set; }
        public int @class { get; set; }
        public int Unmatched { get; set; } = 11;
    }
    public struct Point { public int X { get; set; } }
    public class PointDto { public int X { get; set; } }

    public static class Run
    {
        private static readonly HashSet<string> None = new() { ""no such property"" };
        public static object[] Target()
        {
            var s = new Source();
            return new object[] { ValueMapper.Map<Source, Target>(s), ValueMapper.Map<Source, Target>(s, None) };
        }
        public static object[] Point()
        {
            var s = new Point { X = 2 };
            return new object[] { ValueMapper.Map<Point, PointDto>(s).X, ValueMapper.Map<Point, PointDto>(s, None).X };
        }
    }
}";

        private static bool IsRegistered(Type source, Type destination)
        {
            typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.CompilerServices.GeneratedMappings")!
                .GetMethod("RunDeferred", BindingFlags.NonPublic | BindingFlags.Static)!.Invoke(null, null);
            return typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(source, destination)
                .GetField("Map", BindingFlags.Public | BindingFlags.Static)!.GetValue(null) != null;
        }

        [Fact]
        public void FlatPairs_AreGeneratedWarningFreeAndMatchTheRuntime()
        {
            var (output, result) = Generate(Compile(Consumer));
            Assert.Empty(result.Diagnostics);
            Assert.Equal(3, result.GeneratedTrees.Length); // two pairs and the initializer
            Assert.DoesNotContain(output.GetDiagnostics(),
                d => d.Severity >= DiagnosticSeverity.Warning && d.Location.SourceTree?.FilePath != "Consumer.cs");

            var run = Load(output).GetType("Demo.Run")!;
            var targets = (object[])run.GetMethod("Target")!.Invoke(null, null)!;
            Assert.True(IsRegistered(run.Assembly.GetType("Demo.Source")!, run.Assembly.GetType("Demo.Target")!));
            Assert.NotSame(targets[0], targets[1]);
            Assert.Equal(targets[1], targets[0]); // record equality: every member
            var points = (object[])run.GetMethod("Point")!.Invoke(null, null)!;
            Assert.Equal(new object[] { 2, 2 }, points);
        }

        [Theory]
        [InlineData("public class S { public int A { get; set; } } public class D { public int A { get; private set; } }", "setter")]
        [InlineData("public class S { public int A { private get; set; } } public class D { public int A { get; set; } }", "getter")]
        [InlineData("public class S { public int A { get; set; } } public class D { int a; public int A { get => a; set => a = value; } }", "auto-property")]
        [InlineData("public class S { public int A => 1; } public class D { public int A { get; set; } }", "auto-property")]
        [InlineData("public class S { public int A { get; set; } } public class D { public virtual int A { get; set; } }", "auto-property")]
        [InlineData("public class S { public int A { get; set; } public int a { get; set; } } public class D { public int A { get; set; } }", "same name")]
        [InlineData("public class S { public string A { get; set; } = \"\"; } public class D { public bool A { get; set; } }", "conversion")]
        [InlineData("public enum E { X } public enum F { X } public class S { public E A { get; set; } } public class D { public F A { get; set; } }", "conversion")]
        [InlineData("public class N { } public class S { public N A { get; set; } = new(); } public class D { public N A { get; set; } = new(); }", "conversion")]
        [InlineData("public class S { public int[] A { get; set; } = new int[0]; } public class D { public long[] A { get; set; } = new long[0]; }", "conversion")]
        [InlineData("public class S { public System.Collections.Generic.HashSet<int> A { get; set; } = new(); } public class D { public System.Collections.Generic.HashSet<int> A { get; set; } = new(); }", "conversion")]
        [InlineData("public class S { public int[] A { get; set; } = new int[0]; public int B { get; set; } } public class D { public int[] A { get; set; } = new int[0]; public int B { get; init; } }", "init-only")]
        [InlineData("public class S { } public class D { private D() { } public D(int x) { } }", null)]
        [InlineData("public class S { public int A { get; set; } } public struct D { public int A { get; set; } }", "concrete class")]
        [InlineData("public class S { } public class D : System.Collections.Generic.List<int> { }", "collection")]
        [InlineData("public class S { public int A { get; set; } } public class D { [System.Obsolete(\"no\", true)] public int A { get; set; } }", "obsolete")]
        [InlineData("public class N { public S? Back { get; set; } } public class M { public D? Back { get; set; } } public class S { public N? A { get; set; } } public class D { public M? A { get; set; } }", "cycle")]
        [InlineData("public class N { public int V { get; set; } } public class M { public M() => System.Console.Write(1); public int V { get; set; } } public class S { public N? A { get; set; } } public class D { public M? A { get; set; } }", "guards")]
        [InlineData("public class N { public int V { get; set; } } public class M { public int V { get; set; } = int.Parse(\"1\"); } public class S { public N? A { get; set; } } public class D { public M? A { get; set; } }", "guards")]
        public void PairsThatCouldDiffer_AreLeftToTheRuntimeWithAReason(string types, string? reason)
        {
            var source = "using ValueMapperUtility; " + types +
                         " public static class Run { public static void Go() { ValueMapper.Map<S, D>(new S()); ValueMapper.Map<S, D>(new S()); } }";
            var (_, result) = Generate(Compile(source));

            Assert.Empty(result.GeneratedTrees);
            if (reason == null)
                return; // does not satisfy new(), so there is no call to report
            var diagnostic = Assert.Single(result.Diagnostics);
            Assert.Equal("VMG001", diagnostic.Id);
            Assert.Equal(DiagnosticSeverity.Info, diagnostic.Severity);
            Assert.Contains(reason, diagnostic.GetMessage());
        }

        private const string Pair = "public class S { public int A { get; set; } } public class D { public int A { get; set; } } ";

        [Theory]
        [InlineData("ValueMapper.Map<S, D>(new S())", true)]
        [InlineData("ValueMapper.MapList<S, D>(new[] { new S() })", true)]
        [InlineData("ValueMapper.MapToArray<S, D>(new[] { new S() })", true)]
        [InlineData("ValueMapper.TryMap(new S(), out D d)", true)]
        [InlineData("(System.Func<S, System.Collections.Generic.ISet<string>?, D>)ValueMapper.Map<S, D>", true)]
        [InlineData("M.Map<S, D>(new S())", true)]
        [InlineData("Map<S, D>(new S())", true)]
        [InlineData("ValueMapper.Map<S, D>(new S(), null)", true)]
        [InlineData("ValueMapper.Map<S, D>(new S(), (s, d) => { })", true)]
        [InlineData("ValueMapper.MapList<S, D>(new[] { new S() }, (s, d) => { })", true)]
        [InlineData("ValueMapper.MapToExistingList<S, D>(new[] { new S() }, new System.Collections.Generic.List<D>())", true)]
        [InlineData("Warm(() => ValueMapper.PreWarmMapping<S, D>())", true)]
        [InlineData("M.TryMap<S, D>(new S(), out var d)", true)]
        [InlineData("((System.Func<object>)(() => ValueMapper.Map<S, D>(new S())))()", true)]
        [InlineData("ValueMapper.MapToExisting(new S(), new D())", false)]
        [InlineData("ValueMapper.MapToExisting<S, D>(new S(), new D())", false)]
        [InlineData("ValueMapper.Map<dynamic, D>(new S())", false)]
        [InlineData("ValueMapper.Map<D, D>(new D())", false)]
        [InlineData("ValueMapper.GetMappingReport<S, D>()", false)]
        [InlineData("typeof(ValueMapper).GetMethod(\"PreWarmMapping\")!.MakeGenericMethod(typeof(S), typeof(D))", false)]
        [InlineData("ValueMapper.Map(new S())", false)]
        [InlineData("Open<S, D>(new S())", false)]
        public void CallShapes(string call, bool generated)
        {
            var source = "using ValueMapperUtility; using M = ValueMapperUtility.ValueMapper; using static ValueMapperUtility.ValueMapper; " + Pair +
                         "public static class Run { public static object Go() => " + call + "; " +
                         "static T2 Open<T1, T2>(T1 s) where T2 : new() => ValueMapper.Map<T1, T2>(s); " +
                         "static object Warm(System.Action warm) { warm(); return null!; } }";
            var (_, result) = Generate(Compile(source));
            Assert.Equal(generated ? 2 : 0, result.GeneratedTrees.Length);
        }

        [Theory]
        [InlineData("public class S { public S? Next { get; set; } } public class D { public D? Next { get; set; } }")]
        [InlineData("public class S { public System.Collections.Generic.List<S>? Children { get; set; } } public class D { public System.Collections.Generic.List<D>? Children { get; set; } }")]
        [InlineData("public class S { public S[]? Children { get; set; } } public class D { public D[]? Children { get; set; } }")]
        [InlineData("public class S { public System.Collections.Generic.Dictionary<string, S>? Map { get; set; } } public class D { public System.Collections.Generic.Dictionary<string, D>? Map { get; set; } }")]
        [InlineData("public class N<T> { public N<N<T>>? Deeper { get; set; } } public class M<T> { public M<M<T>>? Deeper { get; set; } } public class S { public N<int>? A { get; set; } } public class D { public M<int>? A { get; set; } }")]
        public void RecursiveTypeGraphs_TerminateAndAreLeftToTheRuntime(string types)
        {
            var (_, result) = Generate(Compile("using ValueMapperUtility; " + types +
                                               " public static class Run { public static void Go() => ValueMapper.Map<S, D>(new S()); }"));

            Assert.Null(result.Results[0].Exception);
            Assert.Empty(result.GeneratedTrees);
            Assert.Equal("VMG001", Assert.Single(result.Diagnostics).Id);
        }

        [Fact]
        public void TypesFromAReferencedAssembly_AreGeneratedOnlyForAutoProperties()
        {
            var library = Compile(Pair + "public class Manual { int a; public int A { get => a; set => a = value; } }");
            using var stream = new MemoryStream();
            Assert.True(library.Emit(stream).Success);
            var reference = MetadataReference.CreateFromImage(stream.ToArray());

            var (_, result) = Generate(Compile(
                "using ValueMapperUtility; public static class Run { public static void Go() { ValueMapper.Map<S, D>(new S()); ValueMapper.Map<S, Manual>(new S()); } }",
                reference));

            Assert.Equal(2, result.GeneratedTrees.Length);
            Assert.Contains("auto-property", Assert.Single(result.Diagnostics).GetMessage());
        }

        [Fact]
        public void Output_IsDeterministicAndOnePerPair()
        {
            var source = "using ValueMapperUtility; " + Pair +
                         "public static class Run { public static void Go() { ValueMapper.Map<S, D>(new S()); ValueMapper.Map<S, D>(new S()); } }";
            var compilation = Compile(source);
            string[] Texts() => Generate(compilation).Result.GeneratedTrees.Select(t => t.FilePath + t).ToArray();

            var first = Texts();
            Assert.Equal(2, first.Length);
            Assert.Equal(first, Texts());
        }

        [Fact]
        public void UnrelatedEdits_LeavePairsCached()
        {
            var compilation = Compile("using ValueMapperUtility; " + Pair +
                                      "public static class Run { public static void Go() => ValueMapper.Map<S, D>(new S()); }");
            GeneratorDriver driver = CSharpGeneratorDriver.Create(
                new[] { new ValueMapperGenerator().AsSourceGenerator() },
                driverOptions: new GeneratorDriverOptions(default, trackIncrementalGeneratorSteps: true));
            driver = driver.RunGenerators(compilation);
            driver = driver.RunGenerators(compilation.AddSyntaxTrees(CSharpSyntaxTree.ParseText("class Unrelated { }")));

            var reasons = driver.GetRunResult().Results[0].TrackedSteps["Pairs"]
                .SelectMany(step => step.Outputs).Select(o => o.Reason);
            Assert.All(reasons, r => Assert.True(r is IncrementalStepRunReason.Cached or IncrementalStepRunReason.Unchanged, r.ToString()));
            var outputs = OutputReasons(driver);
            Assert.NotEmpty(outputs);
            Assert.All(outputs, r => Assert.True(r is IncrementalStepRunReason.Cached or IncrementalStepRunReason.Unchanged, r.ToString()));
        }

        private static List<IncrementalStepRunReason> OutputReasons(GeneratorDriver driver)
            => driver.GetRunResult().Results[0].TrackedOutputSteps.SelectMany(s => s.Value)
                .SelectMany(step => step.Outputs).Select(o => o.Reason).ToList();

        [Fact]
        public void HostileNames_Compile()
        {
            var (output, result) = Generate(Compile(@"
using ValueMapperUtility;
namespace @event.@namespace
{
    public class Outer<T> { public class @class { public T? @int { get; set; } public int @return { get; set; } } }
    public class @record { public int @int { get; set; } public int @return { get; set; } }
    public class Outer { public class @class { public int @return { get; set; } } }
    public static class Run
    {
        public static void Go()
        {
            ValueMapper.Map<Outer<int>.@class, @record>(new Outer<int>.@class());
            ValueMapper.Map<Outer.@class, @record>(new Outer.@class());
        }
    }
}"));
            Assert.Equal(3, result.GeneratedTrees.Length);
            Load(output);
        }

        [Fact]
        public void ChangingOneType_RegeneratesOnlyItsPair()
        {
            var calls = CSharpSyntaxTree.ParseText(
                "using ValueMapperUtility; public static class Run { public static void Go() { ValueMapper.Map<S, D>(new S()); ValueMapper.Map<S2, D2>(new S2()); } }");
            var first = CSharpSyntaxTree.ParseText(Pair);
            var second = CSharpSyntaxTree.ParseText("public class S2 { public int A { get; set; } } public class D2 { public int A { get; set; } }");
            var compilation = Compile("").RemoveAllSyntaxTrees().AddSyntaxTrees(calls, first, second);

            GeneratorDriver driver = CSharpGeneratorDriver.Create(
                new[] { new ValueMapperGenerator().AsSourceGenerator() },
                driverOptions: new GeneratorDriverOptions(default, trackIncrementalGeneratorSteps: true));
            driver = driver.RunGenerators(compilation);
            driver = driver.RunGenerators(compilation.ReplaceSyntaxTree(second, CSharpSyntaxTree.ParseText(
                "public class S2 { public int A { get; set; } public int B { get; set; } } public class D2 { public int A { get; set; } public int B { get; set; } }")));

            var reasons = driver.GetRunResult().Results[0].TrackedSteps["Pairs"]
                .SelectMany(step => step.Outputs).Select(o => o.Reason).ToList();
            Assert.Single(reasons, r => r is IncrementalStepRunReason.Modified or IncrementalStepRunReason.New);
            Assert.Single(reasons, r => r is IncrementalStepRunReason.Cached or IncrementalStepRunReason.Unchanged);
            // Of the emitted files, only the changed pair's is rewritten
            Assert.Single(OutputReasons(driver), r => r == IncrementalStepRunReason.Modified);
        }

        [Fact]
        public void Cancellation_IsHonoured()
        {
            var compilation = Compile("using ValueMapperUtility; " + Pair +
                                      "public static class Run { public static void Go() => ValueMapper.Map<S, D>(new S()); }");
            GeneratorDriver driver = CSharpGeneratorDriver.Create(new ValueMapperGenerator());
            Assert.ThrowsAny<OperationCanceledException>(() => driver.RunGenerators(compilation, new CancellationToken(true)));
        }
    }
}
