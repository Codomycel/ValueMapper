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
    // other than destination constructors can run inside it (auto-properties and conversions
    // between built-in values), because cycle tracking is not maintained here.
    internal sealed class DirectMapper<TSource, TDestination>
    {
        public readonly Func<TSource, TDestination> Map;
        public readonly bool HasNested;
        public readonly int Depth; // cross-type nesting levels counted by MaxMappingDepth
        public readonly int Version; // global cache version it was built for

        public DirectMapper(Func<TSource, TDestination> map, bool hasNested, int depth, int version)
        {
            Map = map;
            HasNested = hasNested;
            Depth = depth;
            Version = version;
        }
    }

    public static partial class ValueMapper
    {
        internal const int DirectCompileThreshold = 32;

        // Bounds on one compiled method; type graphs that fan out would otherwise grow exponentially
        private const int MaxDirectObjects = 16;
        private const int MaxDirectProperties = 256;

        private static readonly FieldInfo MappingDepthField =
            typeof(ValueMapper).GetField(nameof(_mappingDepth), BindingFlags.NonPublic | BindingFlags.Static)!;

        private sealed class DirectState
        {
            public readonly HashSet<(Type, Type)> Ancestors = new HashSet<(Type, Type)>();
            public bool HasNested;
            public int Objects;
            public int Properties;
        }

        // Nested objects are inlined without the cycle and depth bookkeeping, which is only
        // equivalent outside collection elements and within the depth limit.
        internal static bool CanRunInlined(int depth)
            => _elementDepth == 0 && _mappingDepth + depth <= MaxMappingDepth;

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

                var map = Expression.Lambda<Func<TSource, TDestination>>(body, source).Compile();
                return new DirectMapper<TSource, TDestination>(map, state.HasNested, depth, version);
            }
            catch (Exception ex) when (ex is not OutOfMemoryException)
            {
                // This is only an optimisation: the BuildMap path already works for the pair
                return null;
            }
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
            var statements = new List<Expression> { Expression.Assign(destination, Construct(dstType)) };

            foreach (var dst in GetTypeProperties(dstType))
            {
                if (alwaysIgnore.Contains(dst.Name) || !dst.CanWrite)
                    continue;

                var src = FindSourceProperty(srcProps, dst);
                if (src == null)
                    continue;

                var propSrc = src.PropertyType;
                var propDst = dst.PropertyType;

                // Collections keep their element cycle tracking on the BuildMap path
                if (IsCollection(propSrc) && IsCollection(propDst))
                    return null;

                var isAuto = IsAutoAccessor(src.GetGetMethod(true)) && IsAutoAccessor(dst.GetSetMethod(true));

                if (IsComplexType(propSrc) && IsComplexType(propDst))
                {
                    if (!isAuto)
                        return null;

                    var nested = Expression.Variable(propSrc, "n");
                    var mapped = BuildDirectObject(nested, propDst, state, out var inner);
                    if (mapped == null)
                        return null;

                    state.HasNested = true;
                    var counted = propSrc != propDst;
                    depth = Math.Max(depth, inner + (counted ? 1 : 0));

                    // Differing types count towards MaxMappingDepth, also for anything a nested
                    // constructor maps in turn
                    if (counted)
                    {
                        var level = Expression.Field(null, MappingDepthField);
                        mapped = Expression.TryFinally(
                            Expression.Block(propDst, Expression.PreIncrementAssign(level), mapped),
                            Expression.PreDecrementAssign(level));
                    }

                    var value = Expression.Condition(
                        Expression.ReferenceEqual(nested, Expression.Constant(null, propSrc)),
                        Expression.Default(propDst),
                        Expression.TryCatch(mapped, Expression.Catch(typeof(Exception), Expression.Default(propDst))),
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

                var assignment = BuildAssignment(source, destination, src, dst);
                if (assignment == null)
                    continue;

                if (!isAuto || (propSrc != propDst && !(IsBuiltInValue(propSrc) && IsBuiltInValue(propDst))) ||
                    ++state.Properties > MaxDirectProperties)
                    return null;
                statements.Add(assignment);
            }

            state.Ancestors.Remove((srcType, dstType));
            statements.Add(destination);
            return Expression.Block(dstType, new[] { destination }, statements);
        }

        // new T() inlined, reporting a failing constructor the way generic new() does
        private static Expression Construct(Type type)
        {
            var error = Expression.Parameter(typeof(Exception), "e");
            var wrap = typeof(TargetInvocationException).GetConstructor(new[] { typeof(Exception) })!;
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

        // The same value the cached converter would produce, for conversions that cannot fail;
        // null for every other pair
        private static Expression? InlineConversion(Expression value, Type dstType)
        {
            var srcType = value.Type;
            if (srcType == dstType)
                return null;

            if (Nullable.GetUnderlyingType(dstType) == srcType)
                return Expression.Convert(value, dstType);

            if (dstType == StringType)
            {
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
