using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq.Expressions;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Threading;
using ValueMapperUtility.Attribute;
// Internal implementation detail - hidden from API


namespace ValueMapperUtility
{
    /// <summary>
    /// Static generic cache for mapping functions.
    /// Each TSource/TDestination pair gets its own static instance,
    /// and the CLR guarantees thread-safe initialization.
    /// </summary>
    internal static class StaticMapper<TSource, TDestination> where TDestination : new()
    {
        // Static field to hold the mapping function - not readonly so it can be updated
        // Null while a generated mapping serves the pair and nothing has needed the first tier
        public static volatile Action<TSource, TDestination, ISet<string>?>? Map;

        // Whether the pair was last built from a generated mapping
        private static volatile bool _isGenerated;

        // Flag to track if this mapper has been cleared by Clear<TSrc,TDst>()
        private static volatile bool _isCleared = false;

        // Version of ValueMapper._globalCacheVersion at which Map was last built.
        // Compared against the global counter to detect ClearCaches() invalidations.
        private static volatile int _builtVersion;

        // Lock for double-checked rebuilds
        private static readonly object _syncRoot = new object();

        // Static constructor runs exactly once per TSource/TDestination pair
        static StaticMapper()
        {
            _builtVersion = Volatile.Read(ref ValueMapper._globalCacheVersion);
            if (!TryInstallGenerated(_builtVersion))
                Map = ValueMapper.BuildMap<TSource, TDestination>();
        }

        // Puts a registered generated mapping in the second-tier slot, compiling nothing
        private static bool TryInstallGenerated(int version)
        {
            CompilerServices.GeneratedMappings.RunDeferred();
            var generated = Volatile.Read(ref GeneratedMapping<TSource, TDestination>.Map);
            if (generated == null)
                return false;

            Map = null;
            _direct = new DirectMapper<TSource, TDestination>(generated,
                GeneratedMapping<TSource, TDestination>.Nested, GeneratedMapping<TSource, TDestination>.Depth,
                GeneratedMapping<TSource, TDestination>.RunsUserCode, version,
                GeneratedMapping<TSource, TDestination>.Elements);
            Volatile.Write(ref _uses, int.MinValue);
            _isGenerated = true;
            return true;
        }

        // Called by ValueMapper.Clear to mark this mapper as cleared.
        // Acquires _syncRoot so that the flag write cannot fall inside GetMap()'s
        // rebuild window (between Map= assignment and _isCleared=false reset).
        public static void MarkCleared()
        {
            lock (_syncRoot)
            {
                _isCleared = true;
                _direct = null;
            }
        }

        // Gets the first-tier map, compiling it now if a generated mapping made that unnecessary so far
        public static Action<TSource, TDestination, ISet<string>?> GetMap()
        {
            Refresh();
            return Map ?? BuildDeferred();
        }

        // Like GetMap, but null instead of compiling when a generated mapping can serve the call
        public static Action<TSource, TDestination, ISet<string>?>? MapUnlessGenerated(ISet<string>? ignoredProperties)
        {
            Refresh();
            return _isGenerated && ignoredProperties == null ? Map : Map ?? BuildDeferred();
        }

        private static Action<TSource, TDestination, ISet<string>?> BuildDeferred()
        {
            lock (_syncRoot)
            {
                return Map ??= ValueMapper.BuildMap<TSource, TDestination>();
            }
        }

        // Rebuilds if Clear<TSrc,TDst>() or ClearCaches() was called.
        // Double-checked locking: volatile reads are safe; the lock prevents concurrent rebuilds.
        public static void Refresh()
        {
            if (_isCleared || _builtVersion != Volatile.Read(ref ValueMapper._globalCacheVersion))
            {
                lock (_syncRoot)
                {
                    int currentVersion = Volatile.Read(ref ValueMapper._globalCacheVersion);
                    if (_isCleared || _builtVersion != currentVersion)
                    {
                        if (!TryInstallGenerated(currentVersion))
                        {
                            Map = ValueMapper.BuildMap<TSource, TDestination>();
                            _direct = null;
                            Volatile.Write(ref _uses, 0);
                        }
                        _isCleared = false;
                        _builtVersion = currentVersion;
                    }
                }
            }
        }

        private static volatile DirectMapper<TSource, TDestination>? _direct;

        // Uses of this pair before it is compiled; negative once the decision has been made
        private static int _uses;

        // Maps with the second-tier delegate when there is a current one. Needs a non-null
        // source and no ignored set. A single static read, so it can run before GetMap().
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static bool TryMapDirect(TSource source, out TDestination destination)
        {
            var map = CurrentDirect();
            if (map != null)
            {
                destination = map(source);
                return true;
            }

            destination = default!;
            return false;
        }

        // The delegate for a collection call to keep: flat pairs only, because whether a nested one
        // may run depends on the thread and the depth at the time of each item
        public static Func<TSource, TDestination>? ReusableDirect() => ReusableMapper()?.Map;

        public static DirectMapper<TSource, TDestination>? ReusableMapper()
        {
            var direct = _direct;
            return direct != null && !direct.HasNested &&
                   direct.Version == Volatile.Read(ref ValueMapper._globalCacheVersion)
                ? direct
                : null;
        }

        // The second-tier delegate if it is current and may run here, otherwise null
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static Func<TSource, TDestination>? CurrentDirect()
        {
            var direct = _direct;
            return direct != null &&
                   direct.Version == Volatile.Read(ref ValueMapper._globalCacheVersion) &&
                   (!direct.HasNested || ValueMapper.CanRunInlined(direct.Depth)) &&
                   (!direct.HasElements || ValueMapper.IsRootOperation)
                ? direct.Map
                : null;
        }

        // Counts uses of the first-tier mapping and compiles the second tier once a pair is hot.
        // Call after GetMap(), so the count belongs to the current mapping.
        public static void CountUse()
        {
            if (Volatile.Read(ref _uses) >= 0 &&
                Interlocked.Increment(ref _uses) == ValueMapper.DirectCompileThreshold)
            {
                _direct = ValueMapper.BuildDirect<TSource, TDestination>(_builtVersion);
                Volatile.Write(ref _uses, int.MinValue);
            }
        }
    }

    /// <summary>
    /// Static generic cache for type converters.
    /// Each source/destination type pair gets its own static instance.
    /// </summary>
    internal static class Converter<TSource, TDest>
    {
        // Static field to hold the conversion function
        public static readonly Func<TSource, TDest>? Convert;

        // Static constructor runs exactly once per type pair
        static Converter()
        {
            Convert = ValueMapper.BuildConverter<TSource, TDest>();
        }
    }

    /// <summary>
    /// Optimized mapper that efficiently converts between object types
    /// </summary>
    public static partial class ValueMapper
    {
        // Global cache-version counter. Incremented by ClearCaches() so that every
        // StaticMapper<TSrc,TDst>.GetMap() can detect the invalidation without a
        // shared registry of all type pairs.
        internal static int _globalCacheVersion = 0;

        // Property and ignored properties cache
        private static readonly ConcurrentDictionary<Type, PropertyInfo[]> _propertyCache = new ConcurrentDictionary<Type, PropertyInfo[]>();
        private static readonly ConcurrentDictionary<Type, HashSet<string>> _typeIgnoredCache = new ConcurrentDictionary<Type, HashSet<string>>();

        // Pre-cache commonly used types
        private static readonly Type StringType = typeof(string);
        private static readonly Type ObjectType = typeof(object);

        // Common numeric types pre-cached
        private static readonly HashSet<Type> NumericTypes = new HashSet<Type>
        {
            typeof(byte), typeof(sbyte), typeof(short), typeof(ushort),
            typeof(int), typeof(uint), typeof(long), typeof(ulong),
            typeof(float), typeof(double), typeof(decimal)
        };

        // Parallel mapping thresholds
        private const int PARALLEL_THRESHOLD = 200;
        // Where a compiled loop on one thread stops being faster than several threads
        private const int PARALLEL_THRESHOLD_COMPILED = 1500;
        private const int MAX_DEGREE_OF_PARALLELISM = 8;

        // Cycle guard for collection elements (per thread, so parallel MapList items are
        // independent): the (source, destination type) pairs on the current mapping path, and
        // the objects already mapped by the current root operation.
        [ThreadStatic]
        private static Dictionary<Type, Dictionary<object, object>>? _mappedObjects;
        // Emptied tracking dictionaries kept for the thread's next operation
        [ThreadStatic]
        private static Dictionary<Type, Dictionary<object, object>>? _spareMappedObjects;
        private const int MaxReusedEntries = 4096; // larger ones are dropped rather than retained
        private const int AlwaysReusedCapacity = 512; // above this, only a well filled one is kept

        /// <summary>
        /// Deepest level of nested objects of different types that is mapped; anything deeper is <see langword="null"/>. Default 32.
        /// </summary>
        /// <remarks>Stops cyclic object graphs from overflowing the stack. The setting is process-wide. Nesting between identical types is not limited by it.</remarks>
        public static int MaxMappingDepth
        {
            get => 32 + NestingUse.MaxDepthOffset;
            set => NestingUse.MaxDepthOffset = value - 32;
        }

        /// <summary>
        /// Returns <paramref name="source"/> itself. No copy is made.
        /// </summary>
        /// <typeparam name="T">Type of the value.</typeparam>
        /// <param name="source">Value to return, which may be <see langword="null"/>.</param>
        /// <returns>The same instance.</returns>
        public static T Map<T>(T source) => source;

        /// <summary>
        /// Creates a <typeparamref name="TDestination"/> and fills it from <paramref name="source"/>. Properties are matched by name, ignoring case.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create. It needs a public parameterless constructor.</typeparam>
        /// <param name="source">Object to read from.</param>
        /// <param name="ignoredProperties">Destination property names to leave unset for this call, or <see langword="null"/>.</param>
        /// <returns>The new destination object. If both types are identical and nothing is ignored, <paramref name="source"/> itself.</returns>
        /// <exception cref="ArgumentNullException"><paramref name="source"/> is <see langword="null"/>.</exception>
        /// <exception cref="ArgumentException">A string does not name a value of the destination enum.</exception>
        /// <remarks>Most other failed conversions leave the destination property at its initial value.</remarks>
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static TDestination Map<TSource, TDestination>(TSource source, ISet<string>? ignoredProperties = null)
            where TDestination : new()
        {
            if (source == null) throw new ArgumentNullException(nameof(source));

            // Fast path for identical types when semantics allow
            if (typeof(TSource) == typeof(TDestination) && (ignoredProperties == null || ignoredProperties.Count == 0))
            {
                return (TDestination)(object)source;
            }

            if (ignoredProperties == null && StaticMapper<TSource, TDestination>.TryMapDirect(source, out var mapped))
                return mapped;

            return MapFirstTier<TSource, TDestination>(source, ignoredProperties);
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static TDestination MapFirstTier<TSource, TDestination>(TSource source, ISet<string>? ignoredProperties)
            where TDestination : new()
        {
            // Get mapping function from static cache - guaranteed thread-safe initialization
            var mapFunc = StaticMapper<TSource, TDestination>.MapUnlessGenerated(ignoredProperties);

            return CreateGuarded(mapFunc, source, ignoredProperties);
        }

        // Used by the collection APIs. The caller keeps the second-tier delegate in 'hot' so that
        // it is looked up once per call rather than once per item.
        private static TDestination CreateMapped<TSource, TDestination>(
            Action<TSource, TDestination, ISet<string>?>? map, TSource source, ISet<string>? ignoredProperties,
            ref Func<TSource, TDestination>? hot)
            where TDestination : new()
        {
            // A null source (MapToExistingList) keeps the guarded path
            if (ignoredProperties == null && source != null)
            {
                hot ??= StaticMapper<TSource, TDestination>.ReusableDirect();
                if (hot != null)
                    return hot(source);
                if (StaticMapper<TSource, TDestination>.TryMapDirect(source, out var mapped))
                    return mapped;
            }

            return CreateGuarded(map, source, ignoredProperties);
        }

        private static TDestination CreateGuarded<TSource, TDestination>(
            Action<TSource, TDestination, ISet<string>?>? map, TSource source, ISet<string>? ignoredProperties)
            where TDestination : new()
        {
            // No first tier means a generated mapping serves this pair
            if (map == null)
            {
                if (ignoredProperties == null && source != null &&
                    StaticMapper<TSource, TDestination>.TryMapDirect(source, out var generated))
                    return generated;
                map = StaticMapper<TSource, TDestination>.GetMap();
            }

            if (ignoredProperties == null)
                StaticMapper<TSource, TDestination>.CountUse();

            var dest = new TDestination();
            map(source, dest, ignoredProperties);
            return dest;
        }

        /// <summary>
        /// Maps like <c>Map</c>, then calls <paramref name="afterMap"/> to finish the destination object.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create. It needs a public parameterless constructor.</typeparam>
        /// <param name="source">Object to read from.</param>
        /// <param name="afterMap">Called with the source and destination. A <see langword="null"/> delegate is skipped.</param>
        /// <param name="ignoredProperties">Destination property names to leave unset for this call, or <see langword="null"/>.</param>
        /// <returns>The destination object.</returns>
        /// <exception cref="ArgumentNullException"><paramref name="source"/> is <see langword="null"/>.</exception>
        public static TDestination Map<TSource, TDestination>(TSource source, Action<TSource, TDestination> afterMap, ISet<string>? ignoredProperties = null)
            where TDestination : new()
        {
            var dest = Map<TSource, TDestination>(source, ignoredProperties);
            afterMap?.Invoke(source, dest);
            return dest;
        }

        /// <summary>
        /// Maps like <c>Map</c>, but reports failure through the return value instead of throwing.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create. It needs a public parameterless constructor.</typeparam>
        /// <param name="source">Object to read from.</param>
        /// <param name="destination">The mapped object, or the default value when mapping failed.</param>
        /// <param name="ignoredProperties">Destination property names to leave unset for this call, or <see langword="null"/>.</param>
        /// <returns><see langword="true"/> on success; <see langword="false"/> if mapping threw, including for a <see langword="null"/> source.</returns>
        /// <remarks>A conversion that only leaves a property unset counts as success.</remarks>
        public static bool TryMap<TSource, TDestination>(TSource source, out TDestination destination, ISet<string> ignoredProperties = null)
            where TDestination : new()
        {
            try
            {
                destination = Map<TSource, TDestination>(source, ignoredProperties);
                return true;
            }
            catch (Exception ex) when (ex is not OutOfMemoryException)
            {
                destination = default;
                return false;
            }
        }

        /// <summary>
        /// Writes the mapped properties of <paramref name="source"/> onto an object you already have. Properties without a source are left as they are.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to write to.</typeparam>
        /// <param name="source">Object to read from.</param>
        /// <param name="destination">Object to update.</param>
        /// <param name="ignoredProperties">Destination property names to leave unset for this call, or <see langword="null"/>.</param>
        /// <returns><paramref name="destination"/>.</returns>
        /// <exception cref="ArgumentNullException"><paramref name="source"/> or <paramref name="destination"/> is <see langword="null"/>.</exception>
        public static TDestination MapToExisting<TSource, TDestination>(TSource source, TDestination destination, ISet<string> ignoredProperties = null)
            where TDestination : new()
        {
            if (source == null) throw new ArgumentNullException(nameof(source));
            if (destination == null) throw new ArgumentNullException(nameof(destination));
            StaticMapper<TSource, TDestination>.GetMap()(source, destination, ignoredProperties);
            return destination;
        }

        /// <summary>
        /// Maps every item into a new list, keeping the source order.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create. It needs a public parameterless constructor.</typeparam>
        /// <param name="list">Items to read.</param>
        /// <param name="ignoredProperties">Destination property names to leave unset for this call, or <see langword="null"/>.</param>
        /// <returns>A new list. If both types are identical and nothing is ignored, it holds the source instances.</returns>
        /// <exception cref="ArgumentNullException"><paramref name="list"/> or one of its items is <see langword="null"/>.</exception>
        /// <remarks>Large inputs (from 200 items) may be mapped on up to 8 threads, so constructors and setters of the destination type must be safe to run concurrently.</remarks>
        public static List<TDestination> MapList<TSource, TDestination>(IEnumerable<TSource> list, ISet<string>? ignoredProperties = null)
            where TDestination : new()
        {
            if (list == null) throw new ArgumentNullException(nameof(list));

            var array = list as TSource[] ?? list.ToArray();

            // Fast path for identical types when semantics allow
            if (typeof(TSource) == typeof(TDestination) && (ignoredProperties == null || ignoredProperties.Count == 0))
            {
                return array.Cast<TDestination>().ToList();
            }

            // Optimization: pre-allocate result list
            var result = new List<TDestination>(array.Length);

            // Get mapping function from static cache
            var mapFunc = StaticMapper<TSource, TDestination>.MapUnlessGenerated(ignoredProperties);

            var direct = ignoredProperties == null && !typeof(TSource).IsValueType
                ? StaticMapper<TSource, TDestination>.ReusableMapper()
                : null;

            // For small lists, use sequential processing
            if (array.Length < (direct != null && direct.RunsNoUserCode ? PARALLEL_THRESHOLD_COMPILED : PARALLEL_THRESHOLD))
            {
                // A hot flat pair runs as one compiled loop, up to any null item
                int idx = direct != null ? direct.FillFromArray(array, result) : 0;

                Func<TSource, TDestination>? hot = null;
                for (; idx < array.Length; idx++)
                {
                    var item = array[idx];
                    // Tested in this order so that shared generic code looks the type up only for nulls
                    if (item == null && !typeof(TSource).IsValueType)
                        throw new ArgumentNullException(nameof(list), $"Item at index {idx} is null.");
                    // Once the delegate is known, call it without going through the shared helper
                    result.Add(hot != null && item != null
                        ? hot(item)
                        : CreateMapped(mapFunc, item, ignoredProperties, ref hot));
                }
                return result;
            }

            // For larger lists, use optimized parallel processing with custom partitioning
            // Using a partitioner that respects order
            var destinations = new TDestination[array.Length];

            // Shared by the workers. Written once: writing on every item makes the cores contend
            Func<TSource, TDestination>? shared = null;

            try
            {
                Parallel.For(0, array.Length,
                    new ParallelOptions { MaxDegreeOfParallelism = Math.Min(Environment.ProcessorCount, MAX_DEGREE_OF_PARALLELISM) },
                    i => {
                        if (!typeof(TSource).IsValueType && array[i] == null)
                            throw new ArgumentNullException(nameof(list), $"Item at index {i} is null.");
                        var hot = shared;
                        destinations[i] = CreateMapped(mapFunc, array[i], ignoredProperties, ref hot);
                        if (shared == null && hot != null)
                            shared = hot;
                    });
            }
            catch (AggregateException ae)
            {
                var flat = ae.Flatten();
                System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(flat.InnerExceptions[0]).Throw();
            }

            result.AddRange(destinations);
            return result;
        }

        /// <summary>
        /// Maps every item and appends it to <paramref name="destination"/>. Existing entries are kept.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create. It needs a public parameterless constructor.</typeparam>
        /// <param name="source">Items to read.</param>
        /// <param name="destination">List to append to.</param>
        /// <param name="ignoredProperties">Destination property names to leave unset for this call, or <see langword="null"/>.</param>
        /// <exception cref="ArgumentNullException"><paramref name="source"/> or <paramref name="destination"/> is <see langword="null"/>.</exception>
        /// <remarks>Always runs on the calling thread. A <see langword="null"/> item appends a destination object with its initial values.</remarks>
        public static void MapToExistingList<TSource, TDestination>(IEnumerable<TSource> source, List<TDestination> destination, ISet<string>? ignoredProperties = null)
            where TDestination : new()
        {
            if (source == null) throw new ArgumentNullException(nameof(source));
            if (destination == null) throw new ArgumentNullException(nameof(destination));

            var mapFunc = StaticMapper<TSource, TDestination>.MapUnlessGenerated(ignoredProperties);
            Func<TSource, TDestination>? hot = null;

            void Append(TSource item)
                => destination.Add(hot != null && item != null
                    ? hot(item)
                    : CreateMapped(mapFunc, item, ignoredProperties, ref hot));

            // Same enumeration rules, without the interface calls. Exact type only: a subclass may
            // define its own enumeration.
            if (source.GetType() == typeof(List<TSource>))
            {
                var direct = ignoredProperties == null && !typeof(TSource).IsValueType
                    ? StaticMapper<TSource, TDestination>.ReusableMapper()
                    : null;
                if (direct != null)
                {
                    direct.AppendFromList((List<TSource>)source, destination,
                        static () => CreateGuarded(StaticMapper<TSource, TDestination>.GetMap(), default(TSource)!, null));
                    return;
                }

                foreach (var item in (List<TSource>)source)
                    Append(item);
            }
            else
            {
                foreach (var item in source)
                    Append(item);
            }
        }

        /// <summary>
        /// Maps every item into a new list, then calls <paramref name="afterMap"/> for each pair in order on the calling thread.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create. It needs a public parameterless constructor.</typeparam>
        /// <param name="list">Items to read.</param>
        /// <param name="afterMap">Called with each source item and its destination object.</param>
        /// <param name="ignoredProperties">Destination property names to leave unset for this call, or <see langword="null"/>.</param>
        /// <returns>A new list.</returns>
        /// <exception cref="ArgumentNullException"><paramref name="list"/>, <paramref name="afterMap"/> or an item is <see langword="null"/>.</exception>
        public static List<TDestination> MapList<TSource, TDestination>(IEnumerable<TSource> list, Action<TSource, TDestination> afterMap, ISet<string>? ignoredProperties = null)
            where TDestination : new()
        {
            if (list == null) throw new ArgumentNullException(nameof(list));
            if (afterMap == null) throw new ArgumentNullException(nameof(afterMap));

            var array = list as TSource[] ?? list.ToArray();
            var result = MapList<TSource, TDestination>(array, ignoredProperties);
            for (int i = 0; i < array.Length; i++)
                afterMap(array[i], result[i]);
            return result;
        }

        /// <summary>
        /// Maps every item into a new array, keeping the source order.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create. It needs a public parameterless constructor.</typeparam>
        /// <param name="source">Items to read.</param>
        /// <param name="ignoredProperties">Destination property names to leave unset for this call, or <see langword="null"/>.</param>
        /// <returns>A new array.</returns>
        /// <exception cref="ArgumentNullException"><paramref name="source"/> or one of its items is <see langword="null"/>. Null items are kept when both types are identical and nothing is ignored.</exception>
        /// <remarks>From 200 items the work runs on up to 8 threads.</remarks>
        public static TDestination[] MapToArray<TSource, TDestination>(IEnumerable<TSource> source, ISet<string>? ignoredProperties = null)
            where TDestination : new()
        {
            if (source == null) throw new ArgumentNullException(nameof(source));

            var array = source as TSource[] ?? source.ToArray();
            var result = new TDestination[array.Length];

            var mapFunc = StaticMapper<TSource, TDestination>.MapUnlessGenerated(ignoredProperties);

            // Null items behave as in MapList: preserved when it would return the source
            // references, otherwise rejected with the item index.
            bool keepNulls = typeof(TSource) == typeof(TDestination) &&
                             (ignoredProperties == null || ignoredProperties.Count == 0);

            if (array.Length < PARALLEL_THRESHOLD)
            {
                var direct = ignoredProperties == null && !typeof(TSource).IsValueType
                    ? StaticMapper<TSource, TDestination>.ReusableMapper()
                    : null;

                // A hot flat pair runs as one loop, up to any null item
                Func<TSource, TDestination>? hot = null;
                for (int i = direct != null ? direct.FillArray(array, result) : 0; i < array.Length; i++)
                    MapArrayItem(array, result, i, mapFunc, ignoredProperties, keepNulls, ref hot);
                return result;
            }

            MapArrayInParallel(array, result, mapFunc, ignoredProperties, keepNulls);
            return result;
        }

        private static void MapArrayItem<TSource, TDestination>(TSource[] array, TDestination[] result, int i,
            Action<TSource, TDestination, ISet<string>?>? mapFunc, ISet<string>? ignoredProperties, bool keepNulls,
            ref Func<TSource, TDestination>? hot)
            where TDestination : new()
        {
            if (!typeof(TSource).IsValueType && array[i] == null)
            {
                if (keepNulls) return;
                throw new ArgumentNullException("source", $"Item at index {i} is null.");
            }
            result[i] = CreateMapped(mapFunc, array[i], ignoredProperties, ref hot);
        }

        // Apart from MapToArray, so that a small array does not allocate what the workers capture
        private static void MapArrayInParallel<TSource, TDestination>(TSource[] array, TDestination[] result,
            Action<TSource, TDestination, ISet<string>?>? mapFunc, ISet<string>? ignoredProperties, bool keepNulls)
            where TDestination : new()
        {
            // Shared by the workers. Written once: writing on every item makes the cores contend
            Func<TSource, TDestination>? shared = null;

            try
            {
                Parallel.For(0, array.Length,
                    new ParallelOptions { MaxDegreeOfParallelism = Math.Min(Environment.ProcessorCount, MAX_DEGREE_OF_PARALLELISM) },
                    i =>
                    {
                        var hot = shared;
                        MapArrayItem(array, result, i, mapFunc, ignoredProperties, keepNulls, ref hot);
                        if (shared == null && hot != null)
                            shared = hot;
                    });
            }
            catch (AggregateException ae)
            {
                System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(ae.Flatten().InnerExceptions[0]).Throw();
            }
        }

        /// <summary>
        /// Builds the mapping for this pair of types ahead of time, so that the first real call does not pay for it.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to create. It needs a public parameterless constructor.</typeparam>
        public static void PreWarmMapping<TSource, TDestination>()
            where TDestination : new()
        {
            StaticMapper<TSource, TDestination>.MapUnlessGenerated(null);
        }

        /// <summary>
        /// Discards the cached mapping for one pair of types. It is rebuilt on next use.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to write to.</typeparam>
        public static void Clear<TSource, TDestination>() where TDestination : new()
        {
            StaticMapper<TSource, TDestination>.MarkCleared();
        }

        /// <summary>
        /// Discards cached property information and marks every mapping to be rebuilt on next use.
        /// </summary>
        public static void ClearCaches()
        {
            _propertyCache.Clear();
            _typeIgnoredCache.Clear();
            // Signal all StaticMapper<TSrc,TDst> instances to rebuild their compiled
            // delegates on next use, without needing a registry of all type pairs.
            Interlocked.Increment(ref _globalCacheVersion);
        }

        /// <summary>
        /// Lists which destination properties have a source, are ignored, or have no source.
        /// </summary>
        /// <typeparam name="TSource">Type to read from.</typeparam>
        /// <typeparam name="TDestination">Type to write to.</typeparam>
        /// <returns>The report.</returns>
        /// <remarks>It matches by name and attribute only; a listed property can still stay unset if its types cannot be converted.</remarks>
        public static MappingReport GetMappingReport<TSource, TDestination>() where TDestination : new()
        {
            var srcProps = GetTypeProperties(typeof(TSource))
                              .Where(p => p.CanRead)
                              .ToDictionary(p => p.Name, p => p, StringComparer.OrdinalIgnoreCase);
            var dstProps = GetTypeProperties(typeof(TDestination));
            var alwaysIgnore = GetTypeIgnored(typeof(TDestination));

            var mapped = new List<string>();
            var ignored = new List<string>();
            var unmapped = new List<string>();

            foreach (var dst in dstProps)
            {
                if (!dst.CanWrite)
                    continue;

                var ignoreAttr = dst.GetCustomAttribute<ValueMapperIgnoreAttribute>(true);
                if (alwaysIgnore.Contains(dst.Name) || ignoreAttr != null)
                {
                    ignored.Add(dst.Name);
                    continue;
                }

                PropertyInfo? src = null;
                var attrDst = dst.GetCustomAttribute<ValueMapperMappingAttribute>(true);
                if (attrDst != null)
                {
                    srcProps.TryGetValue(attrDst.SourcePropertyName, out src);
                }
                else if (!srcProps.TryGetValue(dst.Name, out src))
                {
                    src = srcProps.Values.FirstOrDefault(sp =>
                        sp.GetCustomAttribute<ValueMapperMappingAttribute>(true)?.SourcePropertyName
                        .Equals(dst.Name, StringComparison.OrdinalIgnoreCase) == true);
                }

                if (src != null)
                    mapped.Add(dst.Name);
                else
                    unmapped.Add(dst.Name);
            }

            return new MappingReport(mapped, ignored, unmapped);
        }

        // This method is internal and called by StaticMapper's static constructor
        internal static Action<TSource, TDestination, ISet<string>?> BuildMap<TSource, TDestination>()
        {
            var srcProps = GetTypeProperties(typeof(TSource))
                              .Where(p => p.CanRead)
                              .ToDictionary(p => p.Name, p => p, StringComparer.OrdinalIgnoreCase);
            var dstProps = GetTypeProperties(typeof(TDestination));
            var alwaysIgnore = GetTypeIgnored(typeof(TDestination));

            // The whole mapping is compiled into one delegate: each property is read, converted
            // and assigned directly, with no per-property type dispatch at run time.
            var source = Expression.Parameter(typeof(TSource), "s");
            var destination = Expression.Parameter(typeof(TDestination), "d");
            var ignoredSet = Expression.Parameter(typeof(ISet<string>), "ignored");
            var statements = new List<Expression>();
            var unconditional = new List<Expression>();

            foreach (var dst in dstProps)
            {
                if (alwaysIgnore.Contains(dst.Name) || !dst.CanWrite)
                    continue;

                var src = FindSourceProperty(srcProps, dst);
                if (src == null)
                    continue;

                var assignment = BuildAssignment(source, src, dst.PropertyType, Setter(destination, dst));
                if (assignment == null)
                    continue;

                unconditional.Add(assignment);
                statements.Add(Expression.IfThen(
                    Expression.Not(Expression.Call(ignoredSet, SetContains, Expression.Constant(dst.Name))),
                    assignment));
            }

            statements.Add(Expression.Empty());
            unconditional.Add(Expression.Empty());

            // One test for the usual no-ignored-set case instead of one per property
            var body = Expression.IfThenElse(
                Expression.ReferenceEqual(ignoredSet, Expression.Constant(null, typeof(ISet<string>))),
                Expression.Block(typeof(void), unconditional),
                Expression.Block(typeof(void), statements));

            var map = Expression.Lambda<Action<TSource, TDestination, ISet<string>?>>(
                body, source, destination, ignoredSet).Compile();

            // Flat mappings cannot take part in a cycle and are left untracked
            if (typeof(TSource).IsValueType || !srcProps.Values.Any(p => IsComplexType(p.PropertyType) || IsCollection(p.PropertyType)))
                return map;

            return (src, dest, ignored) =>
            {
                var path = Nesting.MappingPath ??= new List<(object? Source, Type Destination)>();
                path.Add((src, typeof(TDestination)));
                try
                {
                    map(src, dest, ignored);
                }
                finally
                {
                    path.RemoveAt(path.Count - 1);
                    if (path.Count == 0 && _mappedObjects != null)
                        ReleaseMappedObjects();
                }
            };
        }

        // Inside collection elements, a source that is already being mapped to the same type
        // resolves to null (cutting the cycle), and one already mapped reuses that instance.
        // Without this, back-references through collections grow exponentially.
        private static bool TryResolveMapped(object source, Type destinationType, out object? destination)
        {
            destination = null;
            if (Nesting.MappingPath != null)
            {
                foreach (var entry in Nesting.MappingPath)
                {
                    if (ReferenceEquals(entry.Source, source) && entry.Destination == destinationType)
                        return true;
                }
            }

            return _mappedObjects != null &&
                   _mappedObjects.TryGetValue(destinationType, out var mapped) &&
                   mapped.TryGetValue(source, out destination);
        }

        // Forgets the finished operation's objects, keeping small dictionaries to avoid reallocating
        private static void ReleaseMappedObjects()
        {
            var reusable = true;
            foreach (var mapped in _mappedObjects!.Values)
            {
                // Clearing costs as much as the table is large, so one grown by a big operation is
                // not kept for small ones
                var count = mapped.Count;
                var capacity = mapped.EnsureCapacity(0);
                reusable &= count <= MaxReusedEntries &&
                            (capacity <= AlwaysReusedCapacity || count >= capacity / 8);
                mapped.Clear();
            }

            _spareMappedObjects = reusable ? _mappedObjects : null;
            _mappedObjects = null;
        }

        private static void RememberMapped(object source, Type destinationType, object destination)
        {
            // Only meaningful below a tracked root, which also releases the references
            if (Nesting.MappingPath == null || Nesting.MappingPath.Count == 0)
                return;

            if (_mappedObjects == null)
            {
                _mappedObjects = _spareMappedObjects ?? new Dictionary<Type, Dictionary<object, object>>();
                _spareMappedObjects = null;
            }
            if (!_mappedObjects.TryGetValue(destinationType, out var mapped))
                _mappedObjects[destinationType] = mapped = new Dictionary<object, object>(ReferenceEqualityComparer.Instance);
            mapped[source] = destination;
        }

        private static PropertyInfo? FindSourceProperty(Dictionary<string, PropertyInfo> srcProps, PropertyInfo dst)
        {
            PropertyInfo? src;
            var attrDst = dst.GetCustomAttribute<ValueMapperMappingAttribute>(true);
            if (attrDst != null)
            {
                // Attribute on destination: use specified source name
                srcProps.TryGetValue(attrDst.SourcePropertyName, out src);
            }
            else if (!srcProps.TryGetValue(dst.Name, out src))
            {
                // No match by name: look for attribute on source property mapping to this dst
                src = srcProps.Values.FirstOrDefault(sp =>
                    sp.GetCustomAttribute<ValueMapperMappingAttribute>(true)?.SourcePropertyName
                    .Equals(dst.Name, StringComparison.OrdinalIgnoreCase) == true);
            }

            return src;
        }

        private static readonly MethodInfo SetContains =
            typeof(ICollection<string>).GetMethod(nameof(ICollection<string>.Contains))!;

        private static Func<Expression, Expression> Setter(Expression destination, PropertyInfo dst)
            => value => Expression.Call(destination, dst.GetSetMethod(true)!, value);

        // Builds the statement that reads one source property, converts it to dstType and hands it to
        // 'store', or returns null when the pair cannot be mapped.
        private static Expression? BuildAssignment(
            Expression source, PropertyInfo src, Type dstType, Func<Expression, Expression> store)
        {
            var srcType = src.PropertyType;
            var read = Expression.Property(source, src);

            Expression Assign(Expression value) => Expression.Block(typeof(void), store(value));

            // List<T>, Dictionary<TKey,TValue> and arrays are copied into new instances;
            // other collection types copy the reference
            if (IsCollection(srcType) && IsCollection(dstType))
            {
                var copy = BuildCollectionCopy(read, dstType)
                    ?? Expression.Convert(read, typeof(object));
                // Through object, so an incompatible copy (for example into int[,]) fails at run
                // time inside the guard instead of while the map is built
                return Guard(Assign(Expression.Convert(Expression.Convert(copy, typeof(object)), dstType)),
                    rethrowArgument: true);
            }

            // Same-type pairs are deep-mapped too, so the destination never shares the instance.
            // A failure while mapping the nested object leaves it null. A failing getter does the
            // same for differing types; for identical types it follows the usual property rule.
            if (IsComplexType(srcType) && IsComplexType(dstType))
            {
                Expression NullOnFailure(Expression body)
                    => Expression.TryCatch(body, Expression.Catch(typeof(Exception), Expression.Default(dstType)));

                if (srcType != dstType)
                {
                    var mapped = NullOnFailure(CallHelper(nameof(MapNested), new[] { srcType, dstType }, read));
                    return Guard(Assign(mapped), rethrowArgument: true);
                }

                var nested = Expression.Variable(srcType, "n");
                return Guard(Expression.Block(typeof(void), new[] { nested },
                    Expression.Assign(nested, read),
                    Assign(NullOnFailure(CallHelper(nameof(MapComplexSameType), new[] { srcType }, nested)))),
                    rethrowArgument: true);
            }

            // Other reference destinations (Uri, Version, interfaces, classes without a parameterless
            // constructor) are left as constructed; see known-issues.md.
            if (!dstType.IsValueType && dstType != StringType && dstType != ObjectType)
                return null;

            Delegate? converter = null;
            if (srcType != dstType)
            {
                converter = CreateConverter(srcType, dstType);
                if (converter == null)
                    return null;
            }

            Expression Converted(Expression value)
                => converter == null
                    ? value
                    : Expression.Invoke(
                        Expression.Constant(converter, typeof(Func<,>).MakeGenericType(srcType, dstType)), value);

            // Failures are swallowed per property. ArgumentException (for example an invalid
            // enum name) propagates, except for non-nullable enum and struct destinations
            // converted from anything but a string.
            bool rethrow = Nullable.GetUnderlyingType(dstType) != null
                || !dstType.IsValueType
                || (dstType.IsEnum ? srcType == typeof(string) : Type.GetTypeCode(dstType) != TypeCode.Object);

            // A Nullable<T> source without a value leaves a non-nullable destination untouched
            if (Nullable.GetUnderlyingType(srcType) != null && IsNonNullable(dstType))
            {
                var value = Expression.Variable(srcType, "v");
                return Expression.Block(typeof(void), new[] { value },
                    Guard(Expression.Block(typeof(void), Expression.Assign(value, read)), rethrowArgument: true),
                    Expression.IfThen(
                        Expression.Property(value, "HasValue"),
                        Guard(Assign(Converted(value)), rethrow)));
            }

            return Guard(Assign(Converted(read)), rethrow);
        }

        private static Expression Guard(Expression body, bool rethrowArgument)
        {
            var swallow = Expression.Catch(typeof(Exception), Expression.Empty());
            return rethrowArgument
                ? Expression.TryCatch(body,
                    Expression.Catch(typeof(ArgumentException), Expression.Rethrow(typeof(void))),
                    swallow)
                : Expression.TryCatch(body, swallow);
        }

        // Builds the expression that copies a source collection into a new List<T>, dictionary or
        // array. Returns null for other destination types.
        private static Expression? BuildCollectionCopy(Expression source, Type dstType)
        {
            if (dstType.IsArray)
            {
                var dstElem = dstType.GetElementType()!;
                var srcElem = GetSourceElementType(source.Type, dstElem);

                return srcElem != null && srcElem != dstElem
                    ? CallHelper(nameof(CopyArrayWithConvert), new[] { srcElem, dstElem },
                        AsType(source, typeof(IEnumerable<>).MakeGenericType(srcElem)),
                        ElementConverter(srcElem, dstElem))
                    : CallHelper(nameof(CopyArray), new[] { dstElem },
                        AsType(source, typeof(IEnumerable<>).MakeGenericType(dstElem)));
            }

            if (!dstType.IsGenericType)
                return null;

            var definition = dstType.GetGenericTypeDefinition();
            var dstArgs = dstType.GetGenericArguments();

            if (definition == typeof(List<>))
            {
                var dstElem = dstArgs[0];
                var srcElem = GetSourceElementType(source.Type, dstElem);

                return srcElem != null && srcElem != dstElem
                    ? CallHelper(nameof(CopyListWithConvert), new[] { srcElem, dstElem },
                        AsType(source, typeof(IEnumerable<>).MakeGenericType(srcElem)),
                        ElementConverter(srcElem, dstElem))
                    : CallHelper(nameof(CopyList), dstArgs,
                        AsType(source, typeof(IEnumerable<>).MakeGenericType(dstElem)));
            }

            if (definition == typeof(Dictionary<,>) || definition == typeof(IDictionary<,>))
            {
                var srcArgs = FindGenericInterface(source.Type, typeof(IDictionary<,>))?.GetGenericArguments();

                if (srcArgs != null && !srcArgs.SequenceEqual(dstArgs))
                {
                    return CallHelper(nameof(CopyDictionaryWithConvert),
                        new[] { srcArgs[0], srcArgs[1], dstArgs[0], dstArgs[1] },
                        AsType(source, typeof(IDictionary<,>).MakeGenericType(srcArgs)),
                        ElementConverter(srcArgs[0], dstArgs[0]),
                        ElementConverter(srcArgs[1], dstArgs[1]));
                }

                return CallHelper(nameof(CopyDictionary), dstArgs,
                    AsType(source, typeof(IDictionary<,>).MakeGenericType(dstArgs)));
            }

            return null;
        }

        private static Expression CallHelper(string helper, Type[] typeArguments, params Expression[] arguments)
        {
            var method = typeof(ValueMapper)
                .GetMethod(helper, BindingFlags.NonPublic | BindingFlags.Static)!
                .MakeGenericMethod(typeArguments);
            return Expression.Call(null, method, arguments);
        }

        private static Expression AsType(Expression source, Type type)
            => type.IsAssignableFrom(source.Type)
                ? (Expression)Expression.Convert(source, type)
                : Expression.TypeAs(source, type);

        // A Func<TSrc,TDst> constant used to convert each element of a collection
        private static Expression ElementConverter(Type srcType, Type dstType)
        {
            var converter = typeof(ValueMapper)
                .GetMethod(nameof(BuildElementConverter), BindingFlags.NonPublic | BindingFlags.Static)!
                .MakeGenericMethod(srcType, dstType)
                .Invoke(null, null);
            return Expression.Constant(converter, typeof(Func<,>).MakeGenericType(srcType, dstType));
        }

        // Elements follow the rules of an equivalent single property: nested objects are
        // deep-mapped, nested collections are copied, everything else is converted.
        private static Func<TSrc, TDst>? BuildElementConverter<TSrc, TDst>()
        {
            var srcType = typeof(TSrc);
            var dstType = typeof(TDst);

            if (srcType == dstType)
                return Converter<TSrc, TDst>.Convert;

            // Derived-to-base and boxing: keep the element, preserving its runtime type
            if (dstType.IsAssignableFrom(srcType))
                return x => (TDst)(object)x!;

            if (IsComplexType(srcType) && IsComplexType(dstType))
            {
                return (Func<TSrc, TDst>)typeof(ValueMapper)
                    .GetMethod(nameof(MapElement), BindingFlags.NonPublic | BindingFlags.Static)!
                    .MakeGenericMethod(srcType, dstType)
                    .CreateDelegate(typeof(Func<TSrc, TDst>));
            }

            if (IsCollection(srcType) && IsCollection(dstType))
            {
                var param = Expression.Parameter(srcType, "s");
                var copy = BuildCollectionCopy(param, dstType);
                if (copy != null)
                    return Expression.Lambda<Func<TSrc, TDst>>(copy, param).Compile();
            }

            return Converter<TSrc, TDst>.Convert;
        }

        // Deep-maps one collection element, honouring the same depth guard as nested properties
        private static TDst MapElement<TSrc, TDst>(TSrc source) where TDst : new()
        {
            if (source == null) return default!;
            if (TryResolveMapped(source, typeof(TDst), out var existing)) return (TDst)existing!;
            if (Nesting.Depth >= MaxMappingDepth) return default!;

            Nesting.Depth++;
            Nesting.ElementDepth++;
            try
            {
                // A flat hot pair runs no user code but the constructor, so it can use the second tier
                var hot = StaticMapper<TSrc, TDst>.ReusableDirect();
                var destination = hot != null
                    ? hot(source)
                    : CreateGuarded(StaticMapper<TSrc, TDst>.MapUnlessGenerated(null), source, null);
                RememberMapped(source, typeof(TDst), destination);
                return destination;
            }
            finally
            {
                Nesting.ElementDepth--;
                Nesting.Depth--;
            }
        }

        private static Type? GetEnumerableElementType(Type type)
            => FindGenericInterface(type, typeof(IEnumerable<>))?.GetGenericArguments()[0];

        // A dictionary only supplies elements to a collection of its own KeyValuePair type.
        // Otherwise the key type is reported, so the copy yields no data instead of null entries.
        private static Type? GetSourceElementType(Type sourceType, Type destinationElementType)
        {
            var element = GetEnumerableElementType(sourceType);
            return element != destinationElementType && FindGenericInterface(sourceType, typeof(IDictionary<,>)) != null
                ? sourceType.GetGenericArguments().FirstOrDefault() ?? element
                : element;
        }

        // Returns the type itself or the interface it implements that matches the definition
        private static Type? FindGenericInterface(Type type, Type definition)
            => new[] { type }.Concat(type.GetInterfaces())
                .FirstOrDefault(t => t.IsGenericType && t.GetGenericTypeDefinition() == definition);

        // Helper method to copy a list, always creating a new instance
        private static List<T> CopyList<T>(IEnumerable<T> source)
        {
            if (source == null)
                return null;
            return new List<T>(source);
        }

        // Helper method to copy a list while converting each element
        private static List<TDst> CopyListWithConvert<TSrc, TDst>(IEnumerable<TSrc> source, Func<TSrc, TDst>? convert)
        {
            if (source == null || convert == null) return new List<TDst>();
            var result = source.TryGetNonEnumeratedCount(out var count) ? new List<TDst>(count) : new List<TDst>();
            if (source.GetType() == typeof(List<TSrc>))
            {
                // Same enumeration rules, without the interface calls. Exact type only: a subclass
                // may define its own enumeration.
                foreach (var item in (List<TSrc>)source)
                    result.Add(convert(item));
            }
            else
            {
                foreach (var item in source)
                    result.Add(convert(item));
            }
            return result;
        }

        // Helper method to copy into a new array while converting each element
        private static TDst[] CopyArrayWithConvert<TSrc, TDst>(IEnumerable<TSrc> source, Func<TSrc, TDst>? convert)
        {
            if (source == null) return null!;
            if (source is TSrc[] array && convert != null)
            {
                var result = new TDst[array.Length];
                for (var i = 0; i < array.Length; i++)
                    result[i] = convert(array[i]);
                return result;
            }
            return CopyListWithConvert(source, convert).ToArray();
        }

        // Helper method to copy into a new dictionary while converting keys and values
        private static Dictionary<TDstKey, TDstValue> CopyDictionaryWithConvert<TSrcKey, TSrcValue, TDstKey, TDstValue>(
            IDictionary<TSrcKey, TSrcValue> source,
            Func<TSrcKey, TDstKey>? convertKey,
            Func<TSrcValue, TDstValue>? convertValue)
            where TDstKey : notnull
        {
            if (source == null) return null!;
            var result = new Dictionary<TDstKey, TDstValue>(source.Count);
            if (convertKey == null || convertValue == null) return result;
            // Keys that collide (or become null) after conversion cannot be represented: the
            // destination is left null rather than throwing or silently dropping entries
            foreach (var pair in source)
            {
                var key = convertKey(pair.Key);
                if (key == null || !result.TryAdd(key, convertValue(pair.Value)))
                    return null!;
            }
            return result;
        }

        // Helper method to copy an array into a new array instance
        private static T[] CopyArray<T>(IEnumerable<T> source)
        {
            if (source == null) return null;
            return source.ToArray();
        }

        // Helper method to copy a dictionary, always creating a new instance
        private static Dictionary<TKey, TValue> CopyDictionary<TKey, TValue>(IDictionary<TKey, TValue> source)
        {
            if (source == null)
                return null;
            return new Dictionary<TKey, TValue>(source);
        }

        // Builds a converter between two types using static generic caching
        internal static Func<TSource, TDest>? BuildConverter<TSource, TDest>()
        {
            Type srcType = typeof(TSource);
            Type dstType = typeof(TDest);

            // Identity converter for same types
            if (srcType == dstType)
            {
                return x => ((TDest)(object)x!)!;
            }

            // Handle nullable destination types
            Type? dstNullable = Nullable.GetUnderlyingType(dstType);
            if (dstNullable != null)
            {
                // Create an appropriate nullable wrapper
                return BuildNullableConverter<TSource, TDest>(dstNullable);
            }

            // Nullable source to non-nullable destination: convert the underlying value
            Type? srcNullable = Nullable.GetUnderlyingType(srcType);
            if (srcNullable != null)
            {
                return (Func<TSource, TDest>?)typeof(ValueMapper)
                    .GetMethod(nameof(BuildFromNullableConverter), BindingFlags.NonPublic | BindingFlags.Static)!
                    .MakeGenericMethod(srcNullable, typeof(TDest))
                    .Invoke(null, null);
            }

            // Handle special cases
            if (dstType.IsEnum && srcType == typeof(string))
            {
                // String to enum conversion
                return (TSource source) =>
                {
                    string? value = source as string;
                    if (string.IsNullOrEmpty(value))
                        return (TDest)Enum.ToObject(dstType, 0);
                    return (TDest)Enum.Parse(dstType, value, true);
                };
            }
            else if (dstType.IsEnum && IsNumeric(srcType))
            {
                // Numeric to enum conversion
                return (TSource source) =>
                {
                    if (source == null)
                        return default!;
                    return (TDest)Enum.ToObject(dstType, source);
                };
            }
            else if (srcType.IsEnum && dstType == typeof(string))
            {
                // Enum to string conversion
                return (TSource source) =>
                {
                    if (source == null)
                        return default!;
                    return (TDest)(object)source.ToString()!;
                };
            }
            else if (srcType == typeof(string) && dstType == typeof(Guid))
            {
                return (TSource source) =>
                {
                    string? value = source as string;
                    return (TDest)(object)(Guid.TryParse(value, out var g) ? g : Guid.Empty);
                };
            }
            else if (srcType == typeof(Guid) && dstType == typeof(string))
            {
                return (TSource source) =>
                {
                    if (source == null) return default!;
                    return (TDest)(object)source.ToString()!;
                };
            }
            else if (srcType == typeof(string) && dstType == typeof(TimeSpan))
            {
                return (TSource source) =>
                {
                    string? value = source as string;
                    return (TDest)(object)(TimeSpan.TryParse(value, out var ts) ? ts : TimeSpan.Zero);
                };
            }
            else if (srcType == typeof(TimeSpan) && dstType == typeof(string))
            {
                return (TSource source) =>
                {
                    if (source == null) return default!;
                    return (TDest)(object)source.ToString()!;
                };
            }
            else if ((IsNumeric(srcType) || srcType == typeof(string)) &&
                     (IsNumeric(dstType) || dstType == typeof(string)))
            {
                // Numeric or string conversion
                return BuildNumericOrStringConverter<TSource, TDest>();
            }

            // General conversion via Convert.ChangeType
            try
            {
                return BuildChangeTypeConverter<TSource, TDest>();
            }
            catch
            {
                return default!;
            }
        }

        // Builds a nullable converter
        private static Func<TSource, TDest> BuildNullableConverter<TSource, TDest>(Type underlyingType)
        {
            // Create a converter to the underlying type
            var method = typeof(ValueMapper).GetMethod(
                nameof(BuildNullableConverterInternal),
                BindingFlags.NonPublic | BindingFlags.Static);

            var genericMethod = method!.MakeGenericMethod(typeof(TSource), underlyingType);
            return (Func<TSource, TDest>)genericMethod.Invoke(null, null)!;
        }

        // Helper for building nullable converters
        private static Func<TSource, Nullable<TDest>> BuildNullableConverterInternal<TSource, TDest>()
            where TDest : struct
        {
            // Get a converter to the underlying type
            var innerConverter = Converter<TSource, TDest>.Convert;

            return x => x == null ? (TDest?)null : innerConverter!(x);
        }

        private static Func<TSource?, TDest>? BuildFromNullableConverter<TSource, TDest>()
            where TSource : struct
        {
            var innerConverter = Converter<TSource, TDest>.Convert;
            if (innerConverter == null)
                return null;

            return x => x.HasValue ? innerConverter(x.Value) : default!;
        }

        // Builds a numeric or string converter
        private static Func<TSource, TDest>? BuildNumericOrStringConverter<TSource, TDest>()
        {
            Type srcType = typeof(TSource);
            Type dstType = typeof(TDest);

            // Find the appropriate Convert method
            var methodName = "To" + dstType.Name;
            var method = typeof(Convert).GetMethod(methodName, new[] { srcType });

            if (method == null)
                return null;

            // Compile a typed delegate to avoid per-call MethodInfo.Invoke overhead.
            var param = Expression.Parameter(typeof(TSource), "s");
            var callExpr = Expression.Convert(Expression.Call(null, method, param), typeof(TDest));
            var defaultDest = Expression.Default(typeof(TDest));
            var tryCatch = Expression.TryCatch(callExpr, Expression.Catch(typeof(Exception), defaultDest));

            if (typeof(TSource).IsValueType)
            {
                return Expression.Lambda<Func<TSource, TDest>>(tryCatch, param).Compile();
            }
            else
            {
                var body = Expression.Condition(
                    Expression.ReferenceEqual(param, Expression.Constant(null, typeof(TSource))),
                    defaultDest,
                    tryCatch);
                return Expression.Lambda<Func<TSource, TDest>>(body, param).Compile();
            }
        }

        // Builds a general converter using Convert.ChangeType
        private static Func<TSource, TDest> BuildChangeTypeConverter<TSource, TDest>()
        {
            Type dstType = typeof(TDest);

            return (TSource source) =>
            {
                try
                {
                    if (source == null)
                        return default!;
                    return (TDest)Convert.ChangeType(source, dstType);
                }
                catch
                {
                    return default!;
                }
            };
        }

        // Helper for creating a converter
        private static Delegate CreateConverter(Type srcType, Type dstType)
        {
            // Use reflection to create a converter using our static generic Converter<,> class
            var method = typeof(ValueMapper).GetMethod(
                nameof(GetGenericConverter),
                BindingFlags.NonPublic | BindingFlags.Static);

            var genericMethod = method!.MakeGenericMethod(srcType, dstType);
            return (Delegate)genericMethod.Invoke(null, null)!;
        }

        // Helper to get a converter from the static generic cache
        private static Func<TSource, TDest>? GetGenericConverter<TSource, TDest>()
        {
            return Converter<TSource, TDest>.Convert;
        }

        private static PropertyInfo[] GetTypeProperties(Type t)
            => _propertyCache.GetOrAdd(t, _ => t
                .GetProperties(BindingFlags.Public | BindingFlags.Instance)
                .Where(p => p.GetIndexParameters().Length == 0)
                .ToArray());

        private static HashSet<string> GetTypeIgnored(Type t)
            => _typeIgnoredCache.GetOrAdd(t, _ => new HashSet<string>(
                   GetTypeProperties(t)
                   .Where(p => p.GetCustomAttribute<ValueMapperIgnoreAttribute>(true) != null)
                   .Select(p => p.Name)));

        private static bool IsNumeric(Type t)
        {
            if (t == null)
                return false;

            Type underlyingType = Nullable.GetUnderlyingType(t) ?? t;
            return NumericTypes.Contains(underlyingType);
        }

        private static bool IsNonNullable(Type t)
            => t != null && t.IsValueType && Nullable.GetUnderlyingType(t) == null;

        // Check if a type is a collection
        private static bool IsCollection(Type type)
        {
            if (type == typeof(string)) return false;

            return
                type.IsArray ||
                (type.IsGenericType && type.GetGenericTypeDefinition() == typeof(List<>)) ||
                typeof(System.Collections.IEnumerable).IsAssignableFrom(type);
        }

        // Check if a type is a complex object that needs deep mapping
        private static bool IsComplexType(Type type)
        {
            if (type == null) return false;

            // Handle nullable types
            Type underlyingType = Nullable.GetUnderlyingType(type) ?? type;

            // Skip primitive types, strings, and enums
            if (underlyingType.IsPrimitive ||
                underlyingType == typeof(string) ||
                underlyingType == typeof(DateTime) ||
                underlyingType == typeof(TimeSpan) ||
                underlyingType == typeof(DateTimeOffset) ||
                underlyingType == typeof(Guid) ||
                underlyingType == typeof(decimal) ||
                underlyingType.IsEnum)
            {
                return false;
            }

            // Skip collections
            if (IsCollection(type))
            {
                return false;
            }

            // Check if it's a class with properties and a parameterless constructor (required by Map<,>)
            return underlyingType.IsClass &&
                   underlyingType != typeof(object) &&
                   underlyingType.GetConstructor(Type.EmptyTypes) != null &&
                   GetTypeProperties(underlyingType).Length > 0;
        }

        // Deep-copies a same-type complex nested property by creating a new instance and
        // applying the mapping delegate directly, bypassing the same-type reference fast-path
        // in the public Map<T,T> method.
        private static TDst MapComplexSameType<TDst>(TDst source) where TDst : new()
        {
            if (source == null) return default!;
            var dst = new TDst();
            StaticMapper<TDst, TDst>.GetMap()(source, dst, null);
            return dst;
        }

        // Deep-maps a nested object of a different type, honouring the depth guard on cyclic graphs
        private static TDst MapNested<TSrc, TDst>(TSrc source) where TDst : new()
        {
            if (source == null) return default!;
            if (Nesting.ElementDepth > 0 && TryResolveMapped(source, typeof(TDst), out var existing)) return (TDst)existing!;
            if (Nesting.Depth >= MaxMappingDepth) return default!;

            Nesting.Depth++;
            try
            {
                var destination = Map<TSrc, TDst>(source);
                if (Nesting.ElementDepth > 0)
                    RememberMapped(source, typeof(TDst), destination!);
                return destination;
            }
            finally
            {
                Nesting.Depth--;
            }
        }
    }

    /// <summary>
    /// Diagnostic result from ValueMapper.GetMappingReport showing which destination
    /// properties are mapped, ignored, or have no matching source property.
    /// </summary>
    public sealed class MappingReport
    {
        /// <summary>Writable destination properties that have a matching source property.</summary>
        public IReadOnlyList<string> MappedProperties { get; }
        /// <summary>Destination properties excluded from mapping.</summary>
        public IReadOnlyList<string> IgnoredProperties { get; }
        /// <summary>Writable destination properties with no matching source property.</summary>
        public IReadOnlyList<string> UnmappedProperties { get; }

        internal MappingReport(IReadOnlyList<string> mapped, IReadOnlyList<string> ignored, IReadOnlyList<string> unmapped)
        {
            MappedProperties = mapped;
            IgnoredProperties = ignored;
            UnmappedProperties = unmapped;
        }
    }
}
// Internal implementation detail - hidden from API


