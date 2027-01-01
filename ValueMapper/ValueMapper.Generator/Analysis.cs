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
        // As the runtime's second tier
        private const int MaxProperties = 256;
        private const int MaxObjects = 16;

        private const int MaxConstructorNesting = 16;

        // What one pair has used so far
        private sealed class Graph
        {
            public readonly HashSet<string> Ancestors = new HashSet<string>();
            public int Objects;
            public int Properties;
            public bool CopiesCollections;
            public readonly HashSet<string> ElementTypes = new HashSet<string>(StringComparer.Ordinal);
            public bool SetsInitOnly;
        }

        // Members of a type, listed once however many pairs use it
        private static readonly System.Runtime.CompilerServices.ConditionalWeakTable<INamedTypeSymbol, List<IPropertySymbol>>
            Members = new System.Runtime.CompilerServices.ConditionalWeakTable<INamedTypeSymbol, List<IPropertySymbol>>();

        public static PairModel Of(INamedTypeSymbol source, INamedTypeSymbol destination, Compilation compilation,
            CancellationToken cancellation)
        {
            if (NeedsConstructor(destination))
                return Construction(source, destination, compilation, cancellation);

            var assignments = new List<Assignment>();
            var depth = 0;
            var reason = HasRequiredMembers(destination)
                ? "the destination has required members"
                : Analyze(source, destination, compilation, assignments, new Graph(), out depth, cancellation);
            return new PairModel(
                source.ToDisplayString(TypeNames.Format),
                destination.ToDisplayString(TypeNames.Format),
                new EquatableList<Assignment>(reason == null ? assignments.ToArray() : Array.Empty<Assignment>()),
                reason, null, reason != null || CanThrow(destination, 0, cancellation), reason == null ? AtLeastElementDepth(depth, assignments) : 0, source.IsReferenceType);
        }

        // Only Create accepts such a destination: Map's new() constraint rules it out
        private static bool NeedsConstructor(INamedTypeSymbol type)
            => type.TypeKind == TypeKind.Class && !type.IsAbstract &&
               !type.InstanceConstructors.Any(c => c.Parameters.Length == 0 && c.DeclaredAccessibility == Accessibility.Public);

        private static bool HasRequiredMembers(INamedTypeSymbol type)
        {
            for (var current = type; current != null && current.SpecialType == SpecialType.None; current = current.BaseType)
            {
                if (current.GetMembers().Any(m => m is IPropertySymbol { IsRequired: true } || m is IFieldSymbol { IsRequired: true }))
                    return true;
            }
            return false;
        }

        private static PairModel Construction(INamedTypeSymbol source, INamedTypeSymbol destination, Compilation compilation,
            CancellationToken cancellation)
        {
            var arguments = new List<Assignment>();
            var assignments = new List<Assignment>();
            var reason = Construct(source, destination, compilation, arguments, assignments, cancellation);
            return new PairModel(
                source.ToDisplayString(TypeNames.Format),
                destination.ToDisplayString(TypeNames.Format),
                new EquatableList<Assignment>(reason == null ? assignments.ToArray() : Array.Empty<Assignment>()),
                reason, null, true, 0, source.IsReferenceType,
                reason == null ? new EquatableList<Assignment>(arguments.ToArray()) : null);
        }

        // The narrow part of the runtime's constructor rules: one public constructor, every parameter
        // fed by a property of its own type, no attributes. Anything else is planned at run time
        private static string? Construct(INamedTypeSymbol source, INamedTypeSymbol destination, Compilation compilation,
            List<Assignment> arguments, List<Assignment> assignments, CancellationToken cancellation)
        {
            if (source.TypeKind != TypeKind.Class && source.TypeKind != TypeKind.Struct)
                return "the source is not a class or struct";
            if (IsEnumerable(source) || IsEnumerable(destination))
                return "a collection is mapped";
            if (!IsUsable(source, compilation) || !IsUsable(destination, compilation))
                return "a type cannot be named from generated code";
            var space = destination.ContainingNamespace.ToDisplayString();
            if (space == "System" || space.StartsWith("System.", StringComparison.Ordinal))
                return "framework types are not constructed";
            if (HasRequiredMembers(destination))
                return "the destination has required members";

            var constructors = destination.InstanceConstructors.Where(c => c.DeclaredAccessibility == Accessibility.Public).ToList();
            if (constructors.Count != 1 || IsRestricted(constructors[0]))
                return "the destination does not have exactly one usable public constructor";

            var sourceProperties = PublicProperties(source, cancellation).Where(p => p.GetMethod != null).ToList();
            var destinations = PublicProperties(destination, cancellation);
            if (sourceProperties.Concat(destinations).Any(p => Attribute(p, "ValueMapperMappingAttribute") != null ||
                                                              Attribute(p, "ValueMapperIgnoreAttribute") != null))
                return "mapping attributes are used with a constructor";
            if (sourceProperties.GroupBy(p => p.Name, StringComparer.OrdinalIgnoreCase).Any(g => g.Count() > 1) ||
                destinations.GroupBy(p => p.Name, StringComparer.OrdinalIgnoreCase).Any(g => g.Count() > 1))
                return "two properties of a type have the same name ignoring case";
            var sources = sourceProperties.ToDictionary(p => p.Name, StringComparer.OrdinalIgnoreCase);

            // The same type, and a plain copy: no conversion can then fail and leave a default behind
            bool Copies(IPropertySymbol from, ITypeSymbol to)
                => SymbolEqualityComparer.Default.Equals(from.Type, to) && TryConvert(from.Type, to, out var convert) &&
                   convert == null && compilation.IsSymbolAccessibleWithin(from.GetMethod!, compilation.Assembly, source) &&
                   !IsRestricted(from) && !IsRestricted(from.GetMethod!) && IsAuto(from, from.GetMethod!, cancellation);

            var covered = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var parameter in constructors[0].Parameters)
            {
                if (parameter.RefKind != RefKind.None || !sources.TryGetValue(parameter.Name, out var origin) ||
                    !Copies(origin, parameter.Type))
                    return $"the constructor parameter '{parameter.Name}' has no source of its own type";
                covered.Add(parameter.Name);
                arguments.Add(new Assignment(Escape(parameter.Name), Escape(origin.Name), null));
            }

            foreach (var target in destinations)
            {
                cancellation.ThrowIfCancellationRequested();
                if (target.SetMethod == null || covered.Contains(target.Name) || !sources.TryGetValue(target.Name, out var origin))
                    continue;

                var setter = target.SetMethod;
                if (!Copies(origin, target.Type) || !compilation.IsSymbolAccessibleWithin(setter, compilation.Assembly, destination) ||
                    IsRestricted(target) || IsRestricted(setter) || !IsAuto(target, setter, cancellation))
                    return $"'{target.Name}' cannot be copied as it is";
                assignments.Add(new Assignment(Escape(target.Name), Escape(origin.Name), null));
            }

            return arguments.Count + assignments.Count > MaxProperties ? "there are too many properties" : null;
        }

        // Elements count one level towards MaxMappingDepth
        private static int AtLeastElementDepth(int depth, List<Assignment> assignments)
            => assignments.Any(a => a.Copy?.Kind == CopyKind.Elements) ? Math.Max(depth, 1) : depth;

        // Whether constructing the type might run code that fails. Only implicit constructors over
        // initializers that store constants, empty framework collections and objects of the same
        // kind, all the way up, are known not to
        private static bool CanThrow(INamedTypeSymbol type, int nesting, CancellationToken cancellation)
        {
            if (nesting > MaxConstructorNesting)
                return true;

            for (var current = type; current != null && current.SpecialType != SpecialType.System_Object; current = current.BaseType)
            {
                if (current.DeclaringSyntaxReferences.Length == 0 || current.StaticConstructors.Length > 0 ||
                    current.InstanceConstructors.Any(c => c.Parameters.Length == 0 && !c.IsImplicitlyDeclared))
                    return true;

                foreach (var member in current.GetMembers())
                {
                    if (member.IsStatic || !(member is IPropertySymbol || member is IFieldSymbol))
                        continue;
                    foreach (var reference in member.DeclaringSyntaxReferences)
                    {
                        var value = reference.GetSyntax(cancellation) switch
                        {
                            PropertyDeclarationSyntax property => property.Initializer?.Value,
                            VariableDeclaratorSyntax variable => variable.Initializer?.Value,
                            _ => null
                        };
                        var declared = member is IPropertySymbol p ? p.Type : ((IFieldSymbol)member).Type;
                        if (value != null && !IsInert(value, declared, nesting, cancellation))
                            return true;
                    }
                }
            }
            return false;
        }

        private static bool IsInert(ExpressionSyntax value, ITypeSymbol declared, int nesting, CancellationToken cancellation)
        {
            switch (value)
            {
                case LiteralExpressionSyntax _:
                case PostfixUnaryExpressionSyntax { Operand: LiteralExpressionSyntax _ }:
                    return true;
                case MemberAccessExpressionSyntax access:
                    return access.ToString() == "string.Empty";
                case InvocationExpressionSyntax call:
                    return declared is IArrayTypeSymbol && call.ArgumentList.Arguments.Count == 0 &&
                           call.Expression.ToString().StartsWith("Array.Empty<", StringComparison.Ordinal);
                case ImplicitObjectCreationExpressionSyntax implicitly:
                    return implicitly.ArgumentList.Arguments.Count == 0 && implicitly.Initializer == null &&
                           IsInertType(declared, nesting, cancellation);
                case ObjectCreationExpressionSyntax creation:
                    var name = creation.Type is QualifiedNameSyntax qualified ? qualified.Right : creation.Type as SimpleNameSyntax;
                    return (creation.ArgumentList?.Arguments.Count ?? 0) == 0 && creation.Initializer == null &&
                           name?.Identifier.ValueText == declared.Name && IsInertType(declared, nesting, cancellation);
                default:
                    return false;
            }
        }

        private static bool IsInertType(ITypeSymbol type, int nesting, CancellationToken cancellation)
        {
            if (!(type is INamedTypeSymbol { TypeKind: TypeKind.Class, IsAbstract: false } named))
                return false;
            if (named.ContainingNamespace.ToDisplayString() == "System.Collections.Generic" &&
                named.Name is "List" or "Dictionary" or "HashSet")
                return true;
            return !CanThrow(named, nesting + 1, cancellation);
        }

        private static string? Analyze(INamedTypeSymbol source, INamedTypeSymbol destination, Compilation compilation,
            List<Assignment> assignments, Graph graph, out int depth, CancellationToken cancellation)
        {
            depth = 0;
            var pairName = source.ToDisplayString(TypeNames.Format) + "|" + destination.ToDisplayString(TypeNames.Format);
            if (++graph.Objects > MaxObjects)
                return "the nested objects are too many";
            if (!graph.Ancestors.Add(pairName))
                return "the types form a cycle";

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
                    return $"two source properties have the same name ignoring case as '{property.Name}'";
                sources.Add(property.Name, property);
            }

            var isRoot = graph.Objects == 1;
            var destinations = PublicProperties(destination, cancellation).ToList();
            var hidden = destinations.GroupBy(p => p.Name, StringComparer.Ordinal).FirstOrDefault(g => g.Count() > 1);
            if (hidden != null)
                return $"a destination property is hidden: '{hidden.Key}'";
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

                graph.SetsInitOnly |= setter.IsInitOnly;

                // Each copy has its own guard, which only the root object is written to hold
                if (isRoot && Copy(origin.Type, target.Type, compilation) is { } copy)
                {
                    if (++graph.Properties > MaxProperties)
                        return "there are too many properties";
                    graph.CopiesCollections = true;
                    assignments.Add(new Assignment(Escape(target.Name), Escape(origin.Name), null, copy: copy));
                    continue;
                }

                if (isRoot && Elements(origin.Type, target.Type, compilation, cancellation) is var (item, mappedItem))
                {
                    // Each element type once, so that shared instances only need to be found within
                    // one list, and none that could be the root object
                    if (!graph.ElementTypes.Add(mappedItem.ToDisplayString(TypeNames.Format)) ||
                        SymbolEqualityComparer.Default.Equals(mappedItem, destination))
                        return $"the elements of '{target.Name}' may be shared with another property";

                    var members = new List<Assignment>();
                    var reason = Analyze(item, mappedItem, compilation, members, new Graph(), out _, cancellation);
                    if (reason != null)
                        return $"in '{target.Name}', {reason}";
                    if (members.Any(m => m.Nested != null || m.Copy != null))
                        return $"the elements of '{target.Name}' hold objects or collections";
                    if (++graph.Properties > MaxProperties)
                        return "there are too many properties";

                    graph.CopiesCollections = true;
                    var itemName = item.ToDisplayString(TypeNames.Format);
                    var mappedName = mappedItem.ToDisplayString(TypeNames.Format);
                    assignments.Add(new Assignment(Escape(target.Name), Escape(origin.Name), null,
                        copy: new CollectionCopy(CopyKind.Elements, itemName + ", " + mappedName, itemName,
                            element: new NestedObject(mappedName, new EquatableList<Assignment>(members.ToArray())),
                            elementCanThrow: CanThrow(mappedItem, 0, cancellation))));
                    continue;
                }

                if (IsComplex(origin.Type, cancellation) && IsComplex(target.Type, cancellation))
                {
                    var from = (INamedTypeSymbol)origin.Type;
                    var to = (INamedTypeSymbol)target.Type;
                    // A constructor that might throw or map in turn needs the runtime's guards
                    if (CanThrow(to, 0, cancellation))
                        return $"the constructor of '{target.Name}' might run code that needs the runtime's guards";

                    var members = new List<Assignment>();
                    var reason = Analyze(from, to, compilation, members, graph, out var inner, cancellation);
                    if (reason != null)
                        return $"in '{target.Name}', {reason}";

                    depth = Math.Max(depth, inner + (SymbolEqualityComparer.Default.Equals(from, to) ? 0 : 1));
                    assignments.Add(new Assignment(Escape(target.Name), Escape(origin.Name), null, new NestedObject(
                        to.ToDisplayString(TypeNames.Format), new EquatableList<Assignment>(members.ToArray()))));
                    continue;
                }

                if (!TryConvert(origin.Type, target.Type, out var convert))
                    return $"'{target.Name}' needs a conversion or nested mapping that is not generated";
                if (++graph.Properties > MaxProperties)
                    return "there are too many properties";

                assignments.Add(new Assignment(Escape(target.Name), Escape(origin.Name), convert));
            }

            graph.Ancestors.Remove(pairName);
            // A guarded copy is assigned after construction, which init-only properties do not allow
            if (isRoot && graph.CopiesCollections && graph.SetsInitOnly)
                return "a collection is copied into an object with init-only properties";
            return null;
        }

        // The element types of List<A> to List<B> where both are objects the runtime deep-maps
        private static (INamedTypeSymbol, INamedTypeSymbol)? Elements(ITypeSymbol from, ITypeSymbol to,
            Compilation compilation, CancellationToken cancellation)
        {
            if (!IsFramework(from, "List", 1) || !IsFramework(to, "List", 1))
                return null;

            var source = ((INamedTypeSymbol)from).TypeArguments[0];
            var destination = ((INamedTypeSymbol)to).TypeArguments[0];
            return IsComplex(source, cancellation) && IsComplex(destination, cancellation) &&
                   !compilation.HasImplicitConversion(source, destination)
                ? ((INamedTypeSymbol)source, (INamedTypeSymbol)destination)
                : null;
        }

        // Arrays, lists and dictionaries of built-in values become new ones, as on the runtime.
        // Null for every other pair of types
        private static CollectionCopy? Copy(ITypeSymbol from, ITypeSymbol to, Compilation compilation)
        {
            var source = Element(from);
            var destination = Element(to);
            if (source != null && destination != null)
            {
                if (SymbolEqualityComparer.Default.Equals(source, destination))
                    return new CollectionCopy(to.TypeKind == TypeKind.Array ? CopyKind.Array : CopyKind.List,
                        destination.ToDisplayString(TypeNames.Format));

                return from.TypeKind != TypeKind.Array && to.TypeKind != TypeKind.Array &&
                       Widens(source.SpecialType, destination.SpecialType)
                    ? new CollectionCopy(CopyKind.WidenedList, destination.ToDisplayString(TypeNames.Format),
                        source.ToDisplayString(TypeNames.Format), "To" + destination.MetadataName,
                        compilation.GetTypeByMetadataName("System.Runtime.InteropServices.CollectionsMarshal")?
                            .GetMembers("SetCount").Length > 0)
                    : null;
            }

            return IsFramework(from, "Dictionary", 2) && SymbolEqualityComparer.Default.Equals(from, to) &&
                   ((INamedTypeSymbol)to).TypeArguments.All(IsBuiltIn)
                ? new CollectionCopy(CopyKind.Dictionary, string.Join(", ",
                    ((INamedTypeSymbol)to).TypeArguments.Select(a => a.ToDisplayString(TypeNames.Format))))
                : null;
        }

        // The element of an array or List<T> of built-in values
        private static ITypeSymbol? Element(ITypeSymbol type)
        {
            var element = type is IArrayTypeSymbol { Rank: 1 } array ? array.ElementType
                : IsFramework(type, "List", 1) ? ((INamedTypeSymbol)type).TypeArguments[0]
                : null;
            return element != null && IsBuiltIn(element) ? element : null;
        }

        private static bool IsFramework(ITypeSymbol type, string name, int arity)
            => type is INamedTypeSymbol named && named.Name == name && named.Arity == arity &&
               named.ContainingType == null && named.ContainingNamespace.ToDisplayString() == "System.Collections.Generic";

        private static bool IsBuiltIn(ITypeSymbol type)
        {
            if (type is INamedTypeSymbol { OriginalDefinition: { SpecialType: SpecialType.System_Nullable_T } } nullable)
                type = nullable.TypeArguments[0];
            if (type.TypeKind == TypeKind.Enum)
                return true;
            return type.SpecialType is >= SpecialType.System_Boolean and <= SpecialType.System_String
                       or SpecialType.System_DateTime ||
                   type.ToDisplayString() is "System.DateTimeOffset" or "System.TimeSpan" or "System.Guid" &&
                   type.ContainingAssembly?.Identity.Name is "System.Runtime" or "System.Private.CoreLib" or "netstandard" or "mscorlib";
        }

        // The runtime's test for a property that is deep-mapped
        private static bool IsComplex(ITypeSymbol type, CancellationToken cancellation)
            => type is INamedTypeSymbol { TypeKind: TypeKind.Class } named &&
               named.SpecialType == SpecialType.None && !IsEnumerable(named) &&
               named.InstanceConstructors.Any(c => c.Parameters.Length == 0 && c.DeclaredAccessibility == Accessibility.Public) &&
               PublicProperties(named, cancellation).Count > 0;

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

            // Text into a number, and numbers, enums, Guid and TimeSpan into text
            if (from.SpecialType == SpecialType.System_String && IsNumber(to.SpecialType))
            {
                convert = Conversion.Parse + to.ToDisplayString(TypeNames.Format);
                return true;
            }
            if (to.SpecialType == SpecialType.System_String)
            {
                if (IsNumber(from.SpecialType))
                    convert = Conversion.Number;
                else if (from is INamedTypeSymbol { TypeKind: TypeKind.Enum } named && !named.GetAttributes().Any(x => x.AttributeClass?.ToDisplayString() == "System.FlagsAttribute"))
                    convert = Conversion.Name + from.ToDisplayString(TypeNames.Format);
                else if (from.TypeKind == TypeKind.Enum || from.ToDisplayString() is "System.Guid" or "System.TimeSpan")
                    convert = Conversion.Text;
                return convert != null;
            }

            if (!Widens(from.SpecialType, to.SpecialType))
                return false;
            convert = Conversion.Widen + to.MetadataName;
            return true;
        }

        private static bool IsNumber(SpecialType type)
            => type is >= SpecialType.System_SByte and <= SpecialType.System_Double;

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
