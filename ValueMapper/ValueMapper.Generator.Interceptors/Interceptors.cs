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
    // Replaces a Map call for a generated pair with a direct call, so that neither the runtime's
    // caches nor a delegate is involved. Every other API is served by registration.
    public sealed partial class ValueMapperGenerator
    {
        partial void AddInterceptors(IncrementalGeneratorInitializationContext context, IncrementalValueProvider<string?> enabled)
        {
            // The compiler rejects interceptors in a namespace the build has not listed
            var className = context.CompilationProvider
                .Select(static (compilation, _) => Interceptors.Allowed(compilation))
                .Combine(enabled)
                .Select(static (input, _) => input.Left ? input.Right : null);

            var calls = context.SyntaxProvider
                .CreateSyntaxProvider(
                    static (node, _) => Interceptors.IsCandidate(node),
                    static (syntax, cancellation) => Interceptors.Analyze(syntax, cancellation))
                .Where(static call => call != null)
                .Select(static (call, _) => call!);

            var pairs = calls.Collect()
                .SelectMany(static (all, _) => all
                    .GroupBy(c => c.Pair.Key, System.StringComparer.Ordinal)
                    .OrderBy(g => g.Key, System.StringComparer.Ordinal)
                    .Select(g => new InterceptedPair(g.First().Pair,
                        new EquatableList<string>(g.Select(c => c.Location).OrderBy(l => l, System.StringComparer.Ordinal).ToArray()))));

            context.RegisterSourceOutput(pairs.Combine(className), static (output, input) =>
            {
                var (pair, name) = input;
                if (name != null)
                    output.AddSource(name + "." + pair.Pair.Id + ".Interceptor.g.cs",
                        SourceText.From(Interceptors.Emit(name, pair), Encoding.UTF8));
            });
        }
    }

    internal sealed class InterceptedCall : System.IEquatable<InterceptedCall>
    {
        public InterceptedCall(PairModel pair, string location)
        {
            Pair = pair;
            Location = location;
        }

        public PairModel Pair { get; }
        public string Location { get; } // the attribute naming the call

        public bool Equals(InterceptedCall? other) => other != null && other.Location == Location && other.Pair.Equals(Pair);

        public override bool Equals(object? obj) => Equals(obj as InterceptedCall);

        public override int GetHashCode() => Location.GetHashCode();
    }

    internal sealed class InterceptedPair : System.IEquatable<InterceptedPair>
    {
        public InterceptedPair(PairModel pair, EquatableList<string> locations)
        {
            Pair = pair;
            Locations = locations;
        }

        public PairModel Pair { get; }
        public EquatableList<string> Locations { get; }

        public bool Equals(InterceptedPair? other) => other != null && other.Pair.Equals(Pair) && other.Locations.Equals(Locations);

        public override bool Equals(object? obj) => Equals(obj as InterceptedPair);

        public override int GetHashCode() => Pair.GetHashCode();
    }

    internal static class Interceptors
    {
        public static bool Allowed(Compilation compilation)
        {
            if (!(compilation is CSharpCompilation csharp) || csharp.LanguageVersion < LanguageVersion.CSharp11)
                return false;
            var features = compilation.SyntaxTrees.FirstOrDefault()?.Options.Features;
            if (features == null)
                return false;

            foreach (var key in new[] { "InterceptorsNamespaces", "InterceptorsPreviewNamespaces" })
            {
                if (features.TryGetValue(key, out var list) &&
                    list.Split(';').Any(n => n.Trim() is "ValueMapperUtility" or "ValueMapperUtility.Generated"))
                    return true;
            }
            return false;
        }

        public static bool IsCandidate(SyntaxNode node)
            => node is InvocationExpressionSyntax invocation &&
               (invocation.Expression is MemberAccessExpressionSyntax access ? access.Name : invocation.Expression as SimpleNameSyntax)
                   is GenericNameSyntax { Identifier: { ValueText: "Map" }, TypeArgumentList: { Arguments: { Count: 2 } } };

        public static InterceptedCall? Analyze(GeneratorSyntaxContext context, CancellationToken cancellation)
        {
            var invocation = (InvocationExpressionSyntax)context.Node;
            var model = context.SemanticModel;

            // Only the overload taking an optional ignored set
            if (!(model.GetSymbolInfo(invocation, cancellation).Symbol is IMethodSymbol { TypeArguments: { Length: 2 }, Parameters: { Length: 2 } } method) ||
                method.ContainingType?.ToDisplayString() != "ValueMapperUtility.ValueMapper" ||
                method.Parameters[1].Type.Name != "ISet")
                return null;

            if (!(method.TypeArguments[0] is INamedTypeSymbol source) || !(method.TypeArguments[1] is INamedTypeSymbol destination) ||
                Discovery.IsOpen(source) || Discovery.IsOpen(destination) ||
                SymbolEqualityComparer.Default.Equals(source, destination) ||
                IsInExpressionTree(invocation, model, cancellation))
                return null;

            var pair = Discovery.Model(source, destination, model.Compilation, cancellation);
            if (pair.FallbackReason != null)
                return null;

            var location = model.GetInterceptableLocation(invocation, cancellation);
            return location == null ? null : new InterceptedCall(pair, location.GetInterceptsLocationAttributeSyntax());
        }

        // An expression tree records the method called, which interception would change
        private static bool IsInExpressionTree(SyntaxNode node, SemanticModel model, CancellationToken cancellation)
            => node.Ancestors().Any(a =>
                a is QueryExpressionSyntax ||
                a is LambdaExpressionSyntax lambda &&
                model.GetTypeInfo(lambda, cancellation).ConvertedType is { Name: "Expression" } type &&
                type.ContainingNamespace.ToDisplayString() == "System.Linq.Expressions");

        public static string Emit(string className, InterceptedPair intercepted)
        {
            var pair = intercepted.Pair;
            var code = new StringBuilder("// <auto-generated/>\n#nullable disable\n\n")
                .Append("namespace System.Runtime.CompilerServices\n{\n")
                .Append("    [global::System.AttributeUsage(global::System.AttributeTargets.Method, AllowMultiple = true)]\n")
                .Append("    file sealed class InterceptsLocationAttribute : global::System.Attribute\n    {\n")
                .Append("        public InterceptsLocationAttribute(int version, string data) { }\n    }\n}\n\n")
                .Append("namespace ValueMapperUtility.Generated\n{\n")
                .Append("    internal static partial class ").Append(className).Append("\n    {\n");

            foreach (var location in intercepted.Locations)
                code.Append("        ").Append(location).Append('\n');

            code.Append("        [global::System.Runtime.CompilerServices.MethodImpl(global::System.Runtime.CompilerServices.MethodImplOptions.AggressiveInlining)]\n")
                .Append("        internal static ").Append(pair.DestinationName).Append(" Map_").Append(pair.Id).Append('(')
                .Append(pair.SourceName).Append(" source, global::System.Collections.Generic.ISet<string> ignoredProperties = null)\n        {\n")
                .Append("            if (ignoredProperties != null");
            if (pair.HasNested || pair.HasElements)
                code.Append(" || !global::ValueMapperUtility.CompilerServices.GeneratedMappings.")
                    .Append(pair.HasElements ? "CanMapElements(" : "CanInline(").Append(pair.Depth).Append(')');
            code.Append(")\n")
                .Append("                return Fallback_").Append(pair.Id).Append("(source, ignoredProperties);\n")
                .Append("            if ((object)source == null)\n")
                .Append("                throw new global::System.ArgumentNullException(\"source\");\n");
            Emitter.Body(code, pair, "            ");
            code.Append("        }\n\n");
            // Apart, so that compiling the interceptor for a first call does not resolve the
            // library's generic method, which costs more than the rest of that call
            code.Append("        [global::System.Runtime.CompilerServices.MethodImpl(global::System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]\n")
                .Append("        private static ").Append(pair.DestinationName).Append(" Fallback_").Append(pair.Id).Append('(')
                .Append(pair.SourceName).Append(" source, global::System.Collections.Generic.ISet<string> ignoredProperties)\n")
                .Append("            => global::ValueMapperUtility.ValueMapper.Map<").Append(pair.SourceName).Append(", ")
                .Append(pair.DestinationName).Append(">(source, ignoredProperties);\n    }\n}\n");
            return code.ToString();
        }
    }
}
