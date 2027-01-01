using System;
using System.Collections.Generic;

namespace ValueMapperUtility
{
    public static partial class ValueMapper
    {
        // The loop of BuildElementLoop for generated mappings, which supply only the construction of
        // one element: null elements stay null, a repeated source instance maps to the same
        // destination, and elements count one level towards MaxMappingDepth
        internal static List<TDst> MapGeneratedElements<TSrc, TDst>(List<TSrc>? source, Func<TSrc, TDst> map)
            where TSrc : class
            where TDst : class, new()
        {
            if (source == null)
                return new List<TDst>();
            // A subclass may define its own enumeration
            if (source.GetType() != typeof(List<TSrc>))
                return CopyTracked<TSrc, TDst>(source);

            var result = new List<TDst>(source.Count);
            Dictionary<object, TDst>? seen = null;
            ref var depth = ref Nesting.Depth;
            ref var elementDepth = ref Nesting.ElementDepth;
            depth++;
            elementDepth++;
            try
            {
                foreach (var item in source)
                {
                    if (item == null)
                    {
                        result.Add(null!);
                        continue;
                    }

                    TDst? mapped = null;
                    var index = result.Count;
                    if (index > MaxScannedElements)
                        mapped = FindMappedElement(ref seen, source, result, item);
                    else
                    {
                        for (var i = 0; i < index; i++)
                        {
                            if (ReferenceEquals(source[i], item))
                            {
                                mapped = result[i];
                                break;
                            }
                        }
                    }

                    // The limit can change while elements are being constructed
                    if (mapped == null && depth <= MaxMappingDepth)
                    {
                        mapped = map(item);
                        if (seen != null)
                            seen[item] = mapped; // may repeat after a depth-limited null
                    }
                    result.Add(mapped!);
                }
            }
            finally
            {
                elementDepth--;
                depth--;
            }
            return result;
        }
    }
}
