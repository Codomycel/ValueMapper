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
    // Results and exceptions must match the BuildMap path, which remains in use for everything
    // that is not eligible.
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

        private sealed class DirectState
        {
            public readonly HashSet<(Type, Type)> Ancestors = new HashSet<(Type, Type)>();
            public bool HasNested;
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

            var source = Expression.Parameter(typeof(TSource), "s");
            var state = new DirectState();
            var body = BuildDirectObject(source, typeof(TDestination), state, out var depth);
            if (body == null)
                return null;

            var map = Expression.Lambda<Func<TSource, TDestination>>(body, source).Compile();
            return new DirectMapper<TSource, TDestination>(map, state.HasNested, depth, version);
        }

        // An expression that constructs dstType from a non-null source, or null if not eligible
        private static Expression? BuildDirectObject(Expression source, Type dstType, DirectState state, out int depth)
        {
            depth = 0;
            var srcType = source.Type;
            if (dstType.IsAbstract || !state.Ancestors.Add((srcType, dstType)))
                return null; // the types form a cycle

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
                    depth = Math.Max(depth, inner + (propSrc == propDst ? 0 : 1));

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
                    statements.Add(Expression.Call(destination, dst.GetSetMethod(true)!, Expression.Property(source, src)));
                    continue;
                }

                var assignment = BuildAssignment(source, destination, src, dst);
                if (assignment != null)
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

        private static bool IsAutoAccessor(MethodInfo? accessor)
            => accessor != null
               && (!accessor.IsVirtual || accessor.IsFinal)
               && accessor.IsDefined(typeof(CompilerGeneratedAttribute), false);
    }
}
