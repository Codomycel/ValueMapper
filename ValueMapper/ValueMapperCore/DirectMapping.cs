using System;
using System.Collections.Generic;
using System.Linq;
using System.Linq.Expressions;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Threading;

namespace ValueMapperUtility
{
    // Second-tier mapping for hot type pairs: one Func shaped like handwritten code, with the
    // constructor inlined, no guard around copies that cannot throw and nested objects inlined.
    // It is compiled only after a pair has been used repeatedly, so first-call cost is unchanged.
    // Results and exceptions must match the BuildMap path. A pair is eligible only if no user code
    // other than destination constructors can run inside it (auto-properties, conversions between
    // built-in values, collections of those and lists of flat objects), because cycle tracking is not maintained here.
    internal sealed class DirectMapper<TSource, TDestination>
    {
        public readonly Func<TSource, TDestination> Map;
        public readonly bool HasNested;
        public readonly bool HasElements; // lists of objects: only as the root of an operation
        public readonly int Depth; // cross-type nesting levels counted by MaxMappingDepth
        public readonly int Version; // global cache version it was built for
        // No constructor, conversion or collection in it can throw or call code of the user's, so
        // nothing can tell which thread it ran on
        public bool RunsNoUserCode
        {
            get
            {
                if (_userCode == 0)
                    _userCode = InertConstructor.Is(typeof(TDestination)) ? -1 : 1;
                return _userCode < 0;
            }
        }

        // -1 none, 1 some, 0 not examined: a generated mapping looks only when a list asks, as it
        // costs too much for a first call
        private int _userCode;

        // The mapping as an expression, to inline into list loops; those are compiled on first use
        // Null for a generated mapping, whose loops call it instead. Held as object: naming the
        // type where it is read would load the expression library
        private readonly object? _body;
        private Func<TSource[], List<TDestination>, int>? _fillFromArray;
        private Func<TSource[], TDestination[], int>? _fillArray;
        private Action<List<TSource>, List<TDestination>, Func<TDestination>>? _appendFromList;

        // Unless the registration says otherwise, a generated mapping's copies cannot fail, so only
        // the root constructor can run user code
        public DirectMapper(Func<TSource, TDestination> map, bool hasNested, int depth, bool runsUserCode, int version,
            bool hasElements)
        {
            Map = map;
            HasElements = hasElements;
            HasNested = hasNested;
            Depth = depth;
            Version = version;
            if (runsUserCode)
                _userCode = 1;
        }

        public DirectMapper(Expression<Func<TSource, TDestination>> body, bool hasNested, bool hasElements, int depth, int version,
            bool runsNoUserCode)
        {
            _body = body;
            Map = body.Compile();
            HasNested = hasNested;
            HasElements = hasElements;
            Depth = depth;
            Version = version;
            _userCode = runsNoUserCode ? -1 : 1;
        }

        // For flat pairs of reference types. Maps the items into the list up to the first null one
        // and returns its index, or the length
        public Func<TSource[], List<TDestination>, int> FillFromArray
            => _fillFromArray ??= _body != null ? CompileFillFromArray() : FillList;

        // Like FillFromArray, into an array of the same length
        public Func<TSource[], TDestination[], int> FillArray
            => _fillArray ??= _body != null ? CompileFillArray() : FillElements;

        // For flat pairs of reference types. Appends every item; a null one gets mapNull's result
        public Action<List<TSource>, List<TDestination>, Func<TDestination>> AppendFromList
            => _appendFromList ??= _body != null
                ? CompileAppend()
                : Volatile.Read(ref GeneratedMapping<TSource, TDestination>.Append) ?? AppendElements;

        // Apart from the properties: compiling a method that names an expression loads the
        // expression library, which a generated mapping never needs
        [MethodImpl(MethodImplOptions.NoInlining)]
        private Func<TSource[], List<TDestination>, int> CompileFillFromArray() => ValueMapper.BuildArrayLoop((Expression<Func<TSource, TDestination>>)_body!);

        [MethodImpl(MethodImplOptions.NoInlining)]
        private Func<TSource[], TDestination[], int> CompileFillArray() => ValueMapper.BuildArrayToArrayLoop((Expression<Func<TSource, TDestination>>)_body!);

        [MethodImpl(MethodImplOptions.NoInlining)]
        private Action<List<TSource>, List<TDestination>, Func<TDestination>> CompileAppend() => ValueMapper.BuildListLoop((Expression<Func<TSource, TDestination>>)_body!);

        private int FillList(TSource[] source, List<TDestination> result)
        {
            var map = Map;
            int i = 0;
            for (; i < source.Length && source[i] != null; i++)
                result.Add(map(source[i]));
            return i;
        }

        private int FillElements(TSource[] source, TDestination[] result)
        {
            var map = Map;
            int i = 0;
            for (; i < source.Length && source[i] != null; i++)
                result[i] = map(source[i]);
            return i;
        }

        private void AppendElements(List<TSource> source, List<TDestination> result, Func<TDestination> mapNull)
        {
            var map = Map;
            foreach (var item in source)
                result.Add(item == null ? mapNull() : map(item));
        }
    }

    public static partial class ValueMapper
    {
        internal const int DirectCompileThreshold = 32;

        // Bounds on one compiled method; type graphs that fan out would otherwise grow exponentially
        private const int MaxDirectObjects = 16;
        private const int MaxDirectProperties = 256;

        private static readonly FieldInfo MappingDepthField =
            typeof(Nesting).GetField(nameof(Nesting.Depth))!;

        private sealed class DirectState
        {
            public readonly HashSet<(Type, Type)> Ancestors = new HashSet<(Type, Type)>();
            public readonly HashSet<Type> ElementTypes = new HashSet<Type>();
            public bool HasNested;
            // Something in the current subtree may run user code or throw: a constructor that is
            // not inert, a conversion that can fail, or a collection, whose subclass may define
            // its own enumeration
            public bool NeedsGuards;
            public bool InElement; // no lists of objects inside one, so compilation cannot recurse
            public int Objects;
            public int Properties;
        }

        // Nested objects are inlined without the cycle and depth bookkeeping, which is only
        // equivalent outside collection elements and within the depth limit.
        internal static bool CanRunInlined(int depth)
            => Nesting.Allows(depth);

        internal static bool IsRootOperation => Nesting.IsRootOperation;

        // Returns null when the pair is not eligible.
        internal static DirectMapper<TSource, TDestination>? BuildDirect<TSource, TDestination>(int version)
        {
            if (typeof(TDestination).IsValueType)
                return null;

            try
            {
                var source = Expression.Parameter(typeof(TSource), "s");
                var state = new DirectState();
                var body = BuildDirectObject(source, typeof(TDestination), state, out var depth);
                if (body == null)
                    return null;

                return new DirectMapper<TSource, TDestination>(
                    Expression.Lambda<Func<TSource, TDestination>>(body, source), state.HasNested, state.ElementTypes.Count > 0, depth, version,
                    !state.NeedsGuards && !state.HasNested);
            }
            catch (Exception ex) when (ex is not OutOfMemoryException)
            {
                // This is only an optimisation: the BuildMap path already works for the pair
                return null;
            }
        }

        // The loops write the mapping out in their body, so that there is no delegate call per item
        internal static Func<TSource[], List<TDestination>, int> BuildArrayLoop<TSource, TDestination>(
            Expression<Func<TSource, TDestination>> map)
        {
            var source = Expression.Parameter(typeof(TSource[]), "source");
            var result = Expression.Parameter(typeof(List<TDestination>), "result");
            var index = Expression.Variable(typeof(int), "i");
            var item = Expression.Variable(typeof(TSource), "item");
            var done = Expression.Label("done");

            var loop = Expression.Loop(
                Expression.Block(typeof(void),
                    Expression.IfThen(Expression.GreaterThanOrEqual(index, Expression.ArrayLength(source)),
                        Expression.Break(done)),
                    Expression.Assign(item, Expression.ArrayIndex(source, index)),
                    Expression.IfThen(Expression.ReferenceEqual(item, Expression.Constant(null, typeof(TSource))),
                        Expression.Break(done)),
                    Expression.Call(result, nameof(List<int>.Add), null, Expression.Invoke(map, item)),
                    Expression.PreIncrementAssign(index)),
                done);

            return Expression.Lambda<Func<TSource[], List<TDestination>, int>>(
                Expression.Block(typeof(int), new[] { index, item }, loop, index),
                source, result).Compile();
        }

        internal static Func<TSource[], TDestination[], int> BuildArrayToArrayLoop<TSource, TDestination>(
            Expression<Func<TSource, TDestination>> map)
        {
            var source = Expression.Parameter(typeof(TSource[]), "source");
            var result = Expression.Parameter(typeof(TDestination[]), "result");
            var index = Expression.Variable(typeof(int), "i");
            var item = Expression.Variable(typeof(TSource), "item");
            var done = Expression.Label("done");

            var loop = Expression.Loop(
                Expression.Block(typeof(void),
                    Expression.IfThen(Expression.GreaterThanOrEqual(index, Expression.ArrayLength(source)),
                        Expression.Break(done)),
                    Expression.Assign(item, Expression.ArrayIndex(source, index)),
                    Expression.IfThen(Expression.ReferenceEqual(item, Expression.Constant(null, typeof(TSource))),
                        Expression.Break(done)),
                    Expression.Assign(Expression.ArrayAccess(result, index), Expression.Invoke(map, item)),
                    Expression.PreIncrementAssign(index)),
                done);

            return Expression.Lambda<Func<TSource[], TDestination[], int>>(
                Expression.Block(typeof(int), new[] { index, item }, loop, index),
                source, result).Compile();
        }

        internal static Action<List<TSource>, List<TDestination>, Func<TDestination>> BuildListLoop<TSource, TDestination>(
            Expression<Func<TSource, TDestination>> map)
        {
            var source = Expression.Parameter(typeof(List<TSource>), "source");
            var result = Expression.Parameter(typeof(List<TDestination>), "result");
            var mapNull = Expression.Parameter(typeof(Func<TDestination>), "mapNull");
            var items = Expression.Variable(typeof(List<TSource>.Enumerator), "items");
            var item = Expression.Variable(typeof(TSource), "item");
            var done = Expression.Label("done");

            // The enumerator keeps the check for a list modified while it is being mapped
            var loop = Expression.Loop(
                Expression.IfThenElse(
                    Expression.Call(items, nameof(List<int>.Enumerator.MoveNext), null),
                    Expression.Block(typeof(void),
                        Expression.Assign(item, Expression.Property(items, nameof(List<int>.Enumerator.Current))),
                        Expression.Call(result, nameof(List<int>.Add), null,
                            Expression.Condition(
                                Expression.ReferenceEqual(item, Expression.Constant(null, typeof(TSource))),
                                Expression.Invoke(mapNull),
                                Expression.Invoke(map, item),
                                typeof(TDestination)))),
                    Expression.Break(done)),
                done);

            return Expression.Lambda<Action<List<TSource>, List<TDestination>, Func<TDestination>>>(
                Expression.Block(typeof(void), new[] { items, item },
                    Expression.Assign(items, Expression.Call(source, nameof(List<int>.GetEnumerator), null)),
                    loop),
                source, result, mapNull).Compile();
        }

        // An expression that constructs dstType from a non-null source, or null if not eligible
        private static Expression? BuildDirectObject(Expression source, Type dstType, DirectState state, out int depth)
        {
            depth = 0;
            var srcType = source.Type;
            if (dstType.IsAbstract || ++state.Objects > MaxDirectObjects ||
                !state.Ancestors.Add((srcType, dstType))) // already an ancestor: the types form a cycle
                return null;

            var srcProps = GetTypeProperties(srcType)
                              .Where(p => p.CanRead)
                              .ToDictionary(p => p.Name, p => p, StringComparer.OrdinalIgnoreCase);
            var alwaysIgnore = GetTypeIgnored(dstType);

            var destination = Expression.Variable(dstType, "d");
            var inert = InertConstructor.Is(dstType);
            state.NeedsGuards |= !inert;
            var statements = new List<Expression>
            {
                Expression.Assign(destination, inert ? Expression.New(dstType) : Construct(dstType))
            };

            foreach (var dst in GetTypeProperties(dstType))
            {
                if (alwaysIgnore.Contains(dst.Name) || !dst.CanWrite)
                    continue;

                var src = FindSourceProperty(srcProps, dst);
                if (src == null)
                    continue;

                var propSrc = src.PropertyType;
                var propDst = dst.PropertyType;

                var isAuto = IsAutoAccessor(src.GetGetMethod(true)) && IsAutoAccessor(dst.GetSetMethod(true));

                if (IsCollection(propSrc) && IsCollection(propDst))
                {
                    state.NeedsGuards = true;

                    if (!isAuto || ++state.Properties > MaxDirectProperties)
                        return null;

                    // Copies of built-in values are the same statement as on the BuildMap path
                    if (HoldsBuiltInValues(propSrc) && HoldsBuiltInValues(propDst))
                    {
                        var copy = BuildWideningListCopy(source, destination, src, dst)
                            ?? BuildAssignment(source, src, dst.PropertyType, Setter(destination, dst));
                        if (copy != null)
                            statements.Add(copy);
                        continue;
                    }

                    var elements = BuildDirectElements(Expression.Property(source, src), propDst, state);
                    if (elements == null)
                        return null;

                    // Elements count one level towards MaxMappingDepth
                    state.HasNested = true;
                    depth = Math.Max(depth, 1);
                    statements.Add(Guard(
                        Expression.Block(typeof(void), Expression.Call(destination, dst.GetSetMethod(true)!, elements)),
                        rethrowArgument: true));
                    continue;
                }

                if (IsComplexType(propSrc) && IsComplexType(propDst))
                {
                    if (!isAuto)
                        return null;

                    var nested = Expression.Variable(propSrc, "n");
                    var needed = state.NeedsGuards;
                    state.NeedsGuards = false;
                    var mapped = BuildDirectObject(nested, propDst, state, out var inner);
                    if (mapped == null)
                        return null;
                    var guarded = state.NeedsGuards;
                    state.NeedsGuards |= needed;

                    state.HasNested = true;
                    var counted = propSrc != propDst;
                    depth = Math.Max(depth, inner + (counted ? 1 : 0));

                    // Differing types count towards MaxMappingDepth, also for anything a nested
                    // constructor maps in turn. CanRunInlined checks the limit itself
                    if (counted && guarded)
                    {
                        var level = Expression.Field(null, MappingDepthField);
                        mapped = Expression.TryFinally(
                            Expression.Block(propDst, Expression.PreIncrementAssign(level), mapped),
                            Expression.PreDecrementAssign(level));
                    }

                    var value = Expression.Condition(
                        Expression.ReferenceEqual(nested, Expression.Constant(null, propSrc)),
                        Expression.Default(propDst),
                        guarded
                            ? Expression.TryCatch(mapped, Expression.Catch(typeof(Exception), Expression.Default(propDst)))
                            : mapped,
                        propDst);
                    statements.Add(Expression.Block(typeof(void), new[] { nested },
                        Expression.Assign(nested, Expression.Property(source, src)),
                        Expression.Call(destination, dst.GetSetMethod(true)!, value)));
                    continue;
                }

                // An unconverted auto-property copy cannot throw and needs no guard
                if (isAuto && propSrc == propDst &&
                    (propDst.IsValueType || propDst == StringType || propDst == ObjectType))
                {
                    if (++state.Properties > MaxDirectProperties)
                        return null;
                    statements.Add(Expression.Call(destination, dst.GetSetMethod(true)!, Expression.Property(source, src)));
                    continue;
                }

                // Conversions that cannot throw are written out, without converter call or guard
                var converted = isAuto ? InlineConversion(Expression.Property(source, src), propDst) : null;
                if (converted != null)
                {
                    if (++state.Properties > MaxDirectProperties)
                        return null;
                    statements.Add(Expression.Call(destination, dst.GetSetMethod(true)!, converted));
                    continue;
                }

                var assignment = BuildAssignment(source, src, dst.PropertyType, Setter(destination, dst));
                if (assignment == null)
                    continue;

                if (!isAuto || (propSrc != propDst && !(IsBuiltInValue(propSrc) && IsBuiltInValue(propDst))) ||
                    ++state.Properties > MaxDirectProperties)
                    return null;
                // Its own guard lets ArgumentException through, for the object's guard to catch
                state.NeedsGuards = true;
                statements.Add(assignment);
            }

            state.Ancestors.Remove((srcType, dstType));
            statements.Add(destination);
            return Expression.Block(dstType, new[] { destination }, statements);
        }

        // List<A> to List<B> where every A converts to B without loss: the loop is written out so
        // that there is no converter call per element. Null for every other pair.
        private static Expression? BuildWideningListCopy(
            Expression source, Expression destination, PropertyInfo src, PropertyInfo dst)
        {
            if (!IsList(src.PropertyType) || !IsList(dst.PropertyType))
                return null;

            var srcElem = src.PropertyType.GetGenericArguments()[0];
            var dstElem = dst.PropertyType.GetGenericArguments()[0];
            if (!Widenings.TryGetValue(srcElem, out var targets) || Array.IndexOf(targets, dstElem) < 0)
                return null;

            var list = Expression.Variable(src.PropertyType, "list");
            var result = Expression.Variable(dst.PropertyType, "result");
            var getEnumerator = src.PropertyType.GetMethod(nameof(List<int>.GetEnumerator))!;
            var items = Expression.Variable(getEnumerator.ReturnType, "items");
            var done = Expression.Label("done");
            var sized = dst.PropertyType.GetConstructor(new[] { typeof(int) })!;
            var convert = typeof(Convert).GetMethod("To" + dstElem.Name, new[] { srcElem })!;

            var loop = Expression.Block(typeof(void), new[] { items },
                Expression.Assign(result, Expression.New(sized, Expression.Property(list, nameof(List<int>.Count)))),
                Expression.Assign(items, Expression.Call(list, getEnumerator)),
                Expression.Loop(
                    Expression.IfThenElse(
                        Expression.Call(items, nameof(List<int>.Enumerator.MoveNext), null),
                        Expression.Call(result, dst.PropertyType.GetMethod(nameof(List<int>.Add))!,
                            Expression.Call(convert, Expression.Property(items, nameof(List<int>.Enumerator.Current)))),
                        Expression.Break(done)),
                    done));

            // A null source gives an empty list; a subclass may define its own enumeration
            var copy = Expression.IfThenElse(
                Expression.ReferenceEqual(list, Expression.Constant(null, src.PropertyType)),
                Expression.Assign(result, Expression.New(dst.PropertyType)),
                Expression.IfThenElse(
                    Expression.Equal(
                        Expression.Call(list, ObjectType.GetMethod(nameof(GetType))!),
                        Expression.Constant(src.PropertyType, typeof(Type))),
                    loop,
                    Expression.Assign(result, CallHelper(nameof(CopyListWithConvert), new[] { srcElem, dstElem },
                        Expression.Convert(list, typeof(IEnumerable<>).MakeGenericType(srcElem)),
                        ElementConverter(srcElem, dstElem)))));

            return Guard(Expression.Block(typeof(void), new[] { list, result },
                Expression.Assign(list, Expression.Property(source, src)),
                copy,
                Expression.Call(destination, dst.GetSetMethod(true)!, result)), rethrowArgument: true);
        }

        private static bool HoldsBuiltInValues(Type type)
        {
            if (type.IsArray)
                return type.GetArrayRank() == 1 && IsBuiltInValue(type.GetElementType()!);
            if (!type.IsGenericType)
                return false;

            var definition = type.GetGenericTypeDefinition();
            return (definition == typeof(List<>) || definition == typeof(Dictionary<,>)) &&
                   type.GetGenericArguments().All(IsBuiltInValue);
        }

        // List<A> to List<B> where B is a flat object; null if not eligible. Each element type may
        // appear once, so that shared instances only need to be found within one list.
        private static Expression? BuildDirectElements(Expression source, Type dstType, DirectState state)
        {
            if (state.InElement || !IsList(source.Type) || !IsList(dstType))
                return null;

            var srcElem = source.Type.GetGenericArguments()[0];
            var dstElem = dstType.GetGenericArguments()[0];
            if (srcElem == dstElem || srcElem.IsValueType || dstElem.IsValueType || dstElem.IsAssignableFrom(srcElem) ||
                !IsComplexType(srcElem) || !IsComplexType(dstElem) || !state.ElementTypes.Add(dstElem) ||
                // An element could be an ancestor object, which the first tier resolves to null
                state.Ancestors.Any(a => a.Item2 == dstElem))
                return null;

            var item = Expression.Parameter(srcElem, "e");
            var elementState = new DirectState { InElement = true };
            var body = BuildDirectObject(item, dstElem, elementState, out _);
            if (body == null || elementState.HasNested)
                return null;

            return BuildElementLoop(source, dstType, item, body);
        }

        private static readonly FieldInfo ElementDepthField =
            typeof(Nesting).GetField(nameof(Nesting.ElementDepth))!;

        private static bool IsList(Type type)
            => type.IsGenericType && type.GetGenericTypeDefinition() == typeof(List<>);

        // Up to this many elements, repeated instances are found by scanning the earlier ones
        private const int MaxScannedElements = 16;

        // The second-tier form of CopyListWithConvert with MapElement: null elements stay null and
        // a repeated source instance maps to the same destination. The loop is written out with the
        // element mapping in its body, so that there is no delegate call per element
        private static Expression BuildElementLoop(
            Expression source, Type dstType, ParameterExpression item, Expression body)
        {
            var srcType = source.Type;
            var srcElem = item.Type;
            var dstElem = body.Type;
            var seenType = typeof(Dictionary<,>).MakeGenericType(ObjectType, dstElem);

            var list = Expression.Variable(srcType, "list");
            var result = Expression.Variable(dstType, "result");
            var seen = Expression.Variable(seenType, "seen");
            var items = Expression.Variable(srcType.GetMethod(nameof(List<int>.GetEnumerator))!.ReturnType, "items");
            var mapped = Expression.Variable(dstElem, "mapped");
            var index = Expression.Variable(typeof(int), "index");
            var i = Expression.Variable(typeof(int), "i");
            var done = Expression.Label("done");
            var found = Expression.Label("found");

            var noElement = Expression.Constant(null, dstElem);
            var mappingDepth = Expression.Field(null, MappingDepthField);
            var elementDepth = Expression.Field(null, ElementDepthField);

            // Repeats are found by scanning the earlier items, and by dictionary in long lists
            var scan = Expression.Block(typeof(void), new[] { i },
                Expression.Assign(i, Expression.Constant(0)),
                Expression.Loop(
                    Expression.IfThenElse(
                        Expression.LessThan(i, index),
                        Expression.Block(typeof(void),
                            Expression.IfThen(
                                Expression.ReferenceEqual(Expression.Property(list, "Item", i), item),
                                Expression.Block(typeof(void),
                                    Expression.Assign(mapped, Expression.Property(result, "Item", i)),
                                    Expression.Break(found))),
                            Expression.PreIncrementAssign(i)),
                        Expression.Break(found)),
                    found));

            var convert = Expression.Block(typeof(void), new[] { index, mapped },
                Expression.Assign(mapped, noElement),
                Expression.Assign(index, Expression.Property(result, nameof(List<int>.Count))),
                Expression.IfThenElse(
                    Expression.LessThanOrEqual(index, Expression.Constant(MaxScannedElements)),
                    scan,
                    Expression.Assign(mapped, Expression.Call(typeof(ValueMapper), nameof(FindMappedElement),
                        new[] { srcElem, dstElem }, seen, list, result, item))),
                // The limit can change while elements are being constructed
                Expression.IfThen(
                    Expression.AndAlso(
                        Expression.ReferenceEqual(mapped, noElement),
                        Expression.LessThanOrEqual(mappingDepth, Expression.Property(null, typeof(ValueMapper), nameof(MaxMappingDepth)))),
                    Expression.Block(typeof(void),
                        Expression.Assign(mapped, body),
                        // May repeat after a depth-limited null
                        Expression.IfThen(
                            Expression.ReferenceNotEqual(seen, Expression.Constant(null, seenType)),
                            Expression.Assign(Expression.Property(seen, "Item", item), mapped)))),
                Expression.Call(result, nameof(List<int>.Add), null, mapped));

            var loop = Expression.Block(typeof(void), new[] { items },
                Expression.Assign(items, Expression.Call(list, nameof(List<int>.GetEnumerator), null)),
                Expression.Loop(
                    Expression.IfThenElse(
                        Expression.Call(items, nameof(List<int>.Enumerator.MoveNext), null),
                        Expression.Block(typeof(void), new[] { item },
                            Expression.Assign(item, Expression.Property(items, nameof(List<int>.Enumerator.Current))),
                            Expression.IfThenElse(
                                Expression.ReferenceEqual(item, Expression.Constant(null, srcElem)),
                                Expression.Call(result, nameof(List<int>.Add), null, noElement),
                                convert)),
                        Expression.Break(done)),
                    done));

            var tracked = Expression.Block(typeof(void), new[] { seen },
                Expression.Assign(result, Expression.New(dstType.GetConstructor(new[] { typeof(int) })!,
                    Expression.Property(list, nameof(List<int>.Count)))),
                Expression.PreIncrementAssign(mappingDepth),
                Expression.PreIncrementAssign(elementDepth),
                Expression.TryFinally(loop, Expression.Block(typeof(void),
                    Expression.PreDecrementAssign(elementDepth),
                    Expression.PreDecrementAssign(mappingDepth))));

            // A subclass may define its own enumeration: map it exactly as the first tier does
            var copy = Expression.IfThenElse(
                Expression.ReferenceEqual(list, Expression.Constant(null, srcType)),
                Expression.Assign(result, Expression.New(dstType)),
                Expression.IfThenElse(
                    Expression.Equal(
                        Expression.Call(list, ObjectType.GetMethod(nameof(GetType))!),
                        Expression.Constant(srcType, typeof(Type))),
                    tracked,
                    Expression.Assign(result, CallHelper(nameof(CopyTracked), new[] { srcElem, dstElem },
                        Expression.Convert(list, typeof(IEnumerable<>).MakeGenericType(srcElem))))));

            return Expression.Block(dstType, new[] { list, result },
                Expression.Assign(list, source),
                copy,
                result);
        }

        // The destination already made for an item that appeared earlier in a long list, or null
        private static TDst? FindMappedElement<TSrc, TDst>(
            ref Dictionary<object, TDst>? seen, List<TSrc> source, List<TDst> result, TSrc item)
            where TSrc : class
            where TDst : class
        {
            if (seen == null)
            {
                seen = new Dictionary<object, TDst>(source.Count, ReferenceEqualityComparer.Instance);
                for (var i = 0; i < result.Count; i++)
                {
                    if (source[i] != null)
                        seen[source[i]] = result[i];
                }
            }

            seen.TryGetValue(item, out var mapped);
            return mapped;
        }

        // CopyListWithConvert as a tracked root would run it
        private static List<TDst> CopyTracked<TSrc, TDst>(IEnumerable<TSrc> source) where TDst : new()
        {
            var path = Nesting.MappingPath ??= new List<(object? Source, Type Destination)>();
            path.Add((null, typeof(List<TDst>)));
            try
            {
                return CopyListWithConvert<TSrc, TDst>(source, MapElement<TSrc, TDst>);
            }
            finally
            {
                path.RemoveAt(path.Count - 1);
                if (path.Count == 0 && _mappedObjects != null)
                    ReleaseMappedObjects();
            }
        }

        // new T() inlined, reporting a failing constructor the way generic new() does
        private static Expression Construct(Type type)
        {
            var error = Expression.Parameter(typeof(Exception), "e");
            var wrap = WrapFailure;
            return Expression.TryCatch(
                Expression.New(type),
                Expression.Catch(error, Expression.Throw(Expression.New(wrap, error), type)));
        }

        // Lossless numeric conversions: the Convert method the cached converter would call cannot throw
        private static readonly Dictionary<Type, Type[]> Widenings = new Dictionary<Type, Type[]>
        {
            [typeof(byte)] = new[] { typeof(short), typeof(ushort), typeof(int), typeof(uint), typeof(long), typeof(ulong), typeof(float), typeof(double), typeof(decimal) },
            [typeof(sbyte)] = new[] { typeof(short), typeof(int), typeof(long), typeof(float), typeof(double), typeof(decimal) },
            [typeof(short)] = new[] { typeof(int), typeof(long), typeof(float), typeof(double), typeof(decimal) },
            [typeof(ushort)] = new[] { typeof(int), typeof(uint), typeof(long), typeof(ulong), typeof(float), typeof(double), typeof(decimal) },
            [typeof(int)] = new[] { typeof(long), typeof(float), typeof(double), typeof(decimal) },
            [typeof(uint)] = new[] { typeof(long), typeof(ulong), typeof(float), typeof(double), typeof(decimal) },
            [typeof(long)] = new[] { typeof(float), typeof(double), typeof(decimal) },
            [typeof(ulong)] = new[] { typeof(float), typeof(double), typeof(decimal) },
            [typeof(float)] = new[] { typeof(double) },
            [typeof(decimal)] = new[] { typeof(float), typeof(double) }
        };

        // Enum.GetName<TEnum>. Looked up as public: later runtimes have private overloads of the name
        private static readonly MethodInfo EnumGetName = typeof(Enum)
            .GetMethods(BindingFlags.Public | BindingFlags.Static)
            .Single(m => m.Name == nameof(Enum.GetName) && m.IsGenericMethodDefinition);

        // The same value the cached converter would produce, for conversions that cannot fail;
        // null for every other pair
        private static Expression? InlineConversion(Expression value, Type dstType)
        {
            var srcType = value.Type;
            if (srcType == dstType)
                return null;

            if (Nullable.GetUnderlyingType(dstType) == srcType)
                return Expression.Convert(value, dstType);

            // Parsing text into a number: what the cached converter does, without the call to it
            if (srcType == StringType && NumericTypes.Contains(dstType))
                return Expression.TryCatch(
                    Expression.Call(typeof(Convert).GetMethod("To" + dstType.Name, new[] { StringType })!, value),
                    Expression.Catch(typeof(Exception), Expression.Default(dstType)));

            if (dstType == StringType)
            {
                // A defined name needs no boxing of the value. Flags enums format differently
                if (srcType.IsEnum && !srcType.IsDefined(typeof(FlagsAttribute), false))
                    return Expression.Coalesce(
                        Expression.Call(EnumGetName.MakeGenericMethod(srcType), value),
                        Expression.Call(value, ObjectType.GetMethod(nameof(ToString))!));
                if (srcType.IsEnum || srcType == typeof(Guid) || srcType == typeof(TimeSpan))
                    return Expression.Call(value, srcType.GetMethod(nameof(ToString), Type.EmptyTypes)
                        ?? ObjectType.GetMethod(nameof(ToString))!);
                if (!Widenings.ContainsKey(srcType))
                    return null;
            }
            else if (!Widenings.TryGetValue(srcType, out var targets) || Array.IndexOf(targets, dstType) < 0)
            {
                return null;
            }

            var call = Expression.Call(typeof(Convert).GetMethod("To" + dstType.Name, new[] { srcType })!, value);

            // Formatting consults the current culture, which can be user code; the cached
            // converter yields null if it throws
            return dstType == StringType
                ? Expression.TryCatch(call, Expression.Catch(typeof(Exception), Expression.Default(StringType)))
                : (Expression)call;
        }

        // Types whose conversion runs framework code only
        private static bool IsBuiltInValue(Type type)
        {
            type = Nullable.GetUnderlyingType(type) ?? type;
            return type.IsPrimitive || type.IsEnum || type == StringType || type == typeof(decimal) ||
                   type == typeof(DateTime) || type == typeof(DateTimeOffset) ||
                   type == typeof(TimeSpan) || type == typeof(Guid);
        }

        private static bool IsAutoAccessor(MethodInfo? accessor)
            => accessor != null
               && (!accessor.IsVirtual || accessor.IsFinal)
               && accessor.IsDefined(typeof(CompilerGeneratedAttribute), false);
    }
}
