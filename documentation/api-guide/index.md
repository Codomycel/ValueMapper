# API guide

All members are on the static class `ValueMapperUtility.ValueMapper`. Signatures and XML documentation are also in the [API reference](../api/ValueMapperUtility.yml).

| Member | What it does |
|---|---|
| [Map](map.md) | Creates a new object of another type and fills it with matching values. |
| [Map (same type)](map-same-type.md) | Returns the object you pass in. |
| [Map with afterMap](map-after.md) | Maps, then runs your code on the result. |
| [Create and CreateList](create.md) | Builds records and other constructor-only types (preview, from 1.4.0-preview.1). |
| [TryMap](try-map.md) | Maps and tells you whether it worked, without throwing. |
| [MapToExisting](map-to-existing.md) | Writes onto an object you already have. |
| [MapList](map-list.md) | Maps every item of a collection into a new list. |
| [MapList with afterMap](map-list-after.md) | Maps a list, then runs your code for each pair. |
| [MapToExistingList](map-to-existing-list.md) | Appends mapped items to a list you already have. |
| [MapToArray](map-to-array.md) | Maps a collection into a new array. |
| [PreWarmMapping](pre-warm.md) | Prepares a mapping before it is needed. |
| [Clear](clear.md) | Discards the cached mapping for one pair. |
| [ClearCaches](clear-caches.md) | Discards all cached mappings. |
| [GetMappingReport](get-mapping-report.md) | Shows which destination properties have a source. |
| [MaxMappingDepth](max-mapping-depth.md) | Limits how deep nested objects are followed. |
| [Attributes](attributes.md) | Rename or skip a property. |
