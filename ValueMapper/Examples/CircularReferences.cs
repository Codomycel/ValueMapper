#region full
using ValueMapperUtility;

namespace Examples.CircularReferences;

public class Category { public string Name { get; set; } = ""; public Category? Parent { get; set; } }
public class CategoryDto { public string Name { get; set; } = ""; public CategoryDto? Parent { get; set; } }

public static class Example
{
    public static void Run()
    {
        var category = new Category { Name = "Loop" };
        category.Parent = category; // refers to itself

        var dto = ValueMapper.Map<Category, CategoryDto>(category);

        var levels = 0;
        for (var node = dto; node != null; node = node.Parent)
            levels++;

        // The chain is cut after MaxMappingDepth nested levels instead of overflowing the stack.
        Console.WriteLine($"{ValueMapper.MaxMappingDepth} {levels}");
    }
}
#endregion
