using Microsoft.CodeAnalysis;
using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGenerator
{
    public partial class GeneratorTests
    {
        // Records print their members, so equal text means equal results
        private const string Constructed = @"
#nullable enable
using System;
using System.Linq;
using ValueMapperUtility;

namespace System.Runtime.CompilerServices { internal static class IsExternalInit { } }

public enum Kind { None, Some }
public class Source
{
    public int Id { get; set; }
    public string? Name { get; set; }
    public int? Count { get; set; }
    public Kind Kind { get; set; }
    public DateTime When { get; set; }
    public string Extra { get; set; } = ""x"";
}
public record Person(int Id, string? Name, int? Count, Kind Kind) { public string Extra { get; init; } = """"; public DateTime When { get; set; } }
public record Fragile(int Id) { public int Twice { get; } = Id == 0 ? throw new InvalidOperationException(""boom"") : Id * 2; }

public static class Program
{
    public static string Run()
    {
        var source = new Source { Id = 7, Name = ""n"", Kind = Kind.Some, When = new DateTime(2000, 1, 2), Extra = ""e"" };
        var one = ValueMapper.Create<Source, Person>(source).ToString();
        var many = string.Join("";"", ValueMapper.CreateList<Source, Person>(new[] { source, source }).Select(p => p.ToString()));
        var fine = ValueMapper.Create<Source, Fragile>(source).ToString();
        string failure;
        try { ValueMapper.Create<Source, Fragile>(new Source()); failure = ""none""; }
        catch (Exception e) { failure = e.GetType().Name + "" "" + e.InnerException?.Message; }
        var report = ValueMapper.GetCreationReport<Source, Person>();
        return string.Join(""|"", one, many, fine, failure, string.Join("","", report.MappedProperties));
    }
}";

        private static string Run(Assembly assembly)
            => (string)assembly.GetType("Program")!.GetMethod("Run")!.Invoke(null, null)!;

        private static object? Registered(Assembly assembly, string destination)
            => typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(assembly.GetType("Source")!, assembly.GetType(destination)!)
                .GetField("Creation")!.GetValue(null);

        [Fact]
        public void GeneratedCreation_BehavesAsTheRuntimeDoes()
        {
            var (output, _) = Generate(Compile(Constructed));
            var generated = Load(output);
            var runtime = Load(Compile(Constructed));

            var result = Run(generated);

            Assert.Equal(Run(runtime), result);
            Assert.Contains("TargetInvocationException boom", result);
            Assert.NotNull(Registered(generated, "Person"));
            Assert.NotNull(Registered(generated, "Fragile"));
            Assert.Null(Registered(runtime, "Person"));
        }

        // The example of documentation/guides/diagnostics.md
        [Fact]
        public void TheDocumentedDiagnosticExample_ReportsVMG001()
        {
            var (_, result) = Generate(Compile("""
                using ValueMapperUtility;
                public class Customer { public string Name { get; set; } = ""; }
                public class CustomerDto
                {
                    private string _name = "";
                    public string Name { get => _name; set => _name = value.Trim(); }
                }
                public static class Program
                {
                    public static void Run(Customer customer) { var dto = ValueMapper.Map<Customer, CustomerDto>(customer); }
                }
                """));

            var diagnostic = Assert.Single(result.Diagnostics);
            Assert.Equal("VMG001", diagnostic.Id);
            Assert.Contains("'Name' is not an auto-property", diagnostic.GetMessage());
        }

        [Theory]
        [InlineData("public record D(int A, int B = 2);", "'B'")]
        [InlineData("public record D(long A);", "'A'")]
        [InlineData("public class D { public D(int a) { } public D() : this(0) { } internal D(int a, int b) { } }", null)]
        [InlineData("public class D { public D(int a) { } public D(string b) { } }", "exactly one usable public constructor")]
        [InlineData("public class D { public D(ref int a) { } }", "'a'")]
        [InlineData("public record D([property: ValueMapperUtility.Attribute.ValueMapperIgnore] int A);", "attributes")]
        [InlineData("public record D(S A);", "'A'")]
        public void ConstructorsTheRuntimeMustPlan_AreLeftToIt(string destination, string? reason)
        {
            var (output, result) = Generate(Compile("using ValueMapperUtility; " +
                "namespace System.Runtime.CompilerServices { internal static class IsExternalInit { } } " +
                "public class S { public int A { get; set; } } " + destination +
                " public static class Program { public static void Run() => ValueMapper.Create<S, D>(new S()); }"));

            Load(output);
            if (reason == null)
                return; // has a public parameterless constructor, so maps as with Map
            Assert.Empty(result.GeneratedTrees);
            Assert.Contains(reason, Assert.Single(result.Diagnostics).GetMessage());
        }
    }
}
