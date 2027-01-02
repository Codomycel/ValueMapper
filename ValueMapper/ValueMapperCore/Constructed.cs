using System;
using System.Collections.Generic;
using System.Linq;
using System.Linq.Expressions;
using System.Reflection;
using System.Threading;
using ValueMapperUtility.Attribute;

namespace ValueMapperUtility
{
    // Destinations built through their constructor (design/constructor-mapping.md). Property rules
    // are BuildAssignment's, so a constructor argument converts exactly as a property does.
    internal static class ConstructorMapper<TSource, TDestination>
    {
        private static volatile ConstructorPlan<TSource, TDestination>? _plan;

        public static ConstructorPlan<TSource, TDestination> Get()
        {
            var plan = _plan;
            var version = ValueMapper._globalCacheVersion;
            if (plan == null || plan.Version != version)
                _plan = plan = ValueMapper.PlanConstruction<TSource, TDestination>(version);
            return plan;
        }
    }

    internal sealed class ConstructorPlan<TSource, TDestination>
    {
        public ConstructorPlan(int version, Func<TSource, TDestination> create, MappingReport? report,
            Func<IEnumerable<TSource>, List<TDestination>>? createList = null, string? failure = null)
        {
            Report = report;
            Failure = failure;
            Version = version;
            Create = create;
            CreateList = createList;
        }

        public readonly int Version;
        public readonly MappingReport? Report; // null when the destination cannot be created
        public readonly string? Failure;
        public readonly Func<TSource, TDestination> Create;
        public readonly Func<IEnumerable<TSource>, List<TDestination>>? CreateList; // null: item by item
    }

    public static partial class ValueMapper
    {
        /// <summary>
        /// Creates a <typeparamref name="TDestination"/> from <paramref name="source"/>, through a constructor if the type has no public parameterless one.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create: a class, record or struct.</typeparam>
        /// <param name="source">Object to read from.</param>
        /// <returns>The new object. If both types are the same, <paramref name="source"/> itself.</returns>
        /// <remarks>
        /// With a public parameterless constructor this maps as <c>Map</c> does. Otherwise the public constructor with the most
        /// parameters matched by source properties is used; unmatched parameters need a default value. Properties without a
        /// matching parameter, including <c>init</c> properties, are then assigned.
        /// </remarks>
        /// <exception cref="ArgumentNullException"><paramref name="source"/> is <see langword="null"/>.</exception>
        /// <exception cref="InvalidOperationException">No constructor can be satisfied, two match equally well, or a required member has no source.</exception>
        public static TDestination Create<TSource, TDestination>(TSource source)
        {
            if (source == null) throw new ArgumentNullException(nameof(source));

            if (typeof(TSource) == typeof(TDestination))
                return (TDestination)(object)source;

            return ConstructorMapper<TSource, TDestination>.Get().Create(source);
        }

        /// <summary>
        /// Creates one <typeparamref name="TDestination"/> per item, as <see cref="Create{TSource, TDestination}(TSource)"/> does.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create.</typeparam>
        /// <param name="items">Items to read from.</param>
        /// <returns>A new list in the order of <paramref name="items"/>.</returns>
        /// <exception cref="ArgumentNullException"><paramref name="items"/> or one of its items is <see langword="null"/>.</exception>
        /// <exception cref="InvalidOperationException">The destination cannot be created; see <see cref="Create{TSource, TDestination}(TSource)"/>.</exception>
        public static List<TDestination> CreateList<TSource, TDestination>(IEnumerable<TSource> items)
        {
            if (items == null) throw new ArgumentNullException(nameof(items));

            if (typeof(TSource) == typeof(TDestination))
                return items.Cast<TDestination>().ToList();

            var plan = ConstructorMapper<TSource, TDestination>.Get();
            if (plan.CreateList != null)
                return plan.CreateList(items);

            var result = items is ICollection<TSource> collection
                ? new List<TDestination>(collection.Count)
                : new List<TDestination>();
            foreach (var item in items)
            {
                if (item == null)
                    throw new ArgumentNullException(nameof(items), $"Item at index {result.Count} is null.");
                result.Add(plan.Create(item));
            }
            return result;
        }

        /// <summary>
        /// Lists which public properties <see cref="Create{TSource, TDestination}(TSource)"/> fills, ignores or leaves as constructed.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create.</typeparam>
        /// <returns>The report. Unlike <c>GetMappingReport</c>, it includes get-only properties.</returns>
        /// <exception cref="InvalidOperationException">The destination cannot be created.</exception>
        public static MappingReport GetCreationReport<TSource, TDestination>()
        {
            var plan = ConstructorMapper<TSource, TDestination>.Get();
            return plan.Report ?? throw new InvalidOperationException(plan.Failure);
        }

        // Named in an expression rather than looked up, so that trimming keeps it
        // Built on first use: building it at type initialisation would load the expression library
        // for programs that only run generated mappings
        private static ConstructorInfo WrapFailure => _wrapFailure ??= ((NewExpression)((Expression<Func<Exception, TargetInvocationException>>)
            (e => new TargetInvocationException(e))).Body).Constructor!;
        private static ConstructorInfo? _wrapFailure;

        private static MappingReport CreationReport(PropertyInfo[] properties, HashSet<string> ignored, HashSet<string> fed)
        {
            var left = properties.Where(p => !ignored.Contains(p.Name)
                && p.GetCustomAttribute<ValueMapperIgnoreAttribute>(true) == null).ToList();
            return new MappingReport(
                left.Where(p => fed.Contains(p.Name)).Select(p => p.Name).ToList(),
                properties.Except(left).Select(p => p.Name).ToList(),
                left.Where(p => !fed.Contains(p.Name)).Select(p => p.Name).ToList());
        }

        // A constructor with what feeds each of its parameters
        private sealed class Candidate
        {
            public Candidate(ConstructorInfo constructor) => Constructor = constructor;

            public readonly ConstructorInfo Constructor;
            public readonly List<ParameterExpression> Arguments = new List<ParameterExpression>();
            public readonly List<Expression> Statements = new List<Expression>();
            public readonly HashSet<string> Fed = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            public readonly List<string> Missing = new List<string>();
            public int Matched;

            public override string ToString()
                => "(" + string.Join(", ", Constructor.GetParameters().Select(p => p.ParameterType.Name + " " + p.Name)) + ")";
        }

        internal static ConstructorPlan<TSource, TDestination> PlanConstruction<TSource, TDestination>(int version)
        {
            var type = typeof(TDestination);
            var system = type.Namespace == "System" || type.Namespace?.StartsWith("System.", StringComparison.Ordinal) == true;

            ConstructorPlan<TSource, TDestination> Fail(string reason)
            {
                var message = $"Cannot create {type.Name} from {typeof(TSource).Name}: {reason}";
                return new ConstructorPlan<TSource, TDestination>(version, _ => throw new InvalidOperationException(message),
                    null, failure: message);
            }

            if (type.IsAbstract || type.IsInterface)
                return Fail("it is abstract or an interface.");

            // Its one constructor takes "value", which would silently leave every result null
            if (Nullable.GetUnderlyingType(type) != null)
                return Fail("create the underlying type instead of a nullable one.");

            var parameterless = type.GetConstructor(Type.EmptyTypes);
            var requiredNames = RequiredMembers(type);

            // The same mapping as Map: nothing is left for a constructor to decide
            if (requiredNames.Count == 0 && (parameterless != null || (type.IsValueType && (system || type.GetConstructors().Length == 0))))
                return ThroughMap<TSource, TDestination>(version);

            if (system && !type.IsValueType)
                return Fail("framework types are not constructed.");

            CompilerServices.GeneratedMappings.RunDeferred();
            var generated = parameterless == null ? Volatile.Read(ref GeneratedMapping<TSource, TDestination>.Creation) : null;

            // Trimming removes parameter names, and native AOT whole constructors, from reflection.
            // Generated construction needs neither
            if (parameterless == null)
            {
                var constructors = type.GetConstructors();
                var unnamed = constructors.Any(c => c.GetParameters().Any(p => p.Name == null));
                if (unnamed || (constructors.Length == 0 && generated != null))
                {
                    var failed = Fail("its constructor details are not available, as after trimming.");
                    return generated == null
                        ? failed
                        : new ConstructorPlan<TSource, TDestination>(version, generated, null, failure: failed.Failure);
                }
            }

            var srcProps = GetTypeProperties(typeof(TSource))
                              .Where(p => p.CanRead)
                              .ToDictionary(p => p.Name, p => p, StringComparer.OrdinalIgnoreCase);
            var dstProps = GetTypeProperties(type);
            var ignored = GetTypeIgnored(type);
            var source = Expression.Parameter(typeof(TSource), "s");

            Candidate? chosen = null;
            if (parameterless != null)
            {
                chosen = new Candidate(parameterless);
            }
            else
            {
                var candidates = type.GetConstructors()
                    .Select(c => Match(c, source, srcProps, dstProps, ignored))
                    .ToList();
                var eligible = candidates.Where(c => c.Missing.Count == 0).ToList();

                if (eligible.Count > 0)
                {
                    var most = eligible.Max(c => c.Matched);
                    var best = eligible.Where(c => c.Matched == most).ToList();
                    if (best.Count > 1)
                        return Fail("these constructors match equally well: "
                            + string.Join(" and ", best.Select(c => c.ToString()).OrderBy(s => s, StringComparer.Ordinal)) + ".");
                    chosen = best[0];
                }
                else if (!type.IsValueType) // a struct can always start from its default value
                {
                    return Fail(candidates.Count == 0
                        ? "it has no public constructor."
                        : "no public constructor can be satisfied. " + string.Join("; ", candidates
                            .Select(c => $"{c}: no source for {string.Join(", ", c.Missing)}")
                            .OrderBy(s => s, StringComparer.Ordinal)) + ".");
                }
            }

            var result = Expression.Variable(type, "d");
            var statements = new List<Expression>();
            var variables = new List<ParameterExpression> { result };
            var fed = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

            if (chosen != null)
            {
                variables.AddRange(chosen.Arguments);
                statements.AddRange(chosen.Statements);
                fed.UnionWith(chosen.Fed);
            }

            // As with new TDestination(), a throwing constructor arrives wrapped
            var failure = Expression.Parameter(typeof(Exception), "e");
            Expression construct = chosen == null
                ? Expression.Default(type)
                : Expression.TryCatch(
                    Expression.New(chosen.Constructor, chosen.Arguments),
                    Expression.Catch(failure, Expression.Throw(
                        Expression.New(WrapFailure, failure),
                        type)));
            statements.Add(Expression.Assign(result, construct));

            var covered = new HashSet<string>(
                chosen?.Constructor.GetParameters().Select(p => p.Name!) ?? Enumerable.Empty<string>(),
                StringComparer.OrdinalIgnoreCase);

            foreach (var dst in dstProps)
            {
                if (ignored.Contains(dst.Name) || !dst.CanWrite || covered.Contains(dst.Name))
                    continue;

                var src = FindSourceProperty(srcProps, dst);
                if (src == null)
                    continue;

                var assignment = ConstructionAssignment(source, src, dst.PropertyType, Setter(result, dst));
                if (assignment == null)
                    continue;

                statements.Add(assignment);
                fed.Add(dst.Name);
            }

            if (chosen == null || !HasAttribute(chosen.Constructor, "System.Diagnostics.CodeAnalysis.SetsRequiredMembersAttribute"))
            {
                var unmet = requiredNames.Where(n => !fed.Contains(n)).OrderBy(n => n, StringComparer.Ordinal).ToList();
                if (unmet.Count > 0)
                    return Fail($"required member(s) {string.Join(", ", unmet)} have no source.");
            }

            statements.Add(result);
            var report = CreationReport(dstProps, ignored, fed);
            var create = generated
                ?? Expression.Lambda<Func<TSource, TDestination>>(Expression.Block(type, variables, statements), source).Compile();

            // As in BuildMap: flat mappings cannot take part in a cycle and are left untracked
            if (typeof(TSource).IsValueType || !srcProps.Values.Any(p => IsObject(p.PropertyType) || IsCollection(p.PropertyType)))
                return new ConstructorPlan<TSource, TDestination>(version, create, report);

            return new ConstructorPlan<TSource, TDestination>(version, src =>
            {
                var path = Nesting.MappingPath ??= new List<(object? Source, Type Destination)>();
                path.Add((src, typeof(TDestination)));
                try
                {
                    return create(src);
                }
                finally
                {
                    path.RemoveAt(path.Count - 1);
                    if (path.Count == 0 && _mappedObjects != null)
                        ReleaseMappedObjects();
                }
            }, report);
        }

        private static Candidate Match(ConstructorInfo constructor, Expression source,
            Dictionary<string, PropertyInfo> srcProps, PropertyInfo[] dstProps, HashSet<string> ignored)
        {
            var candidate = new Candidate(constructor);
            foreach (var parameter in constructor.GetParameters())
            {
                var name = parameter.Name!;
                var type = parameter.ParameterType;
                if (type.IsByRef || type.IsPointer)
                {
                    candidate.Missing.Add(name);
                    continue;
                }

                // The property of the same name carries the attributes
                var property = dstProps.FirstOrDefault(p => p.Name == name)
                    ?? dstProps.FirstOrDefault(p => p.Name.Equals(name, StringComparison.OrdinalIgnoreCase));
                PropertyInfo? src = null;
                if (property == null)
                    src = FindSourceProperty(srcProps, name);
                else if (!ignored.Contains(property.Name) && property.GetCustomAttribute<ValueMapperIgnoreAttribute>(true) == null)
                    src = FindSourceProperty(srcProps, property);

                var argument = Expression.Variable(type, name);
                var assignment = src == null
                    ? null
                    : ConstructionAssignment(source, src, type, value => Expression.Assign(argument, value));

                if (assignment == null && !parameter.HasDefaultValue)
                {
                    candidate.Missing.Add(name);
                    continue;
                }

                candidate.Arguments.Add(argument);
                candidate.Statements.Add(Expression.Assign(argument, DefaultOf(parameter)));
                if (assignment != null)
                {
                    candidate.Statements.Add(assignment);
                    candidate.Fed.Add(property?.Name ?? name);
                    candidate.Matched++;
                }
            }
            return candidate;
        }

        // A parameter's declared default, or the default of its type
        private static Expression DefaultOf(ParameterInfo parameter)
        {
            var type = parameter.ParameterType;
            var value = parameter.HasDefaultValue ? parameter.DefaultValue : null;
            if (value == null || value == Type.Missing)
                return Expression.Default(type);

            var underlying = Nullable.GetUnderlyingType(type) ?? type;
            if (underlying.IsEnum)
                value = Enum.ToObject(underlying, value);
            return Expression.Convert(Expression.Constant(value), type);
        }

        // BuildAssignment, plus nested objects and list elements that themselves need a constructor
        private static Expression? ConstructionAssignment(
            Expression source, PropertyInfo src, Type dstType, Func<Expression, Expression> store)
        {
            var srcType = src.PropertyType;
            var read = Expression.Property(source, src);
            Expression mapped;

            var element = ElementToFill(dstType);
            var sourceElement = element == null || !IsCollection(srcType) ? null : GetSourceElementType(srcType, element);
            if (sourceElement != null && sourceElement != element && NeedsConstructor(element!) && IsObject(sourceElement))
            {
                mapped = CallHelper(dstType.IsArray ? nameof(CreateArray) : nameof(CreateElements),
                    new[] { sourceElement, element! },
                    AsType(read, typeof(IEnumerable<>).MakeGenericType(sourceElement)));
            }
            else if (NeedsConstructor(dstType) && IsObject(srcType))
            {
                mapped = CallHelper(nameof(CreateNested), new[] { srcType, dstType }, read);
            }
            else
            {
                return BuildAssignment(source, src, dstType, store);
            }

            var safe = Expression.TryCatch(AsType(mapped, dstType),
                Expression.Catch(typeof(Exception), Expression.Default(dstType)));
            return Guard(Expression.Block(typeof(void), store(safe)), rethrowArgument: true);
        }

        // The element type of an array, or of a collection that a List<T> can be assigned to
        private static Type? ElementToFill(Type type)
        {
            if (type.IsArray)
                return type.GetArrayRank() == 1 ? type.GetElementType() : null;
            if (!type.IsGenericType || type.GetGenericArguments().Length != 1)
                return null;

            var element = type.GetGenericArguments()[0];
            return type.IsAssignableFrom(typeof(List<>).MakeGenericType(element)) ? element : null;
        }

        private static List<TDestination> CreateElements<TSource, TDestination>(IEnumerable<TSource> items)
        {
            if (items == null) return null!;
            var result = new List<TDestination>();
            foreach (var item in items)
                result.Add(CreateNested<TSource, TDestination>(item));
            return result;
        }

        private static TDestination[] CreateArray<TSource, TDestination>(IEnumerable<TSource> items)
            => CreateElements<TSource, TDestination>(items)?.ToArray()!;

        private static bool IsUserClass(Type type)
            => type.IsClass && type != ObjectType && type != StringType && !IsCollection(type)
               && type.Namespace != "System" && type.Namespace?.StartsWith("System.", StringComparison.Ordinal) != true;

        private static bool NeedsConstructor(Type type)
            => IsUserClass(type) && !type.IsAbstract && type.GetConstructor(Type.EmptyTypes) == null
               && type.GetConstructors().Length > 0;

        private static bool IsObject(Type type)
            => IsComplexType(type) || (IsUserClass(type) && GetTypeProperties(type).Length > 0);

        // A cycle through constructor arguments cannot be built: it gets null where it closes
        private static TDestination CreateNested<TSource, TDestination>(TSource source)
        {
            if (source == null) return default!;
            if (Nesting.MappingPath != null)
            {
                foreach (var entry in Nesting.MappingPath)
                {
                    if (ReferenceEquals(entry.Source, source) && entry.Destination == typeof(TDestination))
                        return default!;
                }
            }
            if (Nesting.Depth >= MaxMappingDepth) return default!;

            Nesting.Depth++;
            try
            {
                return ConstructorMapper<TSource, TDestination>.Get().Create(source);
            }
            finally
            {
                Nesting.Depth--;
            }
        }

        // FindSourceProperty for a parameter that no property is named after
        private static PropertyInfo? FindSourceProperty(Dictionary<string, PropertyInfo> srcProps, string name)
            => srcProps.TryGetValue(name, out var src)
                ? src
                : srcProps.Values.FirstOrDefault(sp =>
                    sp.GetCustomAttribute<ValueMapperMappingAttribute>(true)?.SourcePropertyName
                    .Equals(name, StringComparison.OrdinalIgnoreCase) == true);

        // Recognised by name: both attributes are newer than the oldest framework supported
        private static bool HasAttribute(MemberInfo member, string fullName)
            => member.CustomAttributes.Any(a => a.AttributeType.FullName == fullName);

        private static List<string> RequiredMembers(Type type)
            => type.GetMembers(BindingFlags.Public | BindingFlags.Instance)
                .Where(m => (m is PropertyInfo || m is FieldInfo)
                    && HasAttribute(m, "System.Runtime.CompilerServices.RequiredMemberAttribute"))
                .Select(m => m.Name)
                .ToList();

        private static ConstructorPlan<TSource, TDestination> ThroughMap<TSource, TDestination>(int version)
        {
            TDelegate Close<TDelegate>(string helper) where TDelegate : Delegate
                => (TDelegate)typeof(ValueMapper).GetMethod(helper, BindingFlags.NonPublic | BindingFlags.Static)!
                    .MakeGenericMethod(typeof(TSource), typeof(TDestination))
                    .CreateDelegate(typeof(TDelegate));

            // What Map writes: every writable property with a source
            var srcProps = GetTypeProperties(typeof(TSource))
                              .Where(p => p.CanRead)
                              .ToDictionary(p => p.Name, p => p, StringComparer.OrdinalIgnoreCase);
            var dstProps = GetTypeProperties(typeof(TDestination));
            var fed = new HashSet<string>(
                dstProps.Where(p => p.CanWrite && FindSourceProperty(srcProps, p) != null).Select(p => p.Name));

            return new ConstructorPlan<TSource, TDestination>(version,
                Close<Func<TSource, TDestination>>(nameof(MapParameterless)),
                CreationReport(dstProps, GetTypeIgnored(typeof(TDestination)), fed),
                Close<Func<IEnumerable<TSource>, List<TDestination>>>(nameof(MapListParameterless)));
        }

        private static TDestination MapParameterless<TSource, TDestination>(TSource source) where TDestination : new()
            => Map<TSource, TDestination>(source);

        private static List<TDestination> MapListParameterless<TSource, TDestination>(IEnumerable<TSource> items)
            where TDestination : new()
            => MapList<TSource, TDestination>(items);
    }
}
