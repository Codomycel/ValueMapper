using System.Runtime.CompilerServices;
using System.Threading;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace ValueMapperUtility.Generator
{
    internal static class Discovery
    {
        // Analysis of a pair, shared by all its call sites in one compilation
        private static readonly ConditionalWeakTable<Compilation, System.Collections.Concurrent.ConcurrentDictionary<string, PairModel>>
            Analyzed = new ConditionalWeakTable<Compilation, System.Collections.Concurrent.ConcurrentDictionary<string, PairModel>>();

        // The methods that create destination objects. MapToExisting always runs on the runtime
        public static bool IsCandidate(string name)
            => name == "Map" || name == "TryMap" || name == "MapList" || name == "MapToArray" ||
               name == "MapToExistingList" || name == "PreWarmMapping" || name == "Create" || name == "CreateList";

        public static PairModel? Analyze(GeneratorSyntaxContext context, CancellationToken cancellation)
        {
            var info = context.SemanticModel.GetSymbolInfo(context.Node, cancellation);
            var symbol = info.Symbol ?? (info.CandidateSymbols.Length == 1 ? info.CandidateSymbols[0] : null);
            if (!(symbol is IMethodSymbol { TypeArguments: { Length: 2 } arguments } method) ||
                method.ContainingType?.ToDisplayString() != "ValueMapperUtility.ValueMapper")
                return null;

            // Open generic callers are left to the runtime; identical types need no mapping
            if (!(arguments[0] is INamedTypeSymbol source) || !(arguments[1] is INamedTypeSymbol destination) ||
                IsOpen(source) || IsOpen(destination) ||
                SymbolEqualityComparer.Default.Equals(source, destination))
                return null;

            var model = Model(source, destination, context.SemanticModel.Compilation, cancellation);

            // Only a diagnostic needs to know where the pair was used
            return model.FallbackReason == null ? model : model.At(new CallLocation(context.Node.GetLocation()));
        }

        public static PairModel Model(INamedTypeSymbol source, INamedTypeSymbol destination, Compilation compilation,
            CancellationToken cancellation)
        {
            var cache = Analyzed.GetValue(compilation, _ => new System.Collections.Concurrent.ConcurrentDictionary<string, PairModel>());
            var key = source.ToDisplayString(TypeNames.Format) + "|" + destination.ToDisplayString(TypeNames.Format);
            return cache.GetOrAdd(key, _ => Analysis.Of(source, destination, compilation, cancellation));
        }

        internal static bool IsOpen(ITypeSymbol type)
        {
            if (type.TypeKind == TypeKind.TypeParameter || type.TypeKind == TypeKind.Error)
                return true;
            if (type is IArrayTypeSymbol array)
                return IsOpen(array.ElementType);
            if (type is INamedTypeSymbol named)
            {
                for (var current = named; current != null; current = current.ContainingType)
                    foreach (var argument in current.TypeArguments)
                        if (IsOpen(argument))
                            return true;
            }
            return false;
        }
    }

    internal static class TypeNames
    {
        public static readonly SymbolDisplayFormat Format = SymbolDisplayFormat.FullyQualifiedFormat
            .WithMiscellaneousOptions(SymbolDisplayMiscellaneousOptions.EscapeKeywordIdentifiers |
                                      SymbolDisplayMiscellaneousOptions.UseSpecialTypes);
    }
}
