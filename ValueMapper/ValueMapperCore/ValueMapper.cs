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
        public static volatile Action<TSource, TDestination, ISet<string>?> Map;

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
            Map = ValueMapper.BuildMap<TSource, TDestination>();
            _builtVersion = Volatile.Read(ref ValueMapper._globalCacheVersion);
        }

        // Called by ValueMapper.Clear to mark this mapper as cleared.
        // Acquires _syncRoot so that the flag write cannot fall inside GetMap()'s
        // rebuild window (between Map= assignment and _isCleared=false reset).
        public static void MarkCleared()
        {
            lock (_syncRoot)
            {
                _isCleared = true;
            }
        }

        // Gets the map, rebuilding if Clear<TSrc,TDst>() or ClearCaches() was called.
        // Double-checked locking: volatile reads are safe; the lock prevents concurrent rebuilds.
        public static Action<TSource, TDestination, ISet<string>?> GetMap()
        {
            if (_isCleared || _builtVersion != Volatile.Read(ref ValueMapper._globalCacheVersion))
            {
                lock (_syncRoot)
                {
                    int currentVersion = Volatile.Read(ref ValueMapper._globalCacheVersion);
                    if (_isCleared || _builtVersion != currentVersion)
                    {
                        Map = ValueMapper.BuildMap<TSource, TDestination>();
                        _isCleared = false;
                        _builtVersion = currentVersion;
                    }
                }
            }

            return Map;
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
    public static class ValueMapper
    {
        // Struct to avoid allocating for property mappings
        private struct MappingEntry<TSrc, TDst>
        {
            public readonly Delegate Getter;
            public readonly Delegate Setter;
            public readonly string Name;
            public readonly Type DestType;
            public readonly bool IsNullable;
            // Set when a null source value must leave the destination property untouched
            public Func<TSrc, bool>? HasValue;

            public MappingEntry(string name, Delegate getter, Delegate setter, Type destType, bool isNullable)
            {
                Name = name;
                Getter = getter;
                Setter = setter;
                DestType = destType;
                IsNullable = isNullable;
                HasValue = null;
            }
        }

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
        private const int MAX_DEGREE_OF_PARALLELISM = 8;

        // Circular-reference / depth guard. ThreadStatic so concurrent mappings
        // on different threads never share depth state.
        [ThreadStatic]
        private static int _mappingDepth;

        // Cycle guard for collection elements (per thread, so parallel MapList items are
        // independent): the (source, destination type) pairs on the current mapping path, and
        // the objects already mapped by the current root operation.
        [ThreadStatic]
        private static List<(object? Source, Type Destination)>? _mappingPath;
        [ThreadStatic]
        private static Dictionary<Type, Dictionary<object, object>>? _mappedObjects;
        [ThreadStatic]
        private static int _elementDepth;

        /// <summary>
        /// Maximum recursion depth for deep (nested-object) mapping before the nested
        /// property is mapped to null. Prevents StackOverflowException on cyclic graphs.
        /// Default is 32. Set before calling Map to adjust for deeply nested models.
        /// </summary>
        public static int MaxMappingDepth { get; set; } = 32;

        /// <summary>
        /// Fast-path for mapping objects of the same type - zero overhead
        /// </summary>
        public static T Map<T>(T source) => source;

        /// <summary>
        /// Maps a single source object to a new destination object
        /// </summary>
        public static TDestination Map<TSource, TDestination>(TSource source, ISet<string>? ignoredProperties = null)
            where TDestination : new()
        {
            if (source == null) throw new ArgumentNullException(nameof(source));

            // Fast path for identical types when semantics allow
            if (typeof(TSource) == typeof(TDestination) && (ignoredProperties == null || ignoredProperties.Count == 0))
            {
                return (TDestination)(object)source;
            }

            // Get mapping function from static cache - guaranteed thread-safe initialization
            var mapFunc = StaticMapper<TSource, TDestination>.GetMap();

            var dest = new TDestination();
            mapFunc(source, dest, ignoredProperties);
            return dest;
        }

        /// <summary>
        /// Maps a single source object to a new destination object, then invokes afterMap on the result.
        /// </summary>
        public static TDestination Map<TSource, TDestination>(TSource source, Action<TSource, TDestination> afterMap, ISet<string>? ignoredProperties = null)
            where TDestination : new()
        {
            var dest = Map<TSource, TDestination>(source, ignoredProperties);
            afterMap?.Invoke(source, dest);
            return dest;
        }

        /// <summary>
        /// Attempts to map a source object to a destination object without throwing.
        /// Returns true and sets destination on success; returns false and sets destination to default on failure.
        /// </summary>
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
        /// Maps source properties onto an existing destination instance without constructing a new one.
        /// Returns the same destination reference for fluent chaining.
        /// </summary>
        public static TDestination MapToExisting<TSource, TDestination>(TSource source, TDestination destination, ISet<string> ignoredProperties = null)
            where TDestination : new()
        {
            if (source == null) throw new ArgumentNullException(nameof(source));
            if (destination == null) throw new ArgumentNullException(nameof(destination));
            StaticMapper<TSource, TDestination>.GetMap()(source, destination, ignoredProperties);
            return destination;
        }

        /// <summary>
        /// Maps a collection of source objects to a list of destination objects
        /// </summary>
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
            var mapFunc = StaticMapper<TSource, TDestination>.GetMap();

            // For small lists, use sequential processing
            if (array.Length < PARALLEL_THRESHOLD)
            {
                int idx = 0;
                foreach (var item in array)
                {
                    if (!typeof(TSource).IsValueType && item == null)
                        throw new ArgumentNullException(nameof(list), $"Item at index {idx} is null.");
                    var dest = new TDestination();
                    mapFunc(item, dest, ignoredProperties);
                    result.Add(dest);
                    idx++;
                }
                return result;
            }

            // For larger lists, use optimized parallel processing with custom partitioning
            // Using a partitioner that respects order
            var destinations = new TDestination[array.Length];

            try
            {
                Parallel.For(0, array.Length,
                    new ParallelOptions { MaxDegreeOfParallelism = Math.Min(Environment.ProcessorCount, MAX_DEGREE_OF_PARALLELISM) },
                    i => {
                        if (!typeof(TSource).IsValueType && array[i] == null)
                            throw new ArgumentNullException(nameof(list), $"Item at index {i} is null.");
                        destinations[i] = new TDestination();
                        mapFunc(array[i], destinations[i], ignoredProperties);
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
        /// Maps source items and appends them to an existing destination list.
        /// Existing items in the destination list are preserved.
        /// </summary>
        public static void MapToExistingList<TSource, TDestination>(IEnumerable<TSource> source, List<TDestination> destination, ISet<string>? ignoredProperties = null)
            where TDestination : new()
        {
            if (source == null) throw new ArgumentNullException(nameof(source));
            if (destination == null) throw new ArgumentNullException(nameof(destination));

            var mapFunc = StaticMapper<TSource, TDestination>.GetMap();
            foreach (var item in source)
            {
                var dest = new TDestination();
                mapFunc(item, dest, ignoredProperties);
                destination.Add(dest);
            }
        }

        /// Maps a collection of source objects, invoking afterMap on each destination object after automatic mapping.
        /// </summary>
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

        /// Maps a collection of source objects to a TDestination[] array.
        /// Avoids the extra allocation incurred by MapList + ToArray().
        /// </summary>
        public static TDestination[] MapToArray<TSource, TDestination>(IEnumerable<TSource> source, ISet<string>? ignoredProperties = null)
            where TDestination : new()
        {
            if (source == null) throw new ArgumentNullException(nameof(source));

            var array = source as TSource[] ?? source.ToArray();
            var result = new TDestination[array.Length];

            var mapFunc = StaticMapper<TSource, TDestination>.GetMap();

            // Null items behave as in MapList: preserved when it would return the source
            // references, otherwise rejected with the item index.
            bool keepNulls = typeof(TSource) == typeof(TDestination) &&
                             (ignoredProperties == null || ignoredProperties.Count == 0);

            void MapItem(int i)
            {
                if (!typeof(TSource).IsValueType && array[i] == null)
                {
                    if (keepNulls) return;
                    throw new ArgumentNullException(nameof(source), $"Item at index {i} is null.");
                }
                result[i] = new TDestination();
                mapFunc(array[i], result[i], ignoredProperties);
            }

            if (array.Length < PARALLEL_THRESHOLD)
            {
                for (int i = 0; i < array.Length; i++)
                    MapItem(i);
                return result;
            }

            try
            {
                Parallel.For(0, array.Length,
                    new ParallelOptions { MaxDegreeOfParallelism = Math.Min(Environment.ProcessorCount, MAX_DEGREE_OF_PARALLELISM) },
                    MapItem);
            }
            catch (AggregateException ae)
            {
                System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(ae.Flatten().InnerExceptions[0]).Throw();
            }

            return result;
        }

        /// <summary>
        /// Pre-warms the mapping cache for a specific TSource/TDestination pair
        /// </summary>
        public static void PreWarmMapping<TSource, TDestination>()
            where TDestination : new()
        {
            StaticMapper<TSource, TDestination>.GetMap();
        }

        /// <summary>
        /// Clears the mapping cache for a specific TSource/TDestination pair
        /// </summary>
        public static void Clear<TSource, TDestination>() where TDestination : new()
        {
            StaticMapper<TSource, TDestination>.MarkCleared();
        }

        /// <summary>
        /// Clears all caches (property, ignored properties)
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
        /// Returns a diagnostic report of which destination properties will be mapped,
        /// ignored, or have no matching source property.
        /// </summary>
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

            // Use array for faster iteration
            var mappings = new List<MappingEntry<TSource, TDestination>>();

            foreach (var dst in dstProps)
            {
                if (alwaysIgnore.Contains(dst.Name) || !dst.CanWrite)
                    continue;

                // Determine source property
                PropertyInfo? src = null;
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

                if (src == null)
                    continue;

                // Create strongly-typed getter and setter with appropriate conversion
                var srcType = src.PropertyType;
                var dstType = dst.PropertyType;

                // Special case for string to enum mapping
                if (dstType.IsEnum && srcType == typeof(string))
                {
                    // Create a getter for the source string property
                    var srcParam = Expression.Parameter(typeof(TSource), "s");
                    var srcPropExpr = Expression.Property(srcParam, src);
                    var getterExpr = Expression.Lambda<Func<TSource, string>>(srcPropExpr, srcParam);
                    var getter = getterExpr.Compile();

                    // Create a setter for the destination enum property
                    var dstParam = Expression.Parameter(typeof(TDestination), "d");
                    var valParam = Expression.Parameter(typeof(object), "v");
                    var setterExpr = Expression.Lambda<Action<TDestination, object>>(
                        Expression.Call(
                            dstParam,
                            dst.GetSetMethod(true)!,
                            Expression.Convert(valParam, dstType)
                        ),
                        dstParam,
                        valParam
                    );
                    var setter = setterExpr.Compile();

                    // Create a function that converts string to enum and handles exceptions
                    Func<TSource, object> convertingGetter = source =>
                    {
                        string value = getter(source);

                        if (string.IsNullOrEmpty(value))
                            return Enum.ToObject(dstType, 0); // Default enum value

                        // This will throw ArgumentException for invalid values
                        return Enum.Parse(dstType, value, true);
                    };

                    // Add the mapping entry
                    mappings.Add(new MappingEntry<TSource, TDestination>(
                        dst.Name,
                        convertingGetter,
                        setter,
                        dstType,
                        false
                    ));

                    continue; // Skip the normal conversion process for this property
                }

                // Special case for collections
                if (IsCollection(srcType) && IsCollection(dstType))
                {
                    // Handle List<T> by creating a new instance and copying items
                    var mapping1 = CreateCollectionMapping<TSource, TDestination>(dst.Name, src, dst, srcType, dstType);
                    if (mapping1.Getter != null && mapping1.Setter != null)
                    {
                        mappings.Add(mapping1);
                        continue;
                    }
                }

                // Check if this is a complex object that needs deep mapping.
                // Same-type pairs are also deep-mapped; skipping them causes a delegate type
                // mismatch in InvokeMappingObject (Func<TSrc,T> vs Func<TSrc,object>) that
                // is silently swallowed, leaving the destination property always null.
                if (IsComplexType(srcType) && IsComplexType(dstType))
                {
                    // Create deep mapping for complex objects
                    var deepMapping = CreateDeepMapping<TSource, TDestination>(dst.Name, src, dst, srcType, dstType);
                    if (deepMapping.Getter != null && deepMapping.Setter != null)
                    {
                        mappings.Add(deepMapping);
                        continue;
                    }
                }

                // Normal property mapping
                var converter = CreateConverter(srcType, dstType);
                if (converter == null)
                    continue;

                // Compile getter
                var parSrc = Expression.Parameter(typeof(TSource), "s");
                var propExpr = Expression.Property(parSrc, src);

                // Compile setter
                var parDst = Expression.Parameter(typeof(TDestination), "d");
                var parVal = Expression.Parameter(dstType, "v");
                var setterCall = Expression.Call(parDst, dst.GetSetMethod(true)!, parVal);

                // Get or create the conversion function
                var isNullable = !IsNonNullable(dstType);

                // Create strongly-typed property mapping via dynamic delegate creation
                var mapping = CreatePropertyMapping<TSource, TDestination>(
                    dst.Name,
                    src,
                    dst,
                    srcType,
                    dstType,
                    parSrc,
                    propExpr,
                    parDst,
                    parVal,
                    setterCall,
                    converter,
                    isNullable
                );

                if (Nullable.GetUnderlyingType(srcType) != null && IsNonNullable(dstType))
                {
                    mapping.HasValue = Expression.Lambda<Func<TSource, bool>>(
                        Expression.Property(propExpr, "HasValue"), parSrc).Compile();
                }

                mappings.Add(mapping);
            }

            // Convert to array for faster iteration
            var mappingsArray = mappings.ToArray();

            Action<TSource, TDestination, ISet<string>?> map = (source, dest, ignored) =>
            {
                for (int i = 0; i < mappingsArray.Length; i++)
                {
                    ref readonly var mapping = ref mappingsArray[i];

                    if (ignored != null && ignored.Contains(mapping.Name))
                        continue;

                    if (mapping.HasValue != null)
                    {
                        // Source getter failures are treated as in the invoke methods below
                        try
                        {
                            if (!mapping.HasValue(source))
                                continue;
                        }
                        catch (ArgumentException) { throw; }
                        catch { continue; }
                    }

                    // Use type-specific delegates to avoid boxing/unboxing
                    InvokeMapping(mapping, source, dest);
                }
            };

            // Flat mappings cannot take part in a cycle and are left untracked
            if (typeof(TSource).IsValueType || !srcProps.Values.Any(p => IsComplexType(p.PropertyType) || IsCollection(p.PropertyType)))
                return map;

            return (source, dest, ignored) =>
            {
                var path = _mappingPath ??= new List<(object? Source, Type Destination)>();
                path.Add((source, typeof(TDestination)));
                try
                {
                    map(source, dest, ignored);
                }
                finally
                {
                    path.RemoveAt(path.Count - 1);
                    if (path.Count == 0)
                        _mappedObjects = null;
                }
            };
        }

        // Inside collection elements, a source that is already being mapped to the same type
        // resolves to null (cutting the cycle), and one already mapped reuses that instance.
        // Without this, back-references through collections grow exponentially.
        private static bool TryResolveMapped(object source, Type destinationType, out object? destination)
        {
            destination = null;
            if (_mappingPath != null)
            {
                foreach (var entry in _mappingPath)
                {
                    if (ReferenceEquals(entry.Source, source) && entry.Destination == destinationType)
                        return true;
                }
            }

            return _mappedObjects != null &&
                   _mappedObjects.TryGetValue(destinationType, out var mapped) &&
                   mapped.TryGetValue(source, out destination);
        }

        private static void RememberMapped(object source, Type destinationType, object destination)
        {
            // Only meaningful below a tracked root, which also releases the references
            if (_mappingPath == null || _mappingPath.Count == 0)
                return;

            _mappedObjects ??= new Dictionary<Type, Dictionary<object, object>>();
            if (!_mappedObjects.TryGetValue(destinationType, out var mapped))
                _mappedObjects[destinationType] = mapped = new Dictionary<object, object>(ReferenceEqualityComparer.Instance);
            mapped[source] = destination;
        }

        // Create mapping for collection properties
        private static MappingEntry<TSource, TDestination> CreateCollectionMapping<TSource, TDestination>(
            string name, PropertyInfo srcProp, PropertyInfo dstProp, Type srcType, Type dstType)
        {
            // List<T>, Dictionary<TKey,TValue> and arrays are copied into new instances
            var srcParam = Expression.Parameter(typeof(TSource), "s");
            var copy = BuildCollectionCopy(Expression.Property(srcParam, srcProp), dstType);
            if (copy != null)
            {
                var getter = Expression.Lambda<Func<TSource, object>>(
                    Expression.Convert(copy, typeof(object)), srcParam).Compile();

                var dstParam = Expression.Parameter(typeof(TDestination), "d");
                var valueParam = Expression.Parameter(typeof(object), "v");
                var setter = Expression.Lambda<Action<TDestination, object>>(
                    Expression.Call(dstParam, dstProp.GetSetMethod(true)!,
                        Expression.Convert(valueParam, dstType)),
                    dstParam, valueParam).Compile();

                return new MappingEntry<TSource, TDestination>(name, getter, setter, dstType, true);
            }

            // For other collection types, copy the reference
            var srcParamDirect = Expression.Parameter(typeof(TSource), "s");
            var srcPropExprDirect = Expression.Property(srcParamDirect, srcProp);

            var getterExprDirect = Expression.Lambda<Func<TSource, object>>(
                Expression.Convert(srcPropExprDirect, typeof(object)),
                srcParamDirect
            );
            var getterDirect = getterExprDirect.Compile();

            // Create a setter that assigns the collection reference
            var dstParamDirect = Expression.Parameter(typeof(TDestination), "d");
            var valueParamDirect = Expression.Parameter(typeof(object), "v");
            var setterExprDirect = Expression.Lambda<Action<TDestination, object>>(
                Expression.Call(
                    dstParamDirect,
                    dstProp.GetSetMethod(true)!,
                    Expression.Convert(valueParamDirect, dstType)
                ),
                dstParamDirect, valueParamDirect
            );
            var setterDirect = setterExprDirect.Compile();

            return new MappingEntry<TSource, TDestination>(
                name, getterDirect, setterDirect, dstType, true);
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
                    ? CallCopy(nameof(CopyArrayWithConvert), new[] { srcElem, dstElem },
                        AsType(source, typeof(IEnumerable<>).MakeGenericType(srcElem)),
                        ElementConverter(srcElem, dstElem))
                    : CallCopy(nameof(CopyArray), new[] { dstElem },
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
                    ? CallCopy(nameof(CopyListWithConvert), new[] { srcElem, dstElem },
                        AsType(source, typeof(IEnumerable<>).MakeGenericType(srcElem)),
                        ElementConverter(srcElem, dstElem))
                    : CallCopy(nameof(CopyList), dstArgs,
                        AsType(source, typeof(IEnumerable<>).MakeGenericType(dstElem)));
            }

            if (definition == typeof(Dictionary<,>) || definition == typeof(IDictionary<,>))
            {
                var srcArgs = FindGenericInterface(source.Type, typeof(IDictionary<,>))?.GetGenericArguments();

                if (srcArgs != null && !srcArgs.SequenceEqual(dstArgs))
                {
                    return CallCopy(nameof(CopyDictionaryWithConvert),
                        new[] { srcArgs[0], srcArgs[1], dstArgs[0], dstArgs[1] },
                        AsType(source, typeof(IDictionary<,>).MakeGenericType(srcArgs)),
                        ElementConverter(srcArgs[0], dstArgs[0]),
                        ElementConverter(srcArgs[1], dstArgs[1]));
                }

                return CallCopy(nameof(CopyDictionary), dstArgs,
                    AsType(source, typeof(IDictionary<,>).MakeGenericType(dstArgs)));
            }

            return null;
        }

        private static Expression CallCopy(string helper, Type[] typeArguments, params Expression[] arguments)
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
            if (_mappingDepth >= MaxMappingDepth) return default!;

            _mappingDepth++;
            _elementDepth++;
            try
            {
                var destination = new TDst();
                StaticMapper<TSrc, TDst>.GetMap()(source, destination, null);
                RememberMapped(source, typeof(TDst), destination);
                return destination;
            }
            finally
            {
                _elementDepth--;
                _mappingDepth--;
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
            var result = new List<TDst>();
            if (source == null || convert == null) return result;
            foreach (var item in source)
                result.Add(convert(item));
            return result;
        }

        // Helper method to copy into a new array while converting each element
        private static TDst[] CopyArrayWithConvert<TSrc, TDst>(IEnumerable<TSrc> source, Func<TSrc, TDst>? convert)
        {
            if (source == null) return null!;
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
            return new List<T>(source).ToArray();
        }

        // Helper method to copy a dictionary, always creating a new instance
        private static Dictionary<TKey, TValue> CopyDictionary<TKey, TValue>(IDictionary<TKey, TValue> source)
        {
            if (source == null)
                return null;
            return new Dictionary<TKey, TValue>(source);
        }

        // Helper method to invoke the mapping delegates with their correct types
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        private static void InvokeMapping<TSource, TDestination>(
            in MappingEntry<TSource, TDestination> mapping,
            TSource source,
            TDestination dest)
        {
            // Nullable<T>: TypeCode.Object but getter is typed Func<TSrc,T?> not Func<TSrc,object>.
            // Generic delegates are invariant so the cast in InvokeMappingObject would fail.
            // Use DynamicInvoke which works regardless of the concrete delegate type.
            if (Nullable.GetUnderlyingType(mapping.DestType) != null)
            {
                InvokeMappingNullable(mapping, source, dest);
                return;
            }

            // For enums and complex types, use the object-based mapping
            if (mapping.DestType.IsEnum || Type.GetTypeCode(mapping.DestType) == TypeCode.Object)
            {
                InvokeMappingObject(mapping, source, dest);
                return;
            }

            // For primitive types, use type-specific mapping
            switch (Type.GetTypeCode(mapping.DestType))
            {
                case TypeCode.Boolean:
                    InvokeMappingTyped<TSource, TDestination, bool>(mapping, source, dest);
                    break;
                case TypeCode.Byte:
                    InvokeMappingTyped<TSource, TDestination, byte>(mapping, source, dest);
                    break;
                case TypeCode.Char:
                    InvokeMappingTyped<TSource, TDestination, char>(mapping, source, dest);
                    break;
                case TypeCode.DateTime:
                    InvokeMappingTyped<TSource, TDestination, DateTime>(mapping, source, dest);
                    break;
                case TypeCode.Decimal:
                    InvokeMappingTyped<TSource, TDestination, decimal>(mapping, source, dest);
                    break;
                case TypeCode.Double:
                    InvokeMappingTyped<TSource, TDestination, double>(mapping, source, dest);
                    break;
                case TypeCode.Int16:
                    InvokeMappingTyped<TSource, TDestination, short>(mapping, source, dest);
                    break;
                case TypeCode.Int32:
                    InvokeMappingTyped<TSource, TDestination, int>(mapping, source, dest);
                    break;
                case TypeCode.Int64:
                    InvokeMappingTyped<TSource, TDestination, long>(mapping, source, dest);
                    break;
                case TypeCode.SByte:
                    InvokeMappingTyped<TSource, TDestination, sbyte>(mapping, source, dest);
                    break;
                case TypeCode.Single:
                    InvokeMappingTyped<TSource, TDestination, float>(mapping, source, dest);
                    break;
                case TypeCode.String:
                    InvokeMappingTyped<TSource, TDestination, string>(mapping, source, dest);
                    break;
                case TypeCode.UInt16:
                    InvokeMappingTyped<TSource, TDestination, ushort>(mapping, source, dest);
                    break;
                case TypeCode.UInt32:
                    InvokeMappingTyped<TSource, TDestination, uint>(mapping, source, dest);
                    break;
                case TypeCode.UInt64:
                    InvokeMappingTyped<TSource, TDestination, ulong>(mapping, source, dest);
                    break;
                default:
                    // For all other types, use the object-based mapping
                    InvokeMappingObject(mapping, source, dest);
                    break;
            }
        }

        // Typed mapping for primitive types to avoid boxing
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        private static void InvokeMappingTyped<TSource, TDestination, T>(
            in MappingEntry<TSource, TDestination> mapping,
            TSource source,
            TDestination dest)
        {
            try
            {
                var getter = (Func<TSource, T>)mapping.Getter;
                var value = getter(source);

                // Skip null values for non-nullable destination types
                if (value == null && !mapping.IsNullable)
                    return;

                var setter = (Action<TDestination, T>)mapping.Setter;
                setter(dest, value!);
            }
            catch (ArgumentException)
            {
                // Rethrow ArgumentException (needed for enum conversion)
                throw;
            }
            catch
            {
                // Silently fail on other conversion errors
            }
        }

        // Object-based mapping for complex types
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        private static void InvokeMappingObject<TSource, TDestination>(
            in MappingEntry<TSource, TDestination> mapping,
            TSource source,
            TDestination dest)
        {
            try
            {
                object? value;
                // For value-type destinations (e.g. Guid, TimeSpan, enums), a getter typed to the
                // value type cannot be cast to Func<TSource,object>.
                // Use DynamicInvoke to retrieve and box the value.
                if (mapping.DestType.IsValueType && !(mapping.Getter is Func<TSource, object>))
                {
                    value = mapping.Getter.DynamicInvoke(source);
                    if (value == null && !mapping.IsNullable)
                        return;
                    mapping.Setter.DynamicInvoke(dest, value);
                    return;
                }

                var getter = (Func<TSource, object>)mapping.Getter;
                value = getter(source);

                // Skip null values for non-nullable destination types
                if (value == null && !mapping.IsNullable)
                    return;

                var setter = (Action<TDestination, object>)mapping.Setter;
                setter(dest, value!);
            }
            catch (ArgumentException)
            {
                // Rethrow ArgumentException (needed for enum conversion)
                throw;
            }
            catch
            {
                // Silently fail on other conversion errors
            }
        }

        // Nullable<T> mapping: DynamicInvoke works with any delegate type, bypassing invariance issues.
        private static void InvokeMappingNullable<TSource, TDestination>(
            in MappingEntry<TSource, TDestination> mapping,
            TSource source,
            TDestination dest)
        {
            try
            {
                var value = mapping.Getter.DynamicInvoke(source);
                if (value == null && !mapping.IsNullable)
                    return;
                mapping.Setter.DynamicInvoke(dest, value);
            }
            catch (System.Reflection.TargetInvocationException tie) when (tie.InnerException is ArgumentException)
            {
                throw tie.InnerException;
            }
            catch (ArgumentException) { throw; }
            catch { }
        }

        // Creates a strongly-typed property mapping
        private static MappingEntry<TSource, TDestination> CreatePropertyMapping<TSource, TDestination>(
            string name,
            PropertyInfo src,
            PropertyInfo dst,
            Type srcType,
            Type dstType,
            ParameterExpression parSrc,
            MemberExpression propExpr,
            ParameterExpression parDst,
            ParameterExpression parVal,
            MethodCallExpression setterCall,
            Delegate converter,
            bool isNullable)
        {
            Delegate getter;
            Delegate setter;

            // Try to create a strongly-typed mapping with conversion
            if (srcType == dstType)
            {
                // No conversion needed, direct property mapping
                var getterExpr = Expression.Lambda(
                    Expression.GetFuncType(typeof(TSource), dstType),
                    propExpr,
                    parSrc);

                var setterExpr = Expression.Lambda(
                    Expression.GetActionType(typeof(TDestination), dstType),
                    setterCall,
                    parDst,
                    parVal);

                getter = getterExpr.Compile();
                setter = setterExpr.Compile();
            }
            else
            {
                // Need conversion, we'll handle it through our cached converters
                var getterExpr = Expression.Lambda(
                    Expression.GetFuncType(typeof(TSource), srcType),
                    propExpr,
                    parSrc);

                var getterTyped = getterExpr.Compile();

                // Create a getter that applies the conversion
                var getterMethod = typeof(ValueMapper).GetMethod(nameof(CreateConvertingGetter),
                    BindingFlags.NonPublic | BindingFlags.Static);

                var genericGetterMethod = getterMethod!.MakeGenericMethod(
                    typeof(TSource), srcType, dstType);

                getter = (Delegate)genericGetterMethod.Invoke(null, new object[] { getterTyped, converter })!;

                // Create the setter
                var setterExpr = Expression.Lambda(
                    Expression.GetActionType(typeof(TDestination), dstType),
                    setterCall,
                    parDst,
                    parVal);

                setter = setterExpr.Compile();
            }

            return new MappingEntry<TSource, TDestination>(
                name, getter, setter, dstType, isNullable);
        }

        // Creates a getter that applies a conversion function
        private static Func<TSource, TDest> CreateConvertingGetter<TSource, TSourceProp, TDest>(
            Func<TSource, TSourceProp> getter,
            Delegate converter)
        {
            var typedConverter = (Func<TSourceProp, TDest>)converter;
            return source => typedConverter(getter(source));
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

        // Create deep mapping for complex nested objects
        private static MappingEntry<TSource, TDestination> CreateDeepMapping<TSource, TDestination>(
            string name, PropertyInfo srcProp, PropertyInfo dstProp, Type srcType, Type dstType)
        {
            // Create a getter that retrieves the source object
            var srcParam = Expression.Parameter(typeof(TSource), "s");
            var srcPropExpr = Expression.Property(srcParam, srcProp);

            MethodInfo? mapMethod;
            bool sameType = srcType == dstType;

            if (sameType)
            {
                // When src and dst property types are identical, the public Map<T,T> would hit
                // the same-type reference fast-path. Use MapComplexSameType<T> instead to get
                // a genuine new instance with all properties copied.
                mapMethod = typeof(ValueMapper)
                    .GetMethod(nameof(MapComplexSameType), BindingFlags.NonPublic | BindingFlags.Static)
                    ?.MakeGenericMethod(srcType);
            }
            else
            {
                mapMethod = typeof(ValueMapper).GetMethods(BindingFlags.Public | BindingFlags.Static)
                    .Where(m => m.Name == nameof(Map) &&
                               m.IsGenericMethodDefinition &&
                               m.GetGenericArguments().Length == 2 &&
                               m.GetParameters().Length == 2)
                    .FirstOrDefault()?.MakeGenericMethod(srcType, dstType);
            }

            if (mapMethod == null)
            {
                return new MappingEntry<TSource, TDestination>(name, null!, null!, dstType, true);
            }

            Func<TSource, object> getter;

            if (sameType)
            {
                // For same-type properties, use an expression tree to call MapComplexSameType<T>.
                // No depth guard is needed because MapComplexSameType creates a fresh instance
                // and SharedAddress-style types have no cyclic properties.
                var nullObj = Expression.Constant(null, typeof(object));
                var mapCallExpr = Expression.Convert(
                    Expression.Call(null, mapMethod, new Expression[] { srcPropExpr }),
                    typeof(object));

                Expression getterBody;
                if (srcType.IsValueType)
                {
                    getterBody = Expression.TryCatch(
                        mapCallExpr,
                        Expression.Catch(typeof(Exception), nullObj));
                }
                else
                {
                    getterBody = Expression.Condition(
                        Expression.ReferenceEqual(srcPropExpr, Expression.Constant(null, srcType)),
                        nullObj,
                        Expression.TryCatch(mapCallExpr, Expression.Catch(typeof(Exception), nullObj)));
                }

                getter = Expression.Lambda<Func<TSource, object>>(getterBody, srcParam).Compile();
            }
            else
            {
                // For cross-type properties, use a reflection-based lambda with depth guard
                // to prevent stack overflow on cyclic object graphs.
                var capturedMethod = mapMethod;
                getter = source =>
                {
                    try
                    {
                        var sourceValue = srcProp.GetValue(source);
                        if (sourceValue == null)
                            return null!;

                        if (_elementDepth > 0 && TryResolveMapped(sourceValue, dstType, out var existing))
                            return existing!;

                        if (_mappingDepth >= MaxMappingDepth)
                            return null!;

                        _mappingDepth++;
                        try
                        {
                            var mapped = capturedMethod.Invoke(null, new object[] { sourceValue, null! })!;
                            if (_elementDepth > 0)
                                RememberMapped(sourceValue, dstType, mapped);
                            return mapped;
                        }
                        finally
                        {
                            _mappingDepth--;
                        }
                    }
                    catch
                    {
                        return null!;
                    }
                };
            }

            // Create setter for the destination property
            var dstParam = Expression.Parameter(typeof(TDestination), "d");
            var valueParam = Expression.Parameter(typeof(object), "v");
            var setterExpr = Expression.Lambda<Action<TDestination, object>>(
                Expression.Call(
                    dstParam,
                    dstProp.GetSetMethod(true)!,
                    Expression.Convert(valueParam, dstType)
                ),
                dstParam, valueParam
            );
            var setter = setterExpr.Compile();

            return new MappingEntry<TSource, TDestination>(name, getter, setter, dstType, true);
        }
    }

    /// <summary>
    /// Diagnostic result from ValueMapper.GetMappingReport showing which destination
    /// properties are mapped, ignored, or have no matching source property.
    /// </summary>
    public sealed class MappingReport
    {
        public IReadOnlyList<string> MappedProperties { get; }
        public IReadOnlyList<string> IgnoredProperties { get; }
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


