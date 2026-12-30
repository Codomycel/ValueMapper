using Xunit;

// Tests change process-wide settings (MaxMappingDepth, mapping caches), so they cannot overlap
[assembly: CollectionBehavior(DisableTestParallelization = true)]
