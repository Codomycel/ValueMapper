#region full
using ValueMapperUtility;

namespace Examples.Conversions;

public enum Status { Pending, Active, Closed }

public class Employee
{
    public string Grade { get; set; } = "";
    public string Status { get; set; } = "";
    public int BadgeNumber { get; set; }
    public Guid Key { get; set; }
    public int? Rating { get; set; }
    public TimeSpan Shift { get; set; }
}

public class EmployeeDto
{
    public int Grade { get; set; }          // string to number
    public Status Status { get; set; }      // string to enum, ignoring case
    public string BadgeNumber { get; set; } = "";
    public string Key { get; set; } = "";
    public int Rating { get; set; }         // a null source leaves the initial value
    public string Shift { get; set; } = "";
}

public static class Example
{
    public static void Run()
    {
        var employee = new Employee
        {
            Grade = "5",
            Status = "active",
            BadgeNumber = 42,
            Key = Guid.Parse("11111111-2222-3333-4444-555555555555"),
            Rating = null,
            Shift = TimeSpan.FromHours(8)
        };

        var dto = ValueMapper.Map<Employee, EmployeeDto>(employee);

        Console.WriteLine($"{dto.Grade} {dto.Status} {dto.BadgeNumber} {dto.Rating}");
        Console.WriteLine(dto.Key);
        Console.WriteLine(dto.Shift);

        // Text that is not a number leaves the property at its initial value.
        employee.Grade = "senior";
        Console.WriteLine(ValueMapper.Map<Employee, EmployeeDto>(employee).Grade);
    }
}
#endregion
