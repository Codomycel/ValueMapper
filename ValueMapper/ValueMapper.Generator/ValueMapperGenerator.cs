using System.Collections.Generic;
using System.Collections.Immutable;
using System.Linq;
using System.Text;
using System.Threading;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Text;

namespace ValueMapperUtility.Generator
{
    /// <summary>
    /// Generates mappings for the pairs a compilation passes to the ValueMapper API and registers
    /// them with the runtime. A pair that could behave differently is left to the runtime.
    /// </summary>
    [Generator(LanguageNames.CSharp)]
    public sealed partial class ValueMapperGenerator : IIncrementalGenerator
    {
        internal const string PairsStep = "Pairs";
        internal const string ModelStep = "Models";

        private static readonly DiagnosticDescriptor RuntimePair = new DiagnosticDescriptor(
            "VMG001", "Pair is mapped at run time",
            "No mapping is generated from '{0}' to '{1}': {2}. The runtime engine maps it.",
            "ValueMapper", DiagnosticSeverity.Info, isEnabledByDefault: true,
            helpLinkUri: "https://codomycel.github.io/ValueMapper/guides/diagnostics.html");

        public void Initialize(IncrementalGeneratorInitializationContext context)
        {
            // C# 9 for module initializers, and a runtime that accepts registrations
            var enabled = context.CompilationProvider
                .Combine(context.AnalyzerConfigOptionsProvider)
                .Select((input, _) =>
                {
                    var (compilation, options) = input;
                    if (options.GlobalOptions.TryGetValue("build_property.ValueMapperGeneration", out var value) &&
                        string.Equals(value, "false", System.StringComparison.OrdinalIgnoreCase))
                        return null;

                    var supported = compilation is CSharpCompilation csharp &&
                        csharp.LanguageVersion >= LanguageVersion.CSharp9 &&
                        compilation.GetTypeByMetadataName("ValueMapperUtility.CompilerServices.GeneratedMappings") != null &&
                        compilation.GetTypeByMetadataName("System.Runtime.CompilerServices.ModuleInitializerAttribute") != null;
                    return supported ? ClassName(compilation.AssemblyName ?? "") : null;
                });

            AddInterceptors(context, enabled);

            var references = context.SyntaxProvider
                .CreateSyntaxProvider(
                    static (node, _) => node is SimpleNameSyntax name && Discovery.IsCandidate(name.Identifier.ValueText),
                    static (syntax, cancellation) => Discovery.Analyze(syntax, cancellation))
                .Where(static model => model != null)
                .Select(static (model, _) => model!)
                .WithTrackingName(ModelStep);

            var collected = references.Collect();

            // One model per pair, whatever the number of call sites
            var pairs = collected
                .SelectMany(static (models, _) => models
                    .GroupBy(m => m.Key, System.StringComparer.Ordinal)
                    .OrderBy(g => g.Key, System.StringComparer.Ordinal)
                    .Select(g => g.First().WithoutLocation()))
                .WithTrackingName(PairsStep);

            context.RegisterSourceOutput(pairs.Combine(enabled), static (output, input) =>
            {
                var (pair, className) = input;
                if (className != null && pair.FallbackReason == null)
                    output.AddSource(className + "." + pair.Id + ".g.cs",
                        SourceText.From(Emitter.Pair(className, pair), Encoding.UTF8));
            });

            // One method per element pair, however many mappings copy a list of it
            var elements = pairs.Where(static p => p.FallbackReason == null)
                .SelectMany(static (p, _) => p.Assignments.Where(a => a.Copy?.Kind == CopyKind.Elements).Select(a => a.Copy!))
                .Collect()
                .SelectMany(static (copies, _) => copies
                    .GroupBy(Emitter.ElementId, System.StringComparer.Ordinal)
                    .OrderBy(g => g.Key, System.StringComparer.Ordinal)
                    .Select(g => g.First()));

            context.RegisterSourceOutput(elements.Combine(enabled), static (output, input) =>
            {
                var (copy, className) = input;
                if (className != null)
                    output.AddSource(className + ".Element_" + Emitter.ElementId(copy) + ".g.cs",
                        SourceText.From(Emitter.Element(className, copy), Encoding.UTF8));
            });

            var registrations = pairs.Where(static p => p.FallbackReason == null)
                .Select(static (p, _) => p.Id)
                .Collect()
                .Select(static (ids, _) => new EquatableList<string>(ids.ToArray()));

            context.RegisterSourceOutput(registrations.Combine(enabled), static (output, input) =>
            {
                var (ids, className) = input;
                if (className != null && ids.Count > 0)
                    output.AddSource(className + ".Initializer.g.cs",
                        SourceText.From(Emitter.Initializer(className, ids), Encoding.UTF8));
            });

            context.RegisterSourceOutput(collected.Combine(enabled), static (output, input) =>
            {
                var (models, className) = input;
                if (className == null)
                    return;

                foreach (var pair in models.Where(m => m.FallbackReason != null).GroupBy(m => m.Key, System.StringComparer.Ordinal))
                {
                    var first = pair.OrderBy(m => m.Location?.Path, System.StringComparer.Ordinal)
                        .ThenBy(m => m.Location?.Span.Start).First();
                    output.ReportDiagnostic(Diagnostic.Create(RuntimePair, first.Location?.ToLocation(),
                        first.SourceName, first.DestinationName, first.FallbackReason));
                }
            });
        }

        // Implemented by the build for compilers that support interceptors
        partial void AddInterceptors(IncrementalGeneratorInitializationContext context, IncrementalValueProvider<string?> enabled);

        // Unique per assembly, so that InternalsVisibleTo cannot make two of them collide
        private static string ClassName(string assembly) => "Registrations_" + Hash.Of(assembly);
    }
}
