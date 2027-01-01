using System;

namespace ValueMapperUtility
{
    // Where a generated mapping for a pair is registered. StaticMapper reads it before it
    // compiles anything.
    internal static class GeneratedMapping<TSource, TDestination>
    {
        public static Func<TSource, TDestination>? Map;

        // Written before Map, and read after it
        public static bool Nested;
        public static int Depth;
        public static bool RunsUserCode; // written once, by Interlocked
    }
}
