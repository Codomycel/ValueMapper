using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace ValueMapperUtility.Generator
{
    // Decides whether a pair can be generated with the behaviour of design/mapping-semantics.md,
    // and lists its assignments. Anything not positively recognised is a reason to fall back.
    internal static class Analysis
    {
        private const int MaxProperties = 256; // as the runtime's second tier

        // Members of a type, listed once however many pairs use it
        private static readonly System.Runtime.CompilerServices.ConditionalWeakTable<INamedTypeSymbol, List<IPropertySymbol>>
            Members = new System.Runtime.CompilerServices.ConditionalWeakTable<INamedTypeSymbol, List<IPropertySymbol>>();

        public static PairModel Of(INamedTypeSymbol source, INamedTypeSymbol destination, Compilation compilation,
            CancellationToken cancellation)
        {
            var assignments = new List<Assignment>();
            var reason = Analyze(source, destination, compilation, assignments, cancellation);
            return new PairModel(
                source.ToDisplayString(TypeNames.Format),
                destination.ToDisplayString(TypeNames.Format),
                new EquatableList<Assignment>(reason == null ? assignments.ToArray() : Array.Empty<Assignment>()),
                reason, null, reason != null || CanThrow(destination, cancellation));
        }

        // Whether constructing the type might run code that fails. Only an implicit constructor over
        // constant initializers, all the way up, is known not to
        private static bool CanThrow(INamedTypeSymbol type, CancellationToken cancellation)
        {
            for (var current = type; current != null && current.SpecialType != SpecialType.System_Object; current = current.BaseType)
            {
                if (current.DeclaringSyntaxReferences.Length == 0 || current.StaticConstructors.Length > 0 ||
                    current.InstanceConstructors.Any(c => c.Parameters.Length == 0 && !c.IsImplicitlyDeclared))
                    return true;

                foreach (var reference in current.DeclaringSyntaxReferences)
                {
                    if (!(reference.GetSyntax(cancellation) is TypeDeclarationSyntax declaration))
                        return true;
                    foreach (var member in declaration.Members)
                    {
                        var values = member switch
                        {
                            PropertyDeclarationSyntax { Initializer: { } initializer } => new[] { initializer.Value },
                            BaseFieldDeclarationSyntax field => field.Declaration.Variables
                                .Where(v => v.Initializer != null).Select(v => v.Initializer!.Value).ToArray(),
                            _ => Array.Empty<ExpressionSyntax>()
                        };
                        if (values.Any(v => !(v is LiteralExpressionSyntax ||
                                              v is PostfixUnaryExpressionSyntax { Operand: LiteralExpressionSyntax })))
                            return true;
                    }
                }
            }
            return false;
        }

        private static string? Analyze(INamedTypeSymbol source, INamedTypeSymbol destination, Compilation compilation,
            List<Assignment> assignments, CancellationToken cancellation)
        {
            if (destination.TypeKind != TypeKind.Class || destination.IsAbstract)
                return "the destination is not a concrete class";
            if (source.TypeKind != TypeKind.Class && source.TypeKind != TypeKind.Struct)
                return "the source is not a class or struct";
            if (IsEnumerable(source) || IsEnumerable(destination))
                return "a collection is mapped";
            if (!IsUsable(source, compilation) || !IsUsable(destination, compilation))
                return "a type cannot be named from generated code";

            var constructor = destination.InstanceConstructors.FirstOrDefault(c => c.Parameters.Length == 0);
            if (constructor == null || !compilation.IsSymbolAccessibleWithin(constructor, compilation.Assembly) || IsRestricted(constructor))
                return "the destination constructor is not accessible";

            var sources = new Dictionary<string, IPropertySymbol>(StringComparer.OrdinalIgnoreCase);
            foreach (var property in PublicProperties(source, cancellation))
            {
                if (property.GetMethod == null)
                    continue;
                if (sources.ContainsKey(property.Name))
                    return "two source properties have the same name ignoring case";
                sources.Add(property.Name, property);
            }

            var destinations = PublicProperties(destination, cancellation).ToList();
            if (destinations.GroupBy(p => p.Name, StringComparer.Ordinal).Any(g => g.Count() > 1))
                return "a destination property is hidden";
            var ignored = new HashSet<string>(
                destinations.Where(p => Attribute(p, "ValueMapperIgnoreAttribute") != null).Select(p => p.Name),
                StringComparer.Ordinal);

            foreach (var target in destinations)
            {
                cancellation.ThrowIfCancellationRequested();
                if (ignored.Contains(target.Name) || target.SetMethod == null)
                    continue;

                var origin = FindSource(sources, target);
                if (origin == null)
                    continue;

                var getter = origin.GetMethod!;
                var setter = target.SetMethod;
                if (!compilation.IsSymbolAccessibleWithin(getter, compilation.Assembly, source))
                    return $"the getter of '{origin.Name}' is not accessible";
                if (!compilation.IsSymbolAccessibleWithin(setter, compilation.Assembly, destination))
                    return $"the setter of '{target.Name}' is not accessible";
                if (IsRestricted(origin) || IsRestricted(target) || IsRestricted(getter) || IsRestricted(setter))
                    return $"'{target.Name}' is obsolete or experimental";
                if (!IsAuto(origin, getter, cancellation) || !IsAuto(target, setter, cancellation))
                    return $"'{target.Name}' is not an auto-property on both sides";

                if (!TryConvert(origin.Type, target.Type, out var convert))
                    return $"'{target.Name}' needs a conversion or nested mapping that is not generated";
                if (assignments.Count == MaxProperties)
                    return "there are too many properties";

                assignments.Add(new Assignment(Escape(target.Name), Escape(origin.Name), convert));
            }

            return null;
        }

        // As reflection lists them: declared first, then inherited class members that are not
        // hidden by one of the same type. Interface members come from the interface itself only.
        private static List<IPropertySymbol> PublicProperties(INamedTypeSymbol type, CancellationToken cancellation)
            => Members.GetValue(type, t => ListProperties(t, cancellation));

        private static List<IPropertySymbol> ListProperties(INamedTypeSymbol type, CancellationToken cancellation)
        {
            var seen = new List<IPropertySymbol>();
            for (var current = type; current != null && current.SpecialType == SpecialType.None; current = current.BaseType)
            {
                cancellation.ThrowIfCancellationRequested();
                foreach (var property in current.GetMembers().OfType<IPropertySymbol>())
                {
                    if (property.IsStatic || property.IsIndexer || property.DeclaredAccessibility != Accessibility.Public ||
                        seen.Any(p => p.Name == property.Name && SymbolEqualityComparer.Default.Equals(p.Type, property.Type)))
                        continue;
                    seen.Add(property);
                }
            }
            return seen;
        }

        private static IPropertySymbol? FindSource(Dictionary<string, IPropertySymbol> sources, IPropertySymbol target)
        {
            var attribute = Attribute(target, "ValueMapperMappingAttribute");
            if (attribute != null)
                return Name(attribute) is { } named && sources.TryGetValue(named, out var renamed) ? renamed : null;

            if (sources.TryGetValue(target.Name, out var same))
                return same;

            return sources.Values.FirstOrDefault(p => Attribute(p, "ValueMapperMappingAttribute") is { } a &&
                                                      string.Equals(Name(a), target.Name, StringComparison.OrdinalIgnoreCase));
        }

        private static string? Name(AttributeData attribute)
            => attribute.ConstructorArguments.Length == 1 ? attribute.ConstructorArguments[0].Value as string : null;

        // Attributes of overridden properties count, as with reflection's inherit: true
        private static AttributeData? Attribute(IPropertySymbol property, string name)
        {
            for (IPropertySymbol? current = property; current != null; current = current.OverriddenProperty)
            {
                var found = current.GetAttributes().FirstOrDefault(a =>
                    a.AttributeClass?.Name == name &&
                    a.AttributeClass.ContainingNamespace.ToDisplayString() == "ValueMapperUtility.Attribute");
                if (found != null)
                    return found;
            }
            return null;
        }

        // Mirrors IsAutoAccessor: compiler-generated and not overridable. Anything else is user code
        private static bool IsAuto(IPropertySymbol property, IMethodSymbol accessor, CancellationToken cancellation)
        {
            if (property.IsAbstract || property.IsOverride && !property.IsSealed || property.IsVirtual ||
                property.ContainingType.TypeKind == TypeKind.Interface)
                return false;

            if (property.DeclaringSyntaxReferences.Length == 0)
                return accessor.GetAttributes().Any(a => a.AttributeClass?.Name == "CompilerGeneratedAttribute");

            var syntax = property.DeclaringSyntaxReferences[0].GetSyntax(cancellation);
            if (syntax is ParameterSyntax)
                return true; // positional record property
            return syntax is PropertyDeclarationSyntax { AccessorList: { } list } &&
                   list.Accessors.All(a => a.Body == null && a.ExpressionBody == null) &&
                   !property.IsExtern;
        }

        private static bool TryConvert(ITypeSymbol from, ITypeSymbol to, out string? convert)
        {
            convert = null;
            if (IsEnumerable(from) && from.SpecialType != SpecialType.System_String ||
                IsEnumerable(to) && to.SpecialType != SpecialType.System_String)
                return false;

            // T to T? wraps; identical values, strings and objects are copied
            if (to is INamedTypeSymbol { OriginalDefinition: { SpecialType: SpecialType.System_Nullable_T } } nullable &&
                SymbolEqualityComparer.Default.Equals(nullable.TypeArguments[0], from))
                return true;
            if (SymbolEqualityComparer.Default.Equals(from, to))
                return to.IsValueType || to.SpecialType == SpecialType.System_String ||
                       to.SpecialType == SpecialType.System_Object;

            if (!Widens(from.SpecialType, to.SpecialType))
                return false;
            convert = "To" + to.MetadataName;
            return true;
        }

        // The runtime's lossless widening table
        private static bool Widens(SpecialType from, SpecialType to)
        {
            const SpecialType i1 = SpecialType.System_SByte, u1 = SpecialType.System_Byte,
                i2 = SpecialType.System_Int16, u2 = SpecialType.System_UInt16,
                i4 = SpecialType.System_Int32, u4 = SpecialType.System_UInt32,
                i8 = SpecialType.System_Int64, u8 = SpecialType.System_UInt64,
                r4 = SpecialType.System_Single, r8 = SpecialType.System_Double, m = SpecialType.System_Decimal;

            return from switch
            {
                u1 => to is i2 or u2 or i4 or u4 or i8 or u8 or r4 or r8 or m,
                i1 => to is i2 or i4 or i8 or r4 or r8 or m,
                i2 => to is i4 or i8 or r4 or r8 or m,
                u2 => to is i4 or u4 or i8 or u8 or r4 or r8 or m,
                i4 => to is i8 or r4 or r8 or m,
                u4 => to is i8 or u8 or r4 or r8 or m,
                i8 or u8 => to is r4 or r8 or m,
                r4 => to is r8,
                m => to is r4 or r8,
                _ => false
            };
        }

        private static bool IsEnumerable(ITypeSymbol type)
            => type.TypeKind == TypeKind.Array ||
               type.AllInterfaces.Any(i => i.SpecialType == SpecialType.System_Collections_IEnumerable) ||
               type.SpecialType == SpecialType.System_Collections_IEnumerable;

        // Accessible from the assembly, not file-local, and nothing that makes naming it a diagnostic
        private static bool IsUsable(ITypeSymbol type, Compilation compilation)
        {
            if (type is IArrayTypeSymbol array)
                return IsUsable(array.ElementType, compilation);
            if (!(type is INamedTypeSymbol named))
                return type.TypeKind == TypeKind.Dynamic;
            if (named.IsFileLocal || IsRestricted(named) || named.IsRefLikeType || named.IsAnonymousType ||
                !compilation.IsSymbolAccessibleWithin(named, compilation.Assembly))
                return false;
            return (named.ContainingType == null || IsUsable(named.ContainingType, compilation)) &&
                   named.TypeArguments.All(a => IsUsable(a, compilation));
        }

        private static bool IsRestricted(ISymbol symbol)
            => symbol.GetAttributes().Any(a => a.AttributeClass?.Name is "ObsoleteAttribute" or "ExperimentalAttribute" or
                                                                         "RequiresPreviewFeaturesAttribute");

        private static string Escape(string name)
            => SyntaxFacts.GetKeywordKind(name) != SyntaxKind.None ? "@" + name : name;
    }
}
