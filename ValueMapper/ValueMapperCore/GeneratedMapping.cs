using System;
using System.Collections.Generic;

namespace ValueMapperUtility
{
    // Where a generated mapping for a pair is registered. StaticMapper reads it before it
    // compiles anything.
    internal static class GeneratedMapping<TSource, TDestination>
    {
        public static Func<TSource, TDestination>? Map;

        // For destinations built through a constructor
        public static Func<TSource, TDestination>? Creation;

        // Appends a list's items, a null one as mapNull's result
        public static Action<List<TSource>, List<TDestination>, Func<TDestination>>? Append;

        // Written before Map, and read after it
        public static bool Nested;
        public static int Depth;
        public static bool Elements; // maps a list of objects
        public static bool RunsUserCode; // written once, by Interlocked
    }
}
