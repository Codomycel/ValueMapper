#region full
using ValueMapperUtility;

namespace Examples.ExistingObject;

public class UpdateEmployeeRequest { public string Department { get; set; } = ""; public string Title { get; set; } = ""; }
public class EmployeeEntity
{
    public int Id { get; set; }
    public string Department { get; set; } = "";
    public string Title { get; set; } = "";
}

public static class Example
{
    public static void Run()
    {
        var entity = new EmployeeEntity { Id = 9, Department = "Sales", Title = "Executive" };
        var request = new UpdateEmployeeRequest { Department = "Support", Title = "Lead" };

        ValueMapper.MapToExisting<UpdateEmployeeRequest, EmployeeEntity>(request, entity);

        // Id has no source property, so it is left alone.
        Console.WriteLine($"{entity.Id} {entity.Department} {entity.Title}");
    }
}
#endregion
