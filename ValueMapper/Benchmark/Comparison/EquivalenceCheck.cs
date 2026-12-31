using System.Collections;
using System.Text.Json;

namespace Benchmark.Comparison;

/// <summary>Shared with the 1.2.7 benchmarks, so both are held to the same standard.</summary>
public static partial class Equivalence
{
    public static void Check<T>(string scenario, object source, T expected, params (string Mapper, T Result)[] results)
    {
        var expectedJson = JsonSerializer.Serialize(expected);
        var sourceObjects = new HashSet<object>(ReferenceEqualityComparer.Instance);
        Walk(source, o => sourceObjects.Add(o));

        foreach (var (mapper, result) in results.Append(("Manual", expected)))
        {
            if (JsonSerializer.Serialize(result) != expectedJson)
                throw new InvalidOperationException($"{scenario}: {mapper} output differs from the manual baseline.");

            Walk(result, o =>
            {
                // Empty arrays are immutable singletons and safe to share.
                if (o is not Array { Length: 0 } && sourceObjects.Contains(o))
                    throw new InvalidOperationException(
                        $"{scenario}: {mapper} shares a {o.GetType().Name} with the source (shallow copy).");
            });
        }
    }

    // Visits every mutable reference object in the graph. Strings are immutable and skipped.
    private static void Walk(object? node, Action<object> visit)
    {
        if (node is null or string || node.GetType().IsValueType)
            return;

        visit(node);

        if (node is IEnumerable items)
        {
            foreach (var item in items)
                Walk(item, visit);
            return;
        }

        foreach (var property in node.GetType().GetProperties())
            Walk(property.GetValue(node), visit);
    }
}
