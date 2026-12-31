using System;
using System.ComponentModel;
using System.Threading;

namespace ValueMapperUtility.CompilerServices
{
    /// <summary>
    /// Registration point for code written by the ValueMapper source generator. Not intended to be
    /// called from application code.
    /// </summary>
    [EditorBrowsable(EditorBrowsableState.Never)]
    public static class GeneratedMappings
    {
        /// <summary>The contract that this version of the library accepts.</summary>
        public const int ContractVersion = 1;

        /// <summary>
        /// Offers a generated mapping for a pair of types. It must behave exactly like the runtime
        /// mapping for a non-null source with no ignored properties.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create.</typeparam>
        /// <param name="map">The generated mapping.</param>
        /// <param name="contractVersion">The contract the code was generated for. Any other than <see cref="ContractVersion"/> is ignored.</param>
        /// <remarks>
        /// The first registration for a pair is kept. A pair that has already run takes it up only
        /// after <c>Clear</c> or <c>ClearCaches</c>.
        /// </remarks>
        public static void Register<TSource, TDestination>(Func<TSource, TDestination> map, int contractVersion)
            where TDestination : new()
        {
            if (map != null && contractVersion == ContractVersion)
                Interlocked.CompareExchange(ref GeneratedMapping<TSource, TDestination>.Map, map, null);
        }
    }
}
