using System;

namespace ValueMapperUtility
{
    // Where a generated mapping for a pair is registered. StaticMapper reads it before it
    // compiles anything.
    internal static class GeneratedMapping<TSource, TDestination>
    {
        public static Func<TSource, TDestination>? Map; // written once, by Interlocked
    }
}
