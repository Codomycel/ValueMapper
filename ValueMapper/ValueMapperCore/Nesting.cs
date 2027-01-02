using System;
using System.Collections.Generic;

namespace ValueMapperUtility
{
    // How deep the current thread is in a mapping. Kept apart from ValueMapper so that an
    // intercepted nested call can ask without initialising the mapper's caches
    internal static class Nesting
    {
        // Explicit, so that it runs at the first access and not earlier: whoever reads or writes
        // the thread's state, compiled expressions included, records that first
        static Nesting() => NestingUse.Entered = true;

        // Circular-reference / depth guard. ThreadStatic so concurrent mappings
        // on different threads never share depth state.
        [ThreadStatic]
        public static int Depth;

        // Collection elements above the current object
        [ThreadStatic]
        public static int ElementDepth;

        // The tracked objects above the current one
        [ThreadStatic]
        public static List<(object? Source, Type Destination)>? MappingPath;

        // Nested objects may be constructed directly: not under a collection element, and within the limit
        public static bool Allows(int depth) => ElementDepth == 0 && Depth + depth <= 32 + NestingUse.MaxDepthOffset;

        // Lists of objects share instances across one root operation, which generated and compiled
        // code can only honour when nothing has been tracked before it
        public static bool IsRootOperation => MappingPath == null || MappingPath.Count == 0;
    }

    // What can be asked without touching any thread's state, whose first access costs more than
    // the rest of a first call
    internal static class NestingUse
    {
        // False until something has used Nesting: until then every thread is at its root
        public static bool Entered;

        // ValueMapper.MaxMappingDepth
        public static int MaxDepthOffset;
    }
}
