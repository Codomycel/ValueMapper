using System;
using System.Collections.Generic;

namespace ValueMapperUtility
{
    // How deep the current thread is in a mapping. Kept apart from ValueMapper so that an
    // intercepted nested call can ask without initialising the mapper's caches
    internal static class Nesting
    {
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

        // ValueMapper.MaxMappingDepth
        public static int MaxDepth = 32;

        // Nested objects may be constructed directly: not under a collection element, and within the limit
        public static bool Allows(int depth) => ElementDepth == 0 && Depth + depth <= MaxDepth;

        // Lists of objects share instances across one root operation, which generated and compiled
        // code can only honour when nothing has been tracked before it
        public static bool IsRootOperation => MappingPath == null || MappingPath.Count == 0;
    }
}
