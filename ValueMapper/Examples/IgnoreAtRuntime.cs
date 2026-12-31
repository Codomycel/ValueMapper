#region full
using ValueMapperUtility;

namespace Examples.IgnoreAtRuntime;

public class Account { public string Owner { get; set; } = ""; public decimal Balance { get; set; } }
public class AccountDto { public string Owner { get; set; } = ""; public decimal Balance { get; set; } }

public static class Example
{
    public static void Run()
    {
        var account = new Account { Owner = "Meena", Balance = 250m };
        var hidden = new HashSet<string> { nameof(AccountDto.Balance) }; // destination names

        var dto = ValueMapper.Map<Account, AccountDto>(account, hidden);

        Console.WriteLine($"{dto.Owner} {dto.Balance}");
    }
}
#endregion
