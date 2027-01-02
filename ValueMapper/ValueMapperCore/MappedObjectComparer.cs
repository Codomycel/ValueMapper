using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

namespace ValueMapperUtility
{
    // A source instance and the type it was mapped to. The hash is the instance's alone: one
    // instance mapped to two types is rare, and hashing the type would cost every lookup
    internal sealed class MappedObjectComparer : IEqualityComparer<(object Source, Type Destination)>
    {
        public static readonly MappedObjectComparer Instance = new MappedObjectComparer();

        public bool Equals((object Source, Type Destination) x, (object Source, Type Destination) y)
            => ReferenceEquals(x.Source, y.Source) && ReferenceEquals(x.Destination, y.Destination);

        public int GetHashCode((object Source, Type Destination) entry) => RuntimeHelpers.GetHashCode(entry.Source);
    }
}
