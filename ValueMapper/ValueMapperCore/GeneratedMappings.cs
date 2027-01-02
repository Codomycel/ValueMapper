using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Runtime.CompilerServices;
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

        private static readonly object DeferredLock = new object();
        // Kept until it has run. A multicast delegate, not a locked list: recording is startup work,
        // and this needs almost nothing compiled
        private static Action? _deferred;

        /// <summary>
        /// Records registrations to run when the library first needs a generated mapping, so that an
        /// application does not pay for them at startup.
        /// </summary>
        /// <param name="register">Calls the <c>Register</c> methods.</param>
        /// <param name="contractVersion">The contract the code was generated for.</param>
        [MethodImpl(MethodImplOptions.Synchronized)]
        public static void RegisterLater(Action register, int contractVersion)
        {
            // Adding twice after a concurrent run is harmless: the first registration of a pair is kept
            if (register != null && contractVersion == ContractVersion)
                _deferred += register;
        }

        // Callers wait while another thread is registering
        internal static void RunDeferred()
        {
            if (Volatile.Read(ref _deferred) == null)
                return;

            lock (DeferredLock)
            {
                // Anything added meanwhile makes this run again; the first registration is kept
                Action? actions;
                while ((actions = _deferred) != null)
                {
                    actions();
                    Interlocked.CompareExchange(ref _deferred, null, actions);
                }
            }
        }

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
            => Keep(map, false, 0, false, false, contractVersion);

        /// <summary>
        /// Like <see cref="Register{TSource,TDestination}"/>, for a mapping that constructs nested objects.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create.</typeparam>
        /// <param name="map">The generated mapping.</param>
        /// <param name="depth">Levels of nesting that count towards <see cref="ValueMapper.MaxMappingDepth"/>.</param>
        /// <param name="contractVersion">The contract the code was generated for.</param>
        /// <remarks>The mapping is used only where <see cref="CanInline"/> allows it.</remarks>
        public static void RegisterNested<TSource, TDestination>(Func<TSource, TDestination> map, int depth, int contractVersion)
            where TDestination : new()
            => Keep(map, true, depth, true, false, contractVersion);

        /// <summary>
        /// Like <see cref="Register{TSource,TDestination}"/>, for a mapping that copies collections, whose
        /// enumeration may run code of the caller's.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create.</typeparam>
        /// <param name="map">The generated mapping.</param>
        /// <param name="contractVersion">The contract the code was generated for.</param>
        public static void RegisterWithCollections<TSource, TDestination>(Func<TSource, TDestination> map, int contractVersion)
            where TDestination : new()
            => Keep(map, false, 0, true, false, contractVersion);

        /// <summary>
        /// Offers generated construction for a pair whose destination has no public parameterless constructor. It must
        /// behave exactly like the runtime's for a source that is not <see langword="null"/>.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create.</typeparam>
        /// <param name="create">The generated construction.</param>
        /// <param name="contractVersion">The contract the code was generated for.</param>
        public static void RegisterCreation<TSource, TDestination>(Func<TSource, TDestination> create, int contractVersion)
        {
            if (create != null && contractVersion == ContractVersion)
                Interlocked.CompareExchange(ref GeneratedMapping<TSource, TDestination>.Creation, create, null);
        }

        /// <summary>
        /// Registers the loop that appends a list's items for a flat pair, used with the mapping
        /// registered by <see cref="Register{TSource,TDestination}"/>.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create.</typeparam>
        /// <param name="append">Appends every item to the second list, and the result of the delegate for a null one.</param>
        /// <param name="contractVersion">The contract the code was generated for.</param>
        public static void RegisterList<TSource, TDestination>(
            Action<List<TSource>, List<TDestination>, Func<TDestination>> append, int contractVersion)
            where TSource : class
            where TDestination : new()
        {
            if (append != null && contractVersion == ContractVersion)
                Interlocked.CompareExchange(ref GeneratedMapping<TSource, TDestination>.Append, append, null);
        }

        /// <summary>
        /// Whether nested objects may be constructed directly by the calling thread: not under a
        /// collection element, and within the depth limit.
        /// </summary>
        /// <param name="depth">Levels of nesting that count towards <see cref="ValueMapper.MaxMappingDepth"/>.</param>
        /// <returns><see langword="false"/> if the call must go through the runtime mapping.</returns>
        public static bool CanInline(int depth)
            => NestingUse.Entered ? Nesting.Allows(depth) : depth <= 32 + NestingUse.MaxDepthOffset;

        /// <summary>
        /// Like <see cref="RegisterNested{TSource,TDestination}"/>, for a mapping that maps lists of
        /// objects with <see cref="MapElements{TSource,TDestination}"/>.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create.</typeparam>
        /// <param name="map">The generated mapping.</param>
        /// <param name="depth">Levels of nesting that count towards <see cref="ValueMapper.MaxMappingDepth"/>.</param>
        /// <param name="contractVersion">The contract the code was generated for.</param>
        /// <remarks>The mapping is used only where <see cref="CanMapElements"/> allows it.</remarks>
        public static void RegisterWithElements<TSource, TDestination>(Func<TSource, TDestination> map, int depth, int contractVersion)
            where TDestination : new()
            => Keep(map, true, depth, true, true, contractVersion);

        /// <summary>
        /// Whether a mapping with lists of objects may run directly on the calling thread: as
        /// <see cref="CanInline"/>, and not within another mapping that tracks its objects.
        /// </summary>
        /// <param name="depth">Levels of nesting that count towards <see cref="ValueMapper.MaxMappingDepth"/>.</param>
        /// <returns><see langword="false"/> if the call must go through the runtime mapping.</returns>
        public static bool CanMapElements(int depth)
            => NestingUse.Entered ? Nesting.Allows(depth) && Nesting.IsRootOperation : depth <= 32 + NestingUse.MaxDepthOffset;

        /// <summary>
        /// Maps the objects of a list into a new one, as the runtime does.
        /// </summary>
        /// <typeparam name="TSource">Element type to read from.</typeparam>
        /// <typeparam name="TDestination">Element type to create.</typeparam>
        /// <param name="source">The list, which may be <see langword="null"/>.</param>
        /// <param name="map">Creates the destination for one element that is not <see langword="null"/>.</param>
        /// <returns>A new list, empty for a missing source.</returns>
        public static List<TDestination> MapElements<TSource, TDestination>(List<TSource>? source, Func<TSource, TDestination> map)
            where TSource : class
            where TDestination : class, new()
            => ValueMapper.MapGeneratedElements(source, map);

        private static void Keep<TSource, TDestination>(Func<TSource, TDestination> map, bool nested, int depth, bool userCode, bool elements, int contractVersion)
            where TDestination : new()
        {
            if (map == null || contractVersion != ContractVersion)
                return;

            // The first registration is kept, with the nesting that belongs to it
            lock (typeof(GeneratedMapping<TSource, TDestination>))
            {
                if (GeneratedMapping<TSource, TDestination>.Map != null)
                    return;
                GeneratedMapping<TSource, TDestination>.Nested = nested;
                GeneratedMapping<TSource, TDestination>.Depth = depth;
                GeneratedMapping<TSource, TDestination>.Elements = elements;
                GeneratedMapping<TSource, TDestination>.RunsUserCode = userCode;
                Volatile.Write(ref GeneratedMapping<TSource, TDestination>.Map, map);
            }
        }
    }
}
