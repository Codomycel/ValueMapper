#region full
using ValueMapperUtility;

namespace Examples.QuickStart;

public class Customer
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public string Email { get; set; } = "";
    public string PasswordHash { get; set; } = "";
}

// Only the properties declared here are copied; PasswordHash never leaves the entity.
public class CustomerDto
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public string Email { get; set; } = "";
}

public static class Example
{
    public static void Run()
    {
        var customer = new Customer { Id = 7, Name = "Asha", Email = "asha@example.com", PasswordHash = "secret" };

        var dto = ValueMapper.Map<Customer, CustomerDto>(customer);

        Console.WriteLine($"{dto.Id} {dto.Name} {dto.Email}");
    }
}
#endregion
